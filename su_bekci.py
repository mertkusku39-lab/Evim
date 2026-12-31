"""Mudurun su bekcisi (Mert 2026-12-30): "evde kimse yokken hidrofor calisiyorsa ve sulamalardan biri acik degilse patlak boru
olabilir diye kapatma yetkisi verelim; ama biz cesme actigimizda yanlis algilayip kesmesin", "kuyuyu kapatma yetkisi de ver".

Laptopta calisir (Claude'u beklemez). Yetkisi yalniz hidrofor ve kuyuyu KAPATMAK; vanalara dokunmaz, hicbir seyi kendi acmaz.
Emin degilse (sensorler kor, vana cevrim disi, evde biri var) kesmez, sadece yazar. Once haber verir, KES_SN sonra keser."""
import json
import os
import statistics
import threading

UYAR_SN = 300            # hidrofor sulama yokken aralıksız bu kadar calisirsa haber (Mert: simdilik 5 dk, yazin gercek kayitlarla ayarlanacak)
KES_SN = 180             # haberden sonra bu kadar daha surerse kapatir
SULAMA_ART = 180         # sulama kapandiktan sonra basinc tamamlama payi
BIRI_SN = 3600           # son bu kadar icinde insan izi varsa "evde biri var"
BIRI_UZUN_SN = 3600      # biri varken bu kadar aralıksız calisirsa sadece haber
KOR_SN = 900
SIK_ADET, SIK_SN = 8, 3600   # saatte bu kadar kisa kisa devreye giriyorsa: sizinti
IZIN_SN = 6 * 3600       # "acik kalsin" / elle yeniden acma
OGREN_DK = 60            # dolum suresi ogrenilmeden kuyu bu kadar calisirsa yalniz haber
TASMA_SN = 600           # depo dolu gorundugu halde kuyu bu kadar daha calisiyorsa tasiyordur
DON_C, DON_SN = 0, 1200  # Mert 2027-01-01 "don goruyorsa hidroforu ve kuyuyu kapatabilir": hava 20 dk boyunca 0 derece ve altinda
DON_BITTI_C = 3          # bu dereceye cikinca o donluk izin / haber sifirlanir
AD = {"hidrofor": "Hidrofor", "kuyu": "Kuyu"}
ADI = {"hidrofor": "Hidroforu", "kuyu": "Kuyuyu"}


