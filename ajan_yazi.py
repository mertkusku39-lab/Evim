"""Mudur ve bahcivan ajanlarinin yazilari ve mudurun "normali" ogrendigi gunluk olcumler (Mert 2026-12-30).

Ajanlar Claude tarafinda calisir: laptoptan bilgiyi alir, yorumlar, yazisini geri gonderir. Cihaz acip kapatamazlar.
Guvenlik bulgusu buraya yazilmaz, o sohbete gider."""
import json
import os
import threading
import time

AJANLAR = ("mudur", "bahce")
KAYNAK = ("aksam", "gece", "kanarya", "foto", "durum", "bahce", "ev")     # mudurun bir maddesi hangi ajandan / "ev" = kendi gordugu
YAZI_SAKLA = 60
GUN_SAKLA = 400


class AjanYazi:
    def __init__(self, veri_dir):
        self.dosya = os.path.join(veri_dir, "ajan_yazi.json")
        self.kilit = threading.Lock()

    def _oku(self):
        try:
            with open(self.dosya, encoding="utf-8") as f:
                d = json.load(f)
            return d if isinstance(d, dict) else {}
        except (OSError, ValueError):
            return {}

    def _kaydet(self, d):
        gec = self.dosya + ".tmp"
        with open(gec, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False)
        os.replace(gec, self.dosya)

    def yazilar(self, ajan):
        """En yeni basta."""
        return (self._oku().get(ajan) or [])[::-1]

    def yaz(self, b):
        """{ajan, ozet, maddeler: [{metin, kim?, onem?}]}"""
        if not isinstance(b, dict) or b.get("ajan") not in AJANLAR:
            raise ValueError("ajan bilinmiyor")
        ozet = str(b.get("ozet") or "").strip()
        if not ozet:
            raise ValueError("özet boş")
        mad = []
        for m in b.get("maddeler") or []:
            if not isinstance(m, dict) or not str(m.get("metin") or "").strip():
                raise ValueError("madde boş")
            ek = {"sararan": str(m["sararan"])[:40]} if m.get("sararan") else {}      # bahcivan: sararan bolgenin kimligi, mudur sureyi buna gore uzatir
            mad.append({"metin": str(m["metin"]).strip()[:300], "onem": bool(m.get("onem")), "kim": m.get("kim") if m.get("kim") in KAYNAK else "ev", **ek})
        r = {"t": int(time.time()), "ozet": ozet[:500], "maddeler": mad[:8]}
        with self.kilit:
            d = self._oku()
            d[b["ajan"]] = ((d.get(b["ajan"]) or []) + [r])[-YAZI_SAKLA:]
            self._kaydet(d)
        return r

    def olcum(self, yeni):
        """yeni: {gun: {ad: deger}}. Eski gunlerin ustune eklenir; laptoptaki kisa kayitlar silinse de burada kalir."""
        with self.kilit:
            d = self._oku()
            g = d.get("gunler") or {}
            for k, v in yeni.items():
                g[k] = dict(g.get(k) or {}, **{a: b for a, b in v.items() if b is not None})
            d["gunler"] = {k: g[k] for k in sorted(g)[-GUN_SAKLA:]}
            self._kaydet(d)
            return d["gunler"]
