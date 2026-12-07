"""Xiaomi bulutu (Mi Home hesabi) uzerinden cihaz yonetimi: robot supurge vb.
Sifre saklanmaz; girişte alinan oturum anahtarlari veri/xiaomi.json'da (GitHub'a gitmez) durur.
Komut/ozellik numaralari miot-spec.org'dan modele gore otomatik bulunur."""
import base64
import hashlib
import hmac
import json
import os
import random
import string
import time

import requests

UA = "Android-7.1.1-1.0.0-ONEPLUS A3010-136-%s APP/xiaomi.smarthome APPV/62830"


class XiaomiError(Exception):
    pass


class Need2FA(XiaomiError):
    def __init__(self, url):
        super().__init__("Xiaomi ek doğrulama istiyor")
        self.url = url


def _rand(n, chars=string.ascii_letters + string.digits):
    return "".join(random.choice(chars) for _ in range(n))


def _ck(jar, name, default=None):
    """Ayni adli birden cok cerez olabilir (farkli alan adlari): sonuncusunu al."""
    val = default
    for c in jar:
        if c.name == name and c.value and (name != "userId" or c.value.isdigit() or val in (None, default)):
            val = c.value
    return val


def _json(text):
    return json.loads(text.replace("&&&START&&&", "", 1))


