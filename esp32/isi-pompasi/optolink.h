// Viessmann Optolink, SADECE OKUMA. Yazma komutu (P300 0x02, KW 0xF4) bilerek hic yok.
// Protokol akisi https://github.com/bertmelis/VitoWiFi (MIT, (c) 2023 Bert Melis) projesinden ogrenildi.
#pragma once
#include <stddef.h>
#include <stdint.h>

struct Hat {                       // seri hat (kartta Serial2, denemede sahte pompa)
  virtual int oku(uint32_t ms) = 0;            // 0..255, gelmezse -1
  virtual void yaz(const uint8_t *b, size_t n) = 0;
  virtual void bosalt() = 0;
};

enum Dil : uint8_t { YOK = 0, P300 = 1, KW = 2 };

class Optolink {
 public:
  explicit Optolink(Hat &h) : h(h) {}
  Dil dil = YOK;
  uint32_t enq = 0, iyi = 0, hatali = 0;       // gorulen 0x05, basarili / basarisiz okuma

  bool baslat() {                              // once P300, olmazsa KW
    for (int i = 0; i < 3; i++) if (p300ac()) { dil = P300; return true; }
    dil = YOK;
    if (kwBekle(5000)) { dil = KW; return true; }
    return false;
  }

  bool oku(uint16_t adr, uint8_t n, uint8_t *cikis) {
    if (!n || n > 64) return false;
    if (dil == YOK && !baslat()) { hatali++; return false; }
    bool ok = dil == P300 ? p300oku(adr, n, cikis) : kwOku(adr, n, cikis);
    if (!ok && dil == P300 && p300ac()) ok = p300oku(adr, n, cikis);
    if (ok) iyi++; else { hatali++; }
    return ok;
  }
  void kapat() { const uint8_t e = 4; if (dil == P300) h.yaz(&e, 1); dil = YOK; }    // pompayi eski haline birak
  uint8_t sonHata = 0;                         // pompanin "bu adres yok" cevabi: 3

 private:
  Hat &h;

  bool p300ac() {
    const uint8_t e = 4, s[3] = {0x16, 0, 0};
    h.bosalt(); h.yaz(&e, 1);
    for (int i = 0; i < 6; i++) {
      int c = h.oku(i ? 400 : 2500);
      if (c < 0) return false;
      if (c == 5) {
        enq++; h.yaz(s, 3);
        for (int k = 0; k < 3; k++) { c = h.oku(1000); if (c == 6) return true; if (c < 0 || c == 0x15) return false; if (c == 5) enq++; }
        return false;
      }
    }
    return false;
  }

  bool p300oku(uint16_t adr, uint8_t n, uint8_t *cikis) {
    uint8_t p[8] = {0x41, 5, 0, 1, (uint8_t)(adr >> 8), (uint8_t)adr, n, 0};
    for (int i = 1; i < 7; i++) p[7] += p[i];
    sonHata = 0;
    h.bosalt(); h.yaz(p, 8);
    if (h.oku(1000) != 6) return false;
    if (h.oku(1500) != 0x41) return false;
    int uz = h.oku(300);
    if (uz < 5 || uz > 5 + 64) return false;
    uint8_t g[70], top = uz;
    for (int i = 0; i < uz; i++) { int c = h.oku(300); if (c < 0) return false; g[i] = c; top += c; }
    int c = h.oku(300);
    if (c < 0 || (uint8_t)c != top) return false;
    const uint8_t ack = 6; h.yaz(&ack, 1);
    if (g[0] == 3) { sonHata = 3; return false; }
    if (g[0] != 1 || (g[1] & 0x1f) != 1 || g[2] != p[4] || g[3] != p[5] || g[4] != n || uz != 5 + n) return false;
    for (int i = 0; i < n; i++) cikis[i] = g[5 + i];
    return true;
  }

  bool kwBekle(uint32_t ms) { h.bosalt(); while (ms >= 100) { int c = h.oku(100); ms -= 100; if (c == 5) { enq++; return true; } } return false; }

  bool kwOku(uint16_t adr, uint8_t n, uint8_t *cikis) {
    if (!kwBekle(5000)) { dil = YOK; return false; }
    const uint8_t p[5] = {1, 0xF7, (uint8_t)(adr >> 8), (uint8_t)adr, n};
    h.yaz(p, 5);
    for (int i = 0; i < n; i++) { int c = h.oku(i ? 300 : 1000); if (c < 0) return false; cikis[i] = c; }
    return true;
  }
};
