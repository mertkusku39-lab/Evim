"""Akilli Ev paneli: Tuya cihazlarini telefondan kontrol et.

Calistirma:  python app.py
Sonra telefondan (ayni WiFi'da):  http://<bilgisayarin-IP-adresi>:5000
"""
import json
import os
import socket
import subprocess
import sys
import threading
import time
from functools import wraps

from flask import Flask, jsonify, redirect, render_template, request, session, url_for

from tuya_cloud import TuyaCloud, TuyaError

HERE = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(HERE, "config.json")

app = Flask(__name__)

# --- ayarlar ---------------------------------------------------------------
CONFIG, DEMO, PIN, cloud = {}, True, "", None


def load_config():
    """config.json'u oku. Yoksa demo modunda calis."""
    global CONFIG, DEMO, PIN, cloud
    CONFIG = {}
    if os.path.exists(CONFIG_PATH):
        with open(CONFIG_PATH, encoding="utf-8") as f:
            CONFIG = json.load(f)
    DEMO = not CONFIG.get("access_id") or CONFIG.get("demo", False)
    PIN = str(CONFIG.get("pin", "")).strip()
    app.secret_key = CONFIG.get("secret_key") or app.secret_key or os.urandom(24)
    cloud = None if DEMO else TuyaCloud(CONFIG["access_id"], CONFIG["access_secret"], CONFIG.get("region", "eu"))


app.config["PERMANENT_SESSION_LIFETIME"] = 60 * 60 * 24 * 365  # telefon 1 yil hatirlasin
load_config()

# Aç/kapa icin denenecek kodlar (Tuya cihaz turune gore degisir)
SWITCH_CODES = ["switch_led", "switch", "switch_1", "switch_2", "switch_3", "switch_4", "power"]
BRIGHT_CODES = {"bright_value_v2": (10, 1000), "bright_value": (25, 255)}
CATEGORY_NAMES = {
    "dj": "Lamba", "dd": "Şerit LED", "xdd": "Tavan lambası", "fwd": "Ortam ışığı",
    "cz": "Priz", "pc": "Çoklu priz", "kg": "Anahtar", "tdq": "Anahtar",
    "cl": "Perde", "kt": "Klima", "fs": "Vantilatör", "qn": "Isıtıcı",
    "wsdcg": "Sıcaklık/nem", "mcs": "Kapı sensörü", "pir": "Hareket sensörü",
    "sp": "Kamera", "ywbj": "Duman dedektörü", "rqbj": "Gaz dedektörü",
}

# --- demo verisi -----------------------------------------------------------
DEMO_DEVICES = [
    {"id": "d1", "name": "Salon Lambası", "category": "dj", "online": True,
     "status": [{"code": "switch_led", "value": True}, {"code": "bright_value_v2", "value": 700}]},
    {"id": "d2", "name": "Yatak Odası Lambası", "category": "dj", "online": True,
     "status": [{"code": "switch_led", "value": False}, {"code": "bright_value_v2", "value": 300}]},
    {"id": "d3", "name": "Kahve Makinesi Prizi", "category": "cz", "online": True,
     "status": [{"code": "switch_1", "value": False}]},
    {"id": "d4", "name": "Mutfak Şerit LED", "category": "dd", "online": True,
     "status": [{"code": "switch_led", "value": True}, {"code": "bright_value", "value": 200}]},
    {"id": "d7", "name": "WC Anahtarı", "category": "kg", "online": True,
     "status": [{"code": "switch_1", "value": True}, {"code": "switch_2", "value": False}]},
    {"id": "d5", "name": "Balkon Prizi", "category": "cz", "online": False,
     "status": [{"code": "switch_1", "value": False}]},
    {"id": "d6", "name": "Salon Sıcaklık", "category": "wsdcg", "online": True,
     "status": [{"code": "va_temperature", "value": 228}, {"code": "va_humidity", "value": 46}]},
]