class XiaomiCloud:
    def __init__(self, path):
        self.path = path
        try:
            with open(path, encoding="utf-8") as f:
                self.st = json.load(f)
        except (OSError, ValueError):
            self.st = {}
        self.st.setdefault("device_id", _rand(16, "ABCDEF0123456789"))
        self.st.setdefault("agent_id", _rand(13, "ABCDEF"))
        self.st.setdefault("region", "sg")

    def save(self):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(self.st, f)

    @property
    def logged_in(self):
        return bool(self.st.get("service_token") and self.st.get("ssecurity"))

    # --- giris ---
    def login(self, user, password, region="sg"):
        s = requests.Session()
        s.headers["User-Agent"] = UA % self.st["agent_id"]
        s.cookies.update({"sdkVersion": "accountsdk-18.8.15", "deviceId": self.st["device_id"], "userId": user})
        r = s.get("https://account.xiaomi.com/pass/serviceLogin?sid=xiaomiio&_json=true", timeout=15)
        sign = _json(r.text).get("_sign", "")
        pw_hash = hashlib.md5(password.encode()).hexdigest().upper()
        j = self._auth2(s, user, pw_hash, sign)
        if j.get("notificationUrl"):
            self._start_2fa(s, j["notificationUrl"], region)   # kodu telefona/e-postaya gonderir
            self.pending.update(user=user, pw_hash=pw_hash)    # sadece bellekte, dogrulamadan sonra silinir
            raise Need2FA(j["notificationUrl"])
        if j.get("captchaUrl"):
            raise XiaomiError("Xiaomi resimli doğrulama (captcha) istedi; biraz bekleyip tekrar dene.")
        self._finish(s, j, region)

    @staticmethod
    def _auth2(s, user, pw_hash, sign=""):
        r = s.post("https://account.xiaomi.com/pass/serviceLoginAuth2", timeout=15, data={
            "sid": "xiaomiio", "hash": pw_hash,
            "callback": "https://sts.api.io.mi.com/sts", "qs": "%3Fsid%3Dxiaomiio%26_json%3Dtrue",
            "user": user, "_sign": sign, "_json": "true"})
        return _json(r.text)

    def _finish(self, s, j, region):
        if not j.get("ssecurity") or not j.get("location"):
            raise XiaomiError("Giriş olmadı: " + str(j.get("desc") or j.get("description") or "e-posta/şifre yanlış olabilir"))
        r = s.get(j["location"], timeout=15)
        tok = _ck(r.cookies, "serviceToken") or _ck(s.cookies, "serviceToken")
        if not tok:
            raise XiaomiError("Oturum anahtarı alınamadı")
        self.st.update(user_id=str(j["userId"]), ssecurity=j["ssecurity"], service_token=tok,
                       region=region, login_time=int(time.time()))
        self.save()
        self.pending = None

    # --- iki adimli dogrulama (Xiaomi SMS / e-posta kodu), go2rtc'deki gibi ---
    pending = None

    def _start_2fa(self, s, url, region):
        from urllib.parse import parse_qs, urlparse
        ctx = (parse_qs(urlparse(url).query).get("context") or [""])[0]
        s.get(url, timeout=15)
        r = s.get("https://account.xiaomi.com/identity/list", timeout=15,
                  params={"sid": "xiaomiio", "context": ctx, "_locale": "en_US"})
        try:
            j = _json(r.text)
        except ValueError:
            j = {}
        opts = j.get("options") or ([j["flag"]] if j.get("flag") else [4, 8])
        flag = 4 if 4 in opts else 8          # 4 = telefon (SMS), 8 = e-posta
        kind = "Phone" if flag == 4 else "Email"
        r = s.post(f"https://account.xiaomi.com/identity/auth/send{kind}Ticket", timeout=15,
                   params={"_dc": int(time.time() * 1000), "sid": "xiaomiio", "context": ctx},
                   data={"retry": "0", "icode": "", "_json": "true", "ick": _ck(s.cookies, "ick", "")})
        try:
            sj = _json(r.text)
        except ValueError:
            sj = {}
        if sj.get("code") not in (0, None):
            raise XiaomiError(f"Kod gönderilemedi: {sj.get('tips') or sj.get('desc') or sj.get('code')}")
        self.pending = {"s": s, "flag": flag, "kind": kind, "ctx": ctx, "region": region, "t": time.time()}

    @property
    def code_target(self):
        p = self.pending
        if p and time.time() - p["t"] < 600:
            return "telefonuna SMS" if p["flag"] == 4 else "e-postana"
        return None

    def verify_code(self, code):
        p = self.pending
        if not p or time.time() - p["t"] > 600:
            raise XiaomiError("Kod süresi doldu, tekrar giriş yap")
        s = p["s"]
        r = s.post(f"https://account.xiaomi.com/identity/auth/verify{p['kind']}", timeout=15,
                   params={"_flag": p["flag"], "_json": "true", "sid": "xiaomiio", "context": p["ctx"]},
                   data={"_flag": p["flag"], "ticket": code.strip(), "trust": "true", "_json": "true",
                         "ick": _ck(s.cookies, "ick", "")})
        try:
            j = _json(r.text)
        except ValueError:
            raise XiaomiError("Kod doğrulanamadı (beklenmeyen cevap)")
        if j.get("code") not in (0, None):
            raise XiaomiError(f"Kod kabul edilmedi: {j.get('tips') or j.get('desc') or j.get('code')}")
        # Dogrulamadan sonra Xiaomi bir yonlendirme zinciri verir; zincirde "extension-pragma" basliginda ssecurity,
        # sonda serviceToken cerezi gelir (go2rtc / token extractor ayni yolu izler).
        sec, uid, tok, url = None, None, None, j.get("location")
        for _ in range(10):
            if not url:
                break
            r = s.get(url, timeout=15, allow_redirects=False)
            ep = r.headers.get("extension-pragma")
            if ep:
                try:
                    sec = json.loads(ep).get("ssecurity") or sec
                except ValueError:
                    pass
            tok = _ck(r.cookies, "serviceToken") or tok
            uid = _ck(r.cookies, "userId") or uid
            url = r.headers.get("Location") if r.status_code in (301, 302, 303, 307, 308) else None
        tok = tok or _ck(s.cookies, "serviceToken")
        uid = uid or _ck(s.cookies, "userId") or p.get("user")
        try:
            if sec and tok:
                self.st.update(user_id=str(uid), ssecurity=sec, service_token=tok, region=p["region"], login_time=int(time.time()))
                self.save()
                self.pending = None
                return
            # olmadiysa: ayni oturumla serviceLogin (passToken cerezi artik var)
            r = s.get("https://account.xiaomi.com/pass/serviceLogin?sid=xiaomiio&_json=true", timeout=15)
            jj = _json(r.text)
            if not jj.get("ssecurity"):
                jj = self._auth2(s, p["user"], p["pw_hash"], jj.get("_sign", ""))
            if jj.get("notificationUrl"):
                raise XiaomiError("Xiaomi yine doğrulama istedi (adım: %s)" % ("pragma yok" if not sec else "token yok"))
            self._finish(s, jj, p["region"])
        finally:
            if self.pending:
                self.pending.pop("pw_hash", None)

    def logout(self):
        self.pending = None
        for k in ("user_id", "ssecurity", "service_token"):
            self.st.pop(k, None)
        self.save()

    # --- imzali istek ---
    def call(self, path, data):
        if not self.logged_in:
            raise XiaomiError("Xiaomi hesabıyla giriş yapılmamış")
        reg = self.st["region"]
        url = f"https://{'' if reg == 'cn' else reg + '.'}api.io.mi.com/app{path}"
        nonce = base64.b64encode(os.urandom(8) + int(time.time() / 60).to_bytes(4, "big")).decode()
        sn = base64.b64encode(hashlib.sha256(base64.b64decode(self.st["ssecurity"]) + base64.b64decode(nonce)).digest()).decode()
        body = json.dumps(data, separators=(",", ":"))
        msg = "&".join([path, sn, nonce, "data=" + body])
        sig = base64.b64encode(hmac.new(base64.b64decode(sn), msg.encode(), hashlib.sha256).digest()).decode()
        for attempt in range(3):   # gecici DNS / ag hatasinda 2 kez daha dene
            try:
                r = self._post(url, sig, nonce, body)
                break
            except requests.ConnectionError:
                if attempt == 2:
                    raise XiaomiError("Xiaomi sunucusuna ulaşılamadı (internet/DNS), biraz sonra tekrar denenecek")
                time.sleep(2)
        if r.status_code in (401, 403):
            raise XiaomiError("Xiaomi oturumu bitmiş, tekrar giriş gerekli")
        j = r.json()
        if j.get("code") not in (0, None):
            raise XiaomiError(f"Xiaomi hata {j.get('code')}: {j.get('message')}")
        return j.get("result")

    def _post(self, url, sig, nonce, body):
        return requests.post(url, timeout=15, data={"signature": sig, "_nonce": nonce, "data": body},
                          headers={"User-Agent": UA % self.st["agent_id"], "x-xiaomi-protocal-flag-cli": "PROTOCAL-HTTP2"},
                          cookies={"userId": self.st["user_id"], "yetAnotherServiceToken": self.st["service_token"],
                                   "serviceToken": self.st["service_token"], "locale": "tr_TR", "timezone": "GMT+03:00"})

    def devices(self):
        res = self.call("/home/device_list", {"getVirtualModel": True, "getHuamiDevices": 1,
                                               "get_split_device": False, "support_smart_home": True})
        return (res or {}).get("list") or []

    def get_props(self, did, pairs):
        return self.call("/miotspec/prop/get", {"params": [{"did": did, "siid": s, "piid": p} for s, p in pairs]}) or []

    def set_prop(self, did, siid, piid, value):
        return self.call("/miotspec/prop/set", {"params": [{"did": did, "siid": siid, "piid": piid, "value": value}]})

    def rpc(self, did, method, params=None):
        """Eski miIO komutu bulut uzerinden (tarifte olmayan ozellikler icin)."""
        return self.call(f"/home/rpc/{did}", {"method": method, "params": params if params is not None else []})

    def action(self, did, siid, aiid, args=None):
        return self.call("/miotspec/action", {"params": {"did": did, "siid": siid, "aiid": aiid, "in": args or []}})


