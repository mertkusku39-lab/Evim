"""Telefon bildirimleri (Web Push, Mert 2026-12-17). Ek paket yok: VAPID imzasi ve aes128gcm sifreleme
(RFC 8291 / 8292) cryptography ile. Abonelikler veri/push.json, VAPID anahtari veri/vapid.json."""
import base64
import hashlib
import hmac
import json
import os
import struct
import threading
import time
from urllib.parse import urlparse

import requests
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
from cryptography.hazmat.primitives.ciphers.aead import AESGCM


def b64u(b):
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def unb64u(s):
    s = str(s)
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def _pub_bytes(key):
    return key.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)


def _hmac(key, data):
    return hmac.new(key, data, hashlib.sha256).digest()


class WebPush:
    def __init__(self, veri_dir):
        self.dir = veri_dir
        self.sub_path = os.path.join(veri_dir, "push.json")
        self.key_path = os.path.join(veri_dir, "vapid.json")
        self.lock = threading.Lock()
        self._key = None
        self.son = ""

    # --- VAPID anahtari (bir kez uretilir) ---
    def key(self):
        if self._key is None:
            try:
                with open(self.key_path, encoding="utf-8") as f:
                    d = int(json.load(f)["d"])
                self._key = ec.derive_private_key(d, ec.SECP256R1())
            except Exception:  # noqa: BLE001
                self._key = ec.generate_private_key(ec.SECP256R1())
                os.makedirs(self.dir, exist_ok=True)
                with open(self.key_path, "w", encoding="utf-8") as f:
                    json.dump({"d": str(self._key.private_numbers().private_value)}, f)
        return self._key

    def public_key(self):
        return b64u(_pub_bytes(self.key()))

    # --- abonelikler ---
    def subs(self):
        try:
            with open(self.sub_path, encoding="utf-8") as f:
                return json.load(f)
        except Exception:  # noqa: BLE001
            return []

    def _save(self, subs):
        os.makedirs(self.dir, exist_ok=True)
        with open(self.sub_path, "w", encoding="utf-8") as f:
            json.dump(subs, f, ensure_ascii=False, indent=1)

    def ekle(self, sub, ad="", grup="mert"):
        ep = sub.get("endpoint", "")
        k = sub.get("keys") or {}
        if not ep.startswith("https://") or not k.get("p256dh") or not k.get("auth"):
            raise ValueError("geçersiz abonelik")
        with self.lock:
            subs = [s for s in self.subs() if s.get("endpoint") != ep]
            subs.append({"endpoint": ep, "keys": {"p256dh": k["p256dh"], "auth": k["auth"]}, "ad": ad, "grup": grup, "t": int(time.time())})
            self._save(subs)

    def sil(self, endpoint):
        with self.lock:
            self._save([s for s in self.subs() if s.get("endpoint") != endpoint])

    # --- gonderme ---
    def _vapid(self, endpoint):
        u = urlparse(endpoint)
        head = b64u(json.dumps({"typ": "JWT", "alg": "ES256"}).encode())
        body = b64u(json.dumps({"aud": f"{u.scheme}://{u.netloc}", "exp": int(time.time()) + 12 * 3600,
                                "sub": "mailto:evim@evim.invalid"}).encode())
        msg = f"{head}.{body}".encode()
        r, s = decode_dss_signature(self.key().sign(msg, ec.ECDSA(hashes.SHA256())))
        jwt = f"{head}.{body}.{b64u(r.to_bytes(32, 'big') + s.to_bytes(32, 'big'))}"
        return f"vapid t={jwt}, k={self.public_key()}"

    @staticmethod
    def _sifrele(payload, p256dh, auth):
        ua_pub = unb64u(p256dh)
        auth = unb64u(auth)
        as_key = ec.generate_private_key(ec.SECP256R1())
        as_pub = _pub_bytes(as_key)
        ua_key = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), ua_pub)
        secret = as_key.exchange(ec.ECDH(), ua_key)
        ikm = _hmac(_hmac(auth, secret), b"WebPush: info\x00" + ua_pub + as_pub + b"\x01")
        salt = os.urandom(16)
        prk = _hmac(salt, ikm)
        cek = _hmac(prk, b"Content-Encoding: aes128gcm\x00\x01")[:16]
        nonce = _hmac(prk, b"Content-Encoding: nonce\x00\x01")[:12]
        ct = AESGCM(cek).encrypt(nonce, payload + b"\x02", None)
        return salt + struct.pack(">I", 4096) + bytes([len(as_pub)]) + as_pub + ct

    def gonder(self, baslik, metin="", url="/telefon", etiket=None, grup="mert"):
        """Gruptaki abonelere bildirim (mert = Mert'in telefon sayfasi, anne = annemlerin sayfasi);
        kac telefona gittigini dondurur. Suresi biten abonelikler silinir."""
        data = json.dumps({"title": baslik, "body": metin, "url": url, "tag": etiket or ""}, ensure_ascii=False).encode()
        n, hatalar = 0, []
        for s in [x for x in self.subs() if x.get("grup", "mert") == grup]:
            try:
                body = self._sifrele(data, s["keys"]["p256dh"], s["keys"]["auth"])
                r = requests.post(s["endpoint"], data=body, timeout=15, headers={
                    "Authorization": self._vapid(s["endpoint"]), "Content-Encoding": "aes128gcm",
                    "Content-Type": "application/octet-stream", "TTL": "86400", "Urgency": "high"})
                if r.status_code in (404, 410):
                    self.sil(s["endpoint"])
                    hatalar.append("eski abonelik silindi")
                elif r.status_code >= 300:
                    hatalar.append(f"{r.status_code} {r.text[:120]}")
                else:
                    n += 1
            except Exception as e:  # noqa: BLE001
                hatalar.append(str(e)[:150])
        self.son = f"{time.strftime('%d.%m %H:%M')} {baslik}: {n} telefon" + (f" · {'; '.join(hatalar)}" if hatalar else "")
        self.gecmis = (getattr(self, "gecmis", []) + [self.son])[-15:]
        return n, hatalar