class SuBekci:
    def __init__(self, yol, bildir, kapat):
        self.yol, self.bildir, self.kapat, self.kilit = yol, bildir, kapat, threading.RLock()
        self.cal = {"hidrofor": None, "kuyu": None}       # suren calisma
        self.uyari = {"hidrofor": None, "kuyu": None}     # {t, neden, metin, kes?, dene, deneme}
        self.acikti = {}
        self.don_bas = self.don_son = None
        self.sulama_son, self.basla, self.d = 0, [], None
        self.cekilen, self.son_adim = 0, 0      # depo son dolu goruldugunden beri kac sn sulama yapildi

    def oku(self):
        if self.d is None:
            try:
                with open(self.yol, encoding="utf-8") as f:
                    self.d = json.load(f)
            except (OSError, ValueError):
                self.d = {}
            for k in ("kesildi", "izin", "elle", "don"):
                self.d.setdefault(k, {})
        return self.d

    def yaz(self):
        with open(self.yol + ".tmp", "w", encoding="utf-8") as f:
            json.dump(self.d, f, ensure_ascii=False)
        os.replace(self.yol + ".tmp", self.yol)

    def _ekle(self, ad, x, kac=200):
        d = self.oku()
        d[ad] = ((d.get(ad) or []) + [x])[-kac:]
        self.yaz()

    def kuyu_normal(self):
        """Depo normalde kac dakikada doluyor (son 20 dolumun ortancasi)."""
        L = self.oku().get("dolum") or []
        return round(statistics.median(x["dk"] for x in L[-20:])) if len(L) >= 3 else None

    def adim(self, now, o):
        """o: {hidrofor: {acik (fis), calisiyor}, kuyu: {acik, calisiyor}, dolu, sulama (acik vanalar), belirsiz (durumu bilinmeyen vanalar),
        biri (son insan izi), goz (sensor / kamera goruyor mu), yetki: {hidrofor, kuyu}}; calisiyor None = okunamiyor."""
        with self.kilit:
            self.oku()
            if o["sulama"]:
                self.sulama_son, self.basla = now, []
                self.cekilen += min(60, now - self.son_adim)
            elif o["dolu"]:
                self.cekilen = 0
            self.son_adim = now
            for h in ("hidrofor", "kuyu"):
                if o[h]["calisiyor"] is None:
                    continue
                if self.acikti.get(h) is False and o[h]["acik"]:     # kapaliyken acildi: bunu bir insan yapti
                    self.d["elle"][h] = int(now)
                    k = self.d["kesildi"].pop(h, None)
                    if k and k.get("don"):
                        self.d["don"][h] = 1           # bu don bitene kadar bir daha kapatma
                    elif k:
                        self.d["izin"][h] = int(now + IZIN_SN)
                    self.yaz()
                self.acikti[h] = o[h]["acik"]
            biri = max([o["biri"] or 0, self.d["elle"].get("hidrofor") or 0])
            evde = now - biri < BIRI_SN
            self._don(now, o, evde)
            if o["hidrofor"]["calisiyor"] is not None:
                self._hidrofor(now, o, evde)
            if o["kuyu"]["calisiyor"] is not None:
                self._kuyu(now, o, evde)

    def _hidrofor(self, now, o, evde):
        c = self.cal["hidrofor"]
        if o["hidrofor"]["calisiyor"]:
            if not c:
                c = self.cal["hidrofor"] = {"bas": now, "son": now, "biri": False, "sulama": False, "haber": None}
                if now - self.sulama_son > SULAMA_ART:
                    self.basla = [t for t in self.basla if now - t < SIK_SN] + [now]
            c["son"] = now
        elif c and now - c["son"] > 10:
            self._ekle("calisma", {"t": int(c["bas"]), "sn": int(c["son"] - c["bas"]), "sulama": c["sulama"], "biri": c["biri"]})
            c = self.cal["hidrofor"] = None
        if c:
            c["sulama"] |= bool(o["sulama"])
            c["biri"] |= evde
        sure = now - max(c["bas"], self.sulama_son + SULAMA_ART if self.sulama_son else 0) if c else 0
        sik = len([t for t in self.basla if now - t < SIK_SN]) >= SIK_ADET and now - self.sulama_son > SULAMA_ART
        dk = max(1, round(sure / 60))
        neden, uzun = None, False
        if not o["sulama"] and (sure >= UYAR_SN or sik):
            neden = f"Hidrofor {dk} dakikadır aralıksız çalışıyor" if sure >= UYAR_SN else f"Hidrofor bir saatte {len(self.basla)} kez devreye girdi"
            uzun = sure >= (BIRI_UZUN_SN if evde else KOR_SN)
        self._karar("hidrofor", now, o, evde, c, neden, "Patlak boru olabilir", uzun)

    def _kuyu(self, now, o, evde):
        c, dolu, n = self.cal["kuyu"], o["dolu"], self.kuyu_normal()
        if o["kuyu"]["calisiyor"]:
            if not c:
                c = self.cal["kuyu"] = {"bas": now, "son": now, "bos": False, "dolu": None, "sulama": False, "sulama_sn": 0, "haber": None}
            if o["sulama"]:                    # sulama surerken depo zaten yavas dolar: o sure sayilmaz
                c["sulama"] = True
                c["sulama_sn"] += min(60, now - c["son"])
            c["son"] = now
            c["bos"] |= dolu is False
            c["dolu"] = (c["dolu"] or now) if dolu and c["bos"] else None
        elif c and now - c["son"] > 10:
            dk = round((c["son"] - c["bas"]) / 60, 1)
            if dolu and c["bos"] and dk >= 1 and not c["sulama"]:
                self._ekle("dolum", {"t": int(c["bas"]), "dk": dk}, 60)
            c = self.cal["kuyu"] = None
        neden, baslik, ogren = None, None, False
        if c and not o["sulama"]:
            dk = round((now - c["bas"] - c["sulama_sn"]) / 60)
            if c["dolu"] and now - c["dolu"] >= TASMA_SN:
                baslik, neden = "Depo taşıyor olabilir", f"Depo {round((now - c['dolu']) / 60)} dakikadır dolu görünüyor ama kuyu hâlâ çalışıyor"
            elif n and dolu is False and dk > max(2 * n, n + 15) + 1.5 * self.cekilen / 60:     # sulamada cekilen su da dolacak
                baslik, neden = "Depo dolmuyor", f"Depo normalde {n} dakikada doluyor, kuyu {dk} dakikadır çalışıyor ve hâlâ dolmadı. Boruda kaçak olabilir"
            elif not n and dolu is False and dk >= OGREN_DK:     # Mert: "ama once ne kadar surede doluyor onu takip etmemiz lazim"
                baslik, neden, ogren = "Depo dolmuyor olabilir", f"Kuyu {dk} dakikadır çalışıyor, depo hâlâ dolmadı", True
        self._karar("kuyu", now, o, evde, c, neden, baslik, True, ogren)

    def _karar(self, h, now, o, evde, c, neden, baslik, uzun, ogren=False):
        """neden: supheli durumun aciklamasi (yoksa None). uzun: biri varken / emin degilken de haber verilecek kadar uzun surdu mu."""
        u = self.uyari[h]
        if u and u.get("kes"):
            return self._kes(h, now, o)
        if u and u.get("don"):
            return
        izin = now < (self.d["izin"].get(h) or 0)
        emin = o["goz"] and not o["belirsiz"] and not evde
        supheli = neden and o[h]["acik"] and not izin
        if u:
            if supheli and emin and o["yetki"][h] and not ogren:
                if now - u["t"] >= KES_SN:
                    u.update(kes=now, deneme=0, dene=0)
                    self._kes(h, now, o)
                return
            self.uyari[h] = None
            if not izin:
                self.bildir(f"{ADI[h]} kapatmadım", "Vazgeçtim: " + ("köyde birini gördüm" if evde else "sulama açıldı" if o["sulama"] else AD[h].lower() + " kendi durdu" if not c else "artık emin değilim") + ".")
            return
        if not supheli:
            return
        if emin and o["yetki"][h] and not ogren:
            self.uyari[h] = {"t": now, "baslik": baslik}
            self.bildir(baslik, f"{neden}. Sulama kapalı, köyde bir saattir kimse görünmedi. {KES_SN // 60} dakika içinde {ADI[h].lower()} kapatacağım, istemezsen dokun.")
        elif c and not c["haber"] and (uzun or emin):
            c["haber"] = True
            self.bildir(baslik if emin or h == "kuyu" else "Hidrofor uzun çalışıyor", neden + ". Kapatmadım: " + (
                "normal dolum süresini henüz öğreniyorum." if ogren else "kapatma yetkim yok." if emin else "köyde biri var, bir çeşme açık kalmış olabilir." if evde else
                f"{o['belirsiz'][0]} çevrim dışı, açık mı bilmiyorum." if o["belirsiz"] else "kameralar ve sensörler cevap vermiyor, evde biri var mı göremiyorum."))

    def _don(self, now, o, evde):
        """Don varken koyde kimse yoksa ikisini de kapatir. o["hava"]: guncel derece (bilinmiyorsa None)."""
        hava, D, K = o.get("hava"), self.d["don"], self.d["kesildi"]
        if hava is not None:
            self.don_bas = (self.don_bas or now) if hava <= DON_C else None
            if hava >= DON_BITTI_C and D:
                kapali = [h for h in AD if (K.get(h) or {}).get("don")]
                D.clear()
                self.yaz()
                if kapali:
                    self.bildir("Don geçti", f"Hava {round(hava)} derece. " + self._ikisi(kapali, AD) + " hâlâ kapalı, istersen Ajanlar > Müdür'den aç.")
        don = bool(self.don_bas) and hava is not None and now - self.don_bas >= DON_SN and o["yetki"].get("don")
        kapali = [h for h in AD if (K.get(h) or {}).get("don")]
        if kapali and now - (o["biri"] or 0) < BIRI_SN and not D.get("geldi"):
            D["geldi"] = 1
            self.yaz()
            self.bildir("Köyde biri var, su kapalı", self._ikisi(kapali, AD) + " don yüzünden kapalıydı. Su lazımsa Ajanlar > Müdür'den aç.")
        L = [h for h in AD if (self.uyari[h] or {}).get("don") and not self.uyari[h].get("kes")]
        if L:
            if not don or evde or not o["goz"]:
                for h in L:
                    self.uyari[h] = None
                self.bildir(self._ikisi(L, ADI) + " kapatmadım", "Vazgeçtim: " + ("köyde birini gördüm." if evde else "don geçti." if not don else "köyü göremiyorum."))
                return
            for h in L:
                if not o[h]["acik"] or not o["yetki"][h]:
                    self.uyari[h] = None
                elif now - self.uyari[h]["t"] >= KES_SN:
                    self.uyari[h].update(kes=now, deneme=0, dene=0)
            return
        L = [h for h in AD if o[h]["calisiyor"] is not None and o[h]["acik"] and o["yetki"][h] and not self.uyari[h] and not D.get(h) and now >= (self.d["izin"].get(h) or 0)]
        if not don or evde or not L:
            return
        if not o["goz"]:
            if not D.get("haber"):
                D["haber"] = 1
                self.yaz()
                self.bildir("Köyde don var", f"Hava {round(hava)} derece, " + self._ikisi(L, AD).lower() + " açık. Kapatmadım: köyde biri var mı göremiyorum.")
            return
        for h in L:
            self.uyari[h] = {"t": now, "baslik": "Köyde don var", "don": True}
        D["var"] = 1
        self.yaz()
        self.bildir("Köyde don var", f"Hava {round(hava)} derece, köyde bir saattir kimse görünmedi. {KES_SN // 60} dakika içinde " + self._ikisi(L, ADI).lower() + " kapatacağım, istemezsen dokun.")

    @staticmethod
    def _ikisi(L, ad):
        return ad[L[0]] + (" ve " + ad[L[1]].lower() if len(L) > 1 else "")

    def _kes(self, h, now, o):
        u = self.uyari[h]
        if not o[h]["acik"] and u.get("don"):
            self.d["kesildi"][h] = {"t": int(now), "baslik": u["baslik"], "don": True}
            self._ekle("kesimler", {"t": int(now), "ne": h, "baslik": u["baslik"]}, 30)
            self.uyari[h] = None
            if not any((x or {}).get("don") for x in self.uyari.values()):      # ikisi de bitince tek haber
                L = [x for x in AD if (self.d["kesildi"].get(x) or {}).get("don") and now - self.d["kesildi"][x]["t"] < 900]
                self.bildir(self._ikisi(L, ADI) + " kapattım", "Köyde don var. Köye gidince su için Ajanlar > Müdür'den açman gerekir.")
        elif not o[h]["acik"]:
            self.d["kesildi"][h] = {"t": int(now), "baslik": u["baslik"]}
            self._ekle("kesimler", {"t": int(now), "ne": h, "baslik": u["baslik"]}, 30)
            self.uyari[h] = None
            self.basla = [] if h == "hidrofor" else self.basla
            self.bildir(f"{ADI[h]} kapattım", u["baslik"] + ". Sen açana kadar kapalı kalır" + (", sulama da basınçsız kalır" if h == "hidrofor" else ", depo da dolmaz") + ". Kontrol ettikten sonra Ajanlar > Müdür'den açabilirsin.")
        elif now - u["dene"] > 20:
            if u["deneme"] >= 5:
                self.uyari[h] = None
                self.d["izin"][h] = int(now + 1800)      # yarim saat sonra yeniden bakar
                self.yaz()
                self.bildir(f"{ADI[h]} kapatamadım", "Cihaz cevap vermiyor. " + u["baslik"] + ", köyde birinin bakması iyi olur.")
                return
            u.update(dene=now, deneme=u["deneme"] + 1)
            self.kapat(h)

    def iptal(self, h, don=False):
        with self.kilit:
            if not don or (self.uyari[h] or {}).get("don"):
                self.uyari[h] = None

    def kalsin(self, h, now, acildi=False):
        with self.kilit:
            don = (self.uyari[h] or self.oku()["kesildi"].get(h) or {}).get("don")
            if don:
                self.d["don"][h] = 1
            else:
                self.d["izin"][h] = int(now + IZIN_SN)
            if acildi:
                self.d["kesildi"].pop(h, None)
            self.uyari[h] = None
            self.yaz()

    def durum(self, now):
        with self.kilit:
            d = self.oku()
            L = [x for x in d.get("calisma") or [] if not x["sulama"]]
            return {"uyari": {h: {"kalan": max(0, int(u["t"] + KES_SN - now)), "baslik": u["baslik"], "don": bool(u.get("don"))} for h, u in self.uyari.items() if u},
                    "kesildi": d["kesildi"], "don_izin": [h for h in AD if d["don"].get(h)], "izin": {h: t for h, t in d["izin"].items() if t > now},
                    "calisiyor": {h: bool(c) for h, c in self.cal.items()}, "kuyu_dk": self.kuyu_normal(), "dolum": len(d.get("dolum") or []),
                    "hidrofor_sn": round(statistics.median(x["sn"] for x in L[-30:])) if len(L) >= 3 else None}
