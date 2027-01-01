"""Kameralarda goruntu tanima (Mert 2026-12-17).

- Diger kameralar: kamera hareket bildirince 3 kare alinir, YOLOv5n (COCO) ile bakilir; insan, kedi ya da kopek varsa
  telefona bildirim gider (ayni kamera + ayni sey icin en fazla 10 dk'da bir).
- Salon kamerasi (bebek izleme): acikken 30 sn'de bir 3 kare alinir; insan (en kucuk kutu = bebek sayilir) gorunuyor
  ve 5 dk boyunca kipirdamiyorsa "Bebek uyudu", uyurken hareket ederse "Bebek uyandi" bildirimi.
  KAYIT YOK: kareler sadece bellekte islenir, diske yazilmaz.
- Model ayri bir is parcacigi degil ayri bir SURECTE calisir (opencv cokerse Evim ayakta kalir). Model ilk kullanimda
  ultralytics/yolov5 v7.0 surumunden indirilir (veri/yolov5n.onnx, ~4 MB, sha256 kontrollu).
"""
import json
import os
import struct
import subprocess
import sys
import threading
import time
import traceback

MODEL_URL = "https://github.com/ultralytics/yolov5/releases/download/v7.0/yolov5n.onnx"
MODEL_SHA = "04f0e55c26f58d17145b36045780fe1250d5bd2187543e11568e5141d05b3262"
COCO = ("person bicycle car motorcycle airplane bus train truck boat traffic_light fire_hydrant stop_sign parking_meter "
        "bench bird cat dog horse sheep cow elephant bear zebra giraffe backpack umbrella handbag tie suitcase frisbee skis "
        "snowboard sports_ball kite baseball_bat baseball_glove skateboard surfboard tennis_racket bottle wine_glass cup "
        "fork knife spoon bowl banana apple sandwich orange broccoli carrot hot_dog pizza donut cake chair couch "
        "potted_plant bed dining_table toilet tv laptop mouse remote keyboard cell_phone microwave oven toaster sink "
        "refrigerator book clock vase scissors teddy_bear hair_drier toothbrush").split()
ADLAR = {"person": "insan", "cat": "kedi", "dog": "köpek", "car": "araba", "truck": "kamyon", "motorcycle": "motosiklet", "bird": "kuş/tavuk"}
ESIK = {"person": 0.6, "cat": 0.45, "dog": 0.45, "car": 0.6, "truck": 0.6, "motorcycle": 0.55, "bird": 0.4}   # arac: Mert 2026-12-18
ARAC = {"car", "truck", "motorcycle"}


def _ascii(s):
    return (s or "").lower().translate(str.maketrans("çğıöşüâî", "cgiosuai"))


def _ortusme(a, b):
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    w, h = min(ax + aw, bx + bw) - max(ax, bx), min(ay + ah, by + bh) - max(ay, by)
    if w <= 0 or h <= 0:
        return 0.0
    return w * h / float(aw * ah + bw * bh - w * h)


# ---------------------------------------------------------------- isci surec (opencv sadece burada) ---------------
def renk_olc(img, kutular, np):
    """0-1 kutularin ortanca rengi [mavi, yesil, kirmizi], icindeki parlaklik yayilimi (yay, duz egim haric) ve karenin renkliligi
    (siyah beyaz gece goruntusunde ~0)."""
    H, W = img.shape[:2]
    kucuk = img[::8, ::8].astype(int)
    r, yay = [], []
    for x, y, w, h in kutular:
        p = img[int(y * H):max(int(y * H) + 1, int((y + h) * H)), int(x * W):max(int(x * W) + 1, int((x + w) * W))]
        r.append([round(float(v), 1) for v in np.median(p.reshape(-1, 3), axis=0)])
        g = p.mean(axis=2).ravel()      # yandaki lambanin parlamasi duz bir gecis yapar: once o egim cikarilir
        yy, xx = np.mgrid[0:p.shape[0], 0:p.shape[1]]
        A = np.c_[yy.ravel(), xx.ravel(), np.ones(g.size)]
        az, cok = np.percentile(g - A @ np.linalg.lstsq(A, g, rcond=None)[0], (10, 90))
        yay.append(round(float(cok - az), 1))
    return {"r": r, "yay": yay, "boy": [W, H], "doygun": round(float((kucuk.max(axis=2) - kucuk.min(axis=2)).mean()), 1)}


def kayma_olc(img, ref, cv2, np):
    """Kamera azicik oynadiysa: goruntu ref'e gore kac piksel kaymis -> [dx, dy, guven] (960x540'a gore 0-1 orani)."""
    H, W = ref.shape[:2]
    if img.shape[:2] != (H, W):
        img = cv2.resize(img, (W, H))
    x0, x1, y1 = int(W * .35), int(W * .8), int(H * .5)
    a, b = [cv2.cvtColor(k[0:y1, x0:x1], cv2.COLOR_BGR2GRAY).astype(np.float32) for k in (ref, img)]
    (dx, dy), guven = cv2.phaseCorrelate(a, b, cv2.createHanningWindow((a.shape[1], a.shape[0]), cv2.CV_32F))
    return [round(dx / W, 5), round(dy / H, 5), round(float(guven), 3)]


HAYVAN = ("bird", "cat", "dog", "sheep", "cow", "horse")


