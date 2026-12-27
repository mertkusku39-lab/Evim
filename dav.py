"""Kucuk WebDAV sunucusu: Android'deki FolderSync, ayni Wi-Fi'de olmadan fotograf yollasin (Mert 2026-12-27, babasinin telefonu).

Her hesap tek bir klasore baglidir, disina cikamaz. Yedek oldugu icin hicbir dosya yok edilmez: telefonun sildigi ya da
ustune yazdigi dosya o klasordeki "Telefondan silinenler"e tasinir. Dosya once gizli bir gecici ada yazilir, boyutu tutarsa
asil adini alir; baglanti koparsa yarim dosya kalmaz (SMB'de oyle kaliyordu, bkz. _yarim_loop).
"""
import mimetypes
import os
import re
import shutil
import time
from email.utils import formatdate
from urllib.parse import quote, unquote, urlparse
from xml.sax.saxutils import escape

SILINEN = "Telefondan silinenler"
GECICI = ".dav-"
YER_PAYI = 3 * 1024 ** 3           # diskte en az bu kadar yer kalsin
# Senkron uygulamalarinin yukleme sirasinda kullandigi gecici adlar: bunlar gercekten silinir, sayilmaz
ARA_AD = re.compile(r"\.(tacitpart|tfs|tmp|temp|part|partial|filepart)$", re.I)
YONTEMLER = ("OPTIONS", "GET", "HEAD", "PUT", "DELETE", "MKCOL", "MOVE", "PROPFIND", "PROPPATCH")


class DavHata(Exception):
    def __init__(self, kod, metin=""):
        super().__init__(metin or str(kod))
        self.kod = kod


def _parcalar(yol):
    p = [x for x in str(yol or "").split("/") if x not in ("", ".")]
    if any(x == ".." or "\\" in x or re.search(r"[\x00-\x1f]", x) or len(x.encode()) > 240 for x in p):
        raise DavHata(403, "Geçersiz ad")
    if p and (p[0] == SILINEN or any(x.startswith(GECICI) for x in p)):
        raise DavHata(403, "Bu ad ayrılmış")
    return p


