"""Akilli Ev paneli: Tuya cihazlarini telefondan kontrol et.

Calistirma:  python app.py
Sonra telefondan (ayni WiFi'da):  http://<bilgisayarin-IP-adresi>:5000
"""
import base64
import calendar
import collections
import gzip
import hashlib
import hmac
import io
import json
import random
import re
import math
import os
import socket
import subprocess
import sys
import select
import shutil
import threading
import time
import zipfile
from functools import wraps

import requests

from flask import Flask, has_request_context, jsonify, redirect, render_template, request, send_file, session, url_for
from flask import g as istek_g

from tuya_cloud import TuyaCloud, TuyaError
from smartlife import SmartLife
from kayit import SAKLA_GUN, Kayitci
from koy_telefon import KoyTelefon
from laptopcam import HafifKamera, LaptopKamera
from modem import ModemHata, Trafik
from webpush import WebPush
from ajan_yazi import AjanYazi
from su_bekci import SuBekci
import isi_pompasi
from isi_pompasi import IsiPompasi, test_yorum as isi_yorum
from smarttag import Hata as ArabaHata, SmartTag
from rapor import Rapor, izinli_kamera
from tanima import KameraIzci, Tanima

HERE = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(HERE, "config.json")

app = Flask(__name__)

# --- ayarlar ---------------------------------------------------------------
CONFIG, DEMO, PIN, cloud, SL = {}, True, "", None, None


def load_config():
    """config.json'u oku. Yoksa demo modunda calis."""
    global CONFIG, DEMO, PIN, cloud, SL
    CONFIG = {}
    if os.path.exists(CONFIG_PATH):
        with open(CONFIG_PATH, encoding="utf-8") as f:
            CONFIG = json.load(f)
    DEMO = not CONFIG.get("access_id") or CONFIG.get("demo", False)
    PIN = str(CONFIG.get("pin", "")).strip()
    app.secret_key = CONFIG.get("secret_key") or app.secret_key or os.urandom(24)
    cloud = None if DEMO else TuyaCloud(CONFIG["access_id"], CONFIG["access_secret"], CONFIG.get("region", "eu"))
    if SL is None and not DEMO:   # Tuya Smart / Smart Life hesabi (QR ile giris, gelistirici kotasini harcamaz)
        SL = SmartLife(os.path.join(HERE, "veri", "smartlife.json"))


def tuya_raw():
    """Ham cihaz listesi: Smart Life bagliysa ondan (kota yok), yoksa gelistirici API'sinden."""
    if SL is not None:
        if SL.configured and not SL.active:   # yeniden baslangicta baglanti kuruluyor: biraz bekle
            for _ in range(30):
                if SL.active or (SL.error and not SL._busy):
                    break
                time.sleep(0.5)
        if SL.active:
            return SL.devices()
        SL.tick()
    return cloud.list_devices()


def tsend(device_id, code, value):
    if SL is not None and SL.active and SL.has(device_id):
        return SL.send(device_id, code, value)
    return cloud.send(device_id, code, value)


app.config["PERMANENT_SESSION_LIFETIME"] = 60 * 60 * 24 * 365  # telefon 1 yil hatirlasin
app.config["SESSION_REFRESH_EACH_REQUEST"] = False   # cerezi sadece sayfa acilisi yeniler: ayni anda giden isteklerin eski cerezi yenisini ezmesin
load_config()

# Aç/kapa icin denenecek kodlar (Tuya cihaz turune gore degisir)
SWITCH_CODES = ["switch_led", "switch", "switch_1", "switch_2", "switch_3", "switch_4", "power"]
BRIGHT_CODES = {"bright_value_v2": (10, 1000), "bright_value": (25, 255)}
CATEGORY_NAMES = {
    "dj": "Lamba", "dd": "Şerit LED", "xdd": "Tavan lambası", "fwd": "Ortam ışığı",
    "cz": "Priz", "pc": "Çoklu priz", "kg": "Anahtar", "tdq": "Anahtar",
    "cl": "Perde", "kt": "Klima", "fs": "Vantilatör", "qn": "Isıtıcı",
    "wsdcg": "Sıcaklık/nem", "mcs": "Kapı sensörü", "pir": "Hareket sensörü", "hps": "Hareket sensörü",
    "sp": "Kamera", "ywbj": "Duman dedektörü", "rqbj": "Gaz dedektörü",
    "ckmkzq": "Garaj kapısı", "zndb": "Enerji", "dlq": "Enerji", "wnykq": "Kumanda", "wk": "Termostat", "hjjcy": "Hava kalitesi", "znrb": "Isıtıcı",
}

# --- demo verisi -----------------------------------------------------------
DEMO_DEVICES = [
    {"id": "d1", "name": "Salon Lambası", "category": "dj", "online": True,
     "status": [{"code": "switch_led", "value": True}, {"code": "bright_value_v2", "value": 700},
                {"code": "work_mode", "value": "white"}, {"code": "temp_value_v2", "value": 300},
                {"code": "colour_data_v2", "value": '{"h":30,"s":800,"v":1000}'}]},
    {"id": "d2", "name": "Yatak Odası Lambası", "category": "dj", "online": True,
     "status": [{"code": "switch_led", "value": False}, {"code": "bright_value_v2", "value": 300}]},
    {"id": "d3", "name": "Kahve Makinesi Prizi", "category": "cz", "online": True,
     "status": [{"code": "switch_1", "value": False}]},
    {"id": "d4", "name": "Mutfak Şerit LED", "category": "dd", "online": True,
     "status": [{"code": "switch_led", "value": True}, {"code": "bright_value", "value": 200}]},
    {"id": "d7", "name": "WC Anahtarı", "category": "kg", "online": True,
     "status": [{"code": "switch_1", "value": True}, {"code": "switch_2", "value": False}]},
    {"id": "e1", "name": "Köy Enerji", "category": "zndb", "online": True,
     "status": [{"code": "cur_power", "value": 18500}, {"code": "cur_voltage", "value": 2284},
                {"code": "cur_current", "value": 8100}, {"code": "add_ele", "value": 1532400}]},
    {"id": "e2", "name": "Burgaz Ev", "category": "zndb", "online": True,
     "status": [{"code": "cur_power", "value": 4200}, {"code": "cur_voltage", "value": 2281},
                {"code": "cur_current", "value": 1840}, {"code": "add_ele", "value": 412800}]},
    {"id": "p1", "name": "Hidrofor", "category": "cz", "online": True,
     "status": [{"code": "switch_1", "value": True}, {"code": "cur_power", "value": 7500}]},
    {"id": "t9", "name": "Köy Ev Sıcaklık", "category": "wsdcg", "online": True,
     "status": [{"code": "va_temperature", "value": 196}, {"code": "va_humidity", "value": 55}]},
    {"id": "h1", "name": "Termosifon", "category": "cz", "online": True,
     "status": [{"code": "switch_1", "value": True}, {"code": "cur_power", "value": 20000}]},
    {"id": "k1", "name": "Kuyu Pompası", "category": "cz", "online": True,
     "status": [{"code": "switch_1", "value": True}, {"code": "cur_power", "value": 11000}]},
    {"id": "f1", "name": "Depo Şamandıra", "category": "mcs", "online": True,
     "status": [{"code": "doorcontact_state", "value": False}, {"code": "battery_percentage", "value": 80}]},
    {"id": "b1", "name": "Yatak Odası Derece", "category": "wsdcg", "online": True,
     "status": [{"code": "va_temperature", "value": 211}, {"code": "va_humidity", "value": 52},
                {"code": "battery_percentage", "value": 78}]},
    {"id": "b2", "name": "Kapı Sensörü", "category": "mcs", "online": True,
     "status": [{"code": "doorcontact_state", "value": False}, {"code": "battery_percentage", "value": 34}]},
    {"id": "b3", "name": "Banyo Hareket", "category": "pir", "online": True,
     "status": [{"code": "pir", "value": "none"}, {"code": "battery_state", "value": "low"}]},
    {"id": "b4", "name": "Salon İnsan Sensörü", "category": "hps", "online": True,
     "status": [{"code": "presence_state", "value": "presence"}]},
    {"id": "t3", "name": "Çocuk Odası", "category": "wsdcg", "online": True,
     "status": [{"code": "temp_current", "value": 184}, {"code": "humidity_value", "value": 58}]},
    {"id": "t4", "name": "Balkon", "category": "wsdcg", "online": True,
     "status": [{"code": "va_temperature", "value": 72}, {"code": "va_humidity", "value": 81}]},
    {"id": "b5", "name": "Garaj Kapı Sensörü", "category": "mcs", "online": True,
     "status": [{"code": "doorcontact_state", "value": True}, {"code": "battery_percentage", "value": 91}]},
    {"id": "c1", "name": "Bahçe Kamerası", "category": "sp", "online": True,
     "status": [{"code": "movement_detect_pic", "value": "0"}]},
    {"id": "c2", "name": "Kanarya Kamerası", "category": "sp", "online": True,
     "status": [{"code": "movement_detect_pic", "value": "0"}]},
    {"id": "d8", "name": "Ev RF Kumanda", "category": "wnykq", "online": True, "status": []},
    {"id": "d5", "name": "Balkon Prizi", "category": "cz", "online": False,
     "status": [{"code": "switch_1", "value": False}]},
    {"id": "kb", "name": "Burgaz Kombi", "category": "wk", "online": True,
     "status": [{"code": "switch", "value": True}, {"code": "temp_set", "value": 22}, {"code": "temp_current", "value": 213},
                {"code": "work_state", "value": "heating"}]},
    {"id": "d6", "name": "Salon Sıcaklık", "category": "wsdcg", "online": True,
     "status": [{"code": "va_temperature", "value": 228}, {"code": "va_humidity", "value": 46}]},
]


# --- Cihaz olcekleri (Mert 2026-12-08: kanarya derecesi 5.7 yerine 57 gorundu) ---
# Tuya sayilari tam sayi gonderir; 'scale' kac basamak kaydirilacagini soyler. Tarif bir kez okunur, veri/olcek.json'da saklanir.
_scales = None
_scale_lock = threading.Lock()
_scale_pending = set()


def _scales_path():
    return os.path.join(DATA_DIR, "olcek.json")


def _scale_of(dev_id, code):
    global _scales
    if not dev_id or DEMO:
        return None
    if _scales is None:
        try:
            with open(_scales_path(), encoding="utf-8") as f:
                _scales = json.load(f)
        except (OSError, ValueError):
            _scales = {}
    m = _scales.get(dev_id)
    if m is None:
        if dev_id not in _scale_pending:
            _scale_pending.add(dev_id)
            threading.Thread(target=_fetch_scales, args=(dev_id,), daemon=True).start()
        return None
    v = m.get(code)
    return int(v) if isinstance(v, (int, float)) else None


def _fetch_scales(dev_id):
    m = {}
    try:
        spec = cloud.request("GET", f"/v1.0/devices/{dev_id}/specifications") or {}
        for x in (spec.get("status") or []) + (spec.get("functions") or []):
            try:
                val = json.loads(x.get("values") or "{}")
            except (TypeError, ValueError):
                continue
            if isinstance(val, dict) and "scale" in val:
                m[x.get("code")] = int(val["scale"])
    except Exception:  # noqa: BLE001  izin yoksa tahmine devam (dosyaya yazma, yeniden baslayinca tekrar dener)
        _scales[dev_id] = {}
        return
    with _scale_lock:
        _scales[dev_id] = m
        try:
            os.makedirs(DATA_DIR, exist_ok=True)
            with open(_scales_path(), "w", encoding="utf-8") as f:
                json.dump(_scales, f)
        except OSError:
            pass
    _cache["time"] = 0   # sonraki istekte dogru olcekle yeniden hesaplansin


def _initiative_motion(v):
    """initiative_message = base64 JSON {"cmd": "ipc_motion", "files": [[dosya, anahtar]], ...}.
    Sadece hareket/insan komutuysa dosya adini dondur (her yeni olayda farkli), degilse None."""
    if not v or not isinstance(v, str):
        return None
    try:
        j = json.loads(base64.b64decode(v + "=" * (-len(v) % 4)).decode("utf-8", "replace"))
    except Exception:  # noqa: BLE001
        return None
    cmd = str(j.get("cmd") or "").lower()
    if not any(w in cmd for w in ("motion", "human", "move", "body", "person", "pir")):
        return None
    f = j.get("files") or []
    key = f[0][0] if f and isinstance(f[0], list) and f[0] else (j.get("t") or v[-60:])
    return f"{cmd}:{key}"


# Mert'in verdigi tus adlari, her ekranda gecerli: (cihaz adi sade harflerle, tus) -> ad; digerleri "Tuş N"
TUS_ADI = {("musteminat 2", "switch_1"): "Dış aplik",   # Mert 2026-12-27
           ("musteminat", "switch_1"): "Müştemilat içi 1", ("musteminat", "switch_2"): "Müştemilat içi 2",
           ("musteminat 2", "switch_3"): "Müştemilat içi 3"}


def simplify(dev):
    """Tuya'nin ham cihaz verisini panelin anlayacagi hale getir."""
    st = {s["code"]: s["value"] for s in dev.get("status", [])}
    out = {
        "id": dev["id"],
        "name": dev.get("name", "Cihaz"),
        "type": CATEGORY_NAMES.get(dev.get("category"), "Cihaz"),
        "category": dev.get("category", ""),
        "online": dev.get("online", False),
        "switch_code": next((c for c in SWITCH_CODES if isinstance(st.get(c), bool)), None)
                       # bilinmeyen adli anahtarlar (switch_led_1, led_switch ...): adinda switch gecen ilk acik/kapali
                       or next((c for c, v in st.items() if isinstance(v, bool) and "switch" in c
                                and not any(w in c for w in ("alarm", "child", "lock", "backlight", "indicator", "inching"))), None),
        "bright_code": None,
        "info": [],
        "uid": dev.get("uid"),
        "ip": dev.get("ip"),            # ayni evdeki cihazlar ayni dis IP'yi paylasir (kesinti takibi icin)
        "home": dev.get("owner_id"),
    }
    if out["switch_code"]:
        out["on"] = st[out["switch_code"]]
    # Cok tuslu anahtar/priz: switch_1, switch_2 ... hepsini ayri goster
    gangs = [c for c in ("switch_1", "switch_2", "switch_3", "switch_4", "switch_5", "switch_6")
             if isinstance(st.get(c), bool)]
    if len(gangs) > 1:
        ad = " ".join(_tr_ascii(dev.get("name") or "").split())
        out["gangs"] = [{"code": c, "label": TUS_ADI.get((ad, c)) or f"Tuş {i + 1}", "on": st[c]} for i, c in enumerate(gangs)]
        out["on"] = any(g["on"] for g in out["gangs"])
    for code, (lo, hi) in BRIGHT_CODES.items():
        if code in st:
            out["bright_code"], out["bright_min"], out["bright_max"] = code, lo, hi
            out["bright"] = st[code]
            break
    if not out["bright_code"]:   # dimmer anahtarlari: bright_value_1, bright_value_2 ... (genelde 10-1000)
        for code in sorted(st):
            if code.startswith("bright_value") and isinstance(st[code], (int, float)):
                out["bright_code"], out["bright_min"], out["bright_max"] = code, 10, 1000
                out["bright"] = st[code]
                break
    if out["bright_code"] == "bright_value" and isinstance(out.get("bright"), (int, float)) and out["bright"] > 255:
        out["bright_min"], out["bright_max"] = 10, 1000
    # Ampul: beyaz isik sicakligi (sicak/soguk) ve renk
    for code, rng in (("temp_value_v2", (0, 1000)), ("temp_value", (0, 255))):
        if isinstance(st.get(code), (int, float)):
            out["ct_code"], out["ct_min"], out["ct_max"], out["ct"] = code, rng[0], rng[1], st[code]
            break
    for code in ("colour_data_v2", "colour_data"):
        if code in st:
            raw = st[code]
            try:
                col = json.loads(raw) if isinstance(raw, str) else dict(raw or {})
            except (ValueError, TypeError):
                col = {}
            out["color_code"] = code
            out["color_max"] = 1000 if code.endswith("v2") else 255   # s ve v araligi
            out["color"] = {k: col.get(k) for k in ("h", "s", "v")}
            break
    if isinstance(st.get("work_mode"), str):
        out["work_mode"] = st["work_mode"]
    # Termostat / kombi: ayarlanan derece ve isitiyor mu
    for code in ("temp_set", "set_temp", "temp_set_f"):
        if isinstance(st.get(code), (int, float)) and code != "temp_set_f":
            v = st[code]
            out["set_code"], out["set_scale"] = code, (10 if v > 60 else 1)
            out["set_temp"] = v / out["set_scale"]
            break
    ws = st.get("work_state") or st.get("valve_state")
    if isinstance(ws, str):
        out["heating"] = ws in ("heating", "open", "opened")
    for code in ("va_temperature", "temp_current", "temp_indoor", "temperature"):
        if isinstance(st.get(code), (int, float)):
            v = st[code]
            sc = _scale_of(dev.get("id"), code)
            if sc is not None:     # cihazin Tuya tarifindeki olcek (5.7 C -> 57 gelir, scale 1)
                out["temp"] = round(v / 10 ** sc, 1)
            else:                  # tarif yoksa tahmin: buyuk sayi 0.1 C birimidir
                out["temp"] = round(v / 10, 1) if abs(v) > 60 else float(v)
            out["info"].append(f"{out['temp']:.1f} °C")
            break
    if out["category"] in ENERGY_CATS:   # sigorta/sayac: ic (pano) sicakligi baska adla da gelebilir (Mert 2026-12-25)
        out["kodlar"] = sorted(st)
        if "temp" not in out:
            code = next((c for c in sorted(st) if "temp" in c and isinstance(st[c], (int, float)) and not isinstance(st[c], bool)
                         and not any(w in c for w in ("set", "alarm", "max", "min", "limit", "unit", "threshold"))), None)
            if code:
                sc = _scale_of(dev.get("id"), code)
                out["temp"] = round(st[code] / 10 ** (sc if sc is not None else (1 if abs(st[code]) > 100 else 0)), 1)
    for code in ("va_humidity", "humidity_value", "humidity_indoor", "humidity"):
        if isinstance(st.get(code), (int, float)):
            v = st[code]
            out["humidity"] = round(v / 10) if v > 100 else int(v)
            out["info"].append(f"%{out['humidity']} nem")
            break
    # Pil: yuzde ya da low/middle/high
    for code in ("battery_percentage", "va_battery", "battery_value", "residual_electricity"):
        if isinstance(st.get(code), (int, float)):
            out["battery"] = max(0, min(100, int(st[code])))
            break
    else:
        state = st.get("battery_state")
        if state in ("low", "middle", "high"):
            out["battery"] = {"low": 10, "middle": 50, "high": 90}[state]
            out["battery_text"] = {"low": "Düşük", "middle": "Orta", "high": "Dolu"}[state]
    if isinstance(st.get("doorcontact_state"), bool):
        out["info"].append("Açık" if st["doorcontact_state"] else "Kapalı")
        out["door_open"] = st["doorcontact_state"]
    # Hareket / insan varlik sensorleri
    motion = None
    if st.get("pir") in ("pir", "none"):
        motion = st["pir"] == "pir"
    elif st.get("presence_state") in ("presence", "none", "peaceful", "small_move", "large_move"):
        motion = st["presence_state"] != "none"
    elif isinstance(st.get("motion_state"), bool):
        motion = st["motion_state"]
    elif st.get("human_motion_state") in ("none", "small_move", "large_move", "presence"):
        motion = st["human_motion_state"] != "none"
    elif isinstance(st.get("presence_state"), str) or isinstance(st.get("human_motion_state"), str):
        motion = (st.get("presence_state") or st.get("human_motion_state")) not in ("none", "")
    elif dev.get("category") in ("pir", "hps") or any(
            c in ("pir", "presence_state", "motion_state", "human_motion_state") for c in dev.get("_sl_codes") or []):
        motion = False   # Smart Life durum degeri vermedi ama hareket sensoru: kart gorunsun, hareket MQTT ile gelir
    if motion is not None:
        out["motion"] = motion
        out["info"].append("Hareket var" if motion else "Hareket yok")
    # Kamera hareket olaylari: bu degerler her yeni harekette degisir
    out["_events"] = {c: st[c] for c in ("movement_detect_pic", "alarm_message", "doorbell_pic", "human_detect_pic")
                      if st.get(c) not in (None, "", "$")}
    im = _initiative_motion(st.get("initiative_message"))
    if im:
        out["_events"]["initiative_message"] = im
    out.update(parse_power(st))
    # Su deposu samandirasi: adinda samandira/depo/float gecen ya da sivi seviye sensoru (ywcgq)
    if dev.get("category") == "ywcgq" or any(w in lower_tr(out["name"]) for w in TANK_WORDS):
        out["tank"] = tank_state(st)
    # Hidrofor: adinda hidrofor/pompa gecen cihaz. Calisiyor mu: guc olcuyorsa > 20 W, yoksa anahtar acik mi
    if any(w in lower_tr(out["name"]) for w in PUMP_WORDS):
        # iki lamba: devrede = anahtar acik; calisiyor = motor elektrik cekiyor (> 20 W)
        p = out.get("power")
        out["pump"] = {"on": bool(out.get("on")),
                       "running": (p > 20) if isinstance(p, (int, float)) else None}
    # Kuyu: adinda "kuyu" gecen cihaz. Calisiyor: guc olcuyorsa > 20 W, yoksa anahtar acik
    if any(w in lower_tr(out["name"]) for w in WELL_WORDS):
        p = out.get("power")
        out["well"] = {"running": (p > 20) if isinstance(p, (int, float)) else bool(out.get("on"))}
    # Termosifon: acik mi, isitiyor mu (guc olcuyorsa > 100 W, yoksa anahtar acik)
    if any(w in lower_tr(out["name"]) for w in HEATER_WORDS):
        p = out.get("power")
        out["heater"] = {"on": bool(out.get("on")),
                         "heating": (p > 100) if isinstance(p, (int, float)) else bool(out.get("on"))}
    # Garaj kapisi: ozel kategori ya da adinda "garaj" gecen cihaz
    name_l = out["name"].lower().replace("İ", "i")
    if (dev.get("category") == "ckmkzq" or "garaj" in name_l or "garage" in name_l) and not garage_hidden(out["name"]) and is_koy(out["name"]):
        out["garage"] = True
        out["type"] = "Garaj kapısı"
        if isinstance(st.get("doorcontact_state"), bool):
            out["door_open"] = st["doorcontact_state"]
    return out


def parse_phase(raw):
    """Tuya enerji olcer 'phase_a' verisi: base64 icinde gerilim, akim, guc."""
    try:
        b = base64.b64decode(raw)
        if len(b) < 8:
            return {}
        return {"voltage": int.from_bytes(b[0:2], "big") / 10,
                "current": int.from_bytes(b[2:5], "big") / 1000,
                "power": int.from_bytes(b[5:8], "big")}  # W
    except Exception:  # noqa: BLE001
        return {}


WELL_WORDS = ("kuyu", "dalgic", "dalgıç")
HEATER_WORDS = ("termosif", "termosıf", "thermosif", "thermosıf", "şofben", "sofben", "boyler")
PUMP_WORDS = ("hidrofor", "hidrafor", "hydrophore", "pompa", "pump")
TANK_WORDS = ("şamandıra", "samandira", "şamandra", "float", "depo", "tank")


def tank_state(st):
    """Samandira / seviye sensorunden 'dolu mu' bilgisi. full: True / False / None (bilinmiyor)."""
    full, pct = None, None
    for code in ("liquid_level_percent", "liquid_level", "level_percent"):
        if isinstance(st.get(code), (int, float)):
            pct = max(0, min(100, int(st[code])))
            full = pct >= 90
            break
    if full is None:
        ls = st.get("liquid_state")
        if ls in ("upper_alarm", "full", "high"):
            full = True
        elif ls in ("lower_alarm", "normal", "low", "empty"):
            full = False
        elif st.get("watersensor_state") in ("alarm", "normal"):
            full = st["watersensor_state"] == "alarm"
        elif isinstance(st.get("doorcontact_state"), bool):
            # Reed'li samandira: su yukselince miknatis yaklasir, kontak kapanir (False) = dolu
            full = not st["doorcontact_state"]
            if CONFIG.get("samandira_ters"):
                full = not full
        else:
            for code in ("switch", "switch_1", "float_state"):
                if isinstance(st.get(code), bool):
                    full = st[code]
                    break
    raw = ", ".join(f"{k}={v}" for k, v in st.items() if not isinstance(v, (dict, list)))[:200]
    return {"full": full, "pct": pct, "raw": raw}


def parse_power(st):
    """Priz ve enerji analizorlerinden anlik guc (W), gerilim, akim ve toplam kWh."""
    p = {}
    if isinstance(st.get("cur_power"), (int, float)):
        p["power"] = st["cur_power"] / 10
    if isinstance(st.get("cur_voltage"), (int, float)):
        p["voltage"] = st["cur_voltage"] / 10
    if isinstance(st.get("cur_current"), (int, float)):
        p["current"] = st["cur_current"] / 1000
    if isinstance(st.get("add_ele"), (int, float)):
        p["energy"] = st["add_ele"] / 1000
    if isinstance(st.get("phase_a"), str):
        p.update({k: v for k, v in parse_phase(st["phase_a"]).items() if k not in p or k == "power"})
    if isinstance(st.get("total_power"), (int, float)) and "power" not in p:
        p["power"] = st["total_power"] / 1000
    if isinstance(st.get("forward_energy_total"), (int, float)):
        p["energy"] = st["forward_energy_total"] / 100
    return p


CACHE_SECONDS = 8          # (load_config'te config.json "tuya_poll_seconds" ile degisir, varsayilan 45)
HISTORY_POINTS = 1500      # enerji grafigi: en fazla bu kadar nokta
HISTORY_SECONDS = 3600     # grafik hep son 1 saati tutar
_cache = {"time": 0, "devs": None}
_history = collections.defaultdict(lambda: collections.deque(maxlen=HISTORY_POINTS))
_last_motion = {}          # cihaz id -> son hareket zamani
_last_events = {}          # kamera id -> son olay degerleri
_cam_log = collections.deque(maxlen=60)   # (zaman, kamera, {kod: deger}) son kamera olaylari
_seen_events = collections.defaultdict(lambda: collections.defaultdict(list))   # kamera id -> kod -> gorulmus degerler
CAMERA_MOTION_SECONDS = 90 # kamera hareketi bu kadar sure "hareket var" sayilir
CAM_BURST_WINDOW = 300     # bu sure icinde
CAM_BURST_COUNT = 3        # filtreli kamerada en az bu kadar alarm gelirse hareket say
CAM_FILTER_WORDS = ("security",)   # sadece bu kameraya filtre uygulanir
_cam_alarms = collections.defaultdict(list)


def demo_tick():
    """Demo modunda enerji analizorlerinin degerlerini oynat."""
    for d in DEMO_DEVICES:
        st = {s_["code"]: s_ for s_ in d["status"]}
        if "movement_detect_pic" in st and random.random() < 0.3:
            st["movement_detect_pic"]["value"] = str(time.time())
        if "cur_power" in st and "cur_current" in st:
            w = max(50, st["cur_power"]["value"] / 10 + random.randint(-250, 250))
            st["cur_power"]["value"] = int(w * 10)
            st["cur_current"]["value"] = int(w / 228 * 1000)
            if "add_ele" in st:   # 10 sn'lik tuketim (Wh -> sayac birimi: 1/1000 kWh)
                st["add_ele"]["value"] += max(1, round(w * 10 / 3600))


# --- gunluk / aylik tuketim (kWh) ve fiyat (TL) ------------------------------
ENERGY_LOG_PATH = os.path.join(HERE, "energy_log.json")
PRICE_PATH = os.path.join(HERE, "fiyat.json")
_energy_lock = threading.Lock()
ENERGY_CATS = ("zndb", "dlq")   # enerji analizorleri
# Mert'in verdigi mesken fiyatlari (TL/kWh). Cihaza ozel fiyat girilirse o kullanilir.
TARIFF = {"limit": 240, "low": 3.24, "high": 4.86}
TARIFF_PATH = os.path.join(HERE, "veri", "tarife.json")   # ekrandan degistirilen tarife (GitHub'a gitmez)
try:
    with open(TARIFF_PATH, encoding="utf-8") as _f:
        TARIFF.update({k: v for k, v in json.load(_f).items() if k in ("limit", "low", "high", "updated")})
except (OSError, ValueError):
    pass


def _load_json(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _save_json(path, data):
    # her is parcacigina ayri gecici dosya: ortak ".tmp" kullanilinca ayni anda yazan iki istek yarim dosya
    # birakiyordu, sonraki okuma bos donup gecmisi siliyordu (hidrofor kaydi, 2026-12-27)
    tmp = f"{path}.{threading.get_ident()}.tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


# --- Ayarlar: Mert'in yazdirdigi uyari / kurallar, tikla ac-kapat (Mert 2026-12-12) ---------------
# Tek liste: ayarlar sayfasi bunu gosterir, iki tablet de /api/ayarlar ile okur. Yeni kural eklenince buraya da eklenir.
# Kayit veri/ayarlar.json ({anahtar: true/false}); kayitta olmayan kural varsayilan olarak acik.
AYARLAR = [
    # (anahtar, grup, ad, aciklama)
    ("hareket_sensor", "Köy ekranı", "Hareket var uyarısı · sensörler",
     "Hareket sensörü bir şey görünce üstte kırmızı \"Hareket var\" yazısı (WC ve Burgaz insan sensörü zaten hariç)."),
    ("hareket_kamera", "Köy ekranı", "Hareket var uyarısı · kameralar",
     "Kamera hareket görünce kırmızı \"Hareket var\" yazısında kamera adı çıkar."),
    ("kamera_oto_canli", "Köy ekranı", "Hareket gören kamera kendiliğinden açılsın",
     "Hareket gören kamera canlı açılır (aynı anda en fazla 2), hareket bitince ya da en geç 1 dakikada kapanır. Aynı kamera 10 dakika geçmeden yeniden açılmaz."),
    ("kanarya", "Köy ekranı", "Kanarya uyarısı",
     "Kanarya kamerası 4 günden fazla hareket görmezse sarı \"Kanaryalara bakılmadı\" yazısı."),
    ("don", "Köy ekranı", "Don uyarısı",
     "Hava 1° ve altındayken kuyu, hidrofor ya da sulama vanası açıksa mavi uyarı ve Kapat düğmesi."),
    ("kesinti", "Köy ekranı", "Elektrik / internet kesintisi şeridi",
     "Bir evde elektrik ya da internet gidince turuncu şerit."),
    ("kuyu_serit", "Köy ekranı", "Kuyu çalışıyor şeridi",
     "Kuyu çalışırken mavi \"çalışıyor\" şeridi ve süresi."),
    ("kuyu_30dk", "İki ekran", "Kuyu 30 dakikayı geçti uyarısı",
     "Kuyu 30 dakikadan uzun çalışınca kırmızı uyarı (köy şeridinde, Burgaz'da üstte ve ekran koruyucuda)."),
    ("voltaj", "İki ekran", "Voltaj uyarısı",
     "Voltaj 210'un altına ya da 230'un üstüne çıkınca kırmızı yazı ve ünlem."),
    ("gece_kapi", "Burgaz ekranı", "Gece kapı alarmı",
     "01:00–07:00 arası Burgaz kapısı açılırsa tam ekran kırmızı uyarı ve ses."),
    ("yuksek_akim", "Burgaz ekranı", "Yüksek akım uyarısı",
     "Ekran koruyucuda, analizör 20 A'nın üstünde akım çekerse uyarı."),
    ("hatirlatma", "Burgaz ekranı", "Hatırlatma uyarıları",
     "Zamanı gelen hatırlatmalar üstte turuncu kutu olarak çıkar (liste yine durur)."),
    ("suluk_uyari", "Telefon", "Kanarya suyu azalıyor",
     "Günde bir okunan suluklardan biri %25 ve altına inince telefona bildirim."),
    ("araba_koy", "Arka plan", "Araba köye varınca haber ver",
     "Arabadaki SmartTag köyde görününce telefona bildirim."),
    ("araba_hareket", "Arka plan", "Araba hareket edince haber ver",
     "Araba park ettiği yerden uzaklaşınca ilk harekette bir kez bildirim gelir, park edince yeniden kurulur. Varsayılan kapalı."),
    ("araba_yer", "Arka plan", "Araba kayıtlı bir yere varınca haber ver",
     "Telefondaki Arabam sayfasında \"Yerlerim\" listesinde zili açık olan yerler için bildirim gelir."),
    ("araba_ev", "Arka plan", "Araba evden ayrılınca haber ver",
     "Arabadaki SmartTag evden uzakta iki kez görününce telefona bildirim."),
    ("araba_kopuk", "Arka plan", "Samsung girişi düşünce haber ver",
     "SmartTag'ın yeri artık okunamıyorsa telefona bildirim."),
    ("su_bekci", "Arka plan", "Müdür patlak boruda hidroforu kapatsın",
     "Köyde bir saattir kimse yokken ve sulama kapalıyken hidrofor 5 dakikadan uzun çalışırsa haber verir, 3 dakika sonra kapatır. Kapalıyken sadece haber verir."),
    ("kuyu_bekci", "Arka plan", "Müdür kaçakta kuyuyu kapatsın",
     "Köyde bir saattir kimse yokken depo normalin iki katı sürede dolmazsa ya da doluyken kuyu durmazsa haber verir, 3 dakika sonra kapatır. Normal süreyi kendi öğrenir."),
    ("don_bekci", "Arka plan", "Müdür donda hidroforu ve kuyuyu kapatsın",
     "Hava 20 dakika boyunca 0° ve altındayken köyde bir saattir kimse yoksa haber verir, 3 dakika sonra ikisini de kapatır. Kendisi açmaz, don geçince haber verir."),
    ("mudur_sulama", "Arka plan", "Müdür sulama süresini uzatabilsin",
     "Haziran-eylül: bahçıvan bir bölgede sararma yazarsa müdür o bölgenin program süresini 3 günde bir en çok 10 dakika uzatır, toplam 30 dakikayı ve programın yarısını geçemez. Her uzatmada haber verir."),
    ("mudur_kamera", "Arka plan", "Müdür kamera yanlışını düzeltsin",
     "Aynı kamera aynı yerdeki çalıyı ya da eşyayı tekrar tekrar insan, kedi ya da köpek sanarsa müdür orayı öğretir, bir daha saymaz. Başka yerde görülen insan yine bildirilir. Her düzeltmede haber verir, 30 gün sonra kendiliğinden kalkar."),
    ("mudur_bildirim", "Telefon", "Müdürün akşam özeti",
     "Müdür ajan her akşam bütün ajanların yazdıklarını okur, tek özet olarak telefona yollar."),
    ("bahce_bildirim", "Telefon", "Bahçıvanın önerileri",
     "Haziran-eylül arası bahçıvan ajan çimde sararma görürse ya da sulamayı değiştirmek gerekirse telefona yazar."),
    ("odeme_bildirim", "Telefon", "Ödeme hatırlatmaları",
     "Notlar > Ödemelerim: vergi, sigorta, muayene, fatura son günü yaklaşınca sabah 09:00'da telefona bildirim."),
    ("asi_bildirim", "Telefon", "Aşı hatırlatmaları",
     "Notlar > Aile notlarım: çocuğun aşısına 1 hafta kala ve gününde sabah 09:00'da telefona bildirim. Yapıldı denmezse haftada bir tekrar."),
    ("koy_bos_akim", "İki ekran", "Köyde kimse yok ama akım çekiliyor",
     "Köyde 2 saattir hareket sensörleri bir şey görmediyse ve köy analizörü 10 A'nın üstündeyse uyarı (Tamam deyince o seferlik susar)."),
    ("sulama_kapanmadi", "Arka plan", "Süreli sulama kapanmazsa bildirim",
     "Telefondan dakika yazarak açtığın sulama süresi dolunca kapatılamazsa bildirim gelir."),
    ("sulama_program", "Arka plan", "Haftalık sulama programı",
     "Telefonda Sulama sayfasındaki programlar bölgeleri kendiliğinden açar, aralık bitince kapatır. Kapatırsan hiçbir program su açmaz."),
    ("sulama_engel", "Arka plan", "Sulamada çalışma engeli (kamera)",
     "Program saatinde bölgenin kamerasına bakılır; seçtiğin alanda insan ya da malzeme varsa sulama ertelenir. Bölgede açtıysan sulama sürerken insan gelince de su durur. Kapatırsan bakmadan açar."),
    ("sulama_ertele", "Arka plan", "Sulama ertelenince bildirim",
     "Kamera engeli yüzünden sulama ertelenince ya da yarıda durunca, sonra başlayınca ya da o gün atlanınca bildirim gelir."),
    ("sulama_acilmadi", "Arka plan", "Sulama programı açılamazsa bildirim",
     "Program saatinde vana 4 denemede açılmazsa (yaklaşık 3 dakika) bildirim gelir."),
    ("sulama_hidrofor", "İki ekran", "Sulama açık ama hidrofor çalışmıyor",
     "Köyde bir sulama vanası açıkken hidrofor 1 dakika boyunca 100 W'ın altında kalırsa uyarı (Çit boyu ve Ev musluğu hariç)."),
    ("planli_kesinti_koy", "Köy ekranı", "Planlı elektrik kesintisi · Turgutbey",
     "TREDAŞ'ın planlı kesinti listesinde Turgutbey geçiyorsa önümüzdeki 7 gün için uyarı (kesinti.com.tr, saatte bir bakılır)."),
    ("planli_kesinti_burgaz", "Burgaz ekranı", "Planlı elektrik kesintisi · Lüleburgaz ev",
     "TREDAŞ'ın planlı kesinti listesinde evin mahallesi geçiyorsa önümüzdeki 7 gün için uyarı."),
    ("salon_kamera_ses", "Burgaz ekranı", "Salon kamerası hareket sesi",
     "Salon kamerası penceresi açıkken kamera hareket görürse kısık, kısa bir \"ding-dong\" çalar (en fazla 30 sn'de bir)."),
    ("hava_uyari", "İki ekran", "Hava uyarısı (don, fırtına, yoğun yağış, kar)",
     "Yarın Lüleburgaz'da don (0° ve altı), fırtına (60 km/sa üstü), yoğun yağış (15 mm üstü) ya da kar bekleniyorsa akşam 16:00'dan sonra uyarı; sabah 12:00'ye kadar o günün uyarısı."),
    ("banyo_isitici_zaman", "Arka plan", "Banyo ısıtıcı · hafta içi 07:00 aç, 07:07 kapat",
     "Pazartesi-Cuma sabah 07:00'de adında \"banyo\" geçen ısıtıcıyı açar, 07:07'de kapatır. Telefondaki kaydırmalı tuşla da açılıp kapanır. Varsayılan kapalı."),
    ("banyo_aksam", "Arka plan", "Banyo ısıtıcı · akşam 18:15-18:45 banyoda hareket olunca aç, 7 dk sonra kapat",
     "Her gün akşam 18:15 ile 18:45 arasında banyo hareket sensörü birini görürse (son 5 dakikada) adında \"banyo\" geçen ısıtıcıyı açar, 7 dakika sonra kapatır. Sensör bulunamazsa 18:15'te açar. Telefondaki kaydırmalı tuşla da açılıp kapanır. Varsayılan kapalı."),
    ("giris_onay", "Arka plan", "Yeni cihaz girişine onay iste",
     "Daha önce girmemiş bir telefon ya da bilgisayar PIN'i doğru yazsa bile bekler, telefonuna bildirim gelir, sen onaylamadan giremez. Kapalıyken sadece PIN yeter."),
    ("nobetci", "Arka plan", "Laptop nöbetçisi",
     "Laptopta ağa açık yeni bir kapı, kendiliğinden başlayan yeni bir kayıt, şüpheli program ya da dışarı çok fazla giden veri görülünce telefona bildirim. Sadece bakar, bir şeyi durdurmaz."),
    ("kettle_gece", "Arka plan", "Kettle gece koruması (01:00-07:00)",
     "Gece 01:00 ile 07:00 arasında Burgaz kettle prizi 15 dakika boyunca 100 W üstü çekerse ve mutfak hareket sensörü son 15 dakikada kimseyi görmediyse priz kapatılır. Telefondaki kaydırmalı tuşla da açılıp kapanır. Varsayılan kapalı."),
    # Mert 2026-12-27: "kamera bildirimlerini kapatirsam rapora da gelmez mi" -> bildirim ile izleme ayri ayar
    ("kamera_tanima", "Arka plan", "Kameraları izle (rapor, olay listesi)",
     "Bir kamera hareket görünce laptop 3 kareye bakar; görülen insan, kedi, köpek kamera olaylarına ve rapora yazılır. Salon kamerası hariç. Kapatılırsa rapor, kümes ışığı ve garaj kapısı takibi de durur."),
    ("kayit_usb", "Arka plan", "Bütün kamera kayıtları 500 GB SSD'de",
     "Köydeki bütün kameraların kayıtları 500 GB'lık USB SSD'ye yazılır, 5 gün saklanır. Disk çıkarılırsa kayıt laptopta sürer, takılınca oraya taşınır. Diskteki öteki dosyalara dokunulmaz."),
    ("kanarya_kayit", "Arka plan", "Kanarya kamerasını sürekli kaydet",
     "Kapalıyken kanarya kamerası laptopa kaydedilmez, geriye dönüp izlenemez. Canlı izleme, su seviyesi, hareket uyarısı ve kişi tanıma yine çalışır."),
    ("guvercin_izle", "Arka plan", "Güvercinlere en son ne zaman bakıldı",
     "Güvercin kamerası kaydedilir, kayıtlar 5 gün saklanır. Laptop bu kayıtta insan arar ve en son görülen günü telefonda Köy sayfasına yazar. Bu kameradan telefona bildirim gelmez. Kapatılırsa kayıt ve insan arama durur."),
    ("xiaomi_kayit", "Arka plan", "Köydeki 3 Xiaomi kamerasını sürekli kaydet",
     "Evin kamelya girişi, Kümes önü çimler ve Ev arka giriş kameraları sürekli kaydedilir, en fazla 5 gün saklanır. Diskte yer azalırsa önce bunların en eski kayıtları silinir. Kapatılırsa bu kameralarda insan ve hayvan algılama da durur."),
    ("kamera_bildirim", "Arka plan", "Kameralarda insan, kedi, köpek bildirimi",
     "Kamerada insan, kedi ya da köpek görülünce telefona bildirim gider (aynı kamera ve aynı şey için 10 dakikada bir). Kapatılırsa sadece bildirim gelmez, rapor ve olay listesi sürer. \"Kameraları izle\" açık olmalı."),
    ("yuz_tanima", "Arka plan", "Yüz tanıma denemesi · Evin kamelya girişi",
     "Kameralar sayfasından fotoğrafını eklersen, bu kamera insan görünce laptop kayıtta yüzüne bakar ve tanırsa bildirir. Fotoğraf saklanmaz, yüzün sayısal izi sadece laptopta durur. Başkalarının yüzünden hiçbir şey saklanmaz. Kapı açmaz."),
    ("koyde_sus", "Arka plan", "Ben köydeyken insan görüldü bildirimi gelmesin",
     "Arabandaki Samsung etiketi köydeyken kameraların \"insan görüldü\" bildirimi telefona gelmez. Kedi, köpek, araç ve garaj kapısı bildirimleri gelir; insan yine olay listesine ve rapora saatiyle yazılır. Köyün yeri Konum > Arabam sayfasındaki \"Burası köy\" ile öğretilir."),
    ("kumes_isik", "Arka plan", "Kümeste insan görülünce projektörler · 23:00-06:00",
     "Gece 23:00 ile 06:00 arasında kümes kamerasının canlı görüntüsünde insan görülürse kümes projektörü 1 ve 2 yanar, insan 2 dakika görünmeyince söner. Zaten açık olan projektöre dokunmaz. \"Kameraları izle\" açık olmalı."),
    ("garaj_isik", "Arka plan", "Garaj açılınca bahçe ampulü kırmızı · hava karanlıkken",
     "Hava karanlıkken (gün batımından yaklaşık 20 dakika sonra başlar, sabah aydınlanınca biter; yaz kış kendi ayarlanır) köy garaj kapısı ekrandan ya da telefondan açılınca Bahçe RGB ampulü 30 saniye kırmızı yanar, sonra sarı %100 yanık kalır."),
    ("yedek_not", "Burgaz ekranı", "Fotoğraf yedeği sorun notu",
     "Her gün yedeklere bakan ajan bir sorun bulursa Burgaz ekranına not düşer."),
    ("garaj_kapi_bildirim", "Arka plan", "Köy garaj kapısı açıldı / kapandı bildirimi",
     "Garaj kapısı açılınca, kapanınca, 10, 30, 60 dakika açık kalınca ve araba geçince telefona bildirim gelir. Kapatılırsa sadece bildirim gelmez, rapora yazılmaya devam eder."),
    ("koy_canli", "Köy ekranı", "Köy görselinde gerçek arabalar ve insanlar",
     "Bahçe kamerası araba yolunda gri ya da beyaz araba görürse görselde o yere araba konur, yoksa yol boş görünür. Görülen insanlar durdukları yerde figür olarak gösterilir, kim oldukları tanınmaz. Gece gelen arabanın rengi sabah belli olur. \"Kameraları izle\" açık olmalı."),
    ("koy_iz", "Arka plan", "Köyde yürünen güzergahı yaz",
     "Bahçe, Kamelya ve Kümes önü kameralarının gördüğü kişinin yeri laptopa yazılır, 7 gün saklanır. Fotoğraf ya da kim olduğu yazılmaz. \"Köy görselinde gerçek arabalar ve insanlar\" açık olmalı."),
    ("garaj_kapi", "Arka plan", "Köy garaj kapısını izle",
     "Kümes kamerasının canlı görüntüsünde garaj kapısı izlenir; açılma, kapanma ve geçen araba uygulamaya ve rapora yazılır. Gece de çalışır; gece görüntü siyah beyaz olduğu için arabanın rengi yazılmaz. \"Kameraları izle\" açık olmalı."),
    ("burcin_duzen", "Arka plan", "Burçin'in fotoğraflarını tek klasörde topla",
     "Telefonundan gelen fotoğraflar \"Fotoğraflar\", videolar \"Videolar\" klasörüne konur, yeniden eskiye sıralanır. Hiçbir fotoğraf silinmez; yarıda kesilen gönderimin artığı, sağlamı duruyorsa temizlenir."),
    ("komut_kapi", "Telefon", "Başka ekrandan kapı açılırsa bildir",
     "Köy ekranı, Burgaz ekranı ya da annemlerin uygulamasından bir kapı veya garaj açılınca telefona hemen bildirim gelir. Kendi telefon uygulamandan açtıkların gelmez. Tuya uygulamasından ya da kumandadan açılanları Evim göremez."),
    ("komut_bildirim", "Telefon", "Başka ekrandan ışık, priz, sulama açılıp kapanırsa bildir",
     "Köy ekranı, Burgaz ekranı ya da annemlerin uygulamasından verilen komutlar 15 saniye toplanıp tek bildirim olarak gelir. Kendi telefon uygulamandan bastıkların ve otomatik kurallar gelmez."),
    ("koy_telefon_sessiz", "Telefon", "Köy telefonu susarsa bildir",
     "Köydeki kamera telefonundan 10 dakika haber gelmezse ya da Tailscale'i 20 dakika açılamazsa telefona bir kez bildirim gelir, geri gelince de haber verir."),
    ("koy_telefon_onar", "Arka plan", "Köy telefonunun Tailscale'ini kendi düzelt",
     "Telefon çalışıyor ama Tailscale'den ulaşılamıyorsa Evim 5 dakika sonra telefona \"düzelt\" emri yollar: Tailscale kapanıp açılır, kamera programı yeniden başlar. En fazla yarım saatte bir."),
    ("yarim_foto", "Arka plan", "Telefondan yarım gelen fotoğrafları ayır",
     "Bağlantı koparsa FolderSync fotoğrafı laptopta boş ya da yarım bırakır ve bir daha göndermez. Bunlar saatte bir klasörden ayrılır, telefon sonraki eşitlemede yeniden gönderir. Yarım dosya, sağlamı gelene kadar silinmez."),
    ("bebek_izleme", "Arka plan", "Salon kamerası bebek izleme",
     "Açıkken laptop salon kamerasını sürekli açık tutar ve 5 saniyede bir bakar (kayıt yok, kareler sadece bellekte). Bebek 2 dakika kıpırdamazsa \"Bebek uyudu\", sakinken en ufak kıpırtıda \"Bebek kıpırdadı\" (uyuyorsa \"Bebek uyandı\") bildirimi. Varsayılan kapalı."),
    ("ev_soguk", "Arka plan", "Burgaz ev soğuk uyarısı",
     "Burgaz salon ya da yatak odası derecesi 5 dakika boyunca sınırın altında kalırsa telefona \"Ev soğuk\" bildirimi (sınırlar telefondan yazılır: salon 23°, yatak odası 22°). 0,5° ısınınca yeniden kurulur."),
    ("kamera_filtre", "Arka plan", "Security kamerası yanlış alarm süzgeci",
     "Adında \"security\" olan kamera 5 dakikada en az 3 alarm verirse hareket sayılır. Kapatılırsa her alarm hareket sayılır."),
]
AYAR_KEYS = {a[0] for a in AYARLAR}


def _ayar_path():
    return os.path.join(DATA_DIR, "ayarlar.json")


AYAR_VARSAYILAN_KAPALI = {"banyo_isitici_zaman", "kettle_gece", "banyo_aksam", "bebek_izleme", "araba_hareket", "kanarya_kayit"}   # kendiliginden cihaz acan kurallar: Mert acana kadar kapali


def ayarlar():
    kayit = _load_json(_ayar_path()) or {}
    return {k: (kayit.get(k) is True if k in AYAR_VARSAYILAN_KAPALI else kayit.get(k, True) is not False) for k in AYAR_KEYS}


def ayar(key):
    return ayarlar().get(key, key not in AYAR_VARSAYILAN_KAPALI)


# 1 saatlik grafik verisi dakikada bir diske yazilir: guncelleme / yeniden baslama sonrasi grafik bosalmasin
HISTORY_PATH = os.path.join(HERE, "veri", "grafik.json")
_hist_saved = {"t": 0}


def _save_history(now):
    if now - _hist_saved["t"] < 60:
        return
    _hist_saved["t"] = now
    try:
        os.makedirs(os.path.dirname(HISTORY_PATH), exist_ok=True)
        _save_json(HISTORY_PATH, {k: list(v) for k, v in _history.items()})
    except Exception:  # noqa: BLE001
        pass


def _load_history():
    data = _load_json(HISTORY_PATH) or {}
    cut = time.time() - HISTORY_SECONDS
    for k, pts in data.items():
        if isinstance(pts, list):
            _history[k].extend(p for p in pts if isinstance(p, list) and p and p[0] >= cut)


_load_history()
_energy_log = _load_json(ENERGY_LOG_PATH)
_prices = _load_json(PRICE_PATH)        # cihaz id -> TL/kWh
_energy_saved = [0.0]


def track_energy(d, now):
    """Sayac (toplam kWh) artisini gune ve aya ekler. Sayac yoksa anlik gucten hesaplar."""
    if d.get("category") not in ENERGY_CATS:
        return
    lt = time.localtime(now)
    day, month = time.strftime("%Y-%m-%d", lt), time.strftime("%Y-%m", lt)
    with _energy_lock:
        e = _energy_log.setdefault(d["id"], {"day": day, "month": month, "today": 0.0, "month_kwh": 0.0})
        if e.get("day") != day:
            e["yesterday"] = round(e.get("today", 0.0), 3)
            e.update(day=day, today=0.0)
        if e.get("month") != month:
            e["last_month"] = round(e.get("month_kwh", 0.0), 3)
            e.update(month=month, month_kwh=0.0)
        delta = 0.0
        total = d.get("energy")
        if isinstance(total, (int, float)):
            last = e.get("last_total")
            if isinstance(last, (int, float)):
                delta = total - last if total >= last else total   # sayac sifirlandiysa
                if delta > 100:                                    # mantiksiz sicrama: yok say
                    delta = 0.0
            e["last_total"] = total
        elif d.get("online") and isinstance(d.get("power"), (int, float)):
            last_t = e.get("last_t")
            if last_t:
                dt = min(now - last_t, 300)                        # uzun bosluklari sayma
                delta = max(d["power"], 0) * dt / 3600000
        e["last_t"] = now
        e["today"] = e.get("today", 0.0) + delta
        e["month_kwh"] = e.get("month_kwh", 0.0) + delta
        e.setdefault("months", {})[month] = round(e["month_kwh"], 3)   # ay ay arsiv (yillik ekran icin)
        # Fatura donemi (Mert 2026-12-07, Burgaz: her ayin 5'inden 5'ine). Normal gun/ay hesabindan ayri tutulur.
        days = e.setdefault("days", {})   # gun gun arsiv (son ~400 gun), fatura gunu degisirse yeniden hesap icin
        days[day] = round(e["today"], 3)
        for old_day in sorted(days)[:-400]:
            days.pop(old_day)
        bstart = bill_period_start(lt)
        if e.get("bill_start") and not e["bill_start"].endswith(f"-{BILL_DAY:02d}"):
            # fatura gunu degisti (15 -> 5): eski donemi at, yeni donemleri elde olanla yeniden kur
            e.pop("bills", None)
            since = sum(v for k, v in days.items() if k >= bstart)
            if min(days) <= bstart:
                pass   # gunluk kayit yeterli
            elif bstart[:7] == month:   # gunluk kayit yok: bu ayin toplamini gunlere orantila
                done = lt.tm_mday - 1 + (lt.tm_hour * 60 + lt.tm_min) / 1440
                since = e["month_kwh"] * max(done - (BILL_DAY - 1), 0) / done if done > 0 else 0.0
            prev_start = bill_period_start(time.localtime(time.mktime(time.strptime(bstart, "%Y-%m-%d")) - 86400))
            e["bills"] = {prev_start: round(max(e.get("bill_kwh", 0.0) - since, 0.0), 3)}
            e["bill_kwh"], e["bill_start"] = since - delta, bstart
        if e.get("bill_start") != bstart:
            if e.get("bill_start"):
                e.setdefault("bills", {})[e["bill_start"]] = round(e.get("bill_kwh", 0.0), 3)
                e["bill_kwh"] = 0.0
            else:   # ilk kez: donem basindan beri sayilmis aylari ekle (kayitlar 2026-11-29'da basladi)
                e["bill_kwh"] = sum(v for m, v in (e.get("months") or {}).items() if m >= bstart[:7] and m != month) \
                    + e.get("month_kwh", 0.0) - delta
            e["bill_start"] = bstart
        e["bill_kwh"] = e.get("bill_kwh", 0.0) + delta
        ev = burgaz_analizor_mu(d)
        d["bill"] = ev_fatura(d["id"], e, lt) if ev else bill_info(d["id"], e, lt)
        d["kwh_today"] = round(e["today"], 2)
        d["kwh_month"] = round(e["month_kwh"], 2)
        if "yesterday" in e:
            d["kwh_yesterday"] = e["yesterday"]
        if d["id"] in _prices:
            d["price"] = _prices[d["id"]]
        else:
            # Mesken tarifesi: ayda 240 kWh'ye kadar dusuk, ustu yuksek fiyat
            low = e["month_kwh"] <= TARIFF["limit"]
            d["price"] = TARIFF["low"] if low else TARIFF["high"]
            d["tariff"] = {"limit": TARIFF["limit"], "left": round(max(TARIFF["limit"] - e["month_kwh"], 0), 1),
                           "low": low}
            if ev:   # Burgaz ev: gercek faturadaki gibi, sadece siniri asan kisim yuksek fiyat
                d["month_tl"] = round(ev_tutar(d["id"], e["month_kwh"], 30), 2)
        if now - _energy_saved[0] > 60:
            _energy_saved[0] = now
            try:
                _save_json(ENERGY_LOG_PATH, _energy_log)
            except OSError:
                pass


BILL_DAY = 5   # Mert 2026-12-07: fatura her ayin 5'inden 5'ine (once yanlislikla 15 demisti)


def bill_period_start(lt):
    """Icinde bulunulan fatura doneminin baslangic gunu (YYYY-MM-15)."""
    y, m = lt.tm_year, lt.tm_mon
    if lt.tm_mday < BILL_DAY:
        y, m = (y - 1, 12) if m == 1 else (y, m - 1)
    return f"{y:04d}-{m:02d}-{BILL_DAY:02d}"


def bill_info(device_id, e, lt):
    import datetime as _dt
    start = _dt.date.fromisoformat(e["bill_start"])
    end = _dt.date(start.year + (start.month == 12), start.month % 12 + 1, BILL_DAY)
    today = _dt.date(lt.tm_year, lt.tm_mon, lt.tm_mday)
    days, passed = (end - start).days, (today - start).days + (lt.tm_hour * 60 + lt.tm_min) / 1440
    kwh = e.get("bill_kwh", 0.0)
    est = kwh / passed * days if passed >= 2 else None    # ilk 2 gun tahmin yapma
    prev = sorted((e.get("bills") or {}).items())[-1:] or None
    def _end(st):
        s0 = _dt.date.fromisoformat(st)
        return _dt.date(s0.year + (s0.month == 12), s0.month % 12 + 1, BILL_DAY).isoformat()
    # son 12 kapanmis donem (en yenisi ustte) - Burgaz "ay ay faturalar" ekrani
    # Evim'in kendi kaydi oncelikli; olmayan eski donemler Tuya'nin gunluk istatistiginden (varsa)
    closed = {st: (k, "tuya") for st, k in tuya_bill_periods(device_id).items() if st < e["bill_start"] and k > 0}
    closed.update({st: (k, (e.get("bill_src") or {}).get(st, "evim")) for st, k in (e.get("bills") or {}).items()})
    history = [{"start": st, "end": _end(st), "kwh": round(k, 2), "tl": round(month_cost(device_id, k), 2), "src": src}
               for st, (k, src) in sorted(closed.items(), reverse=True)[:12]]
    return {"start": start.isoformat(), "end": end.isoformat(), "kwh": round(kwh, 2), "tl": round(month_cost(device_id, kwh), 2),
            "days_left": (end - today).days, "est_kwh": round(est, 1) if est else None,
            "est_tl": round(month_cost(device_id, est), 0) if est else None,
            "prev": {"start": prev[0][0], "kwh": prev[0][1], "tl": round(month_cost(device_id, prev[0][1]), 2)} if prev else None, "history": history}


# --- Burgaz ev elektrik faturasi: gercek sayac okuma tarihleri (Mert 2026-12-26, faturasi 3 Aralik'ta kesildi) ---
# Koy analizoru bu hesaba girmez, onun kendi "kesim tarihi" ayri (koy_since).
# Yeni fatura gelince tarih Burgaz ekranindaki fatura penceresinden girilir (veri/fatura_okuma.json: {"tarih": kWh ya da null}).
# Bilinen son okumadan sonrasi icin ayni gunle birer ay ilerlenir; gercek tarih girilince o tarih gecerli olur.
EV_OKUMA = ("2026-11-05", "2026-12-03")
EV_OKUMA_PATH = os.path.join(HERE, "veri", "fatura_okuma.json")
EV_OKUMA_YAKIN = 12   # gun: bu kadar yakin iki tarih ayni fatura sayilir
_ev_okuma = _load_json(EV_OKUMA_PATH)


def burgaz_analizor_mu(d):
    """burgaz_analizor() ile ayni ad kurali; cihaz listesi kurulurken de cagrilabilir."""
    t = _tr_ascii(d.get("name") or "")
    return (d.get("category") in ENERGY_CATS and "bahce" not in t and not is_koy(d.get("name") or "")
            and ("evim" in t or "burgaz" in t or "ev" in re.split(r"[^a-z0-9]+", t)))


def ev_tutar(device_id, kwh, gun):
    """Faturadaki hesap: gun basina 8 kWh (ayda 240) dusuk fiyat, sadece ustu yuksek fiyat."""
    if device_id in _prices:
        return kwh * _prices[device_id]
    dusuk = min(kwh, TARIFF["limit"] / 30 * gun)
    return dusuk * TARIFF["low"] + (kwh - dusuk) * TARIFF["high"]


def _gun_farki(a, b):
    import datetime
    return (datetime.date.fromisoformat(b) - datetime.date.fromisoformat(a)).days


def _gun_var(tarih):
    import calendar
    return int(tarih[8:]) <= calendar.monthrange(int(tarih[:4]), int(tarih[5:7]))[1]


def _bir_ay_sonra(tarih):
    import calendar
    y, m, g = (int(x) for x in tarih.split("-"))
    y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return f"{y:04d}-{m:02d}-{min(g, calendar.monthrange(y, m)[1]):02d}"


def ev_okumalar(bugun):
    """Okuma tarihleri (eskiden yeniye): girilenler + sonrasi icin aylik tahmin. Son eleman = suren donemin tahmini sonu."""
    girilen = sorted(_ev_okuma)
    t = sorted(girilen + [k for k in EV_OKUMA if all(abs(_gun_farki(k, g)) > EV_OKUMA_YAKIN for g in girilen)])
    while t[-1] <= bugun:
        t.append(_bir_ay_sonra(t[-1]))
    return t


def ev_fatura(device_id, e, lt):
    """bill_info ile ayni alanlar, ama donemler gercek okuma tarihleri arasinda. Okuma gunu yeni doneme sayilir."""
    import datetime
    bugun = time.strftime("%Y-%m-%d", lt)
    gunler = e.get("days") or {}
    ilk = min(gunler, default="9999")
    okuma = ev_okumalar(bugun)
    # eski kayitlar ayin 5'inden 5'ine: Evim'in arsivi, yoksa Tuya istatistigi
    eski = {k: (v, "tuya") for k, v in tuya_bill_periods(device_id).items() if v > 0}
    eski.update({k: (v, (e.get("bill_src") or {}).get(k, "evim")) for k, v in (e.get("bills") or {}).items()})

    # gunluk kaydi olmayan gunler (kayit 7 Aralik'ta basladi): o ayin toplamindan kalan, eksik gunlere esit bolunur
    aylar, eksik = e.get("months") or {}, {}
    for m in sorted(aylar)[1:]:   # ilk ay yarim sayildi, ondan cikarim yapilmaz
        yok = [k for k in (f"{m}-{g:02d}" for g in range(1, 32)) if _gun_var(k) and k <= bugun and k not in gunler]
        kalan = aylar[m] - sum(v for k, v in gunler.items() if k[:7] == m)
        eksik.update({k: max(kalan, 0.0) / len(yok) for k in yok})
    ilk = min([ilk, *eksik])

    def topla(a, b):
        return sum(v for k, v in {**eksik, **gunler}.items() if a <= k < b)

    gecmis = []
    for a, b in zip(okuma[:-2], okuma[1:-1]):
        yakin = min((k for k in eski if abs(_gun_farki(k, a)) <= EV_OKUMA_YAKIN), key=lambda k: abs(_gun_farki(k, a)), default=None)
        if _ev_okuma.get(b):
            kwh, src = _ev_okuma[b], "fatura"
        elif ilk <= a:
            kwh, src = topla(a, b), "evim"
        elif yakin:   # gunluk kayit eksik: 5'inden 5'ine toplami okuma tarihlerine kaydir
            kwh, src = eski[yakin]
            son = _bir_ay_sonra(yakin)
            kwh += topla(a, yakin) + topla(son, b) - topla(b, son)
            kwh = max(kwh, 0.0)
        else:
            continue
        gecmis.append((a, b, kwh, src))
    for k, (v, src) in eski.items():
        if k < okuma[0] and _gun_farki(k, okuma[0]) > EV_OKUMA_YAKIN:
            gecmis.append((k, min(_bir_ay_sonra(k), okuma[0]), v, src))
    history = [{"start": a, "end": b, "kwh": round(k, 2), "tl": round(ev_tutar(device_id, k, _gun_farki(a, b)), 2), "src": src}
               for a, b, k, src in sorted(gecmis, reverse=True)[:12]]
    bas, son = okuma[-2], okuma[-1]
    gun = _gun_farki(bas, son)
    gecen = _gun_farki(bas, bugun) + (lt.tm_hour * 60 + lt.tm_min) / 1440
    kwh = topla(bas, "9999")
    est = kwh / gecen * gun if gecen >= 2 else None
    return {"start": bas, "end": son, "kwh": round(kwh, 2), "tl": round(ev_tutar(device_id, kwh, gun), 2),
            "days_left": _gun_farki(bugun, son), "est_kwh": round(est, 1) if est else None,
            "est_tl": round(ev_tutar(device_id, est, gun), 0) if est else None,
            "tahmini_bas": bas not in EV_OKUMA and bas not in _ev_okuma,
            "prev": {k: history[0][k] for k in ("start", "kwh", "tl")} if history else None, "history": history}


_day_stats = {}   # cihaz id -> (zaman, {"2026-01-05": kWh}, hata)


def _fetch_day_stats(device_id):
    """Tuya'nin gunluk tuketim istatistigi, son ~13 ay (aylik parcalar halinde)."""
    import datetime as _dt
    today = _dt.date.today()
    out, err = {}, None
    for code in ("add_ele", "forward_energy_total"):
        y, m = today.year - 1, today.month
        while (y, m) <= (today.year, today.month):
            a = _dt.date(y, m, 1)
            y2, m2 = (y + 1, 1) if m == 12 else (y, m + 1)
            b = min(_dt.date(y2, m2, 1) - _dt.timedelta(days=1), today)
            try:
                res = cloud.request("GET", f"/v1.0/devices/{device_id}/statistics/days?code={code}"
                                           f"&start_day={a:%Y%m%d}&end_day={b:%Y%m%d}")
                for k, v in ((res or {}).get("days") or {}).items():
                    try:
                        out[f"{k[:4]}-{k[4:6]}-{k[6:8]}"] = float(v)
                    except (TypeError, ValueError):
                        pass
            except Exception as e:  # noqa: BLE001
                err = str(e)
                if (y, m) == (today.year - 1, today.month):
                    break   # ilk istekte hata: bu kod desteklenmiyor
            y, m = y2, m2
        if any(out.values()):
            err = None
            break
        out = {}
    _day_stats[device_id] = (time.time(), out, err)


def tuya_bill_periods(device_id):
    """Tuya gunluk verisinden fatura donemi toplamlari {"2026-05-05": kWh}. Arkada 12 saatte bir yenilenir."""
    if DEMO or cloud is None:
        return {}
    hit = _day_stats.get(device_id)
    if not hit or time.time() - hit[0] > 12 * 3600:
        _day_stats[device_id] = (time.time(), hit[1] if hit else {}, hit[2] if hit else None)  # tekrar tetiklenmesin
        threading.Thread(target=_fetch_day_stats, args=(device_id,), daemon=True).start()
    days = (_day_stats.get(device_id) or (0, {}, None))[1]
    per = {}
    for d, v in days.items():
        y, m, dd = int(d[:4]), int(d[5:7]), int(d[8:])
        if dd < BILL_DAY:
            y, m = (y - 1, 12) if m == 1 else (y, m - 1)
        k = f"{y:04d}-{m:02d}-{BILL_DAY:02d}"
        per[k] = per.get(k, 0.0) + v
    return per


def month_cost(device_id, kwh):
    """Bir ayin TL tutari: cihaza ozel fiyat ya da mesken kademesi (240 kWh ustu tamami yuksek fiyat)."""
    if device_id in _prices:
        return kwh * _prices[device_id]
    return kwh * (TARIFF["low"] if kwh <= TARIFF["limit"] else TARIFF["high"])


_tuya_stats = {}   # cihaz id -> (zaman, {"2026-01": kWh})


# Koy enerji analizoru gecmis aylik toplamlari (kWh), Mert'in Smart Life ekranlarindan (2026-12-12).
# Bizim sayim 2026-11-29'da basladi; bu degerler "Bu yil" tablosunda o aylari doldurur (buyuk olan kullanilir).
KOY_GECMIS = {"2026-01": 738.42, "2026-02": 452.82, "2026-03": 433.04, "2026-04": 756.94, "2026-05": 365.3,
              "2026-06": 346.57, "2026-07": 445.97, "2026-08": 581.89, "2026-09": 291.08, "2026-10": 336.77,
              "2026-11": 341.1}


def tuya_month_stats(device_id, year):
    """Tuya'nin kendi aylik istatistigi (varsa). Yoksa bos doner, bizim kaydimiz kullanilir."""
    if DEMO or cloud is None:
        return {}
    hit = _tuya_stats.get((device_id, year))
    if hit and time.time() - hit[0] < 6 * 3600:
        return hit[1]
    out = {}
    for code in ("add_ele", "forward_energy_total"):
        try:
            res = cloud.request("GET", f"/v1.0/devices/{device_id}/statistics/months?code={code}"
                                       f"&start_month={year}01&end_month={year}12")
        except Exception:  # noqa: BLE001
            continue
        months = (res or {}).get("months") or {}
        for k, v in months.items():
            try:
                out[f"{k[:4]}-{k[4:6]}"] = float(v)
            except (TypeError, ValueError):
                pass
        if out:
            break
    _tuya_stats[(device_id, year)] = (time.time(), out)
    return out


def _energy_poller():
    """Ekran kapali olsa da tuketim sayilsin diye dakikada bir cihazlari oku."""
    while True:
        time.sleep(60)
        try:
            if time.time() - _cache["time"] > 50:
                get_devices()
        except Exception:  # noqa: BLE001
            pass
        try:
            klima_tick()
        except Exception:  # noqa: BLE001
            pass


# --- elektrik / internet kesintisi: ev ev (koy, Luleburgaz) cihazlarin toplu cevrim disi olmasi ----
OUTAGE_CONFIRM = 120      # 2 dk surerse kesinti say (tek tuk kopmalar sayilmasin)
_outage_pending = {}


def _outage_path():
    return os.path.join(DATA_DIR, "kesinti.json")


def outage_sites(devs):
    """Cihazlari bulunduklari eve gore grupla: ayni dis IP = ayni ev. {anahtar: (ad, [cihazlar])}"""
    groups = collections.defaultdict(list)
    for d in devs:
        key = d.get("ip") or d.get("home")
        if key:
            groups[key].append(d)
    out = {}
    for key, ds in groups.items():
        if len(ds) < 3:
            continue
        koy = sum(1 for d in ds if is_koy(d["name"]))
        name = "Köy" if koy and koy >= len(ds) / 4 else "Lüleburgaz ev"
        out[key] = (name, ds)
    return out


OUTAGE_ALIVE = 3   # evde prize bagli bu kadar cihaz cevrimiciyse kesinti yoktur


def track_outages(devs, now):
    """Ev bazinda takip (dis IP bazinda degil): modemin dis IP'si degisince cihazlar yeni IP'ye gecer, eski IP'de
    yalnizca zaten kapali olanlar kalir; IP'ye bakinca kesinti hic bitmiyordu (Mert 2026-12-23)."""
    log = _load_json(_outage_path())
    open_, events = {}, log.get("log", [])
    changed = False
    for key, ev in log.get("open", {}).items():   # eski kayitlar dis IP ile aciliyordu
        name = ev.get("site", key)
        changed = changed or key != name
        if name not in open_ or ev["start"] < open_[name]["start"]:
            open_[name] = ev
    sites = collections.defaultdict(list)
    for name, ds in outage_sites(devs).values():
        sites[name] += ds
    for name, ds in sites.items():
        mains = [d for d in ds if "battery" not in d]          # prize bagli cihazlar
        batt = [d for d in ds if "battery" in d]               # pilli sensorler (elektrik gitse de internet varsa cevrimici)
        if len(mains) < 2:
            continue
        alive = sum(1 for d in mains if d["online"])
        off = 1 - alive / len(mains)
        if name in open_:
            if off < 0.5 or alive >= OUTAGE_ALIVE:   # geri geldi
                events.append({**open_.pop(name), "end": int(now)})
                changed = True
            elif open_[name]["kind"] == "power" and not any(d["online"] for d in batt):
                open_[name]["kind"] = "unknown"   # pilliler de dustu: internet de gitti
                changed = True
            continue
        if off >= 0.8 and alive < OUTAGE_ALIVE:
            first = _outage_pending.setdefault(name, now)
            if now - first >= OUTAGE_CONFIRM:
                kind = "power" if any(d["online"] for d in batt) else "unknown"
                open_[name] = {"site": name, "start": int(first), "kind": kind}
                _outage_pending.pop(name, None)
                changed = True
        else:
            _outage_pending.pop(name, None)
    if changed:
        os.makedirs(DATA_DIR, exist_ok=True)
        _save_json(_outage_path(), {"open": open_, "log": events[-50:]})


def outage_info():
    log = _load_json(_outage_path())
    return {"open": list(log.get("open", {}).values()), "log": log.get("log", [])[-50:][::-1]}


# --- kuyu calisma kaydi: son 7 gun, veri/kuyu.json -----------------------------
WELL_KEEP_DAYS = 7
WELL_ALARM_MIN = 30   # Mert 2026-12-12: 30 dk'dan uzun calisirsa uyari (Tamam'a basinca o calisma icin gider)


_well_lock = threading.Lock()


def _well_path():
    return os.path.join(DATA_DIR, "kuyu.json")


def track_well(d, now):
    """Kuyu calismaya basladiginda/durdugunda kaydet. d'ye 'well_since' (calisiyorsa baslama zamani) ekler."""
    with _well_lock:
        _track_well(d, now)


def _track_well(d, now):
    log = _load_json(_well_path())
    runs, cur = log.get("runs", []), log.get("cur", {})
    running = bool(d["online"] and d["well"]["running"])
    start = cur.get(d["id"])
    changed = False
    if running and not start:
        cur[d["id"]] = start = int(now)
        changed = True
    elif not running and start:
        runs.append({"id": d["id"], "name": d["name"], "start": start, "end": int(now)})
        cur.pop(d["id"], None)
        start, changed = None, True
    if changed:
        cutoff = now - WELL_KEEP_DAYS * 86400
        ack = {k: v for k, v in log.get("ack", {}).items() if k in cur}
        log = {"runs": [r for r in runs if r["end"] >= cutoff], "cur": cur, "ack": ack}
        os.makedirs(DATA_DIR, exist_ok=True)
        _save_json(_well_path(), log)
    if start:
        d["well_since"] = start
        if now - start >= WELL_ALARM_MIN * 60 and log.get("ack", {}).get(d["id"]) != start:
            d["well_alarm"] = True


def _well_prune(ids):
    """Artik kuyu olmayan (silinmis / adi degismis) cihazlarin 'calisiyor' kaydi kalmasin (2026-12-11: 6 Aralik'tan
    beri calisiyor gorunuyordu, oysa Kuyu anahtari kapali)."""
    with _well_lock:
        log = _load_json(_well_path())
        cur = log.get("cur", {})
        eski = [k for k in cur if k not in ids]
        if eski:
            for k in eski:
                cur.pop(k, None)
            log["cur"] = cur
            _save_json(_well_path(), log)


_shadow = {}   # cihaz id -> (zaman, durum listesi)


def _fill_empty_status(raw, max_age=300):
    """Bazi sensorler (Burgaz/koy 'insan sensoru', 2026-12-07) Tuya'da bos durum listesiyle geliyor:
    onlarin degerlerini 'shadow properties' ile tamamla (cihaz basina en fazla 20 sn'de bir istek)."""
    now = time.time()
    for d in raw:
        # IR kumandali sanal cihazlar (klima/TV) haric: onlarin "temp" degeri oda sicakligi degil, kumandanin ayari
        if d.get("status") or not d.get("online") or str(d.get("category", "")).startswith("infrared") \
                or d.get("category") in ("wnykq", "qt"):
            continue
        t, st = _shadow.get(d["id"], (0, None))
        if now - t > max_age:
            try:
                st = cloud.shadow_properties(d["id"])
            except Exception as e:  # noqa: BLE001
                st = st or []
                d["_shadow_error"] = str(e)
            _shadow[d["id"]] = (now, st)
        if st:
            d["status"] = st
    return raw


# Cevrim disiyken hicbir ekranda gorunmeyenler (Mert 2026-12-25: kanaryalardaki pili biten eski sensor); baglaninca geri gelir
GIZLI_CEVRIMDISI = {"kanarya derece"}


def get_devices(force=False):
    now = time.time()
    poll = CACHE_SECONDS if DEMO else (3 if SL is not None and SL.active
                                       else int(CONFIG.get("tuya_poll_seconds", 45)))
    if not force and _cache["devs"] is not None and now - _cache["time"] < poll:
        return _cache["devs"]
    if DEMO:
        demo_tick()
    try:
        raw = DEMO_DEVICES if DEMO else _apply_recent(_fill_empty_status(tuya_raw()))
        _cache["error"] = None
    except Exception as e:  # noqa: BLE001  Tuya'ya ulasilamazsa son bilinen listeyle devam (ekran bosalmasin)
        _cache["error"] = str(e)
        if _cache["devs"] is not None:
            _cache["time"] = now - poll + 60      # 1 dk sonra tekrar dene
            return _cache["devs"]
        raise
    devs = [simplify(d) for d in raw]
    devs = [d for d in devs if d["online"] or lower_tr(d["name"]).strip() not in GIZLI_CEVRIMDISI]
    _cache["son"] = devs
    try:
        _kim_bak(devs, now)
    except Exception:  # noqa: BLE001
        pass
    try:
        _gelgit_suz(devs, now)
    except Exception:  # noqa: BLE001
        pass
    devs.sort(key=lambda d: (not d["online"], d["name"].lower()))
    for d in devs:
        ev = d.pop("_events", {})
        # kamera: ilk bakista bos da olsa baslangic kaydet; yoksa (ornegin guncellemeden sonra) ilk hareket kaciyordu
        if not ev and d.get("category") == "sp" and d["id"] not in _last_events:
            _last_events[d["id"]] = {}
        if ev:
            seen = _seen_events[d["id"]]
            yeni = [c for c, v in ev.items() if v not in seen[c]]
            for c, v in ev.items():   # Mert 2026-12-14: eski bir deger geri gelince (bulut gecikmesi) yeniden hareket sayma
                if v not in seen[c]:
                    seen[c].append(v)
                    del seen[c][:-30]
            if d["id"] in _last_events and yeni:
                _cam_log.appendleft((now, d["name"], {c: str(ev[c])[:80] for c in yeni}))   # teshis: /kamera-olaylar
                # Filtre (sadece adi CAM_FILTER_WORDS iceren kamera, Mert istegi: Security Camera surekli yanlis alarm):
                # tek tuk alarmlari sayma; 5 dk icinde en az 3 alarm gelirse hareket say. Diger kameralar eskisi gibi.
                hist = [t for t in _cam_alarms[d["id"]] if now - t < CAM_BURST_WINDOW] + [now]
                _cam_alarms[d["id"]] = hist
                noisy = any(w in lower_tr(d["name"]) for w in CAM_FILTER_WORDS) and ayar("kamera_filtre")
                if not noisy or len(hist) >= CAM_BURST_COUNT:
                    _last_motion[d["id"]] = now
                    d["camera_event"] = True
                    if KAYIT is not None:
                        KAYIT.hareket(d["id"], d["name"])
            _last_events[d["id"]] = ev
        if d.get("motion") and d["online"]:
            _last_motion[d["id"]] = now
        if d["id"] in _last_motion:
            d["last_motion"] = int(_last_motion[d["id"]])
            if d.get("motion") is None and now - _last_motion[d["id"]] < CAMERA_MOTION_SECONDS:
                d["motion_now"] = True
        if d.get("motion") and d["online"]:
            d["motion_now"] = True
        if ("current" in d or "power" in d) and d["online"]:
            hq = _history[d["id"]]
            if not hq or int(now) - hq[-1][0] >= 5:
                hq.append([int(now), d.get("current"), d.get("power"), d.get("voltage")])
            while hq and hq[0][0] < now - HISTORY_SECONDS:
                hq.popleft()
            _save_history(now)
        if d.get("energy") is not None or "current" in d or "power" in d:
            track_energy(d, now)
            gun_profil_ekle(d, now)
        if d["id"] in _history:
            d["history"] = list(_history[d["id"]])
        if "well" in d:
            track_well(d, now)
    _well_prune({d["id"] for d in devs if "well" in d})
    try:
        track_pump(devs, now)
    except Exception:  # noqa: BLE001
        pass
    try:
        _koy_kapi_bak(devs, now)
    except Exception:  # noqa: BLE001
        pass
    for key, (name, ds) in outage_sites(devs).items():   # hangi evde: "Köy" / "Lüleburgaz ev" (Burgaz ekrani icin)
        for d in ds:
            d["site"] = name
    try:
        track_outages(devs, now)
    except Exception:  # noqa: BLE001
        pass
    _cache.update(time=now, devs=devs)
    return devs


# Mert 2026-12-27: "Ev muslugu 10 saniye acik kalirsa acik gorunsun, gel git yapiyor acilmadigi halde".
# Acik bilgisi 10 sn kesintisiz surmeden hicbir ekranda acik sayilmaz; Evim'den acilinca beklenmez.
GELGIT_SN = 10
_gelgit = {}                            # (cihaz, kod) -> acik gorunmeye basladigi an
_gelgit_iz = collections.deque(maxlen=60)           # teshis: (zaman, acik mi), ozet.json


def _gelgit_suz(devs, now):
    for z in (_load_json(SULAMA_PATH) or {}).get("zones") or []:
        d = next((d for d in devs if d["id"] == z.get("device_id")), None)
        if not d or "musl" not in _tr_ascii(z.get("name") or ""):
            continue
        g = next((x for x in d.get("gangs") or [] if x.get("code") == z.get("code")), None)
        hedef, kod = g or d, g["code"] if g else d.get("switch_code")
        k = (d["id"], kod)
        if bool(hedef.get("on")) != (k in _gelgit):
            _gelgit_iz.append((int(now), bool(hedef.get("on"))))
        if not hedef.get("on"):
            _gelgit.pop(k, None)
            continue
        bas = _gelgit.setdefault(k, now)
        t, deger = _recent_cmd.get(k, (0, None))
        if deger is True and now - t <= 6:
            _gelgit[k] = bas = 0
        if now - bas < GELGIT_SN:
            hedef["on"] = False


_recent_cmd = {}   # (cihaz, kod) -> (zaman, deger): Tuya birkac sn eski durumu dondurebiliyor


def _apply_recent(raw):
    now = time.time()
    for k in [k for k, (t, _) in _recent_cmd.items() if now - t > KOMUT_SUPHE]:
        _recent_cmd.pop(k, None)
        _komut_sor.pop(k, None)
    if not _recent_cmd:
        return raw
    for d in raw:
        for x in d.get("status") or []:
            k = (d.get("id"), x.get("code"))
            hit = _recent_cmd.get(k)
            if not hit:
                continue
            if now - hit[0] <= 6:
                x["value"] = hit[1]
            elif x.get("value") != hit[1] and _komut_supheli(k, hit[0], now):
                x["value"] = hit[1]
    return raw


# Mert 2026-12-29: "Ketıl prizi açtım sonra kendi kapandı göründü, ama açıktı". Ard arda kapat-ac yapilinca onceki "kapali"
# haberi gec gelip yeni durumu eziyor ve 2 dakika oyle kaliyordu. Komuttan hemen sonra ters haber gelirse gercek durum buluttan sorulur.
KOMUT_SUPHE = 25
_komut_sor = {}     # (cihaz, kod) -> (komut zamani, sorma zamani)


def _komut_supheli(k, t, now):
    """True: gercek durum daha belli degil, komutla verilen deger gosterilsin."""
    if SL is None or not SL.has(k[0]):
        return False
    if _komut_sor.get(k, (0, 0))[0] != t:
        _komut_sor[k] = (t, now)
        SL.hemen_sor()
    sor = _komut_sor[k][1]
    return SL.light_done <= sor and now - sor < 8


# Mert 2026-12-27: "Burgaz şerit ledi kim yaktı?" Her ışık/priz tusunun acilip kapanmasi, Evim'den geldiyse hangi ekrandan
# oldugu yazilir. Duvar dugmesi, Tuya uygulamasi ve Tuya otomasyonlari birbirinden ayirt edilemez: hepsi "Evim dışı".
KIM_PATH = os.path.join(HERE, "veri", "kim_yakti.json")
_kim_durum = {}                         # (cihaz, kod) -> son gorulen acik mi
_kim_komut = {}                         # (cihaz, kod) -> (zaman, deger, nereden)
_kim_log = None                         # [[zaman, ad, acik mi, nereden]]


def _kim_nereden():
    try:
        yol = request.path
    except RuntimeError:                # istek disi: arkadaki kurallar
        return "Evim otomasyonu"
    sayfa = re.sub(r"^https?://[^/]+", "", request.headers.get("Referer") or "").split("?")[0].strip("/").split("/")[0]
    if yol.startswith("/api/rapor"):
        return "Rapor (kanarya lambası)"
    return {"telefon": "Mert'in telefon uygulaması", "anne": "Annemlerin uygulaması", "burgaz": "Burgaz ekranı", "": "Köy ekranı"}.get(sayfa, sayfa)[:40]


def _kim_oku():
    global _kim_log
    if _kim_log is None:
        _kim_log = _load_json(KIM_PATH) or []
        _kim_log = _kim_log if isinstance(_kim_log, list) else []
    return _kim_log


def _kim_ekle(ad, acik, kim):
    """acik None: ac / kapat degil, sadece basilan tus (kapi, garaj, senaryo)."""
    _kim_oku().append([int(time.time()), ad, acik, kim])
    del _kim_log[:-600]
    _save_json(KIM_PATH, _kim_log)


def _kim_bak(devs, now):
    _kim_oku()
    yeni = False
    for d in devs:
        if d.get("online") is False or d.get("category") == "sp" or not (d.get("switch_code") or d.get("gangs")):
            continue
        for kod, ek, on in [(g["code"], " · " + g["label"], g["on"]) for g in d.get("gangs") or []] or [(d["switch_code"], "", d.get("on"))]:
            k, on = (d["id"], kod), bool(on)
            eski = _kim_durum.get(k)
            _kim_durum[k] = on
            if eski is None or eski == on:
                continue
            t, deger, kim = _kim_komut.get(k, (0, None, None))
            _kim_log.append([int(now), d["name"].strip() + ek, on, kim if now - t < 60 and deger == on else "Evim dışı"])
            yeni = True
    if yeni:
        del _kim_log[:-600]
        _save_json(KIM_PATH, _kim_log)


def send_command(device_id, code, value):
    if isinstance(value, bool):
        _kim_komut[(device_id, code)] = (time.time(), value, _kim_nereden())
    if DEMO:
        for d in DEMO_DEVICES:
            if d["id"] == device_id:
                for s in d["status"]:
                    if s["code"] == code:
                        s["value"] = value
        _recent_cmd[(device_id, code)] = (time.time(), value)
        _cache["devs"] = None
        _komut_haber_cihaz(device_id, code, value)
        return
    tsend(device_id, code, value)
    _recent_cmd[(device_id, code)] = (time.time(), value)
    _cache["devs"] = None
    _komut_haber_cihaz(device_id, code, value)


# Mert 2026-12-28: "ben kendim basmadiysam farkli yerden (iPad, koy ekrani, annemler) ne komut verildiyse bildirim gelir mi bana".
# Kapilar hemen, isik / priz / vana 15 sn toplanip ekran basina tek bildirim. Kendi telefon sayfasindan verilenler ve kurallar haric.
KOMUT_BEKLE = 15
_kh_lock = threading.Lock()
_kh = {}                                # nereden -> {"t": ilk komut, "k": {(cihaz, kod): (ad, deger)}}


def _komut_baskasi():
    """Istek Mert'in telefon sayfasi disindaki bir ekrandan geldiyse ekranin adi, degilse None."""
    if not has_request_context() or request.path.startswith(("/api/rapor", "/api/telefon/")):
        return None
    kim = _kim_nereden()
    return None if kim == "Mert'in telefon uygulaması" else kim or "Bilinmeyen ekran"


def _komut_haber_cihaz(device_id, code, value):
    if not isinstance(value, bool) or not has_request_context() or request.path.startswith("/api/garaj"):   # garaj: _komut_haber_kapi
        return
    kim = _komut_baskasi()
    if not kim or not ayar("komut_bildirim"):
        return
    with _kh_lock:
        yeni = kim not in _kh
        _kh.setdefault(kim, {})[(device_id, code)] = value
    if yeni:
        t = threading.Timer(KOMUT_BEKLE, _komut_haber_yolla, (kim,))
        t.daemon = True
        t.start()


def _komut_ad(device_id, code=None):
    d = next((d for d in _cache.get("son") or [] if d["id"] == device_id), None)
    if not d:
        return "Bir cihaz"
    ad, g = d["name"].strip(), d.get("gangs") or []
    ozel = ANNE_TUS_ADI.get((_tr_ascii(ad), code))
    if ozel or len(g) < 2:
        return ozel or ad
    return ad + "".join(" · " + x["label"] for x in g if x["code"] == code)


def _komut_haber_yolla(kim):
    with _kh_lock:
        k = [(_komut_ad(d, c), v) for (d, c), v in (_kh.pop(kim, None) or {}).items()]
    if not k:
        return
    par = []
    for on, soz in ((True, "açıldı"), (False, "kapatıldı")):
        L = [ad for ad, v in k if v is on]
        if L:
            par.append(", ".join(L[:4]) + (f" ve {len(L) - 4} cihaz daha" if len(L) > 4 else "") + " " + soz)
    bildirim(kim, " · ".join(par) + f" · {simdi_tr():%H:%M}", "komut-" + _tr_ascii(kim).replace(" ", "-") + f"-{int(time.time())}")


def _komut_haber_yol(yol, govde):
    """Cihaz komutu olmayan tuslar: (baslik, kapi mi) ya da None."""
    if yol == "/api/koy-tekli-kapi" or yol == "/api/anne/koy-kapi/tekli":
        return "Köy tekli kapı açıldı", True
    if yol == "/api/anne/koy-kapi/garaj":
        return "Köy garaj kapısı düğmesine basıldı", True
    m = re.match(r"/api/(garaj|burgaz/kapi)/([^/]+)$", yol)
    if m:
        return f"{_komut_ad(m[2])} düğmesine basıldı", True
    if yol.startswith("/api/garaj-rf/"):
        return "Garaj kumandasının tuşuna basıldı", True
    m = re.match(r"/api/senaryo/[^/]+/([^/]+)$", yol)
    if m:
        ad = next((str(x.get("name")) for x in _scene_cache["list"] or [] if str(x.get("id")) == m[1]), "")
        return f"Senaryo çalıştırıldı: {ad}".rstrip(": "), any(w in lower_tr(ad) for w in ("kapı", "kapi", "garaj"))
    if yol == "/api/burgaz/tv":
        return "Burgaz TV düğmesine basıldı", False
    if yol == "/api/ayrilis":
        return ("Burgaz" if govde.get("ev") == "burgaz" else "Köy") + " \"Evden ayrılıyorum\" " + ("başlatıldı" if govde.get("action") == "start" else "iptal edildi"), False
    return None


@app.after_request
def _komut_haber_son(yanit):
    try:
        if request.method == "POST" and yanit.status_code == 200 and request.path.startswith("/api/"):
            x = _komut_haber_yol(request.path, request.get_json(silent=True) or {})
            if x or request.path == "/api/telefon/dis-kapi":     # Ajanlar sayfasindaki "kim neye basti" listesi
                _kim_ekle(x[0] if x else "Burgaz dış kapı açıldı", None, _kim_nereden())
            kim = x and _komut_baskasi()
            if kim and ayar("komut_kapi" if x[1] else "komut_bildirim"):
                bildirim(x[0], f"{kim} · {simdi_tr():%H:%M:%S}", f"komut-{int(time.time())}")
    except Exception as e:  # noqa: BLE001
        print("komut bildirimi:", e)
    return yanit


# --- giris (PIN) -----------------------------------------------------------
# Mert 2026-12-30: "bunlardan farkli bir cihazda girilmeye calisirsa onay istesin benden". PIN dogru olsa da taninmayan cihaz
# bekler, Mert telefonundan (ya da evdeki tabletin Ayarlar sayfasindan) onaylar. Cihaz numarasi imzali cerezde durur; dosya
# sadece liste ve silinenler icindir, kaybolursa kimse disarida kalmaz.
CIHAZ_ESKI_SON = 1802638800       # 2027-02-15: onaydan once girmis cihazlar o gune kadar sayfayi acinca listeye kendiliginden girer
CIHAZ_BEKLE = 600                 # onay istegi 10 dk gecerli
_chz_lock = threading.Lock()
_chz = {"d": None, "yaz": 0}
_bekleyen = {}                    # istek no -> {"kod","tur","nereden","t","durum"}
_bekle_iz = []                    # son 1 saatteki isteklerin zamani


def _chz_oku():
    if _chz["d"] is None:
        d = _load_json(os.path.join(DATA_DIR, "cihazlar.json"))
        d = d if isinstance(d, dict) else {}
        _chz["d"] = {"liste": dict(d.get("liste") or {}), "iptal": list(d.get("iptal") or [])}
    return _chz["d"]


def _chz_yaz():
    os.makedirs(DATA_DIR, exist_ok=True)
    _save_json(os.path.join(DATA_DIR, "cihazlar.json"), _chz["d"])
    _chz["yaz"] = time.time()


def _chz_tur():
    ua = request.headers.get("User-Agent") or ""
    alet = ("iPhone" if "iPhone" in ua else "iPad" if "iPad" in ua else ("Android telefon" if "Mobile" in ua else "Android tablet") if "Android" in ua
            else "Windows bilgisayar" if "Windows" in ua else "Mac" if "Macintosh" in ua else "Linux bilgisayar" if "Linux" in ua else "Bilinmeyen cihaz")
    prog = next((a for k, a in (("; wv)", "uygulama içi"), ("SamsungBrowser", "Samsung tarayıcı"), ("Edg", "Edge"), ("OPR/", "Opera"), ("Firefox", "Firefox"), ("CriOS", "Chrome"),
                                ("Chrome", "Chrome"), ("Safari", "Safari")) if k in ua), "")
    return alet + (" · " + prog if prog else "")


def _chz_sayfa():
    return {"telefon": "Telefon uygulaması", "anne": "Annemlerin uygulaması", "burgaz": "Burgaz ekranı", "": "Köy ekranı", "secim": "Ekran seçimi",
            "notlar": "Notlar", "dosyalar": "Dosyalarım"}.get(request.path.strip("/").split("/")[0])


def _chz_ekle(eski=False):
    """Bu cihazi listeye al, numarasini cereze yaz."""
    no = os.urandom(8).hex()
    with _chz_lock:
        _chz_oku()["liste"][no] = {"tur": _chz_tur(), "ilk": int(time.time()), "son": int(time.time()), "eski": bool(eski), "sayfa": []}
        _chz_yaz()
    session.permanent = True
    session["ok"], session["c"] = True, no


def giris_var():
    """Cihaz girmis ve silinmemis mi."""
    if not session.get("ok"):
        return False
    no = session.get("c")
    return no not in _chz_oku()["iptal"] if no else time.time() < CIHAZ_ESKI_SON


def _chz_gorul():
    """Sayfa acilisinda: cerezin suresini uzat, son gorulmeyi yaz, eski cihazi listeye al."""
    if request.method != "GET" or request.path.startswith("/api/") or "text/html" not in (request.headers.get("Accept") or ""):
        return
    if not session.get("c"):
        _chz_ekle(eski=True)
    session.modified = True
    with _chz_lock:
        d, now = _chz_oku(), time.time()
        x = d["liste"].get(session["c"])
        yeni = x is None
        if yeni:                   # dosya kaybolmus: cihaz gecerli, listeye geri gelsin
            x = d["liste"][session["c"]] = {"tur": _chz_tur(), "ilk": int(now), "sayfa": []}
        x["son"], x["nereden"], sy = int(now), "internet" if via_internet() else "ev ağı", _chz_sayfa()
        if sy and sy not in x.setdefault("sayfa", []):
            x["sayfa"], yeni = (x["sayfa"] + [sy])[-5:], True
        if yeni or now - _chz["yaz"] > 600:
            _chz_yaz()


def _bekleyenler():
    now = time.time()
    with _chz_lock:
        for k in [k for k, x in _bekleyen.items() if now - x["t"] > CIHAZ_BEKLE]:
            _bekleyen.pop(k, None)
        return [dict(x, id=k, sn=int(now - x["t"])) for k, x in _bekleyen.items() if x["durum"] == "bekliyor"]


def _bekle_ac():
    """Dogru PIN giren yeni cihaz icin onay istegi. Hata metni ya da None doner."""
    now = time.time()
    _bekleyenler()
    if (_bekleyen.get(session.get("bekle")) or {}).get("durum") == "bekliyor":
        return None
    with _chz_lock:
        _bekle_iz[:] = [t for t in _bekle_iz if now - t < 3600]
        if len(_bekle_iz) >= 5:
            return "Son 1 saatte çok fazla yeni cihaz denendi. Biraz sonra tekrar dene."
        _bekle_iz.append(now)
        no = os.urandom(8).hex()
        dolu = {x["kod"] for x in _bekleyen.values()}
        kod = next(k for k in iter(lambda: str(10 + int.from_bytes(os.urandom(2), "big") % 90), None) if k not in dolu)
        x = _bekleyen[no] = {"kod": kod, "tur": _chz_tur(), "nereden": "internetten" if via_internet() else "ev ağından", "t": now, "durum": "bekliyor"}
    session["bekle"] = no
    bildirim("Yeni cihaz girmek istiyor", f"{x['tur']} · {x['nereden']} · kod {kod}. Sen değilsen Reddet'e bas.", "giris-onay", sayfa="cihaz")
    return None


@app.route("/api/telefon/cihazlar", methods=["GET", "POST"])
def api_cihazlar():
    if PIN and not giris_var():
        return jsonify(error="Giriş gerekli"), 401
    if request.method == "POST":
        b = request.get_json(silent=True) or {}
        islem, no = b.get("islem"), str(b.get("id") or "")
        _bekleyenler()
        with _chz_lock:
            d = _chz_oku()
            if islem in ("onay", "ret"):
                x = _bekleyen.get(no)
                if not x or x["durum"] != "bekliyor":
                    return jsonify(error="Bu istek artık geçerli değil"), 409
                x["durum"] = islem
            elif islem == "sil" and no in d["liste"]:
                if no == session.get("c"):
                    return jsonify(error="Kullandığın cihazı buradan çıkaramazsın"), 400
                d["liste"].pop(no)
                d["iptal"].append(no)
                _chz_yaz()
            elif islem == "ad" and no in d["liste"]:
                d["liste"][no]["ad"] = str(b.get("ad") or "").strip()[:30]
                _chz_yaz()
            else:
                return jsonify(error="?"), 400
    bek = _bekleyenler()
    with _chz_lock:
        lst = sorted((dict(x, id=k, ben=k == session.get("c")) for k, x in _chz_oku()["liste"].items()), key=lambda x: (not x["ben"], -x.get("son", 0)))
    return jsonify(bekleyen=bek, liste=lst, acik=ayar("giris_onay"), simdi=int(time.time()))


def login_required(fn):
    @wraps(fn)
    def wrapper(*a, **kw):
        if PIN and giris_var():
            _chz_gorul()
        elif PIN:
            if request.path.startswith("/api/"):
                return jsonify(error="Giriş gerekli"), 401
            return redirect(url_for("login", next=request.full_path.rstrip("?")))
        return fn(*a, **kw)
    return wrapper


@app.route("/api/fiyat/<device_id>", methods=["POST"])
@login_required
def api_price(device_id):
    """Bir enerji cihazi icin elektrik birim fiyati (TL/kWh)."""
    raw = str((request.get_json(silent=True) or {}).get("fiyat", "")).replace(",", ".").strip()
    if raw == "":   # bos birakilirsa mesken tarifesine don
        _prices.pop(device_id, None)
        _save_json(PRICE_PATH, _prices)
        _cache["devs"] = None
        return jsonify(ok=True, fiyat=None)
    try:
        price = float(raw)
        if not 0 < price < 1000:
            raise ValueError
    except ValueError:
        return jsonify(error="Geçerli bir fiyat yaz (örnek 2,59)"), 400
    _prices[device_id] = price
    _save_json(PRICE_PATH, _prices)
    _cache["devs"] = None
    return jsonify(ok=True, fiyat=price)


@app.route("/api/tarife", methods=["GET", "POST"])
@login_required
def api_tariff():
    """Mesken tarifesi: kademe siniri (kWh/ay), dusuk ve yuksek birim fiyat (TL/kWh). Fatura ekranindan degistirilir."""
    if request.method == "POST":
        j = request.get_json(silent=True) or {}
        try:
            num = lambda k: float(str(j.get(k, "")).replace(",", ".").strip())  # noqa: E731
            new = {"limit": num("limit"), "low": num("low"), "high": num("high")}
            if not (0 < new["limit"] < 100000 and 0 < new["low"] < 1000 and 0 < new["high"] < 1000):
                raise ValueError
        except ValueError:
            return jsonify(error="Geçerli sayılar yaz (örnek 240 · 3,24 · 4,86)"), 400
        new["updated"] = time.strftime("%Y-%m-%d")
        TARIFF.update(new)
        os.makedirs(os.path.dirname(TARIFF_PATH), exist_ok=True)
        _save_json(TARIFF_PATH, TARIFF)
        _cache["devs"] = None
    return jsonify(TARIFF)


@app.route("/api/ev-fatura-okuma", methods=["POST"])
@login_required
def api_ev_fatura_okuma():
    """Yeni Burgaz faturasi: {tarih: "YYYY-MM-DD", kwh: faturadaki tuketim (istege bagli)}."""
    j = request.get_json(silent=True) or {}
    tarih, kwh = str(j.get("tarih", "")), str(j.get("kwh") or "").replace(",", ".").strip()
    try:
        fark = _gun_farki(tarih, time.strftime("%Y-%m-%d"))
        kwh = float(kwh) if kwh else None
    except ValueError:
        return jsonify(error="Tarih ya da kWh anlaşılmadı"), 400
    if not 0 <= fark <= 400 or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", tarih):
        return jsonify(error="Tarih son bir yıl içinde olmalı"), 400
    if kwh is not None and not 0 < kwh < 20000:
        return jsonify(error="kWh anlaşılmadı"), 400
    with _energy_lock:
        for k in [k for k in _ev_okuma if abs(_gun_farki(k, tarih)) <= EV_OKUMA_YAKIN]:   # ayni faturanin duzeltmesi
            _ev_okuma.pop(k)
        _ev_okuma[tarih] = kwh
        os.makedirs(os.path.dirname(EV_OKUMA_PATH), exist_ok=True)
        _save_json(EV_OKUMA_PATH, _ev_okuma)
    _cache["devs"] = None
    return jsonify(ok=True)


import datetime  # noqa: E402
import dav  # noqa: E402
import garaj_kapi  # noqa: E402
import koy_canli  # noqa: E402
import koy_iz  # noqa: E402
import gaz  # noqa: E402
GAZ = gaz.Gaz(os.path.join(HERE, "veri", "gaz.json"))


@app.route("/api/ev-gaz", methods=["GET", "POST"])
@login_required
def api_ev_gaz():
    """Burgaz ev dogalgaz (Mert 2026-12-26). POST {endeks}: sayacin su anki degeri."""
    if request.method == "POST":
        try:
            GAZ.okuma_ekle((request.get_json(silent=True) or {}).get("endeks", ""), datetime.datetime.now())
        except ValueError as e:
            return jsonify(error=str(e)), 400
    return jsonify(GAZ.durum())


@app.route("/api/rapor/gaz", methods=["POST"])
def api_rapor_gaz():
    """Mert'in gonderdigi fatura / sayac fotografindan okunan degerler (rapor anahtariyla): {fatura: {...}} ya da {endeks, t}."""
    if not _rapor_yetki():
        return jsonify(error="Anahtar geçersiz"), 403
    j = request.get_json(silent=True) or {}
    try:
        if j.get("fatura"):
            GAZ.fatura_ekle(j["fatura"])
        if "endeks" in j:
            GAZ.okuma_ekle(j["endeks"], str(j["t"]))
    except (KeyError, TypeError, ValueError) as e:
        return jsonify(error=str(e)), 400
    return jsonify(GAZ.durum())


@app.route("/fatura-ekle", methods=["GET", "POST"])
@login_required
def page_bill_import():
    """Eski fatura donemlerini elle ekler (Smart Life grafiginden hesaplanan kWh). Link: /fatura-ekle?ad=evim&2026-10-05=312
    Once onay sayfasi gosterir, 'Kaydet' ile yazar."""
    import html
    src = request.form if request.method == "POST" else request.args
    ad = lower_tr(src.get("ad", "evim"))
    vals = {}
    for k, v in src.items():
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", k) and k.endswith(f"-{BILL_DAY:02d}"):
            try:
                f = float(str(v).replace(",", "."))
                if 0 <= f < 100000:
                    vals[k] = f
            except ValueError:
                pass
    dev = next((d for d in get_devices() if d.get("category") in ENERGY_CATS and ad in lower_tr(d["name"])
                and "koy" not in lower_tr(d["name"]) and "bahce" not in lower_tr(d["name"])), None)
    style = ("<meta name=viewport content='width=device-width'><body style='font-family:sans-serif;background:#f4eff6;"
             "color:#4a4258;padding:20px;font-size:18px'>")
    if not dev or not vals:
        return style + "<p>Analizör ya da dönem bulunamadı.</p><a href='/burgaz'>Geri</a></body>"
    rows = "".join(f"<li>{k} dönemi: <b>{v:g} kWh</b></li>" for k, v in sorted(vals.items()))
    if request.method == "POST":
        with _energy_lock:
            e = _energy_log.get(dev["id"])
            if e is None:
                return style + "<p>Bu analizörün kaydı yok.</p></body>"
            for k, v in vals.items():
                if k < e.get("bill_start", "9999"):   # devam eden doneme dokunma
                    e.setdefault("bills", {})[k] = round(v, 3)
                    e.setdefault("bill_src", {})[k] = "uygulama"
            _save_json(ENERGY_LOG_PATH, _energy_log)
        _cache["devs"] = None
        return style + f"<h2>Kaydedildi ✓</h2><ul>{rows}</ul><p><a href='/burgaz'>Burgaz ekranına dön</a></p></body>"
    hidden = "".join(f"<input type=hidden name='{html.escape(k)}' value='{v}'>" for k, v in vals.items())
    return (style + f"<h2>{html.escape(dev['name'])}</h2><p>Bu eski fatura dönemleri eklensin mi?</p><ul>{rows}</ul>"
            f"<form method=post><input type=hidden name=ad value='{html.escape(ad)}'>{hidden}"
            "<button style='font-size:20px;padding:12px 24px;border-radius:14px;border:0;background:#8a7aa8;color:#fff'>Kaydet</button></form></body>")


# --- Xiaomi (ve diger) kameralar: laptoptaki go2rtc uzerinden (sadece 127.0.0.1:1984) ---------------
G2R_YOL = os.path.join(HERE, "veri", "go2rtc.json")   # {"adres": "http://100.x.x.x:1984"} koydeki telefon (Mert 2026-12-20)


def _g2r():
    try:
        with open(G2R_YOL) as f:
            a = (json.load(f) or {}).get("adres")
        if a:
            return a
    except Exception:  # noqa: BLE001
        pass
    return CONFIG.get("go2rtc", "http://127.0.0.1:1984")


# Koydeki telefon (Mert 2026-12-28): nabiz + uzaktan duzelt, bkz. koy_telefon.py
KOY_TELEFON = KoyTelefon(os.path.join(HERE, "veri"), lambda b, m: bildirim(b, m, "koy-telefon"), lambda k: ayar(k))


@app.route("/api/koy-telefon/nabiz", methods=["POST"])
def api_koy_telefon_nabiz():
    """Telefon dakikada bir buraya yazar (internete acik adres). Giris PIN ile degil, kurulumdaki anahtarla."""
    if not KOY_TELEFON.yetki(request.headers.get("X-Koy-Telefon", "")):
        return "izin yok", 403
    return KOY_TELEFON.nabiz(request.form), 200, {"Content-Type": "text/plain; charset=utf-8", "Cache-Control": "no-store"}


@app.route("/api/telefon/koy-telefon", methods=["GET", "POST"])
@login_required
def api_koy_telefon():
    if request.method == "POST":
        KOY_TELEFON.duzelt()
    return jsonify(KOY_TELEFON.durum())


@app.route("/api/koy-telefon/kur", methods=["POST"])
@login_required
def api_koy_telefon_kur():
    """Koydeki telefona yapistirilacak tek komut. Internete acik adreste yok."""
    host = _tailscale_adres()[0]
    if not host:
        return jsonify(ok=False, error="Laptopun Tailscale adresi okunamadı, biraz sonra tekrar dene"), 503
    return jsonify(ok=True, komut="curl -sL https://raw.githubusercontent.com/mertkusku39-lab/evim/main/termux-go2rtc.sh"
                                  f" | bash -s -- https://{host} {KOY_TELEFON.anahtar()}")


@app.route("/api/go2rtc-adres", methods=["GET", "POST"])
@login_required
def api_go2rtc_adres():
    """Xiaomi kameralari koydeki telefonun go2rtc'sinden al. Bos adres = laptoptaki go2rtc."""
    if request.method == "POST":
        a = ((request.get_json(silent=True) or {}).get("adres") or "").strip()
        if a:
            if not re.fullmatch(r"[0-9.]+(:[0-9]+)?", a):
                return jsonify(ok=False, error="Sadece IP yaz (örnek 100.1.2.3)"), 400
            a = "http://" + a + ("" if ":" in a else ":1984")
        os.makedirs(DATA_DIR, exist_ok=True)
        with open(G2R_YOL, "w") as f:
            json.dump({"adres": a}, f)
    return jsonify(ok=True, adres=_g2r())


@app.route("/xiaomi-kamera")
@login_required
def xiaomi_kamera_sayfa():
    return render_template("xiaomi_kamera.html")


# Kameralarin baktigi yer (Mert 2026-12-29)
XIAOMI_YER = {   # raporu yazan ajan icin: kamera nereye bakiyor (yeni kameralar, 29 Aralik 2026'dan beri)
    "Kamera_1": "Köy evinin önü: çimler, taşlı yol, veranda (kamelya) ve ön basamaklar. Gece çoğunlukla renkli. Yeni kamera.",
    "Kamera_2": "Çimlerin kümes tarafı: taşlı yolun ucu, ağaçlar, arkada garaj yolu. Tavuklar burada gezebilir, normaldir. Yeni kamera.",
    "Kamera_3": "Evin arka girişi: beton yol, musluk ve hortum, bahçe kapısı. Yeni kamera."}
XIAOMI_AD = {"Kamera_1": "Evin kamelya girişi", "Kamera_2": "Kümes önü çimler", "Kamera_3": "Ev arka giriş"}


def _xiaomi_kameralar():
    """Koy telefonunun bildigi kameralar; telefona sormaz (kayitli liste)."""
    return [{"id": a, "ad": XIAOMI_AD.get(a, a.replace("_", " ")), "xi": True}
            for a in sorted(x["ad"] for x in (KOY_TELEFON.d.get("kameralar") or {}).values())]


def _xiaomi_yokla():
    """Rapor icin: her kameraya baglan, video bicimini ya da hatayi yaz. Adres ve numaralar yazilmaz."""
    import requests
    from concurrent.futures import ThreadPoolExecutor
    kok = _g2r()

    def bak(k):
        t = time.time()
        try:
            r = requests.get(f"{kok}/api/streams", params={"src": k["id"], "video": "", "audio": ""}, auth=KOY_TELEFON.giris(kok), timeout=(4, 25))
            if r.status_code == 200:
                y = {"video": sorted({m for p in r.json().get("producers") or [] for m in p.get("medias") or []})}
            else:
                y = {"kod": r.status_code, "hata": r.text}
        except Exception as e:  # noqa: BLE001
            y = {"hata": type(e).__name__}
        if y.get("hata"):
            y["hata"] = re.sub(r"\S+://\S+|\d+(\.\d+){3}(:\d+)?|\d{6,}", "*", y["hata"])[:200]
        return {"id": k["id"], "sure": round(time.time() - t, 1), **y}

    ks = _xiaomi_kameralar()
    with ThreadPoolExecutor(4) as h:
        return list(h.map(bak, ks))


_xi_dene = {"calisiyor": False, "sonuc": None}


def _xiaomi_dene(ad):
    """Arka planda (2 dk surebilir) goruntu vermeyen kameranin ayarini arar."""
    def is_():
        try:
            _xi_dene["sonuc"] = KOY_TELEFON.dene(ad)
        finally:
            _xi_dene["calisiyor"] = False
    if not _xi_dene["calisiyor"]:
        _xi_dene.update(calisiyor=True, sonuc=None)
        threading.Thread(target=is_, daemon=True).start()


@app.route("/api/go2rtc-kameralar")
@login_required
def api_go2rtc_cams():
    """go2rtc'deki yayinlar (Xiaomi girisi yapilip kamera eklendiyse). go2rtc yoksa bos liste."""
    import requests
    try:
        st = requests.get(f"{_g2r()}/api/streams", auth=KOY_TELEFON.giris(_g2r()), timeout=3).json() or {}
    except Exception as e:  # noqa: BLE001
        return jsonify(ok=False, cams=[], error=str(e))
    return jsonify(ok=True, cams=[{"id": k, "name": XIAOMI_AD.get(k, k.replace("_", " "))} for k in sorted(st)])


@app.route("/g2r/api/<path:p>")
@login_required
def go2rtc_proxy(p):
    """go2rtc'nin HLS / goruntu adreslerini Evim uzerinden aktar (go2rtc disariya kapali kalsin)."""
    import requests
    if not re.fullmatch(r"(stream\.m3u8|frame\.jpeg|hls/[a-z0-9_.]+)", p):
        return "izin yok", 404
    try:
        r = requests.get(f"{_g2r()}/api/{p}", params=request.args, auth=KOY_TELEFON.giris(_g2r()), timeout=(3, 30), stream=True)
    except Exception:  # noqa: BLE001
        return "go2rtc'ye ulasilamiyor", 502
    from flask import Response
    return Response(r.iter_content(65536), status=r.status_code,
                    content_type=r.headers.get("Content-Type", "application/octet-stream"),
                    headers={"Cache-Control": "no-cache"})


# --- Xiaomi bulutu: Burgaz robot supurge (Mi Robot Vacuum-Mop 2 Pro), Mert 2026-12-07 ------------
_xi = {"cloud": None, "robots": None, "robots_t": 0, "status": {}, "robot": None}
ROBOT_TR = [("charging complet", "Şarjda (dolu)"), ("full", "Şarjda (dolu)"), ("go charg", "Şarja dönüyor"),
            ("return", "Şarja dönüyor"), ("charg", "Şarj oluyor"), ("sweep", "Süpürüyor"), ("clean", "Süpürüyor"),
            ("mop", "Siliyor"), ("pause", "Duraklatıldı"), ("idle", "Bekliyor"), ("sleep", "Uykuda"),
            ("error", "Hata"), ("fault", "Hata"), ("remote", "Elle kontrol"), ("map", "Harita çıkarıyor")]


ROBOT_CMDS = {"start": ["start-sweep", "start-clean"], "sweepmop": ["start-sweep-mop"], "mop": ["start-mop", "start-only-mop"],
              "stop": ["stop-sweeping", "stop-clean", "pause-sweeping"],
              "dock": ["start-charge", "back-charge", "return-to-dock"]}
ROBOT_SUC = {"silent": "Sessiz", "quiet": "Sessiz", "basic": "Normal", "standard": "Normal", "medium": "Orta",
             "strong": "Güçlü", "turbo": "Turbo", "max": "Maks"}


def _xcloud():
    import xiaomi_cloud
    if _xi["cloud"] is None:
        _xi["cloud"] = xiaomi_cloud.XiaomiCloud(os.path.join(DATA_DIR, "xiaomi.json"))
    return _xi["cloud"]


def _robots():
    """Xiaomi hesabindaki robot supurgeler: [(cihaz, spec, etiket)], Burgaz robotu (secilen) ilk sirada.
    Digerleri 'Annemin robotu' (Mert 2026-12-07). 10 dk onbellek."""
    import xiaomi_cloud
    c = _xcloud()
    if _xi["robots"] is None or time.time() - _xi["robots_t"] > 600:
        vac = [d for d in c.devices() if "vacuum" in str(d.get("model", ""))]
        if not vac:
            raise xiaomi_cloud.XiaomiError("Xiaomi hesabında robot süpürge bulunamadı")
        want = c.st.get("robot_did")
        want = want or vac[0].get("did")   # sort sirasinda liste bos gorunur, once disarida al
        vac.sort(key=lambda d: d.get("did") != want)
        labels = c.st.get("robot_labels") or {}
        out = []
        for i, d in enumerate(vac):
            try:   # bir robotun tarifi inmezse digerleri yine calissin
                spec = xiaomi_cloud.load_spec(d["model"], os.path.join(DATA_DIR, f"robot_spec_{d['model']}.json"))
            except Exception as e:  # noqa: BLE001
                spec = {"_error": f"Robot tarifi indirilemedi ({d.get('model')}): {str(e)[:120]}"}
            lab = labels.get(d["did"]) or ("Robot süpürge" if i == 0 else "Annemin robotu" if i == 1 else d.get("name") or f"Robot {i + 1}")
            out.append((d, spec, lab))
        # tarifi inmeyen varsa 1 dk sonra tekrar dene
        t = time.time() - (540 if any("_error" in sp for _, sp, _ in out) else 0)
        _xi["robots"], _xi["robots_t"], _xi["robot"] = out, t, out[0][0]
    return _xi["robots"]


def robot_status(force=False, did=None):
    """Tum robotlarin durumu (did verilirse sadece o)."""
    import xiaomi_cloud as X
    res = []
    for rob, spec, lab in _robots():
        if did and rob["did"] != did:
            continue
        hit = _xi["status"].get(rob["did"])
        if not force and hit and time.time() - hit[0] < 20:
            res.append(hit[1]); continue
        out = {"ok": True, "did": rob["did"], "name": lab, "model": rob.get("model"), "online": rob.get("isOnline", True)}
        if "_error" in spec:
            out.update(ok=False, error=spec["_error"]); res.append(out); continue
        st = X.find(spec, "property", ["status"], "vacuum") or X.find(spec, "property", ["status"])
        bat = X.find(spec, "property", ["battery-level"])
        suc = X.find(spec, "property", ["mode", "suction-level", "fan-level"], "vacuum")
        pairs = [x[:2] for x in (st, bat, suc) if x]
        out["cmds"] = [k for k, names in ROBOT_CMDS.items() if X.find(spec, "action", names)]
        rooms = (_xcloud().st.get("robot_rooms") or {}).get(rob["did"]) or {}
        out["rooms"] = sorted([[int(k), v] for k, v in rooms.items() if v], key=lambda x: x[1])
        try:
            vals = {(r.get("siid"), r.get("piid")): r.get("value") for r in _xcloud().get_props(rob["did"], pairs)}
        except Exception as e:  # noqa: BLE001
            out.update(ok=False, error=str(e)[:200]); res.append(out); continue
        if bat:
            out["battery"] = vals.get(bat[:2])
        if suc and "write" in suc[2].get("access", []) and suc[2].get("value-list"):
            out["suction"] = vals.get(suc[:2])
            out["suctions"] = [[x.get("value"), ROBOT_SUC.get(str(x.get("description", "")).lower(), x.get("description"))]
                               for x in suc[2]["value-list"]]
        if st:
            v = vals.get(st[:2])
            desc = next((x.get("description", "") for x in st[2].get("value-list", []) if x.get("value") == v), str(v))
            low = desc.lower()
            out["status_raw"] = desc
            out["status"] = next((tr for k, tr in ROBOT_TR if k in low), desc or "?")
            out["busy"] = any(k in low for k in ("sweep", "clean", "mop", "go charg", "return"))
        _xi["status"][rob["did"]] = (time.time(), out)
        res.append(out)
    return res


@app.route("/api/robot", methods=["GET", "POST"])
@login_required
def api_robot():
    import xiaomi_cloud as X
    if DEMO:
        return jsonify(ok=True, robots=[{"ok": True, "did": "d1", "name": "Robot süpürge", "battery": 87, "status": "Şarjda (dolu)", "busy": False,
                                        "cmds": ["start", "sweepmop", "mop", "stop", "dock"], "suction": 2, "suctions": [[0, "Sessiz"], [1, "Normal"], [2, "Orta"], [3, "Güçlü"]], "rooms": [[11, "Salon"], [12, "Yatak odası"], [13, "Mutfak"]]},
                                       {"ok": True, "did": "d2", "name": "Annemin robotu", "battery": 54, "status": "Süpürüyor", "busy": True}])
    c = _xcloud()
    if not c.logged_in:
        return jsonify(ok=False, setup=True, error="Xiaomi girişi yapılmamış")
    try:
        if request.method == "POST":
            j = request.get_json(silent=True) or {}
            hit = next(((r, sp) for r, sp, _ in _robots() if r["did"] == j.get("did")), None) or _robots()[0][:2]
            rob, spec = hit
            if "_error" in spec:
                return jsonify(ok=False, error=spec["_error"])
            if j.get("cmd") == "room":   # Viomi: eski miIO komutu, mod 0=supur 1=supur+sil 2=sil
                ids = [int(x) for x in (j.get("rooms") or [])][:10]
                if not ids:
                    return jsonify(ok=False, error="Oda seçilmedi"), 400
                c.rpc(rob["did"], "set_mode_withroom", [int(j.get("mode", 0)), 1, len(ids)] + ids)
            elif j.get("cmd") == "suction":
                suc = X.find(spec, "property", ["mode", "suction-level", "fan-level"], "vacuum")
                if not suc:
                    return jsonify(ok=False, error="Robot emiş gücü ayarını desteklemiyor"), 400
                c.set_prop(rob["did"], suc[0], suc[1], int(j.get("value", 0)))
            else:
                names = ROBOT_CMDS.get(j.get("cmd"))
                if not names:
                    return jsonify(ok=False, error="Bilinmeyen komut"), 400
                a = X.find(spec, "action", names)
                if not a:
                    return jsonify(ok=False, error="Robot bu komutu desteklemiyor"), 400
                c.action(rob["did"], a[0], a[1])
            time.sleep(2)
            robot_status(force=True, did=rob["did"])
        return jsonify(ok=True, robots=robot_status())
    except X.XiaomiError as e:
        return jsonify(ok=False, error=str(e))
    except Exception as e:  # noqa: BLE001
        import traceback
        fr = traceback.extract_tb(e.__traceback__)[-1]
        app.logger.exception("robot")
        return jsonify(ok=False, error=f"Robot okunamadı: {str(e)[:200]} ({os.path.basename(fr.filename)}:{fr.lineno} {fr.name})")


def _robot_room_hints(did):
    """Robotun zamanlamalarindaki oda adlari: '..._2_11_Oda5_12_Oda6' -> {11:'Oda5', 12:'Oda6'}."""
    hints = {}
    try:
        for row in _xcloud().rpc(did, "get_ordertime", []) or []:
            parts = str(row).split("_")
            for i in range(len(parts) - 1):
                if parts[i].isdigit() and 1 <= int(parts[i]) <= 64 and parts[i + 1] and not parts[i + 1].isdigit():
                    hints[int(parts[i])] = parts[i + 1]
    except Exception:  # noqa: BLE001
        pass
    return hints


@app.route("/robot-odalar", methods=["GET", "POST"])
@login_required
def page_robot_rooms():
    """Oda tuslari kurulumu: numarayi dene (robot o odaya gider), adini yaz, kaydet."""
    import html
    e = html.escape
    c, msg = _xcloud(), ""
    try:
        robots = _robots()
    except Exception as ex:  # noqa: BLE001
        return f"<p>Hata: {e(str(ex))}</p>"
    rooms = c.st.setdefault("robot_rooms", {})
    if request.method == "POST":
        did = request.form.get("did", "")
        try:
            if request.form.get("dene"):
                c.rpc(did, "set_mode_withroom", [0, 1, 1, int(request.form["dene"])])
                msg = f"Oda {e(request.form['dene'])} temizliği başlatıldı. Robot hangi odaya gidiyor, bak; sonra Durdur."
            elif request.form.get("dur"):
                rob, spec = next((r, sp) for r, sp, _ in robots if r["did"] == did)
                import xiaomi_cloud as X
                a = X.find(spec, "action", ROBOT_CMDS["stop"])
                c.action(did, a[0], a[1])
                d = X.find(spec, "action", ROBOT_CMDS["dock"])
                if d:
                    time.sleep(1); c.action(did, d[0], d[1])
                msg = "Durduruldu, şarja dönüyor."
            else:
                rooms[did] = {k[3:]: v.strip() for k, v in request.form.items() if k.startswith("ad_") and v.strip()}
                c.save(); _xi["status"] = {}
                msg = "Kaydedildi ✓ Oda tuşları Burgaz ekranında Robotlar panelinde."
        except Exception as ex:  # noqa: BLE001
            msg = "Hata: " + e(str(ex)[:200])
    btn = "font-size:15px;padding:6px 12px;border-radius:10px;border:0"
    out = ["<meta name=viewport content='width=device-width'><body style='font-family:sans-serif;background:#0d1117;color:#eee;padding:14px'>",
           "<h2>Robot oda tuşları</h2>",
           "<p style='color:#aaa;font-size:14px'>Robot odalara numara veriyor. Bir numaranın yanındaki <b>Dene</b>'ye bas, robot o odaya gider. "
           "Hangi oda olduğunu gör, <b>Durdur</b>'a bas, adını yaz. Hepsini yazınca <b>Kaydet</b>. Boş bıraktığın numaralar tuş olmaz.</p>"]
    if msg:
        out.append(f"<p style='background:#223;padding:10px;border-radius:10px'>{msg}</p>")
    for rob, spec, lab in robots:
        did = e(str(rob["did"]))
        saved = rooms.get(rob["did"]) or {}
        hints = _robot_room_hints(rob["did"])
        out.append(f"<h3>{e(lab)}</h3><form method=post style='margin:0 0 8px'><input type=hidden name=did value='{did}'>"
                   f"<button name=dur value=1 style='{btn};background:#e66;color:#fff'>■ Durdur ve şarja dön</button></form>")
        rows = []
        for n in range(1, 25):
            val = saved.get(str(n)) or ""
            hint = hints.get(n)
            rows.append(f"<tr><td style='padding:4px 8px'>{n}</td>"
                        f"<td><button form=d{did}{n} style='{btn}'>Dene</button></td>"
                        f"<td><input name=ad_{n} value='{e(val)}' placeholder='{e(hint or '')}' style='font-size:15px;padding:6px;border-radius:8px;width:150px'>"
                        f"{' <small style=color:#8c8>robotta: ' + e(hint) + '</small>' if hint else ''}</td></tr>")
        out.append(f"<form method=post><input type=hidden name=did value='{did}'><table>{''.join(rows)}</table>"
                   f"<button style='{btn};background:#ffb648;margin-top:8px;font-size:18px'>Kaydet</button></form>")
        out.append("".join(f"<form id=d{did}{n} method=post><input type=hidden name=did value='{did}'><input type=hidden name=dene value={n}></form>"
                           for n in range(1, 25)))
    return "".join(out) + "</body>"


@app.route("/robot-tarif")
@login_required
def page_robot_spec():
    """Teshis: robotlarin tum servis/ozellik/komutlari ve okunabilen degerleri (oda temizleme icin)."""
    import html
    import xiaomi_cloud as X
    e = html.escape
    out = ["<meta name=viewport content='width=device-width'><body style='font-family:sans-serif;background:#0d1117;color:#eee;padding:14px;font-size:13px'>",
           "<h2>Robot tarifi</h2><p>Bu sayfanın ekran görüntülerini Claude'a gönder.</p>"]
    try:
        robots = _robots()
    except Exception as ex:  # noqa: BLE001
        return "".join(out) + f"<p>Hata: {e(str(ex))}</p>"
    for rob, spec, lab in robots:
        out.append(f"<h3>{e(lab)} · {e(str(rob.get('model')))}</h3>")
        if "_error" in spec:
            out.append(f"<p>{e(spec['_error'])}</p>"); continue
        pairs = [(sv["iid"], pr["iid"]) for sv in spec.get("services", []) for pr in sv.get("properties", [])
                 if "read" in pr.get("access", [])]
        vals = {}
        for i in range(0, len(pairs), 15):
            try:
                for r in _xcloud().get_props(rob["did"], pairs[i:i + 15]):
                    vals[(r.get("siid"), r.get("piid"))] = r.get("value", f"kod {r.get('code')}")
            except Exception as ex:  # noqa: BLE001
                out.append(f"<p>okuma hatası: {e(str(ex)[:150])}</p>")
        for sv in spec.get("services", []):
            out.append(f"<p style='margin:10px 0 2px;color:#ffb648'><b>{sv['iid']} {e(X._short(sv.get('type')))}</b></p>")
            for pr in sv.get("properties", []):
                v = vals.get((sv["iid"], pr["iid"]), "")
                vl = ", ".join(f"{x.get('value')}={x.get('description')}" for x in pr.get("value-list", []))
                out.append(f"<div>· p{pr['iid']} {e(X._short(pr.get('type')))} [{e(','.join(pr.get('access', [])))}] = "
                           f"<b>{e(str(v)[:300])}</b> <span style='color:#888'>{e(vl[:200])}</span></div>")
            for ac in sv.get("actions", []):
                out.append(f"<div style='color:#7fd1ff'>▶ a{ac['iid']} {e(X._short(ac.get('type')))} in={e(str(ac.get('in')))}</div>")
        if request.args.get("oda"):   # Viomi vb. eski komutlarla oda/harita bilgisi deneme (sadece okuma)
            out.append("<p style='color:#ffb648'><b>Oda denemesi</b></p>")
            for m, prm in (("get_map", []), ("get_room_mapping", []), ("get_prop", ["cur_mapid", "map_num", "cur_map_id"]),
                           ("get_ordertime", []), ("get_consumables", [])):
                try:
                    r = _xcloud().rpc(rob["did"], m, prm)
                except Exception as ex:  # noqa: BLE001
                    r = "hata: " + str(ex)[:150]
                out.append(f"<div>{e(m)} → <b>{e(json.dumps(r, ensure_ascii=False)[:600])}</b></div>")
    return "".join(out) + "</body>"


@app.route("/xiaomi-giris", methods=["GET", "POST"])
@login_required
def page_xiaomi_login():
    """Xiaomi (Mi Home) hesabiyla giris: sifre kaydedilmez, sadece oturum anahtari laptopta kalir."""
    import html
    import xiaomi_cloud as X
    c, msg = _xcloud(), ""
    if request.method == "POST":
        if request.form.get("cikis"):
            c.logout(); msg = "Çıkış yapıldı."
        elif request.form.get("robot_did"):
            c.st["robot_did"] = request.form["robot_did"]; c.save()
            _xi.update(robots=None, status={}); msg = "Robot seçildi ✓"
        elif request.form.get("kod"):
            try:
                c.verify_code(request.form["kod"])
                _xi.update(robots=None, status={})
                msg = "Giriş tamam ✓"
            except Exception as e:  # noqa: BLE001
                msg = "Hata: " + html.escape(str(e))
        else:
            try:
                c.login(request.form.get("user", "").strip(), request.form.get("pw", ""), request.form.get("region", "sg"))
                _xi.update(robots=None, status={})
                msg = "Giriş tamam ✓"
            except X.Need2FA:
                msg = f"Xiaomi ek doğrulama istiyor: {c.code_target or 'telefonuna'} bir kod gönderildi. Kodu aşağıya yaz."
            except Exception as e:  # noqa: BLE001
                msg = "Hata: " + html.escape(str(e))
    state = ""
    if c.logged_in:
        try:
            state = "<p>Bağlı ✓</p>" + "".join(
                f"<p>{html.escape(r['name'])} ({html.escape(str(r.get('model')))}): {html.escape(str(r.get('status') or r.get('error')))} · pil %{r.get('battery')}</p>"
                for r in robot_status(force=True))
        except Exception as e:  # noqa: BLE001
            state = f"<p>Giriş var ama robot okunamadı: {html.escape(str(e))}</p>"
    if c.code_target and not c.logged_in:
        return ("<meta name=viewport content='width=device-width'><body style='font-family:sans-serif;background:#0d1117;color:#eee;padding:18px'>"
                f"<h2>Xiaomi doğrulama kodu</h2><p>{msg or 'Kod gönderildi.'}</p>"
                "<form method=post autocomplete=off><input name=kod inputmode=numeric placeholder='6 haneli kod' "
                "style='font-size:24px;padding:10px;border-radius:10px;width:200px;letter-spacing:4px'> "
                "<button style='font-size:18px;padding:10px 22px;border-radius:12px;border:0;background:#ffb648'>Onayla</button></form>"
                "<p style='color:#999;font-size:13px'>Kod gelmediyse 10 dk sonra baştan giriş yapabilirsin.</p>"
                "<form method=post><input type=hidden name=cikis value=1><button>Baştan başla</button></form></body>")
    if c.logged_in:   # hesaptaki tum cihazlar (robotlar secilebilir)
        try:
            devs = c.devices()
            sel = (_xi["robot"] or {}).get("did")   # Burgaz robotu (ilk sirada)
            rows = "".join(
                f"<tr><td>{html.escape(str(d.get('name')))}</td><td>{html.escape(str(d.get('model')))}</td>"
                f"<td>{'çevrimiçi' if d.get('isOnline') else 'çevrim dışı'}</td><td>"
                + (("<b>seçili</b>" if d.get("did") == sel else
                    f"<form method=post style='margin:0'><input type=hidden name=robot_did value='{html.escape(str(d.get('did')))}'><button>Burgaz robotu bu</button></form>")
                   if "vacuum" in str(d.get("model", "")) else "") + "</td></tr>" for d in devs)
            state += (f"<h3>Hesaptaki cihazlar ({len(devs)})</h3><table style='border-collapse:collapse' cellpadding=6>"
                      f"<tr><th align=left>Ad</th><th align=left>Model</th><th></th><th></th></tr>{rows}</table>")
        except Exception as e:  # noqa: BLE001
            state += f"<p>Cihaz listesi okunamadı: {html.escape(str(e))}</p>"
    regions = "".join(f"<option value='{k}' {'selected' if k == c.st.get('region', 'sg') else ''}>{v}</option>"
                      for k, v in (("sg", "Singapore"), ("de", "Europe"), ("ru", "Russia"), ("i2", "India"), ("cn", "China"), ("us", "USA")))
    inp = "style='font-size:18px;padding:10px;border-radius:10px;border:1px solid #555;width:100%;max-width:340px;margin:6px 0'"
    return ("<meta name=viewport content='width=device-width'><body style='font-family:sans-serif;background:#0d1117;color:#eee;padding:18px'>"
            f"<h2>Xiaomi hesabı (robot süpürge)</h2>{state}<p>{msg}</p>"
            f"<form method=post autocomplete=off><input name=user placeholder='Xiaomi e-posta / telefon / ID' {inp}><br>"
            f"<input name=pw type=password placeholder='Xiaomi şifresi' {inp}><br><select name=region {inp}>{regions}</select><br>"
            "<button style='font-size:18px;padding:10px 22px;border-radius:12px;border:0;background:#ffb648'>Giriş</button></form>"
            "<p style='color:#999;font-size:13px'>Şifre kaydedilmez; sadece Xiaomi'nin verdiği oturum anahtarı bu bilgisayarda saklanır.</p>"
            + ("<form method=post><input type=hidden name=cikis value=1><button>Çıkış yap</button></form>" if c.logged_in else "")
            + "<p><a href='/burgaz' style='color:#ffb648'>Burgaz ekranına dön</a></p></body>")


def ev_yil_faturadan(donemler, yil):
    """Burgaz evin gecmis aylari (Mert 2026-12-29: "bu yılki elektrik neden 2 aylık"). Evim'in sayimi 29 Kasim'da basladi; oncesi
    kapanmis fatura donemlerinden gelir: her donem gunlerine esit bolunur, gunler takvim aylarina toplanir -> {"2026-03": [kWh, TL]}."""
    import datetime
    out = {}
    for x in donemler or []:
        a, n = datetime.date.fromisoformat(x["start"]), _gun_farki(x["start"], x["end"])
        for i in range(n):
            k = (a + datetime.timedelta(days=i)).isoformat()[:7]
            if k.startswith(yil):
                q = out.setdefault(k, [0.0, 0.0])
                q[0] += x["kwh"] / n
                q[1] += x["tl"] / n
    return out


@app.route("/api/enerji-yil")
@login_required
def api_energy_year():
    """Bu yil ay ay kWh ve TL, enerji cihazi basina."""
    year = time.strftime("%Y")
    result = []
    for d in get_devices():
        if d.get("category") not in ENERGY_CATS:
            continue
        mine = {k: v for k, v in (_energy_log.get(d["id"], {}).get("months") or {}).items() if k.startswith(year)}
        tuya = tuya_month_stats(d["id"], year)
        if _koy_analizor([d]) is d:   # Mert'in Smart Life'tan gonderdigi gecmis aylar (koy analizoru)
            tuya = {**{k: v for k, v in KOY_GECMIS.items() if k.startswith(year)}, **tuya}
        months = []
        ev = burgaz_analizor_mu(d)
        fat = ev_yil_faturadan((d.get("bill") or {}).get("history"), year) if ev else {}
        for m in range(1, 13):
            key = f"{year}-{m:02d}"
            kwh = max(tuya.get(key, 0.0), mine.get(key, 0.0)) if (key in tuya or key in mine) else None
            if key in fat and fat[key][0] > (kwh or 0):
                months.append({"month": m, "kwh": round(fat[key][0], 2), "tl": round(fat[key][1], 2)})
                continue
            months.append({"month": m, "kwh": None if kwh is None else round(kwh, 2),
                           "tl": None if kwh is None else round(ev_tutar(d["id"], kwh, 30) if ev else month_cost(d["id"], kwh), 2)})
        have = [x for x in months if x["kwh"] is not None]
        result.append({"id": d["id"], "name": d["name"], "months": months,
                       "kwh": round(sum(x["kwh"] for x in have), 2), "tl": round(sum(x["tl"] for x in have), 2),
                       "source": "tuya" if tuya else "evim"})
    return jsonify(year=int(year), devices=result)


# --- Koy fatura kesimi (Mert 2026-12-12): okuma 3-4 ayda bir; son kesim tarihinden bu yana kac kWh / TL ---------
def _koy_fatura_path():
    return os.path.join(DATA_DIR, "koy_fatura.json")


def koy_since(dev_id, start):
    """start (YYYY-MM-DD) gununden bugune kWh ve TL. Gun kaydi varsa o, yoksa ayin toplami gune bolunur.
    TL: her ay kendi toplamina gore kademe (240 kWh ustu yuksek fiyat)."""
    import calendar
    import datetime
    e = _energy_log.get(dev_id, {})
    days = e.get("days") or {}
    months = {**KOY_GECMIS, **{k: v for k, v in (e.get("months") or {}).items() if v >= KOY_GECMIS.get(k, 0)}}
    d0 = datetime.date.fromisoformat(start)
    today = datetime.date.today()
    # ayin bir kismi kayitli (sayim ay ortasinda basladiysa): kayitsiz gunlere ayin kalan toplami bolunur
    kayitli = {}
    for k, v in days.items():
        t = kayitli.setdefault(k[:7], [0, 0.0])
        t[0] += 1
        t[1] += v
    per_month, est_days = {}, 0
    d = d0
    while d <= today:
        k, mk = d.isoformat(), d.strftime("%Y-%m")
        if k in days:
            v = days[k]
        elif mk in months and d < today:
            n, top = kayitli.get(mk, (0, 0.0))
            gecen = today.day if mk == today.strftime("%Y-%m") else calendar.monthrange(d.year, d.month)[1]
            v = max(0.0, months[mk] - top) / max(1, gecen - n)
            est_days += 1
        else:
            v = 0.0
        per_month[mk] = per_month.get(mk, 0.0) + v
        d += datetime.timedelta(days=1)
    tl = 0.0
    for mk, kwh in per_month.items():
        full = max(months.get(mk, 0.0), kwh)
        tl += kwh * (_prices.get(dev_id) or (TARIFF["high"] if full > TARIFF["limit"] else TARIFF["low"]))
    kwh = sum(per_month.values())
    return {"start": start, "fiyat": _prices.get(dev_id), "days": (today - d0).days + 1, "kwh": round(kwh, 1), "tl": round(tl, 2),
            "est_days": est_days, "months": [{"month": k, "kwh": round(v, 1)} for k, v in sorted(per_month.items())]}


# --- Enerji ajandasi (Mert 2026-12-19): Burgaz ekraninda takvim, gune dokununca koy + Burgaz ev o gun kac kWh / kac TL ---
# --- Gun boyu enerji profili (Mert 2026-12-19: ajandada "tum gunun grafigi"): analizorlerin 5 dk'lik ortalama akim / guc ---
GUN_DIR = os.path.join(HERE, "veri", "gunluk")
_gun_prof = {"gun": None, "veri": {}, "kayit": 0}
_gun_lock = threading.Lock()


def _gun_yol(gun):
    return os.path.join(GUN_DIR, gun + ".json")


def gun_profil_ekle(d, now):
    if d.get("category") not in ENERGY_CATS or not d.get("online"):
        return
    a, w = d.get("current"), d.get("power")
    if not isinstance(a, (int, float)) and not isinstance(w, (int, float)):
        return
    lt = time.localtime(now)
    gun, dk = time.strftime("%Y-%m-%d", lt), (lt.tm_hour * 60 + lt.tm_min) // 5 * 5
    with _gun_lock:
        if _gun_prof["gun"] != gun:
            _gun_kaydet(zorla=True)
            _gun_prof.update(gun=gun, veri=_load_json(_gun_yol(gun)) or {})
            try:   # 400 gunden eskileri sil
                for f in sorted(os.listdir(GUN_DIR))[:-400]:
                    os.remove(os.path.join(GUN_DIR, f))
            except OSError:
                pass
        b = _gun_prof["veri"].setdefault(d["id"], {}).setdefault(str(dk), [0.0, 0.0, 0])
        b[0] += float(a) if isinstance(a, (int, float)) else 0.0
        b[1] += float(w) if isinstance(w, (int, float)) else 0.0
        b[2] += 1
        if now - _gun_prof["kayit"] > 60:
            _gun_kaydet()


def _gun_kaydet(zorla=False):
    if not _gun_prof["gun"] or not _gun_prof["veri"]:
        return
    try:
        os.makedirs(GUN_DIR, exist_ok=True)
        _save_json(_gun_yol(_gun_prof["gun"]), _gun_prof["veri"])
        _gun_prof["kayit"] = time.time()
    except OSError:
        pass


@app.route("/api/enerji-gun")
@login_required
def api_enerji_gun():
    """?gun=YYYY-MM-DD: koy ve Burgaz ev analizorunun o gunki 5 dk'lik akim / guc ortalamalari [[dakika, A, W], ...]."""
    gun = request.args.get("gun") or time.strftime("%Y-%m-%d")
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", gun):
        return jsonify(error="gun YYYY-MM-DD olmali"), 400
    with _gun_lock:
        veri = dict(_gun_prof["veri"]) if _gun_prof["gun"] == gun else (_load_json(_gun_yol(gun)) or {})
    out = {}
    for anahtar, dev in (("koy", koy_analizor()), ("ev", burgaz_analizor())):
        if not dev:
            continue
        p = veri.get(dev["id"]) or {}
        out[anahtar] = [[int(k), round(v[0] / v[2], 2), round(v[1] / v[2])] for k, v in sorted(p.items(), key=lambda x: int(x[0])) if v[2]]
    return jsonify(gun=gun, seri=out)


@app.route("/api/enerji-ajanda")
@login_required
def api_enerji_ajanda():
    """?ay=YYYY-MM (bos = bu ay). Gun gun kWh ve TL; TL o ayin o gune kadarki toplamina gore kademe (240 kWh ustu yuksek fiyat)."""
    import calendar
    ay = request.args.get("ay") or time.strftime("%Y-%m")
    if not re.fullmatch(r"\d{4}-\d{2}", ay):
        return jsonify(error="ay YYYY-MM olmali"), 400
    y, m = int(ay[:4]), int(ay[5:])
    gun_say = calendar.monthrange(y, m)[1]
    out, ilk = {}, None
    for anahtar, ad, dev in (("koy", "Köy", koy_analizor()), ("ev", "Burgaz ev", burgaz_analizor())):
        if not dev:
            continue
        e = _energy_log.get(dev["id"], {})
        days = e.get("days") or {}
        if days:
            ilk = min(ilk or "9999", min(days))
        birikim, gunler = 0.0, {}
        for g in range(1, gun_say + 1):
            k = f"{ay}-{g:02d}"
            if k not in days:
                continue
            kwh = float(days[k] or 0)
            if dev["id"] in _prices:
                tl = kwh * _prices[dev["id"]]
            else:   # kademe: o ay icinde 240 kWh'ye kadar dusuk, ustu yuksek (gun sinirdan gecerse bolunur)
                dusuk = max(0.0, min(kwh, TARIFF["limit"] - birikim))
                tl = dusuk * TARIFF["low"] + (kwh - dusuk) * TARIFF["high"]
            birikim += kwh
            gunler[k] = {"kwh": round(kwh, 2), "tl": round(tl, 2)}
        out[anahtar] = {"ad": ad, "gunler": gunler, "kwh": round(sum(x["kwh"] for x in gunler.values()), 1),
                        "tl": round(sum(x["tl"] for x in gunler.values()), 2)}
        tam = (e.get("months") or {}).get(ay) or 0
        if dev["id"] in _prices and tam > out[anahtar]["kwh"]:   # gun kaydi ay ortasinda basladiysa toplam yine ayin tamami
            out[anahtar].update(kwh=round(tam, 1), tl=round(tam * _prices[dev["id"]], 2))
    return jsonify(ay=ay, bugun=time.strftime("%Y-%m-%d"), ilk=ilk, analizor=out)


@app.route("/api/telefon/koy-elektrik")
@login_required
def api_telefon_koy_elektrik():
    """Mert 2026-12-27: telefonda Koy bolumunde elektrik sayfasi. Anlik akim / voltaj / guc, son 1 saat, bugun ve bu ay.
    Gunluk ve aylik tablo ayni uclardan gelir: /api/enerji-ajanda, /api/enerji-gun, /api/enerji-yil."""
    d = koy_analizor()
    if not d:
        return jsonify(error="Köy analizörü bulunamadı"), 404
    ac = bool(d.get("online"))
    gun, ay, fiyat = d.get("kwh_today"), d.get("kwh_month"), d.get("price")
    kesim = (_load_json(_koy_fatura_path()) or {}).get("tarih")
    return jsonify(id=d["id"], online=ac, a=d.get("current") if ac else None, v=d.get("voltage") if ac else None,
                   w=d.get("power") if ac else None, fatura=koy_since(d["id"], kesim) if kesim else None, gecmis=d.get("history") or [],
                   bugun=None if gun is None else {"kwh": gun, "tl": round(gun * fiyat, 2) if fiyat else None},
                   ay=None if ay is None else {"kwh": ay, "tl": round(month_cost(d["id"], ay), 2)})


@app.route("/api/telefon/hidrofor-kuyu")
@login_required
def api_telefon_hidrofor_kuyu():
    """Mert 2026-12-27: telefonda Koy > "Hidrofor ve kuyu": hidrofor ve kuyunun son 1 haftalik calismasi + su anki durumu."""
    devs = get_devices()
    kuyu, simdi = collections.defaultdict(lambda: [0, 0]), time.time()
    log = _load_json(_well_path())
    for bas, son in [(x["start"], x["end"]) for x in log.get("runs", [])] + [(b, simdi) for b in log.get("cur", {}).values()]:
        kuyu[time.strftime("%Y-%m-%d", time.localtime(bas))][1] += 1
        while bas < son:                                # gece yarisini asan calismayi gunlere bol
            lt = time.localtime(bas)
            bitis = min(son, time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday + 1, 0, 0, 0, 0, 0, -1)))
            kuyu[time.strftime("%Y-%m-%d", lt)][0] += bitis - bas
            bas = bitis
    satir = [{"gun": x["day"], "h": {k: x[k] for k in ("sec", "starts", "kwh", "tl")},
              "k": {"sec": int(kuyu[x["day"]][0]), "starts": kuyu[x["day"]][1]}} for x in _pump_satir()[0]]

    def durum(d, alan):
        if not d:
            return None
        ac = d.get("online") is not False
        return {"online": ac, "calisiyor": bool(ac and d[alan].get("running")), "acik": bool(ac and d.get("on")),
                "w": d.get("power") if ac else None}
    kuyular = sorted((d for d in devs if "well" in d), key=lambda d: d.get("online") is False)
    return jsonify(gunler=satir, hidrofor=durum(_koy_pump(devs), "pump"), kuyu=durum(kuyular[0] if kuyular else None, "well"), guvercin=_guvercin_durum())


@app.route("/api/telefon/burgaz-enerji")
@login_required
def api_telefon_burgaz_enerji():
    """Mert 2026-12-27: telefon ana sayfasindan acilan "Burgaz elektrik doğalgaz" sayfasi: anlik degerler, elektrik faturasi, dogalgaz."""
    out = {"gaz": GAZ.durum()}
    d = burgaz_analizor()
    if d:
        ac = bool(d.get("online"))
        gun, ay, fiyat = d.get("kwh_today"), d.get("kwh_month"), d.get("price")
        out.update(id=d["id"], online=ac, a=d.get("current") if ac else None, v=d.get("voltage") if ac else None,
                   w=d.get("power") if ac else None, gecmis=d.get("history") or [], fatura=d.get("bill"),
                   bugun=None if gun is None else {"kwh": gun, "tl": round(gun * fiyat, 2) if fiyat else None},
                   ay=None if ay is None else {"kwh": ay, "tl": round(ev_tutar(d["id"], ay, 30), 2)})
    return jsonify(out)


@app.route("/api/koy-fatura", methods=["GET", "POST"])
@login_required
def api_koy_bill():
    import datetime
    st = _load_json(_koy_fatura_path())
    if request.method == "POST":
        t = str((request.get_json(silent=True) or {}).get("tarih", ""))
        try:
            if datetime.date.fromisoformat(t) > datetime.date.today():
                return jsonify(error="Tarih ileride olamaz"), 400
        except ValueError:
            return jsonify(error="Tarih anlaşılmadı"), 400
        st["tarih"] = t
        os.makedirs(DATA_DIR, exist_ok=True)
        _save_json(_koy_fatura_path(), st)
    if not st.get("tarih"):
        return jsonify(tarih=None)
    try:
        a = _koy_analizor(get_devices())
    except Exception:  # noqa: BLE001
        a = None
    if not a:
        return jsonify(tarih=st["tarih"], error="Köy analizörü bulunamadı")
    return jsonify(tarih=st["tarih"], **koy_since(a["id"], st["tarih"]))


@app.route("/api/rapor/koy-fatura", methods=["POST"])
def api_rapor_koy_fatura():
    """Mert'in gonderdigi koy faturasindan okunan degerler (rapor anahtariyla): {tarih: son okuma, kwh, tl: KDV dahil tutar}.
    Mert 2026-12-27: "hesap bu iste" -> koyde kademe yok, birim fiyat = tutar / kWh; koy analizoru ve ayni sayactaki bahce sigortasi."""
    if not _rapor_yetki():
        return jsonify(error="Anahtar geçersiz"), 403
    import datetime
    j = request.get_json(silent=True) or {}
    try:
        tarih = datetime.date.fromisoformat(str(j["tarih"]))
        fiyat = round(float(j["tl"]) / float(j["kwh"]), 5)
        if tarih > datetime.date.today() or not 0 < fiyat < 100:
            raise ValueError("tarih ya da fiyat olmaz")
    except (KeyError, TypeError, ValueError, ZeroDivisionError) as e:
        return jsonify(error=f"{e!r}"[:200]), 400
    koy = koy_analizor()
    if not koy:
        return jsonify(error="Köy analizörü bulunamadı"), 404
    cihaz = [koy] + [d for d in get_devices() if d.get("category") in ENERGY_CATS and "bahce" in _tr_ascii(d["name"]) and d["id"] != koy["id"]]
    onceki = {d["name"]: _prices.get(d["id"]) for d in cihaz}
    os.makedirs(DATA_DIR, exist_ok=True)
    for d in cihaz:
        _prices[d["id"]] = fiyat
    _save_json(PRICE_PATH, _prices)
    st = _load_json(_koy_fatura_path()) or {}
    st.update(tarih=tarih.isoformat(), fatura={"tarih": tarih.isoformat(), "kwh": float(j["kwh"]), "tl": float(j["tl"])})
    _save_json(_koy_fatura_path(), st)
    p = _load_json(_pump_path()) or {}      # hidroforun kayitli gunleri de yeni fiyatla
    for g in (p.get("days") or {}).values():
        g["tl"] = round(g.get("wh", 0) / 1000 * fiyat, 3)
    if p:
        _save_json(_pump_path(), p)
    _cache["devs"] = None
    return jsonify(fiyat=fiyat, onceki=onceki, tarih=st["tarih"], hesap=koy_since(koy["id"], st["tarih"]), ay=month_cost(koy["id"], koy.get("kwh_month") or 0))


# --- Tuya Smart / Smart Life hesabi: QR ile giris (Mert 2026-12-10, gelistirici kotasi doldu) ---------
@app.route("/smartlife-giris")
@login_required
def page_smartlife():
    return render_template("smartlife.html", demo=DEMO)


@app.route("/api/smartlife", methods=["GET"])
@login_required
def api_smartlife():
    if SL is None:
        return jsonify(demo=True)
    return jsonify(SL.summary())


@app.route("/api/smartlife/qr", methods=["POST"])
@login_required
def api_smartlife_qr():
    if SL is None:
        return jsonify(error="Demo modunda çalışmaz."), 400
    kod = str((request.get_json(silent=True) or {}).get("kod", "")).strip()
    if not kod:
        return jsonify(error="Kullanıcı kodunu yaz."), 400
    try:
        token = SL.start_qr(kod)
    except Exception as e:  # noqa: BLE001
        return jsonify(error=str(e)), 400
    return jsonify(token=token, qr="tuyaSmart--qrLogin?token=" + token)


@app.route("/api/smartlife/kontrol", methods=["POST"])
@login_required
def api_smartlife_check():
    b = request.get_json(silent=True) or {}
    try:
        ok = SL.check_qr(str(b.get("token", "")), str(b.get("kod", "")).strip())
    except Exception as e:  # noqa: BLE001
        return jsonify(ok=False, error=str(e))
    if ok:
        _cache["devs"] = None
    return jsonify(ok=ok, **SL.summary())


@app.route("/api/smartlife/cikis", methods=["POST"])
@login_required
def api_smartlife_logout():
    if SL is not None:
        SL.logout()
        _cache["devs"] = None
    return jsonify(ok=True)


@app.route("/api/senaryolar")
@login_required
def api_scenes():
    if SL is None or not SL.active:
        return jsonify(scenes=[], error="Tuya Smart bağlı değil")
    try:
        return jsonify(scenes=SL.scenes())
    except Exception as e:  # noqa: BLE001
        return jsonify(scenes=[], error=str(e))


@app.route("/api/senaryo/<home_id>/<scene_id>", methods=["POST"])
@login_required
def api_scene_run(home_id, scene_id):
    try:
        SL.run_scene(int(home_id) if str(home_id).isdigit() else home_id, scene_id)
    except Exception as e:  # noqa: BLE001
        return jsonify(error=str(e)), 400
    _cache["devs"] = None
    return jsonify(ok=True)


@app.route("/api/koy-tekli-kapi", methods=["GET", "POST"])
@login_required
def api_koy_tekli_kapi():
    """Mert 2026-12-12: koy ekraninda 'Köy tekli kapı aç' Tikla-Calistir senaryosu icin dugme."""
    sc = find_scene(("tekli",), ("kapı", "kapi"), koy=True)
    if not sc:
        return jsonify(found=False)
    if request.method == "POST":
        try:
            run_scene(sc)
        except Exception as e:  # noqa: BLE001
            return jsonify(error=f"Senaryo çalışmadı: {e}"), 502
    return jsonify(found=True, name=sc["name"])


@app.route("/senaryolar")
@login_required
def page_scenes():
    """Tuya Smart 'Dokun-Calistir' senaryolari: liste + Calistir (Mert 2026-12-10)."""
    return ("<meta charset=utf-8><meta name=viewport content='width=device-width'>"
            "<body style='font-family:sans-serif;background:#111827;color:#eee;padding:16px'>"
            "<a href='/' style='color:#93c5fd'>← Evim</a><h2>Tuya Smart senaryoları</h2><div id=l>Okunuyor…</div>"
            "<script>async function load(){const r=await (await fetch('/api/senaryolar')).json();"
            "const l=document.getElementById('l');if(r.error&&!r.scenes.length){l.textContent=r.error;return}"
            "l.innerHTML=r.scenes.map(s=>`<div style='background:#1f2937;border-radius:12px;padding:12px;margin:8px 0;"
            "display:flex;justify-content:space-between;align-items:center'><span>${s.name}</span>"
            "<button style='font-size:16px;padding:8px 14px;border-radius:10px;border:0;background:#f59e0b' "
            "onclick=\"run(this,'${s.home}','${s.id}')\">Çalıştır</button></div>`).join('')||'Senaryo yok.'}"
            "async function run(b,h,i){b.textContent='…';const r=await (await fetch(`/api/senaryo/${h}/${i}`,{method:'POST'})).json();"
            "b.textContent=r.ok?'✓ Çalıştı':'Hata';if(!r.ok)alert(r.error)}load()</script>")


# --- sulama krokisi: fotograf + tiklanabilir bolgeler --------------------------
# Fotograf ve bolgeler sadece tablette durur (veri/ klasoru, GitHub'a gitmez).
DATA_DIR = os.path.join(HERE, "veri")
SULAMA_PATH = os.path.join(DATA_DIR, "sulama.json")
SULAMA_PHOTO = os.path.join(DATA_DIR, "sulama.jpg")
# Koy bahcesi 3B cizimindeki hazir bolgeler (plan koordinati, metre: x soldan saga, y evden cardaga)
SULAMA_VERSION = 2
DEFAULT_ZONES = [
    {"id": "z1", "name": "Çim 1", "points": [[11, 16], [21, 16], [21, 27], [11, 27]]},
    {"id": "z7", "name": "Çim 2", "points": [[11, 27], [21, 27], [21, 42], [11, 42]]},
    {"id": "z3", "name": "Çit boyu", "points": [[4.6, 15], [6.2, 15], [6.2, 34], [4.6, 34]]},
    {"id": "z6", "name": "Sebze bahçesi", "points": [[13, 43], [23, 43], [23, 49], [13, 49]]},
    {"id": "z8", "name": "Ev musluğu", "points": [[20.4, 13.6], [22.2, 13.6], [22.2, 15.6], [20.4, 15.6]]},
]


@app.route("/api/sulama", methods=["GET", "POST"])
@login_required
def api_sulama():
    if request.method == "POST":
        zones = (request.get_json(silent=True) or {}).get("zones")
        if not isinstance(zones, list):
            return jsonify(error="Bölgeler okunamadı"), 400
        os.makedirs(DATA_DIR, exist_ok=True)
        _save_json(SULAMA_PATH, {"v": SULAMA_VERSION, "zones": zones, "z6": True, "z6b": True, "z4gone": True, "z2gone": True, "z1split": True, "z8": True, "z5gone": True})
        return jsonify(ok=True)
    data = _load_json(SULAMA_PATH)
    zones = data.get("zones") if data.get("v") == SULAMA_VERSION else None
    if zones is not None and not data.get("z1split"):   # cimde 2 vana var: cim ikiye bolundu
        out = []
        for z in zones:
            if z.get("id") == "z1" and z.get("points") == [[11, 16], [21, 16], [21, 42], [11, 42]]:
                out.append({**z, "name": "Çim 1", "points": [[11, 16], [21, 16], [21, 27], [11, 27]]})
                out.append(dict(next(d for d in DEFAULT_ZONES if d["id"] == "z7")))
            else:
                out.append(z)
        zones = out
        data["z1split"] = True
        _save_json(SULAMA_PATH, {**data, "zones": zones})
    if zones is not None and not data.get("z2gone"):   # Mert istegi: ev onu ve agac sirasi bolgeleri kaldirildi
        zones = [z for z in zones if z.get("id") not in ("z4", "z2")]
        data["z4gone"] = data["z2gone"] = True
        _save_json(SULAMA_PATH, {**data, "zones": zones})
    if zones is not None and data.get("z6") and not data.get("z6b"):   # sebze bahcesi cardaga kadar kisaltildi
        for z in zones:
            if z.get("id") == "z6" and z.get("points") == [[6, 43], [23, 43], [23, 49], [6, 49]]:
                z["points"] = [[13, 43], [23, 43], [23, 49], [13, 49]]
        data["z6b"] = True
        _save_json(SULAMA_PATH, {**data, "zones": zones})
    if zones is not None and not data.get("z5gone"):   # Mert istegi: cardak bolgesi kaldirildi
        zones = [z for z in zones if z.get("id") != "z5"]
        data["z5gone"] = True
        _save_json(SULAMA_PATH, {**data, "zones": zones})
    if zones is not None and not data.get("z8"):   # ev kosesine eklenen musluk
        if not any(z.get("id") == "z8" for z in zones):
            zones.append(dict(next(z for z in DEFAULT_ZONES if z["id"] == "z8")))
        data["z8"] = True
        _save_json(SULAMA_PATH, {**data, "zones": zones})
    if zones is not None and not data.get("z6"):   # sonradan eklenen sebze bahcesi bolgesi
        zones.append(dict(next(z for z in DEFAULT_ZONES if z["id"] == "z6")))
        _save_json(SULAMA_PATH, {"v": SULAMA_VERSION, "zones": zones, "z6": True, "z6b": True, "z4gone": True, "z2gone": True, "z1split": True, "z8": True, "z5gone": True})
    return jsonify(zones=zones or DEFAULT_ZONES, photo=os.path.exists(SULAMA_PHOTO),
                   photo_ver=int(os.path.getmtime(SULAMA_PHOTO)) if os.path.exists(SULAMA_PHOTO) else 0)


@app.route("/api/sulama/foto", methods=["POST"])
@login_required
def api_sulama_photo():
    raw = request.get_data()
    if not raw or len(raw) > 8 * 1024 * 1024 or raw[:3] != b"\xff\xd8\xff":
        return jsonify(error="JPEG fotoğraf gönder (en fazla 8 MB)"), 400
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(SULAMA_PHOTO, "wb") as f:
        f.write(raw)
    return jsonify(ok=True)


@app.route("/sulama/foto")
@login_required
def sulama_photo():
    if not os.path.exists(SULAMA_PHOTO):
        return "", 404
    return send_file(SULAMA_PHOTO, mimetype="image/jpeg", max_age=0)


@app.route("/api/kilit", methods=["POST"])
@login_required
def api_unlock():
    """'Tum cihazlar' bolumunun sifresi. config.json'da 'kilit_pin' yoksa giris PIN'i kullanilir."""
    code = str(CONFIG.get("kilit_pin") or PIN or "").strip()
    given = str((request.get_json(silent=True) or {}).get("pin", "")).strip()
    if not code or given == code:
        return jsonify(ok=True)
    return jsonify(ok=False, error="Şifre yanlış"), 403


_login_fail = {"n": 0, "until": 0}   # yanlis PIN sayaci (tum istemciler icin ortak: internete acikken tahmin engeli)


@app.route("/giris", methods=["GET", "POST"])
def login():
    error = None
    nxt = request.args.get("next", "")   # PIN'den sonra acilmak istenen sayfaya geri don (ornek /enerji-test)
    sonra = nxt if nxt.startswith("/") and not nxt.startswith("//") and "\\" not in nxt else url_for("index")
    istek = _bekleyen.get(session.get("bekle"))
    if istek and time.time() - istek["t"] > CIHAZ_BEKLE:
        istek = None
    if request.method == "GET" and request.args.get("bekle"):            # bekleme ekrani 3 sn'de bir sorar
        durum = "tamam" if giris_var() else istek["durum"] if istek else "bitti"
        if durum == "onay":
            _bekleyen.pop(session.pop("bekle"), None)
            _chz_ekle()
            durum = "tamam"
        elif durum in ("ret", "bitti"):
            session.pop("bekle", None)
        r = jsonify(durum=durum, git=sonra)
        r.headers["Cache-Control"] = "no-store"
        return r
    if request.method == "POST":
        now = time.time()
        if now < _login_fail["until"]:
            error = f"Çok fazla yanlış deneme. {int((_login_fail['until'] - now) // 60) + 1} dk sonra tekrar dene."
        elif hmac.compare_digest(request.form.get("pin", ""), PIN):
            _login_fail.update(n=0, until=0)
            if not ayar("giris_onay") or is_local() or giris_var():      # laptopun kendisi her zaman girer (kurtarma yolu)
                if not giris_var() or not session.get("c"):
                    _chz_ekle()
                return redirect(sonra)
            error = _bekle_ac()
            if not error:
                return redirect(request.full_path.rstrip("?"))           # bekleme ekrani (yenilemede PIN tekrar gonderilmesin)
        else:
            _login_fail["n"] += 1
            NOBETCI.yanlis_pin()
            if _login_fail["n"] >= 5:
                _login_fail.update(n=0, until=now + 900)
                error = "5 kez yanlış girildi. 15 dakika kilitlendi."
            else:
                error = "PIN yanlış"
    nx = request.args.get("next", "")
    bek = istek if request.method == "GET" and istek and istek["durum"] in ("bekliyor", "onay") else None
    return render_template("login.html", error=error, kod=bek and bek["kod"], notlar=nx.startswith("/notlar"), dosyalar=nx.startswith("/dosyalar"))


# --- ilk kurulum (sadece bu cihazin kendisinden) ------------------------------
def via_internet():
    """Istek Tailscale Funnel (internete acik adres) uzerinden mi geldi."""
    return bool(request.headers.get("Tailscale-Funnel-Request"))


def is_local():
    # Tailscale Funnel / baska bir ters vekil uzerinden gelen istek de 127.0.0.1'den gelir: onlari "yerel" sayma
    if request.headers.get("Tailscale-Funnel-Request") or request.headers.get("X-Forwarded-For") \
            or request.headers.get("Tailscale-User-Login"):
        return False
    return request.remote_addr in ("127.0.0.1", "::1")


@app.route("/kurulum", methods=["GET", "POST"])
def setup():
    if not is_local():
        return "Kurulum sadece uygulamanın çalıştığı cihazdan yapılabilir.", 403
    if not DEMO and not request.args.get("degistir"):
        return redirect(url_for("index"))
    error = None
    if request.method == "POST":
        f = request.form
        new = {
            "access_id": f.get("access_id", "").strip(),
            "access_secret": f.get("access_secret", "").strip(),
            "region": f.get("region", "eu"),
            "pin": f.get("pin", "").strip(),
            "secret_key": CONFIG.get("secret_key") or os.urandom(24).hex(),
            "port": CONFIG.get("port", 5000),
        }
        if not new["access_id"] or not new["access_secret"]:
            error = "Access ID ve Access Secret gerekli."
        else:
            try:
                test = TuyaCloud(new["access_id"], new["access_secret"], new["region"])
                count = len(test.list_devices())
            except Exception as e:  # noqa: BLE001
                error = f"Tuya'ya bağlanılamadı: {e}. Anahtarları ve bölgeyi kontrol et."
            else:
                with open(CONFIG_PATH, "w", encoding="utf-8") as fh:
                    json.dump(new, fh, ensure_ascii=False, indent=2)
                load_config()
                _chz_ekle()
                return render_template("setup.html", done=True, count=count)
    return render_template("setup.html", error=error, form=request.form)


# --- sayfalar ve API ---------------------------------------------------------
@app.route("/")
@login_required
def index():
    r = app.make_response(render_template("index.html", demo=DEMO, local=is_local(), calisan=RUNNING_HEAD or ""))
    r.headers["Cache-Control"] = "no-store"   # guncellemeden sonra ekran bellekteki eski sayfayi gostermesin
    return r


@app.route("/secim")
@login_required
def secim():
    """Burgaz tabletinin acilis ekrani: Koy ekrani mi, Burgaz ev ekrani mi?"""
    return render_template("secim.html")


# --- Ev haritasi (Mert 2026-12-28): ekran seciminin altindaki ufak buton. Butun cihazlar tek bakista, sadece bakilir, kumanda yok.
HARITA_KOY = ("bahce", "kumes", "kanarya", "mustem", "kamelya", "spot", "somine", "kuyu", "hidrof", "hidraf", "sula", "vana", "valf",
              "cicek", "rotor", "depo", "ana su", "tekli", "guvercin")


def _harita_veri():
    devs = get_devices()
    kullanilan, gruplar, uyari = set(), [], []

    def koyde(d):
        n = _tr_ascii(d["name"])
        return is_koy(d["name"]) or any(w in n for w in HARITA_KOY) and "giris" not in n

    def nokta(d, acik, yazi, ad=None):
        """acik: True yesil, False gri. Baglantisi yoksa / pili zayifsa o one gecer."""
        kullanilan.add(d["id"])
        pil = d.get("battery")
        zayif = isinstance(pil, (int, float)) and pil <= 20
        if d.get("online") is False:
            durum, yazi = "yok", "Bağlantı yok" + (f", son pil %{pil}" if zayif else "")
        elif zayif:
            durum, yazi = "pil", yazi + f", pil %{pil}"
        else:
            durum = "acik" if acik else "kapali"
        return {"ad": (ad or d["name"]).strip(), "d": durum, "y": yazi}

    def grup(kod, ad, ev, noktalar):
        if noktalar:
            gruplar.append({"kod": kod, "ad": ad, "ev": ev, "n": noktalar})

    def ac(d):
        return "Açık" if d.get("on") else "Kapalı"
    bul = {d["id"]: d for d in devs}
    # isiklar: her tus degil her cihaz bir nokta
    L = []
    for x in _anne_isiklar():
        say = sum(bool(t["on"]) for t in x["tuslar"])
        L.append(nokta(bul[x["id"]], say > 0, f"{say} / {len(x['tuslar'])} açık" if len(x["tuslar"]) > 1 else ("Açık" if say else "Kapalı"), x["ad"]))
    grup("kisik", "Köy ışıkları", "koy", L)
    grup("bisik", "Burgaz ışıkları", "burgaz", [nokta(bul[x["id"]], x["on"], "Açık" if x["on"] else "Kapalı", x["ad"]) for x in _burgaz_isiklar()])
    # sulama bolgeleri
    L, bolgeler = [], []
    for z in (_load_json(SULAMA_PATH) or {}).get("zones") or []:
        d = bul.get(z.get("device_id"))
        if not d:
            continue
        g = next((x for x in d.get("gangs") or [] if x.get("code") == z.get("code")), None)
        on = bool((g or d).get("on")) and d.get("online") is not False
        ad = {"Cicekler": "Çiçekler"}.get(z.get("name"), z.get("name") or d["name"])
        L.append(nokta(d, on, "Su akıyor" if on else "Kapalı", ad))
        bolgeler.append({"ad": ad, "on": on, "yok": d.get("online") is False})
    grup("sula", "Sulama", "koy", L)
    # kuyu, hidrofor, depo
    L = []
    pump, kuyu = _koy_pump(devs), next(iter(sorted((d for d in devs if "well" in d), key=lambda d: d.get("online") is False)), None)
    su = {"kuyu": None, "hidrofor": None, "depo": None, "bolgeler": bolgeler}
    for d in devs:
        if d["id"] in kullanilan or not ("pump" in d or "well" in d or "tank" in d or "ana su" in _tr_ascii(d["name"])):
            continue
        ca = (d.get("well") or d.get("pump") or {}).get("running")
        t = (d.get("tank") or {}).get("full")
        yazi = "Çalışıyor" if ca else "Duruyor" if ("well" in d or "pump" in d) else "Dolu" if t else "Dolu değil" if t is False else "Bağlı"
        L.append(nokta(d, bool(ca or t or not ("well" in d or "pump" in d or "tank" in d)), yazi))
        if "tank" in d and "pump" not in d and d.get("online") is not False and t is not None:
            su["depo"] = t
    grup("kuyu", "Kuyu ve hidrofor", "koy", L)
    for ad, d, alan in (("kuyu", kuyu, "well"), ("hidrofor", pump, "pump")):
        if d and d.get("online") is not False:
            su[ad] = {"on": bool(d[alan].get("running")), "w": d.get("power")}
    # kapilar
    gk = GKAPI.ozet() if ayar("garaj_kapi") else {}
    kapi = {"acik": "Açık", "kapali": "Kapalı"}.get(gk.get("durum"))
    L = [{"ad": "Köy garaj kapısı", "d": "acik" if gk.get("durum") == "acik" else "kapali", "y": (kapi + " · " + _zaman_tr(gk.get("t"))) if kapi else "Durumu bilinmiyor"}] if gk or DEMO else []
    kapilar = [d for d in devs if "door_open" in d and "tank" not in d and d["id"] not in kullanilan]
    sensor = lambda d: nokta(d, d["door_open"], "Açık" if d["door_open"] else "Kapalı")
    grup("kkapi", "Köy kapıları", "koy", L + [sensor(d) for d in kapilar if koyde(d)])
    grup("bkapi", "Burgaz kapıları", "burgaz", [sensor(d) for d in kapilar if not koyde(d)])
    # kameralar (sadece bagli mi; goruntu yok)
    kam = [d for d in devs if d.get("category") == "sp"]
    bz_kam = lambda d: "salon" in _tr_ascii(d["name"]) and not is_koy(d["name"])
    grup("kkam", "Köy kameraları", "koy", [nokta(d, True, "Çalışıyor") for d in kam if not bz_kam(d)])
    grup("bkam", "Burgaz kamerası", "burgaz", [nokta(d, True, "Çalışıyor") for d in kam if bz_kam(d)])
    # elektrik olcerler, dereceler
    analiz = [d for d in devs if d.get("category") in ENERGY_CATS and d["id"] not in kullanilan]
    w = lambda d: f"{round(d['power']):,} W".replace(",", ".") if isinstance(d.get("power"), (int, float)) else "Bağlı"
    bz_id = (burgaz_analizor() or {}).get("id")
    grup("kele", "Köy elektrik", "koy", [nokta(d, True, w(d)) for d in analiz if d["id"] != bz_id])
    grup("bele", "Burgaz elektrik", "burgaz", [nokta(d, True, w(d)) for d in analiz if d["id"] == bz_id])
    der = [d for d in devs if isinstance(d.get("temp"), (int, float)) and "set_temp" not in d and d["id"] not in kullanilan]
    yaz = lambda d: f"{d['temp']:.1f}°".replace(".", ",") + (f", nem %{d['humidity']}" if d.get("humidity") is not None else "")
    grup("kder", "Köy dereceleri", "koy", [nokta(d, True, yaz(d)) for d in der if koyde(d)])
    grup("bder", "Burgaz dereceleri", "burgaz", [nokta(d, True, yaz(d)) for d in der if not koyde(d)])
    # hareket sensorleri, isitma / prizler, kalan her sey
    har = [d for d in devs if "motion" in d and d["id"] not in kullanilan]
    kal = [d for d in devs if d["id"] not in kullanilan and d not in har]
    isit = [d for d in kal if "heater" in d or d.get("category") in ("infrared_ac", "wk") or re.search("klima|banyo|kombi|isitici", _tr_ascii(d["name"]))]
    IR = ("infrared_ac", "infrared_tv", "wnykq", "qt")

    def cihaz(d):
        cek = isinstance(d.get("power"), (int, float)) and d["power"] > 20
        if d.get("switch_code") or d.get("gangs"):
            return nokta(d, bool(d.get("on")), ac(d) + (" · " + w(d) if cek else ""))
        if d.get("category") != "sp" and re.search("kapi|garaj", _tr_ascii(d["name"])):      # RF kumanda tusu: kapinin acik mi oldugunu bilmez
            return nokta(d, False, "Kapı kumandası", d["name"].strip() + " kumandası")
        return nokta(d, d.get("category") not in ("infrared_ac", "infrared_tv"), "Kumanda, durumu bilinmiyor" if d.get("category") in IR else "Bağlı")
    grup("khar", "Köy hareket", "koy", [nokta(d, d["motion"], "Hareket var" if d["motion"] else "Hareket yok") for d in har if koyde(d)])
    grup("bhar", "Burgaz hareket", "burgaz", [nokta(d, d["motion"], "Hareket var" if d["motion"] else "Hareket yok") for d in har if not koyde(d)])
    grup("kisi", "Köy ısıtma, klima", "koy", [cihaz(d) for d in isit if koyde(d)])
    grup("bisi", "Burgaz ısıtma, klima", "burgaz", [cihaz(d) for d in isit if not koyde(d)])
    kal = [d for d in kal if d not in isit]
    grup("kdig", "Köy diğer", "koy", [cihaz(d) for d in kal if koyde(d)])
    grup("bdig", "Burgaz priz, diğer", "burgaz", [cihaz(d) for d in kal if not koyde(d)])
    # elektrik: son 7 gun + bugun
    gunler = [(simdi_tr() - datetime.timedelta(days=i)).strftime("%Y-%m-%d") for i in range(7, -1, -1)]
    ele = {}
    for ad, d in (("koy", koy_analizor()), ("burgaz", burgaz_analizor())):
        with _energy_lock:
            g = dict((_energy_log.get(d["id"]) or {}).get("days") or {}) if d else {}
        ele[ad] = [round(g[x], 1) if x in g else None for x in gunler]
    # uyarilar, onemlisi once
    for o in outage_info()["open"]:
        uyari.append(["acil", f"{o.get('site', 'Ev')}: " + ("elektrik gitti" if o.get("kind") == "power" else "elektrik ya da internet yok"), ""])
    if gk.get("durum") == "acik":
        uyari.append(["acil", "Köy garaj kapısı açık", _zaman_tr(gk.get("t"))])
    for d in devs:
        if isinstance(d.get("battery"), (int, float)) and d["battery"] <= 20:
            uyari.append(["acil" if d["battery"] <= 5 else "bak", f"{d['name'].strip()}: pil %{d['battery']}", "" if d.get("online") is not False else "Şu an bağlantısı da yok"])
    yok = [d["name"].strip() for d in devs if d.get("online") is False]
    if yok:
        uyari.append(["bak", f"{len(yok)} cihazın bağlantısı yok", ", ".join(yok)])
    uyari.sort(key=lambda u: u[0] != "acil")
    gaz = (GAZ.durum() or {}).get("okuma") or {}
    return {"gruplar": gruplar, "su": su, "gunler": gunler, "elektrik": ele, "uyari": uyari, "yok": len(yok),
            "garaj": {"durum": gk.get("durum"), "t": gk.get("t")}, "gaz_tl": gaz.get("tl"), "saat": simdi_tr().strftime("%H:%M")}


def _zaman_tr(t):
    if not t:
        return ""
    z, b = time.gmtime(t + 3 * 3600), time.gmtime(time.time() + 3 * 3600)
    fark = (calendar.timegm(b[:3] + (0, 0, 0)) - calendar.timegm(z[:3] + (0, 0, 0))) // 86400
    return ("" if fark == 0 else "dün " if fark == 1 else time.strftime("%d.%m ", z)) + time.strftime("%H:%M", z)


@app.route("/harita")
@login_required
def harita():
    return render_template("harita.html")


@app.route("/api/harita")
@login_required
def api_harita():
    try:
        return jsonify(_harita_veri())
    except Exception as e:  # noqa: BLE001
        return jsonify(error=f"Bilgiler alınamadı: {e}"[:200]), 502


@app.route("/anne")
@login_required
def anne():
    """Annemlerin telefonu icin ayri sayfa (Mert 2026-12-17); kendi internet linki (port 5002). Icerigi Mert soyleyecek."""
    return render_template("anne.html", demo=DEMO)


# "Köy ışıkları" menüsü, annemlerin ve Mert'in telefonunda ayni. Mert 2026-12-26: "tüm köy ışıkları olacaklar bu menüde"
# (once sadece 5 isik vardi). Liste asagidaki KOY_TUM_ISIKLAR; sadece bunlar acilip kapanabilir.
# Cok tuslu olanlarda bildigimiz tuslarin adi (3D ev gorunumunden); digerleri "Tuş N"
ANNE_TUS_YOK = {("kamelya isiklari", "switch_2")}   # bozuk tus, menude gorunmez (Mert 2026-12-26)
ANNE_TUS_ADI = {("bahce yol aydinlatmasi", "switch_1"): "Yol lambaları", ("bahce yol aydinlatmasi", "switch_2"): "Ağaç lambası",
                ("koy bahce isiklari", "switch_2"): "Çim lambaları", ("koy bahce isiklari", "switch_3"): "Projektör",
                ("kamelya isiklari", "switch_1"): "Veranda projektörü", ("kamelya isiklari", "switch_3"): "Veranda saçak altı",
                ("kumes tarafi lambalar", "switch_1"): "Projektör 1",
                ("kumes tarafi lambalar", "switch_2"): "Saçak altı", ("kumes tarafi lambalar", "switch_3"): "Projektör 2"}


def _isik_bul(ad, devs):
    """Isigi adindan bulur; koy ekranindaki matchNames ile ayni sira (tam ad, icinde gecen, kelime baslari).
    Mert 2026-12-26: "Şömine önü ampul" gibi eki farkli yazilanlar menude yoktu."""
    f, n = " ".join(_tr_ascii(ad).split()), lambda d: " ".join(_tr_ascii(d["name"]).split())
    kok = [w[:4] for w in f.split()]
    return ([d for d in devs if n(d) == f] or [d for d in devs if f in n(d)] or [d for d in devs if n(d) and n(d) in f]
            or [d for d in devs if all(any(w.startswith(k) for w in n(d).split()) for k in kok)])


def _anne_isiklar():
    devs = [d for d in get_devices() if d.get("switch_code") or d.get("gangs")]
    out = []
    for ad in KOY_TUM_ISIKLAR:
        for d in _isik_bul(ad, devs):
            if any(x["id"] == d["id"] for x in out):
                continue
            n = _tr_ascii(d["name"]).strip()
            if d.get("gangs"):
                tus = [{"code": g["code"], "ad": ANNE_TUS_ADI.get((n, g["code"]), g.get("label") or g["code"]), "on": g["on"]} for g in d["gangs"] if (n, g["code"]) not in ANNE_TUS_YOK]
            else:
                tus = [{"code": d["switch_code"], "ad": "", "on": d.get("on")}]
            for t in tus:
                t["tam"] = (n, t["code"]) in TUS_ADI     # adi tek basina yeter, onune cihaz adi yazilmaz
            # Tuya'daki adi "Müşteminat"; menude dogru yazilsin (Mert 2026-12-27)
            gor = {"musteminat": "Müştemilat 1", "musteminat 2": "Müştemilat 2"}.get(n, d["name"])
            x = {"id": d["id"], "ad": gor, "online": d.get("online"), "tuslar": tus}
            if d.get("color_code") and d.get("switch_code"):
                x["renk"] = _ampul_renk(d)
            out.append(x)
    return out


def _ampul_renk(d):
    """Renkli ampulun durumu: renkli mi (degilse beyaz), renk acisi (0-360) ve parlaklik yuzdesi."""
    c, renkli = d.get("color") or {}, d.get("work_mode") == "colour"
    if renkli:
        p = (c.get("v") or 0) / d["color_max"] * 100
    else:
        lo, hi = d.get("bright_min") or 0, d.get("bright_max") or 1000
        p = ((d["bright"] - lo) / (hi - lo) * 100) if isinstance(d.get("bright"), (int, float)) else 100
    return {"renkli": renkli, "h": c.get("h") or 0, "p": max(1, min(100, round(p)))}


@app.route("/api/telefon/ampul-renk", methods=["POST"])
@login_required
def api_telefon_ampul_renk():
    """Mert 2026-12-27: Koy isiklari menusunde bahce RGB ampulunun rengi ve parlakligi (sadece onun telefon sayfasi).
    {id, h: 0-360} renk, {id, beyaz: true} beyaz, {id, p: 1-100} parlaklik. Kapali ampul secilince acilir."""
    b = request.get_json(silent=True) or {}
    if b.get("id") not in [x["id"] for x in _anne_isiklar() if x.get("renk")]:
        return jsonify(error="Bu ışığın rengi değişmiyor."), 403
    d = next(x for x in get_devices() if x["id"] == b["id"])
    if d.get("online") is False:
        return jsonify(error=d["name"] + " çevrim dışı"), 409
    su, ust, c = _ampul_renk(d), d["color_max"], d.get("color") or {}

    def sayi(k, lo, hi):
        v = b.get(k)
        return v if isinstance(v, (int, float)) and not isinstance(v, bool) and lo <= v <= hi else None
    h, p = sayi("h", 0, 360), sayi("p", 1, 100)
    if h is not None:      # yeni renk, parlaklik ayni kalir
        komut = [("work_mode", "colour"), (d["color_code"], {"h": round(h), "s": ust, "v": max(10, round(su["p"] / 100 * ust))})]
    elif b.get("beyaz") is True:
        komut = [("work_mode", "white")]
        if d.get("bright_code"):
            komut.append((d["bright_code"], round(d["bright_min"] + su["p"] / 100 * (d["bright_max"] - d["bright_min"]))))
    elif p is not None and su["renkli"]:
        komut = [(d["color_code"], {"h": c.get("h") or 0, "s": ust if c.get("s") is None else c["s"], "v": max(10, round(p / 100 * ust))})]
    elif p is not None and d.get("bright_code"):
        komut = [(d["bright_code"], round(d["bright_min"] + p / 100 * (d["bright_max"] - d["bright_min"])))]
    else:
        return jsonify(error="Renk ya da parlaklık anlaşılmadı."), 400
    if not d.get("on"):
        komut.insert(0, (d["switch_code"], True))
    try:
        for code, deger in komut:
            send_command(d["id"], code, deger)
    except Exception as e:  # noqa: BLE001
        return jsonify(error=str(e)[:120]), 502
    return jsonify(ok=True)


@app.route("/api/anne/isiklar", methods=["GET", "POST"])
@login_required
def api_anne_isiklar():
    if request.method == "GET":
        return jsonify(isiklar=_anne_isiklar())
    b = request.get_json(silent=True) or {}
    d = next((x for x in _anne_isiklar() if x["id"] == b.get("id")), None)
    if not d or b.get("code") not in [t["code"] for t in d["tuslar"]]:
        return jsonify(error="Bu ışık bu sayfada yok."), 403
    if d.get("online") is False:
        return jsonify(error=d["ad"] + " çevrim dışı"), 409
    send_command(d["id"], b["code"], bool(b.get("on")))
    return jsonify(ok=True)


# --- Burgaz isiklari telefonda (Mert 2026-12-26). Burgaz ekranindaki Isiklar kutusuyla ayni secim (burgaz.html BZ_LIGHTS / NOT_LIGHT / GANG_NAMES) ---
BZ_ISIK = ("yatak", "salon")
BZ_ISIK_DEGIL = ("koy", "kettle", "ketil", "sensor", "sicaklik", "kamera", "camera", "klima", "tv")
BZ_BANYO_TUS = {"switch_2": "Banyo ışığı", "switch_1": "Banyo fanı"}   # Mert 2027-01-01: Tuş 1 fan, Tuş 2 ışık
BZ_SALON_TUS = {"switch_1": "Şerit LED", "switch_2": "Ampul"}


def _burgaz_isiklar():
    out = []
    for w in BZ_ISIK:
        for d in get_devices():
            n = _tr_ascii(d["name"])
            if not (d.get("switch_code") or d.get("gangs")) or d.get("category") == "sp" or w not in n \
                    or any(x in n for x in BZ_ISIK_DEGIL) or any(x["id"] == d["id"] for x in out):
                continue
            ad, g = d["name"].strip(), d.get("gangs") or []
            if len(g) > 1:
                adlar = BZ_SALON_TUS if "salon" in n else {}
                out += [{"id": d["id"], "code": x["code"], "ad": ad + " · " + (adlar.get(x["code"]) or x.get("label") or x["code"]),
                         "on": bool(x["on"]), "online": d.get("online") is not False} for x in g]
            else:
                out.append({"id": d["id"], "code": d.get("switch_code") or g[0]["code"], "ad": ad, "on": bool(d.get("on")), "online": d.get("online") is not False})
    # Mert 2027-01-01: banyo da listede olsun. "Wc sistemi" Tuş 2 = ayna arkasi LED, Tuş 1 = fan (fan isik sayilmaz, "hepsini kapat" ona dokunmaz)
    for d in get_devices():
        n = _tr_ascii(d["name"]).split()
        if "wc" in n and not is_koy(d["name"]) and len(d.get("gangs") or []) > 1:
            out += [{"id": d["id"], "code": x["code"], "ad": BZ_BANYO_TUS[x["code"]], "on": bool(x["on"]), "online": d.get("online") is not False,
                     "fan": x["code"] == "switch_1"} for x in sorted(d["gangs"], key=lambda x: x["code"], reverse=True) if x["code"] in BZ_BANYO_TUS]
            break
    return out


def _burgaz_ev_resim():
    """Mert 2026-12-30: telefon ana sayfasindaki Burgaz ev resmi: lambalar, dis kapi, kombi (Burgaz tabletindeki kurallarla)."""
    devs = [d for d in get_devices() if not is_koy(d["name"]) and d.get("category") != "sp"]
    ad = {d["id"]: _tr_ascii(d["name"]) for d in devs}
    lamba = [d for d in devs if d.get("switch_code") or d.get("gangs")]

    def tus(kod, kelime="salon"):
        for d in lamba:
            g = next((g for g in d.get("gangs") or [] if g["code"] == kod), None)
            if g and kelime in (ad[d["id"]] if kelime == "salon" else ad[d["id"]].split()):
                return {"id": d["id"], "code": kod, "on": bool(g["on"]), "online": d.get("online") is not False}

    def tek(kosul):
        d = next((d for d in lamba if kosul(ad[d["id"]])), None)
        return d and {"id": d["id"], "code": d.get("switch_code") or d["gangs"][0]["code"], "on": bool(d.get("on")), "online": d.get("online") is not False}

    isik = {"serit": tus("switch_1") or tek(lambda n: "salon" in n and "serit" in n),
            "ampul": tus("switch_2") or tek(lambda n: "salon" in n and "ampul" in n),
            "yatak": tek(lambda n: "yatak" in n and ("isig" in n or "isik" in n)) or tek(lambda n: "yatak" in n and not any(x in n for x in BZ_ISIK_DEGIL)),
            "ayna": tus("switch_2", "wc")}   # "Wc sistemi" Tuş 2 = banyo aynasının arkasındaki LED
    # "Giriş kapısı spotlar" köyde (Mert 2026-12-30)
    kapilar = api_bz_door_state().get_json()["doors"]
    kapi = next((k for k in kapilar if "dis" in _tr_ascii(k["name"]) and "garaj" not in _tr_ascii(k["name"])), None) \
        or next((k for k in kapilar if "garaj" not in _tr_ascii(k["name"])), None)
    kombi = next((d for d in devs if "kombi" in ad[d["id"]]), None) or next((d for d in devs if d.get("category") == "wk"), None)
    an = burgaz_analizor()
    return {"v": burgaz3d_surum(), "isik": isik, "akim": an.get("current") if an and an.get("online") is not False else None,
            "kapi": kapi and ("yok" if not kapi["online"] else "acik" if kapi["open"] else "kapali"),
            "kombi": kombi and ("yok" if kombi.get("online") is False else "kapali" if not kombi.get("on") else "isitiyor" if kombi.get("heating") else "acik")}


@app.route("/api/telefon/burgaz-isik", methods=["GET", "POST"])
@login_required
def api_telefon_burgaz_isik():
    """GET: liste. POST {id, code, on} tek isik; POST {hepsi: true} acik olanlarin hepsini kapatir."""
    liste = _burgaz_isiklar()
    if request.method == "GET":
        try:
            ev = _burgaz_ev_resim()
        except Exception:  # noqa: BLE001
            ev = None       # resim bilgisi alinamazsa isik listesi yine calissin
        return jsonify(isiklar=liste, ev=ev)
    b = request.get_json(silent=True) or {}
    if b.get("hepsi"):
        hata = []
        for x in liste:
            if x["on"] and x["online"] and not x.get("fan"):
                try:
                    send_command(x["id"], x["code"], False)
                except Exception:  # noqa: BLE001
                    hata.append(x["ad"])
        return jsonify(ok=not hata, error=("Kapanmadı: " + ", ".join(hata)) if hata else None)
    x = next((x for x in liste if x["id"] == b.get("id") and x["code"] == b.get("code")), None)
    if not x:
        return jsonify(error="Bu ışık bu sayfada yok."), 403
    if not x["online"]:
        return jsonify(error=x["ad"] + " çevrim dışı"), 409
    send_command(x["id"], x["code"], bool(b.get("on")))
    return jsonify(ok=True)


# --- fotografli koy gorunumu (Mert 2026-12-23) ------------------------------------------------------------
# Ev gorseli depoya konmaz (depo herkese acik): sadece veri/koy3d/ icinde durur, giris yapana verilir.
# Gorsel paketi bir kez disaridan gonderilir. Yukleme girisi giris istemez ama SADECE asagidaki SHA-256 ozetine
# birebir uyan paketi kabul eder; baska hicbir dosya yazilamaz. Gorsel degisirse yeni ozet yazilir.
KOY3D_DIR = os.path.join(DATA_DIR, "koy3d")
KOY3D_SHA = "19fddc65c47cb4cc29b450b8d192db0faf106d940958818565b1ea4db29a379c"
KOY3D_MAX = 8 * 1024 * 1024
KOY3D_DOSYA = {f"{m}{ek}" for m in "dn" for ek in (".jpg", "_bahce.jpg", "_yol.jpg", "_agac.jpg", "_spot.jpg", "_kanarya.jpg",
                                                   "_projektor.jpg", "_pveranda.jpg", "_pkumes1.jpg", "_pkumes2.jpg", "_psacak.jpg", "_vsacak.jpg", "_aplik.jpg", "_mcam.jpg", "_on.webp", "_kapi.webp", "_yaya.webp", "_cadde.webp",
                                                   "_bos.webp", "_beyaz_uzak.webp", "_beyaz_yakin.webp", "_gri_uzak.webp", "_kisi.webp",
                                                   "_gri_yakin.webp", *(f"_{r}_{y}.webp" for r in ("gri", "beyaz") for y in ("s1", "s3", "s4")),
                                                   *(f"_{r}_{y}.webp" for r in ("abla", "mert") for y in ("uzak", "yakin", "s1", "s3", "s4")),
                                                   "_yol_b.jpg", "_pveranda_b.jpg", "_bahce_b.jpg", "_vsacak_b.jpg")} | {"maske.png", "cardak.webp"}   # maske: ana ekranda gorselin duz zemini sayfa rengine boyanir


def koy3d_surum():
    """Gorseller sunucudaysa kisa surum adi, yoksa bos (o zaman eski cizim gosterilir)."""
    try:
        with open(os.path.join(KOY3D_DIR, "surum"), encoding="utf-8") as f:
            return f.read(12)
    except OSError:
        return ""


def _gorsel_paketi(surum, sha, klasor, dosyalar):
    if surum == sha[:8]:
        return jsonify(ok=True, zaten=True)
    if not 0 < (request.content_length or 0) <= KOY3D_MAX:
        return jsonify(error="Boyut uygun değil"), 413
    raw = request.get_data(cache=False)
    if hashlib.sha256(raw).hexdigest() != sha:
        return jsonify(error="Paket tanınmadı"), 403
    os.makedirs(klasor, exist_ok=True)
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        for ad in dosyalar:
            with open(os.path.join(klasor, ad), "wb") as f:
                f.write(z.read(ad))
    with open(os.path.join(klasor, "surum"), "w", encoding="utf-8") as f:
        f.write(sha[:8])
    return jsonify(ok=True)


@app.route("/api/koy3d/paket", methods=["POST"])
def api_koy3d_paket():
    return _gorsel_paketi(koy3d_surum(), KOY3D_SHA, KOY3D_DIR, KOY3D_DOSYA)


# Burgaz evinin gorseli (Mert 2026-12-29): koydekiyle ayni yol, depoya konmaz
BURGAZ3D_DIR = os.path.join(DATA_DIR, "burgaz3d")
BURGAZ3D_SHA = "080d4a79e359104991831d06cb7a690c615ffa87ee3c131d09cb37be7d467aa3"
BURGAZ3D_DOSYA = {"gece.webp", "gunduz.webp", "ampul.jpg", "serit.jpg", "yatak.jpg", "ayna.jpg"}


def burgaz3d_surum():
    try:
        with open(os.path.join(BURGAZ3D_DIR, "surum"), encoding="utf-8") as f:
            return f.read(12)
    except OSError:
        return ""


@app.route("/api/burgaz3d/paket", methods=["POST"])
def api_burgaz3d_paket():
    return _gorsel_paketi(burgaz3d_surum(), BURGAZ3D_SHA, BURGAZ3D_DIR, BURGAZ3D_DOSYA)


@app.route("/burgaz3d/resim")
@login_required
def burgaz3d_resim():
    ad = request.args.get("ad", "")
    if ad not in BURGAZ3D_DOSYA or not os.path.exists(os.path.join(BURGAZ3D_DIR, ad)):
        return "", 404
    return send_file(os.path.join(BURGAZ3D_DIR, ad), max_age=30 * 86400)   # adreste surum var


@app.route("/api/burgaz3d")
@login_required
def api_burgaz3d():
    return jsonify(v=burgaz3d_surum())


# --- donen 3D ev (Mert 2027-01-02: "3d diye ayri bir yere koyariz, simdiki duzeni bozma") ---
# Model, isik haritalari ve oda yerleri depoda degil: pakette gelir, veri/ev3d/ icinde durur, yalniz giris yapana verilir.
EV3D_DIR = os.path.join(DATA_DIR, "ev3d")
EV3D_SHA = "cea5ae6228750c70ff4420d3a9ac85b221f355cb8e8b97fd0c4602d14695a701"
EV3D_DOSYA = {"ev.bin", "cam.json", "kat.json", "oda.json"} | {f"lm_{k}.jpg" for k in ("gunduz", "gece", "ampul", "serit", "yatak", "ayna")} | {f"t{i}.jpg" for i in range(16)}


# Koy evinin modeli (Mert 2027-01-02: "3d kismini 2 ye bol koy burgaz yap"), ayri paket
EV3DK_DIR = os.path.join(DATA_DIR, "ev3dk")
EV3DK_SHA = "38e86e83e7a66146ac20083c86758c97fcc894e69935ffa428ead773061284b7"
EV3DK_DOSYA = {"ev.bin", "cam.json", "kat.json", "oda.json"} | {f"lm_{k}.jpg" for k in ("gunduz", "gece", "spot", "somine", "veranda", "yol", "cim", "kumes", "projektor")} | {f"k_{k}.jpg" for k in (
    "cim", "yol", "toprak", "kiremit", "yosun", "cali", "kesme", "tasb", "kzemin", "dantel", "h_kamelya", "h_kirmizi", "laminat", "karo", "ekose", "yaprak", "ortu", "h_buyuk", "h_kucuk", "h_yolluk", "h_mutfak", "h_gri", "tas", "granit", "ceviz", "mermer", "fayans", "bordur", "benek", "h_yama", "battaniye")}


def ev3d_surum(klasor=EV3D_DIR):
    try:
        with open(os.path.join(klasor, "surum"), encoding="utf-8") as f:
            return f.read(12)
    except OSError:
        return ""


@app.route("/api/ev3d/paket", methods=["POST"])
def api_ev3d_paket():
    return _gorsel_paketi(ev3d_surum(), EV3D_SHA, EV3D_DIR, EV3D_DOSYA)


@app.route("/api/ev3dk/paket", methods=["POST"])
def api_ev3dk_paket():
    return _gorsel_paketi(ev3d_surum(EV3DK_DIR), EV3DK_SHA, EV3DK_DIR, EV3DK_DOSYA)


@app.route("/ev3d")
@login_required
def ev3d_sayfa():
    return render_template("ev3d.html", v=ev3d_surum(), vk=ev3d_surum(EV3DK_DIR))


@app.route("/ev3d/dosya")
@login_required
def ev3d_dosya():
    ad = request.args.get("ad", "")
    klasor, izin = (EV3DK_DIR, EV3DK_DOSYA) if request.args.get("ev") == "koy" else (EV3D_DIR, EV3D_DOSYA)
    if ad not in izin or not os.path.exists(os.path.join(klasor, ad)):
        return "", 404
    r = send_file(os.path.join(klasor, ad), max_age=30 * 86400)   # adreste surum var
    if ad == "ev.bin":
        r.headers["Content-Encoding"] = "gzip"                      # pakette sikistirilmis durur
    return r


def _ev3d_once(t):
    s = max(0, int(time.time() - t))
    return "az önce" if s < 60 else f"{s // 60} dk önce" if s < 3600 else f"{s // 3600} saat önce" if s < 86400 else f"{s // 86400} gün önce"


def _ev3d_durum():
    """Her cihaz: {on, bag (cevrim ici mi), yazi, tip}. tip: ac (dokununca), sor (once sorulur), tv, kamera, "" (yalniz durum)."""
    ev, out = _burgaz_ev_resim(), {}
    devs = [d for d in get_devices() if not is_koy(d["name"])]
    acik = lambda b, on: "Çevrim dışı" if not b else "Açık" if on else "Kapalı"      # noqa: E731

    def ekle(k, on, bag, yazi=None, tip=""):
        out[k] = {"on": bool(on and bag), "bag": bool(bag), "yazi": yazi if bag and yazi else acik(bag, on), "tip": tip}

    for k, x in ev["isik"].items():
        if x:
            ekle(k, x["on"], x["online"], tip="ac")
            out[k].update(id=x["id"], code=x["code"])
    fan = next((x for x in _burgaz_isiklar() if x.get("fan")), None)
    if fan:
        ekle("fan", fan["on"], fan["online"], tip="ac")
        out["fan"].update(id=fan["id"], code=fan["code"])
    kl = _load_json(_bz_klima_path()) or {}
    ekle("klima", kl.get("on"), True, ("Açık" + (f", {kl['temp']}°" if kl.get("temp") else "")) if kl.get("on") else "Kapalı")   # buradan acilmaz (Mert 2026-12-30)
    out["tv"] = {"on": False, "bag": True, "yazi": "Açık mı bilinmiyor", "tip": "tv"}
    out["kamera"] = {"on": False, "bag": True, "yazi": "Burgaz kameralar sayfasında", "tip": "kamera"}
    d = kettle_priz()
    if d:
        w = d.get("power") if isinstance(d.get("power"), (int, float)) else 0
        ekle("ketil", d.get("on"), d.get("online") is not False, f"Kaynatıyor, {int(w)} W" if d.get("on") and w > KETTLE_W else None, "sor")
    d = _burgaz_kombi()
    if d:
        ekle("kombi", d.get("on"), d.get("online") is not False, "Isıtıyor" if d.get("on") and d.get("heating") else None, "sor" if d.get("switch_code") else "")
    d = next((d for d in devs if "banyo" in _tr_ascii(d["name"]) and (d.get("switch_code") or d.get("gangs"))), None)
    if d:
        ekle("banyo", any(g["on"] for g in d["gangs"]) if d.get("gangs") else d.get("on"), d.get("online") is not False)
    son = {x["id"]: x.get("last") or 0 for x in _lastseen["data"] or []}
    for k, desen in (("hsalon", "insan"), ("hmutfak", "mutfak"), ("hbanyo", r"(^|[^a-z])wc |banyo")):
        d = next((d for d in devs if "motion" in d and re.search(desen, _tr_ascii(d["name"]))), None)
        if d:
            t = max(son.get(d["id"], 0), _last_motion.get(d["id"], 0))
            ekle(k, d.get("motion_now"), d.get("online") is not False, "Şu an biri var" if d.get("motion_now") else "Son: " + _ev3d_once(t) if t else "Son hareket bilinmiyor")
    kapi = next((x for x in api_bz_door_state().get_json()["doors"] if "garaj" not in _tr_ascii(x["name"])), None)
    if kapi:
        t = kapi["son"] and datetime.datetime.fromtimestamp(kapi["son"], datetime.timezone(datetime.timedelta(hours=3)))
        ne = t and (f"{t:%H:%M}" if t.date() == simdi_tr().date() else f"{t:%d.%m %H:%M}")
        ekle("kapi", kapi["open"], kapi["online"], ("Açık" if kapi["open"] else "Kapalı") + (f", son açılış {ne}" if ne else ""))
    if ev["akim"] is not None:
        ekle("akim", False, True, f"{ev['akim']:.1f} A".replace(".", ","))
    derece = {}
    for k in ("salon", "yatak"):
        d = _oda_sensor(k)
        if d and d.get("online") is not False and d.get("temp") is not None:
            derece[k] = {"d": round(float(d["temp"]), 1), "n": d.get("humidity")}
    return {"v": ev3d_surum(), "c": out, "derece": derece}


@app.route("/api/telefon/ev3d")
@login_required
def api_telefon_ev3d():
    return jsonify(_ev3dk_durum() if request.args.get("ev") == "koy" else _ev3d_durum())


def _ev3dk_durum():
    """Koy evinin alt kati, _ev3d_durum ile ayni bicim. tus: birlikte acilan tuslar, /api/anne/isiklar'a tek tek gider."""
    devs, out = get_devices(), {}
    koy = [d for d in devs if is_koy(d["name"])]
    isik = _anne_isiklar()
    for k, desen in (("spot", "spot"), ("somine", "somine")):
        x = next((x for x in isik if desen in _tr_ascii(x["ad"])), None)
        if x:
            bag, on = x["online"] is not False, any(t["on"] for t in x["tuslar"])
            out[k] = {"on": bool(on and bag), "bag": bag, "yazi": "Çevrim dışı" if not bag else "Açık" if on else "Kapalı", "tip": "ac",
                      "tus": [[x["id"], t["code"]] for t in x["tuslar"]]}
    # kamelyanin icini aydinlatan tus sacak alti; digerleri bahce lambalari (KOY3D_LAMBA ile ayni tuslar, Mert 2027-01-02 "evin disini da ekle")
    for k, desen, kod in (("veranda", "kamelya", ("switch_3",)), ("yol", "bahce yol", ("switch_1",)), ("agac", "bahce yol", ("switch_2",)),
                          ("cim", "koy bahce isik", ("switch_2",)), ("projektor", "koy bahce isik", ("switch_3",)),
                          ("kumes", "kumes tarafi", ("switch_1", "switch_2", "switch_3"))):
        x = next((x for x in isik if desen in _tr_ascii(x["ad"])), None)
        t = [t for t in x["tuslar"] if t["code"] in kod] if x else []
        if t:
            bag, on = x["online"] is not False, any(u["on"] for u in t)
            out[k] = {"on": bool(on and bag), "bag": bag, "yazi": "Çevrim dışı" if not bag else "Açık" if on else "Kapalı", "tip": "ac", "tus": [[x["id"], u["code"]] for u in t]}
    for k, d in (("kuyu", min((d for d in devs if "well" in d), key=lambda d: d.get("online") is False, default=None)), ("hidrofor", _koy_pump(devs))):      # yalniz durum
        if d:
            bag, on = d.get("online") is not False, bool(d["well" if k == "kuyu" else "pump"].get("running"))
            out[k] = {"on": on and bag, "bag": bag, "tip": "", "yazi": "Çevrim dışı" if not bag else "Çalışıyor" if on else "Çalışmıyor" if d.get("on") else "Kapalı"}
    if ayar("garaj_kapi"):
        q = GKAPI.canli()      # kumes kamerasindan, yalniz durum
        out["garaj"] = {"on": bool(q["acik"]), "bag": True, "tip": "", "yazi": ("Bilinmiyor" if q["acik"] is None else "Açık" if q["acik"] else "Kapalı") + (f", son açılış {_zaman_tr(q['t'])}" if q["t"] else "")}
    kl = klima_settings()
    on = bool(kl.get("ac_on"))
    out["klima"] = {"on": on, "bag": True, "yazi": "Kapalı" if not on else "Açık, sıcak" if kl.get("mode") == "heat" else "Açık, soğuk", "tip": ""}
    har = next((d for d in koy if "motion" in d and re.search(r"\bic", _tr_ascii(d["name"]))), None)
    if har:
        t = max(next((x.get("last") or 0 for x in _lastseen["data"] or [] if x["id"] == har["id"]), 0), _last_motion.get(har["id"], 0))
        bag, on = har.get("online") is not False, bool(har.get("motion"))
        out["hareket"] = {"on": on and bag, "bag": bag, "tip": "", "yazi": "Çevrim dışı" if not bag else "Şu an biri var" if on else "Son: " + _ev3d_once(t) if t else "Son hareket bilinmiyor"}
    ek = koy_ev_kapisi(devs)
    if ek:
        t, bag = ek.get("last_open"), ek.get("online") is not False
        out["kapi"] = {"on": bool(ek["door_open"] and bag), "bag": bag, "tip": "", "yazi": "Çevrim dışı" if not bag else ("Açık" if ek["door_open"] else "Kapalı") + (f", son açılış {_zaman_tr(t)}" if t else "")}
    a = koy_analizor()
    if a and a.get("current") is not None and a.get("online") is not False:
        out["akim"] = {"on": False, "bag": True, "tip": "", "yazi": f"{a['current']:.1f} A".replace(".", ",")}
    ter = next((x for x in devs if x.get("heater")), None)      # banyodaki termosifon, yalniz durum
    if ter:
        bag, on = ter.get("online") is not False, bool(ter.get("on"))
        out["termosifon"] = {"on": on and bag, "bag": bag, "tip": "", "yazi": "Çevrim dışı" if not bag else "Kapalı" if not on else "Isıtıyor" if ter.get("heating") else "Açık, su sıcak"}
    out["pompa"] = {"on": False, "bag": False, "tip": "", "yazi": "Kartı henüz takılmadı"}
    d, derece = klima_sensor_temp(klima_settings(), devs), {}
    if d and d.get("online") is not False:
        derece["ev"] = {"d": round(float(d["temp"]), 1), "n": d.get("humidity")}
    return {"v": ev3d_surum(EV3DK_DIR), "c": out, "derece": derece}


def _burgaz_kombi():
    devs = [d for d in get_devices() if not is_koy(d["name"])]
    return next((d for d in devs if "kombi" in _tr_ascii(d["name"])), None) or next((d for d in devs if d.get("category") == "wk"), None)


@app.route("/api/telefon/kombi", methods=["POST"])
@login_required
def api_telefon_kombi():
    """3D ev sayfasi: kombiyi ac/kapat; sayfa once "Emin misin?" sorar (Mert 2026-12-30: her yerde)."""
    d, b = _burgaz_kombi(), request.get_json(silent=True) or {}
    if not d or not d.get("switch_code"):
        return jsonify(error="Kombi bulunamadı"), 404
    if d.get("online") is False:
        return jsonify(error="Kombi çevrim dışı"), 409
    send_command(d["id"], d["switch_code"], bool(b.get("on")))
    return jsonify(ok=True)


@app.route("/koy3d/resim")
@login_required
def koy3d_resim():
    ad = request.args.get("ad", "")
    if ad not in KOY3D_DOSYA or not os.path.exists(os.path.join(KOY3D_DIR, ad)):
        return "", 404
    return send_file(os.path.join(KOY3D_DIR, ad), max_age=30 * 86400)   # adreste surum var


@app.route("/api/koy3d")
@login_required
def api_koy3d():
    return jsonify(v=koy3d_surum())


@app.route("/api/koy3d/canli")
@login_required
def api_koy3d_canli():
    """Koy ekrani: bahce kamerasinin su an gordugu arabalar ve insanlar (koy_canli.py). Resimler henuz gelmediyse bos."""
    return jsonify(_koy3d_canli())


def _koy3d_canli():
    if not (ayar("koy_canli") and ayar("kamera_tanima")) or koy3d_surum() != KOY3D_SHA[:8]:
        return {"var": False}
    return dict(KCANLI.durum(), kapi=GKAPI.canli() if ayar("garaj_kapi") else None)      # Mert 2026-12-29: gorseldeki garaj kapisi kameraya gore


# gorseldeki lamba grubu -> (Tuya cihaz adi, tus); tus None = tum tuslar birlikte (index.html EV3D ile ayni)
KOY3D_LAMBA = {"yol": ("bahce yol aydınlatması", "switch_1"), "agac": ("bahce yol aydınlatması", "switch_2"),
               "bahce": ("köy bahçe ışıkları", "switch_2"), "projektor": ("köy bahçe ışıkları", "switch_3"),
               "spot": ("spot ışıklar", None), "kanarya": ("kanaryalar ampulü", None),
               "pkumes1": ("kümes tarafı lambalar", "switch_1"), "pkumes2": ("kümes tarafı lambalar", "switch_3"),
               "psacak": ("kümes tarafı lambalar", "switch_2"),
               "pveranda": ("kamelya ışıkları", "switch_1"),
               "vsacak": ("kamelya ışıkları", "switch_3"),
               "aplik": ("müşteminat 2", "switch_1")}   # Mert 2026-12-27: kapinin iki yanindaki dis aplikler
# Birkac tusun ortak yeri: herhangi biri aciksa yanar (Mert 2026-12-27: ayni odanin lambalari, ikisi de o iki camdan gorunur)
KOY3D_COK = {"mcam": (("müşteminat 2", "switch_3"), ("müşteminat", "switch_1"), ("müşteminat", "switch_2"))}
KOY3D_SU = {"cim1": "cim 1", "cim2": "cim 2", "cit": "cit", "sebze": "sebze", "musluk": "musl"}


# Koy evinin verandadaki kapisi (Mert 2026-12-29): gorselde yesil / kirmizi, yaninda en son acildigi saat
KOY_KAPI_PATH = os.path.join(DATA_DIR, "koy_ev_kapi.json")
_koy_kapi = {"d": None, "dene": 0}


def koy_ev_kapisi(devs):
    return next((d for d in devs if "door_open" in d and "tank" not in d and is_koy(d["name"]) and "garaj" not in lower_tr(d["name"])), None)


def _koy_kapi_gecmis(did):
    """Evim kendisi hic gormediyse son acilmayi bir kez Tuya kaydindan (en fazla 7 gun) alir."""
    try:
        now_ms = int(time.time() * 1000)
        logs = cloud.report_logs(did, "doorcontact_state", now_ms - 7 * 86400 * 1000, now_ms)
        hits = [int(x.get("event_time", 0)) // 1000 for x in logs if str(x.get("value")).lower() in ("true", "1")]
        if hits and not _koy_kapi["d"].get("son"):
            _koy_kapi["d"]["son"] = max(hits)
            _save_json(KOY_KAPI_PATH, _koy_kapi["d"])
    except Exception:  # noqa: BLE001
        pass


def _koy_kapi_bak(devs, now):
    d = koy_ev_kapisi(devs)
    if not d:
        return
    if _koy_kapi["d"] is None:
        _koy_kapi["d"] = _load_json(KOY_KAPI_PATH)
    k = _koy_kapi["d"]
    if d["online"]:
        acik = bool(d["door_open"])
        if acik != k.get("acik"):
            if acik and "acik" in k:
                k["son"] = int(now)
            k["acik"] = acik
            _save_json(KOY_KAPI_PATH, k)
    if not k.get("son") and not DEMO and now > _koy_kapi["dene"]:
        _koy_kapi["dene"] = now + 6 * 3600
        threading.Thread(target=_koy_kapi_gecmis, args=(d["id"],), daemon=True).start()
    if k.get("son"):
        d["last_open"] = k["son"]


@app.route("/api/anne/koy3d")
@login_required
def api_anne_koy3d():
    """Annemlerin "Ev görsel" sekmesi (Mert 2026-12-23): gorseldeki lamba, su ve sinyal durumlari. None = bilinmiyor / cevrim disi."""
    devs = get_devices()
    by_id = {d["id"]: d for d in devs}

    def tus(d, code):
        if not d or d.get("online") is False:
            return None
        if d.get("gangs"):
            g = [x["on"] for x in d["gangs"] if code is None or x["code"] == code]
            return any(g) if g else None
        return bool(d.get("on"))

    lamba, kim = {}, {}
    for k, (ad, code) in KOY3D_LAMBA.items():
        bul = _isik_bul(ad, [d for d in devs if d.get("switch_code") or d.get("gangs")])
        # cok esleme varsa cevrim ici olan; kim = tusun gonderecegi cihaz (isim esleme sadece burada yapilir)
        d = next((x for x in bul if x.get("online") is not False), bul[0] if bul else None)
        lamba[k] = tus(d, code)
        if d and code and not d.get("gangs"):
            kim[k] = {"id": d["id"], "code": d["switch_code"]}
        elif d and code and any(g["code"] == code for g in d["gangs"]):
            kim[k] = {"id": d["id"], "code": code}
        elif d and not code:
            kim[k] = {"id": d["id"], "code": None}   # tum tuslari birlikte (Mert 2026-12-26: gorselden bunlar da acilsin)
    cok = {}
    for k, tuslar in KOY3D_COK.items():
        durum, cok[k] = [], []
        for ad, code in tuslar:
            d = next(iter(_isik_bul(ad, [d for d in devs if d.get("gangs")])), None)
            if d:
                durum.append(tus(d, code))
                cok[k].append([d["id"], code])
        lamba[k] = True if True in durum else False if False in durum else None
    su = {}
    for z in (_load_json(SULAMA_PATH) or {}).get("zones") or []:
        k = next((k for k, w in KOY3D_SU.items() if w in _tr_ascii(z.get("name") or "")), None)
        if k:
            su[k] = tus(by_id.get(z.get("device_id")), z.get("code") or None)

    def al(alan):   # ayni ise bakan eski, cevrim disi cihaz varsa cevrim ici olani sec
        return next((d[alan] for d in devs if d.get(alan) and d.get("online") is not False and not (alan == "pump" and d.get("well"))), {})
    ic = klima_sensor_temp(klima_settings(), devs)   # koy ekranindaki "Ev içi" ile ayni sensor
    # Bahce sigortasi: anlik amper ve bugunku tutar, koy ekraninin sol sutunuyla ayni hesap (Mert 2026-12-26)
    b = next((d for d in devs if d.get("category") in ENERGY_CATS and "bahce" in _tr_ascii(d["name"])), None)
    bahce = None if not b else {"a": b.get("current") if b.get("online") else None,
                                "tl": round(b["kwh_today"] * b["price"], 2) if b.get("kwh_today") is not None and b.get("price") else None}
    g = koy_analizor()   # koyun genel anlik akimi (Mert 2026-12-26)
    koy = None if not g else {"a": g.get("current") if g.get("online") else None}
    ek = koy_ev_kapisi(devs) or {}
    canli = _koy3d_canli()   # Mert 2026-12-29: gercek arabalar ve insanlar telefonlarda da
    # Mert 2027-01-01: koy evinin icindeki hareket sensoru, onun telefonunda gorselin kenarinda yuruyen adam
    har = next((d for d in devs if "motion" in d and is_koy(d["name"]) and re.search(r"\bic", _tr_ascii(d["name"]))), None)
    return jsonify(v=koy3d_surum(), ic_har=None if not har or har.get("online") is False else bool(har["motion"]), arac=canli if canli["var"] else None, evkapi=ek["door_open"] if ek.get("online") else None, evkapi_t=ek.get("last_open"), koy=koy, bahce=bahce, ev_ici=ic["temp"] if ic else None, lamba=lamba, kim=kim, cok=cok, su=su, kuyu=al("well").get("running"), depo=al("tank").get("full"),
                   hazir=al("pump").get("on"), calisiyor=al("pump").get("running"))


# Koy ekranindaki Isiklar listesi (index.html FAVORITES ile ayni; Mert 2026-12-17 "koydeki tum isiklari kapat")
KOY_TUM_ISIKLAR = ("bahçe ışık aç", "bahce yol aydınlatması", "spot ışıklar", "kümes tarafı lambalar", "müşteminat",
                   "müşteminat 2", "kamelya ışıkları", "kanaryalar ampulü", "köy bahçe ışıkları", "şömine önü ampulü",
                   "bahçe rgb ampul", "bahçe rgb")   # Mert 2026-12-27: yeni renkli bahce ampulu


@app.route("/api/anne/koy-hepsi-kapat", methods=["POST"])
@login_required
def api_anne_koy_hepsi_kapat():
    devs = [d for d in get_devices(force=True) if d.get("switch_code") or d.get("gangs")]
    secili = {}
    for ad in KOY_TUM_ISIKLAR:
        for d in _isik_bul(ad, devs):
            secili[d["id"]] = d
    n, hata = 0, []
    for d in secili.values():
        if d.get("online") is False:
            continue
        try:
            if d.get("gangs"):
                for g in d["gangs"]:
                    if g["on"]:
                        send_command(d["id"], g["code"], False); n += 1
            elif d.get("on"):
                send_command(d["id"], d["switch_code"], False); n += 1
        except Exception as e:  # noqa: BLE001
            hata.append(f"{d['name']}: {e}")
    return jsonify(ok=not hata, kapatilan=n, hata=hata)


def _koy_klima_calistir(ne, kimden, kaynak=""):
    with _ac_lock:
        st = klima_settings()
        if ne != "off":
            st["mode"] = ne
        try:
            ac_send(st, ne != "off", kimden)
            st.pop("error", None)
        except Exception as e:  # noqa: BLE001
            return jsonify(error=str(e)), 502
        finally:
            klima_save(st)
    klima_bildir("koy", ne, kaynak)
    return jsonify(ok=True)


@app.route("/api/anne/koy-klima/<ne>", methods=["POST"])
@login_required
def api_anne_koy_klima(ne):
    """Annemlerin sayfasi (Mert 2026-12-17): koy klimasini sicak / soguk ac (koy ekranindaki 'Hemen calistir' ile ayni); 2026-12-27: kapat."""
    if ne not in ("cool", "heat", "off"):
        return jsonify(error="yok"), 404
    return _koy_klima_calistir(ne, "annemlerin sayfasından " + ("kapatıldı" if ne == "off" else "açıldı"), "Annemlerin sayfasından")


@app.route("/api/telefon/klima/<ev>/<ne>", methods=["POST"])
@login_required
def api_telefon_klima(ev, ne):
    """Mert'in telefonu (2026-12-17): koy klimasi sicak/soguk/kapat, Burgaz ev klimasi ac/kapat (Tuya senaryolari)."""
    if ev == "koy" and ne in ("cool", "heat", "off"):
        return _koy_klima_calistir(ne, "telefondan " + ("kapatıldı" if ne == "off" else "açıldı"), "Telefondan")
    if ev == "ev" and ne in ("on", "off"):
        sc = find_scene(("klima",), ("on", "aç", "ac")) if ne == "on" else find_scene(("klima",), ("off", "kapat", "kapa"))
        if not sc:
            return jsonify(error="Burgaz klima senaryosu bulunamadı"), 404
        if not DEMO:
            try:
                run_scene(sc)
            except Exception as e:  # noqa: BLE001
                return jsonify(error=f"Senaryo çalışmadı: {e}"), 502
        st = {"on": False, "mode": "cool", "temp": 22}
        st.update(_load_json(_bz_klima_path()) or {})
        st["on"] = ne == "on"
        os.makedirs(DATA_DIR, exist_ok=True)
        _save_json(_bz_klima_path(), st)
        klima_bildir("ev", ne, "Telefondan")
        return jsonify(ok=True)
    return jsonify(error="yok"), 404


@app.route("/api/anne/koy-kapi/<ne>", methods=["POST"])
@login_required
def api_anne_koy_kapi(ne):
    """Annemlerin sayfasi (Mert 2026-12-17): koy garaj kapisi ve koy tekli kapi. Once Tuya Smart senaryosu
    ('Köy garaj aç' / 'Köy tekli kapı aç'), garajda senaryo yoksa koy ekranindaki garaj tusuyla ayni yol."""
    if ne == "tekli":
        sc = find_scene(("tekli",), ("kapı", "kapi"), koy=True)
        if not sc:
            return jsonify(error="'Köy tekli kapı' senaryosu bulunamadı."), 404
    elif ne == "garaj":
        sc = find_scene(("garaj", "garage"), koy=True)
        if not sc:
            dev = next((d for d in get_devices() if d.get("garage") and is_koy(d["name"]) and "tekli" not in lower_tr(d["name"])), None)
            if not dev:
                return jsonify(error="Köy garaj kapısı bulunamadı."), 404
            return api_garage(dev["id"])
    else:
        return jsonify(error="yok"), 404
    try:
        if not DEMO:
            run_scene(sc)
    except Exception as e:  # noqa: BLE001
        return jsonify(error=f"Çalışmadı: {e}"), 502
    if ne == "garaj":
        garaj_isik_iste()
    return jsonify(ok=True)


# --- Garaj acilinca bahce RGB ampulu (Mert 2026-12-27: "garaj aç dediğimizde ışığı 30 saniye kırmızıya döndür,
# sonra geri sarı %100 yak"; once 21:00'den sonraydi, ayni aksam: "hava kararmasına göre ayarla, otomatik yaz kış"). Koy garaji icin, hangi ekrandan basilirsa basilsin.
GARAJ_ISIK_PATH = os.path.join(DATA_DIR, "garaj_isik.json")
GARAJ_ISIK_SN = 30
_garaj_isik = {"iste": False, "bit": 0, "son": ""}   # bit: kirmizinin bitecegi an (diskte de durur, yeniden baslarsa sariya donsun)


KARANLIK_ACI = -4.0      # gunes ufkun bu kadar altindayken hava karanlik: gun batimindan ~20 dk sonra, dogusundan ~20 dk once


def gunes_yuksekligi(t=None):
    """Lüleburgaz'da gunesin ufka gore acisi (derece; eksi = batmis). Internet gerekmez, ~0,5 derece dogru."""
    n = (time.time() if t is None else t) / 86400 + 2440587.5 - 2451545.0
    g = math.radians((357.528 + 0.9856003 * n) % 360)
    boylam = math.radians((280.46 + 0.9856474 * n) % 360 + 1.915 * math.sin(g) + 0.02 * math.sin(2 * g))
    egim = math.radians(23.439)
    sag = math.atan2(math.cos(egim) * math.sin(boylam), math.cos(boylam))
    dik = math.asin(math.sin(egim) * math.sin(boylam))
    saat = math.radians(((18.697375 + 24.06570982441908 * n) % 24) * 15 + 27.36) - sag
    e = math.radians(41.40)
    return math.degrees(math.asin(math.sin(e) * math.sin(dik) + math.cos(e) * math.cos(dik) * math.cos(saat)))


def hava_karanlik(t=None):
    return gunes_yuksekligi(t) < KARANLIK_ACI


def garaj_isik_iste():
    if ayar("garaj_isik") and hava_karanlik():
        _garaj_isik["iste"] = True      # isi arkadaki dongu yapar, kapi komutu beklemesin


def _garaj_isik_yak(d, h):
    if not d.get("on"):
        send_command(d["id"], d["switch_code"], True)
    send_command(d["id"], "work_mode", "colour")
    send_command(d["id"], d["color_code"], {"h": h, "s": d["color_max"], "v": d["color_max"]})


def _garaj_isik_tick(now):
    g = _garaj_isik
    if not g["iste"] and not (g["bit"] and now >= g["bit"]):
        return
    d = next((d for d in _isik_bul("bahçe rgb", get_devices()) if d.get("color_code") and d.get("switch_code")), None)
    hazir = d and d.get("online") is not False
    if g["iste"]:
        g["iste"] = False
        if not hazir:
            g["son"] = f"{simdi_tr():%d.%m %H:%M:%S} ampul çevrim dışı"
            return
        g["bit"] = int(now) + GARAJ_ISIK_SN
        _save_json(GARAJ_ISIK_PATH, {"bit": g["bit"]})     # once yazilir, sonra kirmizi yanar
        _garaj_isik_yak(d, 0)
        g["son"] = f"{simdi_tr():%d.%m %H:%M:%S} kırmızı"
        return
    if now - g["bit"] > 600:                # 10 dk boyunca olmadi: birak
        g["son"] += ", sarıya dönemedi"
    elif not hazir:
        return
    else:
        r = _ampul_renk(d)
        # Bu 30 sn icinde biri isigi kapattiysa ya da baska renk sectiyse dokunma
        if d.get("on") and r["renkli"] and min(r["h"], 360 - r["h"]) <= 15:
            _garaj_isik_yak(d, 50)
            g["son"] += ", sarı"
        else:
            g["son"] += ", elle değişmiş"
    g["bit"] = 0
    _save_json(GARAJ_ISIK_PATH, {"bit": 0})


def _garaj_isik_loop():
    _garaj_isik["bit"] = (_load_json(GARAJ_ISIK_PATH) or {}).get("bit") or 0
    while True:
        bekle = 0.5
        try:
            _garaj_isik_tick(time.time())
        except Exception as e:  # noqa: BLE001
            _garaj_isik["son"] = f"{simdi_tr():%d.%m %H:%M:%S} hata: {str(e)[:80]}"
            bekle = 5
        time.sleep(bekle)


# --- Telefon bildirimleri (Web Push, Mert 2026-12-17: once sadece Mert'in telefon sayfasinda deneme) ---
PUSH = WebPush(os.path.join(HERE, "veri"))


def bildirim(baslik, metin="", etiket=None, grup="mert", sayfa=None):
    """Arka planda gruptaki abone telefonlara bildirim (mert: telefon sayfasi, anne: annemlerin sayfasi)."""
    url = ("/anne" if grup == "anne" else "/telefon") + (f"#{sayfa}" if sayfa else "")
    threading.Thread(target=lambda: PUSH.gonder(baslik, metin, url=url, etiket=etiket, grup=grup), daemon=True).start()


@app.route("/api/anne/push", methods=["GET", "POST"])
@login_required
def api_anne_push():
    """Annemlerin sayfasindaki zil (Mert 2026-12-17): ayri grup, Mert'in bildirimleri onlara gitmez."""
    if request.method == "GET":
        return jsonify(anahtar=PUSH.public_key())
    b = request.get_json(silent=True) or {}
    if b.get("islem") == "abone":
        try:
            PUSH.ekle(b.get("abonelik") or {}, "annemler", grup="anne")
        except ValueError as e:
            return jsonify(error=str(e)), 400
        return jsonify(ok=True)
    if b.get("islem") == "sil":
        ep = str(b.get("endpoint") or "")
        if any(x.get("endpoint") == ep and x.get("grup") == "anne" for x in PUSH.subs()):
            PUSH.sil(ep)
        return jsonify(ok=True)
    return jsonify(error="?"), 400


@app.route("/telefon-sw.js")
def telefon_sw():
    from flask import send_from_directory
    r = send_from_directory(os.path.join(HERE, "static"), "telefon-sw.js", mimetype="application/javascript")
    r.headers["Cache-Control"] = "no-cache"
    r.headers["Service-Worker-Allowed"] = "/"
    return r


@app.route("/api/push", methods=["GET", "POST"])
@login_required
def api_push():
    if request.method == "GET":
        return jsonify(anahtar=PUSH.public_key(), sayi=len(PUSH.subs()), son=PUSH.son)
    b = request.get_json(silent=True) or {}
    if b.get("islem") == "abone":
        try:
            PUSH.ekle(b.get("abonelik") or {}, str(b.get("ad") or "")[:40])
        except ValueError as e:
            return jsonify(error=str(e)), 400
        return jsonify(ok=True, sayi=len(PUSH.subs()))
    if b.get("islem") == "sil":
        PUSH.sil(str(b.get("endpoint") or ""))
        return jsonify(ok=True)
    if b.get("islem") == "deneme":
        n, hata = PUSH.gonder("Evim", "Deneme bildirimi · " + simdi_tr().strftime("%H:%M"), etiket="deneme")
        return jsonify(ok=n > 0, gonderilen=n, hata=hata)
    return jsonify(error="?"), 400


def burgaz_analizor():
    """Burgaz ev enerji analizoru (burgaz.html bzAnalyzer ile ayni secim)."""
    lst = [d for d in get_devices() if d.get("category") in ENERGY_CATS and "bahce" not in _tr_ascii(d["name"])]
    def uy(d):
        t = _tr_ascii(d["name"])
        return not is_koy(d["name"]) and ("evim" in t or "burgaz" in t or "ev" in re.split(r"[^a-z0-9]+", t))
    return next((d for d in lst if uy(d)), None) or next((d for d in lst if not is_koy(d["name"]) and d.get("site") == "Lüleburgaz ev"), None)


def koy_analizor():
    """Koy enerji analizoru (index.html energyLabel ile ayni secim)."""
    bz = burgaz_analizor()
    lst = [d for d in get_devices() if d.get("category") in ENERGY_CATS and (bz is None or d["id"] != bz["id"])
           and "bahce" not in _tr_ascii(d["name"])]
    return next((x for x in lst if is_koy(x["name"]) or "enerji analiz" in _tr_ascii(x["name"])), None) \
        or next((x for x in lst if x.get("site") == "Köy"), None)


KLIMA_AD = {"heat": "sıcak açıldı", "cool": "soğuk açıldı", "on": "açıldı", "off": "kapatıldı"}


def klima_bildir(ev, ne, kaynak):
    """Mert 2026-12-17: klima acildi/kapandi bildirimi. Koyde 45 sn sonra analizor akimindaki degisimi de yazar."""
    ad = ("Köy kliması " if ev == "koy" else "Ev kliması ") + KLIMA_AD.get(ne, ne)
    analiz, yer = (koy_analizor, "köy") if ev == "koy" else (burgaz_analizor, "ev")
    def is_():
        try:
            a = analiz()
            once = a.get("current") if a else None
            time.sleep(45)
            get_devices(force=True)
            a = analiz()
            sonra = a.get("current") if a else None
            fark = ""
            if isinstance(once, (int, float)) and isinstance(sonra, (int, float)):
                fark = f" · {yer} akım {once:.1f} → {sonra:.1f} A".replace(".", ",")
            PUSH.gonder(ad, f"{kaynak} · {simdi_tr():%H:%M}{fark}", etiket="klima-" + ev)
        except Exception:  # noqa: BLE001
            pass
    threading.Thread(target=is_, daemon=True).start()


def salon_sensor():
    """Burgaz salon sicaklik sensoru (burgaz.html ile ayni: adinda salon, koy degil, Luleburgaz ev once)."""
    lst = [d for d in get_devices() if isinstance(d.get("temp"), (int, float)) and "salon" in _tr_ascii(d["name"]) and not is_koy(d["name"])]
    return next((d for d in lst if d.get("site") == "Lüleburgaz ev"), None) or (lst[0] if lst else None)


def _akim_gecmis(d, n=90):
    """Mert 2026-12-19: telefon klima ekranindaki ince akim grafigi icin son 1 saatin akimi [[t, A], ...] (en fazla n nokta)."""
    h = [x for x in ((d or {}).get("history") or []) if isinstance(x, (list, tuple)) and len(x) > 1 and isinstance(x[1], (int, float))]
    k = max(1, -(-len(h) // n))
    return [[int(x[0]), round(x[1], 2)] for x in h[::k]]


@app.route("/api/telefon/ev-durum")
@login_required
def api_telefon_ev_durum():
    """Mert 2026-12-17: ev (Burgaz) klimasi karti: salon derecesi + Burgaz analizor akimi."""
    a, t = burgaz_analizor(), salon_sensor()
    out = {"akim": (a or {}).get("current"), "guc": (a or {}).get("power"), "online": (a or {}).get("online"), "gecmis": _akim_gecmis(a)}
    kl = _load_json(_bz_klima_path()) or {}
    out["klima"] = {"on": bool(kl.get("on")), "mode": kl.get("mode") or "cool"}
    if not a:
        out["error"] = "Ev analizörü bulunamadı"
    if t:
        out.update(sicaklik=t.get("temp"), nem=t.get("humidity"), sensor=t["name"])
    return jsonify(out)


@app.route("/api/widget/derece")
def api_widget_derece():
    """Mert 2026-12-20: telefon ana ekran widget'i (Claude uygulamasi) icin Burgaz salon + yatak odasi derece/nem.
    Giris gerekmez (widget sifre tutamaz); sadece bu 2 sayiyi verir, baska hicbir sey."""
    out = {"zaman": int(time.time())}
    try:
        devs = get_devices()
        for k in ("salon", "yatak"):
            d = _oda_sensor(k, devs)
            if d:
                out[k] = {"derece": round(float(d["temp"]), 1), "nem": d.get("humidity"),
                          "cevrimici": d.get("online") is not False}
    except Exception:  # noqa: BLE001
        pass
    r = jsonify(out)
    r.headers["Cache-Control"] = "no-store"
    return r


@app.route("/api/telefon/sulama")
@login_required
def api_telefon_sulama():
    """Mert 2026-12-18: telefon Sulama sekmesi, kuyu ve hidrofor sadece durum; sulama bolgeleri 2026-12-27'den beri sureli acilir (sulama-komut)."""
    devs = get_devices()
    by_id = {d["id"]: d for d in devs}
    out = []
    for d in devs:
        if "well" in d:
            out.append({"tur": "kuyu", "ad": d["name"], "online": d.get("online", True),
                        "acik": bool(d.get("on")), "calisiyor": bool(d["well"].get("running")), "guc": d.get("power")})
    for d in devs:
        if d.get("pump"):
            out.append({"tur": "hidrofor", "ad": d["name"], "online": d.get("online", True),
                        "acik": bool(d["pump"].get("on")), "calisiyor": d["pump"].get("running"), "guc": d.get("power")})
    # Mert 2026-12-27: "deponun durumunu da goster, dolu bos". Samandira sadece dolu / dolu degil bilir.
    depo = sorted((d for d in devs if d.get("tank") and not d.get("pump")), key=lambda d: d.get("online") is False)[:1]
    for d in depo:
        out.append({"tur": "depo", "ad": "Su deposu", "cihaz": d["name"], "id": d["id"], "online": d.get("online", True),
                    "acik": False, "dolu": d["tank"].get("full"), "yuzde": d["tank"].get("pct")})
    for z in (_load_json(SULAMA_PATH) or {}).get("zones") or []:
        d = by_id.get(z.get("device_id"))
        if not d:
            continue
        on = d.get("on")
        if z.get("code") and d.get("gangs"):
            g = next((x for x in d["gangs"] if x.get("code") == z["code"]), None)
            on = g.get("on") if g else on
        out.append({"tur": "sulama", "ad": z.get("name") or d["name"], "online": d.get("online", True), "acik": bool(on),
                    "id": d["id"], "cihaz": d["name"], "zid": str(z.get("id")), "tus": bool(_sula_tus(z, d)[0]),
                    "bit": _sula_bit(str(z.get("id")), on), "dk": _sula["dk"].get(str(z.get("id"))),
                    "musluk": "muslu" in _tr_ascii(z.get("name") or d["name"])})
    # Mert 2026-12-19: "Tuya'da cevrimici ama burada cevrim disi" -> satira dokununca Tuya'daki tur / urun / ev / son veri
    for x in out:
        d = by_id.get(x.get("id")) or next((y for y in devs if y["name"] == (x.get("cihaz") or x["ad"])), None)
        if not d:
            continue
        b = {"tur": d.get("type"), "kategori": d.get("category")}
        try:
            if SL is not None and SL.active:
                b.update({k: v for k, v in SL.bilgi(d["id"]).items() if v not in (None, "")})
        except Exception:  # noqa: BLE001
            pass
        b["id_son"] = d["id"][-4:]
        x["bilgi"] = b
    # Mert 2026-12-19: aylardir veri gelmeyen (30+ gun) cevrim disi kuyu/hidrofor cihazlarini gosterme
    # (ornek: "Hidrafor ve tank" mini anahtar modulu, Agustos'tan beri sessiz; Mert ne oldugunu bilmiyordu)
    def _olu(x):
        t = (x.get("bilgi") or {}).get("guncelleme")
        if x.get("online") or x["tur"] == "sulama" or not isinstance(t, (int, float)):
            return False
        return time.time() - (t / 1000 if t > 1e11 else t) > 30 * 86400
    out = [x for x in out if not _olu(x)]
    return jsonify(liste=out, simdi=time.time())


# --- Telefondan sureli sulama (Mert 2026-12-27: "her birine dakika yazayim, ac deyim, o kadar sonra dursun kendisi")
# Sure laptopta tutulur ve diske yazilir: Evim yeniden baslasa da vana kapanir. Kapandigi gorulene kadar yeniden denenir.
SULA_PATH = os.path.join(DATA_DIR, "sulama_sure.json")
SULA_EN_COK = 180          # dakika; yanlis yazilan sayi suyu gunlerce acik birakmasin
SULA_KONTROL = 25          # kapat komutundan bu kadar sn sonra vana gercekten kapandi mi bakilir
_sula_lock = threading.RLock()
_sula = {"acik": {}, "dk": {}, "dur": {}}      # dur: insan geldigi icin yarida duran program sulamasi (_sizle); acik: bolge -> {did, code, ad, bas, bit, kapat, deneme, haber}; dk: bolge -> son yazilan dakika


def _sula_yaz():
    _save_json(SULA_PATH, _sula)


def _sula_bolge(zid):
    """(bolge adi, cihaz, tus kodu, su an acik mi) ya da None."""
    z = next((z for z in (_load_json(SULAMA_PATH) or {}).get("zones") or [] if str(z.get("id")) == str(zid)), None)
    d = next((d for d in get_devices() if z and d["id"] == z.get("device_id")), None)
    if not d:
        return None
    return (z.get("name") or d["name"], d) + _sula_tus(z, d)


def _sula_bit(zid, on):
    """Telefona: sure ne zaman doluyor. Sure dolmus ve vana kapanmissa None (kapandigi arkada bir kez daha denetlenir)."""
    bit = (_sula["acik"].get(zid) or {}).get("bit")
    return bit if bit and (on or bit > time.time()) else None


def _sula_tus(z, d):
    g = next((x for x in d.get("gangs") or [] if x.get("code") == z.get("code")), None)
    if g:
        return g["code"], bool(g.get("on"))
    return (None if d.get("gangs") else d.get("switch_code")), bool(d.get("on"))


@app.route("/api/telefon/sulama-komut", methods=["POST"])
@login_required
def api_telefon_sulama_komut():
    v = request.get_json(silent=True) or {}
    zid = str(v.get("id") or "")
    b = _sula_bolge(zid)
    if not b or not b[2]:
        return jsonify(error="Bu bölgenin vanası bulunamadı"), 404
    ad, d, code, _ = b
    if v.get("ne") == "kapat":
        with _sula_lock:
            _sprog_elle_kapat(zid)
            k = _sula["acik"].setdefault(zid, {"did": d["id"], "code": code, "ad": ad, "bas": int(time.time()), "deneme": 0, "haber": False})
            k.update(bit=int(time.time()), kapat=0)
            _sula_yaz()
            hata = _sula_kapat(zid, k)
        return (jsonify(error=f"Kapatılamadı, yeniden deniyorum: {hata}"), 502) if hata else jsonify(ok=True)
    try:
        dk = int(v.get("dk"))
    except (TypeError, ValueError):
        dk = 0
    # Mert 2026-12-30: ev muslugu eve su verir, dakikasi yok; kapatilana kadar acik kalir
    if v.get("ne") == "ac" and v.get("dk") is None and "muslu" in _tr_ascii(ad):
        if d.get("online") is False:
            return jsonify(error="Vana çevrim dışı, açılamıyor"), 409
        with _sula_lock:
            if _sula["acik"].pop(zid, None):      # eski sureden ya da kapatma denemesinden kalan kayit suyu kesmesin
                _sula_yaz()
            try:
                send_command(d["id"], code, True)
            except Exception as e:  # noqa: BLE001
                return jsonify(error=f"Açılamadı: {str(e)[:120]}"), 502
        return jsonify(ok=True)
    if v.get("ne") != "ac" or not 1 <= dk <= SULA_EN_COK:
        return jsonify(error=f"1 ile {SULA_EN_COK} arasında dakika yaz"), 400
    if d.get("online") is False:
        return jsonify(error="Vana çevrim dışı, açılamıyor"), 409
    with _sula_lock:
        now = int(time.time())
        _sula["dk"][zid] = dk
        _sula["dur"].pop(zid, None)
        _sula["acik"][zid] = {"did": d["id"], "code": code, "ad": ad, "bas": now, "bit": now + dk * 60, "kapat": 0, "deneme": 0, "haber": False}
        _sula_yaz()                # once sure yazilir, sonra su acilir: tam bu anda yeniden baslarsa acik unutulmasin
        try:
            send_command(d["id"], code, True)
        except Exception as e:  # noqa: BLE001
            _sula["acik"][zid]["bit"] = now      # komut yine de gitmis olabilir: vana kapatilir
            _sula_yaz()
            return jsonify(error=f"Açılamadı: {str(e)[:120]}"), 502
    return jsonify(ok=True, bit=now + dk * 60)


def _sula_kapat(zid, k):
    """Kapat komutu; hata metni ya da ''. Bolge, kapandigi gorulunce listeden cikar (_sula_kontrol)."""
    k["deneme"] += 1
    k["kapat"] = int(time.time())
    hata = ""
    try:
        send_command(k["did"], k["code"], False)
    except Exception as e:  # noqa: BLE001
        hata = str(e)[:120]
    _sula_yaz()
    return hata


def _sula_kontrol():
    now = time.time()
    with _sula_lock:
        if not _sula["acik"]:
            return
        devs = {d["id"]: d for d in get_devices()}
        for zid, k in list(_sula["acik"].items()):
            d = devs.get(k["did"])
            acik = _sula_tus({"code": k["code"]}, d)[1] if d and d.get("online") is not False else None   # None: bilinmiyor
            # Tek bir "kapali" bilgisine guvenilmez (gel git yapan vana var): kesintisiz surmesi gerekir
            k["kapali"] = (k.get("kapali") or now) if acik is False else 0
            sure = now - k["kapali"] if k["kapali"] else 0
            if now < k["bit"]:
                if sure >= 60 and now - k["bas"] > 90:        # baska yerden kapatilmis
                    _sula["acik"].pop(zid)
                    _sula_yaz()
                continue
            if not k["kapat"]:
                k["kapali"] = 0
                _sula_kapat(zid, k)
            elif sure >= 20 and now - k["kapat"] >= 20:
                _sula["acik"].pop(zid)
                _sula_yaz()
            elif acik is not False and now - k["kapat"] >= SULA_KONTROL:
                if k["deneme"] >= 4 and not k["haber"]:
                    k["haber"] = True
                    if ayar("sulama_kapanmadi"):
                        bildirim(f"{k['ad']} sulaması kapanmadı", "Süre doldu ama vana hâlâ açık ya da cevap vermiyor. Denemeye devam ediyorum.", "sulama", sayfa="sul")
                _sula_kapat(zid, k)


# --- Haftalik sulama programi (Mert 2026-12-30: "haftalik program ve saat araligi, hangilerinin ne zaman acilacagini seceyim")
# Program: {id, bolge: [zid], gun: [0=Pazartesi..6], bas: "06:00", bit: "06:30", acik, gec: bu andan once baslayan araligi sayma}
# Bolgeyi _sula["acik"] kaydiyla acar: kapatma, yeniden deneme ve geri sayim sureli sulamayla ayni yoldan gider.
SPROG_PATH = os.path.join(DATA_DIR, "sulama_program.json")
SPROG_EN_COK = 360         # dakika
_sprog = {"liste": None, "iz": {}}  # iz: program -> {"b": araligin basi, "z": {bolge: {n: deneme, t: son deneme, tamam}}}


def _sprog_oku():
    if _sprog["liste"] is None:
        d = _load_json(SPROG_PATH) or {}
        _sprog["liste"], _sprog["iz"] = list(d.get("liste") or []), dict(d.get("iz") or {})
    return _sprog["liste"]


def _sprog_yaz():
    _save_json(SPROG_PATH, _sprog)


def _sprog_araliklar(p, now, gunler):
    """Programin bugune gore verilen gunlerdeki (bas, bit) zamanlari (epoch, Turkiye saati)."""
    gun0 = int((now + 10800) // 86400)            # 1 Ocak 1970 Persembe = 3
    b, e = (int(x[:2]) * 3600 + int(x[3:]) * 60 for x in (p["bas"], p["bit"]))
    for g in gunler:
        if (gun0 + g + 3) % 7 in p["gun"]:
            t = (gun0 + g) * 86400 - 10800
            yield t + b, t + e + (86400 if e <= b else 0)      # gece yarisini gecen aralik ertesi gun biter


def _sprog_simdi(p, now):
    """Su an gecerli aralik (bas, bit); kamera engeli yuzunden bekleyen bolge varsa araligi bitmis olsa da doner."""
    if not p.get("acik"):
        return None
    iz = _sprog["iz"].get(p["id"])
    if iz and any(z.get("engel") and not z.get("tamam") and now < (z.get("bit") if z["n"] else iz["b"] + 4 * 3600) for z in iz["z"].values()):
        b, e = (int(x[:2]) * 60 + int(x[3:]) for x in (p["bas"], p["bit"]))
        return iz["b"], iz["b"] + ((e - b) % 1440) * 60
    return next(((b, e) for b, e in _sprog_araliklar(p, now, (0, -1)) if b <= now < e and b >= p.get("gec", 0)), None)


def _sprog_sonraki(p, now):
    return next((b for b, _ in _sprog_araliklar(p, now, range(8)) if b > now), None) if p.get("acik") else None


def _sprog_birak(pid):
    """Program kapatildi, silindi ya da degisti: su an onun actigi su varsa kapat."""
    _sprog["iz"].pop(pid, None)
    for z in [z for z, x in _sula["dur"].items() if x["prog"] == pid]:
        _sula["dur"].pop(z)
        _sula_yaz()
    for k in _sula["acik"].values():
        if k.get("prog") == pid and k["bit"] > time.time():
            k.update(bit=int(time.time()), kapat=0)
            _sula_yaz()


def _sprog_elle_kapat(zid):
    """Mert bolgeyi elle kapatti: bu aralikta program yeniden acmasin."""
    now = time.time()
    _sula["dur"].pop(zid, None)
    for p in _sprog_oku():
        ar = _sprog_simdi(p, now)
        if ar and zid in p["bolge"]:
            iz = _sprog["iz"].setdefault(p["id"], {"b": ar[0], "z": {}})
            iz["z"].setdefault(zid, {"n": 0, "t": 0})["tamam"] = 1
            _sprog_yaz()


def _sprog_engel(p, zid, z, ar, now):
    """Su acilabilir mi? Acilacaksa kapanma zamani, degilse None (bakiliyor / ertelendi / bugun atlandi)."""
    e = ENGEL.al(zid)
    if not e or not ayar("sulama_engel") or z.get("yine"):
        return max(ar[1], now + ar[1] - ar[0]) if z.get("engel") else ar[1]
    if z.get("sonraki", 0) > now:
        return None
    if not z.get("bakis"):
        z["bakis"] = now
        ENGEL.arkada(zid)
        return None
    son = ENGEL.son.get(zid)
    if not son or son["t"] < z["bakis"]:
        if now - z["bakis"] > 180:            # bakis takildi (Evim yeniden baslamis da olabilir): yeniden
            z["bakis"] = 0
        return None
    z["bakis"] = 0
    ad = next((x.get("name") for x in (_load_json(SULAMA_PATH) or {}).get("zones") or [] if str(x.get("id")) == zid), None) or "Bölge"
    if son["hata"]:
        z["hata"] = z.get("hata", 0) + 1
        z["sonraki"] = now + 45
        if z["hata"] < 3 or z.get("engel"):   # engel goruldukten sonra kamera koptuysa acma, beklemeye devam
            if not z.get("engel") or now < ar[0] + e["en_cok"] * 60:
                return None
        else:
            if ayar("sulama_ertele"):
                bildirim(f"{ad}: kamera görüntü vermedi", "Engel var mı bakamadım, sulamayı yine de açtım.", f"sulama-engel-{zid}", sayfa="sul")
            return ar[1]
    elif not son["ne"]:
        if z.get("engel") and ayar("sulama_ertele"):
            bildirim(f"{ad} sulaması başladı", f"Alan boşaldı, {p['bas']} programı şimdi başladı.", f"sulama-engel-{zid}", sayfa="sul")
        return max(ar[1], now + ar[1] - ar[0]) if z.get("engel") else ar[1]
    else:
        ilk, z["engel"], z["ad"], z["hata"] = not z.get("engel"), son["ne"], son["ad"], 0
        z["sonraki"], z["son"] = now + 300, ar[0] + e["en_cok"] * 60
        if now < z["son"]:
            _sprog_yaz()
            if ilk and ayar("sulama_ertele"):
                bildirim(f"{ad} sulaması ertelendi", f"Kamerada {son['ad']} göründü. Boşalınca açarım, en geç {_saat_yaz(z['son'])}. Yanlışsa dokun, 'Boş, sula' de.",
                         f"sulama-engel-{zid}", sayfa="sul")
            return None
    z["tamam"], z["atla"] = 1, 1
    _sprog_yaz()
    if ayar("sulama_ertele"):
        bildirim(f"{ad} bugün sulanmadı", f"{p['bas']} programında alan boşalmadı ({z.get('ad') or 'engel'}).", f"sulama-engel-{zid}", sayfa="sul")
    return None


# Mert 2026-12-30: "sulama varken biri gelirse ne yapar" -> bolgede secildiyse program sulamasi surerken de alana bakilir; insan
# gorulurse su kapanir, alan art arda iki bakista bossa kalan sure tamamlanir. Elle acilan sulamaya karismaz.
SIZLE_ARA, SIZLE_BOS_ARA = 10, 45      # sn: su akarken / durmusken bakis araligi


def _sizle_kontrol():
    now = time.time()
    with _sula_lock:
        acik_mi = ayar("sulama_engel")
        for zid, k in list(_sula["acik"].items()):
            if k.get("prog") and k["bit"] > now and zid in _sula["dur"]:      # baska bir program bolgeyi yeniden acti
                _sula["dur"].pop(zid)
                _sula_yaz()
            if k.get("yeniden") and k["bit"] - now > 20:      # devam komutu vanaya ulasti mi
                b = _sula_bolge(zid)
                if b and b[3] and b[1].get("online") is not False:
                    k["yeniden"] = 0
                elif now - k["yeniden"] > 25:
                    k["n"] = k.get("n", 1) + 1
                    if k["n"] > 4:
                        k["yeniden"] = 0
                        if ayar("sulama_acilmadi"):
                            bildirim(f"{k['ad']} yeniden açılamadı", "Alan boşaldı ama vana cevap vermiyor, kalan süre sulanmadı.", "sulama-ac", sayfa="sul")
                    else:
                        k["yeniden"], k["bas"] = int(now), int(now)
                        try:
                            send_command(k["did"], k["code"], True)
                        except Exception:  # noqa: BLE001
                            pass
            e = ENGEL.al(zid) if k.get("prog") and acik_mi and not k.get("izleme") else None
            if not e or not e.get("izle") or k["bit"] - now < 45:
                continue
            son = ENGEL.izle.get(zid)
            if son and son["t"] > k["bas"] and son["ne"]:
                kalan = int(k["bit"] - now)
                _sula["dur"][zid] = {"prog": k["prog"], "did": k["did"], "code": k["code"], "ad": k["ad"], "kalan": kalan, "bas": int(now),
                                     "son": int(k.get("dur_son") or now + e["en_cok"] * 60), "bos": 0, "t": int(now)}
                z = ((_sprog["iz"].get(k["prog"]) or {}).get("z") or {}).get(zid)
                if z:                              # acilis henuz dogrulanmadiysa program ac komutunu tekrarlamasin
                    z["tamam"] = 1
                    _sprog_yaz()
                k.update(bit=int(now), kapat=0)
                ENGEL.son[zid] = dict(son)         # "Resme bak" bu kareyi gosterir
                _sula_yaz()
                if not k.get("dur_son") and ayar("sulama_ertele"):
                    bildirim(f"{k['ad']} sulaması durdu", f"Alanda insan göründü. Gidince kalan {max(1, round(kalan / 60))} dakikayı tamamlarım.", f"sulama-engel-{zid}", sayfa="sul")
            elif not son or now - son["t"] > SIZLE_ARA:
                ENGEL.arkada(zid, ENGEL.insana_bak)
        for zid, x in list(_sula["dur"].items()):
            e = ENGEL.al(zid)
            if not ayar("sulama_program"):
                _sula["dur"].pop(zid)
                _sula_yaz()
                continue
            devam = not acik_mi or not e or not e.get("izle") or x.get("yine")
            if not devam and now > x["son"]:
                _sula["dur"].pop(zid)
                _sula_yaz()
                if ayar("sulama_ertele"):
                    bildirim(f"{x['ad']} yarım kaldı", f"Alan boşalmadı, kalan {max(1, round(x['kalan'] / 60))} dakika sulanmadı.", f"sulama-engel-{zid}", sayfa="sul")
                continue
            son = ENGEL.izle.get(zid)
            if not devam and son and son["t"] > x["t"]:
                x["t"] = son["t"]
                x["bos"] = 0 if son["ne"] or son["hata"] else x["bos"] + 1
                devam = x["bos"] >= 2
            if devam:
                _sula["dur"].pop(zid)
                _sula["acik"][zid] = {"did": x["did"], "code": x["code"], "ad": x["ad"], "bas": int(now), "bit": int(now + x["kalan"]), "kapat": 0, "deneme": 0, "haber": False,
                                      "prog": x["prog"], "dur_son": x["son"], "yeniden": int(now), "izleme": 1 if x.get("yine") else 0}
                _sula_yaz()                        # once kapanis yazilir, sonra su acilir
                try:
                    send_command(x["did"], x["code"], True)
                except Exception:  # noqa: BLE001
                    pass
            elif now - (son or x)["t"] > SIZLE_BOS_ARA:
                ENGEL.arkada(zid, ENGEL.insana_bak)


def _saat_yaz(t):
    return time.strftime("%H:%M", time.gmtime(t + 10800))


def _engel_kameralar():
    return [(c, a) for c, a, salon in _tanima_kameralar() if not salon and (c in XIAOMI_AD or not _salon_kam_mi(c))]


def _engel_kareler(kam):
    """Son 3 kare: surekli izlenen kameradan hazir, yoksa yayindan. Salon kamerasi hic verilmez."""
    k = next((x for x in _engel_kameralar() if x[0] == kam), None)
    if not k:
        raise RuntimeError("kamera çevrim dışı")
    sk = IZCI.surekli.get(kam)
    hazir = [j for t, j in (sk.kareler if sk else []) if time.time() - t < 60]
    if hazir:
        return hazir[-3:]
    a = _kare_adres(kam)
    if isinstance(a, bytes):
        return [a]
    from tanima import kare_al
    return kare_al(a, 3, sure=35)


def _engel_taze(kam):
    """Sulama surerken: Xiaomi kamerasinda hazir kareler 20-40 sn eski olabilir, kaydin sonundan simdiki kare okunur."""
    sk = IZCI.surekli.get(kam)
    yol = sk.yol_al() if hasattr(sk, "yol_al") else None
    if yol:
        from tanima import kuyruk_kare
        jpg = kuyruk_kare(yol, sk.genislik)
        if jpg:
            return [jpg]
    return _engel_kareler(kam)


import ajanlar  # noqa: E402
from sulama_engel import Engel  # noqa: E402
ENGEL_PATH = os.path.join(DATA_DIR, "sulama_engel.json")
ENGEL = Engel(os.path.join(DATA_DIR, "sulama_engel"), lambda: _load_json(ENGEL_PATH), lambda d: _save_json(ENGEL_PATH, d), lambda k: _engel_kareler(k),
              lambda kare, ref, alan: TANIMA.istek({"mod": "engel", "alan": alan}, [kare, *ref]), lambda k: _engel_taze(k))
_engel_cizim = {}        # kamera -> (zaman, jpeg): alan cizilirken gosterilen kare, kaydedince bos hali olarak kullanilir


@app.route("/api/telefon/sulama-engel-kare")
@login_required
def api_sulama_engel_kare():
    """?kam= : alan cizmek icin o anki kare; ?bolge= : son bakistaki kare. Diske yazilmaz."""
    if request.args.get("bolge"):
        kare = (ENGEL.son.get(request.args["bolge"]) or {}).get("kare")
        if not kare:
            return jsonify(error="Resim yok"), 404
    else:
        kam = request.args.get("kam", "")
        try:
            kare = _engel_kareler(kam)[-1]
        except Exception as e:  # noqa: BLE001
            return jsonify(error=str(e)[:120] or "Görüntü alınamadı"), 502
        _engel_cizim[kam] = (time.time(), kare)
    return app.response_class(kare, mimetype="image/jpeg", headers={"Cache-Control": "no-store"})


@app.route("/api/telefon/sulama-engel", methods=["POST"])
@login_required
def api_sulama_engel():
    v = request.get_json(silent=True) or {}
    zid, ne = str(v.get("bolge") or ""), v.get("ne")
    if not any(str(z.get("id")) == zid for z in (_load_json(SULAMA_PATH) or {}).get("zones") or []):
        return jsonify(error="Bölge bulunamadı"), 404
    if ne == "kaydet":
        alan = v.get("alan")
        try:
            alan = [[round(min(1.0, max(0.0, float(x))), 4) for x in p[:2]] for p in alan]
            assert 3 <= len(alan) <= 80 and all(len(p) == 2 for p in alan)
            yuz = abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(alan, alan[1:] + alan[:1]))) / 2
            assert yuz > .004
        except Exception:  # noqa: BLE001
            return jsonify(error="Kameradaki alanı parmağınla çevrele"), 400
        kam = str(v.get("kam") or "")
        if not any(c == kam for c, _ in _engel_kameralar()):
            return jsonify(error="Kamera bulunamadı"), 404
        if not v.get("insan") and not v.get("malzeme"):
            return jsonify(error="İnsan ya da eşyadan birini seç"), 400
        t, kare = _engel_cizim.get(kam, (0, None))
        try:
            ENGEL.kaydet(zid, kam, alan, v.get("insan"), v.get("malzeme"), v["en_cok"] if v.get("en_cok") in (30, 60, 120, 180) else 120, kare if time.time() - t < 900 else None, bool(v.get("izle")))
        except Exception as e:  # noqa: BLE001
            return jsonify(error=f"Kaydedildi ama boş hali öğrenilemedi: {e}"[:150]), 502
        return jsonify(ok=True)
    if ne == "sil":
        ENGEL.sil(zid)
        return jsonify(ok=True)
    if ne == "dene":
        son = ENGEL.bak(zid)
        if not son:
            return jsonify(error="Bu bölgede engel ayarı yok"), 404
        if son["hata"]:
            return jsonify(error=son["hata"]), 502
        return jsonify(ne=son["ne"], ad=son["ad"], kutu=son["kutu"], ilk=son.get("ilk"), gunduz=son.get("gunduz"), olcu=son.get("olcu"))
    if ne in ("bos", "atla", "ogren"):
        kare = (ENGEL.son.get(zid) or {}).get("kare")
        if ne in ("bos", "ogren") and kare:
            try:
                ENGEL.ogren(zid, kare)
            except Exception as e:  # noqa: BLE001
                print("engel ogren:", e)
        if ne != "ogren":
            with _sula_lock:
                if zid in _sula["dur"]:            # yarida duran sulama: devam et ya da kalani birak
                    if ne == "bos":
                        _sula["dur"][zid]["yine"] = 1
                    else:
                        _sula["dur"].pop(zid)
                    _sula_yaz()
                for iz in _sprog["iz"].values():
                    z = iz["z"].get(zid)
                    if z and z.get("engel") and not z.get("tamam") and not z["n"]:
                        z.update({"yine": 1, "sonraki": 0} if ne == "bos" else {"tamam": 1, "atla": 1})
                _sprog_yaz()
        return jsonify(ok=True)
    return jsonify(error="?"), 400


# Mert 2027-01-01: "bahcivan sararan yer gorurse mudure soylesin, mudur sulama suresini uzatir belki". Sinirlar laptopta: yalniz haziran-eylul,
# bahcivan o bolgeyi son 2 gunde yazdiysa, 3 gunde bir en cok 10 dk, toplam programin yarisini ve 30 dk'yi gecemez. Yeni program / vana acamaz.
def _sprog_ek(p, zid, now=None):
    """Mudurun bu bolgeye ekledigi dakika (yetki kapaliysa ya da yaz degilse 0)."""
    e = (p.get("ek") or {}).get(zid)
    return e["dk"] if e and ayar("mudur_sulama") and 6 <= simdi_tr().month <= 9 else 0


@app.route("/api/rapor/sulama-sure", methods=["POST"])
def api_rapor_sulama_sure():
    """Mudur: {prog, bolge, dk: toplam ek dakika (0 = geri al), neden}"""
    if not _rapor_yetki():
        return jsonify(error="Anahtar geçersiz"), 403
    b, now = request.get_json(silent=True) or {}, time.time()
    dk, zid = b.get("dk"), str(b.get("bolge") or "")
    if not ayar("mudur_sulama"):
        return jsonify(error="Mert bu yetkiyi kapatmış"), 409
    if not isinstance(dk, int) or isinstance(dk, bool) or dk < 0:
        return jsonify(error="dk tam sayı olmalı"), 400
    with _sula_lock:
        p = next((x for x in _sprog_oku() if x["id"] == b.get("prog") and zid in x["bolge"]), None)
        if not p:
            return jsonify(error="Program ya da bölge bulunamadı"), 404
        eski = (p.get("ek") or {}).get(zid) or {"dk": 0, "t": 0}
        if dk > eski["dk"]:
            x, y = (int(p[k][:2]) * 60 + int(p[k][3:]) for k in ("bas", "bit"))
            sure = (y - x) % 1440
            tavan = min(30, sure // 2, SPROG_EN_COK - sure)
            gordu = any(m.get("sararan") == zid for y in AJAN_YAZI.yazilar("bahce")[:5] if now - y["t"] < 48 * 3600 for m in y["maddeler"])
            hata = "Sadece haziran-eylül" if not 6 <= simdi_tr().month <= 9 else "Program kapalı" if not p.get("acik") \
                else "Bahçıvan son 2 günde bu bölgede sararma yazmadı" if not gordu else "Mert uzatmayı geri aldı, 14 gün bekle" if now - (p.get("ekyok") or {}).get(zid, 0) < 14 * 86400 \
                else "Son uzatmadan 3 gün geçmedi" if now - eski["t"] < 3 * 86400 - 3600 else "Bir seferde en çok 10 dakika" if dk - eski["dk"] > 10 else f"Toplam ek en çok {tavan} dakika" if dk > tavan else ""
            if hata:
                return jsonify(error=hata, tavan=tavan, simdiki=eski["dk"]), 409
        p.setdefault("ek", {})
        if dk:
            p["ek"][zid] = {"dk": dk, "t": int(now) if dk > eski["dk"] else eski["t"], "neden": str(b.get("neden") or "")[:120]}
        else:
            p["ek"].pop(zid, None)
        _sprog_yaz()
    if dk != eski["dk"]:
        ad = next((z.get("name") for z in (_load_json(SULAMA_PATH) or {}).get("zones") or [] if str(z.get("id")) == zid), None) or "Bölge"
        bildirim(f"{ad} sulaması {dk - eski['dk']} dk uzadı" if dk > eski["dk"] else f"{ad} sulaması kısaldı", (str(b.get("neden") or "").strip()[:140] + f" {p['bas']} programı artık {dk} dk fazla sular. Geri almak için dokun.").strip()
                 if dk else f"{p['bas']} programı yine eski süresinde.", "mudur-sulama", sayfa="sul")
    return jsonify(ok=True, dk=dk)


def _sprog_kontrol():
    now = time.time()
    with _sula_lock:
        if not _sprog_oku() or not ayar("sulama_program"):
            return
        for p in _sprog["liste"]:
            ar = _sprog_simdi(p, now)
            if not ar:
                continue
            iz = _sprog["iz"].get(p["id"])
            if not iz or iz["b"] != ar[0]:
                iz = _sprog["iz"][p["id"]] = {"b": ar[0], "z": {}}
            for zid in p["bolge"]:
                z = iz["z"].setdefault(zid, {"n": 0, "t": 0})
                if z.get("tamam") or now - z["t"] < (45 if z["n"] < 4 else 300):
                    continue
                bit = z.get("bit") or ar[1]
                if not z["n"]:
                    if not z.get("engel") and ar[1] - now < 45:
                        continue
                    bit = _sprog_engel(p, zid, z, ar, now)      # calisma engeli: kameraya bak
                    if not bit:
                        continue
                    bit += _sprog_ek(p, zid) * 60
                    z["bit"] = bit
                elif bit - now < 45:
                    continue
                b = _sula_bolge(zid)
                hata = "vana bulunamadı" if not b or not b[2] else "vana çevrim dışı" if b[1].get("online") is False else ""
                if not hata and z["n"] and b[3]:      # komuttan sonra acik goruldu
                    z["tamam"] = 1
                    _sprog_yaz()
                    continue
                z["n"], z["t"] = z["n"] + 1, int(now)
                if not hata:
                    k = _sula["acik"].get(zid)
                    if not k or k["bit"] < bit:       # elle daha uzun sure verilmisse o kalir
                        _sula["acik"][zid] = {"did": b[1]["id"], "code": b[2], "ad": b[0], "bas": int(now), "bit": int(bit), "kapat": 0, "deneme": 0, "haber": False, "prog": p["id"]}
                    _sula_yaz()                       # once kapanis yazilir, sonra su acilir
                    try:
                        send_command(b[1]["id"], b[2], True)
                    except Exception as e:  # noqa: BLE001
                        hata = str(e)[:80]
                _sprog_yaz()
                if z["n"] == 4 and ayar("sulama_acilmadi"):
                    bildirim(f"{b[0] if b else 'Sulama bölgesi'} açılamadı", f"{p['bas']} - {p['bit']} programı: {hata or 'vana cevap vermiyor'}. Aralık bitene kadar denerim.", "sulama-ac", sayfa="sul")


@app.route("/api/telefon/sulama-program", methods=["GET", "POST"])
@login_required
def api_telefon_sulama_program():
    now = time.time()
    # Ev muslugu eve su verir, programa girmez
    bolge = [{"id": str(z.get("id")), "ad": z.get("name") or "Bölge"} for z in (_load_json(SULAMA_PATH) or {}).get("zones") or []
             if z.get("device_id") and "muslu" not in _tr_ascii(z.get("name") or "")]
    if request.method == "POST":
        v = request.get_json(silent=True) or {}
        with _sula_lock:
            lst = _sprog_oku()
            p = next((x for x in lst if x["id"] == v.get("id")), None)
            if v.get("ne") == "kaydet":
                sec = [x["id"] for x in bolge if x["id"] in [str(y) for y in v.get("bolge") or []]]
                gun = sorted({g for g in v.get("gun") or [] if isinstance(g, int) and 0 <= g <= 6})
                bas, bit = str(v.get("bas") or ""), str(v.get("bit") or "")
                if not sec or not gun:
                    return jsonify(error="En az bir bölge seç" if not sec else "En az bir gün seç"), 400
                if not all(re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", x) for x in (bas, bit)) or bas == bit:
                    return jsonify(error="Başlangıç ve bitiş saatini yaz"), 400
                b, e = (int(x[:2]) * 60 + int(x[3:]) for x in (bas, bit))
                if (e - b) % 1440 > SPROG_EN_COK:
                    return jsonify(error="Aralık en fazla 6 saat olabilir"), 400
                if v.get("id") and not p:
                    return jsonify(error="Program bulunamadı"), 404
                if not p:
                    if len(lst) >= 30:
                        return jsonify(error="En fazla 30 program"), 400
                    p = {"id": os.urandom(4).hex(), "acik": True}
                    lst.append(p)
                _sprog_birak(p["id"])
                p.update(bolge=sec, gun=gun, bas=bas, bit=bit, gec=int(now))
                p.pop("ek", None)          # Mert sureyi kendi yazdi: mudurun eki biter
            elif p and v.get("ne") == "ek_sil":
                if (p.get("ek") or {}).pop(str(v.get("bolge")), None):
                    p.setdefault("ekyok", {})[str(v.get("bolge"))] = int(now)
            elif p and v.get("ne") == "sil":
                _sprog_birak(p["id"])
                lst.remove(p)
            elif p and v.get("ne") == "ac":
                _sprog_birak(p["id"])
                p.update(acik=bool(v.get("acik")), gec=int(now))
            else:
                return jsonify(error="Program bulunamadı"), 404
            _sprog_yaz()
    with _sula_lock:
        out = [dict(p, ek={z: _sprog_ek(p, z) for z in p["bolge"] if _sprog_ek(p, z)}, sonraki=_sprog_sonraki(p, now), suan=[z for z in p["bolge"] if (_sula["acik"].get(z) or {}).get("prog") == p["id"] and _sula["acik"][z]["bit"] > now])
               for p in sorted(_sprog_oku(), key=lambda p: (p["bas"], p["gun"]))]
        bekle = [{"bolge": zid, "prog": p["id"], "ad": z.get("ad"), "son": z.get("son"), "kutu": (ENGEL.son.get(zid) or {}).get("kutu")} for p in _sprog["liste"] if p.get("acik")
                 for zid, z in (_sprog["iz"].get(p["id"]) or {"z": {}})["z"].items() if z.get("engel") and not z.get("tamam") and not z["n"]]
        bekle += [{"bolge": zid, "prog": x["prog"], "ad": "insan", "son": x["son"], "kalan": max(1, round(x["kalan"] / 60)), "kutu": (ENGEL.son.get(zid) or {}).get("kutu")} for zid, x in _sula["dur"].items()]
    return jsonify(liste=out, bolge=bolge, acik=ayar("sulama_program"), simdi=now, bekle=bekle, engel=ENGEL.hepsi(), engel_acik=ayar("sulama_engel"),
                   kamera=[{"id": c, "ad": a} for c, a in _engel_kameralar()])


# --- Mudurun su bekcisi (Mert 2026-12-30), kurallar su_bekci.py'de. Yetkisi: hidroforun fisini kapatmak; Mert istedigi an geri alir.
def _su_cihaz(ne, devs):
    if ne == "hidrofor":
        p = _koy_pump([d for d in devs if "well" not in d])       # kuyu pompasi hidrofor sanilmasin
        return p if p and "tank" not in p else None
    return next((d for d in sorted(devs, key=lambda d: d.get("online") is False) if "well" in d), None)


def _su_tus(d):
    """(kod, acik mi)"""
    g = (d.get("gangs") or [None])[0]
    return (g["code"], bool(g["on"])) if g else (d.get("switch_code"), bool(d.get("on")))


def _su_kapat(ne):
    d = _su_cihaz(ne, get_devices())
    if d and _su_tus(d)[0]:
        send_command(d["id"], _su_tus(d)[0], False)


SU_BEKCI = SuBekci(os.path.join(DATA_DIR, "su_bekci.json"), lambda b, m: bildirim(b, m, "su-bekci", sayfa="mudur"), _su_kapat)
SU_VANA = re.compile(r"sula|vana|valf|valve|rotor|musluk")
_su_iz = {"goz": False, "t": 0}


def _su_biri(devs, now):
    """(koyde son insan izi, goren var mi). Kaynak: koy hareket / kapi sensorleri, kameralardaki insan, garaj, koy ve anne ekranindan basilan tuslar.
    "Evim disi" acilan cihazlar sayilmaz: Tuya'nin kendi zamanlayicisi da olabilir."""
    koy = [d for d in devs if (d.get("site") == "Köy" or is_koy(d["name"])) and d.get("category") != "sp"]
    sens = [d for d in koy if "motion" in d or d.get("category") == "pir" or "insan" in lower_tr(d["name"])]
    t = [_last_motion.get(d["id"], 0) for d in sens] + [now for d in sens if d.get("motion_now")]
    t += [now for d in koy if d.get("door_open") and "tank" not in d and not d.get("garage")]
    kam = {a: IZCI.surekli_durum.get(a) or {} for _, a, salon in _tanima_kameralar() if not salon and izinli_kamera(a) and not _guvercin_kam(a)}
    t += [x["t"] for x in kam.values() if "person" in (x.get("gordu") or [])]
    for o in ((_load_json(TANIMA_OLAY_PATH) or {}).get("olaylar") or [])[-80:]:
        if "person" in o["s"] and izinli_kamera(o["ad"]) and not _guvercin_kam(o["ad"]):   # guvercin denemede: kusu insan sanarsa su bekcisi durmasin
            t.append(o.get("son", o["t"]))
    t += [x[0] for x in GKAPI.olaylar[-5:] if "geçti" not in x[1]]
    t += [x[0] for x in _kim_oku()[-60:] if x[3] in ("Köy ekranı", "Annemlerin uygulaması")]
    goren = sum(now - (x.get("t") or 0) < 600 for x in kam.values())
    return max([x for x in t if x <= now + 5] or [0]), goren >= 2 and not _cache.get("error")


def _su_adim():
    if DEMO and not CONFIG.get("su_bekci_dene"):
        return
    now, devs = time.time(), get_devices()
    p = _su_cihaz("hidrofor", devs) or {}
    acik, belirsiz = [], []
    zid = {z.get("device_id") for z in (_load_json(SULAMA_PATH) or {}).get("zones") or []}
    for d in devs:
        ad = _tr_ascii(d["name"])
        if d["id"] == p.get("id") or d.get("pump") or d.get("well") or d.get("tank") or d.get("category") == "sp" or not (d.get("switch_code") or d.get("gangs")) \
                or not (d["id"] in zid or SU_VANA.search(ad)):
            continue
        if d.get("online") is False:
            belirsiz.append(d["name"].strip())
        elif any(g.get("on") for g in d["gangs"]) if d.get("gangs") else d.get("on"):
            acik.append(d["name"].strip())
    depo = next((d["tank"].get("full") for d in devs if "tank" in d and "pump" not in d and d.get("online") is not False), None)
    biri, goz = _su_biri(devs, now)
    kuyu = _su_cihaz("kuyu", devs)
    o = {"sulama": acik, "belirsiz": belirsiz, "biri": biri, "goz": goz, "dolu": depo,
         "hava": (_weather["data"] or {}).get("temp") if now - _weather["time"] < 2700 else None,
         "yetki": {"hidrofor": ayar("su_bekci"), "kuyu": ayar("kuyu_bekci"), "don": ayar("don_bekci"), "sulama": ayar("mudur_sulama")}}
    for h, d, alan in (("hidrofor", p, "pump"), ("kuyu", kuyu, "well")):
        ac = bool(d and d.get("online") is not False)
        o[h] = {"acik": ac and _su_tus(d)[1], "calisiyor": d[alan].get("running") if ac else None}
        _su_iz[h] = {"online": ac, "fis": o[h]["acik"]}
    _su_iz.update(biri=biri, goz=goz)
    SU_BEKCI.adim(now, o)


def _su_loop():
    while True:
        try:
            _su_adim()
        except Exception as e:  # noqa: BLE001
            print("su bekcisi:", str(e)[:200])
        time.sleep(4)


@app.route("/api/telefon/su-bekci", methods=["POST"])
@login_required
def api_telefon_su_bekci():
    """{ne: hidrofor | kuyu, is: yetki, on} yetkiyi ver / al; {is: kalsin} uyari varken kapatma; {is: ac} mudurun kapattigini geri ac."""
    b = request.get_json(silent=True) or {}
    ne, now = b.get("ne"), time.time()
    if ne not in ("hidrofor", "kuyu") and not (ne in ("don", "sulama", "kamera") and b.get("is") == "yetki") and not (ne == "kamera" and b.get("is") == "geri"):
        return jsonify(error="?"), 400
    if b.get("is") == "yetki":
        kayit = _load_json(_ayar_path()) or {}
        kayit[{"hidrofor": "su_bekci", "kuyu": "kuyu_bekci", "don": "don_bekci", "sulama": "mudur_sulama", "kamera": "mudur_kamera"}[ne]] = bool(b.get("on"))
        os.makedirs(DATA_DIR, exist_ok=True)
        _save_json(_ayar_path(), kayit)
        if not b.get("on"):
            for h in ("hidrofor", "kuyu") if ne == "don" else () if ne in ("sulama", "kamera") else (ne,):
                SU_BEKCI.iptal(h, ne == "don")
    elif b.get("is") == "geri":
        if not DUZELT.geri_al(str(b.get("id") or "")):
            return jsonify(error="Bu düzeltme zaten yok."), 409
    elif b.get("is") == "kalsin":
        SU_BEKCI.kalsin(ne, now)
    elif b.get("is") == "ac":
        if not SU_BEKCI.oku()["kesildi"].get(ne):
            return jsonify(error="Bunu müdür kapatmamış."), 409
        d = _su_cihaz(ne, get_devices())
        if not d or d.get("online") is False or not _su_tus(d)[0]:
            return jsonify(error="Cihaz cevap vermiyor."), 409
        send_command(d["id"], _su_tus(d)[0], True)
        SU_BEKCI.kalsin(ne, now, True)
    else:
        return jsonify(error="?"), 400
    return jsonify(ok=True, su=_su_durum())


def _su_durum():
    return dict(SU_BEKCI.durum(time.time()), biri=_su_iz.get("biri") or None, goz=_su_iz["goz"], cihaz={h: _su_iz.get(h) for h in ("hidrofor", "kuyu")},
                yetki={"hidrofor": ayar("su_bekci"), "kuyu": ayar("kuyu_bekci"), "don": ayar("don_bekci"), "sulama": ayar("mudur_sulama"), "kamera": ayar("mudur_kamera")}, duzeltme=DUZELT.liste())


# --- Arabam: arabadaki Samsung SmartTag (Mert 2026-12-31), smarttag.py -----------------------------------------
def _araba_bildir(tur, baslik, metin, t=None):
    if ayar({"koy": "araba_koy", "ev": "araba_ev", "fav": "araba_yer", "hareket": "araba_hareket"}.get(tur, "araba_kopuk")):
        saat = datetime.datetime.fromtimestamp(t, simdi_tr().tzinfo).strftime("%H:%M") if t else ""
        bildirim(baslik, metin.replace("{saat}", saat), "araba-" + tur, sayfa="araba")


ARABA = SmartTag(os.path.join(DATA_DIR, "smarttag.json"), _araba_bildir)


from samsung_bul import Bul  # noqa: E402
KONUM = Bul(os.path.join(DATA_DIR, "samsung_bul.json"))      # Mert 2027-01-01: "solda yeni menu acalim, telefonu falan gorursek hepsini, Konum diye"
ARABA.izin = KONUM.izin_al
from araba_yol import ArabaYol  # noqa: E402
ARABA_YOL = ArabaYol(os.path.join(DATA_DIR, "araba_yol.jsonl"), os.path.join(DATA_DIR, "araba_yakit.json"), os.path.join(HERE, "tr_yerler.csv"), ARABA.yer_adi)
ARABA.yol_ekle = ARABA_YOL.ekle      # Mert 2027-01-01: "nereleri gezmis, kac km gitmis, yakit ucreti"


@app.route("/api/telefon/araba-yol", methods=["GET", "POST"])
@login_required
def api_telefon_araba_yol():
    """Guzergah + km + yakit. ?g=bugun|dun|hafta|ay. POST {yakit, tuketim, fiyat (bos: siteden)}"""
    if request.method == "POST":
        h = ARABA_YOL.ayar_yaz(request.get_json(silent=True) or {})
        if h:
            return jsonify(error=h), 400
    s = simdi_tr().replace(hour=0, minute=0, second=0, microsecond=0)
    g, b, son = request.args.get("g"), s, None
    if g == "dun":
        b, son = s - datetime.timedelta(days=1), s.timestamp()
    elif g == "hafta":
        b = s - datetime.timedelta(days=6)
    elif g == "ay":
        b = s.replace(day=1)
    return jsonify(ARABA_YOL.ozet(b.timestamp(), son))


@app.route("/api/rapor/konum-tani")
def api_rapor_konum_tani():
    """Telefon / saat neden gorunmuyor? Ad, kimlik ve konum yok. ?tazele=1: listeyi yeniden okur."""
    if not _rapor_yetki():
        return jsonify(error="Anahtar geçersiz"), 403
    if request.args.get("tazele"):
        KONUM.liste_t = 0
        threading.Thread(target=KONUM.tazele, daemon=True).start()
    return jsonify(dict(KONUM.tani(), koyde=mert_koyde(), koy_belli="koy" in (ARABA.d.get("yerler") or {}), etiket_yas_dk=ARABA.d.get("son") and round((time.time() - ARABA.d["son"]["t"]) / 60), yakit={k: ARABA_YOL.a.get(k) for k in ("fiyat", "fiyat_t", "fiyat_hata")}, nokta=len(ARABA_YOL.n)))


@app.route("/api/telefon/konum", methods=["GET", "POST"])
@login_required
def api_telefon_konum():
    """{is: ac} sayfa acildi, yerleri tazele; {is: sor, id}; {is: gizle, id, on}; {is: cikis} Samsung iznini sil."""
    b = request.get_json(silent=True) or {} if request.method == "POST" else {}
    ne = b.get("is")
    try:
        if ne == "ac" or ne == "sor":
            if not DEMO or CONFIG.get("konum_dene"):
                threading.Thread(target=KONUM.tazele, args=(str(b.get("id") or "") or None if ne == "sor" else None,), daemon=True).start()
                time.sleep(.3)
        elif ne == "gizle":
            KONUM.gizle(b.get("id"), b.get("on"))
        elif ne == "cikis":
            KONUM.cikis()
        elif ne:
            return jsonify(error="?"), 400
    except ArabaHata as e:
        return jsonify(error=str(e)), 409
    d = KONUM.durum()
    for c in d["cihazlar"]:
        c["yer"] = c["son"] and ARABA.yer_adi(c["son"])
    return jsonify(dict(d, simdi=time.time()))


KOYDE_M, KOYDE_ETIKET, KOYDE_TELEFON = 500, 6 * 3600, 20 * 60   # metre; etiketin ve telefonun konumu en cok bu kadar eski olabilir


def mert_koyde(now=None):
    """True / False / None (bilinmiyor). Mert 2027-01-01: "Samsung tag'tan bakiyorsun ya, ben koydeysem insan goruldu bildirimi gelmesin".
    Telefonun taze konumu varsa o gecerli (araba koyde kalip kendisi gitmis olabilir), yoksa arabadaki etiket."""
    from smarttag import uzaklik
    now = now or time.time()
    with ARABA.kilit:
        Y = [y for a, y in (ARABA.d.get("yerler") or {}).items() if a == "koy"] + [f for f in ARABA.d.get("favori") or [] if "koy" in _tr_ascii(f.get("ad") or "")]
        son, bagli = dict(ARABA.d.get("son") or {}), ARABA.bagli()
    if not Y:
        return None

    def orada(k):
        return min(uzaklik(k["lat"], k["lon"], y["lat"], y["lon"]) for y in Y) <= KOYDE_M
    T = [c["son"] for c in KONUM.durum()["cihazlar"] if c["tur"] == "telefon" and not c["gizli"] and c["son"] and now - c["son"]["t"] < KOYDE_TELEFON and (c["son"].get("hassas") or 0) <= 500]
    if T:
        return any(orada(k) for k in T)
    if not bagli or not son or now - son["t"] > KOYDE_ETIKET:
        return None
    return orada(son)


def _koyde_sus():
    """Insan bildirimi susturulsun mu. Bilinmiyorsa ya da hata olursa susturma: bildirim gelsin."""
    try:
        return ayar("koyde_sus") and mert_koyde() is True
    except Exception as e:  # noqa: BLE001
        print("koyde mi:", type(e).__name__)
        return False


def _araba_loop():
    time.sleep(40)
    while True:
        try:
            ARABA.bak()
            if ARABA.bagli():
                ARABA_YOL.fiyat_bak()
        except Exception as e:  # noqa: BLE001
            print("arabam:", type(e).__name__)      # adreslerde anahtar olabilir: hata yazisi basilmaz
        time.sleep(120 if ARABA.d.get("yer") is None or ARABA.d.get("durak") or ayar("araba_hareket") else 240)     # yoldayken 2, dururken 4 dakikada bir


@app.route("/api/telefon/araba", methods=["GET", "POST"])
@login_required
def api_telefon_araba():
    b = (request.get_json(silent=True) or {}) if request.method == "POST" else {}
    ne, ek = b.get("is"), {}
    try:
        if ne == "giris":
            ek["adres"] = ARABA.giris_adresi()
        elif ne == "bitir":
            ARABA.giris_bitir(str(b.get("adres") or "")[:20000])
            ARABA.bak()
        elif ne == "bak":
            if time.time() - (ARABA.d.get("bakis") or 0) > 20:
                ARABA.bak()
        elif ne == "yer":
            ARABA.yer_koy(b.get("yer"))
        elif ne == "favori":
            ARABA.favori_ekle(b.get("ad"), b.get("lat"), b.get("lon"))
        elif ne in ("favsil", "favbil"):
            ARABA.favori_degis(b.get("id"), sil=ne == "favsil", on=b.get("on"))
        elif ne == "etiket":
            ARABA.etiket_sec(b.get("id"))
            ARABA.bak()
        elif ne == "cikis":
            ARABA.cikis()
        elif ne == "bildirim" and b.get("ne") in ("koy", "ev", "hareket"):
            kayit = _load_json(_ayar_path()) or {}
            kayit["araba_" + b["ne"]] = bool(b.get("on"))
            os.makedirs(DATA_DIR, exist_ok=True)
            _save_json(_ayar_path(), kayit)
        elif request.method == "POST":
            return jsonify(error="?"), 400
    except ArabaHata as e:
        return jsonify(error=str(e)), 409
    return jsonify(dict(ARABA.durum(), bildirim={"koy": ayar("araba_koy"), "ev": ayar("araba_ev"), "hareket": ayar("araba_hareket")}, simdi=time.time(), **ek))


# --- Isi pompasi okuyucusu (ESP32 + Optolink, Mert 2026-12-31), isi_pompasi.py -----------------------------------
def _isi_adres():
    h = _tailscale_adres()[0]
    if not h:
        raise RuntimeError("Tailscale adresi okunamadı")
    return "https://" + h


ISI = IsiPompasi(os.path.join(DATA_DIR, "isi_pompasi.json"), _isi_adres,
                 lambda b, m: PUSH.gonder(b, m, url="/isi-pompasi", etiket="isi-pompasi"))


@app.route("/isi-pompasi")
@login_required
def isi_pompasi_sayfa():
    return render_template("isi.html")


@app.route("/api/telefon/isi-pompasi", methods=["GET", "POST"])
@login_required
def api_telefon_isi():
    if request.method == "GET":
        return jsonify(ISI.durum())
    b = request.get_json(silent=True) or {}
    try:
        if b.get("is") == "test":
            s = ISI.usb_is("TEST", 60)
            iyi, yazi = isi_yorum(s) or (False, "Kart testi yapamadı")
        elif b.get("is") == "wifi":
            ad, sifre = str(b.get("ad") or "").strip(), str(b.get("sifre") or "")
            if not ad or len(ad.encode()) > 32 or len(sifre) > 63 or re.search(r"[\t\r\n]", ad + sifre):
                return jsonify(error="Wi-Fi adı ya da şifresi uygun değil"), 400
            iyi = ISI.usb_is(f"WIFI\t{ad}\t{sifre}", 40) == "OK"
            yazi = "Karta yazıldı" if iyi else "Yazılamadı"
        else:
            return jsonify(error="?"), 400
    except (RuntimeError, OSError) as e:
        return jsonify(error=str(e) if isinstance(e, RuntimeError) else "Kartla konuşulamadı"), 409
    return jsonify(iyi=iyi, yazi=yazi, durum=ISI.durum())


# Mert 2027-01-02 01:43: kart sunucunun yaninda degil, is laptopu var. Sayfa oradan (Chrome, Web Serial) yukler; giris istemez, cunku
# icinde gizli bir sey yok (program zaten acik depoda). Kartin anahtari ancak telefondan alinan tek kullanimlik kodla verilir.
@app.route("/kart-yukle")
def kart_yukle_sayfa():
    return render_template("kart.html", dosyalar=ISI.dosyalar())


@app.route("/kart-yukle/dosya")
def kart_yukle_dosya():
    ad = request.args.get("ad", "")
    if ad not in [d["ad"] for d in ISI.dosyalar()]:
        return "?", 404
    return send_file(os.path.join(isi_pompasi.HAZIR, ad), mimetype="application/octet-stream", max_age=0)


# Mert 2027-01-02: koy telefonu kapanip acilinca Tailscale ve Termux'u kendisi acan ana ekran uygulamasi (android/baslatici). Icinde gizli bilgi yok.
@app.route("/baslatici")
def baslatici_indir():
    return send_file(os.path.join(HERE, "static", "evim-baslatici.apk"), mimetype="application/vnd.android.package-archive",
                     as_attachment=True, download_name="evim-baslatici.apk", max_age=0)


@app.route("/api/telefon/isi-kod", methods=["POST"])
@login_required
def api_telefon_isi_kod():
    return jsonify(kod=ISI.kod_ver(), dk=10)


@app.route("/api/kart-yukle/kod", methods=["POST"])
def api_kart_yukle_kod():
    b, adres = request.get_json(silent=True), _isi_adres() + "/api/isi-pompasi"
    if not ISI.kod_dene(str(b.get("kod") or "") if isinstance(b, dict) else ""):
        return jsonify(error="Kod yanlış ya da süresi dolmuş. Telefondan yeni kod al."), 403
    return jsonify(adres=adres, anahtar=ISI.anahtar())


@app.route("/api/isi-pompasi", methods=["POST"])
def api_isi_kart():
    """Koydeki kart buraya yazar; cevap = siradaki okuma listesi. Kartin kendi anahtari var (veri/isi_pompasi.json)."""
    if not ISI.yetki(request.headers.get("X-Isi-Anahtar")):
        return "?", 403
    return app.response_class(ISI.gelen(request.get_data(as_text=True)), mimetype="text/plain")


@app.route("/api/isi-pompasi/program")
def api_isi_program():
    if not ISI.yetki(request.headers.get("X-Isi-Anahtar")):
        return "?", 403
    return app.response_class(ISI.program(), mimetype="application/octet-stream")


@app.route("/api/rapor/isi", methods=["GET", "POST"])
def api_rapor_isi():
    """Claude'un baktigi uc: ham sayilar; POST {oku: [[adres, bayt]], sure} okuma listesi, {is: yukle | test}. Pompaya yazamaz."""
    if not _rapor_yetki():
        return jsonify(error="Anahtar geçersiz"), 403
    b = (request.get_json(silent=True) or {}) if request.method == "POST" else {}
    try:
        if b.get("oku"):
            ISI.liste_koy(b["oku"], b.get("sure"))
    except (ValueError, TypeError):
        return jsonify(error="liste"), 400
    if b.get("is") == "yukle":
        ISI.yukle_iste = True
    elif b.get("is") == "test":
        ISI.test_iste = True
    return jsonify(dict(ISI.durum(), oku=ISI.d["oku"], sure=ISI.d.get("sure", 60), usb_liste=ISI.usb_liste(), veri=ISI.d.get("veri") or {}, hata=ISI.d.get("hata") or {}))


def _sula_loop():
    k = _load_json(SULA_PATH) or {}
    with _sula_lock:
        for alan in ("acik", "dk", "dur"):
            for z, v in (k.get(alan) or {}).items():
                _sula[alan].setdefault(z, v)
    while True:
        try:
            _sprog_kontrol()      # once: ucu uca iki aralikta su kapanip acilmasin
        except Exception as e:  # noqa: BLE001
            print("sulama programi:", e)
        try:
            _sizle_kontrol()
        except Exception as e:  # noqa: BLE001
            print("sulama izleme:", e)
        try:
            _sula_kontrol()
        except Exception:  # noqa: BLE001
            pass
        time.sleep(3)


@app.route("/api/telefon/koy-akim")
@login_required
def api_telefon_koy_akim():
    """Mert 2026-12-17: koy klimasi acildi mi? Koy enerji analizorunun anlik akimi (A) ve gucu (W)."""
    # index.html energyLabel ile ayni: adinda evim/burgaz/"ev" yoksa ve koy ya da "enerji analiz" geciyorsa koy analizoru
    d = koy_analizor()
    # Mert 2026-12-17: koy ev sicakligi de (Iklimlendirme'de secilen sensor; yoksa adinda koy + ev/salon gecen, kanarya haric)
    t = None
    try:
        devs = get_devices()
        st = klima_settings()
        temps = [x for x in devs if isinstance(x.get("temp"), (int, float)) and "kanarya" not in _tr_ascii(x["name"])]
        t = next((x for x in temps if x["id"] == st.get("sensor")), None) \
            or next((x for x in temps if is_koy(x["name"]) and any(w in re.split(r"[^a-z0-9]+", _tr_ascii(x["name"])) for w in ("ev", "salon", "ic"))), None) \
            or klima_sensor_temp(st, temps)
    except Exception:  # noqa: BLE001
        pass
    sic = {"sicaklik": t.get("temp"), "nem": t.get("humidity"), "sensor": t["name"]} if t else {}
    try:
        kst = klima_settings()
        sic["klima"] = {"on": bool(kst.get("ac_on")), "mode": kst.get("mode") or "heat"}
    except Exception:  # noqa: BLE001
        pass
    if not d:
        return jsonify(error="Köy analizörü bulunamadı", **sic)
    return jsonify(akim=d.get("current"), guc=d.get("power"), online=d.get("online"), ad=d["name"], gecmis=_akim_gecmis(d), **sic)


@app.route("/api/telefon/fatura")
@login_required
def api_telefon_fatura():
    """Mert 2026-12-17: telefonda kosede Burgaz evin bu donem faturasi (son sayac okumasindan beri), sadece TL."""
    d = burgaz_analizor()
    b = (d or {}).get("bill") or {}
    return jsonify(tl=b.get("tl"), start=b.get("start"), end=b.get("end"), kwh=b.get("kwh"), est_tl=b.get("est_tl"),
                   gaz=(GAZ.durum().get("okuma") or {}).get("tl"))   # Mert 2026-12-27: yaninda dogalgaz (son sayac fotografina kadar)


# ---- Fonlar (Mert 2026-12-19): telefon sayfasinda yatirim fonlari bolumu + grafik ----
# Hangi fondan kac pay oldugu SADECE laptopta veri/fonlar.json'da durur (depo herkese acik, GitHub'a girmez).
# Fiyatlar TEFAS'in yeni API'sinden (tefas.gov.tr/api/funds/fonGnlBlgSiraliGetir) gunluk; gecmis 1 yil, her saat basi en fazla bir kez tazelenir.
FON_PATH = os.path.join(HERE, "veri", "fonlar.json")
_fon_lock = threading.Lock()
_fon_durum = {"son": 0, "hata": None, "calisiyor": False}
TEFAS = "https://www.tefas.gov.tr"
_TEFAS_UA = "Mozilla/5.0 (Linux; Android 13) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36"


def fon_yukle():
    d = _load_json(FON_PATH) or {}
    d.setdefault("fonlar", [])     # [{"kod": "ABC", "adet": 1000, "maliyet": 1500.0}]
    d.setdefault("fiyat", {})      # {"ABC": {"2026-12-19": 1.234567, ...}}
    d.setdefault("ad", {})         # {"ABC": "Fonun tam adi"}
    return d


def fon_kaydet(d):
    os.makedirs(os.path.dirname(FON_PATH), exist_ok=True)
    _save_json(FON_PATH, d)


def _sayi(x):
    """'1.000' / '1.500,50' / '0,123456' / 1500.5 -> float (Turk yazimi da olur)."""
    if isinstance(x, (int, float)):
        return float(x)
    s = str(x or "").strip().replace("TL", "").replace(" ", "")
    if not s:
        return None
    if "," in s:
        s = s.replace(".", "").replace(",", ".")
    elif s.count(".") > 1 or re.fullmatch(r"\d{1,3}(\.\d{3})+", s):
        s = s.replace(".", "")
    try:
        return float(s)
    except ValueError:
        return None


def _tr_baslik(t):
    """'AK PORTFÖY YENİ TEKNOLOJİLER' -> 'Ak Portföy Yeni Teknolojiler' (Turkce i/ı dogru)."""
    alt = lambda w: w.replace("I", "ı").replace("İ", "i").lower()
    ust = lambda c: {"i": "İ", "ı": "I"}.get(c, c.upper())
    kisa = {"BIST", "TL", "ABD", "USD", "EUR", "BYF", "KFS", "AB", "ESG", "S&P"}
    def kel(w):
        if not w or w.strip("()-,.") in kisa:
            return w
        a = alt(w); i = next((k for k, c in enumerate(a) if c.isalpha()), 0)
        return a[:i] + ust(a[i:i + 1]) + a[i + 1:]
    return " ".join(kel(w) for w in str(t).split(" "))


def _tefas_oturum():
    s = requests.Session()
    s.headers.update({"User-Agent": _TEFAS_UA, "Accept": "*/*", "Accept-Language": "tr-TR,tr;q=0.9",
                      "Origin": TEFAS, "Referer": TEFAS + "/tr/fon-verileri"})
    return s


def _tefas_gecmis(s, kod, bas, bit):
    """TEFAS'in yeni API'si (2026, eski /api/DB/... kapandi): [(YYYY-MM-DD, fiyat, unvan)]. Bir istekte en fazla ~1 ay."""
    body = {"fonTipi": "YAT", "fonKodu": kod, "aramaMetni": None, "fonTurKod": None, "fonGrubu": None, "sfonTurKod": None,
            "fonTurAciklama": None, "kurucuKod": None, "basTarih": bas.strftime("%Y%m%d"), "bitTarih": bit.strftime("%Y%m%d"),
            "basSira": 1, "bitSira": 100000, "dil": "TR", "sFonTurKod": "", "fonKod": "", "fonGrup": "", "fonUnvanTip": ""}
    for deneme in range(3):
        r = s.post(TEFAS + "/api/funds/fonGnlBlgSiraliGetir", json=body, timeout=30)
        if r.status_code == 429:
            time.sleep(5 * (deneme + 1))
            continue
        r.raise_for_status()
        break
    j = r.json() or {}
    msg = j.get("errorMessage") or ""
    if msg and not any(m in msg.lower() for m in ("out of bounds", "veri bulunamad")):
        raise RuntimeError("TEFAS: " + msg)
    out = []
    for x in j.get("resultList") or []:
        try:
            f = float(x.get("fiyat"))
        except (TypeError, ValueError):
            continue
        t = str(x.get("tarih") or "")[:10]
        if f > 0 and re.fullmatch(r"\d{4}-\d{2}-\d{2}", t):
            out.append((t, f, (x.get("fonUnvan") or "").strip()))
    return out


def fon_tazele(zorla=False):
    """TEFAS'tan fiyatlari ceker (ilk seferde 1 yil, sonra son 10 gun). Saatte bir kezden sik calismaz."""
    import datetime as _dt
    if _fon_durum["calisiyor"] or (not zorla and time.time() - _fon_durum["son"] < 3600):
        return
    _fon_durum["calisiyor"] = True
    try:
        d = fon_yukle()
        kodlar = sorted({f["kod"] for f in d["fonlar"]})
        if not kodlar:
            return
        s, bugun, hatalar = _tefas_oturum(), _dt.date.today(), []
        for kod in kodlar:
            seri = d["fiyat"].setdefault(kod, {})
            gun = 10 if len(seri) > 30 else 365
            bas = bugun - _dt.timedelta(days=gun)
            try:
                while bas <= bugun:
                    bit = min(bugun, bas + _dt.timedelta(days=27))
                    for t, f, ad in _tefas_gecmis(s, kod, bas, bit):
                        seri[t] = f
                        if ad:
                            d["ad"][kod] = _tr_baslik(ad)
                    bas = bit + _dt.timedelta(days=1)
                    time.sleep(0.3)
            except Exception as e:  # noqa: BLE001
                hatalar.append(f"{kod}: {e}")
            cut = (bugun - _dt.timedelta(days=400)).isoformat()
            d["fiyat"][kod] = {k: v for k, v in sorted(seri.items()) if k >= cut}
        with _fon_lock:
            son = fon_yukle()
            son["fiyat"].update(d["fiyat"]); son["ad"].update(d["ad"])
            fon_kaydet(son)
        _fon_durum["hata"] = "; ".join(hatalar) or None
    finally:
        _fon_durum["son"] = time.time()
        _fon_durum["calisiyor"] = False


def _fon_ozet():
    d = fon_yukle()
    fonlar, gunler = [], set()
    for f in d["fonlar"]:
        seri = d["fiyat"].get(f["kod"]) or {}
        gunler.update(seri)
    gunler = sorted(gunler)
    toplam_seri = {}
    for f in d["fonlar"]:
        kod, adet = f["kod"], float(f.get("adet") or 0)
        seri = sorted((d["fiyat"].get(kod) or {}).items())
        fiyat = seri[-1][1] if seri else None
        onceki = seri[-2][1] if len(seri) > 1 else None
        deger = fiyat * adet if fiyat is not None else None
        mal = f.get("maliyet")
        fonlar.append({"kod": kod, "ad": d["ad"].get(kod) or f.get("ad") or kod, "adet": adet, "fiyat": fiyat,
                       "tarih": seri[-1][0] if seri else None, "deger": deger, "maliyet": mal,
                       "kz": (deger - mal) if deger is not None and mal else None,
                       "kz_yuzde": ((deger - mal) / mal * 100) if deger is not None and mal else None,
                       "gunluk_yuzde": ((fiyat - onceki) / onceki * 100) if fiyat and onceki else None,
                       "seri": [[t, p] for t, p in seri]})
        # toplam deger serisi (bugunku adetlerle): eksik gunlerde son bilinen fiyat
        son = None
        for t in gunler:
            if t in (d["fiyat"].get(kod) or {}):
                son = d["fiyat"][kod][t]
            if son is not None:
                toplam_seri[t] = toplam_seri.get(t, 0) + son * adet
    deger = sum(x["deger"] or 0 for x in fonlar)
    mal = sum(x["maliyet"] or 0 for x in fonlar if x["maliyet"])
    seri = [[t, round(v, 2)] for t, v in sorted(toplam_seri.items())]
    gunluk = (seri[-1][1] - seri[-2][1]) if len(seri) > 1 else None
    return {"fonlar": sorted(fonlar, key=lambda x: -(x["deger"] or 0)), "toplam": {"deger": deger, "maliyet": mal,
            "kz": (deger - mal) if mal else None, "kz_yuzde": ((deger - mal) / mal * 100) if mal else None, "gunluk": gunluk},
            "seri": seri, "guncel": _fon_durum["son"] or None, "hata": _fon_durum["hata"], "bos": not d["fonlar"],
            "liste": "\n".join(f"{f['kod']} {_tr_sayi(f.get('adet'))} {_tr_sayi(f.get('maliyet'))}".strip() for f in d["fonlar"])}


def _tr_sayi(x):
    if x is None or x == "":
        return ""
    x = float(x)
    return (str(int(x)) if x == int(x) else f"{x:.2f}".replace(".", ","))


@app.route("/api/telefon/fonlar", methods=["GET", "POST"])
@login_required
def api_telefon_fonlar():
    """GET: fonlarin degeri, kar/zarar, gecmis. POST {metin}: her satir 'KOD ADET [MALIYET_TL]' ile listeyi kaydeder."""
    if request.method == "POST":
        b = request.get_json(silent=True) or {}
        if b.get("tazele"):
            threading.Thread(target=fon_tazele, kwargs={"zorla": True}, daemon=True).start()
            return jsonify(ok=True)
        fonlar = []
        for satir in str(b.get("metin") or "").splitlines():
            p = satir.replace(";", " ").replace("\t", " ").split()
            if not p:
                continue
            kod = re.sub(r"[^A-Za-z0-9]", "", p[0]).upper()
            adet = _sayi(p[1]) if len(p) > 1 else None
            if not kod or len(kod) > 6 or adet is None:
                return jsonify(error=f"Anlaşılmadı: '{satir.strip()}' (örnek: ABC 1000 1500,50)"), 400
            mal = _sayi(p[2]) if len(p) > 2 else None
            fonlar.append({"kod": kod, "adet": adet, "maliyet": mal})
        with _fon_lock:
            d = fon_yukle()
            d["fonlar"] = fonlar
            fon_kaydet(d)
        threading.Thread(target=fon_tazele, kwargs={"zorla": True}, daemon=True).start()
        return jsonify(ok=True, sayi=len(fonlar))
    if time.time() - _fon_durum["son"] > 3600:
        threading.Thread(target=fon_tazele, daemon=True).start()
    out = _fon_ozet()
    out["yukleniyor"] = _fon_durum["calisiyor"]
    return jsonify(out)


# ---- Notlar (Mert 2026-12-19): kendi notlar uygulamasi, /notlar. Notlar SADECE sunucuda veri/notlar.json (GitHub'a girmez). ----
NOT_PATH = os.path.join(HERE, "veri", "notlar.json")
_not_lock = threading.Lock()
NOT_RENKLER = ("", "sari", "yesil", "mavi", "mor", "pembe", "turuncu")


def _notlar_oku():
    return (_load_json(NOT_PATH) or {}).get("notlar") or []


def _notlar_yaz(lst):
    os.makedirs(os.path.dirname(NOT_PATH), exist_ok=True)
    if os.path.exists(NOT_PATH):
        try:
            shutil.copyfile(NOT_PATH, NOT_PATH + ".yedek")   # bir onceki hali (yanlislikla silmeye karsi)
        except OSError:
            pass
    _save_json(NOT_PATH, {"notlar": lst})


def _tailscale_adres():
    """Laptopun Tailscale adi (Funnel linkleri icin) ve 100.x adresi. Repo herkese acik: adres kodda yazmaz, buradan okunur."""
    try:
        j = json.loads(subprocess.run(["tailscale", "status", "--json"], capture_output=True, text=True, timeout=10).stdout or "{}")
        self_ = j.get("Self") or {}
        ip = next((x for x in self_.get("TailscaleIPs") or [] if x.startswith("100.")), None)
        return (self_.get("DNSName") or "").rstrip(".") or None, ip
    except Exception:  # noqa: BLE001
        return None, None


def _notlar_dji_tohum():
    """Mert 2026-12-19: DJI kamera NAS (SMB) ayarlarini notlara kaydet. Bir kere; sifre yazilmaz."""
    isaret = os.path.join(HERE, "veri", "notlar_tohum.json")
    d = _load_json(isaret) or {}
    if d.get("dji"):
        return
    try:
        conf = open("/etc/samba/smb.conf", encoding="utf-8", errors="ignore").read()
    except OSError:
        return
    if "[DJI]" not in conf:
        return                      # paylasim kurulmamis
    import getpass
    kul = getpass.getuser()
    ipler = subprocess.run(["hostname", "-I"], capture_output=True, text=True, timeout=5).stdout.split()
    lan = next((x for x in ipler if x.startswith(("192.168.", "10.", "172."))), ipler[0] if ipler else "?")
    _, ts = _tailscale_adres()
    satir = ["DJI kamera ve NAS ayarları", "",
             "DJI Mimo > Kamera Dosya Yükleme Ayarları > NAS:",
             "SMB Adresi: " + lan,
             "SMB Bağlama Noktası Adı: DJI",
             "Hesap: " + kul,
             "Şifre: laptopta kurulumda belirlediğin SMB şifresi", "",
             "→ Kamera videoları Dosyalarım'daki DJI klasörüne orijinal kalitede yüklenir.",
             "→ Kamera ile laptop aynı WiFi'de (köy modemi) olmalı.", "",
             "Telefondan arka planda senkron (FolderSync vb.):",
             "Sunucu: " + (ts or lan) + "  Paylaşım: Dosyalarim  Kullanıcı: " + kul,
             "→ Tailscale açıkken her yerden çalışır.", "",
             "Kurulum komutu (laptopta, bir kere):",
             "wget -qO- https://raw.githubusercontent.com/mertkusku39-lab/evim/main/dji-paylasim.sh | sudo bash"]
    with _not_lock:
        lst = _notlar_oku()
        simdi = int(time.time() * 1000)
        lst.append({"id": "dji-nas-evim", "olus": simdi, "guncel": simdi, "metin": "\n".join(satir),
                    "renk": "turuncu", "sabit": True})
        _notlar_yaz(lst)
    d["dji"] = True
    _save_json(isaret, d)


def _notlar_linkler_tohum():
    """Mert 2026-12-19: "butun bu linkleri benim notlarima kaydet" -> bir kere, sabitlenmis "Linklerim" notu."""
    isaret = os.path.join(HERE, "veri", "notlar_tohum.json")
    if (_load_json(isaret) or {}).get("linkler"):
        return
    host, ip = _tailscale_adres()
    if not host:
        h = (request.host or "").split(":")[0]
        host = h if h.endswith(".ts.net") else None
    if not host:
        return                      # adres bilinmiyor: sonra tekrar dene
    yerel = f"http://{ip}:5000" if ip else None
    satir = ["Linklerim", "",
             "📱 Evim telefon: https://" + host + "/telefon",
             "→ Kendi telefon uygulamam: dış kapı, kettle, banyo ısıtıcı, klima, sulama, kameralar, fonlar. Her yerden açılır.", "",
             "👵 Annemler: https://" + host + ":8443",
             "→ Annemlerin sayfası: dış kapı, köy ışıkları, köy kapıları, köy kliması.", "",
             "📝 Notlarım: https://" + host + ":10000",
             "→ Not uygulamam (bu sayfa). Evim'den ayrı.", "",
             "📁 Dosyalarım: https://" + host + ":10000/dosyalar",
             "→ Her türlü dosya, fotoğraf, belge. Laptopun diskinde durur. Telefonda Paylaş → Dosyalarım.", ""]
    if yerel:
        satir += ["Sadece Tailscale açıkken açılanlar:", "",
                  "🖥 Ekran seçimi: " + yerel + "/secim",
                  "→ Köy mü Burgaz mı, tabletlerin açılış sayfası.", "",
                  "🏡 Köy ekranı: " + yerel + "/?secim=1",
                  "→ Köydeki duvar tableti ekranı.", "",
                  "🏙 Burgaz ekranı: " + yerel + "/burgaz",
                  "→ Burgaz evdeki tablet ekranı.", "",
                  "🎥 Kamera kayıtları: " + yerel + "/kayitlar",
                  "→ Kameraların geçmiş kayıtları.", "",
                  "⚙ Ayarlar: " + yerel + "/ayarlar",
                  "→ Uyarıları ve kuralları aç/kapat.", ""]
    satir += ["Laptopta bu linkleri açan komutlar (her biri bir kere yeter):",
              "sudo tailscale funnel --bg 5001  → Evim telefon",
              "sudo tailscale funnel --bg --https=8443 5002  → Annemler",
              "sudo tailscale funnel --bg --https=10000 5003  → Notlarım + Dosyalarım"]
    with _not_lock:
        lst = _notlar_oku()
        simdi = int(time.time() * 1000)
        lst.append({"id": "linklerim-evim", "olus": simdi, "guncel": simdi, "metin": "\n".join(satir),
                    "renk": "mavi" if "mavi" in NOT_RENKLER else "", "sabit": True})
        _notlar_yaz(lst)
    _save_json(isaret, dict(_load_json(isaret) or {}, linkler=True))


@app.route("/notlar")
@login_required
def notlar_sayfa():
    return render_template("notlar.html")


@app.route("/api/notlar", methods=["GET", "POST"])
@login_required
def api_notlar():
    """GET: tum notlar. POST {id?, metin, renk, sabit} kaydeder (id yoksa yeni); {id, sil: true} siler."""
    if request.method == "GET":
        try:
            _notlar_linkler_tohum()
        except Exception:  # noqa: BLE001
            pass
        try:
            _notlar_dji_tohum()
        except Exception:  # noqa: BLE001
            pass
        return jsonify(notlar=_notlar_oku())
    b = request.get_json(silent=True) or {}
    with _not_lock:
        lst = _notlar_oku()
        nid = str(b.get("id") or "")
        if b.get("sil"):
            lst = [n for n in lst if n.get("id") != nid]
            _notlar_yaz(lst)
            return jsonify(ok=True)
        metin = str(b.get("metin") or "")[:100000]
        n = next((x for x in lst if x.get("id") == nid), None) if nid else None
        simdi = int(time.time() * 1000)
        if not n:
            n = {"id": nid if re.fullmatch(r"[A-Za-z0-9_-]{6,40}", nid) else base64.urlsafe_b64encode(os.urandom(9)).decode(),
                 "olus": int(b.get("olus") or simdi)}
            lst.append(n)
        n["metin"] = metin
        n["renk"] = b.get("renk") if b.get("renk") in NOT_RENKLER else n.get("renk", "")
        n["sabit"] = bool(b.get("sabit", n.get("sabit", False)))
        n["guncel"] = simdi
        _notlar_yaz(lst)
        return jsonify(ok=True, not_=n)


# --- Hatirlatmalarim (Mert 2026-12-22): Notlar icinde ayri bolum. Bugun yazilan ertesi gun HATIRLATMA_SAAT'te telefona
# bildirim olarak gelir. Hic yazilmadiysa hicbir sey gonderilmez. Sadece sunucuda veri/hatirlatmalar.json.
# Mert 2026-12-23: tik atilmayanlar (tamam yok) her gun ayni saatte tekrar hatirlatilir; "son_gun" o gun gonderildi demek.
HAT_PATH = os.path.join(HERE, "veri", "hatirlatmalar.json")
HATIRLATMA_SAAT = (9, 0)
_hat = {"son": None, "host": None}


def _hat_oku():
    return (_load_json(HAT_PATH) or {}).get("liste") or []


def _hat_yaz(lst):
    _save_json(HAT_PATH, {"liste": lst})


def _hat_url():
    if not _hat["host"]:
        _hat["host"] = _tailscale_adres()[0]
    return f"https://{_hat['host']}:10000/notlar#hatirlatma" if _hat["host"] else "/telefon"


def _hatirlatma_kontrol():
    """_banyo_loop'tan 20 sn'de bir: zamani gelen (gun <= bugun, saat >= HATIRLATMA_SAAT) ve gonderilmemisleri tek bildirimde yolla."""
    import datetime
    now = simdi_tr()
    bugun = now.date().isoformat()
    _tr_gun = lambda ms: datetime.datetime.utcfromtimestamp(ms / 1000 + 3 * 3600).date().isoformat()
    with _not_lock:   # Mert 2026-12-23: tik atilanlar ertesi gun silinsin
        lst = _hat_oku()
        kalan = [h for h in lst if not (h.get("tamam") and _tr_gun(h["tamam"]) < bugun)]
        if len(kalan) != len(lst):
            _hat_yaz(kalan)
    if (now.hour, now.minute) < HATIRLATMA_SAAT:
        return
    with _not_lock:
        lst = _hat_oku()
        for h in lst:   # eski kayitlar: son_gun yoksa gonderildigi gun (TR)
            if h.get("gonderildi") and not h.get("son_gun"):
                h["son_gun"] = _tr_gun(h["gonderildi"])
        gelen = [h for h in lst if not h.get("tamam") and h.get("gun", "9") <= bugun and h.get("son_gun") != bugun
                 and (h.get("metin") or "").strip()]
        temiz = lst
        if not gelen:
            return
        for h in gelen:
            h["gonderildi"] = int(time.time() * 1000)
            h["son_gun"] = bugun
            h["kac"] = int(h.get("kac") or 0) + 1
        _hat_yaz(temiz)
    satirlar = [(h["metin"] or "").strip().split("\n")[0][:120] for h in gelen]
    baslik = "Hatırlatma" if len(gelen) == 1 else f"{len(gelen)} hatırlatma"
    metin = satirlar[0] if len(gelen) == 1 else "\n".join("• " + x for x in satirlar)
    n, hata = PUSH.gonder(baslik, metin, url=_hat_url(), etiket="hatirlatma")
    _hat["son"] = f"{now:%d.%m %H:%M} {len(gelen)} hatırlatma → {n} telefon" + (f" · {'; '.join(hata)}" if hata else "")


@app.route("/api/hatirlatma", methods=["GET", "POST"])
@login_required
def api_hatirlatma():
    """GET: liste + bildirim durumu. POST {metin} ekler (ertesi gun hatirlatilir); {id, metin} duzenler; {id, sil: true} siler;
    {id, tamam: true/false} tik atar/kaldirir (tik yoksa her gun tekrar hatirlatilir)."""
    import datetime
    if request.method == "GET":
        abone = sum(1 for x in PUSH.subs() if x.get("grup", "mert") == "mert")
        return jsonify(liste=_hat_oku(), saat="%02d:%02d" % HATIRLATMA_SAAT, abone=abone, son=_hat["son"],
                       bugun=simdi_tr().date().isoformat())
    b = request.get_json(silent=True) or {}
    with _not_lock:
        lst = _hat_oku()
        hid = str(b.get("id") or "")
        if b.get("sil"):
            _hat_yaz([h for h in lst if h.get("id") != hid])
            return jsonify(ok=True)
        if "tamam" in b:   # tik at / kaldir
            h = next((x for x in lst if x.get("id") == hid), None)
            if not h:
                return jsonify(error="Bulunamadı"), 404
            h["tamam"] = int(time.time() * 1000) if b.get("tamam") else None
            _hat_yaz(lst)
            return jsonify(ok=True, h=h)
        metin = str(b.get("metin") or "").strip()[:2000]
        if not metin:
            return jsonify(error="Boş hatırlatma kaydedilmez"), 400
        h = next((x for x in lst if x.get("id") == hid), None) if hid else None
        if h:
            h["metin"] = metin
        else:
            simdi = simdi_tr()
            h = {"id": hid if re.fullmatch(r"[A-Za-z0-9_-]{6,40}", hid) else base64.urlsafe_b64encode(os.urandom(9)).decode(),
                 "metin": metin, "olus": int(time.time() * 1000),
                 "gun": (simdi.date() + datetime.timedelta(days=1)).isoformat(), "gonderildi": None}
            lst.append(h)
        _hat_yaz(lst)
        return jsonify(ok=True, h=h)


# --- Dosyalarim (Mert 2026-12-19: "her seyi atabilecegim, butun telefonlarimdan ulasabilecegim bir dosya") -------------
# Dosyalar sadece sunucuda (veri/dosyalar/) durur. Notlar linkinde (Funnel 10000 -> 5003) /dosyalar olarak acilir.
# Silinenler dogrudan silinir (Mert: silinenleri tutma).
DOSYA_DIR = os.path.join(HERE, "veri", "dosyalar")
DOSYA_COP = os.path.join(HERE, "veri", "dosyalar_cop")
DOSYA_KUCUK = os.path.join(HERE, "veri", "dosyalar_kucuk")
_dosya_lock = threading.Lock()


# Mert 2026-12-23: ana klasorde sifreyle acilan klasor. Sifre kodda/depoda yok: ilk giriste Mert'in yazdigi sifre olur
# (veri/dosyalar_kilit.json, ozetli). Acilan kilit sadece o telefonun oturumunda, KILIT_SURE hareketsizlikte kapanir.
KILIT_KLASOR = "Programlar ve yedekler"
KILIT_PATH = os.path.join(HERE, "veri", "dosyalar_kilit.json")
KILIT_SURE = 900
_kilit_acik = {}   # oturum anahtari -> son kullanim
_kilit_hata = {"n": 0, "kilit": 0}
_kilit_lock = threading.Lock()


class KlasorKilitli(ValueError):
    pass


def _kilit_icinde(tam):
    k = os.path.join(os.path.realpath(DOSYA_DIR), KILIT_KLASOR)
    return tam == k or tam.startswith(k + os.sep)


def _kilit_acik_mi():
    a, now = session.get("dkilit"), time.time()
    with _kilit_lock:
        for x in [x for x, t in _kilit_acik.items() if now - t > KILIT_SURE]:
            _kilit_acik.pop(x)
        if not a or a not in _kilit_acik:
            return False
        _kilit_acik[a] = now
        return True


def _kilit_kapat():
    with _kilit_lock:
        _kilit_acik.pop(session.get("dkilit"), None)


@app.route("/api/dosyalar/kilit", methods=["POST"])
@login_required
def api_dosya_kilit():
    """{sifre} acar (sifre hic yoksa belirler); {kapat: true} kilitler."""
    b = request.get_json(silent=True) or {}
    if b.get("kapat"):
        _kilit_kapat()
        return jsonify(ok=True)
    sifre = str(b.get("sifre") or "").strip()
    with _kilit_lock:
        if time.time() < _kilit_hata["kilit"]:
            return jsonify(error=f"Çok fazla yanlış deneme. {int((_kilit_hata['kilit'] - time.time()) // 60) + 1} dk sonra tekrar dene."), 403
        d = _load_json(KILIT_PATH) or {}
        if not d.get("ozet"):
            if os.path.exists(KILIT_PATH):   # dosya bozuksa yeni sifre belirletme
                return jsonify(error="Şifre dosyası okunamadı"), 500
            if not re.fullmatch(r"\d{4,8}", sifre):
                return jsonify(error="Şifre 4-8 rakam olmalı"), 400
            tuz = os.urandom(16).hex()
            _save_json(KILIT_PATH, {"tuz": tuz, "ozet": _ks_ozet(sifre, tuz)})
        elif not hmac.compare_digest(_ks_ozet(sifre, d["tuz"]), d["ozet"]):
            _kilit_hata["n"] += 1
            if _kilit_hata["n"] >= 5:
                _kilit_hata.update(n=0, kilit=time.time() + 900)
                return jsonify(error="5 kez yanlış girildi. 15 dakika kilitlendi."), 403
            return jsonify(error="Şifre yanlış"), 403
        _kilit_hata["n"] = 0
        a = os.urandom(18).hex()
        _kilit_acik[a] = time.time()
        session["dkilit"] = a
    return jsonify(ok=True)


def _dosya_yol(rel, olmali=True, kilit=True):
    """Kullanicinin verdigi goreli yolu guvenli mutlak yola cevir (DOSYA_DIR disina cikamaz)."""
    rel = str(rel or "").replace("\\", "/").strip("/")
    parca = [p for p in rel.split("/") if p not in ("", ".")]
    if ".." in parca:
        raise ValueError("Geçersiz yol")
    tam = os.path.realpath(os.path.join(DOSYA_DIR, *parca))
    kok = os.path.realpath(DOSYA_DIR)
    if tam != kok and not tam.startswith(kok + os.sep):
        raise ValueError("Geçersiz yol")
    if kilit and _kilit_icinde(tam) and not _kilit_acik_mi():
        raise KlasorKilitli("Bu klasör şifreli. Önce klasöre girip şifreyi yaz.")
    if olmali and not os.path.exists(tam):
        raise FileNotFoundError("Bulunamadı")
    return tam


def _dosya_ad(ad):
    ad = os.path.basename(str(ad or "").replace("\\", "/")).strip()
    ad = re.sub(r'[\x00-\x1f<>:"|?*/]', "_", ad).strip(". ")
    return ad[:150] or "dosya"


def _dosya_bos_ad(klasor, ad):
    """Ayni adda dosya varsa 'ad (2).uzanti' yap."""
    kok, uz = os.path.splitext(ad)
    aday, n = ad, 2
    while os.path.exists(os.path.join(klasor, aday)):
        aday, n = f"{kok} ({n}){uz}", n + 1
    return aday


DOSYA_SIFRE = os.path.join(HERE, "veri", "dosyalar_sifre.json")   # klasor silme sifresi (sadece sunucuda, ozetli)
_ks_hata = {"n": 0, "kilit": 0}


def _ks_ozet(sifre, tuz):
    return hashlib.pbkdf2_hmac("sha256", str(sifre).encode(), bytes.fromhex(tuz), 200000).hex()


def _klasor_sifre_kontrol(b):
    """Mert 2026-12-19: klasor silmek icin sifre. Sifre kodda/depoda yok; ilk klasor silmede Mert belirler."""
    d = _load_json(DOSYA_SIFRE) or {}
    if not d.get("ozet"):
        yeni = str(b.get("sifre_yeni") or "").strip()
        if not re.fullmatch(r"\d{4,8}", yeni):
            raise ValueError("SIFRE_YOK")
        tuz = os.urandom(16).hex()
        _save_json(DOSYA_SIFRE, {"tuz": tuz, "ozet": _ks_ozet(yeni, tuz)})
        return
    if time.time() < _ks_hata["kilit"]:
        raise ValueError(f"Çok fazla yanlış deneme. {int((_ks_hata['kilit'] - time.time()) // 60) + 1} dk sonra tekrar dene.")
    sifre = str(b.get("sifre") or "").strip()
    if not sifre:
        raise ValueError("SIFRE_GEREKLI")
    if not hmac.compare_digest(_ks_ozet(sifre, d["tuz"]), d["ozet"]):
        _ks_hata["n"] += 1
        if _ks_hata["n"] >= 5:
            _ks_hata.update(n=0, kilit=time.time() + 900)
        raise ValueError("SIFRE_YANLIS")
    _ks_hata["n"] = 0


DOSYA_SIRA = os.path.join(HERE, "veri", "dosyalar_sira.json")   # Mert: kendi siralamasi (klasor -> adlar)


@app.route("/api/dosyalar/laptop")
@login_required
def api_dosyalar_laptop():
    """Dosyalarim ust seridi (Mert 2026-12-20): laptop CPU, sicaklik, WiFi/kablo hizi, son internet olcumu."""
    out = {"cpu": _sunucu.get("cpu"), "sicaklik": _sicaklik()}
    try:   # kablo bagliysa onu goster
        import glob
        for d in sorted(glob.glob("/sys/class/net/*")):
            ad = os.path.basename(d)
            if ad == "lo" or os.path.exists(os.path.join(d, "wireless")) or not os.path.exists(os.path.join(d, "device")):
                continue
            with open(os.path.join(d, "operstate")) as f:
                if f.read().strip() != "up":
                    continue
            with open(os.path.join(d, "speed")) as f:
                hz = int(f.read().strip())
            if hz > 0:
                out["kablo"] = hz
                break
    except (OSError, ValueError):
        pass
    if "kablo" not in out:
        try:
            w = api_wifi_sinyal().get_json() or {}
            if w.get("ok"):
                out.update(wifi=w.get("hiz"), sinyal=w.get("sinyal"), bant=w.get("bant"))
        except Exception:  # noqa: BLE001
            pass
    t = _net_tests()
    if t:
        out["net"] = t[-1]
    # Mert 2026-12-22: su an veri alisverisi var mi (laptop agindaki anlik hiz) + bugun yuklenen
    out["canli"] = _ag_canli()
    out["son_yukleme_sn"] = int(time.time() - _son_yukleme[0]) if _son_yukleme[0] else None
    y = _yukleme_gunluk(2)
    out["bugun"] = y[-1][1:]
    out["dun"] = y[0][1:]
    return jsonify(out)


_ag_onceki = {"t": 0.0, "rx": 0, "tx": 0, "hiz": None}


def _ag_canli():
    """/proc/net/dev'den laptopun (lo ve tailscale haric) toplam alma/gonderme hizi, Mbit/s. Iki okuma arasi >=2 sn."""
    try:
        rx = tx = 0
        with open("/proc/net/dev") as f:
            for line in f.readlines()[2:]:
                ad, v = line.split(":", 1)
                ad = ad.strip()
                if ad == "lo" or ad.startswith(("tailscale", "docker", "veth")):
                    continue
                p = v.split()
                rx += int(p[0])
                tx += int(p[8])
        now = time.time()
        o = _ag_onceki
        if o["t"] and now - o["t"] < 2:
            time.sleep(2 - (now - o["t"]))
            return _ag_canli()
        if o["t"] and now - o["t"] < 120 and rx >= o["rx"] and tx >= o["tx"]:
            dt = now - o["t"]
            o["hiz"] = [round((rx - o["rx"]) * 8 / dt / 1e6, 2), round((tx - o["tx"]) * 8 / dt / 1e6, 2)]
        o.update(t=now, rx=rx, tx=tx)
        return o["hiz"]
    except (OSError, ValueError, IndexError):
        return None


@app.route("/api/dosyalar/sira", methods=["POST"])
@login_required
def api_dosya_sira():
    b = request.get_json(silent=True) or {}
    try:
        yer = _dosya_yol(b.get("yol"))
        kok = os.path.realpath(DOSYA_DIR)
        anahtar = os.path.relpath(yer, kok).replace(os.sep, "/").strip(".")
        adlar = [str(x)[:200] for x in (b.get("sira") or [])][:5000]
        with _dosya_lock:
            d = _load_json(DOSYA_SIRA) or {}
            d[anahtar] = adlar
            _save_json(DOSYA_SIRA, d)
        return jsonify(ok=True)
    except (ValueError, OSError) as e:
        return jsonify(error=str(e)), 400


_dosya_boyut = {"t": 0, "v": 0, "say": {}}
_FOTO_UZ = (".jpg", ".jpeg", ".png", ".heic", ".heif", ".webp", ".gif", ".bmp", ".dng")
_VIDEO_UZ = (".mp4", ".mov", ".m4v", ".3gp", ".mkv", ".webm", ".avi")


def _dosya_boyut_toplam(kok):
    """Mert 2026-12-19: Dosyalarim toplam kac GB; 2026-12-20: her klasorde (alt klasorler dahil) kac foto/video (30 sn onbellek)."""
    if time.time() - _dosya_boyut["t"] > 30:
        top, say, gun, gun_usb, son = 0, {}, {}, {}, {}
        sinir = time.time() - 31 * 86400
        gun_ad = lambda t: time.strftime("%Y-%m-%d", time.gmtime(t + 3 * 3600))   # Turkiye gunu
        usb_kok = []   # Mert 2026-12-22: USB diske bagli klasorler ayri sayilir
        for dp, dns, fns in os.walk(kok):
            dns[:] = [x for x in dns if not x.startswith(".")]
            if dp != kok and os.path.ismount(dp):
                usb_kok.append(dp + os.sep)
            gun_hedef = gun_usb if any((dp + os.sep).startswith(u) for u in usb_kok) else gun
            ayli = os.path.basename(dp) in IPHONE_AYLA.KLASORLER and "fotograf yedekleri" in dp   # yerine tasinanlar bugun gelmis sayilmasin
            f_, v_, b_, ust = 0, 0, 0, os.path.relpath(dp, kok).split(os.sep)[0]
            for f in fns:
                try:
                    st = os.stat(os.path.join(dp, f))
                    b_ += st.st_size
                    if st.st_size and os.path.splitext(f)[1].lower() in _FOTO_UZ + _VIDEO_UZ:
                        son[ust] = max(son.get(ust, 0), int(st.st_ctime))      # klasore son foto / video ne zaman geldi
                    if not f.startswith(".") and st.st_ctime >= sinir and not ayli:
                        g = gun_ad(st.st_ctime)
                        c = gun_hedef.setdefault(g, [0, 0])
                        c[0] += st.st_size
                        c[1] += 1
                except OSError:
                    pass
                u = os.path.splitext(f)[1].lower()
                if u in _FOTO_UZ:
                    f_ += 1
                elif u in _VIDEO_UZ or (u == ".lrf" and not any(os.path.splitext(f)[0] + x in fns for x in (".MP4", ".mp4"))):
                    v_ += 1
            top += b_
            if f_ or v_ or b_:   # sayiyi ve boyutu ust klasorlere de ekle (Mert 2026-12-20: klasor kac GB)
                rel = os.path.relpath(dp, kok).replace(os.sep, "/")
                parca = [] if rel == "." else rel.split("/")
                for i in range(len(parca) + 1):
                    k = "/".join(parca[:i])
                    c = say.setdefault(k, [0, 0, 0])
                    c[0] += f_
                    c[1] += v_
                    c[2] += b_
        _dosya_boyut.update(t=time.time(), v=top, say=say, gun=gun, gun_usb=gun_usb, son=son)
    return _dosya_boyut["v"]


def _telefon_yedek():
    """Mert 2026-12-27: Dosyalarim'in ustunde iki telefonun son yedek zamani. Mert: FolderSync'in getirdigi son dosyanin gelisi;
    iPhone: kestirmenin (gonderme ya da "bu var mi" sorusu) son calismasi, ya da biten kablo kopyasi."""
    mert = max([t for k, t in (_dosya_boyut.get("son") or {}).items() if lower_tr(k).startswith("mert") and "fotograf" in _tr_ascii(k)] or [0])
    oto = [v for v in (_load_json(DOSYA_OTO) or {}).values() if v.get("son")]
    kablo = (_load_json(os.path.join(DATA_DIR, "iphone_kopya.json")) or {}).get("bitti") or 0
    return {"mert": mert or None, "iphone": max([v["son"] for v in oto] + [kablo]) or None}


def _yukleme_gunluk(gun_sayisi=14):
    """Mert 2026-12-21: Dosyalarim'a gun gun eklenen dosya (GB + adet), dosyanin sunucuya gelis zamanina (ctime) gore.
    [[YYYY-MM-DD, bayt, adet], ...] eskiden yeniye, bos gunler 0."""
    try:
        _dosya_boyut_toplam(os.path.realpath(DOSYA_DIR))
    except OSError:
        pass
    g = _dosya_boyut.get("gun") or {}
    gu = _dosya_boyut.get("gun_usb") or {}
    kay = _load_json(YUKLEME_LOG) or {}
    bugun = time.time() + 3 * 3600
    out = []
    for i in range(gun_sayisi - 1, -1, -1):
        k = time.strftime("%Y-%m-%d", time.gmtime(bugun - i * 86400))
        pb, pa = g.get(k, [0, 0])
        kp, ku = (kay.get(k) or {}).get("pc", [0, 0]), (kay.get(k) or {}).get("usb", [0, 0])
        pb, pa = max(pb, kp[0]), max(pa, kp[1])
        ub, ua = gu.get(k, [0, 0])
        ub, ua = max(ub, ku[0]), max(ua, ku[1])
        out.append([k, pb + ub, pa + ua, ub, ua])
    return out


# Mert 2026-12-22: "Burcin'in telefonundan USB'ye yuklenenleri saymiyor" -> Evim'e gelen her yukleme gun gun kaydedilir
# (USB diskteki NTFS'te dosya zamani guvenilmez). SMB/FolderSync yuklemeleri hala dosya zamanindan sayilir.
YUKLEME_LOG = os.path.join(HERE, "veri", "yukleme_log.json")
_ylog_lock = threading.Lock()


def _yukleme_kaydet(yer, adlar):
    if not adlar:
        return
    try:
        b = sum(os.path.getsize(os.path.join(yer, a)) for a in adlar if os.path.exists(os.path.join(yer, a)))
        kok, p, usb = os.path.realpath(DOSYA_DIR), os.path.abspath(yer), False
        while p.startswith(kok) and p != kok:
            if os.path.ismount(p):
                usb = True
                break
            p = os.path.dirname(p)
        k = simdi_tr().strftime("%Y-%m-%d")
        with _ylog_lock:
            d = _load_json(YUKLEME_LOG) or {}
            c = d.setdefault(k, {}).setdefault("usb" if usb else "pc", [0, 0])
            c[0] += b
            c[1] += len(adlar)
            for eski in sorted(d)[:-40]:
                d.pop(eski, None)
            _save_json(YUKLEME_LOG, d)
    except Exception:  # noqa: BLE001
        pass


def _disk_bilgi():
    """Laptop diski + (varsa) harici USB disk (harici-disk.sh -> /mnt/evim-disk)."""
    out = {}
    try:
        du = shutil.disk_usage(HERE)
        out["pc"] = {"top": du.total, "bos": du.free}
    except OSError:
        pass
    if os.path.ismount("/mnt/evim-disk"):
        try:
            hd = shutil.disk_usage("/mnt/evim-disk")
            out["usb"] = {"top": hd.total, "bos": hd.free}
        except OSError:
            pass
    elif os.path.isdir("/mnt/evim-disk"):
        out["usb"] = {"yok": True}
    if YEDEK.takili():      # yedek-diski.sh: 64 GB'lik ikinci USB disk (Mert 2026-12-26: "onun da dolulugunu goster")
        try:
            hd = shutil.disk_usage(YEDEK.YER)
            out["yedek"] = {"top": hd.total, "bos": hd.free}
        except OSError:
            pass
    elif os.path.isdir(YEDEK.YER):
        out["yedek"] = {"yok": True}
    ek = _ek_diskler()
    if ek:
        out["ek"] = ek
    if os.path.isdir(SSD_YER) and not os.path.ismount(SSD_YER) and ayar("kayit_usb"):
        out["ssd_yok"] = True
    return out


SSD_YER = "/mnt/evim-ssd"
_ek_disk = {"t": 0, "liste": []}


def _ek_diskler():
    """Sonradan takilan oteki USB diskler (Mert 2027-01-01: "bir tane daha usb disk taktim, onu da isle listelere")."""
    if time.time() - _ek_disk["t"] > 60:
        _ek_disk["t"] = time.time()
        try:
            _ek_disk["liste"] = _ek_sec(_usb_diskler())
        except Exception:  # noqa: BLE001
            _ek_disk["liste"] = []
    out = []
    for d in _ek_disk["liste"]:
        x = {"ad": d["ad"], "top": d["top"]}
        if d["yer"]:
            try:
                du = shutil.disk_usage(d["yer"])
                x.update(top=du.total, bos=du.free)
                if os.statvfs(d["yer"]).f_flag & os.ST_RDONLY:
                    x["salt"] = True
            except OSError:
                pass
        out.append(x)
    return out


def _ek_sec(diskler):
    out = []
    for d in diskler:
        bol = d.get("children") or [d]
        yerler = [p.get("mountpoint") for p in bol if p.get("mountpoint")]
        if d.get("tran") != "usb" or not int(d.get("size") or 0) or any(y in ("/mnt/evim-disk", YEDEK.YER, "/") for y in yerler) or any(p.get("label") == "EVIM-YEDEK" for p in bol):
            continue
        p = max(bol, key=lambda p: int(p.get("size") or 0))
        if not p.get("mountpoint") and int(d["size"]) > 700e9:      # acilmamis buyuk disk: "takili degil" satirinda zaten var
            continue
        ad = re.sub(r"(\d)(GB|TB)\b", r"\1 \2", (p.get("label") or "").replace("_", " ").strip()) or "%d GB USB disk" % round(int(d["size"]) / 1e9)
        out.append({"ad": ad[:30], "top": int(p.get("size") or d["size"]), "yer": p.get("mountpoint")})
    return out


def _usb_diskler():
    """Takili diskler, salt okunur (rapor paketinde: hangi diskin silinecegini gorebilmek icin, Mert 2026-12-26)."""
    r = subprocess.run(["lsblk", "-bJo", "NAME,SIZE,TRAN,TYPE,MODEL,FSTYPE,LABEL,MOUNTPOINT"], capture_output=True, text=True, timeout=10)
    return [d for d in json.loads(r.stdout or "{}").get("blockdevices", []) if d.get("type") == "disk"]


# --- Mert 2026-12-26: "fotograf gelmis ama acilmiyor". FolderSync (Samba) kopunca dosya 0 bayt ya da 1 MB'in kati kadar kaliyor
# ve hedefte "var" sayildigi icin bir daha gonderilmiyor -> klasorden ayrilir, telefon yeniden gonderir.
YARIM_DIR = os.path.join(HERE, "veri", "dosyalar_yarim")
YARIM_KISI = "mert"          # sadece FolderSync ile esitlenen klasorler; iPhone yuklemeleri Evim'de zaten dogrulaniyor
YARIM_BEKLE = 1800           # sn: hala yaziliyor olabilir
_yarim = {"t": 0, "ayrilan": 0, "bekleyen": 0, "tamamlanan": 0, "hata": ""}


def _yarim_mi(yol, boyut):
    """Kesin yarim olanlar: 0 bayt; ya da boyutu tam 64 KB'in kati VE icerigi sonuna kadar okunamayan fotograf / video."""
    if boyut == 0:
        return True
    if boyut % 65536:
        return False
    uz = os.path.splitext(yol)[1].lower()
    if uz in (".jpg", ".jpeg", ".png", ".webp"):
        from PIL import Image
        try:
            with Image.open(yol) as im:
                im.load()
            return False
        except (OSError, SyntaxError):
            return True
    if uz in (".mp4", ".mov", ".m4v", ".heic", ".heif"):   # kutu boylari dosyanin sonuna denk gelmeli
        with open(yol, "rb") as f:
            yer = 0
            while yer < boyut:
                f.seek(yer)
                b = f.read(16)
                n = int.from_bytes(b[:4], "big")
                if n == 1 and len(b) == 16:
                    n = int.from_bytes(b[8:16], "big")
                elif n == 0:
                    return False
                if n < 8 or yer + n > boyut:
                    return True
                yer += n
    return False


def _yarim_tara():
    kok, simdi, ayrilan, tamam, bekleyen = os.path.realpath(DOSYA_DIR), time.time(), 0, 0, 0
    for dp, _, fns in os.walk(YARIM_DIR):   # saglami gelenlerin yarim kopyasi atilir
        for f in fns:
            y = os.path.join(dp, f)
            asil = os.path.join(kok, os.path.relpath(y, YARIM_DIR))
            if os.path.exists(asil) and os.path.getsize(asil) > os.path.getsize(y) and not _yarim_mi(asil, os.path.getsize(asil)):
                os.remove(y)
                tamam += 1
            else:
                bekleyen += 1
    for d in os.listdir(kok):
        if not d.lower().startswith(YARIM_KISI) or d == KILIT_KLASOR:
            continue
        for dp, dns, fns in os.walk(os.path.join(kok, d)):
            dns[:] = [x for x in dns if not os.path.ismount(os.path.join(dp, x))]
            for f in fns:
                y = os.path.join(dp, f)
                try:
                    st = os.stat(y)
                    if simdi - max(st.st_mtime, st.st_ctime) < YARIM_BEKLE or not _yarim_mi(y, st.st_size):
                        continue
                    hedef = os.path.join(YARIM_DIR, os.path.relpath(y, kok))
                    os.makedirs(os.path.dirname(hedef), exist_ok=True)
                    bekleyen += not os.path.exists(hedef)
                    os.replace(y, hedef)
                    ayrilan += 1
                except OSError as e:
                    _yarim["hata"] = str(e.strerror)[:80]
    _yarim.update(t=int(simdi), ayrilan=_yarim["ayrilan"] + ayrilan, tamamlanan=_yarim["tamamlanan"] + tamam, bekleyen=bekleyen)


def _yarim_loop():
    time.sleep(120)
    while True:
        if ayar("yarim_foto"):
            try:
                _yarim_tara()
            except Exception as e:  # noqa: BLE001
                _yarim["hata"] = str(e)[:80]
        time.sleep(3600)


def _foto_kontrol(kisi="mert", kac=12):
    """Son gelen fotograflar neden acilmiyor (Mert 2026-12-26). Ad ve goruntu yok: sadece tur, boyut, zaman, hata."""
    import importlib.util
    kok, liste = os.path.realpath(DOSYA_DIR), []
    for d in os.listdir(kok):
        if not d.lower().startswith(kisi) or d == KILIT_KLASOR:
            continue
        for dp, dns, fns in os.walk(os.path.join(kok, d), followlinks=True):
            for f in fns:
                try:
                    st = os.stat(os.path.join(dp, f))
                    liste.append((max(st.st_mtime, st.st_ctime), st, os.path.join(dp, f)))
                except OSError:
                    pass
    liste.sort(key=lambda x: x[0], reverse=True)

    def bak(st, yol):
        o = {"uz": os.path.splitext(yol)[1].lower(), "gizli": os.path.basename(yol).startswith("."), "boyut": st.st_size,
             "cekim": int(st.st_mtime), "gelis": int(st.st_ctime), "izin": oct(st.st_mode & 0o777), "okunur": os.access(yol, os.R_OK)}
        try:
            with open(yol, "rb") as f:
                o["bas"] = f.read(12).hex()
                f.seek(max(0, st.st_size - 4096))
                o["sonu_bos"] = not any(f.read())
            if o["uz"] in _FOTO_UZ:
                from PIL import Image
                if o["uz"] in (".heic", ".heif"):
                    from pillow_heif import register_heif_opener
                    register_heif_opener()
                with Image.open(yol) as im:
                    o["olcu"] = im.size
                    im.draft("RGB", (400, 400))
                    im.load()
        except Exception as e:  # noqa: BLE001
            o["hata"] = f"{type(e).__name__}: {e}".replace(yol, "")[:120]
        return o

    return {"toplam": len(liste), "heif": bool(importlib.util.find_spec("pillow_heif")), "son": [bak(st, y) for _, st, y in liste[:kac]]}


def _usb_ozet(kok="/mnt/evim-disk", sure=40):
    """USB diskteki klasorlerde kac foto / video var ve kac GB (rapor paketinde ?usb=1). Ad ve icerik yok, sadece sayilar."""
    if not os.path.ismount(kok):
        return None
    out, bas, tam = {}, time.time(), True
    for dp, dns, fns in os.walk(kok):
        dns[:] = [x for x in dns if not x.startswith((".", "$")) and x != "System Volume Information"]
        if time.time() - bas > sure:
            tam = False
            break
        ad = "/".join(os.path.relpath(dp, kok).split(os.sep)[:2])
        o = out.setdefault(ad, {"foto": [0, 0], "video": [0, 0], "video_100mb": [0, 0], "diger": [0, 0]})
        for f in fns:
            try:
                b = os.path.getsize(os.path.join(dp, f))
            except OSError:
                continue
            uz = f.rsplit(".", 1)[-1].lower()
            tur = "video" if uz in ("mov", "mp4", "m4v", "avi", "3gp", "mkv") else "foto" if uz in ("jpg", "jpeg", "heic", "heif", "png", "gif", "webp", "dng") else "diger"
            for t in [tur] + (["video_100mb"] if tur == "video" and b > 100e6 else []):
                o[t][0] += 1
                o[t][1] += b
    st = shutil.disk_usage(kok)
    return {"tam": tam, "bos_gb": round(st.free / 1e9), "klasorler": {k: {t: [n, round(b / 1e9, 2)] for t, (n, b) in v.items() if n} for k, v in out.items()}}


def _pil_yuzde(oku, st):
    """Pil yuzdesi. Yan sanayi piller tam kapasiteyi 0 bildirir (Mert 2026-12-23, PA3533U: "Tumuyle dolu 0,0 Wh"); o zaman
    cekirdek 'capacity' vermez: dolu ise 100, degilse kalan/tasarim kapasitesi, o da yoksa hucre geriliminden yaklasik."""
    v = oku("capacity")
    if v is not None:
        return max(0, min(100, v))
    if st == "full":
        return 100
    for k in ("energy", "charge"):
        simdi, tam = oku(k + "_now"), oku(k + "_full") or oku(k + "_full_design")
        if simdi is not None and tam:
            return max(0, min(100, round(simdi * 100 / tam)))
    volt, taban = oku("voltage_now"), oku("voltage_min_design")
    if volt and taban:
        hucre = volt / 1e6 / max(1, round(taban / 1e6 / 3.6))
        return max(1, min(99, round((hucre - 3.3) / (4.15 - 3.3) * 100)))
    return None


_upower = {"t": 0.0, "v": (None, None)}


def _pil_upower():
    """Xubuntu'nun Guc Yoneticisi'nin kullandigi servis: (yuzde, durum). 30 sn onbellek; yoksa (None, None)."""
    if time.time() - _upower["t"] > 30:
        v = (None, None)
        try:
            env = {**os.environ, "LC_ALL": "C"}
            yol = subprocess.run(["upower", "-e"], capture_output=True, text=True, timeout=5, env=env).stdout.split()
            bat = next((y for y in yol if "/battery_" in y), None)
            if bat:
                t = subprocess.run(["upower", "-i", bat], capture_output=True, text=True, timeout=5, env=env).stdout
                y = re.search(r"percentage:\s*([\d.,]+)%", t)
                d = re.search(r"state:\s*([\w-]+)", t)
                if y and not re.search(r"present:\s*no", t):
                    v = (round(float(y.group(1).replace(",", "."))),
                         {"charging": "sarj", "pending-charge": "dolu", "discharging": "pilde", "fully-charged": "dolu"}.get(d.group(1) if d else ""))
        except (OSError, ValueError, subprocess.SubprocessError):
            pass
        _upower.update(t=time.time(), v=v)
    return _upower["v"]


def _pil_oku(kok="/sys/class/power_supply"):
    """(fis_takili, pil_yuzde, durum) -- pil yoksa pil None. durum: sarj / pilde / dolu."""
    import glob
    fis, pil, durum = None, None, None
    for ps in sorted(glob.glob(kok + "/*")):
        def metin(ad):
            try:
                with open(os.path.join(ps, ad)) as f:
                    return f.read().strip()
            except OSError:
                return ""

        def sayi(ad):
            try:
                return int(metin(ad))
            except ValueError:
                return None
        tip = metin("type")
        if tip == "Mains":
            fis = metin("online") == "1"
        elif tip == "Battery" and metin("present") != "0" and metin("scope") != "Device":
            st = metin("status").lower()
            pil = _pil_yuzde(sayi, st)
            durum = {"charging": "sarj", "discharging": "pilde", "full": "dolu", "not charging": "dolu"}.get(st)
    if pil is None:
        pil, d = _pil_upower()
        durum = d or durum
    if durum == "dolu" and pil is not None and pil < 90:
        durum = "dolmuyor"   # prizde ama akim almiyor ("Not charging"): dolu sanilmasin
    if durum is None and pil is not None and fis is not None:
        durum = ("dolu" if pil >= 99 else "sarj") if fis else "pilde"
    return fis, pil, durum


def _pil_ham(kok="/sys/class/power_supply"):
    """Laptop pilinin ham degerleri (yeni pil gercekten doluyor mu diye bakmak icin; seri numarasi yok)."""
    import glob
    out = {}
    for ps in sorted(glob.glob(kok + "/*")):
        d = {}
        for ad in ("type", "online", "present", "status", "capacity", "voltage_now", "voltage_min_design", "current_now", "power_now", "charge_now", "charge_full",
                   "charge_full_design", "energy_now", "energy_full", "energy_full_design", "cycle_count", "manufacturer", "model_name"):
            try:
                with open(os.path.join(ps, ad)) as f:
                    d[ad] = f.read().strip()[:40]
            except OSError:
                pass
        out[os.path.basename(ps)] = d
    return dict(out, okunan=_pil_oku(kok))


def _dosya_cop_temizle():
    try:
        for ad in os.listdir(DOSYA_COP):
            p = os.path.join(DOSYA_COP, ad)
            if time.time() - os.path.getmtime(p) > 30 * 86400:
                shutil.rmtree(p, ignore_errors=True) if os.path.isdir(p) else os.remove(p)
    except OSError:
        pass


@app.route("/dosyalar")
@login_required
def dosyalar_sayfa():
    return render_template("dosyalar.html")


@app.route("/api/dosyalar")
@login_required
def api_dosyalar():
    """GET ?yol=klasor -> klasordeki dosyalar; ?ara=kelime -> tum dosyalarda ad aramasi."""
    os.makedirs(os.path.join(DOSYA_DIR, KILIT_KLASOR), exist_ok=True)
    kok = os.path.realpath(DOSYA_DIR)
    if request.args.get("ilk"):      # sayfa yeni acildi: sifreli klasor yine sorsun
        _kilit_kapat()

    def gez():                       # sifreli klasorun ici ancak kilit aciksa taranir
        acik = _kilit_acik_mi()
        for dp, dns, fns in os.walk(kok):
            if not acik and _kilit_icinde(dp):
                dns[:] = []
                continue
            yield dp, dns, fns

    def kayit(tam):
        st = os.stat(tam)
        rel = os.path.relpath(tam, kok).replace(os.sep, "/")
        return {"ad": os.path.basename(tam), "yol": rel, "klasor": os.path.isdir(tam),
                "boyut": 0 if os.path.isdir(tam) else st.st_size, "zaman": int(st.st_mtime), "kilitli": rel == KILIT_KLASOR}
    try:
        ara = str(request.args.get("ara") or "").strip()
        liste = []
        if request.args.get("klasorler"):     # tasima penceresi icin butun klasorler
            for dp, dns, _ in gez():
                dns[:] = sorted(x for x in dns if not x.startswith("."))
                liste += [os.path.relpath(os.path.join(dp, x), kok).replace(os.sep, "/") for x in dns]
            return jsonify(klasorler=liste[:2000], kilit=KILIT_KLASOR)
        if ara:
            a = lower_tr(ara)
            for dp, dns, fns in gez():
                for ad in dns + fns:
                    if a in lower_tr(ad):
                        liste.append(kayit(os.path.join(dp, ad)))
                if len(liste) > 300:
                    break
        else:
            yer = _dosya_yol(request.args.get("yol"))
            if not os.path.isdir(yer):
                raise FileNotFoundError("Klasör değil")
            liste = [kayit(os.path.join(yer, ad)) for ad in os.listdir(yer) if not ad.startswith(".")
                     and not (ad in ("iPhone kabloyla", "Genel fotolar") and "fotograf yedekleri" in yer and os.path.isdir(os.path.join(yer, IPHONE_AYLA.FOTO))   # ici bosalanlar
                              and all(x.startswith(".") for x in os.listdir(os.path.join(yer, ad))))]
        du = shutil.disk_usage(kok)
        sira = [] if ara else ((_load_json(DOSYA_SIRA) or {}).get(os.path.relpath(yer, kok).replace(os.sep, "/").strip(".")) or [])
        kul = _dosya_boyut_toplam(kok)
        say = _dosya_boyut["say"]
        for x in liste:
            if x["klasor"]:
                x["foto"], x["video"], x["boyut"] = say.get(x["yol"], [0, 0, 0])
        harici = None
        if os.path.ismount("/mnt/evim-disk"):      # harici-disk.sh ile bagli USB disk
            try:
                hd = shutil.disk_usage("/mnt/evim-disk")
                harici = {"bos": hd.free, "toplam": hd.total}
            except OSError:
                pass
        elif os.path.isdir("/mnt/evim-disk"):
            try:
                if "evim-disk" in open("/etc/fstab", encoding="utf-8", errors="ignore").read():
                    harici = {"yok": True}          # kurulu ama disk takili degil
            except OSError:
                pass
        yanit = jsonify(liste=liste, bos=du.free, toplam=du.total, kullanilan=kul, harici=harici, yedek_disk=(diskler := _disk_bilgi()).get("yedek"), ek_disk=diskler.get("ek"), yedek=YEDEK.bilgi(), telefon=_telefon_yedek(), iphone=_load_json(os.path.join(DATA_DIR, "iphone_kopya.json")) or None, sira=sira, sayim=say.get("", [0, 0, 0]),
                       sifre_var=bool((_load_json(DOSYA_SIFRE) or {}).get("ozet")), kilit=KILIT_KLASOR)
        if len(liste) > 500 and "gzip" in (request.headers.get("Accept-Encoding") or ""):   # binlerce fotografli klasor
            yanit.set_data(gzip.compress(yanit.get_data(), 5))
            yanit.headers["Content-Encoding"] = "gzip"
        return yanit
    except KlasorKilitli:
        return jsonify(kilitli=True, kilit=KILIT_KLASOR, kilit_yeni=not os.path.exists(KILIT_PATH))
    except (ValueError, OSError) as e:
        return jsonify(error=str(e)), 400


def _dosya_kaydet(dosyalar, yer):
    os.makedirs(yer, exist_ok=True)
    kaydedilen = []
    for f in dosyalar:
        if not f or not f.filename:
            continue
        with _dosya_lock:
            ad = _dosya_bos_ad(yer, _dosya_ad(f.filename))
            tam = os.path.join(yer, ad)
            open(tam, "wb").close()        # adi ayir (ayni anda gelen ayni adli dosya ezmesin)
        f.save(tam)
        kaydedilen.append(ad)
    return kaydedilen


@app.route("/api/dosyalar/yukle", methods=["POST"])
@login_required
def api_dosya_yukle():
    _son_yukleme[0] = time.time()
    try:
        acik = _kilit_acik_mi()     # govde okunmadan once: 15 dk'dan uzun suren buyuk yukleme sonunda reddedilmesin
        yer = _dosya_yol(request.form.get("yol"), olmali=False, kilit=not acik)
        if acik:
            with _kilit_lock:
                _kilit_acik[session["dkilit"]] = time.time()
        kay = _dosya_kaydet(request.files.getlist("dosya"), yer)
        _yukleme_kaydet(yer, kay)
        _dosya_boyut["t"] = 0
        return jsonify(ok=True, kaydedilen=kay)
    except (ValueError, OSError) as e:
        return jsonify(error=str(e)), 400


# --- iPhone otomatik yukleme (Mert 2026-12-20): Kestirmeler otomasyonu yeni fotograflari bu linke yollar ----------
# Her klasor icin gizli bir anahtar; anahtar sadece veri/dosyalar_oto.json'da (repo herkese acik). Giris (PIN) gerekmez,
# anahtar bilen sadece o klasore dosya ekleyebilir (okuyamaz, silemez). Ayni ad + ayni boyut varsa atlanir.
DOSYA_OTO = os.path.join(HERE, "veri", "dosyalar_oto.json")


def _oto_link(anahtar):
    host, _ = _tailscale_adres()
    kok = f"https://{host}:10000" if host else request.host_url.rstrip("/")
    return f"{kok}/api/dosyalar/oto/yukle?k={anahtar}"


@app.route("/api/dosyalar/oto", methods=["GET", "POST"])
@login_required
def api_dosya_oto():
    d = _load_json(DOSYA_OTO) or {}
    try:
        if request.method == "POST":
            b = request.get_json(silent=True) or {}
            yol = os.path.relpath(_dosya_yol(b.get("yol")), os.path.realpath(DOSYA_DIR)).replace(os.sep, "/").strip(".")
            if not yol:
                raise ValueError("Önce bir klasör aç (ana klasöre olmaz)")
            if b.get("islem") == "tam":   # Mert 2026-12-22: 24 saat on-kontrol kapali, hepsi gonderilip icerikten ayiklanir
                for v in d.values():
                    if v.get("yol") == yol:
                        v["tam_kontrol"] = int(time.time()) + 86400 if b.get("ac", True) else 0
                _save_json(DOSYA_OTO, d)
                return jsonify(ok=True)
            for k in [k for k, v in d.items() if v.get("yol") == yol]:
                d.pop(k)
            if b.get("islem") == "olustur":
                import secrets
                d[secrets.token_urlsafe(18)] = {"yol": yol, "olusturma": int(time.time()), "adet": 0, "son": None}
            _save_json(DOSYA_OTO, d)
        yol = os.path.relpath(_dosya_yol(request.args.get("yol") or (request.get_json(silent=True) or {}).get("yol")),
                              os.path.realpath(DOSYA_DIR)).replace(os.sep, "/").strip(".")
        for k, v in d.items():
            if v.get("yol") == yol:
                return jsonify(link=_oto_link(k), adet=v.get("adet", 0), son=v.get("son"), atlanan=v.get("atlanan", 0), hata=v.get("hata"), tam=v.get("tam_kontrol", 0) > time.time())
        return jsonify(link=None)
    except (ValueError, OSError) as e:
        return jsonify(error=str(e)), 400


_OTO_TUR = {"image/heic": "heic", "image/heif": "heic", "image/jpeg": "jpg", "image/png": "png",
            "image/gif": "gif", "video/quicktime": "mov", "video/mp4": "mp4"}


def _oto_uzanti(ct, bas):
    ct = (ct or "").split(";")[0].strip().lower()
    if ct in _OTO_TUR:
        return _OTO_TUR[ct]
    if bas[:3] == b"\xff\xd8\xff":
        return "jpg"
    if bas[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if bas[4:8] == b"ftyp":
        m = bas[8:12]
        if m in (b"heic", b"heix", b"mif1", b"msf1", b"heim", b"heis"):
            return "heic"
        if m == b"qt  ":
            return "mov"
        return "mp4"
    return "bin"


# iPhone kestirmesi "2-3 tane atip takiliyor" (Mert 2026-12-26): son istekler zamanlariyla tutulur; bitmeyen gonderim de gorunur.
_oto_iz = collections.deque(maxlen=400)


def _oto_iz_ac(tur, **ek):
    x = {"tur": tur, "t": round(time.time(), 1), "sn": None, **ek}
    _oto_iz.append(x)
    return x


def _oto_iz_bitir(x, sonuc):
    x["sn"] = round(time.time() - x["t"], 1)
    x["sonuc"] = sonuc


@app.after_request
def _oto_iz_son(yanit):
    x = getattr(istek_g, "oto_iz", None)
    if x is not None and x["sn"] is None:
        _oto_iz_bitir(x, yanit.get_data(as_text=True)[:60] if yanit.status_code == 200 and x["tur"] == "var" else yanit.status_code)
    return yanit


def _oto_ham_kaydet(yer, v):
    """Ham govdeyi parca parca diske yazar; ayni icerik (sha1) daha once geldiyse siler. (ad, sha1)"""
    import hashlib
    import tempfile
    h = hashlib.sha1()
    fd, gec = tempfile.mkstemp(dir=yer, prefix=".oto-")
    n, bas = 0, b""
    try:
        with os.fdopen(fd, "wb") as out:
            while True:
                parca = request.stream.read(1 << 20)
                if not parca:
                    break
                if len(bas) < 16:
                    bas += parca[:16]
                h.update(parca)
                out.write(parca)
                n += len(parca)
                if getattr(istek_g, "oto_iz", None) is not None:
                    istek_g.oto_iz["gelen"], istek_g.oto_iz["son_parca_sn"] = n, round(time.time() - istek_g.oto_iz["t"], 1)
        if n == 0:
            os.remove(gec)
            return None, None
        hx = h.hexdigest()
        if hx in (v.get("hash") or []) or IPHONE_AYLA.kablodan_geldi(DATA_DIR, hx):
            os.remove(gec)
            return None, hx
        uz = _oto_uzanti(request.content_type, bas)
        istenen = str(request.args.get("ad") or "").strip()
        ad = _dosya_ad(istenen) if istenen else time.strftime("IMG_%Y%m%d_%H%M%S_") + hx[:6] + "." + uz
        if "." not in ad:
            ad += "." + uz
        with _dosya_lock:
            ad = _dosya_bos_ad(yer, ad)
            os.replace(gec, os.path.join(yer, ad))
        return ad, hx
    except Exception:
        if os.path.exists(gec):
            os.remove(gec)
        raise


# Mert 2026-12-22: 200 gunluk toplu gonderim her calismada bastan basliyor, gelmis fotograflar da bastan sona yukleniyordu.
# Kestirme her fotografi gondermeden once burada sorar: "VAR" ise atlar, "YOK" ise gonderir.
# Fotografin adi (IMG_1234) ya da bayt boyutu klasorde varsa VAR. Eski gelenler (adi IMG_<zaman>_<hash>) boyuttan taninir.
_oto_var_onbellek = {}   # klasor -> (zaman, {boyut: {ad kokleri}}, {ad kokleri})
_OTO_ESKI_AD = re.compile(r"^img_\d{8}_\d{6}_[0-9a-f]{6}(-\d+)?$")


def _oto_var_kume(yer):
    o = _oto_var_onbellek.get(yer)
    if o and time.time() - o[0] < 120:
        return o
    boy, adlar, kok_ = {}, set(), yer
    while "fotograf yedekleri" in os.path.dirname(kok_):      # toplananlar (Fotoğraflar / Videolar) da bilinsin
        kok_ = os.path.dirname(kok_)
    for dp, dns, fns in os.walk(kok_):
        dns[:] = [x for x in dns if not x.startswith(".")]
        for f in fns:
            if f.startswith("."):
                continue
            kok = os.path.splitext(f)[0].lower()
            try:
                boy.setdefault(os.path.getsize(os.path.join(dp, f)), set()).add(kok)
            except OSError:
                pass
            adlar.add(kok)
    o = (time.time(), boy, adlar)
    _oto_var_onbellek[yer] = o
    return o


# 2026-12-26: iPhone kestirmesi boyut yerine cekim zamanini (saniye, 1.797.784.454 gibi) yolluyor; boyuttan hicbir foto taninmiyordu.
# Sorulan sayi, hemen ardindan gelen dosyanin icerigiyle (sha1) eslenir; ayni foto sonraki calismada "VAR" olur.
# Ayni saniyede cekilen fotolar (seri cekim) kacinci soruldugu sayilarak ayrilir, hicbiri yanlislikla atlanmaz.
OTO_KIMLIK = os.path.join(DATA_DIR, "oto_kimlik.json")     # {klasor: {sayi: [sha1 basi, ...]}}
_oto_soru = {}      # anahtar -> [sayi, kacinci, zaman]
_oto_bekleyen = {}  # anahtar -> [(sayi, zaman)]: YOK denmis, dosyasi beklenenler


def _oto_kimlik_sor(k, yol, sayi):
    """True: bu sayiyla gelen foto zaten var."""
    if not 1_000_000_000 < sayi < 2_200_000_000:
        return False
    t, o = time.time(), _oto_soru.get(k)
    n = o[1] + 1 if o and o[0] == sayi and t - o[2] < 900 else 1
    _oto_soru[k] = [sayi, n, t]
    if n <= len(((_load_json(OTO_KIMLIK) or {}).get(yol) or {}).get(str(sayi)) or []):
        return True
    _oto_bekleyen[k] = [x for x in _oto_bekleyen.get(k, []) if t - x[1] < 120] + [(sayi, t)]
    return False


def _oto_kimlik_al(k):
    """Baslayan gonderimin sayisi; iki kestirme ayni anda calisiyorsa (belirsiz) None."""
    L = [x for x in _oto_bekleyen.pop(k, []) if time.time() - x[1] < 120]
    return L[0][0] if len(L) == 1 else None


def _oto_kimlik_yaz(yol, sayi, hx):
    with _dosya_lock:
        d = _load_json(OTO_KIMLIK) or {}
        L = d.setdefault(yol, {}).setdefault(str(sayi), [])
        if hx[:12] not in L:
            L.append(hx[:12])
            _save_json(OTO_KIMLIK, d)


@app.route("/api/dosyalar/oto/var", methods=["GET", "POST"])
def api_dosya_oto_var():
    istek_g.oto_iz = _oto_iz_ac("var", boyut=str(request.args.get("boyut") or "")[:14])
    k = str(request.args.get("k") or "")
    d = _load_json(DOSYA_OTO) or {}
    v = next((d[x] for x in d if hmac.compare_digest(x.encode(), k.encode())), None) if k else None
    if not v:
        return "ANAHTAR", 403
    try:
        yer = _dosya_yol(v["yol"], olmali=False, kilit=False)
    except (ValueError, OSError):
        return "YOK"
    if v.get("tam_kontrol", 0) > time.time():
        return "YOK"     # "hepsini bir kez kontrol et": her sey gonderilir, Evim icerikten (sha1) ayiklar
    _, boy, adlar = _oto_var_kume(yer)
    ad = os.path.splitext(str(request.args.get("ad") or "").strip())[0].lower()
    rakam = re.sub(r"\D", "", str(request.args.get("boyut") or ""))   # "2.345.678" -> 2345678
    if rakam:
        # Ayni boyutta iki farkli foto tesadufen olabilir: ad geldiyse ad da tutmali. Adi bilinmeyen eski gelenler
        # (IMG_<zaman>_<hash>) sadece boyuttan taninir.
        kokler = boy.get(int(rakam), set())
        var = bool(kokler) and (not ad or ad in kokler or any(_OTO_ESKI_AD.match(x) for x in kokler))
        var = var or _oto_kimlik_sor(k, v["yol"], int(rakam))
    else:
        var = bool(ad and ad in adlar)
    if var:
        for x in d.values():
            if x.get("yol") == v["yol"]:
                x["atlanan"] = x.get("atlanan", 0) + 1
                x["son"] = int(time.time())
        _save_json(DOSYA_OTO, d)
    else:
        _son_yukleme[0] = time.time()    # dosyasi birazdan gelecek. "VAR" cevaplari guncellemeyi saatlerce bekletmesin (2026-12-27)
    return "VAR" if var else "YOK"


@app.route("/api/dosyalar/oto/yukle", methods=["POST"])
def api_dosya_oto_yukle():
    _son_yukleme[0] = time.time()
    istek_g.oto_iz = _oto_iz_ac("yukle", boy=request.content_length)
    k = str(request.args.get("k") or request.form.get("k") or "")
    d = _load_json(DOSYA_OTO) or {}
    v = next((d[x] for x in d if hmac.compare_digest(x.encode(), k.encode())), None) if k else None
    if not v:
        return jsonify(error="Anahtar geçersiz"), 403
    try:
        yer = _dosya_yol(v["yol"], olmali=False, kilit=False)
        os.makedirs(yer, exist_ok=True)
        kay, atla, sayi = [], 0, _oto_kimlik_al(k)
        for f in request.files.values():
            if not f or not f.filename:
                continue
            ad = _dosya_ad(f.filename)
            hedef = os.path.join(yer, ad)
            if os.path.exists(hedef):     # ayni ad + ayni boyut = zaten var
                f.stream.seek(0, os.SEEK_END)
                n = f.stream.tell()
                f.stream.seek(0)
                if n == os.path.getsize(hedef):
                    atla += 1
                    continue
            kay += _dosya_kaydet([f], yer)
        hash_yeni = None
        if not request.files:            # Kestirme "Istek Govdesi: Dosya" -> ham govde (ad yok)
            ad, hash_yeni = _oto_ham_kaydet(yer, v)
            if ad:
                kay.append(ad)
            elif hash_yeni:
                atla += 1
            if sayi and hash_yeni:
                _oto_kimlik_yaz(v["yol"], sayi, hash_yeni)
            istek_g.oto_iz["yeni"] = bool(ad)
        d = _load_json(DOSYA_OTO) or {}
        for x in d.values():
            if x.get("yol") == v["yol"]:
                x["adet"] = x.get("adet", 0) + len(kay)
                x["atlanan"] = x.get("atlanan", 0) + atla
                x["son"] = int(time.time())
                if hash_yeni and kay:
                    x["hash"] = (x.get("hash") or [])[-30000:] + [hash_yeni]
                x.pop("hata", None)
        _save_json(DOSYA_OTO, d)
        o = _oto_var_onbellek.get(yer)
        for a in kay:
            try:
                if o:
                    o[1].setdefault(os.path.getsize(os.path.join(yer, a)), set()).add(os.path.splitext(a)[0].lower())
                    o[2].add(os.path.splitext(a)[0].lower())
            except OSError:
                pass
        _yukleme_kaydet(yer, kay)
        _dosya_boyut["t"] = 0
        return jsonify(ok=True, kaydedilen=len(kay), atlanan=atla)
    except (ValueError, OSError) as e:
        # Mert 2026-12-22: iPhone hata gostermiyor -> son hata Dosyalarim'daki link penceresinde gorunsun
        try:
            d = _load_json(DOSYA_OTO) or {}
            for x in d.values():
                if x.get("yol") == v["yol"]:
                    x["hata"] = [int(time.time()), str(e)[:200]]
            _save_json(DOSYA_OTO, d)
        except Exception:  # noqa: BLE001
            pass
        return jsonify(error=str(e)), 400


# --- Android otomatik yukleme (Mert 2026-12-27: "babama FolderSync kuralim ama ayni Wi-Fi'de olmiycaz") ---------------
# FolderSync'in WebDAV hesabi Notlar / Dosyalarim linkinden (Funnel 10000) /dav adresine baglanir. Her hesap tek klasore
# yazar; kullanici adi ve sifre sadece veri/dosyalar_dav.json'da durur (repo herkese acik). Bkz. dav.py.
DAV_PATH = os.path.join(HERE, "veri", "dosyalar_dav.json")
_dav_lock = threading.Lock()


def _dav_kaydet(kul, **alan):
    with _dav_lock:
        d = _load_json(DAV_PATH) or {}
        if kul in d:
            d[kul]["adet"] = d[kul].get("adet", 0) + alan.pop("arti", 0)
            d[kul].update(alan)
            _save_json(DAV_PATH, d)


def _dav_hesap():
    a, d = request.authorization, _load_json(DAV_PATH) or {}
    if not a or a.type != "basic":
        return None, None
    v = d.get(str(a.username or "").strip().lower())
    if v and hmac.compare_digest(v["sifre"].encode(), str(a.password or "").strip().encode()):
        return str(a.username).strip().lower(), v
    time.sleep(1)      # 12 haneli rastgele sifre + yavaslatma: deneyerek bulunamaz
    return None, None


# Senkron uygulamalari yonlendirme (308) izlemez: /dav, /dav/ ve cift egik cizgi dogrudan calissin
@app.route("/dav", defaults={"yol": ""}, methods=dav.YONTEMLER, strict_slashes=False, merge_slashes=False, provide_automatic_options=False)
@app.route("/dav/<path:yol>", methods=dav.YONTEMLER, merge_slashes=False, provide_automatic_options=False)
def dav_istek(yol):
    kul, v = _dav_hesap()
    if not v:
        return "Giriş gerekli", 401, {"WWW-Authenticate": 'Basic realm="Evim", charset="UTF-8"'}

    def canli():
        _son_yukleme[0] = time.time()      # yukleme surerken guncelleme icin yeniden baslama

    def geldi(yer, ad):
        _yukleme_kaydet(yer, [ad])
        _dosya_boyut["t"] = 0
        _dav_kaydet(kul, arti=1, son=int(time.time()), hata=None)
    try:
        if request.method in ("PUT", "MOVE"):
            canli()
        s = dav.Dav(_dosya_yol(v["yol"], kilit=False), "/dav", geldi, canli)
        kod, bas, govde, dosya = s.isle(request.method, yol, request.headers, request.stream)
        if dosya:
            return send_file(dosya, conditional=True, max_age=0)
        return app.response_class(govde, kod, bas)
    except dav.DavHata as e:
        kod, metin = e.kod, str(e)
    except FileNotFoundError:
        kod, metin = (503, "Klasör yok ya da disk takılı değil") if request.method != "DELETE" else (404, "")
    except Exception as e:  # noqa: BLE001   baglanti kopmasi dahil
        kod, metin = 500, f"{type(e).__name__}: {e}"[:120]
    if kod in (400, 500, 503, 507):
        _dav_kaydet(kul, hata=[int(time.time()), metin])
    return metin, kod


@app.route("/api/dosyalar/dav", methods=["GET", "POST"])
@login_required
def api_dosya_dav():
    """Bu klasorun FolderSync bilgileri: GET ?yol=, POST {yol, islem: olustur | sil}."""
    b = (request.get_json(silent=True) or {}) if request.method == "POST" else request.args
    try:
        tam = _dosya_yol(b.get("yol"))
        yol = os.path.relpath(tam, os.path.realpath(DOSYA_DIR)).replace(os.sep, "/").strip(".")
        if not yol or not os.path.isdir(tam) or _kilit_icinde(tam):
            raise ValueError("Bu klasör için olmaz, başka bir klasör aç")
        with _dav_lock:
            d = _load_json(DAV_PATH) or {}
            kul = next((k for k, v in d.items() if v.get("yol") == yol), None)
            if request.method == "POST":
                if kul:
                    d.pop(kul)
                    kul = None
                if b.get("islem") == "olustur":
                    import secrets
                    ad = re.sub(r"[^a-z0-9 ]", "", _tr_ascii(os.path.basename(tam))).split(" ")[0][:10] or "telefon"
                    kul, n = ad, 2
                    while kul in d:
                        kul, n = f"{ad}{n}", n + 1
                    # Telefona elle yazilacak: karisan harf ve rakam yok (0 o 1 l i)
                    d[kul] = {"yol": yol, "sifre": "".join(secrets.choice("abcdefghjkmnpqrstuvwxyz23456789") for _ in range(12)),
                              "olusturma": int(time.time()), "adet": 0, "son": None}
                _save_json(DAV_PATH, d)
        if not kul:
            return jsonify(var=False)
        v = d[kul]
        return jsonify(var=True, sunucu=_tailscale_adres()[0], port=10000, dizin="/dav", kul=kul, sifre=v["sifre"], adet=v.get("adet", 0), son=v.get("son"), hata=v.get("hata"))
    except (ValueError, OSError) as e:
        return jsonify(error=str(e)), 400


@app.route("/dosyalar/paylas", methods=["POST"])
@login_required
def dosya_paylas():
    """Telefonda 'Paylas -> Dosyalarim' (manifest share_target): gelen dosyalar 'Paylasilanlar' klasorune."""
    try:
        yer = _dosya_yol("Paylaşılanlar", olmali=False)
        kay = _dosya_kaydet(request.files.getlist("dosya"), yer)
        _yukleme_kaydet(yer, kay)
        metin = "\n".join(x for x in (request.form.get("baslik"), request.form.get("metin"), request.form.get("link")) if x)
        if metin.strip() and not kay:
            with _dosya_lock:
                ad = _dosya_bos_ad(yer, time.strftime("Not %Y-%m-%d %H.%M.txt"))
                with open(os.path.join(yer, ad), "w", encoding="utf-8") as fh:
                    fh.write(metin)
            kay.append(ad)
        return redirect("/dosyalar?yol=Payla%C5%9F%C4%B1lanlar&gelen=" + str(len(kay)))
    except (ValueError, OSError):
        return redirect("/dosyalar")


@app.route("/api/dosyalar/indir")
@login_required
def api_dosya_indir():
    try:
        tam = _dosya_yol(request.args.get("yol"))
        if os.path.isdir(tam):
            raise FileNotFoundError("Klasör")
        mt = "video/mp4" if tam.lower().endswith(".lrf") else None     # DJI dusuk cozunurluklu video (mp4)
        return send_file(tam, as_attachment=bool(request.args.get("indir")), download_name=os.path.basename(tam),
                         conditional=True, max_age=0 if _kilit_icinde(tam) else 3600, mimetype=mt)
    except (ValueError, OSError) as e:
        return jsonify(error=str(e)), 404


class _ZipAkis:
    """zipfile'in yazdigi baytlari parca parca disari veren, geri sarilamayan akis."""
    def __init__(self):
        self.buf, self.n = [], 0

    def write(self, b):
        self.buf.append(bytes(b)); self.n += len(b)
        return len(b)

    def tell(self):
        return self.n

    def flush(self):
        pass

    def al(self):
        out = b"".join(self.buf); self.buf = []
        return out


@app.route("/api/dosyalar/zip", methods=["GET", "POST"])
@login_required
def api_dosya_zip():
    """Secilen dosya / klasorleri tek zip olarak indir (Mert 2026-12-20). Sikistirma yok, orijinal kalite."""
    import zipfile
    v = request.form.get("yollar") or request.args.get("yollar") or "[]"
    try:
        yollar = json.loads(v)
        if isinstance(yollar, str):
            yollar = [yollar]
        liste, kok = [], os.path.realpath(DOSYA_DIR)
        for rel in yollar[:2000]:
            tam = _dosya_yol(rel)
            ust = os.path.dirname(tam)
            if os.path.isdir(tam):
                for d, ks, fs in os.walk(tam):
                    if _kilit_icinde(d) and not _kilit_acik_mi():
                        ks[:] = []
                        continue
                    ks[:] = sorted(k for k in ks if not k.startswith("."))
                    for f in sorted(fs):
                        if f.startswith("."):
                            continue
                        t = os.path.join(d, f)
                        liste.append((t, os.path.relpath(t, ust)))
            elif os.path.isfile(tam):
                liste.append((tam, os.path.basename(tam)))
        if not liste:
            raise FileNotFoundError("İndirilecek dosya yok")
    except (ValueError, OSError) as e:
        return jsonify(error=str(e)), 404
    if len(yollar) == 1 and os.path.isdir(_dosya_yol(yollar[0])):
        ad = _dosya_ad(os.path.basename(_dosya_yol(yollar[0])))
    else:
        ad = "Dosyalarim_" + simdi_tr().strftime("%Y%m%d_%H%M")

    def akis():
        a = _ZipAkis()
        with zipfile.ZipFile(a, "w", zipfile.ZIP_STORED, allowZip64=True) as z:
            gorulen = set()
            for tam, isim in liste:
                isim = isim.replace(os.sep, "/")
                if isim in gorulen:
                    continue
                gorulen.add(isim)
                try:
                    zi = zipfile.ZipInfo.from_file(tam, isim)
                    zi.compress_type = zipfile.ZIP_STORED
                    with open(tam, "rb") as f, z.open(zi, "w", force_zip64=True) as w:
                        while True:
                            b = f.read(1 << 20)
                            if not b:
                                break
                            w.write(b)
                            if a.n and len(a.buf) > 0:
                                yield a.al()
                except OSError:
                    continue
                yield a.al()
        yield a.al()

    from flask import Response
    from urllib.parse import quote
    return Response(akis(), mimetype="application/zip", headers={
        "Content-Disposition": "attachment; filename=\"%s.zip\"; filename*=UTF-8''%s.zip" % (
            re.sub(r"[^A-Za-z0-9_.-]", "_", ad), quote(ad)),
        "Cache-Control": "no-store", "X-Accel-Buffering": "no"})


@app.route("/api/dosyalar/kucuk")
@login_required
def api_dosya_kucuk():
    """Resim / video icin kucuk onizleme (Pillow ya da ffmpeg varsa; yoksa 404 ve ekran simge gosterir)."""
    try:
        tam = _dosya_yol(request.args.get("yol"))
        st = os.stat(tam)
        boy = 1600 if request.args.get("buyuk") else 360   # buyuk: HEIC onizleme (tarayici HEIC gosteremez)
        anahtar = hashlib.sha1(f"v2|{tam}|{st.st_mtime}|{st.st_size}|{boy}".encode()).hexdigest()   # v2: eski yesil yarimlar yeniden yapilir
        cik = os.path.join(DOSYA_KUCUK, anahtar + ".jpg")
        if not os.path.exists(cik):
            # Mert 2026-12-20: esitleme sirasinda yarim inen fotonun onizlemesi yesil yarim cikiyordu ->
            # son 30 sn icinde degisen dosyaya onizleme yapma (sonra tekrar denenir), ayni anda tek onizleme (eski laptop CPU)
            if time.time() - max(st.st_mtime, st.st_ctime) < 30:
                r = jsonify(error="dosya hâlâ yükleniyor")
                r.headers["Cache-Control"] = "no-store"
                return r, 404
            with _kucuk_kilit:
                if not os.path.exists(cik):
                    _kucuk_yap(tam, cik, boy)
            if not os.path.exists(cik):
                r = jsonify(error="önizleme yok")
                r.headers["Cache-Control"] = "no-store"
                return r, 404
        return send_file(cik, mimetype="image/jpeg", max_age=0 if _kilit_icinde(tam) else 86400)
    except (ValueError, OSError, subprocess.SubprocessError) as e:
        return jsonify(error=str(e)), 404


_kucuk_kilit = threading.Semaphore(1)


def _kucuk_yap(tam, cik, boy=360):
    os.makedirs(DOSYA_KUCUK, exist_ok=True)
    uz = os.path.splitext(tam)[1].lower()
    ok = False
    resim = uz in (".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp", ".heic", ".heif")
    if resim:
        try:
            from PIL import Image, ImageOps
            if uz in (".heic", ".heif"):
                try:   # iPhone fotolari (pillow-heif varsa)
                    from pillow_heif import register_heif_opener
                    register_heif_opener()
                except ImportError:
                    pass
            with Image.open(tam) as im:
                im = ImageOps.exif_transpose(im).convert("RGB")
                im.thumbnail((boy, boy))
                im.save(cik, "JPEG", quality=78 if boy <= 360 else 85)
            ok = True
        except Exception:  # noqa: BLE001
            ok = False
    if not ok and not (resim and uz not in (".heic", ".heif")) and shutil.which("ffmpeg"):   # bozuk/yarim JPG'yi ffmpeg yesil boyar
        ss = ["-ss", "1"] if uz in (".mp4", ".mov", ".mkv", ".webm", ".3gp", ".avi", ".lrf", ".m4v") else []
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *ss, "-i", tam, "-frames:v", "1",
                        "-vf", f"scale={boy}:{boy}:force_original_aspect_ratio=decrease", cik],
                       timeout=30, capture_output=True)
        ok = os.path.exists(cik) and os.path.getsize(cik) > 0
    if not ok and os.path.exists(cik):
        os.remove(cik)


@app.route("/api/dosyalar/islem", methods=["POST"])
@login_required
def api_dosya_islem():
    """{islem: klasor|ad|tasi|sil, yol, ad?, hedef?}"""
    b = request.get_json(silent=True) or {}
    try:
        with _dosya_lock:
            os.makedirs(DOSYA_DIR, exist_ok=True)
            islem = b.get("islem")
            if islem == "klasor":
                yer = _dosya_yol(b.get("yol"))
                ad = _dosya_ad(b.get("ad"))
                if os.path.exists(os.path.join(yer, ad)):
                    raise ValueError("Bu adda bir şey zaten var")
                os.makedirs(os.path.join(yer, ad))
                return jsonify(ok=True)
            tam = _dosya_yol(b.get("yol"))
            if tam == os.path.realpath(DOSYA_DIR):
                raise ValueError("Ana klasör")
            if islem in ("ad", "tasi", "sil") and os.path.ismount(tam):
                raise ValueError("Bu klasör harici diskte, adı değiştirilemez / taşınamaz / silinemez")
            if tam == os.path.join(os.path.realpath(DOSYA_DIR), KILIT_KLASOR):
                raise ValueError("Şifreli klasörün adı değiştirilemez, taşınamaz, silinemez")
            eski_rel = os.path.relpath(tam, os.path.realpath(DOSYA_DIR)).replace(os.sep, "/")
            if islem == "ad":
                ad = _dosya_ad(b.get("ad"))
                yeni = os.path.join(os.path.dirname(tam), ad)
                if os.path.exists(yeni):
                    raise ValueError("Bu adda bir şey zaten var")
                os.rename(tam, yeni)
            elif islem == "tasi":
                hedef = _dosya_yol(b.get("hedef"))
                if not os.path.isdir(hedef) or hedef == tam or hedef.startswith(tam + os.sep):
                    raise ValueError("Buraya taşınamaz")
                yeni = os.path.join(hedef, _dosya_bos_ad(hedef, os.path.basename(tam)))
                shutil.move(tam, yeni)
            elif islem == "sil":
                if os.path.isdir(tam):
                    _klasor_sifre_kontrol(b)        # Mert: klasor silerken sifre (tek dosya / fotograf haric)
                # Mert 2026-12-19: "silinenleri tutmana gerek yok" -> dogrudan silinir (eski cop klasoru de temizlenir)
                shutil.rmtree(tam) if os.path.isdir(tam) else os.remove(tam)
                shutil.rmtree(DOSYA_COP, ignore_errors=True)
            else:
                raise ValueError("Bilinmeyen işlem")
            if islem in ("ad", "tasi") and os.path.isdir(yeni):
                # iPhone otomatik yukleme linki klasorle birlikte gelsin
                yeni_rel = os.path.relpath(yeni, os.path.realpath(DOSYA_DIR)).replace(os.sep, "/")
                for yer in (DOSYA_OTO, DAV_PATH):       # FolderSync hesabi da (Mert 2026-12-27)
                    d = _load_json(yer) or {}
                    deg = False
                    for v in d.values():
                        y = v.get("yol") or ""
                        if y == eski_rel or y.startswith(eski_rel + "/"):
                            v["yol"] = yeni_rel + y[len(eski_rel):]
                            deg = True
                    if deg:
                        _save_json(yer, d)
        _dosya_boyut["t"] = 0
        return jsonify(ok=True)
    except (ValueError, OSError) as e:
        return jsonify(error=str(e)), 400


@app.route("/telefon")
@login_required
def telefon():
    """Mert'in telefonu icin ayri arayuz (2026-12-16). Disaridan Tailscale adresiyle acilir; icerigi Mert soyleyecek."""
    return render_template("telefon.html", demo=DEMO)


@app.route("/ayarlar")
@login_required
def ayarlar_sayfa():
    """Ekran seciminden acilan ayarlar: uyarilari / kurallari tikla ac-kapat (iki tablet de uyar)."""
    return render_template("ayarlar.html")


@app.route("/api/ayarlar", methods=["GET", "POST"])
@login_required
def api_ayarlar():
    if request.method == "POST":
        body = request.get_json(silent=True) or {}
        key = body.get("key")
        if key not in AYAR_KEYS:
            return jsonify({"error": "bilinmeyen ayar"}), 400
        kayit = _load_json(_ayar_path()) or {}
        kayit[key] = bool(body.get("on"))
        os.makedirs(DATA_DIR, exist_ok=True)
        _save_json(_ayar_path(), kayit)
    on = ayarlar()
    return jsonify({"on": on, "list": [{"key": k, "group": g, "name": n, "desc": t, "on": on[k]} for k, g, n, t in AYARLAR]})


@app.route("/burgaz")
@login_required
def burgaz():
    """Burgaz evindeki ikinci tabletin ekrani (sade tema). Koy ekrani (/) degismez."""
    return render_template("burgaz.html", demo=DEMO)


@app.route("/api/kuyu/tamam", methods=["POST"])
@login_required
def api_well_ack():
    """Uzun calisma uyarisini kapat (bu calisma icin; tum ekranlarda gider)."""
    dev_id = str((request.get_json(silent=True) or {}).get("id", ""))
    log = _load_json(_well_path())
    cur = log.get("cur", {})
    if dev_id in cur:
        log.setdefault("ack", {})[dev_id] = cur[dev_id]
        _save_json(_well_path(), log)
        _cache["devs"] = None
    return jsonify(ok=True)


@app.route("/api/kuyu")
@login_required
def api_well():
    log = _load_json(_well_path())
    cutoff = time.time() - WELL_KEEP_DAYS * 86400
    runs = [r for r in log.get("runs", []) if r["end"] >= cutoff]
    now = int(time.time())
    for dev_id, start in log.get("cur", {}).items():
        runs.append({"id": dev_id, "start": start, "end": now, "running": True})
    runs.sort(key=lambda r: r["start"], reverse=True)
    return jsonify(runs=runs)


# --- hidrofor raporu (Mert 2026-12-12): son 1 hafta, gun gun kac dakika calisti, kac kWh, kac TL -------------
PUMP_RUN_W = 20          # bunun ustu "calisiyor" (lamba ile ayni)
PUMP_KEEP_DAYS = 8
PUMP_MAX_GAP = 300       # iki okuma arasi bundan uzunsa (Evim kapaliydi) arayi sayma


_pump_iz = collections.deque(maxlen=120)     # teshis: guc her degistiginde (zaman, W, anahtar), ozet.json


def _pump_path():
    return os.path.join(DATA_DIR, "hidrofor.json")


def _koy_pump(devs):
    pumps = [d for d in devs if d.get("pump")]
    return next((d for d in pumps if d.get("site") == "Köy" or is_koy(d["name"])), pumps[0] if pumps else None)


def _pump_fiyat(devs):
    # koy faturasindaki tek fiyat (Mert 2026-12-27); yoksa koy analizorunun bu ayki tuketimine gore kademe
    a = _koy_analizor(devs)
    price = _prices.get(a["id"]) if a else None
    if price is None:
        ay = (_energy_log.get(a["id"], {}) if a else {}).get("month_kwh", 0) or 0
        price = TARIFF["high"] if ay > TARIFF["limit"] else TARIFF["low"]
    return price


def _pump_gunler(pts, fiyat, simdi):
    """[(zaman sn, W)] guc raporlarindan gun gun kayit. Tuya sadece deger degisince rapor eder: deger bir sonrakine kadar gecerli."""
    pts, out, calisti = sorted(pts), {}, False
    for i, (t, w) in enumerate(pts):
        son = min(pts[i + 1][0] if i + 1 < len(pts) else simdi, t + 3600)
        cal = w > PUMP_RUN_W
        ilk = cal and not calisti
        while t < son:                                   # gece yarisini asan calismayi gunlere bol
            lt = time.localtime(t)
            bitis = min(son, time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday + 1, 0, 0, 0, 0, 0, -1)))
            if cal:
                e = out.setdefault(time.strftime("%Y-%m-%d", lt), {"sec": 0, "wh": 0.0, "tl": 0.0, "starts": 0, "max_w": 0})
                e["sec"] = int(e["sec"] + bitis - t)
                e["wh"] = round(e["wh"] + w * (bitis - t) / 3600, 2)
                e["tl"] = round(e["wh"] / 1000 * fiyat, 3)
                e["starts"] += ilk
                e["max_w"] = int(max(e["max_w"], w))
                ilk = False
            t = bitis
        calisti = cal
    return out


_pump_lock = threading.Lock()
_pump_onarim = {"durum": None}


def _pump_onar(p, fiyat):
    """Silinen gunleri geri getir (acilista bir kez): gece yedekleri + Tuya'nin 7 gunluk guc kayitlari. Gun basina uzun olan kalir."""
    simdi, kaynak, kuyu = time.time(), [], {}
    iz = _pump_onarim
    try:
        kls = YEDEK.klasor()
        for f in YEDEK.liste()[-8:]:
            with zipfile.ZipFile(os.path.join(kls, f)) as z:
                ad = next((n for n in z.namelist() if n.endswith("veri/hidrofor.json")), None)
                if ad:
                    kaynak.append(json.loads(z.read(ad)).get("days") or {})
                ad = next((n for n in z.namelist() if n.endswith("veri/kuyu.json")), None)
                for x in json.loads(z.read(ad)).get("runs", []) if ad else []:     # ayni hata kuyu kaydini da silmis olabilir
                    kuyu[(x["id"], x["start"])] = x
        iz["yedek"] = [{k: v.get("sec") for k, v in x.items()} for x in kaynak]
    except Exception as e:  # noqa: BLE001
        iz["yedek_hata"] = str(e)[:100]
    if kuyu:
        with _well_lock:
            log = _load_json(_well_path())
            for x in log.get("runs", []):
                kuyu[(x["id"], x["start"])] = x
            iz["kuyu"] = [len(log.get("runs", [])), len(kuyu)]
            log["runs"] = sorted((x for x in kuyu.values() if x["end"] >= simdi - WELL_KEEP_DAYS * 86400), key=lambda x: x["end"])
            _save_json(_well_path(), log)
    pts, son = {}, int(simdi * 1000)
    try:
        for _ in range(30):
            logs = cloud.report_logs(p["id"], "cur_power", int((simdi - 7 * 86400) * 1000), son)
            yeni = {int(x["event_time"]): float(x["value"]) / 10 for x in logs if x.get("value") not in (None, "")}
            if not set(yeni) - set(pts):
                break
            pts.update(yeni)
            son = min(yeni) - 1
            time.sleep(1)
    except Exception as e:  # noqa: BLE001
        iz["tuya_hata"] = str(e)[:100]
    iz["tuya"] = len(pts)
    if pts:
        kaynak.append(_pump_gunler([(t / 1000, w) for t, w in pts.items()], fiyat, simdi))
        iz["tuya_gunler"] = kaynak[-1]
    esik = time.strftime("%Y-%m-%d", time.localtime(simdi - PUMP_KEEP_DAYS * 86400))
    with _pump_lock:
        log = _load_json(_pump_path())
        days = log.setdefault("days", {})
        for k in kaynak:
            for g, e in k.items():
                if g >= esik and (g not in days or e.get("sec", 0) > days[g].get("sec", 0)):
                    days[g] = e
        _save_json(_pump_path(), log)
    iz["durum"] = "bitti"


def track_pump(devs, now):
    """Hidroforun cektigi gucten gunluk calisma suresi, kWh ve TL. Iki okuma arasi ortalama guc x sure."""
    with _pump_lock:
        p = _track_pump(devs, now)
        baslat = p and not DEMO and _pump_onarim["durum"] is None
        if baslat:
            _pump_onarim["durum"] = "basladi"
    if baslat:
        threading.Thread(target=_pump_onar, args=(p, _pump_fiyat(devs)), daemon=True).start()


def _track_pump(devs, now):
    p = _koy_pump(devs)
    if not p:
        return
    if SL is not None:
        SL.izle = p["id"]
    w = p.get("power") if p.get("online") else 0
    if not isinstance(w, (int, float)):
        return
    log = _load_json(_pump_path())
    last = log.get("last") or {}
    days = log.get("days") or {}
    day = time.strftime("%Y-%m-%d", time.localtime(now))
    if not _pump_iz or _pump_iz[-1][1:] != (w, bool(p.get("on"))):
        _pump_iz.append((int(now), w, bool(p.get("on"))))
    running = w > PUMP_RUN_W
    lt, lw = last.get("t"), last.get("w")
    if lt and isinstance(lw, (int, float)) and 0 < now - lt <= PUMP_MAX_GAP:
        dt = now - lt
        e = days.setdefault(day, {"sec": 0, "wh": 0.0, "tl": 0.0, "starts": 0, "max_w": 0})
        wh = (lw + w) / 2 * dt / 3600
        e["wh"] = round(e["wh"] + wh, 2)
        e["tl"] = round(e.get("tl", 0) + wh / 1000 * _pump_fiyat(devs), 3)
        if running or lw > PUMP_RUN_W:
            e["sec"] = int(e["sec"] + dt)
        if running and not last.get("run"):
            e["starts"] = e.get("starts", 0) + 1
        e["max_w"] = int(max(e.get("max_w", 0), w))
    cutoff = time.strftime("%Y-%m-%d", time.localtime(now - PUMP_KEEP_DAYS * 86400))
    days = {k: v for k, v in days.items() if k >= cutoff}
    os.makedirs(DATA_DIR, exist_ok=True)
    # ekran koruyucu icin: 100 W ustu ne zamandan beri (Mert 2026-12-12)
    since = (last.get("since100") or int(now)) if w > 100 else None
    if since:
        p["pump_since"] = since
    _save_json(_pump_path(), {"name": p["name"], "days": days,
                              "last": {"t": int(now), "w": w, "run": running, "since100": since}})
    return p


def _pump_satir():
    log = _load_json(_pump_path())
    days = log.get("days") or {}
    now = time.time()
    rows = []
    for i in range(7):
        k = time.strftime("%Y-%m-%d", time.localtime(now - i * 86400))
        e = days.get(k) or {}
        rows.append({"day": k, "sec": e.get("sec", 0), "kwh": round(e.get("wh", 0) / 1000, 3),
                     "tl": round(e.get("tl", 0), 2), "starts": e.get("starts", 0), "has": bool(e)})
    return rows, log


@app.route("/api/hidrofor-rapor")
@login_required
def api_pump_report():
    """Son 7 gun, gun gun (Mert: bir aya gerek yok, kuyu gibi son 1 hafta)."""
    rows, log = _pump_satir()
    days = log.get("days") or {}
    tot = {"sec": sum(r["sec"] for r in rows), "kwh": round(sum(r["kwh"] for r in rows), 2),
           "tl": round(sum(r["tl"] for r in rows), 2), "starts": sum(r["starts"] for r in rows)}
    return jsonify(name=log.get("name"), rows=rows, total=tot, since=min(days) if days else None)


# --- iklimlendirme: kumanda merkezindeki klima + koy ev sicakligina gore termostat ----
AC_WORDS = ("klima", "air", "condition", "split")
IR_HUB_CATS = ("wnykq", "hwktwkq", "wsdykq", "qt")
AC_MODES = {"cool": 0, "heat": 1}
AC_HYST = 0.5            # hedefin +-0.5 derece etrafinda ac/kapa (surekli ac-kapa olmasin)
AC_MIN_GAP = 180         # iki otomatik komut arasi en az 3 dk
_ac_lock = threading.Lock()
_ac_cache = {"time": 0, "list": None, "error": None}


def _klima_path():
    return os.path.join(DATA_DIR, "klima.json")


def klima_settings():
    st = _load_json(_klima_path())
    st.setdefault("enabled", False)        # Mert acarsa termostat devrede
    st.setdefault("mode", "heat")          # heat = kis (isitma), cool = yaz (sogutma)
    st.setdefault("target", 22.0)
    st.setdefault("sensor", None)          # sicaklik okunacak cihaz id
    st.setdefault("remote", None)          # {"hub":..., "remote_id":...}
    st.setdefault("ac_on", False)          # klimaya en son ne gonderdik (IR geri bildirim vermez)
    st.setdefault("last_cmd", 0)
    st.setdefault("log", [])
    return st


def klima_save(st):
    os.makedirs(DATA_DIR, exist_ok=True)
    st["log"] = st.get("log", [])[-30:]
    _save_json(_klima_path(), st)


def ac_remotes(force=False):
    """Kumanda merkezlerindeki klima kumandalari: [{hub, hub_name, remote_id, name, kind, keys}]"""
    if DEMO:
        return [{"hub": "d8", "hub_name": "Köy IR Kumanda", "remote_id": "ac1", "name": "Klima", "kind": "std", "keys": []},
                {"hub": "d9", "hub_name": "Ev RF Kumanda", "remote_id": "ac2", "name": "Burgaz klima", "kind": "std", "keys": []}]
    if not force and _ac_cache["list"] is not None and time.time() - _ac_cache["time"] < 600:
        return _ac_cache["list"]
    out, err = [], None
    devs = get_devices()
    hubs = [d for d in devs if d["category"] in IR_HUB_CATS
            or any(w in lower_tr(d["name"]) for w in ("kumanda", " ir", "ir ", "rf ", " rf"))
            and not d["category"].startswith("infrared")]
    for d in hubs:
        try:
            for r in cloud.hub_remotes(d["id"]):
                name = r.get("remote_name", "") or ""
                is_ac = str(r.get("category_id")) == "5" or any(w in lower_tr(name) for w in AC_WORDS)
                if not is_ac:
                    continue
                item = {"hub": d["id"], "hub_name": d["name"], "remote_id": r.get("remote_id"), "name": name or "Klima",
                        "kind": "std", "keys": [], "raw_category": r.get("category_id")}
                try:   # ogrenilmis (DIY) kumanda mi? tuslari varsa onlari kullan
                    codes = cloud.request("GET", f"/v1.0/infrareds/{d['id']}/remotes/{item['remote_id']}/learning-codes") or []
                    if codes:
                        item["kind"] = "learned"
                        item["keys"] = [{"name": c.get("name") or c.get("key_name") or "Tuş", "code": c.get("code")} for c in codes]
                except Exception:  # noqa: BLE001
                    pass
                out.append(item)
        except Exception as e:  # noqa: BLE001
            err = str(e)
    # Smart Life'ta kumanda merkezine eklenen klima ayri bir cihaz olarak da gorunur (kategori infrared_ac).
    # Listede yoksa: hangi kumanda merkezine bagli oldugunu klima durumunu sorarak bul.
    known = {r["remote_id"] for r in out}
    for d in devs:
        if d["id"] in known or not (d["category"].startswith("infrared_ac")
                                     or (d["category"].startswith("infrared") and any(w in lower_tr(d["name"]) for w in AC_WORDS))):
            continue
        for h in hubs:
            try:
                cloud.ac_status(h["id"], d["id"])
            except Exception as e:  # noqa: BLE001
                err = err or f"{d['name']}: {e}"
                continue
            out.append({"hub": h["id"], "hub_name": h["name"], "remote_id": d["id"], "name": d["name"], "kind": "std", "keys": []})
            break
    _ac_cache.update(time=time.time(), list=out, error=None if out else err)
    return out


def _pick_remote(st):
    rems = ac_remotes()
    want = st.get("remote") or {}
    for r in rems:
        if r["hub"] == want.get("hub") and r["remote_id"] == want.get("remote_id"):
            return r
    # secilmediyse adinda "koy" gecen klima (Burgaz klimasi da listede olabilir)
    return next((r for r in rems if "köy" in lower_tr(r["name"]) or "koy" in lower_tr(r["name"])), rems[0] if rems else None)


def _learned_key(rem, kind, temp=None):
    words = {"heat": ("sıcak", "sicak", "ısıt", "isit", "heat", "kış", "kis"),
             "cool": ("soğuk", "soguk", "soğut", "sogut", "cool", "yaz"),
             "on": ("aç", "ac", "açma", "on", "başlat", "baslat"),
             "off": ("kapat", "kapa", "off", "güç", "guc", "power", "aç/kapa"),
             "toggle": ("güç", "guc", "power", "aç/kapa", "ac/kapa", "açkapa")}[kind]
    hits = [k for k in rem["keys"] if any(w in re.findall(r"\w+", lower_tr(k["name"])) or (len(w) > 3 and w in lower_tr(k["name"]))
                                         for w in words)]
    if kind == "on":   # "Aç/Kapa" gibi tuslar degil, sadece "aç"
        hits = [k for k in hits if not any(w in lower_tr(k["name"]) for w in ("kapa", "off"))]
    if temp is not None:   # "Soğuk 22" gibi dereceli tus varsa onu sec
        exact = [k for k in hits if str(int(temp)) in re.findall(r"\d+", k["name"])]
        if exact:
            return exact[0]
    return hits[0] if hits else None


def _ac_std(rem, st, power, mode):
    """Marka sablonlu (standart) klima: kapaliysa once tek 'ac' tusu, sonra mod + derece."""
    if power:
        temp = max(16, min(30, st["target"]))
        was_off = not st.get("ac_on")
        if was_off:
            # Bazi klimalar tam ayar sinyaliyle acilmiyor: once tek "ac" tusu, sonra mod + derece
            try:
                cloud.ac_command(rem["hub"], rem["remote_id"], "power", 1)
                time.sleep(1.5)
            except Exception:  # noqa: BLE001
                pass
        cloud.ac_scene(rem["hub"], rem["remote_id"], 1, AC_MODES[mode], temp, 0)
    else:
        try:   # Smart Life'taki "Switch" tusu gibi tek kapat sinyali
            cloud.ac_command(rem["hub"], rem["remote_id"], "power", 0)
        except Exception:  # noqa: BLE001
            cloud.ac_scene(rem["hub"], rem["remote_id"], 0, None, None, None)


def ac_send(st, power, why):
    """Klimaya komut gonder. power True ise st['mode'] ve st['target'] ile acar."""
    # Mert 2026-12-12: koy klimasi Tuya Smart Tikla-Calistir senaryolariyla ("köy kliması 22 derece soğuk çalıştır",
    # "köy klima 29 derece sıcak çalıştır"; kapatma icin adinda kapat/off gecen senaryo). Derece senaryonun icinde.
    sc = (koy_klima_scene(st.get("mode", "heat")) or koy_klima_scene("on")) if power else koy_klima_scene("off")
    if not sc and not power and any(koy_klima_scene(k) for k in ("cool", "heat")):
        raise TuyaError("Kapatma senaryosu yok: Tuya Smart'ta 'Köy klima kapat' adlı bir Tıkla-Çalıştır ekleyin")
    if sc and not DEMO:
        run_scene(sc)
        st["ac_on"] = bool(power)
        st["last_cmd"] = int(time.time())
        st.setdefault("log", []).append({"t": int(time.time()), "on": bool(power), "mode": st.get("mode", "heat"),
                                         "why": why, "how": "senaryo"})
        return
    rem = _pick_remote(st)
    if not rem:
        raise TuyaError("Kumanda merkezinde klima bulunamadı")
    mode = st.get("mode", "heat")
    if not DEMO:
        off_key = _learned_key(rem, "off") if rem["kind"] != "std" else None
        if rem["kind"] != "std" and not (not power and off_key):
            # Burgaz klimasi: acma standart sinyalle calisiyor, kapatma ogrenilmis "Kapat" tusuyla
            # (Mert 2026-12-05). Ogrenilmis kapat tusu yoksa standart sinyal, o da olmazsa tuslar.
            try:
                _ac_std(rem, st, power, mode)
                rem = None
            except Exception:  # noqa: BLE001
                pass
        if rem is None:
            pass
        elif rem["kind"] == "std":
            _ac_std(rem, st, power, mode)
        else:
            temp = st.get("target")
            if power:
                k = _learned_key(rem, mode, temp) or _learned_key(rem, "on", temp) or _learned_key(rem, "toggle")
            else:
                k = _learned_key(rem, "off")
            if k:
                cloud.hub_send_learned(rem["hub"], rem["remote_id"], k["code"])
            else:
                # ogrenilmis tuslarda yoksa markali (standart) klima sinyalini dene
                try:
                    if power:
                        cloud.ac_scene(rem["hub"], rem["remote_id"], 1, AC_MODES[mode], max(16, min(30, temp or 22)), 0)
                    else:
                        cloud.ac_scene(rem["hub"], rem["remote_id"], 0, None, None, None)
                except Exception as e:  # noqa: BLE001
                    names = ", ".join(x["name"] for x in rem["keys"]) or "yok"
                    raise TuyaError(f"Klimada '{'aç' if power else 'kapat'}' tuşu bulunamadı. Kumandadaki tuşlar: {names}") from e
    st["ac_on"] = bool(power)
    st["last_cmd"] = int(time.time())
    st.setdefault("log", []).append({"t": int(time.time()), "on": bool(power), "mode": mode, "why": why})


def klima_sensor_temp(st, devs=None):
    devs = devs if devs is not None else get_devices()
    temps = [d for d in devs if isinstance(d.get("temp"), (int, float))]
    sid = st.get("sensor")
    d = next((x for x in temps if x["id"] == sid), None)
    if d is None:   # secilmediyse adinda "koy" gecen ilk sicaklik sensoru
        d = next((x for x in temps if "köy" in lower_tr(x["name"]) or "koy" in lower_tr(x["name"])), None)
    return d


def klima_tick():
    """Dakikada bir: Mert klimayi 'acik' yaptiysa koy ev sicakligina gore klimayi ac/kapa."""
    with _ac_lock:
        st = klima_settings()
        if True:   # Mert 2026-12-12: koyde otomatik termostat kaldirildi, sadece Soguk/Sicak/Kapat senaryo dugmeleri
            return
        d = klima_sensor_temp(st)
        if not d or not d["online"]:
            return
        t, tgt, now = d["temp"], float(st["target"]), time.time()
        if now - st.get("last_cmd", 0) < AC_MIN_GAP:
            return
        if st["mode"] == "heat":
            want = True if t <= tgt - AC_HYST else False if t >= tgt + AC_HYST else None
        else:
            want = True if t >= tgt + AC_HYST else False if t <= tgt - AC_HYST else None
        if want is None or want == st["ac_on"]:
            return
        try:
            ac_send(st, want, f"oda {t:.1f}°, hedef {tgt:.1f}°")
        except Exception as e:  # noqa: BLE001
            st["error"] = str(e)
        else:
            st.pop("error", None)
        klima_save(st)


@app.route("/api/klima", methods=["GET", "POST"])
@login_required
def api_klima():
    with _ac_lock:
        st = klima_settings()
        if request.method == "POST":
            data = request.get_json(force=True) or {}
            was_enabled = st["enabled"]
            if data.get("mode") in AC_MODES:
                st["mode"] = data["mode"]
            if isinstance(data.get("target"), (int, float)):
                st["target"] = max(10.0, min(32.0, round(float(data["target"]) * 2) / 2))
            if "sensor" in data:
                st["sensor"] = data["sensor"] or None
            if isinstance(data.get("remote"), dict):
                st["remote"] = {"hub": data["remote"].get("hub"), "remote_id": data["remote"].get("remote_id")}
            if "enabled" in data:
                st["enabled"] = bool(data["enabled"])
            try:
                if data.get("run") in ("cool", "heat", "off"):   # elle: senaryoyu hemen calistir
                    if data["run"] != "off":
                        st["mode"] = data["run"]
                    ac_send(st, data["run"] != "off", "elle başlatıldı" if data["run"] != "off" else "elle kapatıldı")
                    klima_bildir("koy", data["run"], "Köy ekranından")
                elif was_enabled and not st["enabled"]:
                    ac_send(st, False, "elle kapatıldı")      # Mert kapattiysa klimayi da kapat
                elif st["enabled"] and not was_enabled:
                    st["last_cmd"], st["ac_on"] = 0, False    # hemen degerlendir
                elif st["enabled"] and st["ac_on"] and ("mode" in data or "target" in data):
                    ac_send(st, True, "ayar değişti")        # calisirken mod/derece degistiyse klimaya bildir
                elif st["enabled"]:
                    st["last_cmd"] = 0
                st.pop("error", None)
            except Exception as e:  # noqa: BLE001
                st["error"] = str(e)
            klima_save(st)
    if request.method == "POST":
        klima_tick()
        st = klima_settings()
    devs = get_devices()
    d = klima_sensor_temp(st, devs)
    scenes = {k: koy_klima_scene(k) for k in ("cool", "heat", "off")}
    try:   # senaryo varsa IR kumanda listesini sorma (gelistirici API kotasi harcanmasin)
        rems = [] if (scenes["cool"] or scenes["heat"]) else ac_remotes()
    except Exception as e:  # noqa: BLE001
        rems, st["error"] = [], str(e)
    return jsonify(
        scenes={k: ({"name": v["name"], "temp": _scene_temp(v)} if v else None) for k, v in scenes.items()},
        enabled=st["enabled"], mode=st["mode"], target=st["target"], ac_on=st["ac_on"], error=st.get("error"),
        sensor=d["id"] if d else None, temp=d["temp"] if d else None, sensor_name=d["name"] if d else None,
        sensors=[{"id": x["id"], "name": x["name"]} for x in devs if isinstance(x.get("temp"), (int, float))],
        remotes=[{"hub": r["hub"], "remote_id": r["remote_id"], "name": r["name"], "hub_name": r["hub_name"], "kind": r["kind"],
                  "keys": [k["name"] for k in r["keys"]]} for r in rems],
        remote=(lambda r: {"hub": r["hub"], "remote_id": r["remote_id"]} if r else None)(_pick_remote(st) if rems else None),
        log=st.get("log", [])[-8:][::-1], remote_error=None if (scenes["cool"] or scenes["heat"]) else _ac_cache.get("error"))


# --- Burgaz klimasi: Ev RF Kumanda icindeki IR klima (elle ac/kapa, mod, derece) ----------
def _bz_klima_path():
    return os.path.join(DATA_DIR, "burgaz_klima.json")


def burgaz_remote():
    rems = [r for r in ac_remotes() if not is_koy(r["name"], r["hub_name"])]
    return (next((r for r in rems if "burgaz" in lower_tr(r["name"] + " " + r["hub_name"])), None)
            or next((r for r in rems if "ev" in re.findall(r"\w+", lower_tr(r["hub_name"]))), None)
            or (rems[0] if rems else None))


_scene_cache = {"t": 0, "list": []}


def find_scene(*groups, koy=False):
    """Tuya Smart 'Tikla ve Calistir' senaryosu: her gruptaki kelimelerden biri adinda kelime olarak gecmeli (koy haric).
    Mert 2026-12-10: 'Ev dış kapı aç', 'Burgaz Garaj aç', 'Burgaz klima on/off' senaryolari direkt calisiyor."""
    if SL is None or not SL.active:
        return None
    if time.time() - _scene_cache["t"] > 600 or not _scene_cache["list"]:
        try:
            _scene_cache.update(t=time.time(), list=SL.scenes())
        except Exception:  # noqa: BLE001
            return None
    # kapali (devre disi) senaryolari atla; koy disi aramada adinda "burgaz" gecenler once
    lst = sorted((x for x in _scene_cache["list"] if x.get("enabled", True) is not False),
                 key=lambda x: 0 if "burgaz" in lower_tr(x["name"]) else 1)
    for sc in lst:
        if is_koy(sc["name"]) != koy:   # koy=True: sadece adinda koy gecenler
            continue
        ws = re.split(r"[^0-9a-zçğıöşü]+", lower_tr(sc["name"]))
        if all(any(w in ws for w in g) for g in groups):
            return sc
    return None


KOY_KLIMA_WORDS = {
    "cool": ("soğuk", "soguk", "soğut", "sogut", "soğutma", "cool", "yaz"),
    "heat": ("sıcak", "sicak", "ısıt", "isit", "ısıtma", "heat", "kış", "kis"),
    "off": ("kapat", "kapa", "off", "durdur", "kapalı"),
    "on": ("on", "aç", "ac", "başlat", "baslat", "çalıştır", "calistir"),
}


def koy_klima_scene(kind):
    """Koy klimasi senaryosu: adinda koy + 'klim...' (klima/kliması) + tur kelimesi (soğuk / sıcak / kapat / aç)."""
    if SL is None or not SL.active:
        return None
    if time.time() - _scene_cache["t"] > 600 or not _scene_cache["list"]:
        try:
            _scene_cache.update(t=time.time(), list=SL.scenes())
        except Exception:  # noqa: BLE001
            return None
    for sc in _scene_cache["list"]:
        if not is_koy(sc["name"]):
            continue
        ws = re.split(r"[^0-9a-zçğıöşü]+", lower_tr(sc["name"]))
        if not any(w.startswith("klim") for w in ws) or not any(w in ws for w in KOY_KLIMA_WORDS[kind]):
            continue
        if kind == "on" and any(w in ws for w in KOY_KLIMA_WORDS["off"]):
            continue
        return sc
    return None


def _scene_temp(sc):
    m = re.search(r"(\d{2})", (sc or {}).get("name", ""))
    return int(m.group(1)) if m else None


def run_scene(sc):
    SL.run_scene(sc["home"], sc["id"])


@app.route("/api/burgaz/klima", methods=["GET", "POST"])
@login_required
def api_burgaz_klima():
    st = {"on": False, "mode": "cool", "temp": 22}
    st.update(_load_json(_bz_klima_path()) or {})
    sc_on, sc_off = find_scene(("klima",), ("on", "aç", "ac")), find_scene(("klima",), ("off", "kapat", "kapa"))
    if sc_on and sc_off:   # Tuya Smart senaryolariyla ac/kapa (gelistirici IR servisi gerekmez)
        if request.method == "POST":
            data = request.get_json(force=True) or {}
            if data.get("mode") in AC_MODES:
                st["mode"] = data["mode"]
            if isinstance(data.get("temp"), (int, float)):
                st["temp"] = int(max(16, min(30, round(data["temp"]))))
            if "on" in data:
                try:
                    run_scene(sc_on if data["on"] else sc_off)
                except Exception as e:  # noqa: BLE001
                    return jsonify(error=f"Senaryo çalışmadı: {e}", **st), 502
                st["on"] = bool(data["on"])
                klima_bildir("ev", "on" if data["on"] else "off", "Burgaz ekranından")
            os.makedirs(DATA_DIR, exist_ok=True)
            _save_json(_bz_klima_path(), st)
        return jsonify(name="Burgaz klima", hub=f"Senaryo: {sc_on['name']} / {sc_off['name']}", kind="senaryo", scene=True,
                       ran=(sc_on if st.get("on") else sc_off)["name"] if request.method == "POST" else None, **st)
    try:
        rem = burgaz_remote()
    except Exception as e:  # noqa: BLE001
        return jsonify(error=f"Klima kumandası okunamadı: {e}", **st), 502
    if not rem:
        return jsonify(error="Ev RF Kumanda içinde klima bulunamadı", **st), 404
    if request.method == "POST":
        data = request.get_json(force=True) or {}
        was_on = bool(st.get("on"))
        if data.get("mode") in AC_MODES:
            st["mode"] = data["mode"]
        if isinstance(data.get("temp"), (int, float)):
            st["temp"] = int(max(16, min(30, round(data["temp"]))))
        if "on" in data:
            st["on"] = bool(data["on"])
        try:
            tmp = {"remote": {"hub": rem["hub"], "remote_id": rem["remote_id"]}, "mode": st["mode"], "target": st["temp"],
                   "ac_on": was_on}
            with _ac_lock:
                ac_send(tmp, st["on"], "Burgaz ekranı")
        except Exception as e:  # noqa: BLE001
            return jsonify(error=f"Klimaya sinyal gönderilemedi: {e}", **st), 502
        os.makedirs(DATA_DIR, exist_ok=True)
        _save_json(_bz_klima_path(), st)
    elif not DEMO:
        try:   # Tuya'nin hatirladigi son durum (kumandadan gonderilen son komut)
            a = cloud.ac_status(rem["hub"], rem["remote_id"]) or {}
            if "power" in a:
                st["on"] = str(a["power"]) in ("1", "True", "true")
            if str(a.get("mode")) in ("0", "1"):
                st["mode"] = "cool" if str(a["mode"]) == "0" else "heat"
            if isinstance(a.get("temp"), (int, float)) or str(a.get("temp", "")).isdigit():
                st["temp"] = int(a["temp"])
        except Exception:  # noqa: BLE001
            pass
    return jsonify(name=rem["name"], hub=rem["hub_name"], kind=rem["kind"], **st)


# --- dis hava: Luleburgaz anlik (Open-Meteo, anahtar gerekmez), 10 dk onbellek ----
WEATHER_PLACE = ("Lüleburgaz", 41.4039, 27.3567)
_weather = {"time": 0, "data": None}
HAVA_PATH = os.path.join(DATA_DIR, "hava.json")


@app.route("/api/hava")
@login_required
def api_weather():
    hata = hava_guncelle()
    if _weather["data"] is None:   # yeni acildi: ilk cevap gelene kadar diskteki son hava (en cok 3 saatlik); ekranda bos kalmasin
        e = _load_json(HAVA_PATH) or {}
        if e.get("data") and time.time() - e.get("time", 0) < 3 * 3600:
            return jsonify(e["data"])
        return jsonify(error=f"Hava durumu alınamadı: {hata}"), 502
    return jsonify(_weather["data"])


def hava_guncelle():
    """10 dk'dan eskiyse Open-Meteo'dan yenile (hata olursa dakikada bir dener). Hata metnini dondurur."""
    if _weather["data"] is not None and time.time() - _weather["time"] <= 600:
        return None
    if time.time() - _weather.get("denedi", 0) < 60:
        return _weather.get("hata")
    _weather["denedi"] = time.time()
    if True:
        name, lat, lon = WEATHER_PLACE
        try:
            import requests
            r = requests.get("https://api.open-meteo.com/v1/forecast", timeout=10, params={
                "latitude": lat, "longitude": lon, "timezone": "Europe/Istanbul",
                "current": "temperature_2m,relative_humidity_2m,weather_code,is_day",
                "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max,wind_speed_10m_max,"
                         "precipitation_sum,snowfall_sum,wind_gusts_10m_max",
                "forecast_days": 7}).json()
            dl = r.get("daily") or {}
            n = len(dl.get("time", []))
            ek = lambda k: (dl.get(k) or [None] * n) + [None] * n   # noqa: E731  (eski cevapta olmayabilir)
            days = [{"date": dt, "code": c, "max": mx, "min": mn, "rain": pr, "wind": w, "mm": mm, "snow": sn, "gust": g}
                    for dt, c, mx, mn, pr, w, mm, sn, g in zip(
                dl.get("time", []), dl.get("weather_code", []), dl.get("temperature_2m_max", []), dl.get("temperature_2m_min", []),
                dl.get("precipitation_probability_max", []), dl.get("wind_speed_10m_max", []),
                ek("precipitation_sum"), ek("snowfall_sum"), ek("wind_gusts_10m_max"))]
            r = r["current"]
            _weather["data"] = {"place": name, "temp": r["temperature_2m"], "hum": r.get("relative_humidity_2m"),
                                "code": r.get("weather_code"), "day": r.get("is_day", 1), "days": days}
            _weather["time"] = time.time()
            _weather["hata"] = None
            _save_json(HAVA_PATH, {"time": _weather["time"], "data": _weather["data"]})
        except Exception as e:  # noqa: BLE001
            _weather["hata"] = str(e)
        return _weather.get("hata")


# --- hareket sensorleri: en son ne zaman hareket gordu (Tuya gecmisinden) ----
_lastseen = {"time": 0, "data": None}
LASTSEEN_HIDE = ("wc", "tuvalet", "balkon")
BIRD_WORDS = ("kanarya",)   # Mert istegi: kanarya kamerasinda 4 gun hareket yoksa uyar
CAM_MOTION_CODES = "movement_detect_pic,human_detect_pic,alarm_message,initiative_message"   # Mert istegi: WC sensoru listede olmasin


def _motion_code(dev_status):
    st = {x["code"]: x["value"] for x in dev_status}
    for code in ("pir", "presence_state", "motion_state", "human_motion_state"):
        if code in st:
            return code
    return None


MOTION_ANY = "pir,presence_state,motion_state,human_motion_state"


def _is_motion(code, value):
    if code == CAM_MOTION_CODES or code in CAM_MOTION_CODES.split(","):
        return value not in (None, "", "0")
    if code == "pir":
        return value == "pir"
    if code in ("presence_state", "human_motion_state"):
        return value not in ("none", None, "")
    return value in (True, "true", "1", 1)


def _lastseen_path():
    return os.path.join(DATA_DIR, "hareket.json")


def motion_last_seen():
    try:
        with open(_lastseen_path()) as f:
            saved = json.load(f)
    except (OSError, ValueError):
        saved = {}
    raw = DEMO_DEVICES if DEMO else _fill_empty_status(tuya_raw())
    now_ms = int(time.time() * 1000)
    out = []
    for dev in raw:
        code = _motion_code(dev.get("status", []))
        # sadece kanarya KAMERASI (derece sensorleri vb. degil)
        is_cam = dev.get("category") == "sp" or any(x.get("code") in CAM_MOTION_CODES.split(",") for x in dev.get("status", []))
        bird = is_cam and any(w in lower_tr(dev.get("name", "")) for w in BIRD_WORDS)
        if bird and not code:   # kanarya kamerasi: hareket / insan algilama resimleri ve alarm mesajlari
            code = CAM_MOTION_CODES
        nm = lower_tr(dev.get("name", ""))
        if not code and not is_cam and (dev.get("category") == "pir" or "insan" in nm or "presence" in nm):
            # durumu bos gelen hareket sensoru (koy ev ici insan sensoru): olasi tum kodlarla gecmise bak
            code = MOTION_ANY
        if not code or any(w in lower_tr(dev.get("name", "")) for w in LASTSEEN_HIDE):
            continue
        did, last, err = dev["id"], saved.get(dev["id"]), None
        if DEMO:
            last = int(time.time()) - (5 * 86400 if bird else random.randint(60, 90000))
        else:
            # once son 2 saat, yoksa son 1 gun, yoksa son 7 gun (Tuya en fazla 7 gun tutar)
            for hours in (2, 24, 24 * 7):
                try:
                    logs = cloud.report_logs(did, code, now_ms - hours * 3600 * 1000, now_ms)
                except Exception as e:  # noqa: BLE001
                    err = str(e)
                    break
                hits = [int(x.get("event_time", 0)) // 1000 for x in logs
                        if _is_motion(x.get("code") or code if code == MOTION_ANY else code, x.get("value"))]
                if hits:
                    last = max(last or 0, max(hits))
                    break
        if did in _last_motion:   # Evim'in kendi gordugu (daha taze olabilir)
            last = max(last or 0, int(_last_motion[did]))
        if last:
            saved[did] = last
        out.append({"id": did, "name": dev.get("name", "Sensör"), "online": dev.get("online", False),
                    "last": last, "error": err, "bird": bird})
    try:
        os.makedirs(DATA_DIR, exist_ok=True)
        with open(_lastseen_path(), "w") as f:
            json.dump(saved, f)
    except OSError:
        pass
    out.sort(key=lambda x: -(x["last"] or 0))
    return out


@app.route("/api/son-hareket")
@login_required
def api_last_seen():
    if _lastseen["data"] is None or time.time() - _lastseen["time"] > 300:
        try:
            _lastseen["data"] = motion_last_seen()
            _lastseen["time"] = time.time()
        except Exception as e:  # noqa: BLE001
            if _lastseen["data"] is None:
                return jsonify(sensors=[], error=str(e))
    # Evim'in o an gordugu hareketle tazele
    data = []
    for x in _lastseen["data"]:
        x = dict(x)
        if x["id"] in _last_motion:
            x["last"] = max(x["last"] or 0, int(_last_motion[x["id"]]))
        data.append(x)
    data.sort(key=lambda x: -(x["last"] or 0))
    return jsonify(sensors=data)


# --- evden ayrilma: 15 dk sonra Isiklar menusundeki isiklari kapat -------------
LEAVE_SECONDS = 15 * 60
# Her ev icin ayri geri sayim: koy ekrani 15 dk, Burgaz ekrani 10 dk (Mert istegi). Biri digerini etkilemez.
LEAVE_SITE_SECONDS = {"koy": LEAVE_SECONDS, "burgaz": 10 * 60}
_leaves = {k: {"end": None, "ids": [], "timer": None, "done": None} for k in LEAVE_SITE_SECONDS}
_leave = _leaves["koy"]
_leave_lock = threading.Lock()


def _leave_fire(site="koy"):
    lv = _leaves[site]
    with _leave_lock:
        ids, lv["end"], lv["timer"] = list(lv["ids"]), None, None
    n = 0
    try:
        devs = {d["id"]: d for d in get_devices(force=True)}
        for i in ids:
            d = devs.get(i)
            if not d or not d.get("online"):
                continue
            if d.get("gangs"):
                for g in d["gangs"]:
                    if g["on"]:
                        send_command(i, g["code"], False); n += 1
            elif d.get("on") and d.get("switch_code"):
                send_command(i, d["switch_code"], False); n += 1
    except Exception:  # noqa: BLE001
        pass
    lv["done"] = {"time": int(time.time()), "count": n}


def leave_info(site="koy"):
    lv = _leaves[site]
    return {"end": lv["end"], "done": lv["done"], "seconds": LEAVE_SITE_SECONDS[site]}


def leave_running():
    return any(lv["end"] for lv in _leaves.values())


@app.route("/api/ayrilis", methods=["POST"])
@login_required
def api_leave():
    data = request.get_json(force=True) or {}
    site = data.get("ev") if data.get("ev") in _leaves else "koy"
    lv, secs = _leaves[site], LEAVE_SITE_SECONDS[site]
    with _leave_lock:
        if lv["timer"]:
            lv["timer"].cancel()
            lv["timer"] = None
        lv["end"] = None
        if data.get("action") == "start":
            lv["ids"] = [str(x) for x in data.get("ids", [])]
            lv["end"] = int(time.time()) + secs
            lv["done"] = None
            t = threading.Timer(secs, _leave_fire, args=(site,))
            t.daemon = True
            t.start()
            lv["timer"] = t
    return jsonify(leave_info(site))


# --- gram altin (24 ayar) fiyati ---------------------------------------------
_gold = {"time": 0, "data": None}


def _tr_num(v):
    """'3.021,45' / '%0,45' / 3021.45 -> float"""
    if isinstance(v, (int, float)):
        return float(v)
    t = str(v).replace("%", "").replace("₺", "").strip()
    if "," in t:
        t = t.replace(".", "").replace(",", ".")
    return float(t)


def fetch_gold():
    import requests
    # 1) Truncgil finans (Kapalicarsi gram altin, anahtarsiz)
    for url in ("https://finans.truncgil.com/v4/today.json", "https://finans.truncgil.com/today.json"):
        try:
            d = requests.get(url, timeout=10).json()
            g = d.get("GRA") or d.get("gram-altin")
            if g:
                sell = g.get("Selling", g.get("Satış"))
                buy = g.get("Buying", g.get("Alış"))
                ch = g.get("Change", g.get("Değişim"))
                return {"sell": _tr_num(sell), "buy": _tr_num(buy) if buy is not None else None,
                        "change": _tr_num(ch) if ch not in (None, "") else None, "source": "truncgil"}
        except Exception:  # noqa: BLE001
            continue
    # 2) Yedek: ons altin (USD) x dolar kuru / 31,1035
    oz = requests.get("https://api.gold-api.com/price/XAU", timeout=10).json()["price"]
    usd = requests.get("https://open.er-api.com/v6/latest/USD", timeout=10).json()["rates"]["TRY"]
    return {"sell": round(oz * usd / 31.1035, 2), "buy": None, "change": None, "source": "ons"}


@app.route("/api/altin")
@login_required
def api_gold():
    if _gold["data"] is None or time.time() - _gold["time"] > 600:
        try:
            _gold["data"] = fetch_gold()
            _gold["time"] = time.time()
        except Exception as e:  # noqa: BLE001
            if _gold["data"] is None:
                return jsonify(gold=None, error=str(e))
    return jsonify(gold=_gold["data"])


# --- Hatirlatmalar (Burgaz ekrani) ve Odemelerim (Notlar, Mert 2026-12-25) -----------
# Ikisi ayni liste: veri/hatirlatma.json, kurallar odeme.py. Burgaz ekrani /api/burgaz/hatirlatma kullanir
# (2026-12-22'den beri /api/hatirlatma Notlar'daki Hatirlatmalarim'in; ayni adres oldugu icin Burgaz listesi bos kaliyordu).
import odeme  # noqa: E402
import tanima_duzelt  # noqa: E402
import yuz  # noqa: E402
import yedek as YEDEK  # noqa: E402
import iphone_ayla as IPHONE_AYLA  # noqa: E402
from nobetci import Nobetci  # noqa: E402
_rem_lock = threading.Lock()


def _rem_path():
    return os.path.join(DATA_DIR, "hatirlatma.json")


def _rem_load():
    d = _load_json(_rem_path())
    return d if isinstance(d, list) else []


def _rem_save(items):
    os.makedirs(DATA_DIR, exist_ok=True)
    _save_json(_rem_path(), items)


def _rem_sira(items):
    return sorted(items, key=lambda x: (x.get("date", ""), x.get("time", "")))


def _rem_burgaz(items):
    return jsonify(items=[dict(x, text=x["text"] + (f" · {x['ait']}" if x.get("ait") else ""), ad=x["text"])
                          for x in _rem_sira(items) if not x.get("bitti")])


@app.route("/api/burgaz/hatirlatma", methods=["GET", "POST"])
@login_required
def api_reminders():
    with _rem_lock:
        items = _rem_load()
        if request.method == "POST":
            data = request.get_json(force=True) or {}
            text = str(data.get("text") or "").strip()[:200]
            try:
                gun = odeme.gun_oku(data.get("date"))
            except ValueError:
                return jsonify(error="Tarih seçilmedi"), 400
            if not text:
                return jsonify(error="Hatırlatma yazısı boş"), 400
            tm = str(data.get("time") or "")
            if not re.fullmatch(r"\d{2}:\d{2}", tm):
                tm = ""
            rid = data.get("id") if odeme.id_uygun(data.get("id")) else f"{int(time.time() * 1000)}{random.randint(10, 99)}"
            item = next((x for x in items if x.get("id") == rid), None)
            if item is None:
                item = {"id": rid, "repeat": "none"}
                items.append(item)
            if item.get("date") != gun.isoformat():
                item["gun0"] = gun.day
                item.pop("snooze", None)
            item.update(text=text, date=gun.isoformat(), time=tm, cat=str(data.get("cat") or "diger")[:20],
                        before=max(0, min(60, int(data.get("before") or 0))))
            if data.get("repeat") in odeme.TEKRAR:
                item["repeat"] = data["repeat"]
            item["asama"] = odeme.asama(item, simdi_tr().date())
            _rem_save(items)
        return _rem_burgaz(items)


@app.route("/api/burgaz/hatirlatma/<rid>/<action>", methods=["POST"])
@login_required
def api_reminder_action(rid, action):
    import datetime as _dt
    with _rem_lock:
        items = _rem_load()
        it = next((x for x in items if x.get("id") == rid), None)
        if not it:
            return jsonify(error="Hatırlatma bulunamadı"), 404
        if action == "sil":
            items.remove(it)
        elif action == "yarin":   # yarin sabah 9'da tekrar hatirlat
            it["snooze"] = (simdi_tr().date() + _dt.timedelta(days=1)).isoformat() + "T09:00"
        elif action == "gordum":   # erken uyari goruldu: gunu gelince (sabah 9 ya da saatinde) tekrar
            it["snooze"] = it["date"] + "T" + (it.get("time") or "09:00")
        elif action == "tamam":
            odeme.ode(it, it.get("tutar"), int(time.time() * 1000), simdi_tr().date())
        else:
            return jsonify(error="Bilinmeyen işlem"), 400
        _rem_save(items)
        return _rem_burgaz(items)


@app.route("/api/odeme", methods=["GET", "POST"])
@login_required
def api_odeme():
    """Notlar > Odemelerim. POST {islem: kaydet | ode | geri | sil, id, ...}; hepsi guncel listeyi doner."""
    bugun = simdi_tr().date()
    with _rem_lock:
        items = _rem_load()
        if request.method == "POST":
            b = request.get_json(silent=True)
            if not isinstance(b, dict):
                return jsonify(error="Geçersiz istek"), 400
            it = next((x for x in items if x.get("id") == b.get("id")), None) if b.get("id") else None
            islem = b.get("islem")
            if it is None and (islem != "kaydet" or b.get("id")):
                return jsonify(error="Kayıt bulunamadı"), 404
            try:
                if islem == "kaydet":
                    odeme.kaydet(items, b, bugun, base64.urlsafe_b64encode(os.urandom(9)).decode())
                elif islem == "ode":
                    if it.get("bitti"):
                        raise ValueError("Zaten ödendi")
                    odeme.ode(it, odeme.tutar_oku(b.get("tutar")), int(time.time() * 1000), bugun)
                elif islem == "geri":
                    odeme.geri(it, bugun)
                elif islem == "sil":
                    items.remove(it)
                else:
                    raise ValueError("Bilinmeyen işlem")
            except (ValueError, TypeError) as e:
                return jsonify(error=str(e)), 400
            _rem_save(items)
        abone = sum(1 for x in PUSH.subs() if x.get("grup", "mert") == "mert")
        return jsonify(liste=[dict(x, taksit=odeme.taksit(x), son=odeme.son_gun(x).isoformat()) for x in _rem_sira(items)], bugun=bugun.isoformat(), abone=abone,
                       acik=ayar("odeme_bildirim"), sabit=odeme.SABIT, saat="%02d:%02d" % HATIRLATMA_SAAT)


def _odeme_kontrol():
    """_banyo_loop'tan: her sabah HATIRLATMA_SAAT'ten sonra, zamani gelen odemeleri tek bildirimde yolla."""
    now = simdi_tr()
    if (now.hour, now.minute) < HATIRLATMA_SAAT or not ayar("odeme_bildirim"):
        return
    with _rem_lock:
        items = _rem_load()
        gelen = odeme.gelenler(items, now)
        if not gelen:
            return
        _rem_save(items)
    satirlar = [odeme.satir(x, now.date()) for x in gelen]
    PUSH.gonder("Ödeme hatırlatması" if len(gelen) == 1 else f"{len(gelen)} ödeme hatırlatması",
                satirlar[0] if len(gelen) == 1 else "\n".join("• " + x for x in satirlar[:8]),
                url=_hat_url().replace("#hatirlatma", "#odeme"), etiket="odeme")


# --- Aile notlarim (Mert 2026-12-31): Notlar icinde kisiler, asi takvimi, boy-kilo, saglik, bilgiler, ilkler ----------
# Kurallar aile.py; kayitlar sadece sunucuda veri/aile.json (gece yedegine girer). Bozuk dosyanin ustune yazilmaz.
import aile  # noqa: E402

AILE_PATH = os.path.join(DATA_DIR, "aile.json")
_aile_lock = threading.Lock()


def _aile_oku():
    if not os.path.exists(AILE_PATH):
        return []
    with open(AILE_PATH, encoding="utf-8") as f:
        return json.load(f)["kisiler"]


@app.route("/api/aile", methods=["GET", "POST"])
@login_required
def api_aile():
    """Notlar > Aile notlarim. POST {islem: kisi | kisi_sil | asi | kayit | kayit_sil, ...}; hepsi guncel listeyi doner."""
    bugun = simdi_tr().date()
    with _aile_lock:
        try:
            kisiler = _aile_oku()
        except (OSError, ValueError, KeyError):
            return jsonify(error="Aile notları okunamadı"), 500
        if request.method == "POST":
            b = request.get_json(silent=True)
            if not isinstance(b, dict):
                return jsonify(error="Geçersiz istek"), 400
            try:
                k = aile.islem(kisiler, b, bugun, lambda: base64.urlsafe_b64encode(os.urandom(9)).decode())
            except (ValueError, TypeError) as e:
                return jsonify(error=str(e)), 400
            if b["islem"] == "kisi" or b.get("liste") == "asilar":
                aile.sus(k, bugun)
            _save_json(AILE_PATH, {"kisiler": kisiler})
            son = k["id"]
        else:
            son = None
    abone = sum(1 for x in PUSH.subs() if x.get("grup", "mert") == "mert")
    return jsonify(kisiler=[aile.disari(k) for k in kisiler], bugun=bugun.isoformat(), abone=abone, acik=ayar("asi_bildirim"),
                   saat="%02d:%02d" % HATIRLATMA_SAAT, son=son)


# --- Ilac cizelgesi (Mert 2027-01-01): Burgaz ekrani, gun gun sabah / aksam tiki. Ad ve tikler yalniz veri/ilac.json ----------
_ilac_lock = threading.Lock()


def _ilac_adlar(d, b):
    def duz(x):
        return " ".join(str(x or "").split())[:30]
    if "ad" in b:
        d["ad"] = duz(b["ad"])
    def sayi(x):      # toplam doz / toplam gun, bos: yok
        h = re.sub(r"\D", "", str(x or ""))[:3]
        return int(h) if h and int(h) else None
    if "hedef" in b:
        d["hedef"] = sayi(b["hedef"])
    if isinstance(b.get("gunluk"), list) and all(isinstance(x, dict) for x in b["gunluk"]):      # gunde bir kez verilenler, ad bos: satiri yok
        d["gunluk"] = [{"ad": duz(x.get("ad")), "hedef": sayi(x.get("hedef"))} for x in b["gunluk"][:4]]
    if duz(b.get("gunluk_ekle")):      # var olanlara dokunmadan yeni satir
        L = d.setdefault("gunluk", [])
        bos = next((x for x in L if not x["ad"]), None)
        if not any(x["ad"] == duz(b["gunluk_ekle"]) for x in L) and (bos or len(L) < 4):
            (bos.update if bos else L.append)({"ad": duz(b["gunluk_ekle"]), "hedef": None})
    if isinstance(b.get("sira"), list) and len(b["sira"]) == 2:
        d["sira"] = [duz(x) or "%d. ilaç" % (i + 1) for i, x in enumerate(b["sira"])]


def _ilac_saat(d, eski, yeni, i=None):
    """Sirayla verilenlerde bir tikin saatini degistirir; eski None ise i ilacini o saate ekler. Donus: hata yazisi."""
    K, now = d.setdefault("kayit", []), time.time()
    x = next((x for x in K if x["t"] == eski), None) if eski else {"i": i}
    if not x or not isinstance(yeni, (int, float)) or not now - 60 * 86400 < yeni <= now + 60:
        return "Bu saat olmaz"
    while any(y is not x and y["t"] == int(yeni) for y in K):
        yeni += 1
    x["t"] = int(yeni)
    if not eski:
        K.append(x)
    K.sort(key=lambda y: y["t"])


@app.route("/api/ilac", methods=["GET", "POST"])
@login_required
def api_ilac():
    """POST {ad, sira: [ad, ad]} ya da {gun: YYYY-MM-DD, vakit: s|a, on} ya da {ver: 0|1} / {geri: t} (sirayla verilen iki ilac). tik: {gun: {s: "08:12", a: ...}}; "-" = sonradan isaretlendi"""
    now, yol = simdi_tr(), os.path.join(DATA_DIR, "ilac.json")
    bugun = now.date()
    with _ilac_lock:
        try:
            d = {}
            if os.path.exists(yol):
                with open(yol, encoding="utf-8") as f:
                    d = json.load(f)
        except (OSError, ValueError):
            return jsonify(error="İlaç çizelgesi okunamadı"), 500      # bozuk dosyanin ustune yazilmaz
        if request.method == "POST":
            b = request.get_json(silent=True) or {}
            if any(x in b for x in ("ad", "sira", "hedef", "gunluk")):
                _ilac_adlar(d, b)
            elif b.get("ver") in (0, 1):
                K = d.setdefault("kayit", [])
                if K and time.time() - K[-1]["t"] < 5:      # cift dokunma
                    return jsonify(error="Az önce işaretlendi"), 409
                d["kayit"] = (K + [{"i": int(b["ver"]), "t": int(time.time())}])[-500:]
            elif "geri" in b:
                d["kayit"] = [x for x in d.get("kayit") or [] if x["t"] != b["geri"]]
            elif "eski" in b:
                h = _ilac_saat(d, b.get("eski"), b.get("yeni"))
                if h:
                    return jsonify(error=h), 400
            else:
                try:
                    gun = datetime.date.fromisoformat(str(b.get("gun")))
                except ValueError:
                    return jsonify(error="Gün anlaşılmadı"), 400
                if b.get("vakit") not in ("s", "a", "g0", "g1", "g2", "g3") or not bugun - datetime.timedelta(days=60) <= gun <= bugun:
                    return jsonify(error="Bu gün işaretlenemez"), 400
                x = d.setdefault("tik", {}).setdefault(gun.isoformat(), {})
                if b.get("saat"):
                    if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", str(b["saat"])) or not x.get(b["vakit"]):
                        return jsonify(error="Saat anlaşılmadı"), 400
                    x[b["vakit"]] = ("k" if x[b["vakit"]][0] == "k" else "") + b["saat"]
                elif b.get("kustu"):      # kusulan doz sayilmaz ama gorunur
                    if x.get(b["vakit"], "k")[0] != "k":
                        x[b["vakit"]] = "k" + x[b["vakit"]]
                elif b.get("on"):
                    if x.get(b["vakit"], "")[:1] == "k":      # kustuktan sonra yeniden verildi
                        x.pop(b["vakit"])
                    gece = now.hour < 4 and gun == bugun - datetime.timedelta(days=1)      # gece yarisindan sonra verilen aksam ilaci
                    x.setdefault(b["vakit"], now.strftime("%H:%M") if gun == bugun or gece else "-")
                else:
                    x.pop(b["vakit"], None)
                if not x:
                    d["tik"].pop(gun.isoformat())
            _save_json(yol, d)
    return jsonify(ad=d.get("ad") or "", tik=d.get("tik") or {}, bugun=bugun.isoformat(), hedef=d.get("hedef"), gunluk=d.get("gunluk") or [], sira=d.get("sira") or ["1. ilaç", "2. ilaç"],
                   kayit=(d.get("kayit") or [])[-30:], simdi=time.time())


@app.route("/api/rapor/ilac", methods=["GET", "POST"])
def api_rapor_ilac():
    """Ilacin adini yazar (ad herkese acik koda girmesin diye)."""
    if not _rapor_yetki():
        return jsonify(error="Anahtar geçersiz"), 403
    yol = os.path.join(DATA_DIR, "ilac.json")
    with _ilac_lock:
        try:
            with open(yol, encoding="utf-8") as f:
                d = json.load(f)
        except FileNotFoundError:
            d = {}
        if request.method == "GET":
            return jsonify(d)
        b = request.get_json(silent=True) or {}
        _ilac_adlar(d, b)
        h = _ilac_saat(d, b.get("eski"), b.get("yeni"), b.get("i")) if "yeni" in b and (b.get("eski") or b.get("i") in (0, 1)) else None
        if h:
            return jsonify(error=h), 400
        _save_json(yol, d)
    return jsonify(ok=True)


def _aile_kontrol():
    """_banyo_loop'tan: her sabah HATIRLATMA_SAAT'ten sonra yaklasan asilar tek bildirimde."""
    now = simdi_tr()
    if (now.hour, now.minute) < HATIRLATMA_SAAT or not ayar("asi_bildirim"):
        return
    with _aile_lock:
        kisiler = _aile_oku()
        satirlar = aile.gelenler(kisiler, now.date())
        if not satirlar:
            return
        _save_json(AILE_PATH, {"kisiler": kisiler})
    PUSH.gonder("Aşı hatırlatması", satirlar[0] if len(satirlar) == 1 else "\n".join("• " + x for x in satirlar[:8]),
                url=_hat_url().replace("#hatirlatma", "#aile"), etiket="asi")


# --- dolar, euro, gram altin (Burgaz ekrani) -----------------------------------------
_rates = {"time": 0, "data": None}


def fetch_rates():
    import requests

    def item(g):
        if not g:
            return None
        sell = g.get("Selling", g.get("Satış"))
        ch = g.get("Change", g.get("Değişim"))
        return {"sell": _tr_num(sell), "change": _tr_num(ch) if ch not in (None, "") else None}
    for url in ("https://finans.truncgil.com/v4/today.json", "https://finans.truncgil.com/today.json"):
        try:
            d = requests.get(url, timeout=10).json()
            out = {"usd": item(d.get("USD")), "eur": item(d.get("EUR")), "gold": item(d.get("GRA") or d.get("gram-altin"))}
            if out["usd"] and out["eur"]:
                return out
        except Exception:  # noqa: BLE001
            continue
    # Yedek: open.er-api (anahtarsiz) + ons altin
    r = requests.get("https://open.er-api.com/v6/latest/USD", timeout=10).json()["rates"]
    usd, eur = r["TRY"], r["TRY"] / r["EUR"]
    out = {"usd": {"sell": round(usd, 4), "change": None}, "eur": {"sell": round(eur, 4), "change": None}, "gold": None}
    try:
        oz = requests.get("https://api.gold-api.com/price/XAU", timeout=10).json()["price"]
        out["gold"] = {"sell": round(oz * usd / 31.1035, 2), "change": None}
    except Exception:  # noqa: BLE001
        pass
    return out


# --- Nobetci eczane (Luleburgaz) + akaryakit fiyatlari (Kirklareli) -- Mert 2026-12-13, Burgaz ekraninin en alti ---
_eczane = {"time": 0, "data": None, "key": None, "error": None}
_yakit = {"time": 0, "data": None, "error": None}
ECZANE_URLS = ("https://www.gazetevatan.com/nobetci-eczaneler/kirklareli/luleburgaz/",
               "https://www.turkgun.com/nobetci-eczaneler/kirklareli/luleburgaz",
               "https://www.hukukihaber.net/kirklareli-luleburgaz-nobetci-eczaneler",
               "https://www.politikam.com/kirklareli-luleburgaz-nobetci-eczaneler")
_UA = {"User-Agent": "Mozilla/5.0 (Linux; Android 10) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Mobile Safari/537.36",
       "Accept-Language": "tr-TR,tr;q=0.9"}


def _html_text(html):
    import html as _h
    html = re.sub(r"(?is)<(script|style|noscript)[^>]*>.*?</\1>", " ", html)
    html = re.sub(r"(?i)<br\s*/?>|</(p|div|li|h\d|td|tr|span|a|strong|b)>", "\n", html)
    t = _h.unescape(re.sub(r"<[^>]+>", " ", html))
    lines = [re.sub(r"\s+", " ", x).strip() for x in t.split("\n")]
    return [x for x in lines if x]


_PHONE = re.compile(r"0?\s*\(?\s*288\s*\)?[\s.-]*\d{3}[\s.-]*\d{2}[\s.-]*\d{2}")


def parse_eczane(html):
    """Sayfanin metninden: 'X Eczanesi' satiri, sonra adres, sonra 0(288) telefon. Site tasarimi degisse de calissin diye metinden."""
    lines = _html_text(html)
    out, seen = [], set()
    for i, ln in enumerate(lines):
        m = _PHONE.search(ln)
        if not m:
            continue
        name, addr = None, []
        for j in range(i - (0 if ln[:m.start()].strip() else 1), max(-1, i - 6), -1):
            x = lines[j] if j != i else ln[:m.start()]
            if re.search(r"(?i)eczane(si)?\b", x) and len(x) < 60:
                name = re.sub(r"(?i)\s*(tel(efon)?|adres)\s*:?.*$", "", x).strip(" -:")
                break
            if x and not re.search(r"(?i)^(tel|telefon|adres|harita|yol tarifi)\s*:?$", x):
                addr.insert(0, re.sub(r"(?i)^adres\s*:?\s*", "", x))
        addr = [a for a in (re.sub(r"(?i)\s*(tel|telefon)\s*:?\s*$", "", a).strip(" ,-") for a in addr) if a]
        if not name or name.lower() in seen:
            continue
        seen.add(name.lower())
        tel = re.sub(r"\D", "", m.group(0))
        tel = "0" + tel if not tel.startswith("0") else tel
        out.append({"name": name, "address": " ".join(addr)[:160], "phone": f"{tel[:4]} {tel[4:7]} {tel[7:9]} {tel[9:11]}"})
    return out[:4]


def _eczane_key():
    """Nobet sabah ~08:30'da degisir: 08:30'dan once dunku nobet gecerli."""
    import datetime
    n = datetime.datetime.now() - datetime.timedelta(hours=8, minutes=30)
    return n.strftime("%Y-%m-%d")


@app.route("/api/eczane")
@login_required
def api_eczane():
    import requests
    key = _eczane_key()
    fresh = _eczane["key"] == key and _eczane["data"] and time.time() - _eczane["time"] < 3 * 3600
    if not fresh and (time.time() - _eczane["time"] > 600 or _eczane["key"] != key or not _eczane["data"]):
        errs = []
        for url in ECZANE_URLS:
            try:
                r = requests.get(url, headers=_UA, timeout=12)
                items = parse_eczane(r.text)
                if items:
                    _eczane.update(data=items, key=key, error=None, src=url)
                    break
                errs.append(f"{url.split('/')[2]}: eczane bulunamadı")
            except Exception as e:  # noqa: BLE001
                errs.append(f"{url.split('/')[2]}: {e}")
        else:
            _eczane["error"] = " · ".join(errs)
        _eczane["time"] = time.time()
    if request.args.get("ham"):
        return jsonify(_eczane)
    return jsonify(items=_eczane["data"] or [], stale=_eczane["key"] != key, error=_eczane["error"])


YAKIT_IL = "39"   # Kirklareli plaka kodu


def _yakit_from_opet(data):
    """Opet API cevabi: ilce listesi, icinde urun fiyatlari. Alan adlarini toleransli ariyoruz."""
    rows = data if isinstance(data, list) else (data.get("data") or data.get("prices") or [data]) if isinstance(data, dict) else []
    def ad(x):
        return _ascii_low(str(x.get("districtName") or x.get("countyName") or x.get("name") or ""))
    row = next((x for x in rows if isinstance(x, dict) and "luleburgaz" in ad(x)), None) \
        or next((x for x in rows if isinstance(x, dict) and "merkez" in ad(x)), None) or (rows[0] if rows else None)
    if not isinstance(row, dict):
        return None
    out = {}
    for p in row.get("prices") or row.get("products") or []:
        n = _ascii_low(str(p.get("productName") or p.get("name") or ""))
        v = p.get("amount") or p.get("price") or p.get("value")
        try:
            v = float(str(v).replace(",", "."))
        except (TypeError, ValueError):
            continue
        k = "lpg" if ("lpg" in n or "otogaz" in n or "autogas" in n) else "motorin" if ("motorin" in n or "diesel" in n) \
            else "benzin" if ("benzin" in n or "gasoline" in n or "95" in n) else None
        if k and k not in out and not any(w in n for w in ("ultra", "premium", "excellium", "gazyag", "kalorifer", "fuel oil", "100")):
            out[k] = round(v, 2)
    if not out:
        return None
    return {"src": "Opet", "yer": (row.get("districtName") or "Kırklareli").title(), **out}


def _yakit_from_page(html):
    """Yedek: isinolsa.com Kirklareli sayfasi metninden ilk Benzin / Motorin / LPG fiyatlari."""
    txt = " ".join(_html_text(html))
    out = {}
    for k, pat in (("benzin", r"Benzin(?:\s*95)?[^0-9]{0,40}?(\d{2,3}[.,]\d{2})"), ("motorin", r"Motorin[^0-9]{0,40}?(\d{2,3}[.,]\d{2})"),
                   ("lpg", r"(?:LPG|Otogaz)[^0-9]{0,40}?(\d{2,3}[.,]\d{2})")):
        m = re.search(pat, txt)
        if m:
            out[k] = float(m.group(1).replace(",", "."))
    return {"src": "Kırklareli ortalama", "yer": "Kırklareli", **out} if out else None


@app.route("/api/yakit")
@login_required
def api_yakit():
    import requests
    if _yakit["data"] is None or time.time() - _yakit["time"] > 3600:
        res, errs = None, []
        try:
            r = requests.get("https://api.opet.com.tr/api/fuelprices/prices", params={"ProvinceCode": YAKIT_IL},
                             headers={**_UA, "Accept": "application/json"}, timeout=12)
            res = _yakit_from_opet(r.json())
            if not res:
                errs.append("Opet: fiyat okunamadı")
        except Exception as e:  # noqa: BLE001
            errs.append(f"Opet: {e}")
        if not res or "lpg" not in res:
            try:
                r = requests.get("https://www.isinolsa.com/akaryakit-fiyatlari/kirklareli/", headers=_UA, timeout=12)
                page = _yakit_from_page(r.text)
                if res and page and page.get("lpg"):
                    res["lpg"] = page["lpg"]          # Opet'te LPG yok: Kirklareli ortalamasindan
                elif not res:
                    res = page
                if not res:
                    errs.append("isinolsa: fiyat okunamadı")
            except Exception as e:  # noqa: BLE001
                errs.append(f"isinolsa: {e}")
        if res:
            res["time"] = int(time.time())
            _yakit.update(data=res, error=None)
        else:
            _yakit["error"] = " · ".join(errs)
        _yakit["time"] = time.time() if res else time.time() - 3000   # hata: 10 dk sonra tekrar
    return jsonify(data=_yakit["data"], error=_yakit["error"])


@app.route("/api/kur")
@login_required
def api_rates():
    if _rates["data"] is None or time.time() - _rates["time"] > 600:
        try:
            _rates["data"] = fetch_rates()
            _rates["time"] = time.time()
        except Exception as e:  # noqa: BLE001
            if _rates["data"] is None:
                return jsonify(error=str(e))
    return jsonify(**_rates_with_change(_rates["data"]))


def _rates_with_change(data):
    """Kaynak degisim vermezse (yedek kaynak) dunku son fiyata gore kendimiz hesaplayalim. veri/kur.json'da gun gun son fiyat."""
    import datetime as _dt
    path = os.path.join(DATA_DIR, "kur.json")
    try:
        with open(path, encoding="utf-8") as f:
            hist = json.load(f)
    except (OSError, ValueError):
        hist = {}
    today = _dt.date.today().isoformat()
    out = {}
    for k, x in (data or {}).items():
        if not isinstance(x, dict) or not x.get("sell"):
            out[k] = x; continue
        x = dict(x)
        days = hist.setdefault(k, {})
        days[today] = x["sell"]
        prev = [d for d in sorted(days) if d < today]
        if x.get("change") is None and prev and days[prev[-1]]:
            x["change"] = round((x["sell"] - days[prev[-1]]) / days[prev[-1]] * 100, 2)
        for d in sorted(days)[:-10]:
            days.pop(d, None)
        out[k] = x
    try:
        os.makedirs(DATA_DIR, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(hist, f)
    except OSError:
        pass
    return out


# --- tabletin sarji (Evim'in calistigi cihaz) --------------------------------
_batt = {"time": 0, "data": None}


def read_battery():
    # 1) Android cekirdek dosyalari (cogu tablette root gerekmez)
    for base in ("/sys/class/power_supply/battery", "/sys/class/power_supply/Battery"):   # BAT0 = laptop: tabletin sarji sanilmasin (Mert 2027-01-01)
        try:
            with open(base + "/capacity") as f:
                level = int(f.read().strip())
            status = ""
            try:
                with open(base + "/status") as f:
                    status = f.read().strip().lower()
            except OSError:
                pass
            return {"level": level, "charging": status in ("charging", "full")}
        except (OSError, ValueError):
            continue
    # 2) Termux:API (pkg install termux-api + Termux:API uygulamasi)
    try:
        r = subprocess.run(["termux-battery-status"], capture_output=True, text=True, timeout=8)
        d = json.loads(r.stdout)
        return {"level": int(d["percentage"]), "charging": d.get("plugged", "UNPLUGGED") != "UNPLUGGED"}
    except Exception:  # noqa: BLE001
        return None


@app.route("/api/tablet-sarj")
@login_required
def api_battery():
    if time.time() - _batt["time"] > 60:
        _batt["data"] = read_battery()
        _batt["time"] = time.time()
    return jsonify(battery=_batt["data"])


# --- canli mac skorlari (ESPN, anahtarsiz) ----------------------------------
# Turkiye ligi + kupa + Avrupa kupalari; sadece populer takimlarin bugunku maclari
MATCH_LEAGUES = ("tur.1", "tur.cup", "uefa.champions", "uefa.europa", "uefa.europa.conf")
MATCH_TEAMS = ("galatasaray", "fenerbah", "besiktas", "beşiktaş", "trabzon")
_matches = {"time": 0, "data": None}
TEAM_TR = {"fenerbahce": "Fenerbahçe", "besiktas": "Beşiktaş", "istanbul basaksehir": "Başakşehir", "basaksehir": "Başakşehir",
           "goztepe": "Göztepe", "kasimpasa": "Kasımpaşa", "eyupspor": "Eyüpspor", "caykur rizespor": "Rizespor",
           "fatih karagumruk": "Karagümrük", "genclerbirligi": "Gençlerbirliği", "kocaelispor": "Kocaelispor"}


def _ascii_low(t):
    return lower_tr(t).replace("ç", "c").replace("ş", "s").replace("ğ", "g").replace("ü", "u").replace("ö", "o").replace("ı", "i")


def fetch_matches():
    import datetime
    import requests
    today = (datetime.datetime.utcnow() + datetime.timedelta(hours=3)).strftime("%Y%m%d")
    out = []
    for lg in MATCH_LEAGUES:
        try:
            d = requests.get(f"https://site.api.espn.com/apis/site/v2/sports/soccer/{lg}/scoreboard",
                             params={"dates": today}, timeout=10).json()
        except Exception:  # noqa: BLE001
            continue
        lname = ((d.get("leagues") or [{}])[0]).get("abbreviation") or lg
        for e in d.get("events", []):
            comp = (e.get("competitions") or [{}])[0]
            teams = {c.get("homeAway"): c for c in comp.get("competitors", [])}
            h, a = teams.get("home"), teams.get("away")
            if not h or not a:
                continue
            names = [x["team"].get("shortDisplayName") or x["team"].get("displayName", "") for x in (h, a)]
            names = [TEAM_TR.get(_ascii_low(n), n) for n in names]
            if not any(w in _ascii_low(" ".join(names)) for w in map(_ascii_low, MATCH_TEAMS)):
                continue
            st = e.get("status", {})
            out.append({"league": lname, "home": names[0], "away": names[1],
                        "hs": h.get("score"), "as": a.get("score"), "start": e.get("date"),
                        "state": st.get("type", {}).get("state"),          # pre / in / post
                        "clock": st.get("displayClock"), "detail": st.get("type", {}).get("shortDetail")})
    out.sort(key=lambda m: ({"in": 0, "pre": 1}.get(m["state"], 2), m["start"] or ""))
    return out


@app.route("/api/mac")
@login_required
def api_matches():
    live = _matches["data"] and any(m["state"] == "in" for m in _matches["data"])
    if _matches["data"] is None or time.time() - _matches["time"] > (60 if live else 600):
        try:
            _matches["data"] = fetch_matches()
            _matches["time"] = time.time()
        except Exception as e:  # noqa: BLE001
            if _matches["data"] is None:
                return jsonify(matches=[], error=str(e))
    return jsonify(matches=_matches["data"])


# --- Super Lig puan durumu: ilk 5 takim, saatin altinda kayan yazi (Mert 2026-12-12) -------------------
_puan = {"time": 0, "data": None}


def fetch_standings():
    import requests
    d = requests.get("https://site.api.espn.com/apis/v2/sports/soccer/tur.1/standings", timeout=10).json()
    entries = []
    for ch in d.get("children") or [d]:
        entries += (ch.get("standings") or {}).get("entries") or []
    rows = []
    for e in entries:
        st = {x.get("name") or x.get("type"): x.get("value") for x in e.get("stats", [])}
        t = e.get("team") or {}
        ad = t.get("shortDisplayName") or t.get("displayName") or t.get("name") or "?"
        ad = TEAM_TR.get(_ascii_low(ad), ad)
        rows.append({"takim": ad, "puan": int(st.get("points") or 0), "oynanan": int(st.get("gamesPlayed") or 0),
                     "sira": int(st.get("rank") or 0)})
    rows.sort(key=lambda r: (r["sira"] or 99, -r["puan"]))
    for i, r in enumerate(rows):
        r["sira"] = i + 1
    return rows


@app.route("/api/puan")
@login_required
def api_puan():
    """Ilk 5 takim. Mac oynanirken 2 dk'da, degilse 15 dk'da bir ESPN'den yenilenir."""
    live = _matches["data"] and any(m["state"] == "in" and m["league"] != "tur.cup" for m in _matches["data"])
    if _puan["data"] is None or time.time() - _puan["time"] > (120 if live else 900):
        try:
            rows = fetch_standings()
            if rows:
                _puan.update(data=rows, time=time.time())
            else:
                _puan["time"] = time.time() - 600
        except Exception as e:  # noqa: BLE001
            _puan["time"] = time.time() - 600   # 5 dk sonra tekrar dene
            if _puan["data"] is None:
                return jsonify(takimlar=[], error=str(e))
    return jsonify(takimlar=(_puan["data"] or [])[:5], canli=bool(live))


@app.route("/tuya-sayac")
@login_required
def page_tuya_usage():
    """Tuya'ya giden istek sayisi (gun gun). Deneme paketinin aylik hakkini izlemek icin."""
    if DEMO:
        return "Demo modu"
    rows = "".join(f"<tr><td>{d}</td><td style='text-align:right'>{n}</td></tr>" for d, n in sorted(cloud.calls.items(), reverse=True))
    blk = f"<p style='color:#f88'>Tuya şu an engelli: {cloud.block_msg}</p>" if time.time() < cloud.blocked_until else ""
    return ("<meta name=viewport content='width=device-width'><body style='font-family:sans-serif;background:#0d1117;color:#eee;padding:16px'>"
            f"<h2>Tuya istek sayısı</h2>{blk}<p>Cihaz listesi {int(CONFIG.get('tuya_poll_seconds', 45))} sn'de bir yenileniyor. "
            f"Son hata: {_cache.get('error') or '-'}</p><table>{rows}</table>"
            "<p style='color:#999'>Sayaç Evim yeniden başlayınca sıfırlanır.</p></body>")


# --- Kurallar (Mert'in yazdirdigi): sunucuda hesaplanir, iki ekran da /api/devices "kurallar" ile gosterir ---------
_EVIM_START = time.time()
KOY_BOS_SANIYE = 2 * 3600    # bu kadar hareket yoksa "kimse yok"
KOY_BOS_AMPER = 10           # bu akimin ustu "cihaz calisiyor"
_kural_ack = {}              # kural -> True: Tamam denildi; durum duzelince sifirlanir


def _koy_analizor(devs):
    for d in devs:
        if d.get("category") not in ENERGY_CATS:
            continue
        t = lower_tr(d["name"])
        if "evim" in t or "burgaz" in t or "ev" in re.split(r"[^a-z0-9]+", t) or "bahce" in t.replace("ç", "c"):
            continue
        if is_koy(d["name"]) or "enerji analiz" in t:
            return d
    return None


# --- Hava uyarisi (Mert 2026-12-14): yarin don / firtina / yogun yagis / kar varsa aksamdan uyar ---
HAVA_AKSAM = 16          # bu saatten sonra yarini uyar
HAVA_SABAH = 12          # bu saate kadar bugunu uyar
HAVA_DON_C = 0           # en dusuk <= 0 C
HAVA_FIRTINA_KMH = 60    # ruzgar hamlesi >= 60 km/sa (ya da ortalama >= 45)
HAVA_YAGIS_MM = 15       # gunluk yagis >= 15 mm
SNOW_CODES = (71, 73, 75, 77, 85, 86)


def _hava_bul(d):
    """Bir gun icin uyari listesi: [(tur, metin)]."""
    out = []
    num = lambda v: v if isinstance(v, (int, float)) else None   # noqa: E731
    mn, g, w, mm, sn = num(d.get("min")), num(d.get("gust")), num(d.get("wind")), num(d.get("mm")), num(d.get("snow"))
    if (sn is not None and sn >= 1) or d.get("code") in SNOW_CODES:
        out.append(("kar", "kar yağışı" + (f" (~{sn:.0f} cm)" if sn and sn >= 1 else "")))
    if mn is not None and mn <= HAVA_DON_C:
        out.append(("don", f"don ({mn:.0f}°)"))
    if (g is not None and g >= HAVA_FIRTINA_KMH) or (w is not None and w >= 45):
        out.append(("firtina", f"fırtına (rüzgâr {max(g or 0, w or 0):.0f} km/sa)"))
    if mm is not None and mm >= HAVA_YAGIS_MM and not any(t == "kar" for t, _ in out):
        out.append(("yagis", f"yoğun yağış (~{mm:.0f} mm)"))
    return out


def hava_uyari():
    import datetime
    data = _weather.get("data")
    if not data or time.time() - _weather.get("time", 0) > 3 * 3600:
        if not _weather.get("busy"):   # ekran istegini bekletme: arka planda yenile
            def _bg():
                _weather["busy"] = True
                try:
                    hava_guncelle()
                finally:
                    _weather["busy"] = False
            threading.Thread(target=_bg, daemon=True).start()
    days = (data or {}).get("days") or []
    now = datetime.datetime.now()
    bugun, yarin = now.strftime("%Y-%m-%d"), (now + datetime.timedelta(days=1)).strftime("%Y-%m-%d")
    hedef = None
    if now.hour >= HAVA_AKSAM:
        hedef = ("Yarın", yarin)
    elif now.hour < HAVA_SABAH:
        hedef = ("Bugün", bugun)
    if not hedef:
        return None
    d = next((x for x in days if x.get("date") == hedef[1]), None)
    if not d:
        return None
    u = _hava_bul(d)
    if not u:
        return None
    metin = ", ".join(m for _, m in u)
    return {"sig": hedef[1] + ":" + ",".join(t for t, _ in u),
            "text": f"{hedef[0]} Lüleburgaz'da {metin} bekleniyor",
            "sub": f"En düşük {d.get('min')}°, en yüksek {d.get('max')}° · yağış olasılığı %{d.get('rain')}".replace(".", ",")}


def kural_info(devs):
    out = []
    if ayar("koy_bos_akim"):
        a = _koy_analizor(devs)
        sens = [d for d in devs if (d.get("site") == "Köy" or is_koy(d["name"])) and d.get("category") not in ("sp", "dghsxj")
                and ("motion" in d or d.get("category") == "pir" or "insan" in lower_tr(d["name"]))]
        saved = _load_json(_lastseen_path()) or {}
        son = max([_EVIM_START] + [_last_motion.get(d["id"], 0) for d in sens] + [saved.get(d["id"]) or 0 for d in sens])
        if any(d.get("motion_now") for d in sens):
            son = time.time()
        aktif = bool(a and a.get("online") and isinstance(a.get("current"), (int, float))
                     and a["current"] > KOY_BOS_AMPER and sens and time.time() - son >= KOY_BOS_SANIYE)
        if not aktif:
            _kural_ack.pop("koy_bos_akim", None)
        elif not _kural_ack.get("koy_bos_akim"):
            out.append({"key": "koy_bos_akim", "since": int(son), "amp": round(a["current"], 1),
                        "text": f"Köyde evde kimse yok ama akım çeken bir cihaz var: {a['current']:.1f} A".replace(".", ","),
                        "sub": f"{int((time.time() - son) // 60)} dakikadır hareket yok"})
    if ayar("sulama_hidrofor"):
        info = _sulama_hidrofor(devs)
        if not info:
            _kural_ack.pop("sulama_hidrofor", None)
        elif not _kural_ack.get("sulama_hidrofor"):
            out.append({"key": "sulama_hidrofor", **info})
    if ayar("hava_uyari"):
        h = hava_uyari()
        if not h:
            _kural_ack.pop("hava_uyari", None)
        else:
            _kural_sig["hava_uyari"] = h["sig"]
            if _kural_ack.get("hava_uyari") != h["sig"]:
                out.append({"key": "hava_uyari", "kay": True, "text": h["text"], "sub": h["sub"]})   # Mert: kayan yazi
    if ayar("kettle_gece"):   # Mert 2026-12-16: gece korumasi kettle'i kapattiysa Burgaz'da Tamam'a kadar yanip sonsun
        ku = _load_json(KETTLE_UYARI_PATH) or {}
        if ku.get("t") and not ku.get("ack"):
            gun = time.strftime("%d.%m", time.localtime(ku["t"]))
            out.append({"key": "kettle_gece", "ekran": "burgaz", "blink": True,
                        "text": "Gece kettle açık unutulmuş, otomatik kapatıldı",
                        "sub": f"{gun} {ku.get('saat', '')}'de kapatıldı · 15 dakikadır {ku.get('w', '')} W çekiyordu"})
    for ekran in ("koy", "burgaz"):
        key = "planli_kesinti_" + ekran
        if not ayar(key):
            continue
        items = planli_kesinti(ekran)
        if not items:
            _kural_ack.pop(key, None)
            continue
        sig = "|".join(x["start"] for x in items)
        _kural_sig[key] = sig
        if _kural_ack.get(key) == sig:
            continue
        x = items[0]
        yer = "Turgutbey" if ekran == "koy" else "Lüleburgaz ev"
        out.append({"key": key, "ekran": ekran,
                    "text": f"Planlı elektrik kesintisi · {yer}: {x['when']}" + (f" (+{len(items) - 1} kesinti daha)" if len(items) > 1 else ""),
                    "sub": x["area"][:160]})
    return out


# --- Planli elektrik kesintisi (Mert 2026-12-13): TREDAS listesi kesinti.com.tr Luleburgaz sayfasindan ---
KESINTI_URL = "https://www.kesinti.com.tr/kirklareli-luleburgaz-elektrik-kesintisi-468.html"
KESINTI_KOY = ("turgutbey",)
KESINTI_BURGAZ = ("İnönü",)   # Lüleburgaz ev: İnönü mahallesi (Mert 2026-12-17); config.json "burgaz_mahalle" de olur
_planli = {"time": 0, "items": [], "error": None, "busy": False}
_kural_sig = {}


def parse_planli(html):
    import datetime
    txt = "\n".join(_html_text(html))
    out = []
    pat = re.compile(r"(\d{2}\.\d{2}\.\d{4})\s*Saati\s*:?\s*(\d{1,2}:\d{2})\s*ile\s*(\d{2}\.\d{2}\.\d{4})\s*Saati\s*:?\s*(\d{1,2}:\d{2})"
                     r"(.*?)(?=\d{2}\.\d{2}\.\d{4}\s*Saati|$)", re.S)
    for m in pat.finditer(txt):
        try:
            a = datetime.datetime.strptime(m.group(1) + " " + m.group(2), "%d.%m.%Y %H:%M")
            b = datetime.datetime.strptime(m.group(3) + " " + m.group(4), "%d.%m.%Y %H:%M")
        except ValueError:
            continue
        rest = m.group(5)
        mm = re.search(r"(?is)Kesinti B[öo]lgeleri\s*:?\s*(.*?)(?:Kesinti Nedeni|İlçe\s*:|Ilce\s*:|$)", rest)
        area = re.sub(r"\s+", " ", (mm.group(1) if mm else rest)).strip(" :-")
        out.append({"start": a.isoformat(), "end": b.isoformat(), "area": area})
    return out


def _planli_fetch():
    import requests
    try:
        r = requests.get(KESINTI_URL, headers=_UA, timeout=15)
        _planli.update(items=parse_planli(r.text), error=None)
    except Exception as e:  # noqa: BLE001
        _planli["error"] = str(e)
    finally:
        _planli["time"] = time.time()
        _planli["busy"] = False


def planli_kesinti(ekran):
    """Onumuzdeki 7 gun icindeki (ya da suren) kesintiler; koy: Turgutbey, burgaz: config'teki mahalle."""
    import datetime
    if not _planli["busy"] and time.time() - _planli["time"] > 3600:
        _planli["busy"] = True
        threading.Thread(target=_planli_fetch, daemon=True).start()
    now = datetime.datetime.now()
    words = KESINTI_KOY if ekran == "koy" else KESINTI_BURGAZ + tuple(w for w in (CONFIG.get("burgaz_mahalle") or "").split(",") if w.strip())
    if not words:
        return []
    out = []
    for x in _planli["items"]:
        a, b = datetime.datetime.fromisoformat(x["start"]), datetime.datetime.fromisoformat(x["end"])
        if b < now or a > now + datetime.timedelta(days=7):
            continue
        if not any(_ascii_low(w.strip()) in _ascii_low(x["area"]) for w in words):
            continue
        gun = "Bugün" if a.date() == now.date() else "Yarın" if a.date() == (now + datetime.timedelta(days=1)).date() \
            else a.strftime("%d.%m")
        when = f"{gun} {a:%H:%M}–{b:%H:%M}" + (" (şu an sürüyor)" if a <= now else "")
        out.append({**x, "when": when})
    out.sort(key=lambda x: x["start"])
    return out


@app.route("/api/planli-kesinti")
@login_required
def api_planli():
    planli_kesinti("koy")
    return jsonify(koy=planli_kesinti("koy"), burgaz=planli_kesinti("burgaz"), all=_planli["items"], error=_planli["error"],
                   mahalle=CONFIG.get("burgaz_mahalle"))


SULAMA_HIDROFOR_W = 100       # hidrofor bunun altindaysa "calismiyor"
SULAMA_HIDROFOR_BEKLE = 60    # vana acildiktan sonra hidroforun devreye girmesi icin sure (sn)
_sulama_acik = {}             # bolge id -> ilk "acik" goruldugu zaman


def _sulama_hidrofor(devs):
    """Mert istegi: sulamalardan biri acikken hidrofor 100 W'in altindaysa uyari. Cit boyu ve Ev muslugu haric."""
    data = _load_json(SULAMA_PATH) or {}
    zones = data.get("zones") or []
    by_id = {d["id"]: d for d in devs}
    now, acik = time.time(), []
    for z in zones:
        zn = _ascii_low(z.get("name") or "")
        d = by_id.get(z.get("device_id"))
        if not d or "cit" in zn.split() or zn.startswith("cit") or "musluk" in zn or "muslug" in zn:   # Cit boyu ve Ev muslugu haric
            continue
        on = d.get("on")
        if z.get("code") and d.get("gangs"):
            g = next((x for x in d["gangs"] if x.get("code") == z["code"]), None)
            on = g.get("on") if g else on
        if on and d.get("online", True):
            _sulama_acik.setdefault(z.get("id"), now)
            if now - _sulama_acik[z.get("id")] >= SULAMA_HIDROFOR_BEKLE:
                acik.append(z.get("name") or "Sulama")
        else:
            _sulama_acik.pop(z.get("id"), None)
    if not acik:
        return None
    pumps = [d for d in devs if d.get("pump")]
    pumps = [d for d in pumps if d.get("site") == "Köy" or is_koy(d["name"])] or pumps
    if not pumps:
        return None
    p = pumps[0]
    w = p.get("power")
    if p.get("online", True) and not isinstance(w, (int, float)):
        return None            # hidrofor guc olcmuyorsa karar veremeyiz
    if isinstance(w, (int, float)) and w >= SULAMA_HIDROFOR_W:
        return None
    durum = "çevrimdışı" if not p.get("online", True) else f"{int(w)} W"
    return {"text": f"Sulama açık ama hidrofor çalışmıyor: {', '.join(acik)}",
            "sub": f"{p['name']} şu an {durum} (100 W altı)"}


@app.route("/api/kural/tamam", methods=["POST"])
@login_required
def api_kural_tamam():
    key = (request.get_json(silent=True) or {}).get("key")
    if key == "kettle_gece":
        ku = _load_json(KETTLE_UYARI_PATH) or {}
        if ku:
            ku["ack"] = True
            _save_json(KETTLE_UYARI_PATH, ku)
        return jsonify(ok=True)
    if key in AYAR_KEYS:
        _kural_ack[key] = _kural_sig.get(key, True)
    return jsonify(ok=True)


def _koy_ek_kameralar():
    """Koy tableti (Mert 2026-12-29): Xiaomi kameralari Tuya cihazi degil, ayri listede gider. Hareket = kamerada insan goruldu."""
    out = []
    for k in _xiaomi_kameralar():
        d = IZCI.surekli_durum.get(k["ad"]) or {}
        out.append({"id": k["id"], "name": k["ad"], "category": "sp", "online": True, "xi": True,
                    "motion_now": "person" in (d.get("gordu") or []) and time.time() - d.get("t", 0) < 45})
    return out


@app.route("/api/devices")
@login_required
def api_devices():
    try:
        devs = get_devices()
        return jsonify(devices=devs, outages=outage_info(), leave=leave_info(), leave_burgaz=leave_info("burgaz"), move=move_info(),
                       kurallar=kural_info(devs), kameralar=_koy_ek_kameralar(),
                       tuya_error=_cache.get("error"))
    except (TuyaError, Exception) as e:  # noqa: BLE001
        sl = f" · Smart Life: {SL.error}" if SL is not None and SL.error else ""
        return jsonify(error=f"Cihazlar alınamadı: {e}{sl}"), 502


# --- RF kumanda uzerinden garaj ---------------------------------------------
_rf_cache = {"time": 0, "keys": None, "error": None}
GARAGE_WORDS = ("garaj", "garage", "kepenk")
# Ana ekranda garaj kisayolu olarak GOSTERILMEYECEKLER (Mert istegi: Burgaz ev garaji)
GARAGE_HIDE_WORDS = ("burgaz",)


def is_koy(*names):
    """Mert istegi: ana ekranda sadece koy garaji kalsin."""
    t = lower_tr(" ".join(n or "" for n in names))
    return "köy" in t or "koy" in t


def garage_hidden(name):
    n = lower_tr(name)
    words = re.findall(r"\w+", n)
    # "burgaz" gecen ya da ayri kelime olarak "ev" gecen (ornek: "Ev garaj") gizlenir
    return any(w in n for w in GARAGE_HIDE_WORDS) or "ev" in words


def rf_keys(force=False):
    """Kumanda merkezlerindeki ogrenilmis tuslar (10 dk onbellek)."""
    if DEMO:
        return [{"hub": "d8", "remote_id": "r1", "remote_name": "Garaj Kumandası", "name": "Garaj Aç/Kapa", "code": "x"},
                {"hub": "d9", "hub_name": "Ev RF Kumanda", "remote_id": "r2", "remote_name": "RF", "name": "ev dış kapı", "code": "z"},
                {"hub": "d9", "hub_name": "Ev RF Kumanda", "remote_id": "r2", "remote_name": "RF", "name": "garaj kapı aç", "code": "w"},
                {"hub": "d8", "remote_id": "r1", "remote_name": "Garaj Kumandası", "name": "Arka Garaj", "code": "y"}]
    if not force and _rf_cache["keys"] is not None and time.time() - _rf_cache["time"] < 600:
        return _rf_cache["keys"]
    keys, err = [], None
    for d in get_devices():
        if d["category"] == "wnykq":
            try:
                for k in cloud.hub_learned_keys(d["id"]):
                    k["hub"] = d["id"]
                    k["hub_name"] = d["name"]
                    keys.append(k)
            except Exception as e:  # noqa: BLE001
                err = str(e)
    # hata varsa 10 dk bos liste tutma: 30 sn sonra yeniden dene
    _rf_cache.update(time=time.time() - (570 if err else 0), keys=keys, error=err)
    return keys


def html_escape(t):
    import html
    return html.escape(str(t))


def lower_tr(t):
    return (t or "").replace("İ", "i").replace("I", "ı").lower()


def rf_garage_buttons():
    out = []
    for i, k in enumerate(rf_keys()):
        text = lower_tr(k["remote_name"] + " " + k["name"])
        # evdeki (Burgaz) garaj gizli: tusun, kumandanin ya da kumanda merkezinin adinda "ev"/"burgaz" geciyorsa
        if any(w in text for w in GARAGE_WORDS) and not garage_hidden(text) and not garage_hidden(k.get("hub_name", "")) \
                and is_koy(k["remote_name"], k["name"], k.get("hub_name", "")):
            name = k["name"] if any(w in lower_tr(k["name"]) for w in GARAGE_WORDS) else f'{k["remote_name"]} · {k["name"]}'
            out.append({"id": f"rf{i}", "name": name, "online": True, "garage": True, "rf": True})
    return out


@app.route("/api/garaj-rf")
@login_required
def api_rf_garages():
    try:
        return jsonify(buttons=rf_garage_buttons())
    except Exception as e:  # noqa: BLE001
        return jsonify(buttons=[], error=str(e))


@app.route("/api/garaj-rf/<key_id>", methods=["POST"])
@login_required
def api_rf_press(key_id):
    try:
        k = rf_keys()[int(key_id.replace("rf", ""))]
        if not DEMO:
            cloud.hub_send_learned(k["hub"], k["remote_id"], k["code"])
        return jsonify(ok=True)
    except Exception as e:  # noqa: BLE001
        return jsonify(error=f"Kumanda sinyali gönderilemedi: {e}"), 502


# --- Burgaz: Ev RF Kumanda icindeki kapi tuslari (Mert 2026-12-07: "ev dis kapi" ve "garaj kapi ac") ---
DOOR_WORDS = ("kapı", "kapi", "garaj", "garage", "door")
BZ_DOOR_CATS = ("rf_garage_door", "rf_switch1")
_door_code = {}   # cihaz -> calisan komut kodu


@app.route("/api/burgaz/kapi/<device_id>", methods=["POST"])
@login_required
def api_bz_door_press(device_id):
    """Burgaz RF kapi alt cihazi: koy garaji gibi kisa bas-birak.
    Durumu bos gelen RF cihazlarda komut adini bilmiyoruz: adaylari sirayla dener, calisani hatirlar (Mert 2026-12-09)."""
    devs = get_devices()
    dev = next((d for d in devs if d["id"] == device_id and not is_koy(d["name"])), None)
    if not dev:
        return jsonify(error="Kapı cihazı bulunamadı."), 404
    if DEMO:
        return jsonify(ok=True)
    garage = dev["category"] == "rf_garage_door" or "garaj" in lower_tr(dev["name"])
    sc = find_scene(("garaj",), ("aç", "ac")) if garage else find_scene(("kapı", "kapi"), ("dış", "dis"), ("aç", "ac"))
    return _rf_door_press(dev, devs, sc)


def _rf_door_press(dev, devs, sc):
    """RF kapi/garaj alt cihazina bas-birak: once senaryo, sonra aday komut kodlari (Burgaz kapilari + koy garaji)."""
    device_id = dev["id"]
    if sc:   # Mert 2026-12-10: Tuya Smart'taki 'Tikla ve Calistir' senaryosu kapiyi direkt aciyor
        try:
            run_scene(sc)
            return jsonify(ok=True, how="senaryo", scene=sc["name"])
        except Exception as e:  # noqa: BLE001
            scene_err = str(e)
    else:
        scene_err = ""
    cands = []

    def add(c):
        if c and c not in cands:
            cands.append(c)
    add(_door_code.get(device_id))
    if SL is not None and SL.active:   # Smart Life cihazin komut listesini bedavaya veriyor
        for c, t in SL.functions(device_id).items():
            if str(t).lower() == "boolean":
                add(c)
    add(dev.get("switch_code"))
    # koyde ayni turdeki calisan cihazin kodu (koy garaji calisiyor)
    for d in devs:
        if d["category"] == dev["category"] and d["id"] != device_id:
            add(d.get("switch_code"))
    try:   # cihazin tarifi
        spec = cloud.request("GET", f"/v1.0/iot-03/devices/{device_id}/specification") or {}
        for f in spec.get("functions") or []:
            if str(f.get("type", "")).lower() == "boolean":
                add(f.get("code"))
    except Exception:  # noqa: BLE001
        pass
    try:   # nesne modeli (v2)
        m = cloud.request("GET", f"/v2.0/cloud/thing/{device_id}/model") or {}
        model = json.loads(m.get("model") or "{}") if isinstance(m.get("model"), str) else (m.get("model") or {})
        for sv in model.get("services") or []:
            for pr in sv.get("properties") or []:
                if (pr.get("typeSpec") or {}).get("type") == "bool" and "w" in str(pr.get("accessMode", "rw")):
                    add(pr.get("code"))
    except Exception:  # noqa: BLE001
        pass
    try:
        for x in cloud.shadow_properties(device_id):
            if isinstance(x.get("value"), bool):
                add(x["code"])
    except Exception:  # noqa: BLE001
        pass
    for c in ("switch_1", "switch", "control", "switch_on"):
        add(c)
    errs = []
    for code in cands[:8]:
        for how in ("v1", "v2"):
            try:
                if how == "v1":
                    tsend(device_id, code, True)
                else:
                    cloud.request("POST", f"/v2.0/cloud/thing/{device_id}/shadow/properties/issue",
                                  {"properties": json.dumps({code: True})})
            except Exception as e:  # noqa: BLE001
                errs.append(f"{code}/{how}: {str(e)[:60]}")
                continue
            _door_code[device_id] = code

            def release(code=code, how=how):
                time.sleep(1)
                try:
                    if how == "v1":
                        tsend(device_id, code, False)
                    else:
                        cloud.request("POST", f"/v2.0/cloud/thing/{device_id}/shadow/properties/issue",
                                      {"properties": json.dumps({code: False})})
                except Exception:  # noqa: BLE001
                    pass
            threading.Thread(target=release, daemon=True).start()
            return jsonify(ok=True, code=code, how=how)
    return jsonify(error="Kapı sinyali gönderilemedi. " + (f"Senaryo: {scene_err}; " if scene_err else "") + "Denenenler: " + "; ".join(errs)[:400]), 502


@app.route("/api/burgaz/kapilar")
@login_required
def api_bz_doors():
    out = []
    try:
        for i, k in enumerate(rf_keys()):
            hub, rem, name = k.get("hub_name", ""), k.get("remote_name", ""), k.get("name", "")
            text = lower_tr(rem + " " + name)
            if is_koy(hub, rem, name) or not any(w in text for w in DOOR_WORDS):
                continue
            if not (garage_hidden(hub) or garage_hidden(rem) or garage_hidden(name)):   # sadece ev / burgaz kumandasi
                continue
            garage = any(w in text for w in GARAGE_WORDS)
            label = "Garaj kapısı" if garage else ("Dış kapı" if "dış" in text or "dis " in text else name)
            out.append({"id": f"rf{i}", "name": label, "key": name, "confirm": garage})
    except Exception as e:  # noqa: BLE001  IR/RF servisi (gelistirici kotasi) okunamazsa cihaz yolu yine calissin
        rf_err = str(e)
    else:
        rf_err = ""
    # Asil yol (Mert 2026-12-08): RF kumanda tuslari Tuya'da ayri alt cihaz ("Ev dış kapı" rf_switch1, "Evdeki garaj" rf_garage_door),
    # koy garaji gibi: anahtar komutu gonderilir.
    try:
        for d in get_devices():
            nl = lower_tr(d["name"])
            if is_koy(d["name"]):
                continue
            if not (d["category"] in BZ_DOOR_CATS or (any(w in nl for w in DOOR_WORDS)
                                                      and (d["category"].startswith("rf") or d["category"] in ("qt", "ckmkzq")))):
                continue
            garage = d["category"] == "rf_garage_door" or any(w in nl for w in GARAGE_WORDS)
            out = [x for x in out if x["confirm"] != garage]   # ayni tur RF tus bulunduysa cihazi tercih et
            out.append({"id": "dev:" + d["id"], "name": "Garaj kapısı" if garage else "Dış kapı", "key": d["name"],
                        "confirm": garage, "online": d["online"]})
    except Exception:  # noqa: BLE001
        pass
    out.sort(key=lambda d: d["confirm"])      # dis kapi once, garaj sonra
    if request.args.get("ozet"):   # okunakli ozet: kumanda merkezi > kumanda > tus adlari
        keys = rf_keys(force=True)
        rems = collections.OrderedDict()
        for k in keys:
            rems.setdefault((k.get("hub_name", ""), k.get("remote_name", "")), []).append(k.get("name", ""))
        hubs = [d for d in get_devices() if d["category"] == "wnykq"]
        lines = [f"Hata: {_rf_cache.get('error')}" if _rf_cache.get("error") else ""]
        for d in hubs:
            try:
                rl = cloud.hub_remotes(d["id"]) if not DEMO else []
                lines.append(f"[{d['name']}] kumandalar: " + ", ".join(f"{r.get('remote_name')} (tür {r.get('category_id')})" for r in rl))
            except Exception as ex:  # noqa: BLE001
                lines.append(f"[{d['name']}] okunamadı: {ex}")
        # RF 'DIY' kumandalar Tuya'da bazen ayri (alt) cihaz olarak durur: ada ya da kategoriye gore listele
        for d in get_devices():
            nl = lower_tr(d["name"])
            if d["category"] in ("qt", "rf", "rfkzq", "infrared_diy", "wnykq") or any(w in nl for w in ("kapı", "kapi", "garaj", "kumanda", "rf")):
                try:
                    fn = cloud.request("GET", f"/v1.0/devices/{d['id']}/functions") if not DEMO else {}
                    codes = ", ".join(f.get("code", "") for f in (fn or {}).get("functions", []))
                except Exception as ex:  # noqa: BLE001
                    codes = f"okunamadı ({str(ex)[:60]})"
                try:
                    stl = cloud.request("GET", f"/v1.0/devices/{d['id']}/status") if not DEMO else []
                    sts = ", ".join(f"{x.get('code')}={x.get('value')}" for x in (stl or []))
                except Exception as ex:  # noqa: BLE001
                    sts = f"okunamadı ({str(ex)[:60]})"
                lines.append(f"Cihaz: {d['name']} · tür {d['category']} · {'çevrimiçi' if d['online'] else 'çevrimdışı'} · "
                             f"anahtar: {d.get('switch_code')} · durum: {sts or '-'} · komutlar: {codes or '-'}")
        for d in hubs:
            try:
                subs = cloud.request("GET", f"/v1.0/devices/{d['id']}/sub-devices") if not DEMO else []
                if subs:
                    lines.append(f"[{d['name']}] alt cihazlar: " + ", ".join(f"{x.get('name')} (tür {x.get('category')})" for x in subs))
            except Exception:  # noqa: BLE001
                pass
        for (h, r), names in rems.items():
            lines.append(f"{h} > {r}: {len(names)} tuş: " + ", ".join(names[:12]) + (" …" if len(names) > 12 else ""))
        return "<meta name=viewport content='width=device-width'><body style='font-family:sans-serif;font-size:15px;padding:12px'>" + \
            "".join(f"<p>{html_escape(x)}</p>" for x in lines if x) + "</body>"
    if request.args.get("ham"):   # teshis: Tuya'nin verdigi ham tus bilgisi (kod haric)
        keys = rf_keys(force=True)
        return jsonify(doors=out, error=_rf_cache.get("error"),
                       hubs=[d["name"] for d in get_devices() if d["category"] == "wnykq"],
                       keys=[{"hub": k.get("hub_name"), "remote": k.get("remote_name"), "name": k.get("name"),
                              "raw": k.get("raw")} for k in keys])
    if not out:   # neden bos? ekranda gosterilsin
        keys = _rf_cache.get("keys") or []
        why = _rf_cache.get("error") or ("Kumanda merkezinde öğrenilmiş tuş yok" if not keys else
                                         "Tuşlar: " + ", ".join(f'{k.get("remote_name", "")}/{k.get("name", "")}' for k in keys)[:300])
        return jsonify(doors=[], error=why)
    return jsonify(doors=out, error=(rf_err or None) if not out else None)


# --- Burgaz kapi sensoru gece alarmi (Mert 2026-12-07: 01:00'den sonra acilirsa Burgaz tableti ses cikarsin) ---
_door_seen = {}     # cihaz id -> Evim'in kapinin ACILDIGINI gordugu son an (kapali -> acik gecisi)
_door_prev = {}
_door_logs = {}     # cihaz id -> (sorgu zamani, Tuya kaydindaki son acilma)
BZ_KAPI_PATH = os.path.join(DATA_DIR, "burgaz_kapi.json")   # cihaz id -> son acilma (Mert 2026-12-29: ekranda yazar, yeniden baslayinca kaybolmaz)
_bz_kapi = {"d": None, "dene": {}}


def _bz_kapi_gecmis(did):
    """Hic bilinmiyorsa son acilmayi Tuya kaydindan (en fazla 7 gun) alir."""
    try:
        now_ms = int(time.time() * 1000)
        logs = cloud.report_logs(did, "doorcontact_state", now_ms - 7 * 86400 * 1000, now_ms)
        hits = [int(x.get("event_time", 0)) // 1000 for x in logs if str(x.get("value")).lower() in ("true", "1")]
        if hits:
            _bz_kapi_yaz(did, max(hits))
    except Exception:  # noqa: BLE001
        pass


def _bz_kapi_yaz(did, t):
    """Yeni acilma daha yeniyse kaydeder, bilinen son acilmayi verir."""
    if _bz_kapi["d"] is None:
        _bz_kapi["d"] = _load_json(BZ_KAPI_PATH) or {}
    if t and t > _bz_kapi["d"].get(did, 0):
        _bz_kapi["d"][did] = int(t)
        _save_json(BZ_KAPI_PATH, _bz_kapi["d"])
    return _bz_kapi["d"].get(did) or None


@app.route("/api/burgaz/kapi-durum")
@login_required
def api_bz_door_state():
    """Burgaz kapi sensorleri: su an acik mi ve en son ne zaman acildi.
    Hizli ac-kapa 10 sn'lik yoklamada kacmasin diye Tuya kaydina da bakar (20 sn onbellek)."""
    now = time.time()
    out = []
    for d in get_devices():
        if "door_open" not in d or is_koy(d["name"]):
            continue
        n = lower_tr(d["name"])
        if not (d.get("site") == "Lüleburgaz ev" or "burgaz" in n or "ev" in re.findall(r"\w+", n)):
            continue
        if d.get("door_open") and not _door_prev.get(d["id"], False) and d["id"] in _door_prev:
            _door_seen[d["id"]] = now
        _door_prev[d["id"]] = bool(d.get("door_open"))
        last = _door_seen.get(d["id"], 0)
        t, logged = _door_logs.get(d["id"], (0, 0))
        if not DEMO and now - t > 120:
            try:
                now_ms = int(now * 1000)
                logs = cloud.report_logs(d["id"], "doorcontact_state", now_ms - 15 * 60 * 1000, now_ms, size=20)
                hits = [int(x.get("event_time", 0)) // 1000 for x in logs if str(x.get("value")).lower() in ("true", "1")]
                logged = max(hits) if hits else logged
            except Exception:  # noqa: BLE001
                pass
            _door_logs[d["id"]] = (now, logged)
        kalici = _bz_kapi_yaz(d["id"], max(last, logged))
        if not kalici and not DEMO and now > _bz_kapi["dene"].get(d["id"], 0):
            _bz_kapi["dene"][d["id"]] = now + 6 * 3600
            threading.Thread(target=_bz_kapi_gecmis, args=(d["id"],), daemon=True).start()
        # last_open gece alarmi icin (son dakikalar), son ekrandaki yazi icin (kalici)
        out.append({"id": d["id"], "name": d["name"], "online": d["online"], "open": bool(d.get("door_open")),
                    "last_open": int(max(last, logged)) or None, "son": kalici})
    return jsonify(doors=out, now=int(now))


# --- Burgaz: Ev RF Kumanda icindeki TV kumandasinin kapatma (power) tusu -----------------
TV_WORDS = ("tv", "televizyon", "samsung")
POWER_WORDS = ("kapat", "power", "güç", "guc", "off", "aç/kapa")
_tv_cache = {"time": 0, "tv": None}


def find_tv(force=False):
    """Koy disindaki kumanda merkezinde (adinda 'ev' gecen once) TV kumandasini ve guc tusunu bul."""
    if DEMO:
        return {"hub": "d8", "hub_name": "Ev RF Kumanda", "remote_id": "tv1", "remote_name": "TV", "kind": "std",
                "category_id": 2, "key_id": 1, "key": "Power"}
    if not force and _tv_cache["tv"] and time.time() - _tv_cache["time"] < 600:
        return _tv_cache["tv"]
    hubs = [d for d in get_devices() if d["category"] in IR_HUB_CATS and not is_koy(d["name"])]
    hubs.sort(key=lambda d: "ev" not in re.findall(r"\w+", lower_tr(d["name"])))
    errors = []
    for h in hubs:
        try:
            remotes = cloud.hub_remotes(h["id"])
        except Exception as e:  # noqa: BLE001
            errors.append(f"{h['name']}: {e}")
            continue
        for r in remotes:
            name = r.get("remote_name") or ""
            if not (any(w in lower_tr(name) for w in TV_WORDS) or str(r.get("category_id")) == "2"):
                continue
            rid = r.get("remote_id")
            tv = {"hub": h["id"], "hub_name": h["name"], "remote_id": rid, "remote_name": name}
            try:   # ogrenilmis tuslu kumanda mi?
                codes = cloud.request("GET", f"/v1.0/infrareds/{h['id']}/remotes/{rid}/learning-codes") or []
            except Exception:  # noqa: BLE001
                codes = []
            for c in codes:
                if any(w in lower_tr(c.get("name") or c.get("key_name") or "") for w in POWER_WORDS):
                    tv.update(kind="learned", code=c.get("code"), key=c.get("name") or c.get("key_name"))
                    break
            if "kind" not in tv:
                try:
                    info = cloud.remote_keys(h["id"], rid)
                    keys = info.get("key_list") or []
                    k = next((k for k in keys if (k.get("key") or "").lower() in ("power", "poweroff", "power_off")), None) \
                        or next((k for k in keys if "power" in (k.get("key") or "").lower()), None)
                    if k:
                        tv.update(kind="std", category_id=info.get("category_id") or r.get("category_id") or 2,
                                  key_id=k.get("key_id"), key=k.get("key"))
                except Exception as e:  # noqa: BLE001
                    errors.append(f"{name}: {e}")
            if "kind" in tv:
                _tv_cache.update(time=time.time(), tv=tv)
                return tv
            errors.append(f"{name}: güç tuşu bulunamadı")
    raise TuyaError("TV kumandası bulunamadı" + (" (" + "; ".join(errors)[:300] + ")" if errors else ""))


@app.route("/api/burgaz/tv", methods=["GET", "POST"])
@login_required
def api_burgaz_tv():
    """GET: hangi kumanda/tus bulundu (teshis). POST: TV guc tusuna bas.
    Mert 2026-12-11: Tuya Smart'a TV ac/kapa 'Tikla ve Calistir' senaryosu ekledi -> once o calisir."""
    tv_words = ("tv", "televizyon", "televizyonu", "tele", "samsung")
    sc = find_scene(tv_words)
    if sc is None and SL is not None and SL.active and time.time() - _scene_cache["t"] > 20:
        _scene_cache["t"] = 0   # yeni eklenen senaryo icin listeyi tazele
        sc = find_scene(tv_words)
    if sc:
        if request.method == "GET":
            return jsonify(tv={"kind": "senaryo", "scene": sc["name"]})
        try:
            if not DEMO:
                run_scene(sc)
            return jsonify(ok=True, how="senaryo", scene=sc["name"])
        except Exception as e:  # noqa: BLE001
            return jsonify(error=f"TV senaryosu ({sc['name']}) çalışmadı: {e}"), 502
    try:
        tv = find_tv(force=request.method == "GET")
        if request.method == "GET":
            return jsonify(tv={k: v for k, v in tv.items() if k != "code"})
        if not DEMO:
            if tv["kind"] == "learned":
                cloud.hub_send_learned(tv["hub"], tv["remote_id"], tv["code"])
            else:
                cloud.remote_press(tv["hub"], tv["remote_id"], tv["category_id"], tv["key_id"], tv["key"])
        return jsonify(ok=True)
    except Exception as e:  # noqa: BLE001
        return jsonify(error=f"TV'ye sinyal gönderilemedi (Tuya Smart'ta adında 'TV' geçen senaryo da yok): {e}"), 502


# --- Telefon TV kumandasi (Mert 2026-12-18): Burgaz Samsung TV, IR kumanda merkezinden ---------------------------
TV_TUSLAR = {   # mantiksal tus -> Tuya standart / ogrenilmis tus adlarinda aranacak kaliplar (harf+rakam, kucuk)
    "ses_art": ("volumeup", "vol+", "volume+", "volup", "sesart", "ses+", "volplus"),
    "ses_azal": ("volumedown", "vol-", "volume-", "voldown", "sesazal", "ses-", "volminus"),
    "sessiz": ("mute", "sessiz", "sesikapat"),
    "kanal_art": ("channelup", "ch+", "channel+", "chup", "kanal+", "kanalart", "chplus"),
    "kanal_azal": ("channeldown", "ch-", "channel-", "chdown", "kanal-", "kanalazal", "chminus"),
    "yukari": ("up", "yukari", "navup"), "asagi": ("down", "asagi", "navdown"),
    "sol": ("left", "sol", "navleft"), "sag": ("right", "sag", "navright"),
    "ok": ("ok", "enter", "select", "tamam", "confirm"),
    "geri": ("back", "return", "geri", "exit"), "ana": ("home", "smarthub", "menu", "anasayfa"),
    "kaynak": ("source", "input", "kaynak", "tvav", "av"),
}
_tv_tus_cache = {"t": 0, "tuslar": None, "hata": ""}
# Mert 2026-12-18: gelistirici IR servisi kapali -> tuslar Tuya Smart 'Dokun-Calistir' senaryolariyla (TV ac/kapa gibi).
# Senaryo adinda TV kelimesi + asagidaki kelimeler gecmeli, orn. "TV ses aç", "TV ses kıs", "TV kanal ileri", "TV sessiz".
TV_SAHNE = {
    "ses_art": (("ses", "volume", "vol"), ("aç", "ac", "art", "artır", "arttır", "yükselt", "up", "yukarı", "arti", "artı")),
    "ses_azal": (("ses", "volume", "vol"), ("kıs", "kis", "azalt", "düşür", "down", "aşağı", "eksi")),
    "sessiz": (("sessiz", "mute", "sustur"),),
    "kanal_art": (("kanal", "channel", "ch"), ("ileri", "sonraki", "art", "yukarı", "up", "next", "arti", "artı")),
    "kanal_azal": (("kanal", "channel", "ch"), ("geri", "önceki", "azal", "aşağı", "down", "prev", "eksi")),
    "yukari": (("yukarı", "yukari", "up"),), "asagi": (("aşağı", "asagi", "down"),),
    "sol": (("sol", "left"),), "sag": (("sağ", "sag", "right"),),
    "ok": (("ok", "tamam", "enter", "seç"),), "geri": (("geri", "back", "dön"),),
    "ana": (("ana", "home", "menü", "menu", "hub"),), "kaynak": (("kaynak", "source", "input"),),
}
TV_KELIME = ("tv", "televizyon", "televizyonu", "tele", "samsung")


def tv_sahne(tus):
    if find_scene(TV_KELIME) is None and not _scene_cache.get("list"):
        return None
    for sc in _scene_cache.get("list") or []:
        if sc.get("enabled", True) is False or is_koy(sc["name"]):
            continue
        ws = re.split(r"[^0-9a-zçğıöşü]+", lower_tr(sc["name"]))
        if not any(w in ws for w in TV_KELIME):
            continue
        if not all(any(w in ws for w in g) for g in TV_SAHNE[tus]):
            continue
        # yon tuslari: ses/kanal senaryolarini yon sanma; "geri": kanal geri senaryosunu sanma
        if tus in ("yukari", "asagi", "sol", "sag", "ok", "geri", "ana") and any(w in ws for w in ("ses", "kanal", "volume", "channel", "vol", "ch")):
            continue
        return sc
    return None


def _tv_norm(s):
    return re.sub(r"[^a-z0-9+\-]", "", _tr_ascii(s or ""))


def tv_tuslar(force=False):
    """{mantiksal: (tur, veri)}; tur 'std' -> (category_id, key_id, key), 'learned' -> code."""
    if not force and _tv_tus_cache["tuslar"] is not None and time.time() - _tv_tus_cache["t"] < 600:
        return _tv_tus_cache["tuslar"]
    tv = find_tv()
    out = {}
    adaylar = []
    try:
        for c in cloud.request("GET", f"/v1.0/infrareds/{tv['hub']}/remotes/{tv['remote_id']}/learning-codes") or []:
            adaylar.append((_tv_norm(c.get("name") or c.get("key_name")), ("learned", c.get("code"))))
    except Exception:  # noqa: BLE001
        pass
    try:
        info = cloud.remote_keys(tv["hub"], tv["remote_id"])
        cat = info.get("category_id") or tv.get("category_id") or 2
        for k in info.get("key_list") or []:
            for ad in (k.get("key"), k.get("key_name")):
                if ad:
                    adaylar.append((_tv_norm(ad), ("std", (cat, k.get("key_id"), k.get("key")))))
    except Exception as e:  # noqa: BLE001
        _tv_tus_cache["hata"] = str(e)[:200]
    for mant, kaliplar in TV_TUSLAR.items():
        for ad, veri in adaylar:   # once tam eslesme, sonra icinde gecen
            if ad in kaliplar:
                out[mant] = veri
                break
        else:
            for ad, veri in adaylar:
                if len(ad) > 2 and any(len(k) > 2 and k in ad for k in kaliplar):
                    out[mant] = veri
                    break
    _tv_tus_cache.update(t=time.time(), tuslar=out)
    return out


@app.route("/api/telefon/tv", methods=["GET", "POST"])
@login_required
def api_telefon_tv():
    """GET: hangi tuslar var. POST {tus}: 'guc' -> Burgaz ekranindaki TV ac/kapa (senaryo ya da guc tusu), digerleri IR tus."""
    if request.method == "GET":
        sahne = [k for k in TV_TUSLAR if tv_sahne(k)]
        try:
            t = tv_tuslar(force=request.args.get("yenile") == "1")
            return jsonify(tuslar=sorted(set(t) | set(sahne)), sahne=sahne, hata=_tv_tus_cache.get("hata") or "")
        except Exception as e:  # noqa: BLE001
            return jsonify(tuslar=sorted(sahne), sahne=sahne, hata=str(e)[:200])
    tus = (request.get_json(silent=True) or {}).get("tus")
    if tus == "guc":
        return api_burgaz_tv()
    if tus not in TV_TUSLAR:
        return jsonify(error="Bilinmeyen tuş"), 400
    sc = tv_sahne(tus)
    if sc:
        try:
            if not DEMO:
                run_scene(sc)
            return jsonify(ok=True, how="senaryo", scene=sc["name"])
        except Exception as e:  # noqa: BLE001
            return jsonify(error=f"Senaryo ({sc['name']}) çalışmadı: {e}"[:250]), 502
    try:
        t = tv_tuslar().get(tus)
        if not t:
            return jsonify(error="Bu tuş için Tuya Smart'ta senaryo yok"), 404
        tv = find_tv()
        if not DEMO:
            if t[0] == "learned":
                cloud.hub_send_learned(tv["hub"], tv["remote_id"], t[1])
            else:
                cloud.remote_press(tv["hub"], tv["remote_id"], *t[1])
        return jsonify(ok=True)
    except Exception as e:  # noqa: BLE001
        return jsonify(error=f"TV'ye gönderilemedi: {e}"[:250]), 502


@app.route("/kumanda-tuslari")
@login_required
def page_rf_keys():
    """Teshis: kumanda merkezinde hangi ogrenilmis tuslar ve klimalar bulundu?"""
    import html
    keys = rf_keys(force=True)
    raw = []
    if not DEMO:
        for d in get_devices():
            if d["category"] in IR_HUB_CATS or d["category"].startswith("infrared") or "kumanda" in lower_tr(d["name"]):
                line = f"{html.escape(d['name'])} <small>({html.escape(d['category'])}, id …{html.escape(d['id'][-6:])})</small>"
                if d["category"] in IR_HUB_CATS:
                    try:
                        rs = cloud.hub_remotes(d["id"])
                        line += ": " + html.escape(", ".join(f"{r.get('remote_name')} [tür {r.get('category_id')}]" for r in rs) or "kumanda yok")
                    except Exception as e:  # noqa: BLE001
                        line += ": HATA " + html.escape(str(e))
                raw.append(f"<li>{line}</li>")
    acs = "".join(f"<li><b>{html.escape(r['hub_name'])}</b> · {html.escape(r['name'])} "
                  f"({'standart klima' if r['kind'] == 'std' else 'öğrenilmiş tuşlar: ' + html.escape(', '.join(k['name'] for k in r['keys']))})</li>"
                  for r in ac_remotes(force=True)) or "<li>Klima kumandası bulunamadı.</li>"
    rows = "".join(f"<li><b>{k['remote_name']}</b> · {k['name']}</li>" for k in keys) or "<li>Hiç öğrenilmiş tuş bulunamadı.</li>"
    err = f"<p style='color:#f87171'>Hata: {_rf_cache['error']}</p>" if _rf_cache.get("error") else ""
    return (f"<meta name=viewport content='width=device-width'><body style='font-family:sans-serif;background:#0d1117;color:#eee;padding:16px'>"
            f"<h2>Klima</h2><ul>{acs}</ul><h3>Kumanda merkezleri</h3><ul>{''.join(raw) or '<li>-</li>'}</ul><h2>Kumanda tuşları</h2>{err}<ul>{rows}</ul><p>Adında 'garaj' geçen tuşlar ana ekranda garaj düğmesi olur.</p>"
            f"<a href='/' style='color:#ffb648'>Evim'e dön</a></body>")


@app.route("/enerji-test")
@login_required
def page_energy_test():
    """Teshis: Tuya enerji analizorlerinin gecmis (istatistik) verisini veriyor mu?"""
    import html
    year = time.strftime("%Y")
    out = []
    for d in get_devices():
        if d.get("category") not in ENERGY_CATS:
            continue
        rows = []
        tries = [("İstatistik türleri", f"/v1.0/devices/{d['id']}/all-statistic-type")]
        for code in ("add_ele", "forward_energy_total"):
            tries.append((f"Aylık ({code})", f"/v1.0/devices/{d['id']}/statistics/months?code={code}"
                                              f"&start_month={year}01&end_month={year}12"))
        import datetime as _dt
        _t = _dt.date.today()
        for code in ("add_ele", "forward_energy_total"):
            tries.append((f"Günlük ({code}, bu ay)", f"/v1.0/devices/{d['id']}/statistics/days?code={code}"
                                                     f"&start_day={_t:%Y%m}01&end_day={_t:%Y%m%d}"))
        y0 = _t.year - 1
        tries.append(("Günlük (add_ele, geçen yıl bu ay)", f"/v1.0/devices/{d['id']}/statistics/days?code=add_ele"
                                                          f"&start_day={y0}{_t:%m}01&end_day={y0}{_t:%m}28"))
        for label, path in tries:
            if DEMO or cloud is None:
                res = "demo modu"
            else:
                try:
                    res = json.dumps(cloud.request("GET", path), ensure_ascii=False)[:600]
                except Exception as e:  # noqa: BLE001
                    res = "HATA: " + str(e)
            rows.append(f"<li><b>{label}</b>: <code>{html.escape(res)}</code></li>")
        codes = ", ".join(sorted(k for k in d if k in ("energy", "power", "current", "voltage")))
        out.append(f"<h3>{html.escape(d['name'])} <small>({d.get('category')})</small></h3>"
                   f"<p>Okunan değerler: {codes}</p><ul>{''.join(rows)}</ul>")
    _tuya_stats.clear()
    _day_stats.clear()
    return ("<meta name=viewport content='width=device-width'><body style='font-family:sans-serif;background:#0d1117;"
            "color:#eee;padding:16px;word-break:break-all'><h2>Enerji geçmişi testi</h2>"
            + ("".join(out) or "<p>Enerji analizörü bulunamadı.</p>")
            + "<a href='/' style='color:#ffb648'>Evim'e dön</a></body>")


@app.route("/kamera-olaylar")
@login_required
def page_cam_events():
    """Teshis (Mert 2026-12-14): Evim hangi kameradan hangi kodla 'hareket' aldi; Tuya uygulamasindaki listeyle karsilastirmak icin."""
    import html as _h
    rows = "".join(
        f"<tr><td>{time.strftime('%d.%m %H:%M:%S', time.localtime(t))}</td><td>{_h.escape(n)}</td>"
        f"<td>{'<br>'.join(_h.escape(c + ' = ' + v) for c, v in ev.items())}</td></tr>" for t, n, ev in _cam_log)
    return ("<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width'>"
            "<title>Kamera olayları</title><body style='background:#111;color:#eee;font-family:sans-serif;padding:12px'>"
            "<h3>Son kamera hareket olayları (Evim yeniden başlayınca silinir)</h3>"
            "<table border=1 cellpadding=6 style='border-collapse:collapse;font-size:14px'>"
            "<tr><th>Saat</th><th>Kamera</th><th>Gelen kod</th></tr>" + (rows or "<tr><td colspan=3>Henüz olay yok</td></tr>") +
            "</table></body>")


@app.route("/cihaz-test")
@login_required
def page_device_test():
    """Teshis: adinda verilen kelime gecen cihazlarin Tuya'dan gelen ham durum kodlari ve komutlari."""
    import html
    q = lower_tr(request.args.get("ad", ""))
    out = []
    raw = DEMO_DEVICES if DEMO else _fill_empty_status(tuya_raw(), max_age=0)
    for d in raw:
        if q and q not in lower_tr(d.get("name", "")):
            continue
        funcs = "demo modu"
        if not DEMO and "_sl_functions" not in d:
            try:
                res = cloud.request("GET", f"/v1.0/iot-03/devices/{d['id']}/functions")
                funcs = ", ".join(f"{f.get('code')} ({f.get('type')})" for f in res.get("functions", [])) or "yok"
            except Exception as e:  # noqa: BLE001
                funcs = "HATA: " + str(e)
        st = ", ".join(f"{x.get('code')}={x.get('value')}" for x in d.get("status", [])) or "boş"
        if d.get("_shadow_error"):
            st += " (ek okuma hatası: " + d["_shadow_error"] + ")"
        if "_sl_functions" in d:
            funcs = ", ".join(f"{c} ({t})" for c, t in d["_sl_functions"].items()) or "yok"
            funcs += " | durum kodları: " + (", ".join(d.get("_sl_codes") or []) or "yok") + " [Tuya Smart]"
            mq = d.get("_sl_mq")
            funcs += f" | yerel={d.get('_sl_local')} | anlık bildirim: " + (
                f"{int(time.time() - mq[0])} sn önce: {mq[1]}" if mq else
                f"bu cihazdan hiç gelmedi (toplam {SL.mq_count if SL else 0})")
        sm = simplify(d)
        sw = sm.get("switch_code")
        if sm.get("motion") is not None:
            sw = f"{sw} · hareket={sm['motion']}"
        out.append(f"<h3>{html.escape(d.get('name', ''))} <small>({html.escape(str(d.get('category')))}, "
                   f"{'çevrim içi' if d.get('online') else 'ÇEVRİM DIŞI'})</small></h3>"
                   f"<p><b>Durum:</b> <code>{html.escape(st)}</code></p>"
                   f"<p><b>Komutlar:</b> <code>{html.escape(funcs)}</code></p>"
                   f"<p><b>Evim'in kullandığı:</b> <code>{html.escape(str(sw))}</code></p>")
    return ("<meta name=viewport content='width=device-width'><body style='font-family:sans-serif;background:#0d1117;"
            "color:#eee;padding:16px;word-break:break-all'><h2>Cihaz testi</h2>"
            + ("".join(out) or "<p>Bu adda cihaz bulunamadı.</p>")
            + "<a href='/' style='color:#ffb648'>Evim'e dön</a></body>")


@app.route("/api/garaj/<device_id>", methods=["POST"])
@login_required
def api_garage(device_id):
    """Garaj kapisi: kisa bir 'bas-birak' sinyali gonder."""
    devs = get_devices()
    dev = next((d for d in devs if d["id"] == device_id and d.get("garage")), None)
    if not dev:
        return jsonify(error="Garaj cihazı bulunamadı."), 404
    cevap = _garaj_bas(device_id, dev, devs)
    if not isinstance(cevap, tuple) and is_koy(dev["name"]) and "tekli" not in lower_tr(dev["name"]):   # tuple = hata
        garaj_isik_iste()
    return cevap


def _garaj_bas(device_id, dev, devs):
    if DEMO:
        return jsonify(ok=True)
    # Mert 2026-12-12: koy garaji calismadi (gelistirici kotasi bitik). Tuya Smart'ta adinda koy + garaj gecen
    # Tikla-Calistir senaryosu varsa o; RF alt cihazsa Burgaz kapilari gibi aday kodlar (Smart Life uzerinden).
    sc = find_scene(("garaj", "garage"), koy=is_koy(dev["name"]))
    if sc or dev["category"] in BZ_DOOR_CATS or not dev.get("switch_code"):
        return _rf_door_press(dev, devs, sc)
    try:
        send_command(device_id, dev["switch_code"], True)
        if dev["category"] != "ckmkzq":
            # Normal role: kumanda dugmesine basmak gibi 1 sn sonra birak
            def release():
                time.sleep(1)
                try:
                    send_command(device_id, dev["switch_code"], False)
                except Exception:  # noqa: BLE001
                    pass
            threading.Thread(target=release, daemon=True).start()
        return jsonify(ok=True)
    except Exception as e:  # noqa: BLE001
        return jsonify(error=f"Garaj komutu gönderilemedi: {e}"), 502


# --- kamera kayitlari: surekli kayit + hareket isaretleri (kayit.py) -----------------------------------
KAYIT_HARIC_VARSAYILAN = ["salon"]   # Mert istegi: salon kamerasi kaydedilmez (ana ekranda da gizli)


def _kayit_haric(ad):
    haric = [lower_tr(w) for w in CONFIG.get("kayit_haric", KAYIT_HARIC_VARSAYILAN)]
    return any(w and w in lower_tr(ad or "") for w in haric)


def _kayit_kapali(ad):
    """Mert 2027-01-01: kanarya kamerasi kaydedilmesin (Ayarlar'dan acilabilir)."""
    if _guvercin_kam(ad):
        return not ayar("guvercin_izle")
    return any(w in lower_tr(ad or "") for w in BIRD_WORDS) and not ayar("kanarya_kayit")


def _guvercin_kam(ad):
    return "guvercin" in _tr_ascii(ad or "")


def _kanarya_kayit_sil():
    """Mert 2027-01-01: "Kanarya kaydini kapat, gecmis verileri de sil, sadece onunkini". BIR KEZ calisir."""
    isaret = os.path.join(DATA_DIR, "kanarya_kayit_silindi.json")
    if KAYIT is None or os.path.exists(isaret):
        return
    n = 0
    for bekle in (150, 180):   # yarim kalan parcalar kayda cevrilsin, ikinci turda onlar da gider
        time.sleep(bekle)
        if ayar("kanarya_kayit"):
            return
        for kid, ad in list(KAYIT.adlar.items()):
            if _kayit_kapali(ad) and not _guvercin_kam(ad) and not _kayit_haric(ad) and kid not in XIAOMI_AD:
                n += KAYIT.toplu_sil(kid, hareket_kalsin=True)
    _save_json(isaret, {"t": int(time.time()), "silinen": n})


def _kayit_kameralari():
    """Kaydedilecek kameralar: cevrim ici, Tuya Smart yolundan acilabilen (gelistirici kotasi harcanmasin).
    config.json "kayit": false hepsini kapatir; "kayit_haric": ["salon", ...] adinda gecenleri atlar."""
    if DEMO or not CONFIG.get("kayit", True):
        return []
    xi = [(k["id"], k["ad"]) for k in _xiaomi_kameralar() if k["id"] in XIAOMI_AD] if ayar("xiaomi_kayit") else []
    if SL is None or not SL.active:
        return xi
    devs = _cache.get("devs") or []
    return xi + [(d["id"], d["name"]) for d in devs
            if d.get("category") == "sp" and d.get("online") and SL.has(d["id"]) and not _kayit_haric(d["name"]) and not _kayit_kapali(d["name"])]


def _kayit_eksik():
    """Kaydedilmeyen kameralar ve nedeni (kayit sayfasinda gosterilir)."""
    out = []
    if DEMO:
        return out
    for d in _cache.get("devs") or []:
        if d.get("category") != "sp" or _kayit_haric(d["name"]):
            continue
        if not CONFIG.get("kayit", True):
            why = "kayıt ayarlardan kapalı"
        elif _kayit_kapali(d["name"]):
            why = "kayıt Ayarlar'dan kapalı"
        elif SL is None or not SL.active:
            why = "Tuya Smart bağlı değil"
        elif not SL.has(d["id"]):
            why = "Tuya Smart hesabında görünmüyor"
        elif not d.get("online"):
            why = "kamera çevrim dışı"
        else:
            continue
        out.append({"id": d["id"], "ad": d["name"], "neden": why})
    return out


_kayit_tur = {}    # kamera id -> son kullanilan yol: "rtsp" ya da "hls"
_kayit_rtsp = {}   # kamera id -> son RTSP basarisizliklarinin zamanlari


def _kayit_url(device_id):
    """Kayit icin yayin adresi: once RTSP (surekli akar), olmazsa HLS (Tuya HLS birkac saniyede donuyor).
    2026-12-25: RTSP bir kez aksayinca Evim yeniden baslayana kadar HLS'de kaliniyordu, 6 dk'da 8 sn kayit cikiyordu.
    Artik 10 dk icinde 3 RTSP hatasindan sonra sadece BIR parca HLS ile denenir, sonra yine RTSP."""
    if device_id in XIAOMI_AD:   # koydeki telefonun go2rtc'sinden, Tailscale uzerinden
        kok = _g2r()
        g = KOY_TELEFON.giris(kok)
        return (kok.replace("://", "://%s:%s@" % g) if g else kok) + f"/api/stream.mp4?src={device_id}&mp4=all"
    if SL is None or not SL.active or not SL.has(device_id):
        return None
    hatalar = [t for t in _kayit_rtsp.get(device_id, []) if time.time() - t < 600]
    turler = ["rtsp", "hls"]
    if len(hatalar) >= 3:
        turler, hatalar = ["hls", "rtsp"], []
    _kayit_rtsp[device_id] = hatalar
    hata = None
    for tur in turler:
        try:
            url = SL.stream_url(device_id, tur)
            if url:
                _kayit_tur[device_id] = tur
                return url
        except Exception as e:  # noqa: BLE001
            hata = e
    if hata:
        raise hata
    return None


def _kayit_basarisiz(device_id):
    if _kayit_tur.get(device_id) == "rtsp":
        _kayit_rtsp.setdefault(device_id, []).append(time.time())


def _kayit_usb_kok():
    """500 GB'lik USB SSD takiliysa oradaki kayit klasoru (Mert 2027-01-01 16:35, ssd-bagla.sh)."""
    return os.path.join(SSD_YER, "Evim kamera kayitlari") if os.path.ismount(SSD_YER) else None


def _kayit_eski_kokler():
    """Ayni gun 13:00-16:45 arasi 64 GB diske yazilanlar: okunur, SSD'ye tasinir."""
    yol = os.path.join(YEDEK.YER, "Evim kamera kayitlari")
    return [yol] if YEDEK.takili() and os.path.isdir(yol) else []


def _kayit_usbde(kid):
    return ayar("kayit_usb")


KAYIT = None if DEMO else Kayitci(os.path.join(HERE, "kayitlar"), _kayit_url, _kayit_kameralari,
                                   basarisiz=_kayit_basarisiz, ikincil=lambda kid: kid in XIAOMI_AD,
                                   ikinci_kok=_kayit_usb_kok, ikincide=_kayit_usbde,
                                   eski_kokler=_kayit_eski_kokler)


def _gun_araligi(gun):
    try:
        t0 = time.mktime(time.strptime(gun, "%Y-%m-%d"))
    except (TypeError, ValueError):
        t0 = time.mktime(time.strptime(time.strftime("%Y-%m-%d"), "%Y-%m-%d"))
    t1 = time.mktime(time.localtime(t0 + 26 * 3600)[:3] + (0, 0, 0, 0, 0, -1))   # yaz saati degisse de ertesi gun 00:00
    return t0, t1


@app.route("/kayitlar")
@login_required
def kayitlar_page():
    return render_template("kayitlar.html")


@app.route("/api/kayitlar")
@login_required
def api_kayitlar():
    if KAYIT is None:
        return jsonify(error="Demo modunda kayıt yok.", kameralar=[])
    kid = request.args.get("kamera", "")
    out = {"kameralar": [k for k in KAYIT.kamera_listesi() if not _kayit_haric(k["ad"])
                         and (k["kaydediyor"] or not _kayit_kapali(k["ad"]) or KAYIT.gunler(k["id"]))],
           "eksik": _kayit_eksik(), "durum": KAYIT.durum(), "simdi": int(time.time()), "uzak": _uzaktan()}
    if kid:
        gun = request.args.get("gun") or time.strftime("%Y-%m-%d")
        t0, t1 = _gun_araligi(gun)
        out.update(kamera=kid, gun=time.strftime("%Y-%m-%d", time.localtime(t0)), gun_basi=int(t0), gun_sonu=int(t1),
                   gunler=KAYIT.gunler(kid), parcalar=KAYIT.parcalar(kid, t0, t1),
                   hareketler=KAYIT.hareketler(kid, t0, t1))
    return jsonify(out)


_hafif_hata = {}


def _hafif_stderr(proc):
    satirlar = []
    for line in proc.stderr:
        satirlar.append(line.decode("utf-8", "replace").strip())
        satirlar = satirlar[-5:]
    hata = " | ".join(x for x in satirlar if x)
    if hata:
        _hafif_hata.update(son=hata[-400:], t=time.time())
        print("[kayit-hafif]", hata[-400:])


_hafif_proc = []          # calisan kucultmeler (en fazla 2; yenisi gelince en eskisi durur)
_hafif_kilit = threading.Lock()


def _uzaktan():
    """Istek Tailscale (100.64.0.0/10) uzerinden mi geldi (evin disindan izleniyor)."""
    ip = request.remote_addr or ""
    try:
        a, b = (int(x) for x in ip.split(".")[:2])
        return a == 100 and 64 <= b <= 127
    except ValueError:
        return False


@app.route("/kayit-hafif/<kid>/<dosya>")
@login_required
def kayit_hafif(kid, dosya):
    """Disaridan izlerken: kaydi kucultup (360p, ~500 kbps) akitarak gonder. ?ss= baslangic saniyesi."""
    yol = KAYIT.yol(kid, dosya) if KAYIT is not None else None
    if not yol:
        return "Kayıt yok.", 404
    try:
        ss = max(0.0, min(float(request.args.get("ss", 0)), 3600))
    except ValueError:
        ss = 0.0
    bil = KAYIT.bilgi_yol(yol) or {}
    if bil.get("sure"):
        ss = min(ss, max(0.0, bil["sure"] - 2))   # dosyanin sonundan oteye isteme (bos goruntu = hata 4)
    vf = "scale=-2:360:flags=fast_bilinear" + (",fps=12" if (bil.get("yukseklik") or 0) > 400 else "")
    cmd = ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-threads", "2", "-ss", f"{ss:.1f}", "-i", yol,
           "-map", "0:v:0", "-map", "0:a:0?", "-vf", vf, "-c:v", "libx264", "-preset", "ultrafast",
           "-tune", "zerolatency", "-b:v", "450k", "-maxrate", "550k", "-bufsize", "1100k", "-g", "24",
           "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "40k", "-ac", "1",
           "-movflags", "frag_keyframe+empty_moov+default_base_moof", "-f", "mp4", "pipe:1"]
    with _hafif_kilit:
        while len(_hafif_proc) >= 2:          # yeni istek eskisini durdurur (ileri sarinca eski akis bosuna calismasin)
            eski = _hafif_proc.pop(0)
            try:
                eski.kill()
            except Exception:  # noqa: BLE001
                pass
        try:
            proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        except Exception as e:  # noqa: BLE001
            return f"Küçültülemedi: {e}", 500
        _hafif_proc.append(proc)
    threading.Thread(target=_hafif_stderr, args=(proc,), daemon=True).start()
    ilk = proc.stdout.read(32768)    # hic goruntu cikmazsa nedeni ekranda yazsin
    if not ilk:
        proc.wait(timeout=10)
        with _hafif_kilit:
            if proc in _hafif_proc:
                _hafif_proc.remove(proc)
        time.sleep(0.3)
        if not _hafif_hata.get("son") or time.time() - _hafif_hata.get("t", 0) > 5:
            _hafif_hata["son"] = f"ffmpeg görüntü vermedi (çıkış kodu {proc.returncode})"
        _hafif_hata["t"] = time.time()
        return "Küçültülemedi: " + (_hafif_hata.get("son") or f"ffmpeg çıkış kodu {proc.returncode}"), 500

    def akit():
        try:
            yield ilk
            while True:
                parca = proc.stdout.read(32768)
                if not parca:
                    break
                yield parca
        finally:
            proc.kill()
            proc.wait()
            with _hafif_kilit:
                if proc in _hafif_proc:
                    _hafif_proc.remove(proc)

    return app.response_class(akit(), mimetype="video/mp4", headers={"Cache-Control": "no-store"})


@app.route("/api/kayit-bilgi/<kid>/<dosya>")
@login_required
def api_kayit_bilgi(kid, dosya):
    b = KAYIT.bilgi(kid, dosya) if KAYIT is not None else None
    b = b or {"error": "Kayıt okunamadı"}
    if KAYIT is not None and "error" not in b:
        b["anahtar"] = KAYIT.anahtar_kareler(KAYIT.yol(kid, dosya))
        b["yol_turu"] = _kayit_tur.get(kid)
    if _hafif_hata.get("son") and time.time() - _hafif_hata.get("t", 0) < 600:
        b["hafif_hata"] = _hafif_hata["son"]
    return jsonify(b)


# --- laptopun kendi kamerasi (Burgaz ekraninda kenardaki dugme) -------------------------------------
LCAM = LaptopKamera(CONFIG.get("laptop_kamera", "/dev/video0"), test=bool(os.environ.get("EVIM_TEST_KAMERA")))


@app.route("/api/laptop-kamera")
@login_required
def api_laptop_kamera():
    if request.args.get("teshis"):
        return jsonify(var=LCAM.var(), cihaz=LCAM.cihaz, hata=LCAM.hata, **LCAM.teshis())
    return jsonify(var=LCAM.var(), acik=LCAM.kare is not None, hata=LCAM.hata)


@app.route("/laptop-kamera.mjpg")
@login_required
def laptop_kamera_mjpg():
    if not LCAM.var():
        return "Laptopta kamera bulunamadı.", 404
    LCAM.iste()

    def akis():
        no, bas = -1, time.time()
        while time.time() - bas < 600:          # en fazla 10 dk; ekran yeniden baglanir
            LCAM.iste()
            no, kare = LCAM.bekle(no)
            if kare is None:
                if LCAM.hata:
                    break
                continue
            yield b"--kare\r\nContent-Type: image/jpeg\r\nContent-Length: " + str(len(kare)).encode() + b"\r\n\r\n" + kare + b"\r\n"

    return app.response_class(akis(), mimetype="multipart/x-mixed-replace; boundary=kare",
                              headers={"Cache-Control": "no-store"})


@app.route("/api/kayit-sil", methods=["POST"])
@login_required
def api_kayit_sil():
    if KAYIT is None:
        return jsonify(error="Demo modunda kayıt yok."), 400
    d = request.get_json(force=True) or {}
    kid = str(d.get("kamera", ""))
    if d.get("gun"):
        t0, t1 = _gun_araligi(d["gun"])
        n = KAYIT.toplu_sil(kid, t0, t1)
    else:
        n = KAYIT.toplu_sil(kid)
    return jsonify(ok=True, silinen=n)


@app.route("/kayit/<kid>/<dosya>")
@login_required
def kayit_dosya(kid, dosya):
    yol = KAYIT.yol(kid, dosya) if KAYIT is not None else None
    if not yol:
        return "Kayıt yok.", 404
    KAYIT.hvc1_duzelt(yol)   # eski H.265 kayitlar tarayicida acilsin diye etiketi bir kez duzelt
    return send_file(yol, mimetype="video/mp4", conditional=True, max_age=0)


# --- Salon kamerasi ozel (Mert 2026-12-30): goruntu icin uygulamanin PIN'inden ayri ikinci bir PIN sorulur ----------
# PIN kodda durmaz: sunucuda veri/salon_pin.json icinde ozetli. Bir kez girilen telefon/tablet hatirlanir; PIN degisirse hepsi yeniden sorar.
SALON_PIN_PATH = os.path.join(DATA_DIR, "salon_pin.json")
_salon_hata, _salon_kilit = {"n": 0, "kilit": 0}, threading.Lock()


def _salon_kam_mi(device_id):
    """Salon kamerasi mi? Taninmayan kimlik de salon sayilir (kilit acik kalmasin)."""
    d = next((d for d in get_devices() if d["id"] == device_id), None)
    if d is None:
        return True
    n = _tr_ascii(d["name"])
    return d.get("category") == "sp" and "salon" in n and "koy" not in n


def _salon_red():
    """Bu cihazda salon PIN'i girilmemisse 403 cevabi, girilmisse None."""
    d = _load_json(SALON_PIN_PATH) or {}
    if d.get("ozet") and hmac.compare_digest(str(session.get("salon") or ""), d["ozet"][:24]):
        return None
    return jsonify(error="Salon kamerası için PIN gerekli" if d.get("ozet") else "Salon kamerasının PIN'i henüz belirlenmedi", pin=bool(d.get("ozet"))), 403


def _salon_pin_bak(pin):
    """PIN dogruysa (None, ozet), degilse (hata cumlesi, None). Yanlislar ortak sayilir: 5 yanlis = 15 dk kilit."""
    with _salon_kilit:
        simdi = time.time()
        if simdi < _salon_hata["kilit"]:
            return f"Çok fazla yanlış deneme. {int((_salon_hata['kilit'] - simdi) // 60) + 1} dk sonra tekrar dene.", None
        d = _load_json(SALON_PIN_PATH) or {}
        if not d.get("ozet"):
            return "PIN henüz belirlenmedi", None
        if not hmac.compare_digest(_ks_ozet(pin, d["tuz"]), d["ozet"]):
            _salon_hata["n"] += 1
            if _salon_hata["n"] >= 5:
                _salon_hata.update(n=0, kilit=simdi + 900)
                return "5 kez yanlış girildi. 15 dakika kilitlendi.", None
            return "PIN yanlış", None
        _salon_hata["n"] = 0
        return None, d["ozet"]


@app.route("/api/telefon/salon-pin", methods=["POST"])
@login_required
def api_salon_pin():
    """{pin}: dogruysa bu telefon/tablet salon kamerasini acabilir."""
    hata, ozet = _salon_pin_bak(str((request.get_json(silent=True) or {}).get("pin") or ""))
    if hata:
        return jsonify(error=hata), 403
    session["salon"] = ozet[:24]
    return jsonify(ok=True)


@app.route("/api/telefon/kayit-hepsi", methods=["GET", "POST"])
@login_required
def api_telefon_kayit_hepsi():
    """Mert 2026-12-30: gecmis kamera kayitlarinin tumunu sil. Her seferinde PIN ister (salon PIN'iyle ayni). Su an yazilan parca kalir."""
    if KAYIT is None:
        return jsonify(error="Kayıt yok"), 400
    if request.method == "POST":
        hata, _ = _salon_pin_bak(str((request.get_json(silent=True) or {}).get("pin") or ""))
        if hata:
            return jsonify(error=hata), 403
        n = sum(KAYIT.toplu_sil(k["id"]) for k in KAYIT.kamera_listesi())
        if os.path.exists(GUVERCIN_KLIP):
            os.remove(GUVERCIN_KLIP)
        return jsonify(ok=True, silinen=n)
    d = KAYIT.durum()
    return jsonify(gb=d["kayit_gb"], en_eski=d["en_eski"], gun=d["sakla_gun"])


@app.route("/api/rapor/salon-pin", methods=["POST"])
def api_rapor_salon_pin():
    """Ilk PIN'i belirler; PIN varsa ancak eskisi de dogruysa degistirir. {pin, eski}"""
    if not _rapor_yetki():
        return jsonify(error="Anahtar geçersiz"), 403
    b = request.get_json(silent=True) or {}
    pin, d = str(b.get("pin") or ""), _load_json(SALON_PIN_PATH) or {}
    if not re.fullmatch(r"\d{4,8}", pin):
        return jsonify(error="PIN 4-8 rakam olmalı"), 400
    if os.path.exists(SALON_PIN_PATH) and not (d.get("ozet") and hmac.compare_digest(_ks_ozet(str(b.get("eski") or ""), d["tuz"]), d["ozet"])):
        return jsonify(error="PIN zaten var"), 409
    tuz = os.urandom(16).hex()
    _save_json(SALON_PIN_PATH, {"tuz": tuz, "ozet": _ks_ozet(pin, tuz)})
    return jsonify(ok=True)


_hafif_kam = {}
_hafif_kilit = threading.Lock()


def _kamera_adresi(device_id):
    if SL is not None and SL.active and SL.has(device_id):
        try:
            url = SL.stream_url(device_id)
            if url:
                return url
        except Exception:  # noqa: BLE001
            pass
    dev = next((d for d in get_devices() if d["id"] == device_id), None)
    return cloud.stream_url(device_id, dev.get("uid") if dev else None)


def _hafif(device_id):
    with _hafif_kilit:
        k = _hafif_kam.get(device_id)
        if k is None:
            k = _hafif_kam[device_id] = HafifKamera(lambda: _kamera_adresi(device_id))
        return k


@app.route("/api/kamera-hafif/<device_id>")
@login_required
def api_kamera_hafif(device_id):
    if _salon_kam_mi(device_id) and (red := _salon_red()):
        return red
    k = _hafif(device_id)
    return jsonify(acik=k.kare is not None, hata=k.hata, ffmpeg=shutil.which("ffmpeg") is not None)


@app.route("/kamera-hafif/<device_id>.mjpg")
@login_required
def kamera_hafif_mjpg(device_id):
    """Eski tablet icin hafif canli goruntu: Evim kucultur, tablet sadece JPEG gosterir."""
    if _salon_kam_mi(device_id) and (red := _salon_red()):
        return red
    if DEMO or not shutil.which("ffmpeg"):
        return "ffmpeg yok", 404
    k = _hafif(device_id)
    k.hata = None
    k.iste()

    def akis():
        no, bas = -1, time.time()
        while time.time() - bas < 600:
            k.iste()
            no, kare = k.bekle(no)
            if kare is None:
                if k.hata:
                    break
                continue
            yield b"--kare\r\nContent-Type: image/jpeg\r\nContent-Length: " + str(len(kare)).encode() + b"\r\n\r\n" + kare + b"\r\n"

    return app.response_class(akis(), mimetype="multipart/x-mixed-replace; boundary=kare",
                              headers={"Cache-Control": "no-store"})


_hizli_acik = {"n": 0}
_hizli_olcum = []   # son acilislarin suresi (goruntu yok, sadece sayilar): rapor/salon-hiz


def _hizli_akis(url):
    """Kameranin RTSP yayinini hic bozmadan (video kopyalanir, islemci yormaz) kucuk parcali MP4 olarak verir.
    (ilk parca, surec) doner; 12 sn'de goruntu gelmezse None. Adres hata yazilarina girmesin diye stderr atilir."""
    cmd = ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "quiet", "-fflags", "+genpts+nobuffer", "-flags", "low_delay",
           "-analyzeduration", "1500000", "-probesize", "1000000", "-rtsp_transport", "tcp", "-timeout", "10000000", "-i", url,
           "-map", "0:v:0", "-map", "0:a:0?", "-c:v", "copy", "-c:a", "aac", "-b:a", "48k", "-max_interleave_delta", "500000",
           "-f", "mp4", "-movflags", "+empty_moov+default_base_moof+delay_moov", "-frag_duration", "250000", "-flush_packets", "1", "pipe:1"]
    p = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=0)
    if select.select([p.stdout], [], [], 12)[0]:
        ilk = p.stdout.read(65536)
        if ilk:
            return ilk, p
    p.kill()
    p.wait()
    return None


@app.route("/kamera-hizli/<device_id>.mp4")
@login_required
def kamera_hizli(device_id):
    """Burgaz ekrani, salon kamerasi (Mert 2026-12-30 "biraz gec geliyor"): Tuya'nin HLS'i yerine laptoptan canli akis."""
    if _salon_kam_mi(device_id) and (red := _salon_red()):
        return red
    if not shutil.which("ffmpeg") or SL is None or not SL.active or not SL.has(device_id) or _hizli_acik["n"] >= 4:
        return "yok", 503
    try:
        a = _hizli_akis(SL.stream_url(device_id, "rtsp") or "")
    except Exception:  # noqa: BLE001
        a = None
    if a is None:
        return "yayin gelmedi", 502
    ilk, p = a

    def akis():
        _hizli_acik["n"] += 1
        try:
            yield ilk
            while select.select([p.stdout], [], [], 10)[0]:
                b = p.stdout.read(65536)
                if not b:
                    break
                yield b
        finally:
            _hizli_acik["n"] -= 1

    r = app.response_class(akis(), mimetype="video/mp4", headers={"Cache-Control": "no-store"})
    r.call_on_close(lambda: (p.kill(), p.wait()))
    return r


@app.route("/api/kamera-olcum", methods=["POST"])
@login_required
def api_kamera_olcum():
    """Ekran kac ms'de goruntu aldigini ve canlinin kac sn gerisinde kaldigini yazar (yalniz sayi)."""
    b = request.get_json(silent=True) or {}
    try:
        _hizli_olcum.append({"t": int(time.time()), "yol": "hizli" if b.get("yol") == "hizli" else "eski",
                             "ilk_ms": int(b.get("ilk_ms") or 0), "geri_sn": round(float(b.get("geri_sn") or 0), 1)})
    except (TypeError, ValueError):
        return jsonify(error="sayi"), 400
    del _hizli_olcum[:-30]
    return jsonify(ok=True)


@app.route("/api/rapor/salon-hiz")
def api_rapor_salon_hiz():
    if not _rapor_yetki():
        return jsonify(error="Anahtar geçersiz"), 403
    return jsonify(olcum=_hizli_olcum, acik=_hizli_acik["n"])


@app.route("/api/kamera/<device_id>")
@login_required
def api_camera(device_id):
    if _salon_kam_mi(device_id) and (red := _salon_red()):
        return red
    if DEMO:
        return jsonify(error="Demo modunda kamera görüntüsü yok."), 400
    dev = next((d for d in get_devices() if d["id"] == device_id), None)
    sl_err = ""
    if SL is not None and SL.active and SL.has(device_id):   # Tuya Smart hesabiyla (gelistirici video servisi gerekmez)
        try:
            url = SL.stream_url(device_id)
            if url:
                return jsonify(url=url, via="smartlife")
            sl_err = "Tuya Smart adres vermedi"
        except Exception as e:  # noqa: BLE001
            sl_err = f"Tuya Smart: {e}"
    try:
        url = cloud.stream_url(device_id, dev.get("uid") if dev else None)
        if not url:
            raise TuyaError("adres boş geldi")
        return jsonify(url=url, via="gelistirici")
    except Exception as e:  # noqa: BLE001
        return jsonify(error=f"Kamera açılamadı: {e}" + (f" ({sl_err})" if sl_err else "") +
                       ". Tuya projesinde 'IoT Video Live Stream' servisi süresi dolmuş olabilir."), 502


@app.route("/api/devices/<device_id>", methods=["POST"])
@login_required
def api_command(device_id):
    data = request.get_json(force=True)
    try:
        send_command(device_id, data["code"], data["value"])
        return jsonify(ok=True)
    except (TuyaError, Exception) as e:  # noqa: BLE001
        return jsonify(error=f"Komut gönderilemedi: {e}"), 502


# --- guncelleme ----------------------------------------------------------------
def git(*args):
    return subprocess.run(["git", "-C", HERE, *args], capture_output=True, text=True, timeout=120)


def _head():
    try:
        return subprocess.run(["git", "-C", HERE, "rev-parse", "HEAD"], capture_output=True, text=True, timeout=20).stdout.strip()
    except Exception:  # noqa: BLE001
        return ""


RUNNING_HEAD = _head()   # Evim acilirken hangi surumdeydi


def current_version():
    r = git("log", "-1", "--format=%h · %cd", "--date=format:%d.%m.%Y %H:%M")
    return r.stdout.strip() if r.returncode == 0 else "bilinmiyor"


def restart_soon():
    """Guncellemeden sonra ayni surec yerinde yeniden baslar (os.execv).

    Surec numarasi degismedigi icin evim-baslat.sh / acilis dongusu bir sey fark etmez,
    iki kopyanin yarismasi ya da kimsenin baslatmamasi olmaz.
    """
    def _go():
        time.sleep(1.5)
        # Werkzeug dinleme soketini miras birakilir yapiyor; kapat ki yeni surum portu alabilsin
        fd = os.environ.pop("WERKZEUG_SERVER_FD", None)
        if fd and fd.isdigit():
            try:
                os.close(int(fd))
            except OSError:
                pass
        if os.name == "nt" and os.environ.get("EVIM_LOOP"):
            os._exit(0)   # Windows: baslatma dongusu (evim-baslat.bat) yeni surumu acar
        env = dict(os.environ, EVIM_RESTART="1")
        try:
            if KAYIT is not None:
                KAYIT.durdur()
        except Exception:  # noqa: BLE001
            pass
        try:
            os.execve(sys.executable, [sys.executable, os.path.join(HERE, "app.py")], env)
        except OSError:
            os._exit(1)   # olmazsa en azindan cik; dongu yeniden baslatir
    threading.Thread(target=_go, daemon=True).start()


# --- tasima kodu: yeni sunucu (laptop) eski Evim'den (tablet) yedegi kodla alir ------------
# Laptopta /yedek-al -> tablete "kod goster" der -> tablet ekraninda 6 haneli kod cikar (5 dk)
# -> kod laptopa yazilir -> laptop tabletten /yedek?kod=... ile yedegi ceker ve kendine yukler.
_move = {"code": None, "exp": 0, "asked": 0}


def move_info():
    return {"code": _move["code"], "left": int(_move["exp"] - time.time())} if _move["code"] and time.time() < _move["exp"] else None


@app.route("/api/tasima-kodu", methods=["GET", "POST"])
def api_move_code():
    if via_internet():
        return jsonify(error="Sadece ev ağından"), 403
    if request.method == "GET":      # tablet ekrani kodu gostermek icin sorar (kodu sadece kendi ekranina verir)
        return jsonify(move=move_info() if is_local() or giris_var() or not PIN else None)
    if time.time() - _move["asked"] < 10:
        return jsonify(error="Biraz bekle"), 429
    _move.update(code=f"{random.SystemRandom().randint(0, 999999):06d}", exp=time.time() + 300, asked=time.time(), tries=0)
    return jsonify(ok=True)


@app.route("/yedek-al", methods=["GET", "POST"])
def page_pull_backup():
    if not is_local():
        return "Bu sayfa sadece Evim'in çalıştığı bilgisayardan açılır (http://localhost:5000/yedek-al).", 403
    import html
    import requests
    style = ("<meta name=viewport content='width=device-width'><body style='font-family:sans-serif;background:#0d1117;"
             "color:#eee;padding:24px;font-size:18px;max-width:640px'><h2>Tabletteki ayarları buraya al</h2>")
    inp = "font-size:22px;padding:10px;border-radius:10px;border:0;width:260px"
    btn = "font-size:20px;padding:12px 20px;border-radius:12px;border:0;background:#ffb648;color:#222;font-weight:700"
    ip = (request.values.get("ip") or "192.168.1.163").strip()
    if not re.fullmatch(r"[0-9.]{7,15}", ip):
        ip = "192.168.1.163"
    base = f"http://{ip}:5000"
    step = request.values.get("adim", "")
    msg = ""
    if step == "kod":
        try:
            r = requests.post(base + "/api/tasima-kodu", timeout=10)
            if r.status_code == 404:
                msg = "Tablettaki Evim eski sürüm. Tablette Güncelle'ye bas, 1 dk sonra tekrar dene."
            else:
                return (style + f"<p>✅ Tabletin ekranında <b>6 haneli bir kod</b> çıktı (5 dakika geçerli).</p>"
                        f"<form method=post><input type=hidden name=ip value='{html.escape(ip)}'><input type=hidden name=adim value=al>"
                        f"<p>Kodu buraya yaz:</p><p><input name=kod inputmode=numeric maxlength=6 autofocus style='{inp}'></p>"
                        f"<p><button style='{btn}'>Ayarları al</button></p></form></body>")
        except Exception as e:  # noqa: BLE001
            msg = f"Tablete ulaşılamadı ({html.escape(ip)}). Tablet açık ve aynı WiFi'de mi? Hata: {html.escape(str(e))[:120]}"
    elif step == "al":
        kod = re.sub(r"\D", "", request.values.get("kod", ""))
        try:
            r = requests.get(base + "/yedek", params={"kod": kod}, timeout=30)
            if r.status_code != 200 or not r.content.startswith(b"PK"):
                msg = "Kod yanlış ya da süresi geçmiş. Baştan 'Kod iste'ye bas."
            else:
                import io
                n = _restore_zip(io.BytesIO(r.content))
                restart_soon()
                return (style + f"<p>🎉 {n} dosya tabletten alındı. Evim yeniden başlıyor, 10 saniye sonra ana sayfa açılacak…</p>"
                        "<script>setTimeout(()=>location.href='/',10000)</script></body>")
        except Exception as e:  # noqa: BLE001
            msg = f"Yedek alınamadı: {html.escape(str(e))[:150]}"
    return (style + (f"<p style='color:#f87171'>{msg}</p>" if msg else "")
            + "<p>1. Tablet açık olsun ve Evim ekranı görünsün.</p>"
            + f"<form method=post><input type=hidden name=adim value=kod><p>Tabletin adresi:</p>"
            f"<p><input name=ip value='{html.escape(ip)}' style='{inp}'></p>"
            f"<p><button style='{btn}'>Kod iste</button></p></form>"
            "<p style='color:#aaa;font-size:15px'>Tablet ekranında kod çıkacak, onu bir sonraki adımda buraya yazacaksın.</p></body>")


# --- yedek: baska cihaza tasimak icin ayarlar + enerji kayitlari + sulama ---------
BACKUP_FILES = ("config.json", "energy_log.json", "fiyat.json")


@app.route("/yedek")
def page_backup():
    # yedekte Tuya anahtarlari var: tasima kodu, PIN girisi ya da tabletin kendisi gerekir
    kod = request.args.get("kod", "")
    if kod and via_internet():
        return "Sadece ev ağından.", 403
    if kod:
        if not (_move["code"] and time.time() < _move["exp"]):
            return "Kod yok ya da süresi geçti.", 403
        if not hmac.compare_digest(kod, _move["code"]):
            _move["tries"] = _move.get("tries", 0) + 1
            if _move["tries"] >= 5:          # 5 yanlis denemede kod iptal
                _move.update(code=None, exp=0)
            return "Kod yanlış.", 403
        _move.update(code=None, exp=0)       # tek kullanimlik
    elif is_local():
        pass                                  # tabletin kendisi (Termux curl) her zaman alabilir
    elif PIN and not giris_var():
        return redirect(url_for("login"))
    elif not PIN:
        return "Yedek sadece Evim'in çalıştığı cihazdan (ya da PIN koyunca) indirilebilir.", 403
    import io
    import zipfile
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name in BACKUP_FILES:
            if os.path.exists(os.path.join(HERE, name)):
                z.write(os.path.join(HERE, name), name)
        if os.path.isdir(DATA_DIR):
            for root, dirs, files in os.walk(DATA_DIR):
                if _kilit_icinde(os.path.realpath(root)):   # sifreli klasorun ici yedekle disari cikmasin
                    dirs[:] = []
                    continue
                for f in (x for x in files if not x.startswith(("samsung_bul", "yuz"))):      # Samsung hesabinin kalici izni ve yuz izi yedege girmez
                    full = os.path.join(root, f)
                    z.write(full, os.path.relpath(full, HERE).replace(os.sep, "/"))
    buf.seek(0)
    return send_file(buf, mimetype="application/zip", as_attachment=True,
                     download_name="evim-yedek-" + time.strftime("%Y%m%d") + ".zip")


def _restore_zip(fileobj):
    import zipfile
    n = 0
    with zipfile.ZipFile(fileobj) as z:
        for info in z.infolist():
            name = info.filename.replace("\\", "/")
            ok = name in BACKUP_FILES or (name.startswith("veri/") and ".." not in name and not name.endswith("/"))
            if not ok:
                continue
            dest = os.path.join(HERE, *name.split("/"))
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            with z.open(info) as src, open(dest, "wb") as out:
                out.write(src.read())
            n += 1
    return n


@app.route("/yedek-yukle", methods=["GET", "POST"])
@login_required
def page_restore():
    import zipfile
    style = ("<meta name=viewport content='width=device-width'><body style='font-family:sans-serif;background:#0d1117;"
             "color:#eee;padding:16px'><h2>Yedeği geri yükle</h2>")
    if request.method == "GET":
        return (style + "<p>Eski Evim'den indirdiğin <b>evim-yedek-....zip</b> dosyasını seç.</p>"
                "<form method=post enctype=multipart/form-data><input type=file name=f accept='.zip'> "
                "<button>Yükle</button></form></body>")
    f = request.files.get("f")
    if not f:
        return style + "<p>Dosya seçilmedi.</p><a href='/yedek-yukle' style='color:#ffb648'>Geri</a></body>", 400
    try:
        n = _restore_zip(f.stream)
    except zipfile.BadZipFile:
        return style + "<p>Bu bir Evim yedeği değil.</p><a href='/yedek-yukle' style='color:#ffb648'>Geri</a></body>", 400
    restart_soon()
    return (style + f"<p>{n} dosya yüklendi. Evim yeniden başlıyor, 10 saniye sonra ana sayfaya geçiliyor…</p>"
            "<script>setTimeout(()=>location.href='/',10000)</script></body>")


@app.route("/api/surum")
@login_required
def api_version():
    """Surum bilgisi. ?kontrol=1 ile GitHub'da yeni surum var mi bakar."""
    out = {"version": current_version(), "new": False, "running": RUNNING_HEAD, "bekleyen": len(_bekleyenler())}
    if request.args.get("kontrol") and os.path.isdir(os.path.join(HERE, ".git")):
        if git("fetch", "-q", "origin").returncode == 0:
            behind = git("rev-list", "--count", "HEAD..@{u}").stdout.strip()
            out["new"] = behind.isdigit() and int(behind) > 0
    return jsonify(out)


@app.route("/api/guncelle", methods=["POST"])
@login_required
def api_update():
    if not os.path.isdir(os.path.join(HERE, ".git")):
        return jsonify(error="Bu kurulum güncellemeyi desteklemiyor. Kurulum komutunu bir kere yeniden çalıştır."), 400
    before = git("rev-parse", "HEAD").stdout.strip()
    r = git("pull", "--ff-only")
    if r.returncode != 0:
        return jsonify(error="Güncelleme indirilemedi: " + (r.stderr or r.stdout).strip()[-300:]), 502
    after = git("rev-parse", "HEAD").stdout.strip()
    if before == after and after == RUNNING_HEAD:
        return jsonify(updated=False, version=current_version())
    if before == after:
        # Kod daha once indirilmis ama Evim eski surumle calismaya devam ediyor: sadece yeniden baslat
        restart_soon()
        return jsonify(updated=True, version=current_version())
    if "requirements.txt" in git("diff", "--name-only", before, after).stdout:
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", "-r", os.path.join(HERE, "requirements.txt")],
                       capture_output=True, timeout=600)
    restart_soon()
    return jsonify(updated=True, version=current_version())


_son_yukleme = [0.0]     # dosya yuklemesi surerken otomatik guncelleme beklesin (Mert 2026-12-20)


def _auto_updater():
    """10 dakikada bir GitHub'a bakar; yeni surum varsa indirir ve Evim'i yeniden baslatir.
    Acik ekranlar 1 dk icinde kendini yeniler. Evden ayrilma geri sayimi sirasinda beklenir."""
    time.sleep(120)
    while True:
        try:
            if os.path.isdir(os.path.join(HERE, ".git")) and not leave_running() \
                    and time.time() - _son_yukleme[0] > 300 \
                    and git("fetch", "-q", "origin").returncode == 0:
                behind = git("rev-list", "--count", "HEAD..@{u}").stdout.strip()
                if behind.isdigit() and int(behind) > 0:
                    before = git("rev-parse", "HEAD").stdout.strip()
                    if git("pull", "--ff-only").returncode == 0:
                        after = git("rev-parse", "HEAD").stdout.strip()
                        if "requirements.txt" in git("diff", "--name-only", before, after).stdout:
                            subprocess.run([sys.executable, "-m", "pip", "install", "-q", "-r",
                                            os.path.join(HERE, "requirements.txt")], capture_output=True, timeout=600)
                        restart_soon()
                        return
        except Exception:  # noqa: BLE001
            pass
        time.sleep(600)


def local_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except OSError:
        return "127.0.0.1"


# --- internet hizi (Mert 2026-12-11): sunucunun bulundugu evin interneti -------------------------
# Ping (gecikme) her dakika, hiz testi (Cloudflare) 30 dk'da bir ve istenince. Kayit veri/internet.json (7 gun).
NET_TEST_EVERY = 1800
_net = {"pings": collections.deque(maxlen=1440), "tests": None, "running": False, "last_err": ""}


def _net_path():
    return os.path.join(HERE, "veri", "internet.json")


def _net_tests():
    if _net["tests"] is None:
        _net["tests"] = (_load_json(_net_path()) or {}).get("tests", [])
    return _net["tests"]


def _net_ping():
    """1.1.1.1:443'e TCP baglanti suresi (ms), 3 denemenin ortancasi; baglanamazsa None."""
    out = []
    for _ in range(3):
        t = time.time()
        try:
            with socket.create_connection(("1.1.1.1", 443), timeout=3):
                out.append((time.time() - t) * 1000)
        except OSError:
            pass
    return round(sorted(out)[len(out) // 2], 1) if out else None


def _net_speedtest():
    if _net["running"]:
        return
    _net["running"] = True
    try:
        ping = _net_ping()
        t = time.time(); got = 0
        with requests.get("https://speed.cloudflare.com/__down?bytes=20000000", stream=True, timeout=30) as r:
            r.raise_for_status()
            for chunk in r.iter_content(65536):
                got += len(chunk)
                if time.time() - t > 15:
                    break
        down = got * 8 / max(time.time() - t, 0.001) / 1e6
        data = os.urandom(4000000)
        t = time.time()
        requests.post("https://speed.cloudflare.com/__up", data=data, timeout=30).raise_for_status()
        up = len(data) * 8 / max(time.time() - t, 0.001) / 1e6
        tests = _net_tests()
        tests.append([int(time.time()), round(down, 1), round(up, 1), ping])
        cut = time.time() - 7 * 86400
        _net["tests"] = [x for x in tests if x[0] >= cut]
        _net["last_err"] = ""
        os.makedirs(os.path.join(HERE, "veri"), exist_ok=True)
        _save_json(_net_path(), {"tests": _net["tests"]})
    except Exception as e:  # noqa: BLE001
        _net["last_err"] = str(e)[:200]
    finally:
        _net["running"] = False


# --- sunucu (laptop) durumu: islemci, sicaklik, bellek, disk, acik kalma suresi ----------------------
_sunucu = {"cpu": None, "gecmis": collections.deque(maxlen=360), "_onceki": None}


def _cpu_oku():
    with open("/proc/stat") as f:
        p = [int(x) for x in f.readline().split()[1:]]
    bos = p[3] + (p[4] if len(p) > 4 else 0)
    return sum(p), bos


def _sicaklik():
    """En sicak islemci sensoru (C). coretemp/acpitz; yoksa None."""
    vals = []
    import glob
    for yol in glob.glob("/sys/class/hwmon/hwmon*/temp*_input") + glob.glob("/sys/class/thermal/thermal_zone*/temp"):
        try:
            with open(yol) as f:
                v = int(f.read().strip()) / 1000
            if 5 < v < 125:
                vals.append(v)
        except (OSError, ValueError):
            pass
    return round(max(vals)) if vals else None


def _sunucu_path():
    return os.path.join(DATA_DIR, "sunucu_gecmis.json")


def _sunucu_loop():
    # Mert 2026-12-15: son 1 saatlik CPU/sicaklik Evim yeniden baslayinca kayboluyordu -> dakikada bir diske yaz, acilista oku
    try:
        eski = _load_json(_sunucu_path()) or []
        sinir = time.time() - 3600
        _sunucu["gecmis"].extend(x for x in eski if isinstance(x, list) and len(x) >= 2 and x[0] > sinir)
    except Exception:  # noqa: BLE001
        pass
    son_kayit = 0
    while True:
        if time.time() - son_kayit > 60 and _sunucu["gecmis"]:
            son_kayit = time.time()
            try:
                with open(_sunucu_path(), "w") as f:
                    json.dump(list(_sunucu["gecmis"]), f)
            except OSError:
                pass
        try:
            top, bos = _cpu_oku()
            o = _sunucu["_onceki"]
            if o and top > o[0]:
                _sunucu["cpu"] = round(100 * (1 - (bos - o[1]) / (top - o[0])))
            _sunucu["_onceki"] = (top, bos)
            if _sunucu["cpu"] is not None:
                _sunucu["gecmis"].append([int(time.time()), _sunucu["cpu"], _sicaklik()])
        except Exception:  # noqa: BLE001  (Linux degilse sessizce gec)
            pass
        time.sleep(10)


@app.route("/api/sunucu")
@login_required
def api_sunucu():
    out = {"cpu": _sunucu["cpu"], "sicaklik": _sicaklik(), "gecmis": list(_sunucu["gecmis"])}
    try:
        mem = {}
        with open("/proc/meminfo") as f:
            for line in f:
                k, v = line.split(":", 1)
                mem[k] = int(v.split()[0]) * 1024
        out["ram_top"] = mem.get("MemTotal")
        out["ram_kul"] = mem.get("MemTotal", 0) - mem.get("MemAvailable", 0)
    except (OSError, ValueError):
        pass
    try:
        du = shutil.disk_usage(HERE)
        out.update(disk_top=du.total, disk_kul=du.used, disk_bos=du.free)
    except OSError:
        pass
    try:
        with open("/proc/uptime") as f:
            out["acik_sn"] = int(float(f.read().split()[0]))
        with open("/proc/loadavg") as f:
            out["yuk"] = float(f.read().split()[0])
        out["cekirdek"] = os.cpu_count()
    except (OSError, ValueError):
        pass
    fis, pil, durum = _pil_oku()
    if fis is not None:
        out["fis"] = fis
    if pil is not None:
        out.update(pil=pil, pil_durum=durum)
    out["diskler"] = _disk_bilgi()
    out["yukleme"] = _yukleme_gunluk(14)
    out["telefon"] = _telefon_yedek()   # Mert 2026-12-29: Burgaz ekraninda iki telefonun son yedegi
    n = _load_json(YEDEK_NOT_PATH)
    if n.get("not") and ayar("yedek_not"):
        out["yedek_not"] = {"t": n["t"], "not": n["not"]}
    return jsonify(out)


@app.route("/api/telefon/sunucu")
@login_required
def api_telefon_sunucu():
    """Telefon Evim (Mert 2026-12-21): laptopun internet hizi, pil/sarj, gunluk yukleme (kayan yazi), diskler."""
    fis, pil, durum = _pil_oku()
    t = _net_tests()
    out = dict(net=t[-1] if t else None, fis=fis, pil=pil, pil_durum=durum, yukleme=_yukleme_gunluk(7), diskler=_disk_bilgi())
    if request.args.get("tam"):
        out.update(_sunucu_tam())
    return jsonify(out)


_kam_yer = {"t": 0, "liste": None, "is": False}


def _kam_yer_hesapla():
    """Kamera kayitlarinin boyu, gun sayisi ve diski. Binlerce dosya: arka planda, 10 dakikada bir."""
    try:
        L = []
        for k in KAYIT.kamera_listesi():
            b = {}
            for yol in KAYIT._kayitlar(k["id"]).values():
                try:
                    d = "yedek" if yol.startswith(YEDEK.YER + "/") else "ssd" if yol.startswith(SSD_YER + "/") else "pc"
                    b[d] = b.get(d, 0) + os.path.getsize(yol)
                except OSError:
                    pass
            if b or k["kaydediyor"]:
                L.append({"id": k["id"], "ad": XIAOMI_AD.get(k["id"]) or k["ad"], "boy": sum(b.values()), "yer": b, "gun": len(KAYIT.gunler(k["id"]))})
        _kam_yer.update(t=time.time(), liste=L)
    except Exception as e:  # noqa: BLE001
        print("kamera yeri hesaplanamadi:", e)
        _kam_yer["t"] = time.time()
    finally:
        _kam_yer["is"] = False


def _sunucu_tam():
    """Mert 2027-01-01: telefondaki Sunucu bolumu (static/sunucu.js)."""
    out = {"cpu": _sunucu["cpu"], "sicaklik": _sicaklik(), "gecmis": list(_sunucu["gecmis"])[::6], "evim": int(_EVIM_START),
           "ping": (list(_net["pings"]) or [None])[-1], "telefon": _telefon_yedek(), "yedek_son": YEDEK.bilgi()}
    try:
        with open("/proc/meminfo") as f:
            mem = {k: int(v.split()[0]) * 1024 for k, v in (x.split(":", 1) for x in f)}
        out.update(ram_top=mem["MemTotal"], ram_kul=mem["MemTotal"] - mem["MemAvailable"])
        with open("/proc/uptime") as f:
            out["acik_sn"] = int(float(f.read().split()[0]))
    except (OSError, ValueError, KeyError):
        pass
    for d in _pil_ham().values():
        if isinstance(d, dict) and d.get("type") == "Battery" and (d.get("current_now") or "").lstrip("-").isdigit():
            out["pil_amper"] = round(abs(int(d["current_now"])) / 1e6, 1)
    if KAYIT is not None:
        if time.time() - _kam_yer["t"] > 600 and not _kam_yer["is"]:
            _kam_yer["is"] = True
            threading.Thread(target=_kam_yer_hesapla, daemon=True).start()
        durum = {k["id"]: k for k in KAYIT.kamera_listesi()}
        if _kam_yer["liste"] is not None:
            out["kameralar"] = [dict({a: b for a, b in k.items() if a != "id"}, kaydediyor=bool((durum.get(k["id"]) or {}).get("kaydediyor")))
                                for k in _kam_yer["liste"]]
    return out


def _net_loop():
    time.sleep(60)
    while True:
        try:
            _net["pings"].append([int(time.time()), _net_ping()])
            tests = _net_tests()
            if not tests or time.time() - tests[-1][0] > NET_TEST_EVERY:
                _net_speedtest()
        except Exception:  # noqa: BLE001
            pass
        time.sleep(60)


@app.route("/api/internet", methods=["GET", "POST"])
@login_required
def api_internet():
    if request.method == "POST":
        threading.Thread(target=_net_speedtest, daemon=True).start()
        time.sleep(0.2)
    tests = _net_tests()
    return jsonify(tests=tests[-48:], pings=list(_net["pings"])[-120:], running=_net["running"],
                   error=_net["last_err"], last=tests[-1] if tests else None)


# --- agdaki cihazlar (Mert 2026-12-11): sunucunun bagli oldugu yerel ag taranir, 5 dk'da bir -------------
_lan = {"devs": None, "scanning": False, "last": 0, "err": "", "oui": None}


def _lan_path():
    return os.path.join(HERE, "veri", "ag.json")


def _lan_db():
    if _lan["devs"] is None:
        _lan["devs"] = (_load_json(_lan_path()) or {}).get("devs", {})
    return _lan["devs"]


def _oui():
    """MAC uretici listesi (IEEE). Ilk seferde indirilir, veri/oui.csv'de kalir."""
    if _lan["oui"] is not None:
        return _lan["oui"]
    path = os.path.join(HERE, "veri", "oui.csv")
    if time.time() - _lan.get("oui_try", 0) < 3600 and not os.path.exists(path):
        return {}
    _lan["oui_try"] = time.time()
    try:
        if not os.path.exists(path) or os.path.getsize(path) < 100000:
            r = requests.get("https://standards-oui.ieee.org/oui/oui.csv", timeout=60)
            r.raise_for_status()
            with open(path, "wb") as f:
                f.write(r.content)
        import csv
        m = {}
        with open(path, encoding="utf-8", errors="ignore") as f:
            for row in csv.reader(f):
                if len(row) >= 3 and len(row[1]) == 6:
                    m[row[1].upper()] = row[2].strip()
        _lan["oui"] = m
    except Exception:  # noqa: BLE001  indirilemediyse sonra tekrar dene
        return {}
    return _lan["oui"]


def _vendor(mac):
    try:
        if int(mac[1], 16) & 2:
            return "Gizli MAC (genelde telefon/tablet)"
    except ValueError:
        pass
    v = _oui().get(mac.replace(":", "").upper()[:6], "")
    for long_, short in (("Samsung Electronics", "Samsung"), ("Xiaomi Communications", "Xiaomi"), ("Apple, Inc.", "Apple"),
                         ("Espressif", "Espressif (akıllı cihaz)"), ("Tuya", "Tuya"), ("TP-LINK", "TP-Link"), ("Huawei", "Huawei")):
        if long_.lower() in v.lower():
            return short
    return v


_LAN_JUNK_HOSTS = {"wlan0", "wlan1", "eth0", "localhost", "android", "esp32", "espressif", "unknown", ""}


def _lan_scan():
    if _lan["scanning"]:
        return
    _lan["scanning"] = True
    try:
        me = local_ip()
        base = me.rsplit(".", 1)[0]

        def poke(i):   # UDP paketi ARP sorgusunu tetikler; cihaz cevap vermese de ARP tablosuna duser
            try:
                with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as so:
                    so.sendto(b"x", (f"{base}.{i}", 9))
            except OSError:
                pass
        ths = [threading.Thread(target=poke, args=(i,), daemon=True) for i in range(1, 255)]
        for t in ths:
            t.start()
        for t in ths:
            t.join(2)
        time.sleep(3)
        seen = {}
        with open("/proc/net/arp") as f:
            for line in f.readlines()[1:]:
                p = line.split()
                if len(p) >= 4 and p[2] == "0x2" and p[3] != "00:00:00:00:00:00" and p[0].startswith(base + "."):
                    seen[p[3].lower()] = p[0]
        now = int(time.time())
        db = _lan_db()
        first_scan = not db      # ilk taramada bulunanlar "yeni" sayilmaz
        for mac, ip in seen.items():
            d = db.setdefault(mac, {"first": now, "initial": first_scan})
            d.update(ip=ip, last=now)
            if not d.get("vendor"):
                d["vendor"] = _vendor(mac)
            if d.get("host", "").lower() in _LAN_JUNK_HOSTS:
                d["host"] = ""
            if "host" not in d:
                res = {}

                def rev(ip=ip, res=res):
                    try:
                        res["h"] = socket.gethostbyaddr(ip)[0].split(".")[0]
                    except OSError:
                        pass
                t = threading.Thread(target=rev, daemon=True)
                t.start()
                t.join(2)
                d["host"] = "" if res.get("h", "").lower() in _LAN_JUNK_HOSTS else res.get("h", "")
        _lan.update(last=now, err="", me=me)
        os.makedirs(os.path.join(HERE, "veri"), exist_ok=True)
        _save_json(_lan_path(), {"devs": db})
    except Exception as e:  # noqa: BLE001
        _lan["err"] = str(e)[:200]
    finally:
        _lan["scanning"] = False


def _lan_loop():
    time.sleep(90)
    while True:
        _lan_scan()
        time.sleep(300)


@app.route("/api/ag", methods=["GET", "POST"])
@login_required
def api_lan():
    db = _lan_db()
    if request.method == "POST":
        b = request.get_json(silent=True) or {}
        mac = str(b.get("mac", "")).lower()
        if b.get("hepsi"):   # "Hepsini taniyorum"
            for d in db.values():
                d["known"] = True
            _save_json(_lan_path(), {"devs": db})
        elif b.get("tara"):
            threading.Thread(target=_lan_scan, daemon=True).start()
        elif mac in db:
            if b.get("sil"):
                db.pop(mac)
            else:
                db[mac]["name"] = str(b.get("name", "")).strip()[:40]
                db[mac]["known"] = True
            _save_json(_lan_path(), {"devs": db})
    now = time.time()
    out = []
    # Ilk 24 saat "ogrenme": bu surede gorulen her cihaz bilinen sayilir (gece kapali telefonlar, gec cevap veren
    # akilli prizler ilk taramada cikmayabiliyor; Mert 2026-12-11 "bir suru cihaz yeni gibi cikti")
    start = min((d.get("first", now) for d in db.values()), default=now)
    for mac, d in db.items():
        online = (_lan["last"] and d.get("last", 0) >= _lan["last"] - 1) or d.get("mlast", 0) > now - 200
        out.append({"mac": mac, "ip": d.get("ip"), "name": d.get("name", ""), "host": d.get("mhost") or d.get("host", ""),
                    "baglanti": d.get("baglanti", ""), "bant": d.get("bant", ""), "sinyal": d.get("sinyal"), "cubuk": d.get("cubuk"),
                    "vendor": d.get("vendor", ""), "first": d.get("first"), "last": d.get("last"), "online": bool(online),
                    "new": not d.get("known") and not d.get("initial") and d.get("first", 0) > start + 86400})
    out.sort(key=lambda x: (not x["online"], not x["new"], [int(p) for p in (x["ip"] or "0.0.0.0").split(".")]))
    return jsonify(devices=out, scanning=_lan["scanning"], last=_lan["last"], error=_lan["err"], me=_lan.get("me"))


# --- modem trafik sayaclari (Mert 2026-12-11, Burgaz Zyxel EX3501-T0): gunluk / aylik GB + anlik hiz ------------
TRAFIK = Trafik(os.path.join(HERE, "veri", "modem.json"), os.path.join(HERE, "veri", "modem_trafik.json"),
                _load_json, _save_json)


def _modem_kesinti():
    """Kesinti turu: modem yok (elektrik / modem kapali), hat yok (fiber / WAN dustu), internet yok (ping 2 kez gitmedi)."""
    if not TRAFIK.ayar().get("sifre"):
        return
    pings = list(_net["pings"])[-2:]
    ping_yok = len(pings) == 2 and all(x[1] is None for x in pings) and time.time() - pings[-1][0] < 150
    if TRAFIK.erisim is False:
        tur = "modem"
    elif TRAFIK.hat is False:
        tur = "hat"
    elif ping_yok:
        tur = "internet"
    else:
        tur = None
    TRAFIK.kesinti(tur)


@app.route("/api/wifi-sinyal")
@login_required
def api_wifi_sinyal():
    """Sunucu laptopun WiFi cekisi (Mert 2026-12-15): /proc/net/wireless (dBm, kalite) + `iw dev X link` (baglanti hizi)."""
    out = {"ok": False}
    try:
        adaylar = []
        with open("/proc/net/wireless") as f:
            for line in f.readlines()[2:]:
                ad, rest = line.split(":", 1)
                p = rest.split()
                kalite, seviye = float(p[1].rstrip(".")), float(p[2].rstrip("."))
                if seviye > 0:   # bazi suruculer 0-255 verir
                    seviye -= 256
                adaylar.append({"ok": True, "arayuz": ad.strip(), "kalite": round(kalite / 70 * 100), "sinyal": int(seviye)})
        # Mert 2026-12-20: USB Wi-Fi takildi, ic Wi-Fi kapali duruyor -> bagli olani sec
        if len(adaylar) > 1 and shutil.which("iw"):
            for a in adaylar:
                try:
                    if "Connected" in subprocess.run(["iw", "dev", a["arayuz"], "link"], capture_output=True, text=True, timeout=5).stdout:
                        adaylar = [a]
                        break
                except Exception:  # noqa: BLE001
                    pass
        if adaylar:
            out = adaylar[0]
    except (OSError, ValueError, IndexError):
        pass
    if out.get("ok") and shutil.which("iw"):
        try:
            t = subprocess.run(["iw", "dev", out["arayuz"], "link"], capture_output=True, text=True, timeout=5).stdout
            m = re.search(r"tx bitrate:\s*([\d.]+)\s*MBit/s", t)
            if m:
                out["hiz"] = float(m.group(1))
            m = re.search(r"SSID:\s*(.+)", t)
            if m:
                out["ssid"] = m.group(1).strip()
            m = re.search(r"freq:\s*(\d+)", t)
            if m:
                out["bant"] = "5 GHz" if int(m.group(1)) > 4000 else "2.4 GHz"
        except Exception:  # noqa: BLE001
            pass
    return jsonify(out)


def _modem_cihazlar():
    """Modemin bagli cihaz listesini 'Agdaki cihazlar'a isle: ad, WiFi/kablo, bant, sinyal; uyuyan telefonlar da gorunur."""
    if not TRAFIK.cihazlar:
        return
    db = _lan_db()
    now = int(time.time())
    first = not db
    for c in TRAFIK.cihazlar:
        d = db.get(c["mac"])
        if d is None:
            if not c["aktif"]:
                continue
            d = db.setdefault(c["mac"], {"first": now, "initial": first, "vendor": _vendor(c["mac"])})
        if c["ad"] and c["ad"].lower() not in _LAN_JUNK_HOSTS and c["ad"].lower() not in ("wlan0", "esp", "localhost"):
            d["mhost"] = c["ad"]
        if c["ip"]:
            d["ip"] = c["ip"]
        d.update(baglanti=c["baglanti"], bant=c["bant"], sinyal=c["sinyal"], cubuk=c.get("cubuk"))
        if c["aktif"]:
            d["mlast"] = now
            d["last"] = max(d.get("last", 0), now)
    _save_json(_lan_path(), {"devs": db})


def _modem_loop():
    time.sleep(20)
    while True:
        try:
            if not DEMO:
                t = TRAFIK.cihaz_t
                TRAFIK.oku()
                _modem_kesinti()
                if TRAFIK.cihaz_t != t:
                    _modem_cihazlar()
        except Exception:  # noqa: BLE001
            pass
        time.sleep(60)


@app.route("/api/modem", methods=["GET", "POST"])
@login_required
def api_modem():
    if request.method == "POST":
        d = request.get_json(silent=True) or request.form
        TRAFIK.ayar_kaydet(str(d.get("url", "")).strip(), str(d.get("kullanici", "")).strip(),
                           str(d.get("sifre", "")), d.get("sayac"))
        if not DEMO:
            TRAFIK.oku()
    return jsonify(TRAFIK.durum())


@app.route("/modem-ayar", methods=["GET", "POST"])
@login_required
def page_modem():
    """Modem sifresi burada girilir (sohbete yazilmaz). Sifre veri/modem.json'da kalir, sayfaya geri gelmez."""
    import html
    msg = ""
    if request.method == "POST":
        f = request.form
        TRAFIK.ayar_kaydet(f.get("url", "").strip(), f.get("kullanici", "").strip(), f.get("sifre", ""),
                           f.get("sayac") if "sayac" in f else None)
        if not DEMO:
            TRAFIK.oku()
            if not TRAFIK.hata:
                time.sleep(3)
                TRAFIK.oku()
        msg = ("<p style='color:#86efac'>Bağlandı, sayaçlar okunuyor. Burgaz ekranında İnternet bölümünde görünecek.</p>"
               if not TRAFIK.hata else f"<p style='color:#fca5a5'>{html.escape(TRAFIK.hata)}</p>")
    d = TRAFIK.durum()
    ham = ""
    if request.args.get("ham"):
        oid = request.args["ham"] if re.fullmatch(r"[A-Za-z_]{2,40}", request.args["ham"]) else "Traffic_Status"
        try:
            ham = f"<h3>Ham veri: {oid}</h3><pre style='white-space:pre-wrap;font-size:12px'>" + \
                  html.escape(json.dumps(TRAFIK.ham(oid), ensure_ascii=False, indent=1)[:30000]) + "</pre>"
        except Exception as e:  # noqa: BLE001
            ham = f"<p style='color:#fca5a5'>Ham veri alınamadı: {html.escape(str(e))}</p>"
    secenek = "".join(
        f"<label style='display:block;margin:4px 0'><input type=radio name=sayac value='{html.escape(a['id'])}'"
        f"{' checked' if a['id'] == d['sayac'] else ''}> {html.escape(a['ad'])} · {a['gb']} GB{' (WAN)' if a['wan'] else ''}</label>"
        for a in d["adaylar"])
    st = ("<p style='color:#86efac'>Bağlı · bugün ↓ %.2f GB ↑ %.2f GB</p>" % (d["bugun"][0] / 1e9, d["bugun"][1] / 1e9)
          if d["ayarli"] and not d["hata"] else
          f"<p style='color:#fca5a5'>Durum: {html.escape(d['hata'])}</p>" if d["hata"] and d["hata"] != "ayar yok" else "")
    inp = "width:100%;padding:10px;border-radius:10px;border:0;margin:4px 0 12px;font-size:16px;box-sizing:border-box"
    return ("<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'>"
            "<body style='background:#111827;color:#e5e7eb;font-family:sans-serif;padding:18px;max-width:520px;margin:auto'>"
            "<a href='/burgaz' style='color:#93c5fd'>← Burgaz ev</a><h2>Modem bağlantısı</h2>"
            "<p style='color:#9ca3af'>Evin internet kullanımı (günlük GB, anlık hız) modemden okunur. "
            "Şifre sadece bu bilgisayarda saklanır, sayfaya geri gösterilmez.</p>" + msg + st +
            "<form method=post>"
            f"Modem adresi<input name=url value='{html.escape(d['url'])}' style='{inp}'>"
            f"Kullanıcı adı<input name=kullanici value='{html.escape(d['kullanici'])}' style='{inp}'>"
            f"Şifre<input name=sifre type=password autocomplete=off placeholder='{'kayıtlı (değiştirmek için yaz)' if d['ayarli'] else 'modem yönetim şifresi'}' style='{inp}'>"
            + (f"<details><summary>Hangi sayaç sayılsın? (gelişmiş)</summary>{secenek}"
               "<label style='display:block;margin:4px 0'><input type=radio name=sayac value=''> Otomatik seç</label></details>"
               if secenek else "") +
            "<button style='margin-top:12px;padding:12px 22px;border:0;border-radius:12px;background:#2f86c9;color:#fff;font-size:16px'>Kaydet ve bağlan</button>"
            "</form><p><a href='/modem-ayar?ham=1' style='color:#93c5fd'>Teşhis: ham veriyi göster</a> · "
            "<a href='/modem-ayar?ham=lanhosts' style='color:#93c5fd'>cihaz listesi</a></p>" + ham)


# --- Canli TV + YouTube (Burgaz tableti, 2026-12-12) --------------------------
# Sadece kanallarin KENDI sitelerinde kullandiklari ucretsiz resmi yayin adresleri.
# Adres degisirse veri/tv_kanallar.json ile (ayni bicimde liste) ustune yazilabilir.
TV_KANALLAR = [
    {"id": "trt1", "ad": "TRT 1", "renk": "#1f6fd1", "url": "https://tv-trt1.medya.trt.com.tr/master.m3u8", "site": "https://www.tabii.com/tr/watch/live/trt1"},
    {"id": "show", "ad": "Show TV", "renk": "#e2231a", "url": "https://rmtftbjlne.turknet.ercdn.net/bpeytmnqyp/showtv/showtv_1080p.m3u8", "site": "https://www.showtv.com.tr/canli-yayin"},
    {"id": "atv", "ad": "ATV", "renk": "#0f4c9c", "url": "https://rnttwmjcin.turknet.ercdn.net/lcpmvefbyo/atv/atv_1080p.m3u8", "site": "https://www.atv.com.tr/canli-yayin"},
    {"id": "kanald", "ad": "Kanal D", "renk": "#1b1b1b", "url": "https://demiroren.daioncdn.net/kanald/kanald.m3u8?app=kanald_web&ce=3", "site": "https://www.kanald.com.tr/canli-yayin"},
    {"id": "star", "ad": "Star TV", "renk": "#f4a300", "url": "https://dogus.daioncdn.net/startv/startv_720p.m3u8?app=a20ac41e-bdc3-4aa1-934d-26b484480ac9&ce=3", "site": "https://www.startv.com.tr/canli-yayin"},
    {"id": "now", "ad": "NOW", "renk": "#6a2bd9", "url": "https://uycyyuuzyh.turknet.ercdn.net/nphindgytw/nowtv/nowtv.m3u8", "site": "https://www.nowtv.com.tr/canli-yayin"},
    {"id": "tv8", "ad": "TV8", "renk": "#00a2e8", "url": "https://tv8.daioncdn.net/tv8/tv8.m3u8?app=7ddc255a-ef47-4e81-ab14-c0e5f2949788&ce=3", "site": "https://www.tv8.com.tr/canli-yayin"},
    {"id": "kanal7", "ad": "Kanal 7", "renk": "#c8102e", "url": "https://kanal7-live.daioncdn.net/kanal7/kanal7.m3u8", "site": "https://www.kanal7.com/canli-izle"},
    {"id": "beyaz", "ad": "Beyaz TV", "renk": "#5a6b7d", "url": "https://beyaztv-live.daioncdn.net/beyaztv/beyaztv.m3u8", "site": "https://beyaztv.com.tr/canli-yayin"},
    # Mert 2026-12-22: 360 (Turkuvaz grubu). Adres tahmini; acilmazsa tv_tazele kanal sitesinden yenisini bulur.
    {"id": "tv360", "ad": "360", "renk": "#00a19a", "url": "https://rnttwmjcin.turknet.ercdn.net/lcpmvefbyo/tv360/tv360.m3u8", "site": "https://www.tv360.com.tr/canli-yayin"},
    {"id": "trthaber", "ad": "TRT Haber", "renk": "#b0182a", "url": "https://tv-trthaber.medya.trt.com.tr/master.m3u8", "site": "https://www.trthaber.com/canli-yayin/"},
    {"id": "ntv", "ad": "NTV", "renk": "#0a3d8f", "url": "https://dogus.daioncdn.net/ntv/ntv.m3u8?app=ntv_web", "site": "https://www.ntv.com.tr/canli-yayin/ntv"},
    {"id": "ahaber", "ad": "A Haber", "renk": "#d0021b", "url": "https://rnttwmjcin.turknet.ercdn.net/lcpmvefbyo/ahaber/ahaber.m3u8", "site": "https://www.ahaber.com.tr/canli-yayin"},
    {"id": "halk", "ad": "Halk TV", "renk": "#e30613", "url": "https://halktv-live.daioncdn.net/halktv/halktv.m3u8", "site": "https://halktv.com.tr/canli-yayin"},
    {"id": "tgrt", "ad": "TGRT Haber", "renk": "#7a1416", "url": "https://canli.tgrthaber.com/tgrt.m3u8", "site": "https://www.tgrthaber.com/canli-yayin"},
    {"id": "bloomberg", "ad": "Bloomberg HT", "renk": "#2a2a2a", "url": "https://ciner-live.daioncdn.net/bloomberght/bloomberght.m3u8", "site": "https://www.bloomberght.com/tv"},
    {"id": "aspor", "ad": "A Spor", "renk": "#e94e1b", "url": "https://rnttwmjcin.turknet.ercdn.net/lcpmvefbyo/aspor/aspor.m3u8", "site": "https://www.aspor.com.tr/canli-yayin"},
    {"id": "trtbelgesel", "ad": "TRT Belgesel", "renk": "#2e7d32", "url": "https://tv-trtbelgesel.medya.trt.com.tr/master.m3u8", "site": "https://www.trtbelgesel.com.tr/canli-yayin"},
    {"id": "trtcocuk", "ad": "TRT Çocuk", "renk": "#ff8f00", "url": "https://tv-trtcocuk.medya.trt.com.tr/master.m3u8", "site": "https://www.trtcocuk.net.tr/canli"},
    {"id": "trtmuzik", "ad": "TRT Müzik", "renk": "#8e24aa", "url": "https://tv-trtmuzik.medya.trt.com.tr/master.m3u8", "site": "https://www.trtmuzik.net.tr/canli"},
]


def _tv_list():
    p = os.path.join(DATA_DIR, "tv_kanallar.json")
    liste = TV_KANALLAR
    try:
        with open(p, encoding="utf-8") as f:
            own = json.load(f)
        if isinstance(own, list) and own:
            liste = own
    except Exception:  # noqa: BLE001
        pass
    yeni = _load_json(_tv_adres_path()) or {}   # her sabah kanal sitelerinden bulunan guncel adresler
    return [dict(c, url=yeni[c["id"]]["url"]) if isinstance(yeni.get(c.get("id")), dict) and yeni[c["id"]].get("url") else c
            for c in liste]


# --- TV adreslerini tazele (Mert 2026-12-15: kanallar acilmiyor; ozel kanallarin adresleri degisiyor) ---
# Her sabah 06:00'da (ve Evim acilinca, ayrica bir kanal acilmazsa ekrandan) calisan adres denenir; calismiyorsa
# kanalin kendi canli yayin sayfasindaki .m3u8 adresleri bulunup calisan ilki kaydedilir (veri/tv_adres.json).
TV_TAZELE_SAAT = 6
_tv_taz = {"son": 0, "sonuc": {}, "busy": False}


def _tv_adres_path():
    return os.path.join(DATA_DIR, "tv_adres.json")


def _m3u8_calisiyor(u, site):
    try:
        r = requests.get(u, headers=_tv_headers(site), timeout=10)
        return r.status_code == 200 and "#EXTM3U" in r.text[:2000]
    except Exception:  # noqa: BLE001
        return False


def _m3u8_bul(html_txt):
    t = html_txt.replace("\\/", "/").replace("\\u002F", "/").replace("\\u0026", "&").replace("&amp;", "&")
    bulunan = []
    for m in re.finditer(r"https?://[^\s\"'<>()\\]+?\.m3u8[^\s\"'<>()\\]*", t):
        u = m.group(0).rstrip(",;")
        if u not in bulunan:
            bulunan.append(u)
    return bulunan


def tv_tazele(sadece=None, zorla=False):
    """Calismayan kanallarin adresini kanal sitesinden bul. {id: durum metni} dondurur."""
    kayit = _load_json(_tv_adres_path()) or {}
    sonuc = {}
    for c in _tv_list():
        cid = c.get("id")
        if sadece and cid != sadece:
            continue
        site = c.get("site")
        if not zorla and _m3u8_calisiyor(c["url"], site):
            sonuc[cid] = "çalışıyor"
            continue
        if not site:
            sonuc[cid] = "açılmıyor (site yok)"
            continue
        try:
            r = requests.get(site, headers={"User-Agent": _TV_UA, "Accept-Language": "tr-TR,tr"}, timeout=15)
            adaylar = _m3u8_bul(r.text)
        except Exception as e:  # noqa: BLE001
            sonuc[cid] = f"site açılmadı: {str(e)[:60]}"
            continue
        bulundu = next((u for u in adaylar[:8] if _m3u8_calisiyor(u, site)), None)
        if bulundu:
            kayit[cid] = {"url": bulundu, "t": int(time.time())}
            sonuc[cid] = "yeni adres bulundu"
        else:
            sonuc[cid] = f"açılmıyor, sitede {len(adaylar)} adres denendi"
    try:
        with open(_tv_adres_path(), "w", encoding="utf-8") as f:
            json.dump(kayit, f, ensure_ascii=False, indent=1)
    except OSError:
        pass
    _tv_hosts.clear()   # yeni adreslerin sunucusu Evim uzerinden gecebilsin
    _tv_taz["sonuc"].update(sonuc)
    _tv_taz["son"] = time.time()
    return sonuc


# --- Banyo isitici zamanlayici (Mert 2026-12-16): hafta ici 07:00 ac, 07:07 kapat; telefondaki tusla acilir ---
# 2026-12-17 (Mert: "acilmamis"): saat sunucunun saat diliminden bagimsiz Turkiye saatiyle (UTC+3) hesaplanir;
# acilamazsa 07:30'a kadar 20 sn'de bir yeniden dener; acildigi an diske yazilir, 7 dk sonra kapanir
# (arada Evim yeniden baslasa da kapatmayi unutmaz).
BANYO_AC, BANYO_SON_DENEME, BANYO_SURE = (7, 0), (7, 30), 7 * 60
BANYO_AKSAM, BANYO_AKSAM_SON = (18, 15), (18, 45)   # Mert 2026-12-17: her aksam 18:15 ac, 7 dk sonra kapat
BANYO_PATH = os.path.join(HERE, "veri", "banyo.json")
_banyo = {"gun": None, "acildi": False, "aksam": False, "kapandi": False, "son": "", "acilis": None, "dogrula": None}


def simdi_tr():
    """Turkiye saati (UTC+3, yaz saati yok); sunucunun saat dilimi UTC olsa da dogru."""
    import datetime
    return datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=3))).replace(tzinfo=None)


def banyo_isitici():
    """Adinda banyo gecen, acilip kapanabilen cihaz (sensor/kamera degil); isitici/heater adlisi once."""
    adaylar = [d for d in get_devices() if "banyo" in lower_tr(d["name"]) and (d.get("switch_code") or d.get("gangs"))
               and d.get("category") not in ("pir", "wsdcg", "sp", "mcs", "hps")]
    adaylar.sort(key=lambda d: 0 if any(w in lower_tr(d["name"]) for w in ("isitici", "ısıtıcı", "heater", "isitic")) or d.get("category") == "qn" else 1)
    return adaylar[0] if adaylar else None


BANYO_HAREKET_SN = 300   # Mert 2026-12-22: aksam isiticisi banyoda son 5 dk'da hareket varsa acilir


def banyo_sensor():
    return next((d for d in get_devices() if "banyo" in lower_tr(d["name"]) and not is_koy(d["name"])
                 and ("motion" in d or d.get("category") in ("pir", "hps"))), None)


def _banyo_hareket():
    """Aksam kurali (Mert 2026-12-22): 18:15-18:45 arasinda banyo hareket sensoru biri gordugunde ac.
    Sensor yoksa eskisi gibi 18:15'te acar."""
    m = banyo_sensor()
    if m is None:
        _banyo["hareket"] = "banyo hareket sensörü bulunamadı, saatinde açılır"
        return True
    son = _last_motion.get(m["id"], 0)
    if m.get("motion_now") or time.time() - son < BANYO_HAREKET_SN:
        _banyo["hareket"] = ""
        return True
    _banyo["hareket"] = f"{m['name']}: hareket bekleniyor (18:45'e kadar)"
    return False


def _banyo_gonder(ac):
    d = banyo_isitici()
    if d is None:
        raise RuntimeError("adında 'banyo' geçen ısıtıcı bulunamadı (cihaz listesi " + str(len(get_devices())) + " cihaz)")
    if d.get("online") is False:
        raise RuntimeError(d["name"] + " çevrim dışı")
    code = d.get("switch_code") or (d["gangs"][0]["code"] if d.get("gangs") else None)
    send_command(d["id"], code, ac)
    return d["name"]


def _banyo_dogrula():
    """Mert 2026-12-18: "açıldı" bildirimi geldi ama ısıtıcı açılmamıştı. Komuttan 20+ sn sonra cihazın gerçekten açık
    olduğuna bakılır; değilse 3 kez yeniden gönderilir. Bildirim ancak açık görülünce (ya da hiç açılamazsa) gider."""
    dg = _banyo.get("dogrula")
    if not dg or time.time() - dg["t"] < 25 or not _banyo.get("acilis"):
        return
    d = banyo_isitici()
    if d is not None and d.get("on") is True:
        _banyo["dogrula"] = None
        _banyo["son"] = f"{simdi_tr():%d.%m %H:%M} {d['name']} açıldı (doğrulandı)"
        bildirim("Banyo ısıtıcı açıldı", dg["metin"], "banyo")
        return
    if dg["deneme"] >= 4:
        _banyo["dogrula"] = None
        _banyo["son"] = f"{simdi_tr():%d.%m %H:%M} açılamadı: 4 kez denendi, cihaz kapalı görünüyor"
        bildirim("Banyo ısıtıcı AÇILAMADI", "4 kez denendi ama cihaz kapalı görünüyor, elle açman gerekebilir", "banyo")
        return
    _banyo_gonder(True)
    dg.update(t=time.time(), deneme=dg["deneme"] + 1)
    _banyo["son"] = f"{simdi_tr():%d.%m %H:%M} açık görünmedi, tekrar gönderildi ({dg['deneme']}. deneme)"


def _banyo_loop():
    time.sleep(30)
    kayit = _load_json(BANYO_PATH) or {}
    if kayit.get("acilis") and not kayit.get("kapandi"):
        _banyo["acilis"] = kayit["acilis"]          # yeniden basladik: acik birakilan isitici kapatilsin
    while True:
        try:
            now = simdi_tr()
            if _banyo["gun"] != now.date():
                _banyo.update(gun=now.date(), acildi=False, aksam=False, kapandi=False)
            hm = (now.hour, now.minute)
            if _banyo["acilis"] and time.time() - _banyo["acilis"] >= BANYO_SURE:
                ad = _banyo_gonder(False)
                _banyo.update(kapandi=True, acilis=None, son=f"{now:%d.%m %H:%M} {ad} kapatıldı")
                bildirim("Banyo ısıtıcı kapandı", f"{ad} otomatik kapatıldı · {now:%H:%M}", "banyo")   # Mert 2026-12-17
                _save_json(BANYO_PATH, {"acilis": None, "kapandi": True})
            elif (ayar("banyo_isitici_zaman") and now.weekday() < 5 and not _banyo["acildi"]
                  and BANYO_AC <= hm < BANYO_SON_DENEME):
                ad = _banyo_gonder(True)
                _banyo.update(acildi=True, kapandi=False, acilis=time.time(), son=f"{now:%d.%m %H:%M} {ad} açma komutu gitti",
                              dogrula={"t": time.time(), "deneme": 1, "metin": f"{ad} otomatik açıldı · {now:%H:%M}, 7 dk sonra kapanacak"})
                _save_json(BANYO_PATH, {"acilis": _banyo["acilis"], "kapandi": False})
            elif ayar("banyo_aksam") and not _banyo["aksam"] and BANYO_AKSAM <= hm < BANYO_AKSAM_SON and _banyo_hareket():
                ad = _banyo_gonder(True)
                _banyo.update(aksam=True, kapandi=False, acilis=time.time(), son=f"{now:%d.%m %H:%M} {ad} açma komutu gitti (akşam)",
                              dogrula={"t": time.time(), "deneme": 1, "metin": f"{ad} akşam otomatik açıldı · {now:%H:%M}, 7 dk sonra kapanacak"})
                _save_json(BANYO_PATH, {"acilis": _banyo["acilis"], "kapandi": False})
        except Exception as e:  # noqa: BLE001  basarisizsa 20 sn sonra yine dener
            _banyo["son"] = f"{simdi_tr():%d.%m %H:%M} hata: {e}"
        try:
            _banyo_dogrula()
        except Exception as e:  # noqa: BLE001
            _banyo["son"] = f"{simdi_tr():%d.%m %H:%M} doğrulama hatası: {e}"
        try:
            _kettle_kontrol(simdi_tr())
        except Exception as e:  # noqa: BLE001
            _kettle["son"] = f"Hata: {e}"
        try:
            _ev_soguk_kontrol()
        except Exception as e:  # noqa: BLE001
            _ev_soguk["son"] = f"Hata: {e}"
        try:
            _hatirlatma_kontrol()
        except Exception as e:  # noqa: BLE001
            _hat["son"] = f"Hata: {e}"
        try:
            _odeme_kontrol()
        except Exception as e:  # noqa: BLE001
            print("odeme hatirlatma:", e)
        try:
            _aile_kontrol()
        except Exception as e:  # noqa: BLE001
            print("asi hatirlatma:", e)
        time.sleep(20)


# --- Ev soguk uyarisi (Mert 2026-12-19): Burgaz salon / yatak odasi derecesi sinirin altina dusunce telefona bildirim ---
EV_SOGUK_PATH = os.path.join(HERE, "veri", "ev_soguk.json")
EV_SOGUK_ODALAR = (("salon", "Salon", 23.0), ("yatak", "Yatak odası", 22.0))   # (anahtar, ad, varsayilan sinir) - sinirlari Mert telefondan yazar
EV_SOGUK_TEYIT = 300    # 5 dk boyunca altinda kalsin (tek okumada ziplamasin)
_ev_soguk = {"alti": {}, "son": None}


def _ev_soguk_ayar():
    d = _load_json(EV_SOGUK_PATH) or {}
    d.setdefault("sinir", {})
    d.setdefault("uyarildi", {})
    for k, _, v in EV_SOGUK_ODALAR:
        d["sinir"].setdefault(k, v)
    return d


def _oda_sensor(kelime, devs=None):
    lst = [d for d in (devs or get_devices()) if isinstance(d.get("temp"), (int, float)) and kelime in _tr_ascii(d["name"]) and not is_koy(d["name"])]
    return next((d for d in lst if d.get("site") == "Lüleburgaz ev"), None) or (lst[0] if lst else None)


def _ev_soguk_kontrol():
    if not ayar("ev_soguk"):
        return
    st, devs, simdi, degisti = _ev_soguk_ayar(), get_devices(), time.time(), False
    for k, ad, _ in EV_SOGUK_ODALAR:
        d = _oda_sensor(k, devs)
        if not d or d.get("online") is False:
            continue
        t, sinir = float(d["temp"]), float(st["sinir"][k])
        if t < sinir:
            bas = _ev_soguk["alti"].setdefault(k, simdi)
            if not st["uyarildi"].get(k) and simdi - bas >= EV_SOGUK_TEYIT:
                yazi = f"{ad} {t:.1f}° (sınır {sinir:g}°)".replace(".", ",")
                bildirim("Ev soğuk", yazi + " · " + f"{simdi_tr():%H:%M}", "ev_soguk_" + k)
                st["uyarildi"][k] = True
                _ev_soguk["son"] = f"{simdi_tr():%d.%m %H:%M} {yazi}"
                degisti = True
        else:
            _ev_soguk["alti"].pop(k, None)
            if st["uyarildi"].get(k) and t >= sinir + 0.5:   # 0,5° isininca yeniden kurulur
                st["uyarildi"][k] = False
                degisti = True
    if degisti:
        os.makedirs(DATA_DIR, exist_ok=True)
        _save_json(EV_SOGUK_PATH, st)


@app.route("/api/telefon/ev-soguk", methods=["GET", "POST"])
@login_required
def api_telefon_ev_soguk():
    """GET: odalar, anlik derece, sinirlar. POST {salon: 23, yatak: 22}: sinirlari kaydeder."""
    st = _ev_soguk_ayar()
    if request.method == "POST":
        b = request.get_json(silent=True) or {}
        for k, ad, _ in EV_SOGUK_ODALAR:
            if k in b:
                v = _sayi(b[k])
                if v is None or not 5 <= v <= 35:
                    return jsonify(error=f"{ad} için 5 ile 35 arasında bir derece yaz."), 400
                st["sinir"][k] = round(v, 1)
                st["uyarildi"][k] = False
        os.makedirs(DATA_DIR, exist_ok=True)
        _save_json(EV_SOGUK_PATH, st)
    odalar = []
    for k, ad, _ in EV_SOGUK_ODALAR:
        d = _oda_sensor(k)
        odalar.append({"key": k, "ad": ad, "sinir": st["sinir"][k], "derece": d.get("temp") if d else None,
                       "sensor": d["name"] if d else None, "uyarildi": bool(st["uyarildi"].get(k))})
    return jsonify(on=ayar("ev_soguk"), odalar=odalar, son=_ev_soguk["son"])


# --- Kettle gece korumasi (Mert 2026-12-16): 01:00-07:00 arasi 10 dk boyunca >100 W -> prizi kapat ---
KETTLE_KELIME = ("ketil", "kettle", "su ısıtıcı", "su isitici")
KETTLE_W, KETTLE_SURE = 100, 900   # Mert: 15 dk
KETTLE_UYARI_PATH = os.path.join(HERE, "veri", "kettle_uyari.json")
_kettle = {"since": None, "son": "", "mutfak": ""}


def mutfak_sensor():
    return next((d for d in get_devices() if "mutfak" in lower_tr(d["name"]) and not is_koy(d["name"])
                 and ("motion" in d or d.get("category") in ("pir", "hps"))), None)


def _tr_ascii(t):
    """Burgaz ekranindaki lowTr gibi: 'Ketıl' -> 'ketil' (Mert'in priz adi Turkce harfli olabilir)."""
    return lower_tr(t).translate(str.maketrans("ıöüşçğ", "iouscg"))


def kettle_priz():
    kel = [_tr_ascii(w) for w in KETTLE_KELIME]
    return next((d for d in get_devices() if d.get("switch_code") and any(w in _tr_ascii(d["name"]) for w in kel)
                 and not is_koy(d["name"])), None)


def _kettle_kontrol(now):
    if not (ayar("kettle_gece") and 1 <= now.hour < 7):
        _kettle["since"] = None
        return
    d = kettle_priz()
    w = d.get("power") if d else None
    if not d or not d.get("online") or not d.get("on") or not isinstance(w, (int, float)) or w <= KETTLE_W:
        _kettle["since"] = None
        return
    if _kettle["since"] is None:
        _kettle["since"] = time.time()
    elif time.time() - _kettle["since"] >= KETTLE_SURE:
        # Mert 2026-12-16: mutfak hareket sensoru son 10 dk'da kimseyi gorduyse kapatma (biri basinda demek)
        m = mutfak_sensor()
        if m is not None:
            son = _last_motion.get(m["id"], 0)
            if m.get("motion_now") or time.time() - son < KETTLE_SURE:
                _kettle["mutfak"] = "mutfakta hareket var, kapatılmadı"
                return
        _kettle["mutfak"] = ""
        send_command(d["id"], d["switch_code"], False)
        _kettle.update(since=None, son=f"{now:%d.%m %H:%M} {d['name']} kapatıldı ({int(w)} W, 15 dk)")
        bildirim("Gece kettle açık unutulmuş", f"Kettle prizi otomatik kapatıldı · {now:%H:%M} · 15 dakikadır {int(w)} W çekiyordu", "kettle")
        # Burgaz ekraninda Tamam'a basilana kadar yanip sonen uyari (Mert); yeniden baslamada kaybolmasin
        _save_json(KETTLE_UYARI_PATH, {"t": int(time.time()), "saat": f"{now:%H:%M}", "w": int(w), "ack": False})


@app.route("/api/telefon/dis-kapi", methods=["POST"])
@login_required
def api_telefon_dis_kapi():
    """Telefon (internete acik adres de): Burgaz 'Ev dis kapi' RF alt cihazina bas (Mert 2026-12-17)."""
    devs = get_devices()
    dev = next((d for d in devs if not is_koy(d["name"]) and d["category"] in BZ_DOOR_CATS and d["category"] != "rf_garage_door"
                and "garaj" not in lower_tr(d["name"])), None)
    if not dev:
        dev = next((d for d in devs if not is_koy(d["name"]) and ("dış" in lower_tr(d["name"]) or "dis " in lower_tr(d["name"]))
                    and any(w in lower_tr(d["name"]) for w in ("kapı", "kapi"))), None)
    if not dev:
        return jsonify(error="Dış kapı cihazı bulunamadı."), 404
    if DEMO:
        return jsonify(ok=True)
    sc = find_scene(("kapı", "kapi"), ("dış", "dis"), ("aç", "ac"))
    return _rf_door_press(dev, devs, sc)


@app.route("/api/telefon/kettle", methods=["POST"])
@login_required
def api_telefon_kettle():
    """Telefon Ana sayfa: Burgaz kettle prizini ac/kapat (Mert 2026-12-17)."""
    d = kettle_priz()
    if not d:
        return jsonify(error="Kettle prizi bulunamadı."), 404
    on = bool((request.get_json(silent=True) or {}).get("on"))
    t0 = time.time()
    send_command(d["id"], d["switch_code"], on)
    return jsonify(ok=True, on=on, cihaz=d["name"], ms=int((time.time() - t0) * 1000))


@app.route("/api/telefon/banyo", methods=["POST"])
@login_required
def api_telefon_banyo():
    """Telefon Ana sayfa: banyo isiticiyi elle ac/kapat (Mert 2026-12-17)."""
    on = bool((request.get_json(silent=True) or {}).get("on"))
    t0 = time.time()
    try:
        ad = _banyo_gonder(on)
    except Exception as e:  # noqa: BLE001
        return jsonify(error=str(e)), 404
    return jsonify(ok=True, on=on, cihaz=ad, ms=int((time.time() - t0) * 1000))


# --- Kamera goruntu tanima (Mert 2026-12-17): diger kameralarda insan/kedi/kopek, salonda bebek uyudu/uyandi -----
TANIMA = Tanima(DATA_DIR)


def _xi_kameralar():
    """Kaydedilen Xiaomi kameralari (tanima ve rapor kareleri kayittan okunur)."""
    return [(k["id"], k["ad"], False) for k in _xiaomi_kameralar() if k["id"] in IZCI.kuyruk] if not DEMO and ayar("xiaomi_kayit") else []


def _tanima_kameralar():
    return _tuya_kameralar() + _xi_kameralar()


def _kare_adres(cid):
    """Rapor karesi icin: Tuya kamerasinda yayin adresi, Xiaomi'de dogrudan son kare."""
    if cid not in XIAOMI_AD:
        return SL.stream_url(cid)
    from tanima import kuyruk_kare
    yol = KAYIT.canli_yol(cid) if KAYIT else None
    kare = kuyruk_kare(yol) if yol else None
    if not kare:
        raise RuntimeError("kayıt yok, kare alınamadı")
    return kare


def _tuya_kameralar():
    if DEMO or SL is None or not SL.active:
        return []
    out = []
    for d in _cache.get("devs") or []:
        if d.get("category") == "sp" and d.get("online") and SL.has(d["id"]):
            ad = _tr_ascii(d["name"])
            out.append((d["id"], d["name"], "salon" in ad and "koy" not in ad))
            if "guvercin" in ad and KAYIT is not None and d["id"] not in IZCI.kuyruk:   # kareler yazilan kayittan okunur, ikinci yayin acilmaz
                IZCI.kuyruk = dict(IZCI.kuyruk, **{d["id"]: lambda k=d["id"]: KAYIT.canli_yol(k)})
    return out


IZCI = KameraIzci(TANIMA, _tanima_kameralar, lambda cid: _last_motion.get(cid), lambda cid: SL.stream_url(cid),
                  lambda baslik, metin, etiket: bildirim(baslik, metin, etiket), ayar,
                  lambda: simdi_tr().strftime("%H:%M"),
                  lambda: (_load_json(os.path.join(DATA_DIR, "bebek_alan.json")) or {}).get("alan"))
IZCI.sicaklik = lambda: _sicaklik()
IZCI.sus = lambda s: s == "person" and _koyde_sus()
if KAYIT is not None:
    IZCI.kuyruk = {k: (lambda k=k: KAYIT.canli_yol(k)) for k in XIAOMI_AD}


# --- Kamera olaylari (Mert 2026-12-22, sadece telefon): tanima ne zaman ne gordu (insan, kedi, arac...). Dokununca o aralik
# kamera kaydindan oynatilir. Olaylar veri/tanima_olaylar.json (7 gun; kayitlar 5 gun).
TANIMA_OLAY_PATH = os.path.join(DATA_DIR, "tanima_olaylar.json")
RAPOR = Rapor(DATA_DIR)
_tolay_lock = threading.Lock()
TOLAY_BIRLESTIR = 90     # ayni kamerada 90 sn icindeki gorulmeler tek olay (bahce kamerasi 5 sn'de bir bakiyor)
TOLAY_ONCE, TOLAY_SONRA = 15, 20   # izlerken olaydan 15 sn once basla, son gorulmeden 20 sn sonra bitir


def _tanima_olay_kaydet(cid, ad, bulunan, kare=None, t=None, yer=None):
    now = int(t or time.time())
    RAPOR.olay_kare(cid, ad, bulunan, kare, now)
    if cid in XIAOMI_AD and KAYIT is not None and set(bulunan) - {"bird"}:   # zaman cubugunda kirmizi isaret
        KAYIT.hareket(cid, ad)
    with _tolay_lock:
        lst = (_load_json(TANIMA_OLAY_PATH) or {}).get("olaylar") or []
        son = next((o for o in reversed(lst) if o.get("cid") == cid), None)
        if son and now - son.get("son", son["t"]) <= TOLAY_BIRLESTIR:
            son["son"] = now
            for k, v in bulunan.items():
                if (yer or {}).get(k) and v >= son["s"].get(k, 0):
                    son.setdefault("yer", {})[k] = yer[k]
                son["s"][k] = round(max(son["s"].get(k, 0), v), 2)
        else:
            lst.append({"t": now, "son": now, "cid": cid, "ad": ad, "s": {k: round(v, 2) for k, v in bulunan.items()}, "yer": yer or {}})
        lst = [o for o in lst if now - o["t"] < 3 * 86400][-3000:]   # ekranda bugun+dun
        _save_json(TANIMA_OLAY_PATH, {"olaylar": lst})


# Mert 2027-01-01: "guvercinlere en son su gun bakildi gibi bisi lazim, tek". Kusu insan sanmasin diye 3 dakika icinde iki kez gorulmeli.
GUVERCIN_PATH = os.path.join(DATA_DIR, "guvercin.json")
_guvercin_aday = [0]


def _guvercin_gordu(now):
    once, _guvercin_aday[0] = _guvercin_aday[0], now
    if now - once > 180:
        return
    d = _load_json(GUVERCIN_PATH) or {}
    gun = time.strftime("%Y-%m-%d", time.gmtime(now + 3 * 3600))
    bas = d["bas"] if d.get("bas") and now - (d.get("son") or 0) < 900 else int(once)      # 15 dk ara = yeni giris
    _save_json(GUVERCIN_PATH, {"son": int(now), "bas": bas, "klip": d.get("klip"), "gunler": sorted(set((d.get("gunler") or []) + [gun]))[-60:]})


def _guvercin_durum():
    if not ayar("guvercin_izle"):
        return None
    d = _load_json(GUVERCIN_PATH) or {}
    if not d.get("son") and not any(_guvercin_kam(x.get("name")) for x in _cache.get("devs") or []):
        return None
    return {"son": d.get("son"), "klip": d.get("klip") if d.get("klip") and os.path.exists(GUVERCIN_KLIP) else None,
            "hazir": bool(d.get("bas") and (d.get("klip") or {}).get("bas") == d["bas"])}


# Mert 2027-01-01 15:28: "son goruntusunde gostersin, izle olarak, kim girmis". Kayit 1 gunde silindigi icin girisin ilk ~3 dakikasi
# ayri dosyada durur; yeni giris gelince ustune yazilir (kayitlar 16:35'ten beri 5 gun). Yedege girmez, "tum kayitlari sil" bunu da siler.
GUVERCIN_KLIP = os.path.join(HERE, "kayitlar", "guvercin-son.mp4")
GV_ONCE, GV_SONRA, GV_ENCOK = 50, 15, 180      # kamera 45 sn'de bir bakilir: giris ilk gorulmeden once olmus olabilir


def _guvercin_klip_yap(now=None):
    """Son girisin goruntusunu kayittan keser; True = yeni klip yazildi."""
    now, d = now or time.time(), _load_json(GUVERCIN_PATH) or {}
    bas = d.get("bas")
    if KAYIT is None or not bas or (d.get("klip") or {}).get("bas") == bas or now - bas > 20 * 3600:
        return False
    t0 = bas - GV_ONCE
    t1 = min(d["son"] + GV_SONRA, t0 + GV_ENCOK)
    if now < bas + GV_ENCOK + 60:
        return False      # bakan hala icerideyse klip kisa kalmasin
    cid = next((k for k, a in list(KAYIT.adlar.items()) if _guvercin_kam(a)), None)
    hepsi = KAYIT.parcalar(cid, t0 - 400, t1) if cid else []
    if any(p.get("simdi") and p["t"] < t1 for p in hepsi):
        return False
    parca = [(KAYIT.yol(cid, p["dosya"]), max(0, t0 - p["t"]), min(p["sure"], t1 - p["t"])) for p in hepsi if p.get("dosya") and p["t"] + p["sure"] > t0 and p["t"] < t1]
    parca = [x for x in parca if x[0] and x[2] - x[1] > 1]
    if not parca:
        return False
    liste, gec = GUVERCIN_KLIP + ".txt", GUVERCIN_KLIP + ".yeni.mp4"
    with open(liste, "w", encoding="utf-8") as f:
        f.write("".join("file '%s'\ninpoint %.1f\noutpoint %.1f\n" % x for x in parca))
    try:
        subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", liste,
                        "-map", "0:v:0", "-c", "copy", "-avoid_negative_ts", "make_zero", "-movflags", "+faststart", gec], capture_output=True, timeout=120, check=True)
        KAYIT.hvc1_duzelt(gec)
        os.replace(gec, GUVERCIN_KLIP)
    finally:
        for y in (liste, gec):
            if os.path.exists(y):
                os.remove(y)
    d = _load_json(GUVERCIN_PATH) or {}
    d["klip"] = {"bas": bas, "sn": int(sum(b - a for _, a, b in parca))}
    _save_json(GUVERCIN_PATH, d)
    return True


def _guvercin_klip_loop():
    while True:
        time.sleep(90)
        try:
            _guvercin_klip_yap()
        except Exception as e:  # noqa: BLE001
            print("guvercin klibi:", type(e).__name__)


@app.route("/api/telefon/guvercin-klip")
@login_required
def api_telefon_guvercin_klip():
    if not os.path.exists(GUVERCIN_KLIP):
        return "Kayıt yok.", 404
    return send_file(GUVERCIN_KLIP, mimetype="video/mp4", conditional=True, max_age=0)


def _olay_cb(cid, ad, bulunan, kare=None, t=None, yer=None):
    if _guvercin_kam(ad) and "person" in bulunan:
        _guvercin_gordu(t or time.time())
    _tanima_olay_kaydet(cid, ad, bulunan, kare, t, yer)
    if cid == YUZ_KAM and "person" in bulunan:
        _yuz_gordu(t or time.time())


IZCI.olay_cb = _olay_cb


# --- Yuz tanima denemesi (Mert 2027-01-02): tek Xiaomi kamerasi (yoldan gecerken yuz en buyuk orada), sadece fotografini ekleyen kisi.
# Ayrintisi yuz.py'de. Kapi ya da cihaz acmaz, sadece "Mert tanindi" der.
YUZ_KAM = "Kamera_1"
YUZ = yuz.Yuz(DATA_DIR, _load_json, _save_json)
_yuz_is = {"t0": 0, "son": 0, "sus": 0}


def _yuz_gordu(now):
    if now < _yuz_is["sus"]:
        return
    if not _yuz_is["t0"]:
        _yuz_is["t0"] = now
    _yuz_is["son"] = now


def _yuz_bak(t0, son):
    """Gecis bitince kayittan saniyede 2 tam boy kareye bakar, kisiyi ve olayi yazar."""
    kareler = [k for _, k in _kayit_kareler(YUZ_KAM, t0 - 8, min(son + 6, t0 + 32), suz="fps=2")]
    k = YUZ.karar(kareler)
    YUZ.yazdi(t0, XIAOMI_AD[YUZ_KAM], dict(k, kare=len(kareler)))
    if k["kim"]:
        _yuz_is["sus"] = time.time() + 300      # ayni kisi bahcede dolasirken laptop bosuna yorulmasin
        with _tolay_lock:
            d = _load_json(TANIMA_OLAY_PATH) or {}
            for o in d.get("olaylar") or []:
                if o.get("cid") == YUZ_KAM and o["t"] - 5 <= t0 <= o.get("son", o["t"]) + 5:
                    o["kim"] = k["kim"]
            _save_json(TANIMA_OLAY_PATH, d)
        bildirim(f"{k['kim']} tanındı", f"{XIAOMI_AD[YUZ_KAM]} kamerası, {time.strftime('%H:%M', time.gmtime(t0 + 3 * 3600))} (yüz tanıma denemesi)", "yuz", sayfa="kam")
    return k


def _yuz_loop():
    try:
        YUZ._model()      # ilk fotograf eklenirken beklenmesin
    except Exception as e:  # noqa: BLE001
        print("yuz modeli:", e)
    while True:
        time.sleep(5)
        now, t0 = time.time(), _yuz_is["t0"]
        if not t0 or (now - _yuz_is["son"] < 20 and now - t0 < 50):
            continue
        son, _yuz_is["t0"] = _yuz_is["son"], 0
        if not ayar("yuz_tanima") or KAYIT is None or not YUZ.var():
            continue
        try:
            _yuz_bak(t0, son)
            YUZ.hata = ""
        except Exception as e:  # noqa: BLE001
            YUZ.hata = type(e).__name__ + ": " + str(e)[:120]
            print("yuz tanima:", YUZ.hata)


@app.route("/api/telefon/yuz", methods=["GET", "POST"])
@login_required
def api_telefon_yuz():
    """GET durum; POST image/jpeg = fotograf ekle (saklanmaz, sadece sayisal izi); POST {sil: 1} = yuzu ve gecmisi sil."""
    if request.method == "POST":
        if request.is_json:
            if (request.get_json(silent=True) or {}).get("sil"):
                YUZ.sil("Mert")
        else:
            if (request.content_length or 0) > 6 * 1024 * 1024 or not request.content_length:
                return jsonify(error="Fotoğraf çok büyük"), 413
            veri = request.get_data(cache=False)
            if veri[:3] != b"\xff\xd8\xff":
                return jsonify(error="Fotoğraf okunamadı"), 400
            try:
                YUZ.ekle("Mert", veri)
            except ValueError as e:
                return jsonify(error=str(e)), 422
            except Exception as e:  # noqa: BLE001
                return jsonify(error="Olmadı: " + str(e)[:140]), 502
    return jsonify(dict(YUZ.durum(), acik=ayar("yuz_tanima"), kamera=XIAOMI_AD[YUZ_KAM]))

TANIMA_DUZELT_PATH = os.path.join(DATA_DIR, "tanima_duzelt.json")
DUZELT = tanima_duzelt.Duzelt(lambda: _load_json(TANIMA_DUZELT_PATH), lambda k: _save_json(TANIMA_DUZELT_PATH, k))
IZCI.yanlis_cb = lambda cid, s, p, k: ayar("mudur_kamera") and DUZELT.yanlis(cid, s, p, k)


@app.route("/api/rapor/tanima-duzelt", methods=["POST"])
def api_rapor_tanima_duzelt():
    """Mudur: {cid, sinif: person|cat|dog, olaylar: [yanlis olaylarin t'si], neden}. Yer ve puan olay kaydindan alinir."""
    if not _rapor_yetki():
        return jsonify(error="Anahtar geçersiz"), 403
    b = request.get_json(silent=True) or {}
    cid, sinif, ts = str(b.get("cid") or ""), str(b.get("sinif") or ""), b.get("olaylar")
    if not ayar("mudur_kamera"):
        return jsonify(error="Mert bu yetkiyi kapatmış"), 409
    if not isinstance(ts, list):
        return jsonify(error="olaylar liste olmalı"), 400
    L = [o for o in (_load_json(TANIMA_OLAY_PATH) or {}).get("olaylar") or [] if o["cid"] == cid and o["t"] in ts and (o.get("yer") or {}).get(sinif)]
    try:
        r = DUZELT.ekle(cid, L[-1]["ad"] if L else "", sinif, [{"t": o["t"], "puan": o["s"][sinif], "kutu": o["yer"][sinif]} for o in L], b.get("neden"))
    except ValueError as e:
        return jsonify(error=str(e), bulunan=len(L)), 409
    from tanima import ADLAR
    bildirim("Müdür kamerayı düzeltti", f"{r['ad']}: {len(L)} kez yanlış yerde {ADLAR.get(sinif, sinif)} görmüştü. {r['neden']} Geri almak Ajanlar > Müdür'de."[:230], "mudur-kamera", sayfa="kam")
    return jsonify(ok=True, duzeltme=r)


# --- Kumes gece isigi (Mert 2026-12-26: "kumes kamerasi insan gorurse, insan gidene kadar kumes tarafi projektor 1 ve 2'yi
# yaksin, 23.00'dan sabah 6'ya kadar"; "canli izlemeden bak, kameranin kendi algilamasindan degil"). Sadece kendi yaktigini
# sondurur; yaktiklari diske yazilir ki Evim yeniden baslarsa isik acik kalmasin.
KUMES_ISIK_PATH = os.path.join(DATA_DIR, "kumes_isik.json")
KUMES_ISIK_BAS, KUMES_ISIK_BIT = 23, 6
KUMES_ISIK_YOK = 120      # insan bu kadar sn gorunmezse gitmis sayilir (kamera arada kacirabilir, kumesin icine girebilir)
KUMES_ISIK_DURAN = 600    # kipirdamayan "insan" isigi en cok bu kadar sn tutar (sabit bir seyi insan sanirsa sabaha kadar yanmasin)
_kisik = {"lamba": [], "son": 0, "son_hareket": 0, "dene": 0, "not": "", "hata": ""}
_kisik_lock = threading.Lock()


def _kumes_kam(ad):
    return "kumes" in _tr_ascii(ad) and "cim" not in _tr_ascii(ad)   # "Kümes önü çimler" baska kamera


def _kumes_isik_saati():
    s = simdi_tr().hour
    return ayar("kumes_isik") and (s >= KUMES_ISIK_BAS or s < KUMES_ISIK_BIT)


def _kumes_isik_yaz():
    _save_json(KUMES_ISIK_PATH, {k: _kisik[k] for k in ("lamba", "not", "hata")})


def _kumes_gorus(cid, ad, insan, belki):
    """Kumes kamerasina her bakista cagrilir. insan: hareket eden, onayli insan; belki: karede insan var (duruyor olabilir)."""
    if not _kumes_kam(ad) or not (insan or belki):
        return
    now = time.time()
    with _kisik_lock:
        if insan:
            _kisik["son"] = _kisik["son_hareket"] = now
        elif now - _kisik["son_hareket"] < KUMES_ISIK_DURAN:
            _kisik["son"] = now
        if not insan or _kisik["lamba"] or not _kumes_isik_saati() or now < _kisik["dene"]:
            return
        _kisik["dene"] = now + 30     # hata olursa ya da ikisi de zaten aciksa her bakista yeniden denenmesin
        acilan, hata = [], ""
        devs = [d for d in get_devices() if d.get("switch_code") or d.get("gangs")]
        for k in ("pkumes1", "pkumes2"):
            isim, code = KOY3D_LAMBA[k]
            d = next((d for d in _isik_bul(isim, devs) if d.get("online") is not False), None)
            g = next((g for g in (d or {}).get("gangs") or [] if g["code"] == code), None)
            if not g:
                hata = "kümes projektörü bulunamadı ya da çevrim dışı"
                continue
            if g["on"]:
                continue
            _kisik["lamba"] = acilan + [[d["id"], code]]
            _kumes_isik_yaz()          # once yaz, sonra yak: tam bu anda yeniden baslarsa acik unutulmasin
            try:
                send_command(d["id"], code, True)
                acilan.append([d["id"], code])
            except Exception as e:  # noqa: BLE001
                hata = str(e)[:120]
        _kisik.update(lamba=acilan, hata=hata)
        if acilan:
            _kisik["not"] = f"{simdi_tr():%d.%m %H:%M} yandı"
        _kumes_isik_yaz()


def _kumes_isik_kontrol():
    """Insan gittiyse yaktiklarini sondurur; sondurulemeyen lamba listede kalir, yeniden denenir."""
    with _kisik_lock:
        if not _kisik["lamba"] or (time.time() - _kisik["son"] < KUMES_ISIK_YOK and ayar("kumes_isik")):
            return True
        kalan, hata = [], ""
        for did, code in _kisik["lamba"]:
            try:
                send_command(did, code, False)
            except Exception as e:  # noqa: BLE001
                kalan.append([did, code])
                hata = "söndürülemedi: " + str(e)[:100]
        _kisik.update(lamba=kalan, hata=hata)
        if not kalan:
            _kisik["not"] = _kisik["not"].split(",")[0] + f", {simdi_tr():%H:%M} söndü"
        _kumes_isik_yaz()
        return not kalan


def _kumes_isik_loop():
    k = _load_json(KUMES_ISIK_PATH) or {}
    with _kisik_lock:
        _kisik.update({x: k[x] for x in ("lamba", "not", "hata") if k.get(x)}, son=time.time())   # yeniden basladi: 2 dk daha bak
    while True:
        tamam = True
        try:
            tamam = _kumes_isik_kontrol()
        except Exception as e:  # noqa: BLE001
            _kisik["hata"] = str(e)[:120]
        time.sleep(5 if tamam else 30)


IZCI.gorus_cb = _kumes_gorus


# --- Koy garaj kapisi (Mert 2026-12-27): kumes kamerasindan acildi / kapandi / acik kaldi, ayrintisi garaj_kapi.py'de
GARAJ_KAPI_PATH = os.path.join(DATA_DIR, "garaj_kapi.json")
GKAPI = garaj_kapi.GarajKapi(lambda: _load_json(GARAJ_KAPI_PATH), lambda k: _save_json(GARAJ_KAPI_PATH, k),
                             lambda baslik, metin: ayar("garaj_kapi") and ayar("garaj_kapi_bildirim") and bildirim(baslik, metin, "garaj-kapi", sayfa="kam"),
                             lambda t: time.strftime("%H:%M", time.gmtime(t + 3 * 3600)))


_garaj_gec = {"son": "", "kay": (0, 0)}


def _kayit_kareler(cid, t0, t1, suz="fps=1,scale=960:-2"):
    """[t0, t1] arasi kayittan saniyede bir kare: [(t, jpeg)]. Suren parcanin .ts dosyasindan da okunur."""
    out = []
    for p in KAYIT.parcalar(cid, t0, t1):
        if p["t"] >= t1 or p["t"] + p["sure"] <= t0:
            continue
        a = KAYIT.aktif.get(cid)
        yol = KAYIT.yol(cid, p["dosya"]) if p.get("dosya") else os.path.join(
            os.path.dirname(a["dosya"]), "." + os.path.basename(a["dosya"])[:-4] + ".ts") if a else None
        if not yol or not os.path.exists(yol):
            continue
        bas = max(t0, p["t"])
        sure = min(t1, p["t"] + p["sure"]) - bas
        r = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-threads", "2", "-skip_loop_filter", "all", "-ss", str(bas - p["t"]), "-i", yol,
                            "-t", str(sure), "-an", "-vf", suz, "-f", "image2pipe", "-c:v", "mjpeg", "-q:v", "4", "pipe:1"],
                           capture_output=True, timeout=240, preexec_fn=lambda: os.nice(5)).stdout
        for i, k in enumerate(x for x in r.split(b"\xff\xd8\xff") if x):
            out.append((int(bas) + i, b"\xff\xd8\xff" + k))
    return sorted(out, key=lambda x: x[0])


def _garaj_araba_bak(t0, t1):
    """Kapi acikken gecen arabalar: canli bakis 4 saniyede bir kare verdigi icin 8 saniyelik gecisi kaciriyor, kayda bakilir."""
    cid = next((c for c, a, _ in _tanima_kameralar() if _kumes_kam(a)), None)
    if KAYIT is None or not cid:
        return
    bas = time.time()
    kareler = _kayit_kareler(cid, t0, t1)
    coz = time.time() - bas
    bakis = [(t, k, TANIMA.tani(k)) for t, k in kareler]
    bulunan = []
    if bakis:
        ilk = TANIMA.istek({"mod": "renk", "kutular": []}, [kareler[0][1]])
        en, boy = ilk["boy"]
        gunduz = ilk["doygun"] >= 8
        bulunan = garaj_kapi.gecisler(bakis, en, boy, lambda k, kutu: TANIMA.istek({"mod": "renk", "kutular": [kutu]}, [k])["r"][0], _garaj_gec["kay"])
        if not gunduz and not any(x["yon"] != "geçti" for x in bulunan):      # karanlikta araba taninmiyor: farin ve golgenin yonu
            seri = []
            for (_, a), (t, b) in zip(kareler, kareler[1:]):
                q = TANIMA.istek({"mod": "serit", "kutu": garaj_kapi.SERIT}, [a, b])
                seri.append((t, q["n"], q["x"]))
            bulunan = [{"t0": a, "t1": b, "renk": "bir", "yon": yon, "p": 0.7, "kare": dict(kareler)[an], "n": b - a + 1}
                       for a, b, yon, an in garaj_kapi.gece_gecisi(seri)]
    _garaj_gec["son"] = f"{GKAPI.saat(t0)}: {len(kareler)} kare, çözme {coz:.0f} sn, toplam {time.time() - bas:.0f} sn, {len(bulunan)} araba"
    for x in bulunan:
        if ilk["doygun"] < 8:      # gece goruntusu siyah beyaz: renk soylenemez
            x["renk"] = "bir"
        GKAPI.araba_ekle(x["t0"], x["renk"], x["yon"])
        if x["yon"] in ("girdi", "çıktı"):
            KCANLI.gecti(x["yon"], x["t0"])
        if x["yon"] == "çıktı":
            KCANLI.cikti()
        if ayar("garaj_kapi_bildirim"):
            bildirim(f"{x['renk'][0].upper()}{x['renk'][1:]} araba {x['yon']}", f"Köy garaj kapısı · saat {GKAPI.saat(x['t0'])}", "garaj-araba", sayfa="kam")
        _tanima_olay_kaydet(cid, "Kümes kamerası", {"car": x["p"]}, x["kare"], t=x["t0"])


# --- Koy gorselindeki gercek arabalar ve insanlar (Mert 2026-12-29), ayrintisi koy_canli.py'de
KCANLI_PATH = os.path.join(DATA_DIR, "koy_canli.json")
KCANLI_BOS = os.path.join(DATA_DIR, "koy_canli_bos_%s.jpg")      # araba yerinin bos hali, siyah beyaz gece karesi (kendi alir)


def _kcanli_bos_yaz(yer, kare):
    with open(KCANLI_BOS % yer, "wb") as f:
        f.write(kare)


def _kcanli_bos_oku():
    out = {}
    for yer in koy_canli.YERLER:
        if os.path.exists(KCANLI_BOS % yer):
            with open(KCANLI_BOS % yer, "rb") as f:
                out[yer] = f.read()
    return out


KCANLI = koy_canli.KoyCanli(lambda kare, kutular, esler, kay=0: TANIMA.istek({"mod": "arac", "kutular": kutular, "esler": [bool(e) for e in esler], "kay": kay},
                                                                             [kare] + [e for e in esler if e]),
                            kapi=lambda: GKAPI.son_acilis(), bos=_kcanli_bos_oku(), bos_yaz=_kcanli_bos_yaz)
ARABA_ORNEK = os.path.join(DATA_DIR, "araba_ornek.json")      # {ad: [[gorunus, kayit ani], ...]}; yalniz laptopta
_araba_ornek = {"d": _load_json(ARABA_ORNEK) or {}}


def _araba_kim(kare, kutu):
    """Beyaz arabanin sahibi: ornegi olanlardan hangisine benziyor. Ornek yoksa False (eski davranis)."""
    d = _araba_ornek["d"]
    if len(d) < 2:
        return False
    try:
        return koy_canli.tip_adi(TANIMA.istek({"mod": "araba_tip", "kutu": kutu, "ornek": {a: [v for v, _ in L] for a, L in d.items()}}, [kare])["s"])
    except Exception:  # noqa: BLE001
        return False


def _araba_tip_kur():
    KCANLI.tip = _araba_kim if len(_araba_ornek["d"]) > 1 else None


_araba_tip_kur()


@app.route("/api/rapor/araba-ogret", methods=["POST"])
def api_rapor_araba_ogret():
    """{ad: abla|baba, bas, bit: unix sn, yer: yakin|uzak, sil: bool}: bahce kaydinda o aralikta duran araba ornek olur (Mert 2027-01-01).
    Yalniz goruntuye bakilip araba kesin taninmissa gonderilir."""
    if not _rapor_yetki():
        return jsonify(error="Anahtar geçersiz"), 403
    b = request.get_json(silent=True) or {}
    ad, bas, bit = b.get("ad"), b.get("bas"), b.get("bit")
    if ad not in ("abla", "baba") or not all(isinstance(x, int) for x in (bas, bit)) or not 0 <= bit - bas <= 7200:
        return jsonify(error="ad, bas, bit?"), 400
    cid = next((c for c, a, _ in _tanima_kameralar() if izinli_kamera(a) and "bahce" in _tr_ascii(a)), None)
    yeni, atla = [], 0
    for i in range(6):
        t = bas + (bit - bas) * i // 5
        kare = next((k for _, k in _kayit_kareler(cid, t, t + 2)), None) if KAYIT is not None and cid else None
        en = KCANLI._dagit((TANIMA.istek({}, [kare]).get("zayif") or []), 960, 540) if kare else {}
        q = en.get(b.get("yer") or "uzak")
        if not q:
            atla += 1
            continue
        yeni.append([TANIMA.istek({"mod": "araba_tip", "kutu": q["k"]}, [kare])["v"], t])
    d = dict(_araba_ornek["d"])
    d[ad] = (([] if b.get("sil") else d.get(ad) or []) + yeni)[-24:]
    if not d[ad]:
        return jsonify(error="Kayıtta araba bulunamadı"), 404
    _save_json(ARABA_ORNEK, d)
    _araba_ornek["d"] = d
    _araba_tip_kur()
    return jsonify(ok=True, eklenen=len(yeni), atlanan=atla, ornek={a: len(L) for a, L in d.items()})


KCANLI.yukle(_load_json(KCANLI_PATH))
_kcanli_son = {"d": KCANLI.sakla()}


KIZ = koy_iz.Iz(os.path.join(DATA_DIR, "koy_iz"))


@app.route("/api/telefon/guzergah")
@login_required
def api_telefon_guzergah():
    gunler = KIZ.gunler()
    gun = request.args.get("gun") or (gunler[0] if gunler else "")
    return jsonify(gunler=gunler, gun=gun, gezinti=KIZ.gezintiler(gun)[:60], acik=ayar("koy_iz"))


def _koy_canli_kare(cid, ad, kare, bulunan):
    if not ayar("koy_canli"):
        return
    if "bahce" in lower_tr(ad).replace("ç", "c"):
        KCANLI.insanlar("bahce", bulunan)
        KCANLI.arabalar(kare, IZCI.zayif)
        d = KCANLI.sakla()
        oz = lambda q: {k: (y["renk"], y.get("ad")) if isinstance(y, dict) else y for k, y in q.items() if k not in ("t_gunduz", "t_bakis")}   # noqa: E731  "ic" sozluk degil: renk ya da None
        if oz(d) != oz(_kcanli_son["d"]) or d["t_bakis"] - _kcanli_son["d"]["t_bakis"] >= 60:
            _kcanli_son["d"] = d
            _save_json(KCANLI_PATH, d)
    elif _kumes_kam(ad):
        KCANLI.insanlar("kumes", bulunan)
    elif cid in koy_canli.KAMERA_H:
        KCANLI.insanlar(cid, bulunan)
    else:
        return
    if ayar("koy_iz"):
        KIZ.ekle(KCANLI.durum()["kisi"])


def _garaj_araba_loop():
    """Kapi acilinca bekler; kapaninca (acik kalirsa 2 dakikada bir, en cok 10 dakika) kayda bakar."""
    yol = os.path.join(DATA_DIR, "garaj_bakilan.json")      # kapi acikken Evim yeniden baslarsa o gecis de okunsun (Mert 2027-01-01 15:01)
    bakilan = max((_load_json(yol) or {}).get("t") or time.time(), time.time() - 900)      # bu ana kadarki kayda bakildi
    time.sleep(150)      # yarim kalan kayit parcalari once kurtarilir
    while True:
        time.sleep(4)
        try:
            if not (ayar("garaj_kapi") and ayar("kamera_tanima")):
                bakilan = time.time()
                continue
            ac, kapa = GKAPI.son_acilis()
            now = time.time()
            if not ac or (kapa and kapa + 8 <= bakilan):
                continue
            bas = max(bakilan, ac - 45)      # kapinin acildigi 10-15 sn gec anlasilir, kayit saati de ~20 sn geri kalabilir (Mert 2027-01-01 14:07: giren araba kacmisti)
            bit = kapa + 8 if kapa else now - 12
            if bas > ac + 600:         # uzun suredir acik: sadece kapanirken bak
                if not kapa:
                    continue
                bas = max(bas, kapa - 60)
            if (kapa and now < bit + 12) or (not kapa and bit - bas < 110):
                continue
            bit = min(bit, bas + 155)
            bakilan = bit
            _save_json(yol, {"t": bit})
            _garaj_araba_bak(bas, bit)
        except Exception as e:  # noqa: BLE001
            _garaj_gec["son"] = f"hata: {e}"[:200]


GARAJ_REF = os.path.join(DATA_DIR, "garaj_kapi_ref2.jpg")   # kapinin garaj_kapi.KUTULAR'daki yerinde goruldugu kare (kamera kayarsa buna gore bulunur)
GARAJ_REF_GECE = os.path.join(DATA_DIR, "garaj_kapi_ref2_gece.jpg")   # ayni yerin siyah beyaz gece karesi (kendi alir)
_garaj_ref = {"kare": None, "gece": None}


def _garaj_kare(cid, ad, kare, bulunan):
    if not _kumes_kam(ad):
        return
    for ne, yol in (("kare", GARAJ_REF), ("gece", GARAJ_REF_GECE)):
        if _garaj_ref[ne] is None and os.path.exists(yol):
            with open(yol, "rb") as f:
                _garaj_ref[ne] = f.read()
    ref = _garaj_ref["kare"]

    def olc(r, guven=garaj_kapi.KAY_GUVEN):
        return TANIMA.istek({"mod": "renk", "kutular": garaj_kapi.KUTULAR, "guven": guven}, [kare, r] if r else [kare])
    o = olc(ref)
    if ref and o["doygun"] < 8 and o["kay"][2] < garaj_kapi.KAY_GUVEN:   # gece: once gece karesiyle, o da benzemezse dusuk guvenle
        g = olc(_garaj_ref["gece"]) if _garaj_ref["gece"] else o
        o = g if g["kay"][2] >= garaj_kapi.KAY_GUVEN else olc(ref, garaj_kapi.GECE_GUVEN)
    GKAPI.bak(o)
    if ref and not _garaj_ref["gece"] and o["doygun"] < 8 and garaj_kapi.karar(o)[0] == "kapali" and max(abs(x) for x in o["kay"][:2]) < 0.005:
        with open(GARAJ_REF_GECE, "wb") as f:
            f.write(kare)
        _garaj_ref["gece"] = kare
    if not ref and garaj_kapi.karar(o)[0] == "kapali":
        with open(GARAJ_REF, "wb") as f:
            f.write(kare)
        _garaj_ref["kare"] = kare
    _garaj_gec["kay"] = tuple((o.get("kay") or (0, 0))[:2])


def _izci_ara(ad, sn):
    # gece kumese daha sik bak ki isik cabuk yansin; garaj kapisi acikken de sik bak ki gecen araba kacmasin
    return 3 if _kumes_kam(ad) and GKAPI.kipirdadi() else 5 if _kumes_kam(ad) and _kumes_isik_saati() else sn


def _kumes_esik(cid, ad, x):
    """Mert 2026-12-27: "kumes kamerasinin onunde geziniyorum, beni gormuyor". Yeni acida garaj kapisinin yanindaki insan
    uzak ve telin/puslu camin arkasinda kaldigi icin %42-62 cikiyordu, sinir %60. Goruntunun ust yarisinda ayakta duran
    insan icin %40 yeter (iki bakista ve kipirdayarak gorulmesi yine sart). Siyah beyaz gece goruntusunde degismez."""
    o = GKAPI.olcum
    if not (_kumes_kam(ad) and x["s"] == "person" and o and o["doygun"] >= 8):
        return None
    a, y, w, h = x["k"]
    en, boy = o["boy"]
    # 31 Aralik 09:52 ve 1 Ocak 09:14: kumesin dibindeki agac govdeleri ve tavuklar insan sanildi. Dusuk sinir yalniz kapi tarafinda (sagda)
    # ve insan boyundaki seye (kapidaki insan 130-165 piksel, tavuk en cok 86)
    return 0.4 if (y + h) < boy * 0.5 and h > 1.5 * w and a + w / 2 > en * 0.37 and h > boy * 0.17 else None


def _kare_bak(cid, ad, kare, bulunan):
    try:
        _koy_canli_kare(cid, ad, kare, bulunan)
    finally:
        _garaj_kare(cid, ad, kare, bulunan)


IZCI.kare_cb = _kare_bak
IZCI.esik_cb = _kumes_esik
IZCI.ara_cb = _izci_ara


def _tolay_klip(o):
    """Olayin kayittaki yeri: [{dosya, bas, bit}] (dosya icindeki saniyeler), ya da durum metni."""
    if KAYIT is None:
        return None, "Kayıt kapalı"
    t0, t1 = o["t"] - TOLAY_ONCE, o.get("son", o["t"]) + TOLAY_SONRA
    parca = KAYIT.parcalar(o["cid"], t0 - 400, t1)
    out = []
    for p in parca:
        if p["t"] + p["sure"] <= t0 or p["t"] >= t1:
            continue
        if p.get("simdi") or not p.get("dosya"):
            return out or None, "Kayıt birkaç dakika içinde hazır olur"
        out.append({"dosya": p["dosya"], "bas": round(max(0, t0 - p["t"]), 1), "bit": round(min(p["sure"], t1 - p["t"]), 1)})
    return (out, None) if out else (None, "Bu kamera kaydedilmiyor" if _kayit_kapali(KAYIT.adlar.get(o["cid"], "")) else "Bu ana ait kayıt yok")


GARAJ_ONCE, GARAJ_SONRA, GARAJ_ENCOK = 20, 8, 75     # kapi kaydi: acilmadan 20 sn once baslar, kapaninca biter, en cok 75 sn


@app.route("/api/telefon/garaj-kayit")
@login_required
def api_telefon_garaj_kayit():
    """Koy garaj kapisinin son 7 gundeki acilislari, her birinin kisa kumes kamerasi kaydi (Mert 2026-12-29)."""
    now = time.time()
    cid, ad = next(((c, a) for c, a, _ in _tanima_kameralar() if _kumes_kam(a)), (None, ""))
    out = []
    for o in GKAPI.acilislar(now - 7 * 86400)[:40]:
        son = max(o["t"] + 15, min(o["kapandi"] or now, o["t"] + GARAJ_ENCOK - GARAJ_ONCE - GARAJ_SONRA))
        klip, neden = _tolay_klip({"cid": cid, "t": o["t"] - GARAJ_ONCE + TOLAY_ONCE, "son": son + GARAJ_SONRA - TOLAY_SONRA}) if cid else (None, "Kümes kamerası yok")
        out.append(dict(o, cid=cid, kamera=ad, klip=klip, neden=neden))
    return jsonify(olaylar=out, simdi=int(now))


@app.route("/api/telefon/kamera-olaylar")
@login_required
def api_telefon_kamera_olaylar():
    from tanima import ADLAR
    lst = (_load_json(TANIMA_OLAY_PATH) or {}).get("olaylar") or []
    # Mert 2026-12-23: sadece bugun ve dun (TR) gosterilir
    import datetime
    dun_bas = datetime.datetime.combine(simdi_tr().date() - datetime.timedelta(days=1), datetime.time())
    sinir = time.time() - (simdi_tr() - dun_bas).total_seconds()
    lst = sorted((o for o in lst if o["t"] >= sinir), key=lambda o: -o["t"])[:int(request.args.get("n", 40) or 40)]
    out = []
    for o in lst:
        klip, neden = _tolay_klip(o)
        out.append({"t": o["t"], "son": o.get("son", o["t"]), "cid": o["cid"], "kamera": o["ad"],
                    "ne": [ADLAR.get(k, k) for k, _ in sorted(o["s"].items(), key=lambda x: -x[1])],
                    "siniflar": sorted(o["s"], key=lambda k: -o["s"][k]), "klip": klip, "neden": neden, "kim": o.get("kim")})
    return jsonify(olaylar=out, simdi=int(time.time()))


# --- Aksam kamera raporu (Mert 2026-12-25): Claude ajani her aksam fotograflari + gun ozetini alir, yorumlar, raporu geri yazar.
# Giris PIN ile degil uzun rastgele anahtarla: burada sadece SHA-256 ozeti var (repo herkese acik). Anahtar yalnizca bu iki
# yolu acar: bahce/kumes/kanarya fotograflari (salon asla) ve rapor yazma. Cihaz kumandasi yok.
RAPOR_ANAHTAR_SHA = "9e5c9a6acbd8e6be7008d1a2209402fd93d067f3b0e22d18fe2297bedd39619c"


def _rapor_yetki():
    k = request.headers.get("X-Rapor-Anahtar", "")
    return hmac.compare_digest(hashlib.sha256(k.encode()).hexdigest(), RAPOR_ANAHTAR_SHA)


def _rapor_ev(t0):
    """Evin son 24 saati: elektrik, kesinti, kuyu, pil, cevrim disi, yuklemeler. Biri hata verirse digerleri yine gelir."""
    out = {}

    def ekle(ad, fn):
        try:
            out[ad] = fn()
        except Exception as e:  # noqa: BLE001
            out[ad] = {"hata": str(e)[:100]}

    def enerji(d):
        if not d:
            return None
        with _energy_lock:
            gun = dict((_energy_log.get(d["id"]) or {}).get("days") or {})
        bugun = time.strftime("%Y-%m-%d")
        eski = [gun[k] for k in sorted(gun) if k < bugun][-7:]
        return {"bugun_kwh": round(gun.get(bugun, 0), 1), "onceki_gunler_kwh": [round(x, 1) for x in eski],
                "gunluk_ortalama_kwh": round(sum(eski) / len(eski), 1) if eski else None}

    def kuyu():
        gun = collections.defaultdict(lambda: [0, 0])
        for x in _load_json(_well_path()).get("runs", []):
            g = gun[time.strftime("%Y-%m-%d", time.localtime(x["start"]))]
            g[0] += 1
            g[1] += round((x["end"] - x["start"]) / 60, 1)
        return {k: {"kac_kez": v[0], "dakika": round(v[1], 1)} for k, v in sorted(gun.items())}

    devs = get_devices()
    ekle("elektrik_koy", lambda: enerji(koy_analizor()))
    ekle("elektrik_burgaz", lambda: enerji(burgaz_analizor()))

    def fatura():   # hesabi gercek faturayla karsilastirmak icin
        d = burgaz_analizor()
        with _energy_lock:
            e = json.loads(json.dumps(_energy_log.get(d["id"]) or {}))
        return {"fatura": d.get("bill"), "gunler": {k: round(v, 2) for k, v in sorted((e.get("days") or {}).items())[-70:]},
                "aylar": e.get("months"), "eski": e.get("bills"), "kaynak": e.get("bill_src"), "tarife": TARIFF}

    ekle("burgaz_fatura", fatura)
    ekle("kesintiler", lambda: {"suren": outage_info()["open"], "biten": [x for x in outage_info()["log"] if x["end"] >= t0]})
    ekle("kuyu", kuyu)
    ekle("zayif_piller", lambda: [{"ad": d["name"], "yuzde": d["battery"]} for d in devs
                                  if isinstance(d.get("battery"), (int, float)) and d["battery"] <= 20])
    ekle("sulama_cihazlari", lambda: [{"ad": d["name"], "online": d.get("online"), "tuslar": len(d.get("gangs") or [])} for d in devs
                                      if (d.get("switch_code") or d.get("gangs")) and re.search("sula|vana|valf|valve|kümes", lower_tr(d["name"]))])
    ekle("dereceler", lambda: [{"ad": d["name"], "online": d.get("online"), "derece": d.get("temp"), "ev": d.get("site"), "tur": d.get("category"), "kodlar": d.get("kodlar")} for d in devs
                               if d.get("temp") is not None or d.get("category") in ("wsdcg", "wk", "hjjcy") or d.get("kodlar") or re.search("derece|pano|sıcak", lower_tr(d["name"]))])
    ekle("kim_yakti", lambda: (_kim_log or [])[-200:])
    ekle("hidrofor", lambda: {"kayit": _load_json(_pump_path()), "iz": list(_pump_iz), "onarim": _pump_onarim, "mq": list(getattr(SL, "iz", None) or []), "analizor": [x[:3] for x in (koy_analizor() or {}).get("history") or []],
                              "cihazlar": [[d["name"], d.get("online"), d.get("on"), d.get("power"), d.get("current"), d.get("site"), "well" in d, d.get("category")] for d in devs if d.get("pump")]})
    ekle("musluk_gelgit", lambda: list(_gelgit_iz))
    ekle("sulama_bolgeleri", lambda: [z.get("name") for z in (_load_json(SULAMA_PATH) or {}).get("zones") or []])
    ekle("yedek", YEDEK.bilgi)
    ekle("telefon_yedek", lambda: (_dosya_boyut_toplam(os.path.realpath(DOSYA_DIR)), _telefon_yedek())[1])
    ekle("diskler", _usb_diskler)
    ekle("laptop_pil", _pil_ham)
    ekle("disk_bos", _disk_bilgi)
    ekle("dav", lambda: [{x: v.get(x) for x in ("adet", "son", "hata")} for v in (_load_json(DAV_PATH) or {}).values()])
    ekle("iphone_kopya", lambda: _load_json(os.path.join(DATA_DIR, "iphone_kopya.json")))
    ekle("koy_telefon", lambda: {**KOY_TELEFON.durum(), "tani": KOY_TELEFON.d.get("tani")})
    ekle("iphone_yarim", lambda: _load_json(os.path.join(DATA_DIR, "iphone_yarim.json")))
    ekle("iphone_ayla", lambda: _load_json(os.path.join(DATA_DIR, "iphone_ayla.json")))
    ekle("iphone_ayla_iz", lambda: _load_json(os.path.join(DATA_DIR, "iphone_ayla_iz.json")))
    if request.args.get("xidene") in XIAOMI_AD:
        _xiaomi_dene(request.args["xidene"])
    ekle("xiaomi_dene", lambda: dict(_xi_dene))
    ekle("bildirim", lambda: {"garaj_kapi": ayar("garaj_kapi_bildirim"), "telefon": sum(1 for x in PUSH.subs() if x.get("grup", "mert") == "mert"),
                              "son": [re.sub(r"https?://\S+", "*", x) for x in getattr(PUSH, "gecmis", [])]})
    if request.args.get("xi"):
        ekle("xiaomi", _xiaomi_yokla)
    if request.args.get("usb"):
        ekle("usb_ozet", _usb_ozet)
    if request.args.get("foto"):
        ekle("foto_kontrol", _foto_kontrol)
    ekle("yarim", lambda: dict(_yarim))
    ekle("oto_iz", lambda: [dict(x) for x in list(_oto_iz)[-150:]])
    ekle("hava", lambda: {"derece": (_weather["data"] or {}).get("temp"), "yas_dk": round((time.time() - _weather["time"]) / 60) if _weather["time"] else None,
                          "deneme_sn": round(time.time() - _weather["denedi"]) if _weather.get("denedi") else None, "hata": (_weather.get("hata") or "")[-160:],
                          "disk": (_load_json(HAVA_PATH) or {}).get("time"), "surum": RUNNING_HEAD})
    ekle("koy_isiklari", lambda: [[d["ad"], d.get("online") is not False, len(d["tuslar"])] for d in _anne_isiklar()])
    ekle("harita", lambda: [[g["ad"], [[n["ad"], n["d"], n["y"]] for n in g["n"]]] for g in _harita_veri()["gruplar"]])
    ekle("garaj_isik", lambda: _garaj_isik["son"])
    ekle("rgb", lambda: [[d["name"], d.get("online"), d.get("switch_code"), d.get("category"), bool(d.get("color_code"))] for d in devs if "rgb" in _tr_ascii(d["name"])])
    ekle("burgaz_isiklari", lambda: [[x["ad"], x["online"]] for x in _burgaz_isiklar()])
    ekle("kumes_isik", lambda: dict(_kisik, acik=ayar("kumes_isik")))
    ekle("kumes_insan", lambda: IZCI.kumes_ham)
    ekle("koy_canli", lambda: dict(KCANLI.durum(), acik=ayar("koy_canli"), son=[{k: y[k] for k in ("renk", "son", "yok", "hic", "oy", "ad", "adoy")} for y in KCANLI.yerler.values()], karanlik=KCANLI.gece, gece=KCANLI.g["not"], bos=list(KCANLI.bos)))
    ekle("garaj_kapi", lambda: dict(GKAPI.ozet(), acik=ayar("garaj_kapi"), araba_bakis=_garaj_gec["son"], kay=_garaj_gec["kay"]))
    ekle("cevrim_disi", lambda: [d["name"] for d in devs if not d.get("online")])
    ekle("yuklenen_dosyalar", lambda: (_load_json(YUKLEME_LOG) or {}).get(simdi_tr().strftime("%Y-%m-%d")) or {})
    return out


# --- Kanarya suluklari (Mert 2026-12-25: "yuzde kac dolu, bir deneyelim"; "kanarya isigini acip da bakabilirsin") ------
# Lamba kapaliysa acilir, tam boy (1080p) kare alinir, lamba eski haline doner. Dolulugu Claude resimden okur.
SULUK_PATH = os.path.join(DATA_DIR, "suluk.json")
SULUK_AZ = 25   # yuzde; bu ve altina ilk inisinde telefona bildirim
_suluk = {"son": 0, "calisiyor": False, "hata": ""}


def _suluk_lamba():
    aday = [d for d in get_devices() if "kanarya" in _tr_ascii(d["name"]) and d.get("category") != "sp"
            and (d.get("switch_code") or d.get("gangs"))]
    acik = [d for d in aday if d.get("online") is not False]
    if not acik:
        ad = [f"{d['name']} ({'çevrim dışı' if d.get('online') is False else 'tuşu yok'})" for d in get_devices()
              if "kanarya" in _tr_ascii(d["name"])]
        _suluk["lamba_yok"] = "; ".join(ad)
        return None
    return next((d for d in acik if any(w in _tr_ascii(d["name"]) for w in ("ampul", "isi", "lamba"))), acik[0])


def _suluk_lamba_yaz(lamba, ac):
    """lamba: [[cihaz id, tus], ...]. Acik kaldigi diske yazilir ki Evim yeniden baslarsa lamba acik unutulmasin."""
    if ac:
        _save_json(SULUK_PATH, dict(_load_json(SULUK_PATH), lamba=lamba))
    hata = None
    for did, code in lamba:
        for _ in range(3):
            try:
                send_command(did, code, ac)
                hata = None
                break
            except Exception as e:  # noqa: BLE001
                hata = e
                time.sleep(3)
    if hata and not ac:
        raise RuntimeError(f"lamba kapatılamadı: {hata}")
    if not ac:
        _save_json(SULUK_PATH, dict(_load_json(SULUK_PATH), lamba=None))


def _suluk_cek():
    from tanima import kare_al
    actik = None
    try:
        cid = next((c for c, a, salon in _tanima_kameralar() if not salon and "kanarya" in _tr_ascii(a)), None)
        if not cid:
            raise RuntimeError("kanarya kamerası çevrim dışı")
        d = _suluk_lamba()
        if d:
            kapali = [[d["id"], g["code"]] for g in d["gangs"] if not g["on"]] if d.get("gangs") else \
                ([] if d.get("on") else [[d["id"], d["switch_code"]]])
            if kapali:
                actik = kapali
                _suluk_lamba_yaz(kapali, True)
                time.sleep(25)   # kamera renkliye gecsin, yayindaki gecikme dolsun
        try:
            kareler = kare_al(SL.stream_url(cid), 3, sure=50, genislik=1920)
        except Exception:  # noqa: BLE001 - yayin bazen "yukleniyor"da kaliyor; yeni adresle bir kez daha dene
            time.sleep(5)
            kareler = kare_al(SL.stream_url(cid), 3, sure=50, genislik=1920)
        RAPOR._kaydet(time.time(), "s", cid, "", kareler[-1])
        _suluk["hata"] = "" if d else f"kanarya lambası bulunamadı, ışıksız çekildi ({_suluk.get('lamba_yok')})"
    except Exception as e:  # noqa: BLE001
        _suluk["hata"] = str(e)[:200]
    finally:
        try:
            if actik:
                _suluk_lamba_yaz(actik, False)
        except Exception as e:  # noqa: BLE001
            _suluk["hata"] = str(e)[:200]
        _suluk["calisiyor"] = False


def suluk_cek():
    """Arka planda bir cekim baslat (en fazla 3 dk'da bir)."""
    if _suluk["calisiyor"] or time.time() - _suluk["son"] < 180:
        return False
    _suluk.update(son=time.time(), calisiyor=True)
    threading.Thread(target=_suluk_cek, daemon=True).start()
    return True


def _suluk_acilis():
    """Cekim sirasinda Evim kapandiysa acik kalan lambayi kapat."""
    time.sleep(60)
    lamba = (_load_json(SULUK_PATH) or {}).get("lamba")
    if lamba and not _suluk["calisiyor"]:
        _suluk_lamba_yaz(lamba, False)


def _suluk_oku():
    """Kayitli okumalar, en yeni sonda: [{t, suluklar: [{id, ad, kutu, yuzde, emin}]}]"""
    return (_load_json(SULUK_PATH) or {}).get("okumalar") or []


YEDEK_NOT_PATH = os.path.join(DATA_DIR, "yedek_not.json")


@app.route("/api/rapor/yedek-not", methods=["POST"])
def api_rapor_yedek_not():
    """Yedeklere her gun bakan ajanin notu (Mert 2026-12-29): {not: "..."}; bos yazi notu kaldirir."""
    if not _rapor_yetki():
        return jsonify(error="Anahtar geçersiz"), 403
    b = request.get_json(silent=True)
    if not isinstance(b, dict) or not isinstance(b.get("not"), str):
        return jsonify(error="Not eksik"), 400
    yazi, eski = " ".join(b["not"].split())[:200], _load_json(YEDEK_NOT_PATH)
    _ajan_iz("foto")
    if yazi != eski.get("not"):   # ayni sorun suruyorsa zamani degismesin: "Tamam" denen not geri gelmez
        _save_json(YEDEK_NOT_PATH, {"t": int(time.time()), "not": yazi})
    return jsonify(ok=True, var=bool(yazi))


@app.route("/api/rapor/suluk", methods=["POST"])
def api_rapor_suluk():
    """Claude'un okudugu doluluklar: {dosya, suluklar: [{id, ad, kutu: [x, y, w, h] (0-1), yuzde: 0-100 ya da null, emin}]}."""
    if not _rapor_yetki():
        return jsonify(error="Anahtar geçersiz"), 403
    b = request.get_json(silent=True) or {}
    m = re.fullmatch(r"(\d+)-s-[0-9A-Za-z_]+-\.jpg", str(b.get("dosya") or ""))
    foto = m and os.path.join(RAPOR.dizin, m.group(0))
    if not m or not os.path.exists(foto):
        return jsonify(error="Fotoğraf bulunamadı"), 400
    try:
        lst = []
        for s in b["suluklar"][:20]:
            kutu = [round(float(v), 4) for v in s["kutu"]]
            yuzde = None if s.get("yuzde") is None else int(round(float(s["yuzde"])))
            if len(kutu) != 4 or not all(0 <= v <= 1 for v in kutu) or not kutu[2] or not kutu[3] or not 0 <= (yuzde or 0) <= 100:
                raise ValueError
            if not re.fullmatch(r"[a-z0-9_]{1,20}", str(s["id"])) or not str(s["ad"]).strip():
                raise ValueError
            lst.append({"id": s["id"], "ad": str(s["ad"]).strip()[:40], "kutu": kutu, "yuzde": yuzde, "emin": bool(s.get("emin"))})
        if not lst:
            raise ValueError
    except (KeyError, TypeError, ValueError):
        return jsonify(error="Suluk listesi hatalı"), 400
    eski = _suluk_oku()
    onceki = {s["id"]: s["yuzde"] for o in eski for s in o["suluklar"] if s["yuzde"] is not None and s["emin"]}
    shutil.copyfile(foto, os.path.join(DATA_DIR, "suluk.jpg"))
    okuma = {"t": int(m.group(1)), "suluklar": lst}
    _save_json(SULUK_PATH, dict(_load_json(SULUK_PATH), okumalar=([o for o in eski if o["t"] != okuma["t"]] + [okuma])[-60:]))
    az = [s for s in lst if s["emin"] and s["yuzde"] is not None and s["yuzde"] <= SULUK_AZ and onceki.get(s["id"], 100) > SULUK_AZ]
    if az and ayar("suluk_uyari"):
        bildirim("Kanarya suyu azalıyor", ", ".join(f"{s['ad']} yaklaşık %{s['yuzde']}" for s in az), "suluk", sayfa="kam")
    return jsonify(ok=True, uyari=len(az))


@app.route("/api/telefon/suluk")
@login_required
def api_telefon_suluk():
    ok = _suluk_oku()
    if not ok:
        return jsonify(okuma=None)
    son, gecmis = ok[-1], {}
    for o in ok[:-1]:
        for s in o["suluklar"]:
            if s["yuzde"] is not None:
                gecmis[s["id"]] = {"t": o["t"], "yuzde": s["yuzde"]}
    return jsonify(okuma=dict(son, suluklar=[dict(s, onceki=gecmis.get(s["id"])) for s in son["suluklar"]]), az=SULUK_AZ)


@app.route("/api/widget/su")
def api_widget_su():
    """Mert 2026-12-27: telefon ana ekran widget'i (Claude uygulamasi) icin kanarya suluklarinin yuzdeleri.
    Giris gerekmez (widget sifre tutamaz); sadece son okumanin saatini, adlari ve yuzdeleri verir, resim yok."""
    son = (_suluk_oku() or [{"t": 0, "suluklar": []}])[-1]
    r = jsonify(zaman=int(time.time()), olcum=son["t"], az=SULUK_AZ,
                suluklar=[{"id": s["id"], "ad": s["ad"], "yuzde": s["yuzde"], "emin": bool(s["emin"])} for s in son["suluklar"]])
    r.headers["Cache-Control"] = "no-store"
    return r


@app.route("/api/telefon/suluk-foto")
@login_required
def api_telefon_suluk_foto():
    p = os.path.join(DATA_DIR, "suluk.jpg")
    return send_file(p, mimetype="image/jpeg", max_age=86400) if os.path.exists(p) else ("", 404)   # adreste ?t= var


def _rapor_olay_gun():
    say = collections.Counter()
    for o in (_load_json(TANIMA_OLAY_PATH) or {}).get("olaylar") or []:
        if izinli_kamera(o["ad"]):
            say[RAPOR.saat(o["t"])[:5] + " " + o["ad"]] += 1
    return dict(say)


def _surec_yuk(sn=4):
    """Islemciyi en cok kullanan 8 surec (% tek cekirdek). Komutun sadece adi yazilir (adres/anahtar icerebilir)."""
    def oku():
        out = {}
        for p in os.listdir("/proc"):
            if p.isdigit():
                try:
                    with open(f"/proc/{p}/stat") as f:
                        s = f.read()
                    ad, r = s[s.index("(") + 1:s.rindex(")")], s[s.rindex(")") + 2:].split()
                    out[p] = (ad, int(r[1]), sum(int(x) for x in r[11:15]))   # kendi + biten cocuklari
                except (OSError, ValueError, IndexError):
                    pass
        return out
    a = oku()
    time.sleep(sn)
    b = oku()
    hz = os.sysconf("SC_CLK_TCK")
    say = collections.Counter()
    for p, (ad, _, t) in b.items():
        say[f"{ad}:{p}"] = round(100 * max(0, t - (a[p][2] if p in a else 0)) / hz / sn)
    return dict(x for x in say.most_common(8) if x[1] > 0)


def _is_parcacigi_yuk(sn=3):
    """Evim'in icinde islemciyi en cok yoran 4 is parcacigi: % ve o anki yerleri (dosya:satir islev; veri yok)."""
    def oku():
        out = {}
        for t in threading.enumerate():
            try:
                with open(f"/proc/self/task/{t.native_id}/stat") as f:
                    s = f.read()
                r = s[s.rindex(")") + 2:].split()
                out[t.ident] = (t.name, int(r[11]) + int(r[12]))
            except (OSError, ValueError, IndexError, TypeError):
                pass
        return out
    a, yer = oku(), collections.defaultdict(collections.Counter)
    for _ in range(sn * 10):
        time.sleep(0.1)
        for i, f in sys._current_frames().items():
            iz = []
            while f and len(iz) < 6:
                iz.append(f"{os.path.basename(f.f_code.co_filename)}:{f.f_lineno} {f.f_code.co_name}")
                f = f.f_back
            yer[i][" < ".join(iz)] += 1
    b, hz = oku(), os.sysconf("SC_CLK_TCK")
    yuk = sorted(((round(100 * (v[1] - a[i][1]) / hz / sn), i, v[0]) for i, v in b.items() if i in a), reverse=True)[:4]
    return [{"yuzde": y, "ad": ad, "yer": yer[i].most_common(3)} for y, i, ad in yuk if y > 0]


def _rapor_kayit():
    """Kamera kayitlarinin durumu (salon yok): son 24 saatte saat basina kac dk kayit var, son hata, yayin yolu."""
    if KAYIT is None:
        return {}
    now, out = time.time(), {}
    for cid, ad, _ in _tanima_kameralar():
        if not izinli_kamera(ad):
            continue
        p = [x for x in KAYIT.parcalar(cid, now - 86400, now) if x.get("dosya")]
        dk = collections.defaultdict(float)
        for x in p:
            dk[RAPOR.saat(x["t"])[:8]] += x["sure"] / 60
        har = collections.Counter(RAPOR.saat(t)[:8] for t in KAYIT.hareketler(cid, now - 86400, now + 1))
        gb, sa = KAYIT.olcu(cid)
        out[ad] = {"kapali": _kayit_kapali(ad), "gb": gb, "saat": sa, "parca": len(p), "hareket_saatlik": dict(har), "saatlik_dk": {k: round(v) for k, v in dk.items()}, "yol": _kayit_tur.get(cid),
                   "hata": KAYIT.hatalar.get(cid), "son_parcalar": [[RAPOR.saat(x["t"])[-5:], x["sure"]] for x in p[-15:]],
                   "yarim": sorted(f for k in KAYIT.klasorler(cid) for f in KAYIT._ls(k) if f.startswith("."))[-6:],
                   "gunler": KAYIT.gunler(cid), "yer": {os.path.dirname(k): round(sum(os.path.getsize(y) for y in KAYIT._kayitlar(cid).values() if y.startswith(k + "/")) / 1e9, 2)
                                                        for k in KAYIT.klasorler(cid)}}
    out["kanarya_silindi"] = _load_json(os.path.join(DATA_DIR, "kanarya_kayit_silindi.json"))
    out["bos_gb"] = round(shutil.disk_usage(KAYIT.kok).free / 1e9)
    return out


def _rapor_yuk():
    """Laptop yuku: son 1 saatin 5 dk'lik islemci ortalamalari (%), sicaklik, bir tanimanin suresi (sn)."""
    kova = collections.defaultdict(list)
    for x in list(_sunucu["gecmis"]):
        kova[int(x[0]) // 300 * 300].append(x[1])
    return {"cpu_5dk": {RAPOR.saat(k)[-5:]: round(sum(v) / len(v)) for k, v in sorted(kova.items())},
            "isi_5dk": {RAPOR.saat(x[0])[-5:]: x[2] for x in list(_sunucu["gecmis"])[::30] if len(x) > 2},
            "surecler": dict(_surec_yuk(), evim_pid=os.getpid()) if request.args.get("surec") else None,
            "parcaciklar": _is_parcacigi_yuk() if request.args.get("surec") else None,
            "akis": {str(c)[-6:]: dict(s.olcu, parca=s.parca, kare=s.kare_say) for c, s in list(IZCI.surekli.items())},
            "sicaklik": _sicaklik(), "yuk": round(os.getloadavg()[0], 2) if hasattr(os, "getloadavg") else None,
            "tani_sn": TANIMA.son_sure}


@app.route("/api/rapor/paket")
def api_rapor_paket():
    if not _rapor_yetki():
        return jsonify(error="Anahtar geçersiz"), 403
    from tanima import ADLAR
    saat = request.args.get("saat", "")   # kac saat geriye bakilsin (gece raporu 14)
    t0 = int(time.time()) - 3600 * (min(48, max(1, int(saat))) if re.fullmatch(r"[0-9]{1,3}", saat) else 24)
    if request.args.get("kare"):   # o anki kareler arka planda alinir, 1-2 dk sonraki pakette gelir
        RAPOR.hemen(_tanima_kameralar, _kare_adres)
    if request.args.get("suluk"):
        suluk_cek()
    if request.args.get("foto") and saat == "48":
        _ajan_iz("durum")
    olay = [o for o in (_load_json(TANIMA_OLAY_PATH) or {}).get("olaylar") or [] if o["t"] >= t0 and izinli_kamera(o["ad"])]
    ozet = {"simdi": simdi_tr().strftime("%Y-%m-%d %H:%M"),
            "kameralar": [dict({"cid": c, "ad": a}, **({"yer": XIAOMI_YER[c]} if c in XIAOMI_YER else {})) for c, a, _ in _tanima_kameralar() if izinli_kamera(a)],
            "olaylar": [{"t": o["t"], "saat": RAPOR.saat(o["t"]), "sure_sn": o.get("son", o["t"]) - o["t"], "cid": o["cid"],
                         "kamera": o["ad"], "ne": [ADLAR.get(k, k) for k in o["s"]], "puan": o["s"], "yer": o.get("yer") or {}} for o in olay],
            # olay hic yoksa "gorulmedi" mi, "tanima calismiyor" mu anlasilsin
            "tanima": {"acik": ayar("kamera_tanima"), "hata": TANIMA.hata, "surekli": IZCI.surekli_durum, "kare_hata": RAPOR.hata,
                       "son_bakislar": [dict(x, saat=RAPOR.saat(x["t"])) for x in IZCI.olaylar if izinli_kamera(x["kamera"])][:10],
                       # son 3 gunun olay sayisi ve kamera basina son hareket / son bakis: "0 olay" neden, buradan anlasilir
                       "yuk": _rapor_yuk(), "evim_acilis": RAPOR.saat(_EVIM_START), "olay_gun": _rapor_olay_gun(),
                       "kameralar": {a: {"son_hareket": RAPOR.saat(_last_motion[c]) if _last_motion.get(c) else None,
                                         "son_bakis": RAPOR.saat(IZCI.son_analiz[c]) if IZCI.son_analiz.get(c) else None,
                                         "hata": IZCI.bakis_hata.get(a)}
                                     for c, a, _ in _tanima_kameralar() if izinli_kamera(a)}},
            "kayit": _rapor_kayit(),
            "suluk": {"calisiyor": _suluk["calisiyor"], "hata": _suluk["hata"], "onceki": (_suluk_oku() or [None])[-1]},
            "ev": _rapor_ev(t0)}
    return send_file(RAPOR.paket(ozet, t0), mimetype="application/zip", max_age=0)


@app.route("/api/rapor/kumes-kareler")
def api_rapor_kumes_kareler():
    """Kumes kaydindan belli araliklarla kucuk kareler (Mert 2026-12-26: "tavuklar kacta kumesten cikti").
    ?bas=<unix sn>&adim=<sn>&n=<en cok 24> -> zip, dosya adlari <unix sn>.jpg. Kumes kamerasi; &kam=bahce: bahce
    kamerasi (Mert 2026-12-29: gece gelen araba neden gorulmedi). Baska kamera secilemez."""
    if not _rapor_yetki():
        return jsonify(error="Anahtar geçersiz"), 403
    try:
        bas, adim, n = int(request.args["bas"]), max(1, int(request.args.get("adim", 600))), min(24, max(1, int(request.args.get("n", 24))))
    except (KeyError, ValueError):
        return jsonify(error="bas, adim, n sayı olmalı"), 400
    ara = request.args.get("kam")
    cid = next((c for c, a, _ in _tanima_kameralar() if izinli_kamera(a) and
                (c == ara if ara in XIAOMI_AD else "bahce" in _tr_ascii(a) if ara == "bahce" else _guvercin_kam(a) if ara == "guvercin" else _kumes_kam(a))), None)
    if KAYIT is None or not cid:
        return jsonify(error="Kameranın kaydı yok"), 404
    if not _koy_kare_kilit.acquire(timeout=20):
        return jsonify(error="Meşgul, tekrar dene"), 503
    buf, son = io.BytesIO(), time.time() + 45   # laptop yorulmasin: tek ffmpeg, en fazla 45 sn
    try:
        parca = [p for p in KAYIT.parcalar(cid, bas, bas + adim * n) if p.get("dosya") or p.get("simdi")]
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED) as z:
            for i in range(n):
                t = bas + i * adim
                p = next((p for p in parca if p["t"] <= t < p["t"] + p["sure"] - 3), None)
                yol = (KAYIT.yol(cid, p["dosya"]) if p.get("dosya") else KAYIT.canli_yol(cid)) if p else None   # suren parca da okunur
                if not yol or time.time() > son:
                    continue
                try:
                    r = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(t - p["t"]), "-i", yol, "-frames:v", "1", "-vf", "scale=960:-2",
                                        "-f", "image2", "-c:v", "mjpeg", "-q:v", "5", "pipe:1"], capture_output=True, timeout=15).stdout
                except (OSError, subprocess.SubprocessError):
                    continue
                if r:
                    z.writestr(f"{t}.jpg", r)
    finally:
        _koy_kare_kilit.release()
    buf.seek(0)
    return send_file(buf, mimetype="application/zip", max_age=0)


@app.route("/api/rapor/araba-tani")
def api_rapor_araba_tani():
    if not _rapor_yetki():
        return jsonify(error="Anahtar geçersiz"), 403
    return jsonify(tani=ARABA.giris_tani())


@app.route("/api/rapor/koy-bos", methods=["POST"])
def api_rapor_koy_bos():
    """{t: unix sn}: bahce kaydindaki o siyah beyaz gece karesi araba yerlerinin bos hali olur (Mert 2027-01-01: "arabasi hala duruyor, aslinda yok")."""
    if not _rapor_yetki():
        return jsonify(error="Anahtar geçersiz"), 403
    try:
        t = int((request.get_json(silent=True) or {})["t"])
    except (KeyError, ValueError, TypeError):
        return jsonify(error="t sayı olmalı"), 400
    cid = next((c for c, a, _ in _tanima_kameralar() if izinli_kamera(a) and "bahce" in _tr_ascii(a)), None)
    kare = next((k for _, k in _kayit_kareler(cid, t, t + 2)), None) if KAYIT is not None and cid else None
    if not kare:
        return jsonify(error="O saatte kayıt yok"), 404
    if KCANLI.olc(kare, [], [])["doygun"] >= 3:
        return jsonify(error="Siyah beyaz gece karesi değil"), 400
    KCANLI.bos_koy(kare)
    return jsonify(ok=True)


@app.route("/api/rapor/yaz", methods=["POST"])
def api_rapor_yaz():
    if not _rapor_yetki():
        return jsonify(error="Anahtar geçersiz"), 403
    if (request.content_length or 0) > 40000:
        return jsonify(error="Rapor çok uzun"), 413
    try:
        r = RAPOR.yaz(request.get_json(silent=True))
    except ValueError as e:
        return jsonify(error=str(e)), 400
    bildirim("Gece raporu" if r["tur"] == "gece" else "Gündüz raporu", r["ozet"][:180], "rapor", sayfa="rapor")
    return jsonify(ok=True, abone=len([x for x in PUSH.subs() if x.get("grup", "mert") == "mert"]))


# --- Laptop nobetcisi (Mert 2026-12-28): bkz. nobetci.py. Haftalik devriye ozeti rapor anahtariyla okur, sadece okuma.
NOBETCI = Nobetci(DATA_DIR, HERE, lambda b, m: bildirim(b, m, "nobetci"), simdi_tr)


@app.route("/api/rapor/nobet")
def api_rapor_nobet():
    if not _rapor_yetki():
        return jsonify(error="Anahtar geçersiz"), 403
    _ajan_iz("guvenlik")
    return jsonify(dict(NOBETCI.ozet(), acik=ayar("nobetci")))


# --- Mudur ve bahcivan ajanlari (Mert 2026-12-30: "1'i yapalim ama diger ajanlar da rapor verecek", "bahcivan sadece
# haziran temmuz agustos eylul"). Bilgiyi rapor anahtariyla okur, yazilarini geri gonderirler; hicbir seyi acip kapatamazlar.
AJAN_YAZI = AjanYazi(DATA_DIR)
MUDUR_EV = ("elektrik_koy", "elektrik_burgaz", "kesintiler", "kuyu", "zayif_piller", "yedek", "disk_bos", "cevrim_disi", "kumes_insan")


def _mudur_gunler():
    """Gun gun olcumler; birikir, boylece mudur zamanla neyin normal oldugunu bilir."""
    out = collections.defaultdict(dict)
    for ad, d in (("koy_kwh", koy_analizor()), ("burgaz_kwh", burgaz_analizor())):
        with _energy_lock:
            g = dict(((_energy_log.get(d["id"]) if d else None) or {}).get("days") or {})
        for k, v in g.items():
            out[k][ad] = round(v, 1)
    kuyu = collections.defaultdict(float)
    for x in (_load_json(_well_path()) or {}).get("runs", []):
        kuyu[time.strftime("%Y-%m-%d", time.localtime(x["start"]))] += (x["end"] - x["start"]) / 60
    for i in range(WELL_KEEP_DAYS):       # kaydi hic olmayan gun = calismadi
        k = time.strftime("%Y-%m-%d", time.localtime(time.time() - i * 86400))
        out[k]["kuyu_dk"] = round(kuyu.get(k, 0), 1)
    for k, v in ((_load_json(_pump_path()) or {}).get("days") or {}).items():
        out[k]["hidrofor_sn"] = round(v.get("sec") or 0)
    h = next((x for x in (_weather.get("data") or {}).get("days") or [] if x["date"] == time.strftime("%Y-%m-%d")), None)
    if h:
        out[h["date"]].update(en_soguk=h["min"], en_sicak=h["max"], yagis_mm=h.get("mm"))
    return AJAN_YAZI.olcum(out)


def _ajan_hava():
    return [{k: x.get(k) for k in ("date", "min", "max", "rain", "mm", "wind")} for x in (_weather.get("data") or {}).get("days") or []]


@app.route("/api/rapor/mudur")
def api_rapor_mudur():
    """Butun ajanlarin son yazdiklari + evin sayilari (resim yok, guvenlik bulgusu yok)."""
    if not _rapor_yetki():
        return jsonify(error="Anahtar geçersiz"), 403
    t0 = int(time.time()) - 86400
    ev, gun = _rapor_ev(t0), _mudur_gunler()
    ok, yn = _suluk_oku(), _load_json(YEDEK_NOT_PATH) or {}
    s = lambda t: RAPOR.saat(t) if t else None   # noqa: E731
    return jsonify(
        simdi=simdi_tr().strftime("%Y-%m-%d %H:%M"),
        kamera_raporlari=[{"tur": "gece" if r.get("tur") == "gece" else "gunduz", "saat": s(r["t"]), "ozet": r["ozet"],
                           "maddeler": [{"metin": m["metin"], "onem": m.get("onem")} for m in r["maddeler"]]} for r in RAPOR.liste()[:4]],
        kanarya=ok and {"saat": s(ok[-1]["t"]), "suluklar": [{k: x.get(k) for k in ("ad", "yuzde", "emin")} for x in ok[-1]["suluklar"]]},
        yedek_notu={"saat": s(yn.get("t")), "not": yn.get("not")},
        bahcivan=[dict(x, saat=s(x["t"])) for x in AJAN_YAZI.yazilar("bahce")[:1]],
        sulama={"yetki": ayar("mudur_sulama"), "programlar": _sprog_oku(), "bolgeler": [{"id": str(z.get("id")), "ad": z.get("name")} for z in (_load_json(SULAMA_PATH) or {}).get("zones") or []]},
        ev={k: ev.get(k) for k in MUDUR_EV}, garaj_kapi=[[s(t), n] for t, n in ((ev.get("garaj_kapi") or {}).get("olaylar") or []) if t >= t0],
        gunler=dict(sorted(gun.items())[-45:]), hava=_ajan_hava(), su_bekcisi=dict(_su_durum(), son_calismalar=(SU_BEKCI.oku().get("calisma") or [])[-40:], dolumlar=(SU_BEKCI.oku().get("dolum") or [])[-20:],
                                                                            kesimler=(SU_BEKCI.oku().get("kesimler") or [])[-5:]),
        kamera_duzeltme={"yetki": ayar("mudur_kamera"), "liste": [dict(x, saat=s(x["t"])) for x in DUZELT.liste()]},
        onceki_yazilar=[dict(x, saat=s(x["t"])) for x in AJAN_YAZI.yazilar("mudur")[:7]])


@app.route("/api/rapor/bahce")
def api_rapor_bahce():
    """Bahcivan: cimlerin bugunku ve eski ogle kareleri (rapor.py bahce_kare) + hava, programlar, vana hareketleri -> zip."""
    if not _rapor_yetki():
        return jsonify(error="Anahtar geçersiz"), 403
    zones = [{"id": z.get("id"), "ad": z.get("name")} for z in (_load_json(SULAMA_PATH) or {}).get("zones") or []]
    vana = [[RAPOR.saat(x[0]), x[1], x[2], x[3]] for x in _kim_oku() if re.search("sula|vana|valf|valve|cim|musluk", _tr_ascii(x[1]))][-200:]
    ozet = {"simdi": simdi_tr().strftime("%Y-%m-%d %H:%M"), "hava": _ajan_hava(), "bolgeler": zones, "programlar": _sprog_oku(), "vana_hareketleri": vana,
            "gunler": dict(sorted(_mudur_gunler().items())[-21:]), "onceki_yazilar": [dict(x, saat=RAPOR.saat(x["t"])) for x in AJAN_YAZI.yazilar("bahce")[:7]]}
    return send_file(RAPOR.bahce_paket(ozet, {re.sub(r"[^0-9a-zA-Z_]", "", c): a for c, a, _ in _tanima_kameralar()}), mimetype="application/zip", max_age=0)


@app.route("/api/rapor/ajan-yaz", methods=["POST"])
def api_rapor_ajan_yaz():
    """{ajan: mudur|bahce, ozet, maddeler: [{metin, kim?, onem?}], bildir?: false}"""
    if not _rapor_yetki():
        return jsonify(error="Anahtar geçersiz"), 403
    if (request.content_length or 0) > 20000:
        return jsonify(error="Yazı çok uzun"), 413
    b = request.get_json(silent=True)
    try:
        r = AJAN_YAZI.yaz(b)
    except ValueError as e:
        return jsonify(error=str(e)), 400
    ajan = b["ajan"]
    git = ayar(ajan + "_bildirim") and b.get("bildir") is not False
    if git:
        bildirim("Müdür" if ajan == "mudur" else "Bahçıvan", r["ozet"][:220], "ajan-" + ajan, sayfa=ajan)
    return jsonify(ok=True, bildirim=bool(git), abone=len([x for x in PUSH.subs() if x.get("grup", "mert") == "mert"]))


# --- Ajanlar sayfasi (Mert 2026-12-30), saatler ajanlar.py'de ------------------------------------------------------
AJAN_IZ_PATH = os.path.join(DATA_DIR, "ajan_iz.json")


def _ajan_iz(kim):
    """Ajan simdi geldi. Saatinden cok uzaktaki istek (elle bakis) sayilmaz."""
    a = next(x for x in ajanlar.ZAMANLI if x["id"] == kim)
    now = int(time.time())
    if any(t and t[0] - 300 <= now <= t[1] + 3600 for t in ajanlar.turlar(a, now)):
        _save_json(AJAN_IZ_PATH, dict(_load_json(AJAN_IZ_PATH) or {}, **{kim: now}))


@app.route("/api/telefon/ajanlar")
@login_required
def api_telefon_ajanlar():
    """Ofisteki ajanlar: siradaki rapor saati ve son isleri. Guvenlik bulgusu verilmez, onlar sohbete yazilir."""
    now, iz, son = int(time.time()), _load_json(AJAN_IZ_PATH) or {}, {}
    for r in RAPOR.liste():
        son.setdefault("gece" if r.get("tur") == "gece" else "aksam", (r["t"], r["ozet"]))
    ok = _suluk_oku()
    if ok:
        y = sorted((s["yuzde"], s["ad"]) for s in ok[-1]["suluklar"] if s["yuzde"] is not None)
        son["kanarya"] = (ok[-1]["t"], f"{len(ok[-1]['suluklar'])} suluğa baktı. En az su: {y[0][1]}, yaklaşık %{y[0][0]}." if y else "Su seviyesi okunamadı.")
    yn = _load_json(YEDEK_NOT_PATH) or {}
    if iz.get("foto") or yn.get("t"):
        son["foto"] = (iz.get("foto") or yn["t"], yn.get("not") or "Yedeklerde sorun yok.")
    for k in ("guvenlik", "durum"):
        if iz.get(k):
            son[k] = (iz[k], "Sonucu sohbete yazdı.")
    mad = {}
    for k in ("mudur", "bahce"):
        y = AJAN_YAZI.yazilar(k)
        if y:
            son[k], mad[k] = (y[0]["t"], y[0]["ozet"]), y[:7]
    liste = []
    for a in ajanlar.ZAMANLI:
        t, yazi = son.get(a["id"], (None, ""))
        liste.append(dict(ajanlar.durum(a, now, t), son=t, yazi=yazi, **({"yazilar": mad[a["id"]]} if a["id"] in mad else {})))
    n = NOBETCI.ozet()
    gun0 = int(simdi_tr().replace(hour=0, minute=0, second=0, microsecond=0).timestamp())
    tus = [{"t": x[0], "ad": x[1], "acik": x[2], "kim": x[3]} for x in _kim_oku()[-400:]][::-1]
    return jsonify(simdi=now, liste=liste, su=_su_durum(), nobet={"acik": ayar("nobetci"), "son": n["son_bakis"], "hata": bool(n["hata"])},
                   tus=tus, bugun=sum(x["t"] >= gun0 and x["kim"] != "Evim dışı" for x in tus))


@app.route("/api/telefon/rapor")
@login_required
def api_telefon_rapor():
    out = []
    for r in RAPOR.liste():
        mad = []
        for m in r["maddeler"]:
            klip = _tolay_klip({"t": m["t"], "son": m["t"], "cid": m["cid"]})[0] if m.get("t") and m.get("cid") else None
            mad.append(dict(m, klip=klip))
        out.append(dict(r, maddeler=mad))
    return jsonify(raporlar=out)


@app.route("/api/telefon/kayit")
@login_required
def api_telefon_kayit():
    """Telefon linkinden (Funnel) kayit dosyasi: /kayit/<id>/<dosya> ile ayni, ama sabit yol (izinli liste tam yol ister)."""
    kid, dosya = request.args.get("id", ""), request.args.get("dosya", "")
    yol = KAYIT.yol(kid, dosya) if KAYIT is not None else None
    if not yol or _kayit_haric(KAYIT.adlar.get(kid, "")):
        return "Kayıt yok.", 404
    KAYIT.hvc1_duzelt(yol)
    return send_file(yol, mimetype="video/mp4", conditional=True, max_age=0)


_koy_kare, _koy_kare_kilit = {}, threading.Lock()   # kamera -> (kayit dosyasi, zaman, jpeg)


@app.route("/api/koy/kamera-kare")
@login_required
def api_koy_kamera_kare():
    """Koy ana ekraninda kapali duran kameranin son goruntusu (Mert 2026-12-25): surekli izlenen kameranin son karesi,
    yoksa son kayit parcasinin son karesi. Salon gibi kaydi olmayan kameralar verilmez."""
    kid = request.args.get("id", "")
    ad = KAYIT.adlar.get(kid, "") if KAYIT is not None else ""
    if not ad or _kayit_haric(ad):
        return "", 404
    sk = IZCI.surekli.get(kid)
    kare = sk.kareler[-1:] if sk else []
    if kare and time.time() - kare[0][0] < 600:
        t, jpg = kare[0]
    else:
        p = next((p for p in reversed(KAYIT.parcalar(kid, time.time() - 86400, time.time())) if p.get("dosya")), None)
        yol = KAYIT.yol(kid, p["dosya"]) if p else None
        if not yol:
            return "", 404
        with _koy_kare_kilit:   # ayni anda tek ffmpeg: laptop yorulmasin
            if _koy_kare.get(kid, ("",))[0] != p["dosya"]:
                try:
                    r = subprocess.run(["ffmpeg", "-v", "error", "-sseof", "-6", "-skip_frame", "nokey", "-i", yol, "-frames:v", "1", "-vf", "scale=640:-2",
                                        "-f", "image2", "-c:v", "mjpeg", "-q:v", "5", "pipe:1"], capture_output=True, timeout=20).stdout
                except (OSError, subprocess.SubprocessError):
                    r = b""
                _koy_kare[kid] = (p["dosya"], p["t"] + p["sure"], r)
            _, t, jpg = _koy_kare[kid]
    if not jpg:
        return "", 404
    return app.response_class(jpg, mimetype="image/jpeg", headers={"Cache-Control": "no-store", "X-Zaman": str(int(t))})


@app.route("/api/bebek/kare")
@login_required
def api_bebek_kare():
    """Besik alanini cizmek icin salon kamerasindan o anki tek kare (Mert: kayit yok, diske yazilmaz)."""
    if red := _salon_red():
        return red
    kam = next(((c, a) for c, a, s in _tanima_kameralar() if s), None)
    if not kam:
        return jsonify(error="Salon kamerası bulunamadı"), 404
    try:
        kare = IZCI.akis.al(0)[0] if IZCI.akis else None   # bebek izleme aciksa zaten acik yayindan hemen
        if kare is None and time.time() - IZCI.son_goruntu[0] < 60:
            kare = IZCI.son_goruntu[1]                     # ya da bebek izlemenin son baktigi kare
        if kare is None:
            from tanima import kare_al
            kare = kare_al(SL.stream_url(kam[0]), 1, sure=22, atla=3)[-1]
    except Exception as e:  # noqa: BLE001
        return jsonify(error=f"Görüntü alınamadı: {e}"), 502
    return app.response_class(kare, mimetype="image/jpeg", headers={"Cache-Control": "no-store"})


@app.route("/api/bebek/alan", methods=["POST"])
@login_required
def api_bebek_alan():
    b = request.get_json(silent=True) or {}
    alan = b.get("alan")
    if alan is not None:
        try:
            alan = [min(1.0, max(0.0, float(v))) for v in alan][:4]
            assert len(alan) == 4 and alan[2] > 0.02 and alan[3] > 0.02
        except Exception:  # noqa: BLE001
            return jsonify(error="alan geçersiz"), 400
    os.makedirs(DATA_DIR, exist_ok=True)
    _save_json(os.path.join(DATA_DIR, "bebek_alan.json"), {"alan": alan})
    IZCI.bebek.update(son_kare=None, sakin_bas=None, hareket=0)
    return jsonify(ok=True, alan=alan)


@app.route("/api/kamera-tanima")
@login_required
def api_kamera_tanima():
    d = IZCI.durum()
    d.update(tanima=ayar("kamera_tanima"), tanima_bildirim=ayar("kamera_bildirim"), garaj_kapi_bildirim=ayar("garaj_kapi_bildirim"), bebek_on=ayar("bebek_izleme"), kumes_isik=ayar("kumes_isik"), koyde_sus=ayar("koyde_sus"), koyde=mert_koyde(), koy_belli="koy" in (ARABA.d.get("yerler") or {}),
             garaj_kapi=ayar("garaj_kapi"), garaj=GKAPI.ozet(), kumes_isik_not=(_kisik["not"] or "") + (" · Hata: " + _kisik["hata"] if _kisik["hata"] else ""),
             alan=(_load_json(os.path.join(DATA_DIR, "bebek_alan.json")) or {}).get("alan"),
             kameralar=[{"id": c, "ad": a, "salon": s} for c, a, s in _tuya_kameralar()], xiaomi=_xiaomi_kameralar())
    return jsonify(d)


@app.route("/api/telefon/kamera")
@login_required
def api_telefon_kamera():
    """Telefon Kameralar sekmesi canli izleme (Mert 2026-12-18): Tuya HLS adresi (~10 dk gecerli)."""
    cid = request.args.get("id")
    if not any(c == cid for c, _, _ in _tuya_kameralar()):
        return jsonify(error="Kamera bulunamadı ya da çevrim dışı"), 404
    if _salon_kam_mi(cid) and (red := _salon_red()):
        return red
    try:
        return jsonify(url=SL.stream_url(cid))
    except Exception as e:  # noqa: BLE001
        return jsonify(error=f"{e}"[:200]), 502


@app.route("/api/kamera-tanima/dene", methods=["POST"])
@login_required
def api_kamera_tanima_dene():
    """Mert 2026-12-18: secilen kamerada tanimayi elle dene. 3 kare alinir, en cok sey bulunan kare ve kutular doner.
    Kayit yok: kare sadece cevapta gider, diske yazilmaz."""
    import base64
    from tanima import kare_al, ESIK, ADLAR
    cid = (request.get_json(silent=True) or {}).get("id")
    kam = next(((c, a) for c, a, _ in _tuya_kameralar() if c == cid), None)
    if not kam:
        return jsonify(error="Kamera bulunamadı ya da çevrim dışı"), 404
    if _salon_kam_mi(cid) and (red := _salon_red()):
        return red
    try:
        en_iyi = None
        for k in kare_al(SL.stream_url(cid), 3, sure=40):
            bulunan = TANIMA.tani(k)
            if en_iyi is None or len(bulunan) > len(en_iyi[1]):
                en_iyi = (k, bulunan)
    except Exception as e:  # noqa: BLE001
        return jsonify(error=f"{e}"[:200]), 502
    kare, bulunan = en_iyi
    for x in bulunan:
        x["ad"] = ADLAR.get(x["s"], x["s"].replace("_", " "))
        x["bildirim"] = x["s"] in ESIK and x["p"] >= ESIK[x["s"]]
    return jsonify(kamera=kam[1], kare=base64.b64encode(kare).decode(), bulunan=bulunan, kb=len(kare) // 1024)


TELEFON_AYARLAR = ("yuz_tanima", "ev_soguk", "banyo_isitici_zaman", "kettle_gece", "banyo_aksam", "kamera_bildirim", "bebek_izleme", "kumes_isik", "garaj_kapi_bildirim", "koyde_sus", "komut_kapi", "komut_bildirim")


@app.route("/api/telefon/ayar", methods=["GET", "POST"])
@login_required
def api_telefon_ayar():
    """Telefon sayfasindaki kaydirmali tuslar: sadece bu ayarlar degisebilir (internete acik adres de bunu kullanir)."""
    if request.method == "GET":
        return jsonify({k: ayar(k) for k in ("komut_kapi", "komut_bildirim")})
    body = request.get_json(silent=True) or {}
    key = body.get("key")
    if key not in TELEFON_AYARLAR:
        return jsonify(error="izin yok"), 403
    kayit = _load_json(_ayar_path()) or {}
    kayit[key] = bool(body.get("on"))
    if kayit[key] and key in ("kamera_bildirim", "garaj_kapi_bildirim"):   # izleme kapaliysa bildirim gelmez: onu da ac
        kayit["kamera_tanima"] = True
        if key == "garaj_kapi_bildirim":
            kayit["garaj_kapi"] = True
    os.makedirs(DATA_DIR, exist_ok=True)
    _save_json(_ayar_path(), kayit)
    return jsonify(ok=True, on=ayar(key))


@app.route("/api/kettle-gece")
@login_required
def api_kettle_gece():
    d = None
    try:
        d = kettle_priz()
    except Exception:  # noqa: BLE001
        pass
    dk = int((time.time() - _kettle["since"]) // 60) if _kettle["since"] else None
    m = None
    try:
        m = mutfak_sensor()
    except Exception:  # noqa: BLE001
        pass
    return jsonify(on=ayar("kettle_gece"), cihaz=(d or {}).get("name"), acik=(d or {}).get("on"),
                   online=(d or {}).get("online"), guc=(d or {}).get("power"), sayac_dk=dk, son=_kettle["son"],
                   mutfak=(m or {}).get("name"), mutfak_not=_kettle["mutfak"])


@app.route("/api/banyo")
@login_required
def api_banyo():
    d = None
    try:
        d = banyo_isitici()
    except Exception:  # noqa: BLE001
        pass
    return jsonify(on=ayar("banyo_isitici_zaman"), aksam=ayar("banyo_aksam"), sensor=(banyo_sensor() or {}).get("name"), hareket=_banyo.get("hareket", "") if BANYO_AKSAM <= (simdi_tr().hour, simdi_tr().minute) < BANYO_AKSAM_SON and not _banyo["aksam"] else "", cihaz=(d or {}).get("name"), acik=(d or {}).get("on"),
                   online=(d or {}).get("online"), guc=(d or {}).get("power"), son=_banyo["son"],
                   saat=f"{simdi_tr():%H:%M}", sunucu_saat=time.strftime("%H:%M"))


def _tv_tazele_loop():
    import datetime
    time.sleep(90)
    son_gun = None
    ilk = True
    while True:
        try:
            now = datetime.datetime.now()
            if ilk or (now.hour == TV_TAZELE_SAAT and son_gun != now.date()):
                son_gun = now.date() if not ilk else son_gun
                ilk = False
                tv_tazele()
        except Exception:  # noqa: BLE001
            pass
        time.sleep(300)


@app.route("/api/tv/tazele", methods=["POST"])
@login_required
def api_tv_tazele():
    cid = (request.get_json(silent=True) or {}).get("id")
    eski = next((c["url"] for c in _tv_list() if c.get("id") == cid), None)
    sonuc = tv_tazele(sadece=cid, zorla=False) if cid else tv_tazele()
    yeni = next((c["url"] for c in _tv_list() if c.get("id") == cid), None)
    return jsonify(sonuc=sonuc, degisti=bool(cid and yeni and yeni != eski))


@app.route("/api/tv/kanallar")
@login_required
def api_tv_channels():
    return jsonify(kanallar=_tv_list(), youtube=bool(_yt_key()))


def _yt_path():
    return os.path.join(DATA_DIR, "youtube.json")


def _yt_key():
    try:
        with open(_yt_path(), encoding="utf-8") as f:
            return (json.load(f).get("key") or "").strip()
    except Exception:  # noqa: BLE001
        return str(CONFIG.get("youtube_key", "")).strip()


_yt_cache = {}   # sorgu -> (zaman, sonuc); kota: arama basina 100 birim, gunde ~100 arama


def _yt_search(key, q, live=False):
    params = {"part": "snippet", "q": q, "type": "video", "maxResults": 24, "key": key,
              "regionCode": "TR", "relevanceLanguage": "tr", "videoEmbeddable": "true", "safeSearch": "none"}
    if live:
        params["eventType"] = "live"
    r = requests.get("https://www.googleapis.com/youtube/v3/search", params=params, timeout=10)
    j = r.json()
    if r.status_code != 200 or "error" in j:
        err = (j.get("error") or {})
        reason = ((err.get("errors") or [{}])[0]).get("reason", "")
        if reason in ("quotaExceeded", "dailyLimitExceeded"):
            raise RuntimeError("Bugünlük YouTube arama hakkı doldu (yarın sabah 10'da yenilenir). Link yapıştırarak izleyebilirsin.")
        if reason in ("keyInvalid", "badRequest") or "API key not valid" in str(err.get("message", "")):
            raise RuntimeError("YouTube anahtarı geçersiz. /youtube-anahtar sayfasından tekrar gir.")
        raise RuntimeError("YouTube: " + str(err.get("message") or r.status_code)[:160])
    import html as _h
    out = []
    for it in j.get("items", []):
        vid = (it.get("id") or {}).get("videoId")
        sn = it.get("snippet") or {}
        if not vid:
            continue
        th = sn.get("thumbnails") or {}
        out.append({"id": vid, "baslik": _h.unescape(sn.get("title", "")), "kanal": _h.unescape(sn.get("channelTitle", "")),
                    "resim": (th.get("medium") or th.get("high") or th.get("default") or {}).get("url", f"https://i.ytimg.com/vi/{vid}/mqdefault.jpg"),
                    "tarih": (sn.get("publishedAt") or "")[:10], "canli": sn.get("liveBroadcastContent") == "live"})
    return out


@app.route("/api/youtube/ara")
@login_required
def api_youtube_search():
    q = (request.args.get("q") or "").strip()[:120]
    live = request.args.get("canli") == "1"
    if not q:
        return jsonify(ok=False, error="Aranacak bir şey yaz")
    key = _yt_key()
    if not key:
        return jsonify(ok=False, setup=True, error="YouTube araması için önce anahtar girilmeli")
    ck = (q.lower(), live)
    hit = _yt_cache.get(ck)
    if hit and time.time() - hit[0] < 3600:
        return jsonify(ok=True, sonuc=hit[1], onbellek=True)
    try:
        res = _yt_search(key, q, live)
    except Exception as ex:  # noqa: BLE001
        return jsonify(ok=False, error=str(ex))
    if len(_yt_cache) > 200:
        _yt_cache.clear()
    _yt_cache[ck] = (time.time(), res)
    return jsonify(ok=True, sonuc=res)


# --- Trafik (Mert 2026-12-14, sadece Burgaz ekrani): Luleburgaz -> IST, SAW, Merter; km + trafikli sure ----------
# Canli trafik: TomTom Routing API (ucretsiz anahtar, kart istemez, gunde 2500 istek). Anahtar yoksa OSRM (km + normal sure).
TRAFIK_BASLANGIC = (41.4033, 27.3566)   # Luleburgaz merkez
TRAFIK_HEDEFLER = [("ist", "İstanbul Havalimanı", (41.2620, 28.7420)),
                   ("saw", "Sabiha Gökçen Havalimanı", (40.9046, 29.3091)),
                   ("merter", "Merter", (41.0076, 28.8920))]
_trafik = {"time": 0, "data": None}


def _tt_path():
    return os.path.join(DATA_DIR, "tomtom.json")


def _tt_key():
    return (_load_json(_tt_path()) or {}).get("key") or ""


def _route_tomtom(key, a, b):
    import requests
    r = requests.get(f"https://api.tomtom.com/routing/1/calculateRoute/{a[0]},{a[1]}:{b[0]},{b[1]}/json",
                     params={"key": key, "traffic": "true", "travelMode": "car", "computeTravelTimeFor": "all",
                             "routeType": "fastest"}, timeout=15)
    if r.status_code in (401, 403):
        raise RuntimeError("TomTom anahtarı geçersiz (/trafik-anahtar)")
    j = r.json()
    sm = j["routes"][0]["summary"]
    t = sm["travelTimeInSeconds"]
    normal = sm.get("noTrafficTravelTimeInSeconds") or sm.get("historicTrafficTravelTimeInSeconds") or t - sm.get("trafficDelayInSeconds", 0)
    return {"km": round(sm["lengthInMeters"] / 1000), "sure": round(t / 60), "normal": round(normal / 60),
            "gecikme": round(sm.get("trafficDelayInSeconds", 0) / 60), "canli": True}


def _route_osrm(a, b):
    import requests
    j = requests.get(f"https://router.project-osrm.org/route/v1/driving/{a[1]},{a[0]};{b[1]},{b[0]}",
                     params={"overview": "false"}, headers=_UA, timeout=15).json()
    rt = j["routes"][0]
    return {"km": round(rt["distance"] / 1000), "sure": round(rt["duration"] / 60), "normal": round(rt["duration"] / 60),
            "gecikme": 0, "canli": False}


def trafik_data(force=False):
    if not force and _trafik["data"] and time.time() - _trafik["time"] < 600:
        return _trafik["data"]
    key, out = _tt_key(), []
    for kid, ad, yer in TRAFIK_HEDEFLER:
        x = {"id": kid, "ad": ad}
        try:
            x.update(_route_tomtom(key, TRAFIK_BASLANGIC, yer) if key else _route_osrm(TRAFIK_BASLANGIC, yer))
        except Exception as e:  # noqa: BLE001
            try:
                x.update(_route_osrm(TRAFIK_BASLANGIC, yer), hata=str(e)[:120])
            except Exception as e2:  # noqa: BLE001
                x["hata"] = str(e2)[:120]
        out.append(x)
    data = {"hedefler": out, "anahtar": bool(key), "zaman": int(time.time())}
    if any("sure" in x for x in out):
        _trafik.update(data=data, time=time.time())
    else:
        _trafik["time"] = time.time() - 480   # 2 dk sonra tekrar dene
    return data


@app.route("/api/trafik")
@login_required
def api_trafik():
    return jsonify(trafik_data(force=bool(request.args.get("yenile"))))


@app.route("/trafik-anahtar", methods=["GET", "POST"])
@login_required
def page_tomtom_key():
    """TomTom anahtari: sadece burada, yerel olarak girilir (sohbete yazilmaz)."""
    import html
    e = html.escape
    msg = ""
    if request.method == "POST":
        if request.form.get("sil"):
            try:
                os.remove(_tt_path())
            except OSError:
                pass
            msg = "Anahtar silindi."
        else:
            key = re.sub(r"\s+", "", request.form.get("key", ""))
            if not key:
                msg = "Kutu boş. Anahtarı yapıştır."
            else:
                try:
                    t = _route_tomtom(key, TRAFIK_BASLANGIC, TRAFIK_HEDEFLER[0][2])
                    os.makedirs(DATA_DIR, exist_ok=True)
                    _save_json(_tt_path(), {"key": key, "kaydedildi": time.strftime("%Y-%m-%d %H:%M")})
                    _trafik["data"] = None
                    msg = f"Kaydedildi ✓ Deneme: İstanbul Havalimanı {t['km']} km, şu an {t['sure']} dk."
                except Exception as ex:  # noqa: BLE001
                    msg = "Kaydedilmedi: " + e(str(ex))
    have = _tt_key()
    shown = (have[:4] + "…" + have[-4:]) if have else ""
    st = "font-size:17px;padding:10px 14px;border-radius:10px;border:0"
    return ("<meta name=viewport content='width=device-width'><body style='font-family:sans-serif;background:#1c2129;color:#eee;padding:16px;max-width:760px'>"
            "<h2>Trafik anahtarı (TomTom)</h2>"
            + (f"<p style='background:#2a3340;padding:12px;border-radius:10px'>{msg}</p>" if msg else "")
            + (f"<p>Şu an kayıtlı anahtar: <b>{e(shown)}</b></p>" if have else "<p>Henüz anahtar yok. Anahtar olmadan sadece km ve normal süre görünür, canlı trafik görünmez.</p>")
            + "<form method=post><input name=key autocomplete=off placeholder='TomTom API anahtarını buraya yapıştır' "
              f"style='width:100%;font-size:17px;padding:10px;border-radius:10px;border:0;margin-bottom:10px'><button style='{st};background:#ffb648'>Dene ve kaydet</button>"
            + (f" <button name=sil value=1 style='{st};background:#555;color:#fff'>Anahtarı sil</button>" if have else "")
            + "</form><h3>Anahtar nasıl alınır? (ücretsiz, 3 dakika, kart istemez)</h3><ol style='line-height:1.7'>"
              "<li>Telefon ya da bilgisayarda <b>developer.tomtom.com</b> adresine gir, sağ üstten <b>Register</b> ile e-postanla üye ol.</li>"
              "<li>E-postana gelen onay bağlantısına tıkla, giriş yap.</li>"
              "<li><b>Dashboard</b> → <b>Keys</b> bölümünde hazır gelen anahtarı (My first API key) kopyala.</li>"
              "<li>Bu sayfadaki kutuya yapıştır, <b>Dene ve kaydet</b>.</li></ol>"
              "<p style='color:#aaa'>Günde 2.500 istek ücretsiz. Evim trafiği 10 dakikada bir, 3 rota için soruyor (günde en fazla ~430). "
              "Anahtarı kimseye (sohbete de) yazma; sadece bu sayfaya yapıştır.</p>"
              "<p><a href='/burgaz' style='color:#9cf'>← Burgaz ekranına dön</a></p></body>")


@app.route("/youtube-anahtar", methods=["GET", "POST"])
@login_required
def page_youtube_key():
    """YouTube Data API anahtari: sadece burada, yerel olarak girilir (sohbete yazilmaz)."""
    import html
    e = html.escape
    msg = ""
    if request.method == "POST":
        if request.form.get("sil"):
            try:
                os.remove(_yt_path())
            except OSError:
                pass
            msg = "Anahtar silindi."
        else:
            key = re.sub(r"\s+", "", request.form.get("key", ""))
            if not key:
                msg = "Kutu boş. Anahtarı yapıştır."
            else:
                try:
                    test = _yt_search(key, "TRT 1")
                    os.makedirs(DATA_DIR, exist_ok=True)
                    with open(_yt_path(), "w", encoding="utf-8") as f:
                        json.dump({"key": key, "kaydedildi": time.strftime("%Y-%m-%d %H:%M")}, f)
                    _yt_cache.clear()
                    msg = f"Kaydedildi ✓ Deneme araması {len(test)} video buldu. Burgaz ekranında TV → YouTube'dan arayabilirsin."
                except Exception as ex:  # noqa: BLE001
                    msg = "Kaydedilmedi: " + e(str(ex))
    have = _yt_key()
    shown = (have[:6] + "…" + have[-4:]) if have else ""
    st = "font-size:17px;padding:10px 14px;border-radius:10px;border:0"
    return ("<meta name=viewport content='width=device-width'><body style='font-family:sans-serif;background:#1c2129;color:#eee;padding:16px;max-width:760px'>"
            "<h2>YouTube arama anahtarı</h2>"
            + (f"<p style='background:#2a3340;padding:12px;border-radius:10px'>{msg}</p>" if msg else "")
            + (f"<p>Şu an kayıtlı anahtar: <b>{e(shown)}</b></p>" if have else "<p>Henüz anahtar yok.</p>")
            + "<form method=post><input name=key autocomplete=off placeholder='AIza... ile başlayan anahtarı buraya yapıştır' "
              f"style='width:100%;font-size:17px;padding:10px;border-radius:10px;border:0;margin-bottom:10px'><button style='{st};background:#ffb648'>Dene ve kaydet</button>"
            + (f" <button name=sil value=1 style='{st};background:#555;color:#fff'>Anahtarı sil</button>" if have else "")
            + "</form><h3>Anahtar nasıl alınır? (ücretsiz, 5 dakika)</h3><ol style='line-height:1.7'>"
              "<li>Bilgisayar ya da telefonda <b>console.cloud.google.com</b> adresine Google hesabınla gir.</li>"
              "<li>Üstte <b>Proje seç → Yeni proje</b>. Adı: <i>Evim</i>. <b>Oluştur</b>.</li>"
              "<li>Üstteki arama kutusuna <b>YouTube Data API v3</b> yaz, çıkana tıkla, <b>Etkinleştir</b>.</li>"
              "<li>Soldan <b>Kimlik bilgileri</b> (Credentials) → <b>Kimlik bilgisi oluştur → API anahtarı</b>.</li>"
              "<li>Çıkan <b>AIza…</b> ile başlayan anahtarı kopyala, bu sayfadaki kutuya yapıştır, <b>Dene ve kaydet</b>.</li>"
              "<li>İstersen anahtarı düzenleyip <b>API kısıtlamaları → YouTube Data API v3</b> seç (daha güvenli).</li></ol>"
              "<p style='color:#aaa'>Ücret istemez, kart gerekmez. Günde yaklaşık 100 arama hakkı verir. Aynı arama 1 saat hatırlanır, hak harcamaz. "
              "Anahtarı kimseye (sohbete de) yazma; sadece bu sayfaya yapıştır.</p>"
              "<p><a href='/burgaz' style='color:#9cf'>← Burgaz ekranına dön</a></p></body>")



# Kanal yayinlari dogrudan acilmazsa (CORS / Referer kontrolu) Evim uzerinden gecer.
# Sadece kanal listesindeki ve onlarin listelerinden cikan adreslere izin verilir (acik proxy olmasin).
_tv_hosts = set()
_TV_UA = "Mozilla/5.0 (Linux; Android 10) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36"


def _tv_allowed(u):
    from urllib.parse import urlparse
    h = urlparse(u).hostname or ""
    if not _tv_hosts:
        for c in _tv_list():
            _tv_hosts.add(urlparse(c.get("url", "")).hostname or "")
    return h in _tv_hosts


def _tv_headers(site):
    from urllib.parse import urlparse
    h = {"User-Agent": _TV_UA, "Accept": "*/*"}
    if site:
        pu = urlparse(site)
        h["Referer"] = f"{pu.scheme}://{pu.netloc}/"
        h["Origin"] = f"{pu.scheme}://{pu.netloc}"
    return h


def _tv_rewrite(text, base, site):
    from urllib.parse import urljoin, urlparse, quote
    def prox(u):
        a = urljoin(base, u)
        _tv_hosts.add(urlparse(a).hostname or "")
        return "/api/tv/p?u=" + quote(a, safe="") + ("&s=" + quote(site, safe="") if site else "")
    out = []
    for line in text.splitlines():
        s = line.strip()
        if s and not s.startswith("#"):
            out.append(prox(s))
        elif 'URI="' in s:
            out.append(re.sub(r'URI="([^"]+)"', lambda m: 'URI="' + prox(m.group(1)) + '"', line))
        else:
            out.append(line)
    return "\n".join(out) + "\n"


@app.route("/api/tv/p")
@login_required
def api_tv_proxy():
    from flask import Response
    u = request.args.get("u", "")
    site = request.args.get("s", "")
    if not u.startswith(("http://", "https://")) or not _tv_allowed(u):
        return "izin yok", 403
    try:
        r = requests.get(u, headers=_tv_headers(site), timeout=15, stream=True)
    except Exception as ex:  # noqa: BLE001
        return f"baglanamadi: {ex}", 502
    ct = r.headers.get("Content-Type", "")
    if ".m3u8" in u.split("?")[0] or "mpegurl" in ct.lower():
        body = _tv_rewrite(r.text, r.url, site)
        return Response(body, status=r.status_code, content_type="application/vnd.apple.mpegurl",
                        headers={"Cache-Control": "no-cache"})
    return Response(r.iter_content(64 * 1024), status=r.status_code, content_type=ct or "video/mp2t")


@app.route("/tv-test")
@login_required
def page_tv_test():
    """Her kanal icin: dogrudan ve kanal sitesi adiyla yayin adresi cevap veriyor mu?"""
    import html
    from urllib.parse import urljoin
    e = html.escape
    rows = []
    for c in _tv_list():
        res = []
        for label, hdr in (("düz", {"User-Agent": _TV_UA, "Origin": "http://192.168.1.163:5000", "Referer": "http://192.168.1.163:5000/"}),
                           ("site adıyla", _tv_headers(c.get("site")))):
            try:
                r = requests.get(c["url"], headers=hdr, timeout=8)
                txt = r.text[:4000] if r.status_code == 200 else ""
                ok = r.status_code == 200 and "#EXTM3U" in txt
                extra = ""
                if ok:   # ilk alt listeye de bak
                    sub = next((l.strip() for l in txt.splitlines() if l.strip() and not l.startswith("#")), "")
                    if sub:
                        try:
                            r2 = requests.get(urljoin(r.url, sub), headers=hdr, timeout=8)
                            extra = f" · alt liste {r2.status_code}"
                        except Exception as ex2:  # noqa: BLE001
                            extra = f" · alt liste hata {e(str(ex2)[:60])}"
                cors = r.headers.get("Access-Control-Allow-Origin", "-")
                res.append(f"<b style='color:{'#7e7' if ok else '#f77'}'>{label}: {r.status_code}</b> CORS={e(cors)}{extra}")
            except Exception as ex:  # noqa: BLE001
                res.append(f"<b style='color:#f77'>{label}: hata</b> {e(str(ex)[:80])}")
        rows.append(f"<tr><td style='padding:6px 10px'><b>{e(c['ad'])}</b></td><td>{'<br>'.join(res)}</td></tr>")
    return ("<meta name=viewport content='width=device-width'><body style='font-family:sans-serif;background:#1c2129;color:#eee;padding:14px'>"
            "<h2>TV kanal testi</h2><p style='color:#aaa'>Evim sunucusunun kanallara ulaşıp ulaşamadığı. Yeşil = cevap veriyor.</p>"
            + (f"<p style='color:#aaa'>Son adres tazeleme: {time.strftime('%d.%m %H:%M', time.localtime(_tv_taz['son']))} · "
               + e(", ".join(f"{k}: {v}" for k, v in _tv_taz['sonuc'].items())) + "</p>" if _tv_taz["son"] else "") +
            "<p><button onclick=\"this.disabled=true;this.textContent='Tazeleniyor… (1-2 dk)';fetch('/api/tv/tazele',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'}).then(()=>location.reload())\">Adresleri şimdi tazele</button></p>"
            f"<table style='border-collapse:collapse;font-size:14px'>{''.join(rows)}</table>"
            "<p><a href='/burgaz' style='color:#9cf'>← Burgaz ekranına dön</a></p></body>")



# --- Internete acik telefon adresi (Mert 2026-12-17, Tailscale Funnel) ------------------------------
# Funnel 127.0.0.1:5001'e yonlenir. Bu port SADECE telefon sayfasini, giris (PIN) sayfasini ve o sayfanin
# iki tusunun API'sini verir; garaj, kapi, kamera, isiklar ve diger her sey 404. Ana port (5000) degismez.
DISARI_PORT = int(CONFIG.get("disari_port", 5001))
DISARI_IZINLI = ("/telefon", "/api/telefon/yuz", "/ev3d", "/ev3d/dosya", "/api/telefon/ev3d", "/api/ev3d/paket", "/api/ev3dk/paket", "/api/telefon/kombi", "/static/three-r128.min.js", "/static/three-orbit.js", "/static/ev3d.js", "/baslatici", "/isi-pompasi", "/api/telefon/isi-pompasi", "/kart-yukle", "/kart-yukle/dosya", "/api/telefon/isi-kod", "/api/kart-yukle/kod", "/static/esptool-js.js", "/api/isi-pompasi", "/api/isi-pompasi/program", "/api/rapor/isi", "/api/telefon/araba", "/api/telefon/araba-yol", "/static/arabam.js", "/api/telefon/konum", "/static/konum.js", "/static/sunucu.js", "/static/leaflet.js", "/static/leaflet.css", "/api/telefon/kayit-hepsi", "/api/rapor/salon-hiz", "/api/telefon/ajanlar", "/static/cihazlar.js", "/static/ajanlar.js", "/static/ajan-ofis.jpg", "/static/ajan-ofis-gunduz.jpg", "/static/ajan-mudur.jpg", "/static/ajan-bahce.jpg", "/api/rapor/mudur", "/api/rapor/konum-tani", "/api/rapor/ilac", "/api/rapor/bahce", "/api/rapor/ajan-yaz", "/api/rapor/sulama-sure", "/api/telefon/su-bekci", "/api/telefon/cihazlar", "/static/salon-pin.js", "/api/telefon/salon-pin", "/api/rapor/salon-pin", "/api/telefon/guzergah", "/api/koy-telefon/nabiz", "/api/telefon/koy-telefon", "/api/telefon/hidrofor-kuyu", "/api/telefon/koy-elektrik", "/api/telefon/burgaz-enerji", "/api/enerji-ajanda", "/api/enerji-gun", "/api/enerji-yil", "/static/ajanda.js", "/static/ajanda.css", "/static/koy3d.js", "/static/ev-gorsel.js", "/static/guzergah.js", "/koy3d/resim", "/burgaz3d/resim", "/api/anne/koy3d", "/api/anne/koy-kapi/garaj", "/api/anne/koy-kapi/tekli", "/api/anne/isiklar", "/api/anne/koy-hepsi-kapat", "/api/rapor/suluk", "/api/rapor/yedek-not", "/api/telefon/suluk", "/api/telefon/suluk-foto", "/api/koy3d/paket", "/api/burgaz3d/paket", "/api/widget/derece", "/api/widget/su", "/api/telefon/ev-soguk", "/api/telefon/fonlar", "/giris", "/api/surum", "/api/kamera-tanima", "/api/kamera-tanima/dene", "/api/telefon/kamera", "/g2r/api/stream.m3u8", "/g2r/api/frame.jpeg", "/g2r/api/hls/playlist.m3u8", "/g2r/api/hls/init.mp4", "/g2r/api/hls/segment.m4s", "/api/telefon/sulama", "/api/telefon/sulama-komut", "/api/telefon/sulama-program", "/api/telefon/sulama-engel", "/api/telefon/sulama-engel-kare", "/api/telefon/ampul-renk", "/api/telefon/tv", "/api/bebek/kare", "/api/bebek/alan", "/api/banyo", "/api/kettle-gece", "/api/telefon/ayar", "/api/telefon/dis-kapi", "/api/telefon/kettle", "/api/telefon/banyo", "/api/telefon/fatura", "/api/telefon/burgaz-isik", "/api/telefon/koy-akim", "/api/telefon/ev-durum", "/api/telefon/sunucu", "/api/telefon/klima/koy/heat", "/api/telefon/klima/koy/cool",
                 "/api/telefon/klima/koy/off", "/api/telefon/kamera-olaylar", "/api/telefon/garaj-kayit", "/api/telefon/guvercin-klip", "/api/telefon/kayit", "/api/telefon/rapor", "/api/rapor/paket", "/api/rapor/tanima-duzelt", "/api/rapor/yaz", "/api/rapor/nobet", "/api/rapor/kumes-kareler", "/api/rapor/koy-bos", "/api/rapor/araba-ogret", "/api/rapor/araba-tani", "/api/rapor/gaz", "/api/rapor/koy-fatura", "/api/telefon/klima/ev/on", "/api/telefon/klima/ev/off", "/api/guncelle", "/api/push", "/telefon-sw.js",
                 "/static/telefon.json", "/static/icon-192.png", "/static/icon-512.png", "/favicon.ico")


# Annemlerin linki (Mert 2026-12-17): ayri port, sadece /anne sayfasi (Funnel https 8443 -> 127.0.0.1:5002)
ANNE_PORT = int(CONFIG.get("anne_port", 5002))
ANNE_IZINLI = ("/anne", "/static/ev-gorsel.js", "/api/anne/koy3d", "/koy3d/resim", "/static/koy3d.js", "/giris", "/api/surum", "/api/telefon/dis-kapi", "/api/anne/isiklar", "/api/anne/koy-kapi/garaj", "/api/anne/koy-kapi/tekli", "/api/anne/koy-hepsi-kapat", "/api/anne/koy-klima/cool", "/api/anne/koy-klima/heat", "/api/anne/koy-klima/off", "/api/anne/push", "/telefon-sw.js", "/static/anne.json", "/static/icon-192.png", "/static/icon-512.png", "/favicon.ico")


def _disari_app(environ, start_response, izinli=None, ana="/telefon"):
    path = environ.get("PATH_INFO", "") or "/"
    if path == "/":
        start_response("302 Found", [("Location", ana), ("Content-Length", "0")])
        return [b""]
    if path not in (izinli or DISARI_IZINLI):
        body = "Bulunamadı".encode()
        start_response("404 Not Found", [("Content-Type", "text/plain; charset=utf-8"), ("Content-Length", str(len(body)))])
        return [body]
    environ["HTTP_TAILSCALE_FUNNEL_REQUEST"] = environ.get("HTTP_TAILSCALE_FUNNEL_REQUEST") or "?1"   # yerel sayilmasin
    return app.wsgi_app(environ, start_response)


# Notlar (Mert 2026-12-19: "ayri link yapalim", Evim'le baglantili gorunmesin): ayri port, sadece /notlar
# (Funnel https 10000 -> 127.0.0.1:5003)
NOT_PORT = int(CONFIG.get("not_port", 5003))
NOT_IZINLI = ("/notlar", "/giris", "/api/notlar", "/api/hatirlatma", "/api/odeme", "/api/aile", "/static/notlar.json", "/static/not-192.png", "/static/not-512.png",
              # Mert 2026-12-19: Dosyalarim da ayni linkte (Funnel kapilari dolu)
              "/dosyalar", "/dosyalar/paylas", "/api/dosyalar", "/api/dosyalar/yukle", "/api/dosyalar/indir", "/api/dosyalar/zip",
              "/api/dosyalar/kucuk", "/api/dosyalar/islem", "/api/dosyalar/kilit", "/api/dosyalar/sira", "/api/dosyalar/laptop", "/api/dosyalar/oto", "/api/dosyalar/oto/yukle", "/api/dosyalar/oto/var", "/api/dosyalar/dav", "/static/dosyalar.json", "/static/dosya-192.png", "/static/dosya-512.png")


def _not_app(environ, start_response):
    yol = re.sub("/+", "/", environ.get("PATH_INFO") or "")
    if yol.split("/")[1:2] == ["dav"]:      # FolderSync: kendi sifresi var (dav_istek)
        environ["PATH_INFO"] = yol
        environ["HTTP_TAILSCALE_FUNNEL_REQUEST"] = environ.get("HTTP_TAILSCALE_FUNNEL_REQUEST") or "?1"
        return app.wsgi_app(environ, start_response)
    return _disari_app(environ, start_response, NOT_IZINLI, "/notlar")


def _anne_app(environ, start_response):
    return _disari_app(environ, start_response, ANNE_IZINLI, "/anne")


def _disari_baslat(port=None, wsgi=None):
    if DEMO and not os.environ.get("EVIM_DISARI_TEST"):
        return
    from werkzeug.serving import make_server
    for _ in range(30):
        try:
            make_server("127.0.0.1", port or DISARI_PORT, wsgi or _disari_app, threaded=True).serve_forever()
            return
        except OSError:
            time.sleep(2)


if __name__ == "__main__":
    port = int(CONFIG.get("port", 5000))
    if os.environ.get("EVIM_RESTART"):
        # Guncellemeden sonra: eski surum portu birakana kadar bekle
        for _ in range(40):
            with socket.socket() as probe:
                if probe.connect_ex(("127.0.0.1", port)) != 0:
                    break
            time.sleep(0.5)
    threading.Thread(target=_energy_poller, daemon=True).start()
    threading.Thread(target=_net_loop, daemon=True).start()
    threading.Thread(target=_lan_loop, daemon=True).start()
    threading.Thread(target=_modem_loop, daemon=True).start()
    threading.Thread(target=_sunucu_loop, daemon=True).start()
    threading.Thread(target=_tv_tazele_loop, daemon=True).start()
    threading.Thread(target=_banyo_loop, daemon=True).start()
    threading.Thread(target=_sula_loop, daemon=True).start()
    threading.Thread(target=_garaj_isik_loop, daemon=True).start()
    if not DEMO:
        threading.Thread(target=NOBETCI.dongu, args=(lambda: ayar("nobetci"),), daemon=True).start()
        IZCI.baslat()
        threading.Thread(target=_kumes_isik_loop, daemon=True).start()
        threading.Thread(target=_garaj_araba_loop, daemon=True).start()
        threading.Thread(target=_guvercin_klip_loop, daemon=True).start()
        threading.Thread(target=_yuz_loop, daemon=True).start()
        threading.Thread(target=_yarim_loop, daemon=True).start()
        threading.Thread(target=KOY_TELEFON.dongu, daemon=True).start()
        threading.Thread(target=IPHONE_AYLA.dongu, args=(DATA_DIR, lambda: ayar("burcin_duzen")), daemon=True).start()
        threading.Thread(target=_suluk_acilis, daemon=True).start()
        threading.Thread(target=_su_loop, daemon=True).start()
        threading.Thread(target=_araba_loop, daemon=True).start()
        threading.Thread(target=ISI.dongu, daemon=True).start()
        threading.Thread(target=RAPOR.kare_dongusu, args=(_tanima_kameralar, _kare_adres), daemon=True).start()
    if not DEMO:
        threading.Thread(target=YEDEK.dongu, args=(HERE, simdi_tr, lambda p: _kilit_icinde(os.path.realpath(p))), daemon=True).start()
    threading.Thread(target=_disari_baslat, daemon=True).start()
    threading.Thread(target=_disari_baslat, args=(ANNE_PORT, _anne_app), daemon=True).start()
    threading.Thread(target=_disari_baslat, args=(NOT_PORT, _not_app), daemon=True).start()
    if KAYIT is not None:
        KAYIT.baslat()
        threading.Thread(target=_kanarya_kayit_sil, daemon=True).start()
    if not DEMO and CONFIG.get("auto_update", True):
        threading.Thread(target=_auto_updater, daemon=True).start()
    print("\n=== Akıllı Ev paneli çalışıyor ===")
    print("Mod:", "DEMO (gerçek cihaz yok)" if DEMO else "Tuya Cloud")
    print(f"Telefondan aç:  http://{local_ip()}:{port}\n")
    for attempt in range(30):
        try:
            app.run(host="0.0.0.0", port=port)
            break
        except OSError as e:   # port hala doluysa biraz bekle, tekrar dene
            print("Port dolu, tekrar deneniyor:", e)
            time.sleep(2)
