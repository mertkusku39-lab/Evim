// Evim: koydeki Viessmann isi pompasini Optolink penceresinden OKUR, sayilari Evim'e yollar (Mert 2026-12-31).
// Baglanti: GPIO17 -> verici LED (-), 3V3 -> 180 ohm -> LED (+); GPIO16 <- alici C + 10k -> 3V3; alici E -> GND.
// Anahtar, adres ve Wi-Fi bu dosyada YOK: laptoptan USB ile yazilir, kartin kendi hafizasinda durur.
#include <Arduino.h>
#include <DNSServer.h>
#include <HTTPClient.h>
#include <NetworkClientSecure.h>
#include <Preferences.h>
#include <Update.h>
#include <WebServer.h>
#include <WiFi.h>
#include <esp_ota_ops.h>
#include <esp_task_wdt.h>
#include <mbedtls/sha256.h>
#include "optolink.h"

#define SURUM "1"
#define RX_PIN 16
#define TX_PIN 17
#define LAMBA 2
extern const uint8_t caBas[] asm("_binary_x509_crt_bundle_start");
extern const uint8_t caSon[] asm("_binary_x509_crt_bundle_end");
extern "C" bool verifyRollbackLater() { return true; }   // yeni program Evim'e ulasamazsa kart eskisine doner

struct SeriHat : Hat {
  int oku(uint32_t ms) override { uint32_t t = millis(); do { if (Serial2.available()) return Serial2.read(); delay(1); } while (millis() - t < ms); return -1; }
  void yaz(const uint8_t *b, size_t n) override { Serial2.write(b, n); Serial2.flush(); }
  void bosalt() override { while (Serial2.available()) Serial2.read(); }
} hat;
Optolink pompa(hat);
Preferences pr;
WebServer web(80);
DNSServer dns;
String url, anahtar, kimlik, testSon = "-", sonHal = "-";
bool ap = false, onay = false;
uint32_t sure = 60, sonGonder = 0, wifiVar = 0, wifiDene = 0;
uint8_t wifiSira = 0;
struct { uint16_t adr; uint8_t n; } liste[60] = {{0x00F8, 8}};
int listeN = 1;

void seriAc() { Serial2.end(); Serial2.setRxBufferSize(256); Serial2.begin(4800, SERIAL_8E2, RX_PIN, TX_PIN); }

int karanlik(int ms) {              // alici ne kadar isik goruyor: 0 (karanlik) .. 100
  uint32_t t = millis(), n = 0, d = 0;
  while (millis() - t < (uint32_t)ms) { n++; d += digitalRead(RX_PIN) == LOW; delayMicroseconds(50); }
  return n ? d * 100 / n : 0;
}

// Isik testi: verici alicinin tam karsisinda dururken. "kapaliyken acikken dogruBayt/toplam"
String isikTesti() {
  Serial2.end();
  pinMode(RX_PIN, INPUT); pinMode(TX_PIN, OUTPUT);
  digitalWrite(TX_PIN, HIGH); delay(30); int k = karanlik(150);
  digitalWrite(TX_PIN, LOW); delay(30); int a = karanlik(150);
  digitalWrite(TX_PIN, HIGH);
  seriAc(); hat.bosalt(); delay(20); hat.bosalt();
  static const uint8_t d[4] = {0x55, 0xAA, 0x33, 0xCC};
  int iyi = 0;
  for (int i = 0; i < 40; i++) { hat.yaz(&d[i & 3], 1); if (hat.oku(40) == d[i & 3]) iyi++; }
  pompa.dil = YOK;
  return String(k) + " " + a + " " + iyi + "/40";
}

int wifiSayi() { return pr.getUChar("wn", 0); }
void wifiEkle(const String &ad, const String &sifre) {
  int n = wifiSayi(), i = 0;
  for (; i < n; i++) if (pr.getString(("s" + String(i)).c_str(), "") == ad) break;
  if (i == n) { if (n >= 4) i = 3; else pr.putUChar("wn", n + 1); }
  pr.putString(("s" + String(i)).c_str(), ad); pr.putString(("p" + String(i)).c_str(), sifre);
  wifiSira = i; wifiDene = 0;
}

String sha(const String &s) { uint8_t o[32]; mbedtls_sha256((const uint8_t *)s.c_str(), s.length(), o, 0); String h; char b[3]; for (int i = 0; i < 32; i++) { sprintf(b, "%02x", o[i]); h += b; } return h; }

