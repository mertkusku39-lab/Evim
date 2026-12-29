"""Koyde kisinin gezdigi guzergah (Mert 2026-12-28 fikri, 29'unda "devam et"). Kameralarin buldugu yerler (metre) gun gun yazilir,
7 gun saklanir. Kare ya da kimlik yok: sadece saat, gecici numara ve yer."""
import os
import re
import threading
import time

SAKLA_GUN = 7
ADIM = 0.35            # bundan az kipirdadiysa yeni nokta yazilmaz (metre)
BIRLES_SN = 90         # bu kadar aradan sonra yakinda gorulen ayni gezintidir
BIRLES_M = 9
EN_AZ_SN = 15          # daha kisa gorunmeler listeye girmez


class Iz:
    def __init__(self, dizin):
        self.dizin, self.son, self.kilit = dizin, {}, threading.Lock()

    @staticmethod
    def _gun(t):
        return time.strftime("%Y%m%d", time.gmtime(t + 3 * 3600))

    def ekle(self, kisiler, now=None):
        """kisiler: koy_canli.durum()["kisi"] = [[no, x, y], ...]"""
        now = now or time.time()
        yaz = []
        with self.kilit:
            for no, x, y in kisiler:
                e = self.son.get(no)
                if e and (e[1] - x) ** 2 + (e[2] - y) ** 2 < ADIM ** 2 and now - e[0] < 20:
                    continue
                self.son[no] = (now, x, y)
                yaz.append(f"{int(now)} {no} {x} {y}\n")
            self.son = {k: v for k, v in self.son.items() if now - v[0] < 600}
            if yaz:
                os.makedirs(self.dizin, exist_ok=True)
                yol = os.path.join(self.dizin, self._gun(now) + ".txt")
                yeni = not os.path.exists(yol)
                with open(yol, "a", encoding="utf-8") as f:
                    f.writelines(yaz)
                if yeni:
                    for ad in os.listdir(self.dizin):
                        if re.fullmatch(r"\d{8}\.txt", ad) and ad < self._gun(now - SAKLA_GUN * 86400) + ".txt":
                            os.remove(os.path.join(self.dizin, ad))

    def gunler(self):
        try:
            return sorted((a[:8] for a in os.listdir(self.dizin) if re.fullmatch(r"\d{8}\.txt", a)), reverse=True)[:SAKLA_GUN + 1]
        except OSError:
            return []

    def gezintiler(self, gun):
        """[{t0, t1, metre, nokta: [[t, x, y], ...]}] yeniden eskiye."""
        if not re.fullmatch(r"\d{8}", gun or ""):
            return []
        iz = {}
        try:
            with open(os.path.join(self.dizin, gun + ".txt"), encoding="utf-8") as f:
                for s in f:
                    p = s.split()
                    if len(p) == 4:
                        t = int(p[0])
                        l = iz.setdefault(p[1], [[]])      # numara gun icinde yeniden kullanilabilir
                        if l[-1] and t - l[-1][-1][0] > 600:
                            l.append([])
                        l[-1].append([t, float(p[2]), float(p[3])])
        except (OSError, ValueError):
            return []
        out = []
        for g in sorted((g for l in iz.values() for g in l), key=lambda g: g[0][0]):
            once = next((o for o in reversed(out) if 0 <= g[0][0] - o[-1][0] <= BIRLES_SN and
                         (g[0][1] - o[-1][1]) ** 2 + (g[0][2] - o[-1][2]) ** 2 < BIRLES_M ** 2), None)
            if once:
                once += g
            else:
                out.append(g)
        return [{"t0": g[0][0], "t1": g[-1][0], "nokta": g,
                 "metre": round(sum(((a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2) ** .5 for a, b in zip(g, g[1:])))}
                for g in reversed(out) if g[-1][0] - g[0][0] >= EN_AZ_SN]
