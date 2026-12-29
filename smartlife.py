"""Tuya Smart / Smart Life uygulama hesabiyla baglanti (QR ile giris).

Home Assistant'in kullandigi "device sharing" yolu: gelistirici projesinin aylik sorgu
kotasini (IoT Core) harcamaz. Giris: uygulamadaki "Kullanici Kodu" + ekrandaki QR'i
Tuya Smart / Smart Life uygulamasiyla okutmak. Oturum veri/smartlife.json'da durur
(sifre yok, sadece token). Durumlar MQTT ile anlik gelir, ayrica 2 dk'da bir hafif liste
sorgusu yapilir; tam yenileme (ozellikler, yerel donusum) 6 saatte bir.
"""
import collections
import json
import os
import threading
import time

try:
    from tuya_sharing import CustomerDevice, LoginControl, Manager, SharingTokenListener
    HAVE_SDK = True
    SDK_ERROR = ""
except Exception as e:  # noqa: BLE001  kutuphane yoksa uygulama yine calissin
    HAVE_SDK = False
    SDK_ERROR = str(e)
    SharingTokenListener = object

CLIENT_ID = "HA_3y9q4ak7g4ephrvke"
SCHEMA = "haauthorize"
LIGHT_EVERY = 120        # sn: hafif durum listesi
FULL_EVERY = 6 * 3600    # sn: tam yenileme


EVENT_CODES = ("initiative_message", "alarm_message", "movement_detect_pic", "human_detect_pic", "doorbell_pic")

class _TokenSaver(SharingTokenListener):
    def __init__(self, owner):
        self.owner = owner

    def update_token(self, token_info):
        self.owner.data["token_info"] = token_info
        self.owner.save()