void apAc() {                       // hicbir Wi-Fi'ye baglanamazsa kendi kurulum agini acar
  if (ap) return;
  ap = true; WiFi.mode(WIFI_AP_STA);
  WiFi.softAP("Evim-IsiPompasi", anahtar.length() ? sha(anahtar).substring(0, 8).c_str() : nullptr);
  dns.start(53, "*", WiFi.softAPIP());
  web.onNotFound([] {
    web.send(200, "text/html; charset=utf-8", "<!doctype html><meta name=viewport content='width=device-width'><style>body{font:18px sans-serif;background:#111a2a;color:#eef;padding:20px}input,button{font:inherit;width:100%;box-sizing:border-box;padding:12px;margin:6px 0 14px;border-radius:10px;border:0}button{background:#4fa0ff}</style><h3>Isı pompası okuyucusu</h3><form method=post action=/kaydet>Wi-Fi adı<input name=a maxlength=32 required>Şifresi<input name=s type=password maxlength=63><button>Kaydet</button></form>");
  });
  web.on("/kaydet", HTTP_POST, [] {
    if (web.arg("a").length()) wifiEkle(web.arg("a"), web.arg("s"));
    web.send(200, "text/html; charset=utf-8", "<meta name=viewport content='width=device-width'><h3>Kaydedildi, bağlanıyor.</h3>");
  });
  web.begin();
}
void apKapat() { if (!ap) return; ap = false; web.stop(); dns.stop(); WiFi.softAPdisconnect(true); WiFi.mode(WIFI_STA); }

void wifiBak() {
  uint32_t t = millis();
  if (WiFi.status() == WL_CONNECTED) { wifiVar = t; if (ap) apKapat(); return; }
  int n = wifiSayi();
  if (n && (!wifiDene || t - wifiDene > 20000)) {
    if (wifiSira >= n) wifiSira = 0;
    String s = pr.getString(("s" + String(wifiSira)).c_str(), ""), p = pr.getString(("p" + String(wifiSira)).c_str(), "");
    WiFi.disconnect(); WiFi.begin(s.c_str(), p.length() ? p.c_str() : nullptr);
    wifiSira++; wifiDene = t ? t : 1;
  }
  if (!n || t - wifiVar > 90000) apAc();
  if (n && t - wifiVar > 1800000UL && !WiFi.softAPgetStationNum()) ESP.restart();
}

bool guvenli() { return url.startsWith("https://"); }

void guncelle(const String &ozet, int boyut) {
  NetworkClientSecure c; c.setCACertBundle(caBas, caSon - caBas);
  HTTPClient h; h.setTimeout(15000);
  if (!guvenli() || !h.begin(c, url + "/program")) return;
  h.addHeader("X-Isi-Anahtar", anahtar);
  if (h.GET() == 200 && h.getSize() == boyut && Update.begin(boyut)) {
    mbedtls_sha256_context s; mbedtls_sha256_init(&s); mbedtls_sha256_starts(&s, 0);
    NetworkClient *st = h.getStreamPtr(); uint8_t b[1024]; int kal = boyut; uint32_t t = millis();
    while (kal > 0 && millis() - t < 15000) {
      size_t n = st->available();
      if (!n) { if (!h.connected()) break; delay(2); continue; }
      int r = st->readBytes(b, min(min(n, sizeof b), (size_t)kal));
      if (r <= 0) break;
      mbedtls_sha256_update(&s, b, r);
      if ((int)Update.write(b, r) != r) break;
      kal -= r; t = millis(); esp_task_wdt_reset();
    }
    uint8_t o[32]; mbedtls_sha256_finish(&s, o); mbedtls_sha256_free(&s);
    String g; char x[3]; for (int i = 0; i < 32; i++) { sprintf(x, "%02x", o[i]); g += x; }
    if (kal == 0 && g == ozet && Update.end(true)) { pompa.kapat(); delay(200); ESP.restart(); }
    Update.abort();
  }
  h.end();
}

