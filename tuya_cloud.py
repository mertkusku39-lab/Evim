"""Tuya Cloud (IoT Platform) ile konusan kucuk istemci.

Tuya OpenAPI imzalama kurallarini uygular; ekstra kutuphane gerektirmez.
"""
import hashlib
import re
import hmac
import json
import time
import uuid

import requests

REGIONS = {
    "eu": "https://openapi.tuyaeu.com",   # Central Europe (Turkiye icin genelde bu)
    "weu": "https://openapi-weaz.tuyaeu.com",  # Western Europe
    "us": "https://openapi.tuyaus.com",
    "cn": "https://openapi.tuyacn.com",
    "in": "https://openapi.tuyain.com",
}


class TuyaError(Exception):
    pass


class TuyaCloud:
    def __init__(self, access_id, access_secret, region="eu"):
        self.access_id = access_id
        self.access_secret = access_secret
        self.base = REGIONS.get(region, region)
        self._token = None
        self._token_expire = 0
        # Mert 2026-12-10: deneme paketinin aylik sorgu hakki bitti. Sayac + kisa onbellek + kota bitince bekleme.
        self.calls = {}            # "YYYY-MM-DD" -> istek sayisi
        self.blocked_until = 0     # kota doldu: bu zamana kadar Tuya'ya hic istek atma
        self.block_msg = ""
        self._get_cache = {}       # GET adres -> (zaman, sonuc)
        self.get_ttl = 120

    def _count(self):
        day = time.strftime("%Y-%m-%d")
        self.calls[day] = self.calls.get(day, 0) + 1
        for k in sorted(self.calls)[:-40]:
            self.calls.pop(k, None)

    def _check_block(self):
        if time.time() < self.blocked_until:
            raise TuyaError(self.block_msg or "Tuya sorgu hakkı doldu")

    def _note_error(self, msg):
        m = (msg or "").lower()
        if "quota" in m or "exhausted" in m or "exceed" in m or "frequency" in m:
            self.blocked_until = time.time() + 900   # 15 dk sonra tekrar dene
            self.block_msg = msg

    # --- imzalama ---------------------------------------------------------
    def _sign(self, method, path, body, token=""):
        t = str(int(time.time() * 1000))
        nonce = uuid.uuid4().hex
        body_hash = hashlib.sha256((body or "").encode()).hexdigest()
        string_to_sign = "\n".join([method, body_hash, "", path])
        msg = self.access_id + token + t + nonce + string_to_sign
        sign = hmac.new(self.access_secret.encode(), msg.encode(), hashlib.sha256).hexdigest().upper()
        headers = {
            "client_id": self.access_id,
            "sign": sign,
            "t": t,
            "nonce": nonce,
            "sign_method": "HMAC-SHA256",
            "Content-Type": "application/json",
        }
        if token:
            headers["access_token"] = token
        return headers

    def _get_token(self):
        if self._token and time.time() < self._token_expire - 60:
            return self._token
        self._check_block()
        path = "/v1.0/token?grant_type=1"
        self._count()
        r = requests.get(self.base + path, headers=self._sign("GET", path, ""), timeout=10)
        data = r.json()
        if not data.get("success"):
            self._note_error(data.get("msg"))
            raise TuyaError(data.get("msg", "Token alinamadi"))
        self._token = data["result"]["access_token"]
        self._token_expire = time.time() + data["result"]["expire_time"]
        return self._token

    @staticmethod
    def _sorted_path(path):
        """Tuya imzasi, adresteki parametrelerin alfabetik sirada olmasini ister."""
        if "?" not in path:
            return path
        base, query = path.split("?", 1)
        parts = sorted((p for p in query.split("&") if p), key=lambda p: p.split("=", 1)[0])
        return base + "?" + "&".join(parts)

    def request(self, method, path, body=None, fresh=False):
        path = self._sorted_path(path)
        cacheable = method == "GET" and not fresh and "associated-users/devices" not in path \
            and "logs" not in path and "/stream/" not in path
        if cacheable:
            hit = self._get_cache.get(path)
            if hit and time.time() - hit[0] < self.get_ttl:
                return hit[1]
        self._check_block()
        token = self._get_token()
        body_str = json.dumps(body) if body is not None else ""
        headers = self._sign(method, path, body_str, token)
        self._count()
        r = requests.request(method, self.base + path, headers=headers,
                             data=body_str or None, timeout=10)
        data = r.json()
        if not data.get("success"):
            self._note_error(data.get("msg"))
            raise TuyaError(data.get("msg", "Tuya hatasi"))
        if cacheable:
            if len(self._get_cache) > 500:
                self._get_cache.clear()
            self._get_cache[path] = (time.time(), data["result"])
        elif method != "GET":
            self._get_cache.clear()     # komut sonrasi durumlar eski kalmasin
        return data["result"]

    # --- cihazlar ---------------------------------------------------------
    def list_devices(self):
        """Projeye bagli uygulama hesabindaki tum cihazlar."""
        devices, last_key = [], ""
        while True:
            path = "/v1.0/iot-01/associated-users/devices?size=100"
            if last_key:
                path += "&last_row_key=" + last_key
            res = self.request("GET", path)
            devices.extend(res.get("devices", []))
            if not res.get("has_more"):
                break
            last_key = res.get("last_row_key", "")
        return devices

    def shadow_properties(self, device_id):
        """Standart durum listesi bos gelen cihazlar icin cihazin tum DP degerleri (kod -> deger)."""
        res = self.request("GET", f"/v2.0/cloud/thing/{device_id}/shadow/properties") or {}
        return [{"code": p.get("code"), "value": p.get("value"), "dp_id": p.get("dp_id"), "time": p.get("time")}
                for p in res.get("properties", []) if p.get("code")]

    def send(self, device_id, code, value):
        return self.request("POST", f"/v1.0/iot-03/devices/{device_id}/commands",
                            {"commands": [{"code": code, "value": value}]})

    def stream_url(self, device_id, uid=None, kind="hls"):
        """Tuya kamerasi icin canli yayin adresi (HLS). Projede 'IoT Video Live Stream' servisi gerekir."""
        paths = [f"/v1.0/devices/{device_id}/stream/actions/allocate"]
        if uid:
            paths.append(f"/v1.0/users/{uid}/devices/{device_id}/stream/actions/allocate")
        last = None
        for path in paths:
            try:
                res = self.request("POST", path, {"type": kind})
                return res.get("url") if isinstance(res, dict) else None
            except TuyaError as e:
                last = e
        raise last

    # --- IR/RF kumanda merkezi (ogrenilmis tuslar) ---------------------------
    def report_logs(self, device_id, code, start_ms, end_ms, size=100):
        """Cihazin gecmis durum kayitlari (ornegin hareket sensorunun 'pir' raporlari)."""
        q = f"codes={code}&start_time={int(start_ms)}&end_time={int(end_ms)}&size={size}"
        try:
            res = self.request("GET", f"/v2.0/cloud/thing/{device_id}/report-logs?{q}")
        except TuyaError:
            res = self.request("GET", f"/v1.0/devices/{device_id}/logs?type=7&{q}")
        return (res or {}).get("logs", []) if isinstance(res, dict) else []

    def hub_learned_keys(self, hub_id):
        """Kumanda merkezindeki tum ogrenilmis tuslar: [{remote_id, remote_name, name, code}]"""
        keys = []
        remotes = self.request("GET", f"/v1.0/infrareds/{hub_id}/remotes") or []
        for r in remotes:
            rid = r.get("remote_id")
            try:
                codes = self.request("GET", f"/v1.0/infrareds/{hub_id}/remotes/{rid}/learning-codes") or []
            except TuyaError:
                continue
            for c in codes:
                # Tuya bazen 'name' alaninda M0_T18_S0 gibi teknik ad verir; kullanicinin verdigi adi tercih et
                cands = [c.get("key_name"), c.get("name"), c.get("desc"), c.get("key"), c.get("id")]
                nice = next((str(x) for x in cands if x and not re.match(r"^M\d+_T\d+", str(x))), None)
                keys.append({"remote_id": rid, "remote_name": r.get("remote_name", ""),
                             "name": nice or c.get("name") or "Tuş", "code": c.get("code"),
                             "raw": {k: v for k, v in c.items() if k != "code"}})
        return keys

    def hub_remotes(self, hub_id):
        """Kumanda merkezine ekli sanal kumandalar: [{remote_id, remote_name, category_id, ...}]"""
        return self.request("GET", f"/v1.0/infrareds/{hub_id}/remotes") or []

    # --- IR klima (marka sablonlu standart klima kumandasi) -------------------
    def ac_status(self, hub_id, remote_id):
        """{power, mode, temp, wind} -- mode: 0 sogutma, 1 isitma, 2 otomatik, 3 fan, 4 nem alma"""
        return self.request("GET", f"/v2.0/infrareds/{hub_id}/remotes/{remote_id}/ac/status")

    def ac_scene(self, hub_id, remote_id, power, mode=None, temp=None, wind=0):
        body = {"power": int(power)}
        if mode is not None:
            body["mode"] = int(mode)
        if temp is not None:
            body["temp"] = int(round(temp))
        if wind is not None:
            body["wind"] = int(wind)
        return self.request("POST", f"/v2.0/infrareds/{hub_id}/air-conditioners/{remote_id}/scenes/command", body)

    def ac_command(self, hub_id, remote_id, code, value):
        """Tek tus: code power/mode/temp/wind, value sayi (power 1 = ac)."""
        return self.request("POST", f"/v2.0/infrareds/{hub_id}/air-conditioners/{remote_id}/command",
                            {"code": code, "value": int(value)})

    # --- standart (marka sablonlu) kumanda: TV vb. ---------------------------------
    def remote_keys(self, hub_id, remote_id):
        """{category_id, brand_id, key_list:[{key, key_id, key_name}]}"""
        return self.request("GET", f"/v1.0/infrareds/{hub_id}/remotes/{remote_id}/keys") or {}

    def remote_press(self, hub_id, remote_id, category_id, key_id, key):
        body = {"category_id": int(category_id), "key_id": int(key_id), "key": key}
        try:
            return self.request("POST", f"/v1.0/infrareds/{hub_id}/remotes/{remote_id}/raw/command", body)
        except TuyaError:
            return self.request("POST", f"/v1.0/infrareds/{hub_id}/remotes/{remote_id}/command",
                                {"category_id": int(category_id), "key": key})

    def hub_send_learned(self, hub_id, remote_id, code):
        return self.request("POST", f"/v1.0/infrareds/{hub_id}/remotes/{remote_id}/learning-codes", {"code": code})
