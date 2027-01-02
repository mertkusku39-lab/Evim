"""Yuz tanima denemesi (Mert 2027-01-02: "xiaomi kameralarin birine benim fotoyu tanitalim, deneyelim mi").

Her sey laptopta: fotograftan sadece yuzun sayisal izi (128 sayi) veri/yuz.json'da durur, fotograf saklanmaz, yedege girmez.
Kamerada insan gorulunce kayittan o ana bakilir; taninan kisinin adi yazilir, digerlerinin yuzunden hicbir sey saklanmaz.
Kapi acmak icin KULLANILMAZ: kamera, gosterilen bir fotografa da kanabilir.
Modeller OpenCV Zoo'dan (YuNet yuz bulma, SFace tanima), ilk kullanimda iner. Ayri, kisa omurlu islemde calisir."""
import hashlib
import json
import os
import struct
import subprocess
import sys
import threading
import time

TABAN = "https://github.com/opencv/opencv_zoo/raw/main/models/"
MODELLER = {"yuz_bul.onnx": (TABAN + "face_detection_yunet/face_detection_yunet_2023mar.onnx", "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4"),
            "yuz_tani.onnx": (TABAN + "face_recognition_sface/face_recognition_sface_2021dec.onnx", "0ba9fbfa01b5270c96627c4ef784da859931e02f04419c829e83484087c34e79")}
KESIN, IKI_KEZ = 0.48, 0.40      # benzerlik: tek karede yeter / iki karede yeter (SFace'in kendi siniri 0.363)
EN_KUCUK = 45                    # kayitta yuz en az bu kadar piksel genis olmali
FOTO_EN_KUCUK, ENCOK_FOTO = 80, 8


def _isci(bul, tani):
    """stdin: [uzunluk][jpeg]... -> her kare icin bir satir: [{"g": yuz genisligi, "p": puan, "v": [128]}]"""
    import cv2
    import numpy as np
    cv2.setNumThreads(1)
    D, R = cv2.FaceDetectorYN.create(bul, "", (320, 320), 0.7, 0.3, 50), cv2.FaceRecognizerSF.create(tani, "")
    inp, en = sys.stdin.buffer, int(sys.argv[4])
    while len(bas := inp.read(4)) == 4:
        out = []
        try:
            img = cv2.imdecode(np.frombuffer(inp.read(struct.unpack(">I", bas)[0]), np.uint8), cv2.IMREAD_COLOR)
            o = min(1.0, 960 / img.shape[1])              # kucuk boyda ara, tanimayi asil boydan yap
            k = cv2.resize(img, None, fx=o, fy=o, interpolation=cv2.INTER_AREA) if o < 1 else img
            D.setInputSize((k.shape[1], k.shape[0]))
            for f in (F if (F := D.detect(k)[1]) is not None else []):
                f = f.copy()
                f[:14] /= o
                x = {"g": int(f[2]), "p": round(float(f[14]), 2)}
                if f[2] >= en:
                    v = R.feature(R.alignCrop(img, f)).ravel()
                    x["v"] = [round(float(q), 4) for q in v / (float(np.linalg.norm(v)) + 1e-9)]
                out.append(x)
        except Exception as e:  # noqa: BLE001
            out = {"hata": str(e)[:120]}
        sys.stdout.write(json.dumps(out) + "\n")
        sys.stdout.flush()


def benzer(a, b):
    return sum(x * y for x, y in zip(a, b))