class SmartLife:
    def __init__(self, path):
        self.path = path
        self.data = {}
        try:
            with open(path, encoding="utf-8") as f:
                self.data = json.load(f)
        except (OSError, ValueError):
            self.data = {}
        self.manager = None
        self.ready = False          # cihaz listesi en az bir kez geldi
        self.error = ""
        self.last_light = 0
        self.last_full = 0
        self.lock = threading.Lock()
        self._busy = False
        self._login = None
        self.mq_count = 0
        self.mq_last = {}           # cihaz -> (zaman, ham bildirim): teshis icin
        self.izle, self.iz = None, collections.deque(maxlen=60)   # teshis: bir cihazin (hidrofor) anlik bildirimleri
        self.dev_home = {}          # cihaz -> ev adi (Smart Life evleri), teshis icin
        if self.data.get("token_info") and HAVE_SDK:
            threading.Thread(target=self.connect, daemon=True).start()

    # --- oturum -------------------------------------------------------------
    @property
    def configured(self):
        return bool(self.data.get("token_info"))

    def save(self):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.data, f)
        os.replace(tmp, self.path)

    def start_qr(self, user_code):
        """QR icerigini dondurur ('tuyaSmart--qrLogin?token=...')."""
        if not HAVE_SDK:
            raise RuntimeError("tuya-device-sharing-sdk kurulu degil: " + SDK_ERROR)
        self._login = LoginControl()
        res = self._login.qr_code(CLIENT_ID, SCHEMA, user_code)
        if not res.get("success"):
            raise RuntimeError(res.get("msg") or res.get("code") or "QR alinamadi")
        return res["result"]["qrcode"]

    def check_qr(self, token, user_code):
        """Okutuldu mu? True ise oturum kaydedilir ve baglanilir."""
        lc = self._login or LoginControl()
        ok, info = lc.login_result(token, CLIENT_ID, user_code)
        if not ok:
            return False
        self.data = {
            "user_code": user_code,
            "terminal_id": info["terminal_id"],
            "endpoint": info["endpoint"],
            "token_info": {
                "t": info["t"],
                "uid": info["uid"],
                "expire_time": info["expire_time"],
                "access_token": info["access_token"],
                "refresh_token": info["refresh_token"],
            },
            "username": info.get("username", ""),
            "saved": int(time.time()),
        }
        self.save()
        self.ready = False
        threading.Thread(target=self.connect, daemon=True).start()
        return True

    def logout(self):
        m, self.manager = self.manager, None
        try:
            if m is not None:
                if m.mq is not None:
                    m.mq.stop()
                m.unload()
        except Exception:  # noqa: BLE001
            pass
        self.data, self.ready = {}, False
        try:
            os.remove(self.path)
        except OSError:
            pass

    # --- cihazlar -----------------------------------------------------------
    def connect(self):
        with self.lock:
            if self._busy:
                return
            self._busy = True
        try:
            d = self.data
            m = Manager(CLIENT_ID, d["user_code"], d["terminal_id"], d["endpoint"],
                        d["token_info"], _TokenSaver(self))
            m.user_homes = m.home_repository.query_homes()
            if self.manager is None:
                # Hizli baslangic: ev basina tek sorgu, ekran hemen dolsun (tam bilgi arkadan gelir)
                self.manager = m
                self._light_refresh()
                self.ready = bool(m.device_map)
                self.last_light = time.time()
            full = {}
            for home in m.user_homes:
                for dev in m.device_repository.query_devices_by_home(home.id):
                    self.dev_home[dev.id] = home.name
                    dev.set_up = True       # MQTT bu cihazlara abone olsun
                    full[dev.id] = dev
            if full:
                eski = self.manager.device_map if self.manager is not None else {}
                for did, dev in full.items():   # tam yenilemede de kamera olay kodlarini eski haliyle koru
                    o = eski.get(did)
                    if o is not None:
                        for c in EVENT_CODES:
                            if c in (o.status or {}):
                                dev.status[c] = o.status[c]
                m.device_map = full
            old, self.manager = self.manager, m
            if old is not None and old is not m and old.mq is not None:
                try:
                    old.mq.stop()
                except Exception:  # noqa: BLE001
                    pass
            self.ready = bool(m.device_map)
            self.last_full = self.last_light = time.time()
            self.error = ""
            try:
                m.refresh_mq()
                m.mq.add_message_listener(self._on_mq)
            except Exception as e:  # noqa: BLE001
                self.error = "MQTT: " + str(e)
        except Exception as e:  # noqa: BLE001
            self.error = str(e)
        finally:
            self._busy = False

    def bilgi(self, device_id):
        """Mert 2026-12-19 teshis: cihazin Tuya'daki turu, urun adi, hangi evde, son veri zamani."""
        m = self.manager
        dev = m.device_map.get(device_id) if m else None
        if dev is None:
            return {}
        g = lambda k: getattr(dev, k, None)  # noqa: E731
        mq = self.mq_last.get(device_id)
        return {"kategori": g("category"), "urun": g("product_name"), "ev": self.dev_home.get(device_id),
                "alt_cihaz": bool(g("sub")), "guncelleme": g("update_time"), "aktif": g("active_time"),
                "mq": mq[0] if mq else None, "online": bool(g("online"))}

    def _on_mq(self, msg):
        try:
            self.mq_count += 1
            data = msg.get("data") or {}
            dev = data.get("devId") or (data.get("bizData") or {}).get("devId")
            if dev:
                if dev == self.izle:
                    self.iz.append((int(time.time()), json.dumps(data.get("status") or data.get("bizCode"))[:300]))
                self.mq_last[dev] = (time.time(), json.dumps(data.get("status") or data.get("bizCode"))[:300])
        except Exception:  # noqa: BLE001
            pass

    light_done = 0      # son liste yenilemesinin bittigi an

    def hemen_sor(self):
        """Gercek durumu simdi buluttan sor (arkada)."""
        self.last_light = time.time()
        threading.Thread(target=self._light_refresh, daemon=True).start()

    def _light_refresh(self):
        """Ev basina tek sorgu: durumlar + yeni cihazlar (ozellik sorgusu yok)."""
        m = self.manager
        if m is None:
            return
        try:
            for home in m.user_homes:
                res = m.customer_api.get("/v1.0/m/life/ha/home/devices", {"homeId": home.id})
                if not res or not res.get("success"):
                    raise RuntimeError((res or {}).get("msg") or "liste alinamadi")
                for item in res.get("result") or []:
                    self.dev_home[item.get("id")] = home.name
                    st = {s["code"]: s["value"] for s in item.get("status") or []
                          if "code" in s and "value" in s}
                    dev = m.device_map.get(item.get("id"))
                    if dev is None:
                        item = dict(item, status=st)
                        m.device_map[item["id"]] = CustomerDevice(**item)
                        continue
                    # kamera olay kodlari sadece anlik bildirimden (MQTT) gelsin: liste yenilemesi eski/toplu degerler
                    # getirip butun kameralarda ayni anda sahte "hareket" yapiyordu (Mert 2026-12-14)
                    dev.status.update({c: v for c, v in st.items() if c not in EVENT_CODES or c not in dev.status})
                    dev.online = item.get("online", dev.online)
                    dev.name = item.get("name", dev.name)
            self.error = ""
            self.light_done = time.time()
        except Exception as e:  # noqa: BLE001
            self.error = str(e)

    def tick(self):
        """get_devices her cagirdiginda: gerekirse arka planda yenile."""
        now = time.time()
        if self.manager is None:
            if self.configured and HAVE_SDK and not self._busy and now - self.last_full > 120:
                self.last_full = now
                threading.Thread(target=self.connect, daemon=True).start()
            return
        # Liste bos kaldiysa (ornegin elektrik gidip gelince internet gec geldi) 1 dk'da bir yeniden baglan
        bos = not self.manager.device_map
        if (now - self.last_full > FULL_EVERY or (bos and now - self.last_full > 60)) and not self._busy:
            self.last_full = now
            threading.Thread(target=self.connect, daemon=True).start()
        elif now - self.last_light > LIGHT_EVERY:
            self.last_light = now
            threading.Thread(target=self._light_refresh, daemon=True).start()

    @property
    def active(self):
        return self.manager is not None and bool(self.manager.device_map)

    def has(self, device_id):
        m = self.manager
        return m is not None and device_id in m.device_map

    def devices(self):
        """Gelistirici API'sindeki liste bicimiyle (status = [{code, value}])."""
        self.tick()
        m = self.manager
        if m is None or not m.device_map:
            raise RuntimeError("Smart Life cihaz listesi boş geldi" + (f" ({self.error})" if self.error else "") + ", tekrar deneniyor")
        out = []
        for dev in list(m.device_map.values()) if m else []:
            dct = {k: v for k, v in vars(dev).items()
                   if k not in ("function", "status_range", "local_strategy", "status")}
            dct["status"] = [{"code": c, "value": v} for c, v in (dev.status or {}).items()]
            if dev.id in self.mq_last:
                dct["_sl_mq"] = self.mq_last[dev.id]
            dct["_sl_local"] = bool(getattr(dev, "support_local", False))
            dct["_sl_codes"] = list((dev.status_range or {}).keys())
            dct["_sl_functions"] = {c: getattr(f, "type", "") for c, f in (dev.function or {}).items()}
            out.append(dct)
        return out

    def functions(self, device_id):
        m = self.manager
        dev = m.device_map.get(device_id) if m else None
        return {c: getattr(f, "type", "") for c, f in (dev.function or {}).items()} if dev else {}

    def send(self, device_id, code, value):
        m = self.manager
        if m is None:
            raise RuntimeError("Smart Life bağlı değil")
        res = m.customer_api.post(f"/v1.1/m/thing/{device_id}/commands", None,
                                  {"commands": [{"code": code, "value": value}]})
        if not res or not res.get("success"):
            raise RuntimeError((res or {}).get("msg") or "komut gitmedi")
        dev = m.device_map.get(device_id)
        if dev is not None and isinstance(dev.status, dict):
            dev.status[code] = value
        return res.get("result")

    def stream_url(self, device_id, kind="hls"):
        m = self.manager
        if m is None:
            raise RuntimeError("Tuya Smart bağlı değil")
        res = m.customer_api.post(f"/v1.0/m/ipc/{device_id}/stream/actions/allocate", None, {"type": kind})
        if not res or not res.get("success"):
            raise RuntimeError((res or {}).get("msg") or "adres alınamadı")
        return (res.get("result") or {}).get("url")

    def scenes(self):
        """Tuya Smart'taki 'Dokun-Calistir' (bas calistir) senaryolari."""
        m = self.manager
        if m is None:
            raise RuntimeError("Tuya Smart bağlı değil")
        return [{"id": sc.scene_id, "home": sc.home_id, "name": sc.name,
                 "enabled": getattr(sc, "enabled", True)} for sc in m.query_scenes()]

    def run_scene(self, home_id, scene_id):
        m = self.manager
        if m is None:
            raise RuntimeError("Tuya Smart bağlı değil")
        res = m.customer_api.post("/v1.0/m/scene/ha/trigger", None, {"homeId": home_id, "sceneId": scene_id})
        if not res or not res.get("success"):
            raise RuntimeError((res or {}).get("msg") or "çalıştırılamadı")
        return True

    def summary(self):
        m = self.manager
        return {
            "sdk": HAVE_SDK, "sdk_error": SDK_ERROR, "configured": self.configured,
            "active": self.active, "busy": self._busy, "error": self.error,
            "devices": len(m.device_map) if m else 0,
            "homes": [h.name for h in (m.user_homes if m else [])],
            "mqtt": bool(m and m.mq is not None), "mqtt_msgs": self.mq_count,
            "username": self.data.get("username", ""),
        }