class Dav:
    """kok: hesabin klasoru (var olmali). geldi(klasor, ad): tamamlanan her dosyada; canli(): yukleme surerken cagrilir."""

    def __init__(self, kok, onek, geldi=None, canli=None):
        self.kok, self.onek = os.path.realpath(kok), onek.rstrip("/")
        self.geldi, self.canli = geldi or (lambda k, a: None), canli or (lambda: None)

    def yer(self, yol):
        tam = os.path.join(self.kok, *_parcalar(yol))
        ust = os.path.realpath(os.path.dirname(tam)) if tam != self.kok else self.kok
        gercek = os.path.realpath(tam)
        for x in (ust, gercek):        # kisayol (symlink) ile disari cikilmasin
            if x != self.kok and not x.startswith(self.kok + os.sep):
                raise DavHata(403, "Klasörün dışı")
        return tam

    def isle(self, yontem, yol, basliklar, govde):
        """-> (durum, basliklar, govde baytlari | None, gonderilecek dosya | None)"""
        if not os.path.isdir(self.kok):
            raise DavHata(503, "Klasör yok ya da disk takılı değil")
        if yontem == "OPTIONS":
            return 200, {"DAV": "1", "Allow": ", ".join(YONTEMLER), "MS-Author-Via": "DAV"}, b"", None
        if yontem not in YONTEMLER:
            raise DavHata(405)
        return getattr(self, "_" + yontem.lower())(self.yer(yol), basliklar, govde)

    # --- okuma ---
    def _get(self, tam, b, govde):
        if os.path.isdir(tam):
            return 200, {"Content-Type": "text/plain; charset=utf-8"}, "Evim dosya adresi çalışıyor.".encode(), None
        if not os.path.isfile(tam):
            raise DavHata(404)
        return 200, {}, None, tam

    _head = _get

    def _ozellik(self, tam):
        st, kl = os.stat(tam), os.path.isdir(tam)
        rel = os.path.relpath(tam, self.kok).replace(os.sep, "/")
        href = quote(self.onek + "/" + ("" if rel == "." else rel) + ("/" if kl and rel != "." else ""))
        ad = "" if rel == "." else os.path.basename(tam)
        o = f"<D:displayname>{escape(ad)}</D:displayname><D:getlastmodified>{formatdate(st.st_mtime, usegmt=True)}</D:getlastmodified>" \
            f"<D:creationdate>{time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(st.st_mtime))}</D:creationdate>"
        if kl:
            o += "<D:resourcetype><D:collection/></D:resourcetype>"
        else:
            o += f"<D:resourcetype/><D:getcontentlength>{st.st_size}</D:getcontentlength><D:getetag>\"{st.st_size:x}-{int(st.st_mtime):x}\"</D:getetag>" \
                 f"<D:getcontenttype>{mimetypes.guess_type(tam)[0] or 'application/octet-stream'}</D:getcontenttype>"
        return f"<D:response><D:href>{escape(href)}</D:href><D:propstat><D:prop>{o}</D:prop><D:status>HTTP/1.1 200 OK</D:status></D:propstat></D:response>"

    @staticmethod
    def _cok(ic):
        return 207, {"Content-Type": "application/xml; charset=utf-8"}, \
            ('<?xml version="1.0" encoding="utf-8"?><D:multistatus xmlns:D="DAV:">' + ic + "</D:multistatus>").encode(), None

    def _propfind(self, tam, b, govde):
        if not os.path.exists(tam):
            raise DavHata(404)
        l = [tam]
        if b.get("Depth", "1") != "0" and os.path.isdir(tam):
            l += [os.path.join(tam, a) for a in sorted(os.listdir(tam)) if not a.startswith(GECICI) and not (tam == self.kok and a == SILINEN)]
        ic = []
        for x in l:
            try:
                ic.append(self._ozellik(x))
            except (OSError, UnicodeError):
                continue             # bu arada tasinmis / adi bozuk
        return self._cok("".join(ic))

    def _proppatch(self, tam, b, govde):
        """Ozellik yazilmaz (tarih PUT'taki X-OC-Mtime ile gelir); istemci hata sanmasin diye duzgun yanit verilir."""
        if not os.path.exists(tam):
            raise DavHata(404)
        href = quote(self.onek + "/" + os.path.relpath(tam, self.kok).replace(os.sep, "/"))
        return self._cok(f"<D:response><D:href>{escape(href)}</D:href><D:propstat><D:prop/><D:status>HTTP/1.1 200 OK</D:status></D:propstat></D:response>")

    # --- yazma ---
    def _sakla(self, tam):
        """Silinen / uzerine yazilan dosya ya da klasor yok edilmez, kenara tasinir."""
        rel = os.path.relpath(tam, self.kok)
        h = os.path.join(self.kok, SILINEN, rel)
        os.makedirs(os.path.dirname(h), exist_ok=True)
        kok, uz = os.path.splitext(h)
        aday, n = h, 2
        while os.path.exists(aday):
            aday, n = f"{kok} ({n}){uz}", n + 1
        os.rename(tam, aday)

    def _put(self, tam, b, govde):
        ust, ad = os.path.split(tam)
        if tam == self.kok or os.path.isdir(tam):
            raise DavHata(405)
        if not os.path.isdir(ust):
            raise DavHata(409, "Klasör yok")
        if b.get("Content-Range"):
            raise DavHata(400, "Parça parça yükleme yok")
        boy = b.get("Content-Length")
        boy = int(boy) if boy and boy.isdigit() else None
        if shutil.disk_usage(self.kok).free - (boy or 0) < YER_PAYI:
            raise DavHata(507, "Diskte yer kalmadı")
        g, n, son = os.path.join(ust, GECICI + os.urandom(8).hex()), 0, 0
        try:
            with open(g, "wb") as f:
                while True:
                    p = govde.read(1 << 20)
                    if not p:
                        break
                    f.write(p)
                    n += len(p)
                    if time.time() - son > 5:
                        son = time.time()
                        self.canli()
                        if boy is None and shutil.disk_usage(self.kok).free < YER_PAYI:
                            raise DavHata(507, "Diskte yer kalmadı")
                f.flush()
                os.fsync(f.fileno())
            if boy is not None and n != boy:
                raise DavHata(400, f"Yarım geldi ({n}/{boy})")
            ek, t = {}, b.get("X-OC-Mtime") or ""
            if re.fullmatch(r"\d{9,11}(\.\d+)?", t):
                os.utime(g, (float(t), float(t)))
                ek["X-OC-Mtime"] = "accepted"
            vardi = os.path.exists(tam)
            if vardi and not ARA_AD.search(ad):
                self._sakla(tam)
            os.replace(g, tam)
        finally:
            if os.path.exists(g):
                os.remove(g)
        if not ARA_AD.search(ad):
            self.geldi(ust, ad)
        return (204 if vardi else 201), ek, b"", None

    def _mkcol(self, tam, b, govde):
        if os.path.exists(tam):
            raise DavHata(405)
        if not os.path.isdir(os.path.dirname(tam)):
            raise DavHata(409)
        os.mkdir(tam)
        return 201, {}, b"", None

    def _delete(self, tam, b, govde):
        if tam == self.kok:
            raise DavHata(403)
        if not os.path.exists(tam):
            raise DavHata(404)
        if os.path.isdir(tam):
            if os.path.ismount(tam):
                raise DavHata(403)
            self._sakla(tam) if os.listdir(tam) else os.rmdir(tam)
        elif ARA_AD.search(tam):
            os.remove(tam)
        else:
            self._sakla(tam)
        return 204, {}, b"", None

    def _move(self, tam, b, govde):
        h = unquote(urlparse(b.get("Destination") or "").path)
        if h != self.onek and not h.startswith(self.onek + "/"):
            raise DavHata(400, "Hedef yok")
        hedef = self.yer(h[len(self.onek):])
        if not os.path.exists(tam):
            raise DavHata(404)
        if self.kok in (tam, hedef) or hedef.startswith(tam + os.sep):
            raise DavHata(403)
        if not os.path.isdir(os.path.dirname(hedef)):
            raise DavHata(409)
        vardi = os.path.exists(hedef)
        if vardi and hedef != tam:
            if b.get("Overwrite", "T").upper() == "F":
                raise DavHata(412)
            self._sakla(hedef)
        os.rename(tam, hedef)
        if ARA_AD.search(tam) and not ARA_AD.search(hedef) and os.path.isfile(hedef):
            self.geldi(os.path.dirname(hedef), os.path.basename(hedef))
        return (204 if vardi else 201), {}, b"", None