class Yuz:
    def __init__(self, veri, oku, yaz):
        self.veri, self.yol = veri, os.path.join(veri, "yuz.json")
        self.oku = lambda: oku(self.yol) or {}
        self.yaz = lambda d: yaz(self.yol, d)
        self.kilit, self.is_kilidi, self.hata = threading.Lock(), threading.Lock(), ""

    def _model(self):
        import requests
        out = []
        for ad, (url, sha) in MODELLER.items():
            yol = os.path.join(self.veri, ad)
            if not os.path.exists(yol):
                r = requests.get(url, timeout=300)
                r.raise_for_status()
                if hashlib.sha256(r.content).hexdigest() != sha:
                    raise RuntimeError("Yüz modeli bozuk indi, tekrar dene")
                with open(yol + ".tmp", "wb") as f:
                    f.write(r.content)
                os.replace(yol + ".tmp", yol)
            out.append(yol)
        return out

    def yuzler(self, kareler, en=EN_KUCUK):
        """Her kare icin bulunan yuzler. Is bitince islem kapanir, bellek geri gelir."""
        with self.is_kilidi:
            r = subprocess.run([sys.executable, os.path.abspath(__file__), "--isci", *self._model(), str(en)],
                               input=b"".join(struct.pack(">I", len(k)) + k for k in kareler), capture_output=True, timeout=60 + 12 * len(kareler),
                               preexec_fn=(lambda: os.nice(10)) if hasattr(os, "nice") else None)
            satir = r.stdout.decode().splitlines()
            if len(satir) != len(kareler):
                raise RuntimeError("yüz arama başlatılamadı: " + ((r.stderr.decode(errors="replace").strip().splitlines() or ["bilinmiyor"])[-1])[:160])
            return [x if isinstance(x, list) else [] for x in map(json.loads, satir)]

    def ekle(self, kisi, jpeg):
        """Fotograftaki tek yuzu kisiye ekler; olmazsa ValueError (ekranda yazar)."""
        y = self.yuzler([jpeg], FOTO_EN_KUCUK)[0]
        buyuk = [x for x in y if "v" in x]
        if not y:
            raise ValueError("Fotoğrafta yüz bulamadım. Yüzün net göründüğü, önden bir fotoğraf seç.")
        if not buyuk:
            raise ValueError("Yüz çok küçük. Daha yakından çekilmiş bir fotoğraf seç.")
        if len(buyuk) > 1:
            raise ValueError("Fotoğrafta birden fazla yüz var. Tek başına olduğun bir fotoğraf seç.")
        with self.kilit:
            d = self.oku()
            v = d.setdefault("kisiler", {}).setdefault(kisi, [])
            if v and max(benzer(buyuk[0]["v"], e) for e in v) < 0.30:
                raise ValueError("Bu yüz öncekilere benzemiyor, eklemedim.")
            if len(v) >= ENCOK_FOTO:
                v.pop(0)
            v.append(buyuk[0]["v"])
            self.yaz(d)
            return len(v)

    def sil(self, kisi):
        with self.kilit:
            d = self.oku()
            d.get("kisiler", {}).pop(kisi, None)
            d["gecmis"] = []
            self.yaz(d)

    def var(self):
        return any((self.oku().get("kisiler") or {}).values())

    def karar(self, kareler):
        """-> {"kim": ad ya da None, "puan", "en": en genis yuz (px), "yuz": yuz gorulen kare sayisi}"""
        kisiler, en, n, P = self.oku().get("kisiler") or {}, 0, 0, {}
        for y in self.yuzler(kareler) if kareler else []:
            n += bool(y)
            en = max([en] + [x["g"] for x in y])
            for ad, L in kisiler.items():
                s = [max(benzer(x["v"], e) for e in L) for x in y if "v" in x and L]
                if s:
                    P.setdefault(ad, []).append(max(s))
        sirali = sorted(((max(s), ad) for ad, s in P.items()), reverse=True)
        kim = next((ad for p, ad in sirali[:1] if p >= KESIN or sum(q >= IKI_KEZ for q in P[ad]) >= 2), None)
        return {"kim": kim, "puan": round(sirali[0][0], 2) if sirali else None, "en": en, "yuz": n}

    def yazdi(self, t, kamera, k):
        with self.kilit:
            d = self.oku()
            d["gecmis"] = ((d.get("gecmis") or []) + [dict(k, t=int(t), kamera=kamera)])[-30:]
            self.yaz(d)

    def durum(self):
        d = self.oku()
        return {"kisiler": {k: len(v) for k, v in (d.get("kisiler") or {}).items() if v}, "gecmis": (d.get("gecmis") or [])[::-1][:12], "hata": self.hata}


if __name__ == "__main__" and len(sys.argv) > 4 and sys.argv[1] == "--isci":
    _isci(sys.argv[2], sys.argv[3])