# --- MIoT spec ---
def _short(urn):
    p = (urn or "").split(":")
    return p[3] if len(p) > 3 else ""


def load_spec(model, cache_path):
    try:
        with open(cache_path, encoding="utf-8") as f:
            c = json.load(f)
        if c.get("model") == model:
            return c["spec"]
    except (OSError, ValueError, KeyError):
        pass
    inst = requests.get("https://miot-spec.org/miot-spec-v2/instances?status=all", timeout=30).json()
    cands = [i for i in inst.get("instances", []) if i.get("model") == model]
    if not cands:
        raise XiaomiError(f"Model için tarif bulunamadı: {model}")
    best = max(cands, key=lambda i: (i.get("status") == "released", i.get("version", 0)))
    spec = requests.get("https://miot-spec.org/miot-spec-v2/instance", params={"type": best["type"]}, timeout=30).json()
    os.makedirs(os.path.dirname(cache_path), exist_ok=True)
    with open(cache_path, "w", encoding="utf-8") as f:
        json.dump({"model": model, "spec": spec}, f)
    return spec


def find(spec, kind, names, service=None):
    """kind: 'property' | 'action'; names: kisa ad listesi (ilk bulunan). Donus (siid, iid, tanim) ya da None."""
    for name in names:
        for s in spec.get("services", []):
            if service and _short(s.get("type")) != service:
                continue
            for x in s.get("properties" if kind == "property" else "actions", []):
                if _short(x.get("type")) == name:
                    return s["iid"], x["iid"], x
    return None