def engel_olc(img, refler, alan, cv2, np, hayvan=()):
    """Sulama engeli (sulama_engel.py): cizilen alanda, bosken cekilen karelerde olmayan esya lekesi.
    29-30 Aralik'ta bahce kamerasinin 69 bos karesinde olculdu. Gunduz: agac golgesi cimi karartir ama yesil birakir, bu yuzden
    'cim kadar yesil olmayan ve karanlik da olmayan' yere bakilir. Gece (siyah beyaz): bos karelerdeki parlaklik araliginin disi."""
    H, W = img.shape[:2]
    S, G5, G3 = 3, np.ones((5, 5), np.uint8), np.ones((3, 3), np.uint8)
    mk = np.zeros((H, W), np.uint8)
    cv2.fillPoly(mk, [np.array([[x * W, y * H] for x, y in alan], np.int32)], 1)
    mk = mk[::S, ::S] > 0

    def renkli(i):
        k = i[::8, ::8].astype(int)            # lambayla aydinlanan renkli gece karesi de (Xiaomi, ortalama ~48) gece sayilir; gunduz 86+
        return (k.max(axis=2) - k.min(axis=2)).mean() > 6 and k.mean() > 68

    def ozel(i):
        b = cv2.GaussianBlur(i, (0, 0), 2.2).astype(np.float32)[::S, ::S]
        t = b.sum(axis=2) + 1
        yesil, kirmizi = (2 * b[..., 1] - b[..., 2] - b[..., 0]) / t, (b[..., 2] - b[..., 1]) / t
        return yesil, kirmizi, t / 3

    gunduz = bool(renkli(img))
    refler = [i if i.shape[:2] == (H, W) else cv2.resize(i, (W, H)) for i in refler if i is not None]
    refler = [i for i in refler if bool(renkli(i)) == gunduz]
    y, k, L = ozel(img)
    my, mk_, mL = (float(np.median(v[mk])) for v in (y, k, L)) if mk.any() else (0, 0, 1)
    ok = {"gunduz": gunduz, "ref": len(refler), "yesil": round(my, 3), "leke": 0, "kutu": None}
    if not refler:
        return ok              # bu isikta bos kare yok: esya olculemez, once ogrenilir
    if gunduz:
        aday = (((my - y > max(.07, .6 * my)) & (L > .45 * mL)) | ((k - mk_ > .09) & (L > .4 * mL))) & mk
        for q in refler:       # bosken de yesil olmayan yer (cali dibi, tas) esya degildir
            ry, rk, _ = ozel(q)
            a, b = float(np.median(ry[mk])), float(np.median(rk[mk]))
            aday &= cv2.dilate((((a - ry) > max(.05, .45 * a)) | (rk - b > .06)).astype(np.uint8), G5) == 0
    else:
        alt = ust = None
        for q in refler:
            g = ozel(q)[2]
            g = g * (mL / max(1.0, float(np.median(g[mk]))))
            a, b = cv2.erode(g, G5), cv2.dilate(g, G5)
            alt, ust = (a, b) if alt is None else (np.minimum(alt, a), np.maximum(ust, b))
        aday = ((L > ust + .16 * mL) | (L < alt - .16 * mL)) & mk
    for x, y0, w, h in hayvan:         # Mert 2026-12-30: tavuk, kus, kedi, kopek sulamayi ertelemesin; insan da esya sanilmasin (ona ayrica bakilir)
        px, py = int(.15 * w) + 6, int(.15 * h) + 6
        aday[max(0, (y0 - py) // S):max(0, (y0 + h + py) // S) + 1, max(0, (x - px) // S):max(0, (x + w + px) // S) + 1] = False
    m = cv2.morphologyEx(cv2.morphologyEx(aday.astype(np.uint8), cv2.MORPH_OPEN, G3), cv2.MORPH_CLOSE, G5)
    st = cv2.connectedComponentsWithStats(m)[2][1:]
    if len(st):
        b = max(st, key=lambda v: v[4])
        ok.update(leke=int(b[4]), kutu=[round(float(v) * S / d, 4) for v, d in zip(b[:4], (W, H, W, H))])
    ok["sinir"] = int(max(40, .005 * mk.sum()))
    return ok


def _isci(model):
    import cv2
    import numpy as np
    net = cv2.dnn.readNetFromONNX(model)
    out, inp = sys.stdout.buffer, sys.stdin.buffer

    def oku():
        bas = inp.read(4)
        if len(bas) < 4:
            raise EOFError
        n = struct.unpack(">I", bas)[0]
        return inp.read(n)

    def coz(veri, renk=True):
        return cv2.imdecode(np.frombuffer(veri, np.uint8), cv2.IMREAD_COLOR if renk else cv2.IMREAD_GRAYSCALE)

    zayif = []

    def tani(img):
        h, w = img.shape[:2]
        r = 640 / max(h, w)
        nw, nh = int(round(w * r)), int(round(h * r))
        kutu = np.full((640, 640, 3), 114, np.uint8)
        dx, dy = (640 - nw) // 2, (640 - nh) // 2
        kutu[dy:dy + nh, dx:dx + nw] = cv2.resize(img, (nw, nh))
        net.setInput(cv2.dnn.blobFromImage(kutu, 1 / 255.0, (640, 640), swapRB=True))
        o = net.forward()[0]
        ham = o[o[:, 4] > 0.15]
        o = o[o[:, 4] > 0.25]
        boxes, puan, sinif = [], [], []
        for row in o:
            c = int(np.argmax(row[5:]))
            p = float(row[4] * row[5 + c])
            if p < 0.3:
                continue
            cx, cy, bw, bh = row[:4]
            boxes.append([int((cx - bw / 2 - dx) / r), int((cy - bh / 2 - dy) / r), int(bw / r), int(bh / r)])
            puan.append(p)
            sinif.append(c)
        zayif.clear()   # %15-30 emin olunan araclar: uzakta, dallarin arkasinda park etmis araba (koy_canli.py)
        for row in ham:
            c = int(np.argmax(row[5:]))
            p = float(row[4] * row[5 + c])
            if COCO[c] in ("car", "truck", "bus") and p >= 0.15:
                cx, cy, bw, bh = row[:4]
                zayif.append({"s": COCO[c], "p": round(p, 2), "k": [int((cx - bw / 2 - dx) / r), int((cy - bh / 2 - dy) / r), int(bw / r), int(bh / r)]})
        zayif[:] = sorted(zayif, key=lambda x: -x["p"])[:12]
        return [{"s": COCO[sinif[int(i)]], "p": round(puan[int(i)], 2), "k": boxes[int(i)]}
                for i in (cv2.dnn.NMSBoxes(boxes, puan, 0.3, 0.45) if boxes else [])]

    def arac_olc(kare, kutular, esler, kay=0):
        """Park yerleri: kutunun icindeki ortanca renk ve ayni yerin eski karesine benzerligi (-1..1)."""
        img, r, b = coz(kare), [], []
        k8 = img[::8, ::8].astype(int)
        for k, e in zip(kutular, esler):
            if not k:
                r.append(None)
                b.append(None)
                continue
            x, y, w, h = [max(0, int(v)) for v in k]
            c = img[y + int(h * .35):y + max(1, int(h * .7)), x + int(w * .2):x + max(1, int(w * .8))].reshape(-1, 3)
            r.append([round(float(v)) for v in np.median(c, axis=0)] if len(c) else None)
            es = coz(e, False) if e else None
            if es is None or es.shape != img.shape[:2] or not len(c):
                b.append(None)
                continue
            gri, en = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), -1.0
            for dy in ((-kay, 0, kay) if kay else (0,)):       # kay: kamera birkac piksel oynamis olabilir (gece)
                for dx in ((-kay, 0, kay) if kay else (0,)):
                    q = gri[max(0, y + dy):y + dy + h, max(0, x + dx):x + dx + w]
                    p = es[y:y + q.shape[0], x:x + q.shape[1]]
                    q = q[:p.shape[0], :p.shape[1]]
                    p, q = [cv2.GaussianBlur(g, (5, 5), 0).astype(np.float32) for g in (p, q)]
                    p, q = p - p.mean(), q - q.mean()
                    en = max(en, float((p * q).mean() / (p.std() * q.std() + 1e-3)))
            b.append(round(en, 3))
        return {"r": r, "b": b, "doygun": round(float((k8.max(axis=2) - k8.min(axis=2)).mean()), 1), "isik": round(float(k8.mean()), 1)}

    def araba_tip(j, kutu, ornek):
        """Kutudaki arabanin kaba gorunusu (24x14 gri, ortalamasi cikmis) ve kayitli orneklere benzerligi (-1..1). Kutu biraz kayabilir:
        ornekle en iyi uyan kayma alinir. -> {"v": gorunus, "s": {ad: benzerlik}}"""
        g = cv2.cvtColor(coz(j), cv2.COLOR_BGR2GRAY)
        x, t, w, h = kutu
        g = cv2.GaussianBlur(g, (0, 0), max(0.1, w / 48))

        def parca(dx, dy, o):
            cx, cy, en, boy = x + w / 2 + dx * w, t + h / 2 + dy * h, w * o, h * o
            p = cv2.warpAffine(g, np.float32([[24 / en, 0, -(cx - en / 2) * 24 / en], [0, 14 / boy, -(cy - boy / 2) * 14 / boy]]), (24, 14)).astype(np.float32).ravel()
            p -= p.mean()
            return p / (float(np.linalg.norm(p)) + 1e-6)
        s = {}
        if ornek:
            P = np.array([parca(dx, dy, o) for dx in (-.08, -.04, 0, .04, .08) for dy in (-.08, 0, .08) for o in (.92, 1, 1.1)])
            s = {ad: round(float((P @ np.array(L, dtype=np.float32).T).max()), 3) for ad, L in ornek.items() if L}
        return {"v": [round(float(q), 4) for q in parca(0, 0, 1)], "s": s}

    def fark(j1, j2, kutu, maske=()):
        a, b = coz(j1, False), coz(j2, False)
        if a is None or b is None or a.shape != b.shape:
            return None
        if maske:   # gorulen buyuklerin kutulari hesaba katilmaz
            m = np.ones(a.shape, bool)
            for mx, my, mw, mh in maske:
                m[max(0, my):max(0, my + mh), max(0, mx):max(0, mx + mw)] = False
            a, b = cv2.GaussianBlur(a, (7, 7), 0), cv2.GaussianBlur(b, (7, 7), 0)
            d = (cv2.absdiff(a, b) > 25)[m]
            return round(float(d.mean()), 4) if d.size else None
        x, y, w, h = kutu
        x, y = max(0, x), max(0, y)
        a, b = a[y:y + h, x:x + w], b[y:y + h, x:x + w]
        if a.size == 0:
            return None
        a, b = cv2.GaussianBlur(a, (7, 7), 0), cv2.GaussianBlur(b, (7, 7), 0)
        return round(float((cv2.absdiff(a, b) > 25).mean()), 4)

    out.write(b'{"hazir": true}\n')
    out.flush()
    while True:
        try:
            ist = json.loads(oku())
            kareler = [oku() for _ in range(ist.get("n", 1))]
        except EOFError:
            return
        try:
            if ist.get("mod") == "bebek" and ist.get("alan"):   # Mert'in cizdigi besik alani: sadece kipirti olcumu
                img = coz(kareler[1], False)
                H, W = img.shape[:2]
                ax, ay, aw, ah = ist["alan"]
                k = [int(ax * W), int(ay * H), max(4, int(aw * W)), max(4, int(ah * H))]
                cevap = {"ok": [], "kutu": k, "alan": True, "kisa": fark(kareler[0], kareler[1], k),
                         "uzun": fark(kareler[2], kareler[1], k) if len(kareler) > 2 else None}
            elif ist.get("mod") == "bebek":   # alan yok: tum goruntu, gorulen insanlar (buyukler) cikarilir
                img = coz(kareler[1], ist.get("maske") is None)
                H, W = img.shape[:2]
                bulunan, maske = [], ist.get("maske")
                if maske is None:   # insan tanima her turda degil (islemci yorulmasin), maske tekrar kullanilir
                    bulunan, maske = tani(img), []
                    for x in bulunan:
                        mx, my, mw, mh = x["k"]
                        # Yakin cekimde bebegin kendisi "insan" diye bulunuyor ve kutusu goruntunun buyuk kismini
                        # kapliyor: o kutu cikarilirsa bebegin kipirtisi hic olculmez (Mert 2026-12-17). Sadece kucuk
                        # (uzaktaki) insanlar cikarilir.
                        if x["s"] == "person" and x["p"] >= 0.4 and mw * mh < 0.25 * W * H:
                            maske.append([int(mx - mw * .15), int(my - mh * .15), int(mw * 1.3), int(mh * 1.3)])
                tam = [0, 0, W, H]
                cevap = {"ok": bulunan, "kutu": tam, "kisi": len(maske), "maske": maske, "kisa": fark(kareler[0], kareler[1], tam, maske),
                         "uzun": fark(kareler[2], kareler[1], tam, maske) if len(kareler) > 2 else None}
            elif ist.get("mod") == "kutufark":   # tanınan kutularin icinde iki kare arasi degisim orani
                cevap = {"ok": [], "f": [fark(kareler[0], kareler[1], k) for k in ist.get("kutular", [])]}
            elif ist.get("mod") == "benzer":   # kutunun ici eski karelerde de ayni miydi (sandalyede asili ceket) -> her kutu icin en yuksek 0..1
                g = [cv2.GaussianBlur(coz(k, False), (0, 0), 1.5).astype(np.float32) for k in kareler]
                en = []
                for x, y, w, h in ist["kutular"]:
                    a = g[0][max(0, y):max(0, y + h), max(0, x):max(0, x + w)]
                    en.append(0 if min(a.shape) < 8 else max([round(float(cv2.matchTemplate(a, e[max(0, y):max(0, y + h), max(0, x):max(0, x + w)], cv2.TM_CCOEFF_NORMED)[0][0]), 3)
                                                              for e in g[1:] if e.shape == g[0].shape and a.std() > 3] or [0]))
                cevap = {"ok": [], "f": en}
            elif ist.get("mod") == "serit":   # gece garaj yolu: iki kare arasinda degisen yer -> [oran, yatay agirlik merkezi]
                g = [cv2.GaussianBlur(coz(k, False), (9, 9), 0).astype(np.float32) for k in kareler[:2]]
                H, W = g[0].shape[:2]
                x, y, w, h = ist["kutu"]
                a, b = (i[int(y * H):int((y + h) * H), int(x * W):int((x + w) * W)] for i in g)
                s = (np.abs(a - b) > 30).sum(axis=0).astype(float)
                cevap = {"ok": [], "n": round(float(s.sum() / a.size), 4), "x": round(float((s * np.arange(len(s))).sum() / max(1, s.sum()) / len(s)), 3)}
            elif ist.get("mod") == "renk":   # koy garaj kapisi (garaj_kapi.py)
                img, kay = coz(kareler[0]), None
                kutular = ist["kutular"]
                if len(kareler) > 1:   # kapinin bilinen yerinin karesi: kamera kaydiysa kutular da kayar
                    kay = kayma_olc(img, coz(kareler[1]), cv2, np)
                    if kay[2] >= ist.get("guven", 1) and abs(kay[0]) < 0.12 and abs(kay[1]) < 0.15:
                        kutular = [[min(1 - k[2], max(0, k[0] + kay[0])), min(1 - k[3], max(0, k[1] + kay[1])), k[2], k[3]] for k in kutular]
                    else:
                        kay = [0, 0, kay[2]]
                cevap = dict(renk_olc(img, kutular, np), ok=[], kay=kay)
            elif ist.get("mod") == "engel":   # sulama_engel.py: ilk kare simdiki, sonrakiler alan bosken cekilenler
                img = coz(kareler[0])
                ok = tani(img)
                cevap = dict(engel_olc(img, [coz(k) for k in kareler[1:]], ist["alan"], cv2, np, [x["k"] for x in ok if x["s"] in HAYVAN or x["s"] == "person"]), ok=ok, boy=[img.shape[1], img.shape[0]])
            elif ist.get("mod") == "arac":   # koy_canli.py: ilk kare simdiki, sonrakiler park yerlerinin eski kareleri
                esler, i = [], 1
                for var in ist["esler"]:
                    esler.append(kareler[i] if var else None)
                    i += bool(var)
                cevap = dict(arac_olc(kareler[0], ist["kutular"], esler, ist.get("kay", 0)), ok=[])
            elif ist.get("mod") == "araba_tip":   # koy_canli.py: beyaz araba ablanin mi babanin mi
                cevap = dict(araba_tip(kareler[0], ist["kutu"], ist.get("ornek") or {}), ok=[])
            else:
                cevap = {"ok": tani(coz(kareler[0]))}
                cevap["zayif"] = list(zayif)
        except Exception as e:  # noqa: BLE001
            cevap = {"hata": f"{e} [{ist.get('mod')}:{traceback.extract_tb(e.__traceback__)[-1].lineno}]"}
        out.write(json.dumps(cevap).encode() + b"\n")
        out.flush()


def jpeg_boy(k):
    """JPEG'in (en, boy) olcusu; bulunamazsa None."""
    i = 2
    while i + 9 < len(k) and k[i] == 0xFF:
        m = k[i + 1]
        if 0xC0 <= m <= 0xCF and m not in (0xC4, 0xC8, 0xCC):
            return struct.unpack(">HH", k[i + 5:i + 9])[::-1]
        i += 2 + struct.unpack(">H", k[i + 2:i + 4])[0]
    return None


# ---------------------------------------------------------------- Evim tarafi ------------------------------------
class Tanima:
    def __init__(self, veri_dir):
        self.veri_dir = veri_dir
        self.model = os.path.join(veri_dir, "yolov5n.onnx")
        self.p = None
        self.kilit = threading.Lock()
        self.hata = ""
        self.son_sure = None

    def _model_hazirla(self):
        if os.path.exists(self.model):
            return
        import hashlib
        import requests
        r = requests.get(MODEL_URL, timeout=120)
        r.raise_for_status()
        if hashlib.sha256(r.content).hexdigest() != MODEL_SHA:
            raise RuntimeError("model dosyası bozuk indi")
        os.makedirs(self.veri_dir, exist_ok=True)
        tmp = self.model + ".tmp"
        with open(tmp, "wb") as f:
            f.write(r.content)
        os.replace(tmp, self.model)

    def _baslat(self):
        self._model_hazirla()
        self.p = subprocess.Popen([sys.executable, os.path.abspath(__file__), "--isci", self.model],
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            os.setpriority(os.PRIO_PROCESS, self.p.pid, 10)   # Evim'in kendisi yavaslamasin
        except Exception:  # noqa: BLE001
            pass
        satir = self.p.stdout.readline()
        if not satir.startswith(b'{"hazir"'):
            err = (self.p.stderr.read() or b"").decode(errors="replace").strip().splitlines()
            self.p = None
            raise RuntimeError("tanıma başlatılamadı: " + (err[-1] if err else "bilinmiyor"))

    def tani(self, jpeg):
        """[{s: 'person', p: 0.8, k: [x, y, w, h]}, ...] ya da hata firlatir."""
        return self.istek({"mod": "tani"}, [jpeg])["ok"]

    def istek(self, ist, kareler):
        with self.kilit:
            for deneme in range(2):
                try:
                    if self.p is None or self.p.poll() is not None:
                        self._baslat()
                    t0 = time.time()
                    ist = dict(ist, n=len(kareler))
                    paket = json.dumps(ist).encode()
                    self.p.stdin.write(struct.pack(">I", len(paket)) + paket +
                                       b"".join(struct.pack(">I", len(k)) + k for k in kareler))
                    self.p.stdin.flush()
                    j = json.loads(self.p.stdout.readline() or b"{}")
                    self.son_sure = round(time.time() - t0, 2)
                    if "ok" in j:
                        self.hata = ""
                        return j
                    raise RuntimeError(j.get("hata") or "tanıma cevap vermedi")
                except Exception as e:  # noqa: BLE001
                    self.hata = str(e)
                    try:
                        if self.p:
                            self.p.kill()
                    except Exception:  # noqa: BLE001
                        pass
                    self.p = None
                    if deneme:
                        raise


def kare_al(url, adet=3, sure=30, atla=4, genislik=960):
    """Once Python ile parca parca (SurekliKare yolu); olmazsa eski ffmpeg yolu.
    2026-12-18: ffmpeg Tuya HLS'de ilk parcadan sonrasini acamiyor ("Unable to open resource") ve ilk parca kameranin
    siyah 'yukleniyor' goruntusu -> hep siyah kare geliyordu."""
    s = SurekliKare(lambda: url, tek_adres=True, genislik=genislik)
    s.baslat()
    bitis = time.time() + max(10, sure - 8)
    try:
        while time.time() < bitis:
            with s.kilit:
                k = [x[1] for x in s.kareler]
            if len(k) >= adet:
                return k[-adet:]
            if s.bitti:
                break
            time.sleep(0.5)
    finally:
        s.durdur()
    with s.kilit:
        k = [x[1] for x in s.kareler]
    if k:
        return k
    try:
        return _kare_al_ffmpeg(url, adet, 10, atla)
    except Exception as e:  # noqa: BLE001
        raise RuntimeError(f"parça yolu: {s.teshis()} · ffmpeg yolu: {e}"[:300])


def _kare_al_ffmpeg(url, adet=3, sure=30, atla=4):
    """Yayin adresinden 1 sn arayla `adet` JPEG kare (bellekte, diske yazilmaz).
    2026-12-18 (Mert'in denemesi): Tuya kamera yayin yeni acilinca ilk saniyelerde siyah "yukleniyor" karesi gonderiyor;
    ilk `atla` saniye atilir, yine de neredeyse bos (cok kucuk) kareler sayilmaz."""
    cmd = ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-threads", "2", "-rw_timeout", "15000000",
           "-i", url, "-an", "-ss", str(atla), "-vf", "fps=1,scale=960:-2", "-frames:v", str(adet + 3), "-q:v", "4",
           "-f", "image2pipe", "-vcodec", "mjpeg", "pipe:1"]
    r = subprocess.run(cmd, capture_output=True, timeout=sure)
    veri, kareler = r.stdout, []
    i = 0
    while True:
        a = veri.find(b"\xff\xd8", i)
        if a < 0:
            break
        b = veri.find(b"\xff\xd9", a)
        if b < 0:
            break
        kareler.append(veri[a:b + 2])
        i = b + 2
    if not kareler:
        raise RuntimeError((r.stderr or b"").decode(errors="replace").strip()[-200:] or "kare alınamadı")
    dolu = [k for k in kareler if len(k) > 7000]   # siyah/bos kare ~3-5 KB
    if not dolu:
        raise RuntimeError("kamera sadece boş/siyah kare gönderdi (yayın henüz açılmamış olabilir)")
    return dolu[-adet:]


class SurekliKare:
    """Bebek izleme icin salon kamerasi surekli acik (Mert 2026-12-17: 5 sn'de bir bak). Son 15 kare bellekte durur
    (diske yazilmaz).

    2026-12-18: ffmpeg'e HLS adresini dogrudan vermek Tuya'da calismadi (ilk kareden sonra "Unable to open resource",
    205 sn'de 36 KB). Artik oynatma listesini (m3u8) Python kendisi okur, her YENI parcayi (.ts) kendisi indirir ve
    ffmpeg'e sadece o parcanin ilk anahtar karesini cozdurur. Boylece her parcada (birkac saniyede bir) taze bir kare
    gelir, islemci az yorulur. Tuya adresi ~10 dk gecerli: 9 dk'da bir ya da hata gelince yeni adres alinir."""

    DONUK_SN = 25   # bu kadar sn yeni parca gelmezse yayin donmus sayilir

    def __init__(self, adres_al, tek_adres=False, genislik=960, ara=0):
        self.adres_al = adres_al
        self.ara = ara               # iki kare arasi en az kac sn (0 = her parca); aradaki parcalar indirilmez, cozulmez
        self.genislik = genislik
        self.tek_adres = tek_adres   # kare_al icin: adres bir kez denenir, bitince durur
        self.bitti = False
        self.kareler = []         # [(zaman, jpeg)]
        self.kilit = threading.Lock()
        self.calis = False
        self.hata = ""
        self.bayt = 0
        self.parca = 0
        self.kare_say = 0
        self.olcu = {"coz_sn": 0, "tam_coz": 0, "donuk": 0, "baglanti": 0}   # toplam cozme suresi; anahtar karesi bulunamayip tumu cozulen parca sayisi
        self.baglanti = time.time()
        self.p = None

    def teshis(self):
        s = f"{int(time.time() - self.baglanti)} sn, {self.parca} parça, {self.kare_say} kare, {self.bayt // 1024} KB"
        return (self.hata + f" ({s})") if self.hata else (f"çalışıyor ({s})" if self.kare_say else f"yayın bekleniyor ({s})")

    def baslat(self):
        if self.calis:
            return
        self.calis = True
        threading.Thread(target=self._dongu, daemon=True).start()

    def durdur(self):
        self.calis = False
        with self.kilit:
            self.kareler = []

    @staticmethod
    def _liste(metin, taban):
        """m3u8 -> (alt_listeler [(bant, url)], parcalar [(sira, url, anahtar, map)], hedef_sure)"""
        from urllib.parse import urljoin
        alt, parcalar, sira, hedef = [], [], 0, 4.0
        anahtar, harita, bant = None, None, None
        satirlar = [s.strip() for s in metin.splitlines() if s.strip()]
        for s in satirlar:
            if s.startswith("#EXT-X-MEDIA-SEQUENCE:"):
                sira = int(s.split(":", 1)[1])
            elif s.startswith("#EXT-X-TARGETDURATION:"):
                hedef = float(s.split(":", 1)[1])
            elif s.startswith("#EXT-X-STREAM-INF:"):
                import re
                m = re.search(r"BANDWIDTH=(\d+)", s)
                bant = int(m.group(1)) if m else 0
            elif s.startswith("#EXT-X-KEY:"):
                anahtar = _ozellik(s, taban)
            elif s.startswith("#EXT-X-MAP:"):
                harita = _ozellik(s, taban).get("URI")
            elif not s.startswith("#"):
                if bant is not None:
                    alt.append((bant, urljoin(taban, s)))
                    bant = None
                else:
                    parcalar.append((sira, urljoin(taban, s), anahtar, harita))
                    sira += 1
        return alt, parcalar, hedef

    def _indir(self, oturum, url):
        r = oturum.get(url, timeout=15)
        if r.status_code != 200:
            raise RuntimeError(f"HTTP {r.status_code}")
        self.bayt += len(r.content)
        return r.content

    def _coz(self, veri):
        """Parcanin ilk anahtar karesi -> JPEG (yoksa tum parca cozulur, son kare)."""
        t0 = time.time()
        for ek in (["-skip_frame", "nokey"], []):
            if not ek:
                self.olcu["tam_coz"] += 1
            cmd = ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-threads", "2"] + ek + [
                "-i", "pipe:0", "-an", "-vf", f"scale={self.genislik}:-2", "-q:v", "4" if self.genislik <= 960 else "2", "-f", "image2pipe",
                "-vcodec", "mjpeg", "pipe:1"] + (["-frames:v", "1"] if ek else [])
            self.p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            try:
                os.setpriority(os.PRIO_PROCESS, self.p.pid, 5)
            except Exception:  # noqa: BLE001
                pass
            try:
                out, err = self.p.communicate(veri, timeout=25)
            except subprocess.TimeoutExpired:
                self.p.kill()
                out, err = self.p.communicate()
            self.olcu["coz_sn"] = round(self.olcu["coz_sn"] + time.time() - t0, 1)
            t0 = time.time()
            son = out.rfind(b"\xff\xd8")
            if son >= 0 and out.find(b"\xff\xd9", son) > 0:
                return out[son:out.find(b"\xff\xd9", son) + 2]
            self.ffmpeg_son = (err or b"").decode(errors="replace").strip()[-150:]
        raise RuntimeError("parçadan kare çıkmadı" + (f": {self.ffmpeg_son}" if self.ffmpeg_son else ""))

    def _dongu(self):
        import requests
        self.ffmpeg_son = ""
        while self.calis:
            t0 = time.time()
            self.baglanti = t0
            self.olcu["baglanti"] += 1
            oturum = requests.Session()
            anahtarlar = {}
            son_sira = None
            son_kare = 0
            son_yeni = time.time()   # listede en son yeni parca gorulen an
            hata_say = 0
            try:
                url = self.adres_al()
                if not url:
                    raise RuntimeError("kamera adresi gelmedi")
                while self.calis and time.time() - t0 < 540 and hata_say < 4:
                    try:
                        r = oturum.get(url, timeout=15)
                        if r.status_code != 200:
                            raise RuntimeError(f"liste HTTP {r.status_code}")
                        alt, parcalar, hedef = self._liste(r.text, r.url)
                        if alt and not parcalar:   # ana liste: en dusuk bant genisligi (laptop az cozsun)
                            url = sorted(alt)[0][1]
                            continue
                        if not parcalar:
                            raise RuntimeError("listede parça yok")
                        yeni = [p for p in parcalar if son_sira is None or p[0] > son_sira]
                        if son_sira is None or (yeni and yeni[0][0] > son_sira + 3):
                            yeni = yeni[-3:] if self.tek_adres else yeni[-1:]   # ilk acilista ya da cok geride kaldiysak: sadece en son parca
                        if yeni:
                            son_yeni = time.time()
                        elif not self.tek_adres and time.time() - son_yeni > self.DONUK_SN:
                            # 2026-12-25: Tuya listesi hata vermeden donabiliyor; 9 dk'yi beklemeden yeni adres al
                            self.olcu["donuk"] += 1
                            break
                        if self.ara and yeni:
                            if time.time() - son_kare < self.ara:
                                time.sleep(max(1.0, min(hedef / 2, 4.0)))
                                continue
                            yeni = yeni[-1:]
                        for sira, purl, anahtar, harita in yeni:
                            veri = self._indir(oturum, purl)
                            if anahtar and anahtar.get("METHOD", "NONE") != "NONE":
                                veri = self._sifre_coz(oturum, veri, anahtar, sira, anahtarlar)
                            if harita:
                                if harita not in anahtarlar:
                                    anahtarlar[harita] = self._indir(oturum, harita)
                                veri = anahtarlar[harita] + veri
                            self.parca += 1
                            son_sira = sira
                            jpg = self._coz(veri)
                            if len(jpg) < (7000 if self.genislik <= 960 else 40000):
                                continue   # siyah "yukleniyor" karesi
                            self.kare_say += 1
                            son_kare = time.time()
                            with self.kilit:
                                self.kareler = (self.kareler + [(time.time(), jpg)])[-15:]
                            self.hata = ""
                            hata_say = 0
                        time.sleep(max(1.0, min(hedef / 2, 4.0)))
                    except Exception as e:  # noqa: BLE001
                        hata_say += 1
                        self.hata = str(e)[:150]
                        time.sleep(2)
            except Exception as e:  # noqa: BLE001
                self.hata = str(e)[:150]
            if self.tek_adres:
                self.bitti = True
                return
            if self.calis and time.time() - t0 < 60:
                time.sleep(10)

    def _sifre_coz(self, oturum, veri, anahtar, sira, onbellek):
        if anahtar.get("METHOD") != "AES-128":
            raise RuntimeError(f"şifre türü desteklenmiyor: {anahtar.get('METHOD')}")
        from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
        uri = anahtar.get("URI")
        if uri not in onbellek:
            onbellek[uri] = self._indir(oturum, uri)
        iv = anahtar.get("IV")
        iv = bytes.fromhex(iv[2:] if iv.lower().startswith("0x") else iv) if iv else sira.to_bytes(16, "big")
        d = Cipher(algorithms.AES(onbellek[uri]), modes.CBC(iv)).decryptor()
        acik = d.update(veri) + d.finalize()
        return acik[:-acik[-1]] if acik and 1 <= acik[-1] <= 16 else acik

    def al(self, once=0):
        """Su anki kare ve ~once sn onceki kare."""
        with self.kilit:
            k = list(self.kareler)
        if not k or time.time() - k[-1][0] > 20:
            return None, None
        son = k[-1]
        eski = next((x for x in reversed(k) if son[0] - x[0] >= once), k[0])
        return son[1], eski[1]