void gonder() {                     // okudugunu yollar, cevaptan siradaki okuma listesini alir
  sonGonder = millis();
  if (WiFi.status() != WL_CONNECTED || !anahtar.length() || !guvenli()) return;
  if (time(nullptr) < 1700000000) { sonHal = "saat bekleniyor"; sonGonder = millis() - sure * 1000 + 3000; return; }   // sertifika icin saat lazim
  String v; char b[3];
  uint32_t bas = millis();
  for (int i = 0; i < listeN && millis() - bas < 45000; i++) {
    uint8_t c[64]; char a[8]; sprintf(a, "%04X", liste[i].adr);
    if (pompa.oku(liste[i].adr, liste[i].n, c)) { v += String("V ") + a + " "; for (int k = 0; k < liste[i].n; k++) { sprintf(b, "%02x", c[k]); v += b; } v += "\n"; }
    else { v += String("H ") + a + " " + pompa.sonHata + "\n"; if (pompa.dil == YOK) break; }
    esp_task_wdt_reset();
  }
  String g = "KIM " + kimlik + " " SURUM "\nHAL " + String((int)pompa.dil) + " " + pompa.enq + " " + pompa.iyi + " " + pompa.hatali + " " + WiFi.RSSI() + " " + millis() / 1000 + "\nTEST " + testSon + "\n" + v;
  NetworkClientSecure c; c.setCACertBundle(caBas, caSon - caBas);
  HTTPClient h; h.setTimeout(15000); h.setConnectTimeout(15000);
  if (!h.begin(c, url)) return;
  h.addHeader("X-Isi-Anahtar", anahtar); h.addHeader("Content-Type", "text/plain");
  int kod = h.POST(g); String y = kod == 200 ? h.getString() : ""; h.end(); c.stop();
  sonHal = String(kod);
  esp_task_wdt_reset();
  if (kod != 200 || !y.startsWith("EVIM")) return;
  if (!onay) { onay = true; esp_ota_mark_app_valid_cancel_rollback(); }
  testSon = "-";
  int yeniN = 0; bool test = false; String ozet; int boyut = 0;
  for (int i = 0; i < (int)y.length();) {
    int e = y.indexOf('\n', i); if (e < 0) e = y.length();
    String s = y.substring(i, e); i = e + 1;
    unsigned a, n;
    if (sscanf(s.c_str(), "OKU %x %u", &a, &n) == 2 && a <= 0xFFFF && n >= 1 && n <= 64 && yeniN < 60) { liste[yeniN].adr = a; liste[yeniN++].n = n; }
    else if (sscanf(s.c_str(), "SURE %u", &n) == 1) sure = constrain(n, 10u, 3600u);
    else if (s == "TEST") test = true;
    else if (s.startsWith("PROGRAM ") && s.length() > 73) { ozet = s.substring(8, 72); boyut = s.substring(73).toInt(); }
  }
  if (yeniN) listeN = yeniN;
  if (test) { testSon = isikTesti(); sonGonder = millis() - sure * 1000 + 1000; }
  if (boyut > 100000) guncelle(ozet, boyut);
}

void komut(String s) {              // laptoptan USB ile; alanlar sekme ile ayrilir
  if (s.endsWith("\r")) s.remove(s.length() - 1);
  int i = s.indexOf('\t'); String k = i < 0 ? s : s.substring(0, i), v = i < 0 ? "" : s.substring(i + 1), c = "OK";
  if (k == "KIM") c = "IP " + kimlik + " " SURUM;
  else if (k == "WIFI") { int j = v.indexOf('\t'); if (j < 1) c = "HATA"; else wifiEkle(v.substring(0, j), v.substring(j + 1)); }
  else if (k == "WIFISIL") { pr.putUChar("wn", 0); WiFi.disconnect(); }
  else if (k == "ADRES") { url = v; pr.putString("url", v); }
  else if (k == "ANAHTAR") { anahtar = v; pr.putString("ak", v); sonGonder = 0; }
  else if (k == "TEST") c = isikTesti();
  else if (k == "ISIK") { Serial2.end(); pinMode(TX_PIN, OUTPUT); digitalWrite(TX_PIN, LOW); delay(12000); digitalWrite(TX_PIN, HIGH); seriAc(); }
  else if (k == "DURUM") { c = String(wifiSayi()) + "\t" + (WiFi.status() == WL_CONNECTED ? WiFi.SSID() : "") + "\t" + WiFi.RSSI() + "\t" + sonHal + "\t" + (int)pompa.dil + "\t" + (ap ? 1 : 0); }
  else c = "HATA";
  Serial.println("EVIM " + k + "\t" + c);
}

void setup() {
  Serial.begin(115200); pinMode(LAMBA, OUTPUT);
  pr.begin("evim", false); url = pr.getString("url", ""); anahtar = pr.getString("ak", "");
  char m[13]; uint64_t e = ESP.getEfuseMac(); sprintf(m, "%04x%08x", (uint16_t)(e >> 32), (uint32_t)e); kimlik = m;
  esp_task_wdt_config_t w = {.timeout_ms = 120000, .idle_core_mask = 0, .trigger_panic = true}; esp_task_wdt_reconfigure(&w); enableLoopWDT();
  esp_ota_img_states_t st; onay = !(esp_ota_get_state_partition(esp_ota_get_running_partition(), &st) == ESP_OK && st == ESP_OTA_IMG_PENDING_VERIFY);
  seriAc();
  WiFi.persistent(false); WiFi.mode(WIFI_STA); WiFi.setAutoReconnect(false);
  configTime(0, 0, "pool.ntp.org", "time.google.com");
  sonGonder = millis() - 50000;
  Serial.println("EVIM HAZIR\t" + kimlik);
}

void loop() {
  static String s;
  while (Serial.available()) { char c = Serial.read(); if (c == '\n') { komut(s); s = ""; } else if (s.length() < 400) s += c; }
  wifiBak();
  if (ap) { dns.processNextRequest(); web.handleClient(); }
  digitalWrite(LAMBA, WiFi.status() == WL_CONNECTED ? HIGH : (millis() / 300) & 1);     // mavi: yanik = Wi-Fi var, yanip soner = ariyor
  if (millis() - sonGonder > sure * 1000) gonder();
  if (!onay && millis() > 900000UL) ESP.restart();     // yeni program 15 dakikada Evim'e ulasamadi: eskisine don
  delay(5);
}