def simplify(dev):
    """Tuya'nin ham cihaz verisini panelin anlayacagi hale getir."""
    st = {s["code"]: s["value"] for s in dev.get("status", [])}
    out = {
        "id": dev["id"],
        "name": dev.get("name", "Cihaz"),
        "type": CATEGORY_NAMES.get(dev.get("category"), "Cihaz"),
        "category": dev.get("category", ""),
        "online": dev.get("online", False),
        "switch_code": next((c for c in SWITCH_CODES if isinstance(st.get(c), bool)), None),
        "bright_code": None,
        "info": [],
    }
    if out["switch_code"]:
        out["on"] = st[out["switch_code"]]
    # Cok tuslu anahtar/priz: switch_1, switch_2 ... hepsini ayri goster
    gangs = [c for c in ("switch_1", "switch_2", "switch_3", "switch_4", "switch_5", "switch_6")
             if isinstance(st.get(c), bool)]
    if len(gangs) > 1:
        out["gangs"] = [{"code": c, "label": f"Tuş {i + 1}", "on": st[c]} for i, c in enumerate(gangs)]
        out["on"] = any(g["on"] for g in out["gangs"])
    for code, (lo, hi) in BRIGHT_CODES.items():
        if code in st:
            out["bright_code"], out["bright_min"], out["bright_max"] = code, lo, hi
            out["bright"] = st[code]
            break
    if "va_temperature" in st:
        out["info"].append(f"{st['va_temperature'] / 10:.1f} °C")
    if "va_humidity" in st:
        out["info"].append(f"%{st['va_humidity']} nem")
    if "battery_percentage" in st:
        out["info"].append(f"Pil %{st['battery_percentage']}")
    return out


def get_devices():
    raw = DEMO_DEVICES if DEMO else cloud.list_devices()
    devs = [simplify(d) for d in raw]
    devs.sort(key=lambda d: (not d["online"], d["name"].lower()))
    return devs


def send_command(device_id, code, value):
    if DEMO:
        for d in DEMO_DEVICES:
            if d["id"] == device_id:
                for s in d["status"]:
                    if s["code"] == code:
                        s["value"] = value
        return
    cloud.send(device_id, code, value)


# --- giris (PIN) -----------------------------------------------------------
def login_required(fn):
    @wraps(fn)
    def wrapper(*a, **kw):
        if PIN and not session.get("ok"):
            if request.path.startswith("/api/"):
                return jsonify(error="Giriş gerekli"), 401
            return redirect(url_for("login"))
        return fn(*a, **kw)
    return wrapper


@app.route("/giris", methods=["GET", "POST"])
def login():
    error = None
    if request.method == "POST":
        if request.form.get("pin", "") == PIN:
            session.permanent = True
            session["ok"] = True
            return redirect(url_for("index"))
        error = "PIN yanlış"
    return render_template("login.html", error=error)


# --- ilk kurulum (sadece bu cihazin kendisinden) ------------------------------
def is_local():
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
                session["ok"] = True
                session.permanent = True
                return render_template("setup.html", done=True, count=count)
    return render_template("setup.html", error=error, form=request.form)


# --- sayfalar ve API ---------------------------------------------------------
@app.route("/")
@login_required
def index():
    return render_template("index.html", demo=DEMO, local=is_local())


@app.route("/api/devices")
@login_required
def api_devices():
    try:
        return jsonify(devices=get_devices())
    except (TuyaError, Exception) as e:  # noqa: BLE001
        return jsonify(error=f"Cihazlar alınamadı: {e}"), 502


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


def current_version():
    r = git("log", "-1", "--format=%h · %cd", "--date=format:%d.%m.%Y %H:%M")
    return r.stdout.strip() if r.returncode == 0 else "bilinmiyor"


def restart_soon():
    def _go():
        time.sleep(1.5)
        env = dict(os.environ, EVIM_RESTART="1")
        subprocess.Popen([sys.executable, os.path.join(HERE, "app.py")], cwd=HERE, env=env,
                         start_new_session=True)
        os._exit(0)
    threading.Thread(target=_go, daemon=True).start()


@app.route("/api/surum")
@login_required
def api_version():
    return jsonify(version=current_version())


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
    if before == after:
        return jsonify(updated=False, version=current_version())
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "-r", os.path.join(HERE, "requirements.txt")],
                   capture_output=True, timeout=600)
    restart_soon()
    return jsonify(updated=True, version=current_version())


def local_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except OSError:
        return "127.0.0.1"


if __name__ == "__main__":
    port = int(CONFIG.get("port", 5000))
    if os.environ.get("EVIM_RESTART"):
        # Guncellemeden sonra: eski surum portu birakana kadar bekle
        for _ in range(40):
            with socket.socket() as probe:
                if probe.connect_ex(("127.0.0.1", port)) != 0:
                    break
            time.sleep(0.5)
    print("\n=== Akıllı Ev paneli çalışıyor ===")
    print("Mod:", "DEMO (gerçek cihaz yok)" if DEMO else "Tuya Cloud")
    print(f"Telefondan aç:  http://{local_ip()}:{port}\n")
    app.run(host="0.0.0.0", port=port)