def _son_tam_kare(veri, bas):
    """MPEG-TS parcasindaki en son bitmis tam (anahtar) karenin paketleri; basina dosyanin tablo paketleri eklenir.
    Goruntu ilk akistir (pid 256). Laptop yavas: butun kareler yerine tek kare cozulur."""
    video = [i for i in range(0, len(veri) - 187, 188) if veri[i] == 0x47 and ((veri[i + 1] & 0x1F) << 8 | veri[i + 2]) == 256 and veri[i + 1] & 0x40]
    for n in range(len(video) - 2, -1, -1):       # sonuncusu yarim olabilir
        i = video[n]
        if veri[i + 3] & 0x20 and veri[i + 4] and veri[i + 5] & 0x40:      # rastgele erisim isareti
            return bas + veri[i:video[n + 1] + 188]
    return None


def kuyruk_kare(yol, genislik=960):
    """Yazilmakta olan .ts kaydin sonundaki en yeni tam kare -> JPEG (yoksa None)."""
    boy = os.path.getsize(yol)
    with open(yol, "rb") as f:
        bas = f.read(188 * 3)          # tablolar (PAT, SDT, PMT)
        for n in (1500000, 5000000):   # tam kareler birkac saniyede bir gelir
            f.seek(max(0, boy - n) // 188 * 188)
            veri = _son_tam_kare(f.read(), bas)
            if veri or n >= boy:
                break
    if not veri:
        return None
    p = subprocess.Popen(["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-threads", "2", "-skip_loop_filter", "all", "-f", "mpegts",
                          "-i", "pipe:0", "-an", "-frames:v", "1", "-vf", f"scale={genislik}:-2:flags=fast_bilinear", "-q:v", "4", "-f", "image2pipe",
                          "-vcodec", "mjpeg", "pipe:1"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    try:
        os.setpriority(os.PRIO_PROCESS, p.pid, 5)
    except Exception:  # noqa: BLE001
        pass
    try:
        out = p.communicate(veri, timeout=25)[0]
    except subprocess.TimeoutExpired:
        p.kill()
        out = p.communicate()[0]
    return out if out[:3] == b"\xff\xd8\xff" else None


class KuyrukKare(SurekliKare):
    """Xiaomi kameralari (Mert 2026-12-29): kare, laptopun o an yazdigi kaydin sonundan okunur. Kameraya ve koy
    internetine ikinci bir yuk binmez; kayit yoksa kare de yok."""

    def __init__(self, yol_al, ara=6):
        super().__init__(lambda: None, ara=ara)
        self.yol_al = yol_al

    def _dongu(self):
        son_boy = None
        while self.calis:
            t0 = time.time()
            try:
                yol = self.yol_al()
                boy = (yol, os.path.getsize(yol)) if yol else None
                if not yol:
                    self.hata = "kayıt bekleniyor"
                elif boy != son_boy and boy[1] > 200000:
                    son_boy = boy
                    jpg = kuyruk_kare(yol, self.genislik)
                    self.parca += 1
                    if jpg:
                        self.kare_say += 1
                        self.hata = ""
                        with self.kilit:
                            self.kareler = (self.kareler + [(time.time(), jpg)])[-15:]
                    self.olcu["coz_sn"] = round(self.olcu["coz_sn"] + time.time() - t0, 1)
            except Exception as e:  # noqa: BLE001
                self.hata = str(e)[:150]
            time.sleep(1)
            while self.calis and time.time() - t0 < (self.ara or 6):   # ara kisalirsa hemen uyar
                time.sleep(0.5)


def _ozellik(satir, taban):
    """#EXT-X-KEY:METHOD=AES-128,URI="..." -> sozluk (URI tam adres)."""
    import re
    from urllib.parse import urljoin
    d = {}
    for m in re.finditer(r'([A-Z0-9-]+)=("([^"]*)"|[^,]*)', satir.split(":", 1)[1]):
        d[m.group(1)] = m.group(3) if m.group(3) is not None else m.group(2)
    if "URI" in d:
        d["URI"] = urljoin(taban, d["URI"])
    return d


class KameraIzci:
    """Arka plan dongusu. app.py verir: kameralar() -> [(id, ad, salon_mi)], son_hareket(id) -> epoch,
    adres(id) -> yayin url, bildir(baslik, metin, etiket), acik(anahtar) -> bool, saat() -> 'HH:MM'."""
    # hareket bildirimi beklemeden surekli izlenen kameralar: ad -> kac sn'de bir bakilir.
    # Mert 2026-12-18: bahce. Mert 2026-12-25: kumes de (kameranin kendi hareket algilamasi kapali).
    SUREKLI = {"bahce": 5, "kumes": 5}
    KUMES_SINIF = ("person",)   # Mert 2026-12-25: kumeste sadece insan yazilsin/bildirilsin, tavuklar hic yazilmasin
    @classmethod
    def sadece_insan(cls, ad, kuyrukta):
        """Kumes (Tuya) ve guvercin kamerasinda kuslar hic yazilmaz."""
        a = _ascii(ad)
        return "guvercin" in a or ("kumes" in a and not kuyrukta)

    KUYRUK_ARA = 20        # Xiaomi kameralari kac sn'de bir (2026-12-29: 6-8 sn'de laptop %78 calisip 90 dereceye cikti); biri varken 3
    KUYRUK_YAVAS = {"guvercin": 45}   # Mert 2027-01-01: bakan kisi dakikalarca kalir, kuslar hep kipirdar; laptop yorulmasin
    SICAK = 84             # bu derecenin ustunde iki kat seyrek
    DEGISIM = 0.001       # karenin bu kadari bile degismediyse YOLO calistirilmaz
    KUS_ARA = 600          # cimlerde tavuk hep var: listeye en fazla 10 dk'da bir
    BEBEK_ARALIK = 5       # Mert 2026-12-17: 5 sn'de bir
    UYKU_SN = 120          # 2 dk kipirdamazsa uyudu (Mert)
    HAREKET_ORAN = 0.02    # besik alaninda piksellerin %2'si degisirse hareket
    ESIK_ALT = 0.004       # kipirti esigi en az %0,4 (asagida tabana gore uyarlanir)
    HAREKET_ORAN_TAM = 0.012   # tum goruntude (alan cizilmediyse) %1,2 (Mert 2026-12-17: uyurken %0,4 olculdu)

    sus = None      # sus(sinif) -> True: bu sinifin bildirimi su an gitmesin

    def __init__(self, tanima, kameralar, son_hareket, adres, bildir, acik, saat, alan=lambda: None):
        self.alan = alan      # besik alani [x, y, w, h] (0-1) ya da None
        self.t = tanima
        self.kameralar, self.son_hareket, self.adres = kameralar, son_hareket, adres
        self.bildir, self.acik, self.saat = bildir, acik, saat
        self.gorulen = {}       # cam id -> son bakilan hareket zamani
        self.son_analiz = {}    # cam id -> epoch
        self.son_bildirim = {}  # (cam, sinif) -> epoch
        self.bakis_hata = {}     # kamera adi -> son hareket analizi hatasi
        self.surekli = {}        # cam id -> SurekliKare (hareket beklemeden izlenen kameralar)
        self.eski_kare = {}      # cam id -> [(t, kare)]: 6-25 dk onceki goruntuler, duran esya insan sayilmasin
        self.son_sk = {}         # cam id -> (son bakis, son kare, son 3 tanima)
        self.surekli_durum = {}  # kamera adi -> {t, not, gordu}
        self.park = {}          # cam id -> [(kutu, zaman)] gorulen araclar (park etmis arac tekrar bildirilmez)
        self.olaylar = []       # son 20 tanima (durum sayfasi icin)
        self.olay_cb = None     # fn(cid, ad, {sinif: puan}, kare): kalici olay kaydi (app.py)
        self.gorus_cb = None    # fn(cid, ad, insan, belki): surekli izlenen kameranin her bakisi (kumes gece isigi)
        self.kumes_ham = []
        self.esik_cb = None     # fn(cid, ad, x): bu bulgu icin kac puan yeter (yoksa ESIK); kumeste uzaktaki insan icin
        self.zayif = []
        self.yanlis_cb = None   # fn(cid, sinif, puan, kutu 0-1) -> True: mudurun ogrettigi yanlis (tanima_duzelt.py), sayilmaz
        self.kare_cb = None     # fn(cid, ad, kare, tanima sonucu): surekli izlenen kameranin her yeni karesi (garaj kapisi)
        self.kuyruk = {}        # cam id -> fn() -> yazilan kayit dosyasi (Xiaomi kameralari); app.py doldurur
        self.son_kus = {}
        self.sicaklik = lambda: None   # app.py: laptopun derecesi
        self.ara_cb = None      # fn(ad, sn) -> sn: bakis araligi (gece kumese daha sik bakilir)
        self.bebek = {"durum": "kapalı", "kamera": None, "sakin_bas": None, "son_kare": None, "son_kutu": None,
                      "kayip": 0, "hareket": 0, "son": None, "olcum": None, "not": ""}
        self.son_bebek = 0
        self.akis = None
        self.maske = None
        self.maske_t = 0
        self.son_goruntu = (0, None)   # besik alani cizimi icin son bakilan kare (sadece bellekte)
        self.sakin_olc = []   # bebek sakinken olculen kipirtilar (esik buna gore)

    def baslat(self):
        threading.Thread(target=self._dongu, daemon=True).start()
        threading.Thread(target=self._bebek_dongu, daemon=True).start()
        threading.Thread(target=self._surekli_dongu, daemon=True).start()

    def _bebek_dongu(self):
        time.sleep(20)
        while True:
            try:
                self._bebek_kontrol()
            except Exception as e:  # noqa: BLE001
                self.bebek["not"] = str(e)[:160]
            time.sleep(1)

    def _dongu(self):
        time.sleep(20)
        while True:
            try:
                self._tur()
            except Exception as e:  # noqa: BLE001
                self.t.hata = f"döngü: {e}"
            time.sleep(3)

    def _tur(self):
        now = time.time()
        kams = self.kameralar()
        if self.acik("kamera_tanima"):
            for cid, ad, salon in kams:
                if salon or cid in self.surekli:
                    continue
                h = self.son_hareket(cid) or 0
                eski = self.gorulen.get(cid)
                self.gorulen[cid] = h
                if eski is None or h <= eski or now - h > 120:
                    continue
                if now - self.son_analiz.get(cid, 0) < 60:
                    continue
                self.son_analiz[cid] = now
                try:
                    self._hareket_analiz(cid, ad)
                    self.bakis_hata.pop(ad, None)
                except Exception as e:  # noqa: BLE001
                    self.t.hata = f"{ad}: {e}"
                    self.bakis_hata[ad] = f"{self.saat()} {e}"[:200]   # t.hata sonraki basarili tanimada siliniyor

    def _bebek_kontrol(self):
        now = time.time()
        b = self.bebek
        if not self.acik("bebek_izleme"):
            if self.akis:
                self.akis.durdur()
                self.akis = None
            b.update(durum="kapalı", sakin_bas=None, son_kare=None, son_kutu=None, kayip=0, hareket=0, olcum=None)
            return
        salon = next(((c, a) for c, a, s in self.kameralar() if s), None)
        if not salon:
            b.update(durum="kamera yok", kamera=None)
            return
        b["kamera"] = salon[1]
        if b["durum"] in ("kapalı", "kamera yok"):
            b["durum"] = "bakılıyor"
        if self.akis is None:
            cid = salon[0]
            self.akis = SurekliKare(lambda: self.adres(cid))
            self.akis.baslama = time.time()
            self.akis.baslat()
        if now - self.son_bebek >= self.BEBEK_ARALIK:
            son, eski = self.akis.al(1)
            if son is not None and son == eski:
                return   # yeni parca henuz gelmedi: ayni kareyi kendisiyle karsilastirma
            if son is None and time.time() - self.akis.baslama > 60:
                if now - self.son_bebek < 15:
                    return   # tek tek yol yavas ve her seferinde yeni Tuya adresi alir: en fazla 15 sn'de bir
                # surekli yayin kare vermiyorsa eski yol: her turda kisa bir baglanti (yavas ama calisiyordu)
                try:
                    k = kare_al(self.adres(salon[0]), 2, sure=35)
                    son, eski = k[-1], k[0]
                    b["yol"] = "tek tek (sürekli yayın: " + self.akis.teshis() + ")"
                except Exception as e:  # noqa: BLE001
                    b["not"] = f"görüntü alınamadı: {e}; sürekli yayın: {self.akis.teshis()}"[:300]
                    self.son_bebek = now
                    return
            elif son is None:
                b["not"] = self.akis.teshis()
                return
            else:
                b["yol"] = "sürekli"
            self.son_bebek = now
            self._bebek_tur(son, eski, now)
            b["not"] = ""

    KUTU_HAREKET = 0.02   # kutunun en az %2'si degismeli (yerinde duran bir seyi insan sanmasin, Mert 2026-12-18)

    def _hareketli(self, eski, son, liste):
        """Tanimalar sadece kutusunun icinde hareket varsa sayilir (gece IR'da sabit nesneler insan sanildi).
        2026-12-19 (Mert: "araba yok, araba goruldu bildirimi geliyor"): araclar da artik ayni kurala tabi; park etmis
        ya da yanlis taninan duran arac bildirilmez, gelen/giden (hareket eden) arac bildirilir."""
        if not liste or eski is None:
            return []
        try:
            f = self.t.istek({"mod": "kutufark", "kutular": [x["k"] for x in liste]}, [eski, son]).get("f") or []
        except Exception:  # noqa: BLE001
            return []
        out = []
        for x, d in zip(liste, f):
            x["hareket"] = d
            if d is not None and d >= self.KUTU_HAREKET:
                out.append(x)
        return out

    ESYA = 0.88          # gercek insanlarda en cok 0,55; asili cekette 0,95 (29-31 Aralik kareleri)

    def _esya_ele(self, cid, kare, liste, now):
        """Mert 2026-12-31: "bahcede kisi goruyo ama kimse yok": sandalyeye asili ceket, golge oynayinca insan sayildi.
        Kutunun ici 6-25 dakika once de aynen boyleyse orada duran bir esyadir, sayilmaz."""
        L = [(t, k) for t, k in self.eski_kare.get(cid, []) if now - t < 1500]
        if not L or now - L[-1][0] >= 300:
            L.append((now, kare))
        self.eski_kare[cid] = L[-6:]
        canli = [x for x in liste if x["s"] in ("person", "cat", "dog")]
        eski = [k for t, k in L if now - t >= 360]
        if not canli or not eski:
            return liste
        try:
            f = self.t.istek({"mod": "benzer", "kutular": [x["k"] for x in canli]}, [kare] + eski).get("f") or []
        except Exception:  # noqa: BLE001
            return liste
        esya = [id(x) for x, b in zip(canli, f) if b >= self.ESYA]
        return [x for x in liste if id(x) not in esya]

    def _yanlis_ele(self, cid, kare, liste):
        """Bulgulara 0-1 kutuyu (o) ekler, mudurun yanlis diye ogrettiklerini cikarir."""
        b = jpeg_boy(kare) if liste else None
        if not b:
            return liste
        out = []
        for x in liste:
            x["o"] = [round(v / b[i % 2], 4) for i, v in enumerate(x["k"])]
            if not (self.yanlis_cb and self.yanlis_cb(cid, x["s"], x["p"], x["o"])):
                out.append(x)
        return out

    def _hareket_analiz(self, cid, ad):
        kareler = kare_al(self.adres(cid), 3, sure=40)
        listeler = []
        for i, k in enumerate(kareler):
            liste = [x for x in self._yanlis_ele(cid, k, self.t.tani(k)) if x["s"] in ESIK]
            listeler.append(self._hareketli(kareler[0] if i else None, k, liste))
        en_iyi = max(range(len(kareler)), key=lambda i: max([x["p"] for x in listeler[i]] or [0]))
        self._degerlendir(cid, ad, listeler, kare=kareler[en_iyi])

    def _degerlendir(self, cid, ad, listeler, kaydet=True, kare=None):
        """listeler: her kare icin tani() sonucu. Bulunanlari bildirir, {sinif: puan} doner."""
        bulunan, araclar, self.yerler = {}, [], {}
        kumes = self.sadece_insan(ad, cid in self.kuyruk)
        for liste in listeler:
            for x in liste:
                if x["s"] in ESIK and x["p"] >= x.get("esik", ESIK[x["s"]]):
                    if kumes and x["s"] not in self.KUMES_SINIF:
                        continue
                    if x["s"] == "bird" and "kanarya" in _ascii(ad):   # kafeste kus hep var (Mert 2026-12-18)
                        continue
                    if x["s"] == "bird" and cid in self.kuyruk:
                        if time.time() - self.son_kus.get(cid, 0) < self.KUS_ARA:
                            continue
                        self.son_kus[cid] = time.time()
                    if x["s"] in ARAC:
                        araclar.append(x)
                        continue
                    if x.get("o") and x["p"] >= bulunan.get(x["s"], 0):
                        self.yerler[x["s"]] = x["o"]      # en emin gorulenin yeri; olay kaydina yazilir
                    bulunan[x["s"]] = max(bulunan.get(x["s"], 0), x["p"])
        # Park etmis arac her harekette tekrar bildirilmesin: ayni yerde (kutu ortusuyor) daha once gorulen arac sayilmaz.
        # Yeni gelen / yer degistiren arac bildirilir. Hafiza 12 saat.
        now = time.time()
        eski = [e for e in self.park.get(cid, []) if now - e[1] < 43200]
        for x in araclar:
            if not any(_ortusme(x["k"], e[0]) > 0.5 for e in eski):
                bulunan[x["s"]] = max(bulunan.get(x["s"], 0), x["p"])
        for x in araclar:
            eski = [e for e in eski if _ortusme(x["k"], e[0]) <= 0.5] + [(x["k"], now)]
        self.park[cid] = eski[-20:]
        if kaydet or bulunan:
            self.olaylar = ([{"t": int(time.time()), "kamera": ad, "bulunan": bulunan}] + self.olaylar)[:20]
        if bulunan and self.olay_cb:   # Mert 2026-12-22: telefonda "kamera olaylari" listesi (kayittan o aralik izlenir)
            try:
                self.olay_cb(cid, ad, dict(bulunan), kare, yer=dict(self.yerler))
            except Exception:  # noqa: BLE001
                pass
        for s, p in bulunan.items():
            if "guvercin" in _ascii(ad):   # Mert 2027-01-01: bildirim istemiyor, sadece "en son bakildi" yazisi
                break
            if not self.acik("kamera_bildirim"):   # Mert 2026-12-27: bildirim kapaliyken olay ve rapor surer
                break
            if s == "bird" and cid in self.kuyruk:   # tavuk sadece olay listesine yazilir, telefon surekli otmesin
                continue
            if time.time() - self.son_bildirim.get((cid, s), 0) < 600:
                continue
            if self.sus and self.sus(s):      # Mert 2027-01-01: kendisi koydeyken insan bildirimi gelmesin (olay ve rapor yukarida yazildi)
                continue
            self.son_bildirim[(cid, s)] = time.time()
            self.bildir(f"{ad}: {ADLAR[s]} görüldü", f"{self.saat()} · %{int(p * 100)} emin",
                        f"tanima-{cid}-{s}")
        return bulunan

    def _surekli_dongu(self):
        time.sleep(30)
        while True:
            try:
                self._surekli_tur()
            except Exception as e:  # noqa: BLE001
                self.t.hata = f"sürekli izleme: {e}"[:160]
            time.sleep(1)

    def _surekli_tur(self):
        """SUREKLI'deki kameralar (bahce, kumes) hareket bildirimi beklenmeden izlenir.
        Tek karede yanlis tanima olmasin diye: ayni sey son 3 bakista 2 kez ya da tek seferde cok emin (+%20) gorulmeli."""
        kams = []
        if self.acik("kamera_tanima"):
            for c, a, salon in self.kameralar():
                sn = self.KUYRUK_ARA if c in self.kuyruk else next((v for w, v in self.SUREKLI.items() if w in _ascii(a)), None)
                if sn and self.ara_cb and c not in self.kuyruk:
                    sn = self.ara_cb(a, sn)
                if sn and not salon:
                    kams.append((c, a, sn))
        for cid in list(self.surekli):
            if cid not in [k[0] for k in kams]:
                self.surekli.pop(cid).durdur()
        now = time.time()
        for cid, ad, aralik in kams:
            kumes, kuy = "kumes" in _ascii(ad) and cid not in self.kuyruk, self.kuyruk.get(cid)
            if cid not in self.surekli:
                sk = KuyrukKare(kuy, self.KUYRUK_ARA) if kuy else SurekliKare(lambda c=cid: self.adres(c), ara=aralik - 2 if aralik > 5 else 0)
                sk.baslat()
                self.surekli[cid] = sk
                self.son_sk[cid] = (0, None, [])
            sk = self.surekli[cid]
            t_son, k_son, gecmis = self.son_sk[cid]
            guv = "guvercin" in _ascii(ad)
            tara = next((v for w, v in self.KUYRUK_YAVAS.items() if w in _ascii(ad)), self.KUYRUK_ARA)
            if kuy:   # az once kipirdayan bir sey goruldu ama tek bakista emin olunamadi: hemen tekrar bak
                sk.ara = aralik = (10 if guv else 3) if any(gecmis[-2:]) else tara * (2 if (self.sicaklik() or 0) >= self.SICAK else 1)
            else:
                sk.ara = aralik - 2 if aralik > 5 else 0
            if now - t_son < aralik:
                continue
            kare, _ = sk.al(0)
            if kare is None or kare is k_son:
                self.surekli_durum[ad] = {"t": int(now), "not": sk.teshis()}
                continue
            if kuy and k_son is not None:   # bos goruntude islemci harcama (ustteki saat yazisi haric)
                f = (self.t.istek({"mod": "kutufark", "kutular": [[0, 45, 9999, 9999]]}, [k_son, kare]).get("f") or [None])[0]
                if f is not None and f < self.DEGISIM:
                    self.son_sk[cid] = (now, kare, (gecmis + [[]])[-3:])
                    self.surekli_durum[ad] = {"t": int(now), "not": "", "gordu": [], "duran": [], "degisim": f}
                    self.son_analiz[cid] = now
                    continue
            cevap = self.t.istek({"mod": "tani"}, [kare])
            hepsi = self._yanlis_ele(cid, kare, cevap["ok"])
            self.zayif = cevap.get("zayif") or []   # kare_cb okur
            if self.kare_cb:
                try:
                    self.kare_cb(cid, ad, kare, hepsi)
                    if str(self.t.hata or "").startswith("garaj kapısı"):   # tek bozuk kareydi: hata yazisi kalmasin
                        self.t.hata = ""
                except Exception as e:  # noqa: BLE001
                    yer = " < ".join(f"{os.path.basename(q.filename)}:{q.lineno}" for q in reversed(traceback.extract_tb(e.__traceback__)[-3:]))
                    self.t.hata = f"garaj kapısı: {ad}: {e} ({yer})"[:240]
            for x in hepsi:
                x["esik"] = (self.esik_cb and self.esik_cb(cid, ad, x)) or ESIK.get(x["s"], 9)
            liste = [x for x in hepsi if x["p"] >= x["esik"]
                     and (not (kumes or guv) or x["s"] in self.KUMES_SINIF)]
            ham = sorted({x["s"] for x in liste})
            uzak = [x for x in liste if x["esik"] < ESIK.get(x["s"], 0)]
            liste = self._esya_ele(cid, kare, self._hareketli(k_son, kare, liste), now)
            onceki = gecmis[-2:]
            gecmis = (gecmis + [liste])[-3:]
            self.son_sk[cid] = (now, kare, gecmis)
            onayli = []
            for x in liste:
                kac = sum(1 for g in gecmis if any(y["s"] == x["s"] for y in g))
                if kac >= 2 or x["p"] >= ESIK[x["s"]] + 0.2:
                    onayli.append(x)
            # uzaktaki insan kapinin yaninda durup calisiyor olabilir: az once kipirdadigi goruldu ve hala oradaysa yeter.
            # Oradan 5-10 saniyede geciliyor (ikinci bakisa kalmiyor): kipirdayan ve %55'ten emin olunan tek bakis da yeter.
            onayli += [x for x in uzak if x not in onayli and (any(y["s"] == x["s"] for g in onceki for y in g)
                                                              or (x in liste and x["p"] >= 0.55))]
            if kumes:   # rapor/teshis: son insan benzeri bulgular (kutu ve puan), sayilmayanlar da
                self.kumes_ham = (self.kumes_ham + [[int(now), x["p"], x["k"], x.get("hareket"), x in onayli]
                                                    for x in hepsi if x["s"] == "person"])[-40:]
            self.surekli_durum[ad] = {"t": int(now), "not": "", "gordu": sorted({x["s"] for x in liste}),
                                      "duran": [k for k in ham if k not in {x["s"] for x in liste}]}
            self.son_analiz[cid] = now
            if self.gorus_cb:
                try:
                    self.gorus_cb(cid, ad, any(x["s"] == "person" for x in onayli),
                                  any(x["s"] == "person" and x["p"] >= 0.45 for x in hepsi))
                except Exception as e:  # noqa: BLE001
                    self.t.hata = f"kümes ışığı: {e}"[:160]
            if onayli:
                self._degerlendir(cid, ad, [onayli], kaydet=False, kare=kare)

    def _bebek_tur(self, son, eski, now):
        b = self.bebek
        gonder = [eski, son] + ([b["son_kare"]] if b["son_kare"] else [])
        alan = self.alan()
        maske = []   # Mert 2026-12-17: "sadece harekete bak, insan ayirt etme" -> insan tanima yok, tum goruntu
        j = self.t.istek({"mod": "bebek", "alan": alan, "maske": maske}, gonder)
        if maske is None and j.get("maske") is not None:
            self.maske, self.maske_t = j["maske"], now
        if not j.get("kutu"):
            b["olcum"] = None
            return
        kutu, kisa, uzun = j["kutu"], j.get("kisa"), j.get("uzun")
        b["son_kare"], b["son_kutu"] = son, kutu
        self.son_goruntu = (time.time(), son)
        b["olcum"] = {"kisa": kisa, "uzun": uzun, "kisi": j.get("kisi"), "alan": bool(alan)}
        # Mert 2026-12-17: "en ufak bir kipirtida bildir". Esik sabit degil: bebek sakinken olculen degerlerin ortancasi
        # (nefes, kamera karincalanmasi) + biraz pay. Uyurken %0,4-0,5 olculdu -> esik ~%0,8-0,9.
        olc = max(x for x in (kisa, uzun, 0) if x is not None)
        taban = sorted(self.sakin_olc)[len(self.sakin_olc) // 2] if len(self.sakin_olc) >= 5 else 0.005
        esik = max(self.ESIK_ALT, taban * 1.6, taban + 0.003)
        if alan:
            esik = max(esik, 0.01)
        esik = min(esik, 0.012)   # sinir kendi kendine yukselip uyanmayi kacirmasin (2026-12-18)
        b["olcum"]["esik"] = round(esik, 4)
        hareket = olc > esik
        if hareket:
            b["hareket"] += 1
            sakindi = b["durum"] in ("sakin", "uyuyor") and b["sakin_bas"] is not None and now - b["sakin_bas"] >= 15
            uyuyordu = b["durum"] == "uyuyor"
            b["sakin_bas"] = None
            b["durum"] = "uyanık"
            if sakindi:   # sakinken ilk kipirti: hemen bildir (surekli hareket ederken tekrar tekrar degil)
                b["son"] = f"{self.saat()} kıpırdadı"
                self.bildir("Bebek uyandı" if uyuyordu else "Bebek kıpırdadı",
                            f"{self.saat()} · salon kamerasında kıpırtı (%{olc * 100:.1f})", "bebek")
            return
        b["hareket"] = 0
        self.sakin_olc = (self.sakin_olc + [olc])[-40:]
        if b["sakin_bas"] is None:
            b["sakin_bas"] = now
        if b["durum"] != "uyuyor" and now - b["sakin_bas"] >= self.UYKU_SN:
            b["durum"] = "uyuyor"
            b["son"] = f"{self.saat()} uyudu"
            self.bildir("Bebek uyudu", f"{self.saat()} · 2 dakikadır kıpırdamıyor", "bebek")
        elif b["durum"] != "uyuyor":
            b["durum"] = "sakin"

    def durum(self):
        b = {k: v for k, v in self.bebek.items() if k not in ("son_kare",)}
        return {"bebek": b, "olaylar": self.olaylar, "surekli": self.surekli_durum, "hata": self.t.hata, "sure": self.t.son_sure,
                "model": os.path.exists(self.t.model)}


if __name__ == "__main__" and len(sys.argv) > 2 and sys.argv[1] == "--isci":
    _isci(sys.argv[2])
