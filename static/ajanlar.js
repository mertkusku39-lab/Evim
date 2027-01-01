/* Telefondaki "Ajanlar" ofisi (Mert 2026-12-30: "ofis gibi bir sey yap, gorsel", "rapor vermesine kac dakika kaldigini yaz",
   "kimden ne tusa basti, onlar da gozuksun; acilir pencere olabilir, istersen onu da ajan olarak goster").
   Masaya dokununca o ajanin penceresi acilir. Veri: /api/telefon/ajanlar, saatler ajanlar.py'de. */
(function () {
  "use strict";
  var AJ = {
    mudur:    { ad: "Müdür", renk: "#ffd27a", is: "Akşam bütün ajanların yazdıklarını ve evin sayılarını okur, birbiriyle karşılaştırır, sana tek özet yazar. Verdiğin yetkilerle patlak boruda ve donda suyu kapatır, yazın sulamayı uzatır, kameranın tekrarlayan yanlışını düzeltir. Diğer ajanlar raporlarını yine kendileri verir.", ne: "Her gün 21:40 gibi" },
    bahce:    { ad: "Bahçıvan", renk: "#7be07a", is: "Çimlere kameradan bakar, sararan yeri arar. Bulursa müdüre söyler, müdür o bölgenin sulama süresini uzatabilir. Yağmuru ve sıcağı hesaba katar, kendisi su açmaz.", ne: "Haziran, temmuz, ağustos ve eylülde her gün 12:50 gibi" },
    aksam:    { ad: "Gündüz raporcusu", renk: "#ff9f5a", is: "Köy kameralarının gün boyu gördüklerine bakar, gündüz raporunu yazar.", ne: "Her gün 21:00 gibi", rapor: 1 },
    gece:     { ad: "Gece raporcusu", renk: "#8f8cff", is: "Gece kameralarda ne olduğuna bakar, tavukların çıkış saatini bulur, gece raporunu yazar.", ne: "Her gün 10:00 gibi", rapor: 1 },
    kanarya:  { ad: "Kanarya bakıcısı", renk: "#ffd84d", is: "Kanaryaların suluklarına kameradan bakar, su azaldıysa bildirim yollar.", ne: "Her gün 21:15 gibi" },
    foto:     { ad: "Yedek bakıcısı", renk: "#5fd3a5", is: "Fotoğraf yedekleri ve gece yedeği sağlam mı diye bakar. Sorun varsa Burgaz ekranına not düşer.", ne: "Her gün 13:30 gibi" },
    guvenlik: { ad: "Güvenlik devriyesi", renk: "#5aa9ff", is: "Sunucuda virüs, dışarı veri kaçışı ve açık kapı var mı diye gezer, sonucu sohbete yazar.", ne: "3 günde bir 19:25 gibi" },
    durum:    { ad: "Durum raporcusu", renk: "#ff7fa8", is: "Kameralar, laptop, yedekler, boş yer ve elektriğe bakar, sohbete kısa bir rapor yazar.", ne: "2 günde bir 13:18 gibi" },
    nobet:    { ad: "Laptop nöbetçisi", renk: "#63d8e8", is: "Laptopun içinde durur. Tanımadığı program, yeni bağlantı ve yanlış PIN denemelerine bakar.", ne: "Durmadan çalışır" },
    tus:      { ad: "Tuş takipçisi", renk: "#c98bff", is: "Hangi ekrandan neye basıldığını yazar.", ne: "Durmadan çalışır" }
  };
  var SIRA = ["aksam", "gece", "kanarya", "foto", "guvenlik", "durum", "nobet", "tus"];
  var bekle = null, D = null, fark = 0, acik = null, filtre = "ekran", gorunur = false, sayac = null, son = 0;
  var esc = function (s) { return String(s == null ? "" : s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); };
  var simdi = function () { return Date.now() / 1000 + fark; };
  var iki = function (n) { return (n < 10 ? "0" : "") + n; };
  var trz = function (t) { return new Date((t + 10800) * 1000); };              // Turkiye saati: getUTC* ile okunur
  var saat = function (t) { var d = trz(t); return iki(d.getUTCHours()) + ":" + iki(d.getUTCMinutes()); };
  var AY = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"];
  var gunNo = function (t) { return Math.floor((t + 10800) / 86400); };
  function gun(t) { var f = gunNo(t) - gunNo(simdi()), d = trz(t); return f === 0 ? "Bugün" : f === -1 ? "Dün" : f === 1 ? "Yarın" : d.getUTCDate() + " " + AY[d.getUTCMonth()]; }
  function kalan(sn) {
    var dk = Math.max(1, Math.ceil(sn / 60)); if (dk < 60) return dk + " dk";
    var s = Math.floor(dk / 60); if (s < 24) return s + " sa" + (dk % 60 ? " " + dk % 60 + " dk" : "");
    return Math.floor(s / 24) + " gün" + (s % 24 ? " " + s % 24 + " sa" : "");
  }
  var once = function (t) { var s = simdi() - t; return s < 90 ? "az önce" : s < 86400 ? kalan(s) + " önce" : gun(t) + " " + saat(t); };
  var bul = function (id) { return D.liste.filter(function (x) { return x.id === id; })[0]; };
  function hal(id) {      // {calis, yazi, uyku}
    if (id === "nobet") return D.nobet.acik ? { calis: !D.nobet.hata, yazi: D.nobet.hata ? "Bakarken takıldı" : "Şu an nöbette" } : { yazi: "Ayarlardan kapalı", uyku: 1 };
    if (id === "tus") return { calis: 1, yazi: D.bugun ? "Bugün " + D.bugun + " tuş" : "Şu an izliyor" };
    var x = bul(id); if (!x.bas) return { yazi: "" };
    var k = x.bit - simdi();
    if (x.bas - simdi() > 864e3) { var g = trz(x.bas); return { yazi: g.getUTCDate() + " " + AY[g.getUTCMonth()] + "'da uyanır", uyku: 1 }; }
    if (simdi() >= x.bas) return { calis: 1, yazi: k > 0 ? "Yazıyor · " + kalan(k) : "Bitmek üzere" };
    return { yazi: kalan(k) + " kaldı", uyku: k > 43200, yakin: k < 3600 };
  }

  // ---- gercekci ofis: Blender resmi (static/ajan-ofis.jpg) + canli gozler, saat ve isim levhalari ----
  var YER = {"aksam":{"l":[34.7,190.3,128.1,220.1],"g":[[75.2,127.5],[87.8,127.5]],"z":[109.3,116.5],"k":[29.7,96.2,133.1,227.3]},"gece":{"l":[152.0,190.3,244.6,220.1],"g":[[192.2,127.5],[204.8,127.5]],"z":[226.0,116.5],"k":[146.9,96.2,249.5,227.3]},"kanarya":{"l":[28.6,312.6,127.4,343.3],"g":[[71.5,245.9],[84.8,245.9]],"z":[107.5,234.0],"k":[23.3,213.0,132.7,350.6]},"foto":{"l":[152.7,312.6,250.5,343.3],"g":[[195.2,245.9],[208.5,245.9]],"z":[230.9,234.0],"k":[147.3,213.0,255.7,350.6]},"guvenlik":{"l":[21.9,449.8,126.7,481.2],"g":[[67.3,378.8],[81.4,378.8]],"z":[105.5,365.7],"k":[16.2,344.1,132.3,488.9]},"durum":{"l":[153.4,449.8,257.2,481.2],"g":[[198.6,378.8],[212.7,378.8]],"z":[236.4,365.7],"k":[147.8,344.1,262.7,488.9]},"nobet":{"l":[14.2,604.8,125.8,637.1],"g":[[62.6,528.8],[77.6,528.8]],"z":[103.3,514.5],"k":[8.1,492.3,131.8,645.0]},"tus":{"l":[154.3,604.8,264.8,637.1],"g":[[202.4,528.8],[217.4,528.8]],"z":[242.7,514.5],"k":[148.3,492.3,270.6,645.0]},"mudur":{"l":[68.4,152.9,211.0,187.0],"g":[[132.5,77.4],[147.5,77.4]],"z":[173.0,63.7],"k":[60,30,220,200]},"bahce":{"l":[68.4,152.9,211.0,187.0],"g":[[132.5,77.4],[147.5,77.4]],"z":[173.0,63.7],"k":[60,30,220,200]},"saat":[[189.5,79.0],[204.0,79.0],[189.6,66.5]]}, OH = 655.2;
  // Trakya'da ay ay gunes dogus / batis saati (UTC+3, yaklasik)
  var DOGUS = [8.4, 8, 7.2, 6.4, 5.8, 5.5, 5.7, 6.2, 6.7, 7.2, 7.8, 8.3], BATIS = [17.9, 18.5, 19.1, 19.7, 20.2, 20.7, 20.6, 20.1, 19.2, 18.4, 17.7, 17.6];
  function resim() { var d = trz(simdi()), s = d.getUTCHours() + d.getUTCMinutes() / 60, m = d.getUTCMonth(); return s >= DOGUS[m] && s < BATIS[m] ? "/static/ajan-ofis-gunduz.jpg?v=1" : "/static/ajan-ofis.jpg?v=1"; }
  // mudurun odasi ve bahce: ayri resimler, ayni canli gozler
  var ODA = { mudur: "/static/ajan-mudur.jpg?v=1", bahce: "/static/ajan-bahce.jpg?v=1" }, ODAH = 207.2;
  var IS = '<defs><filter id="ajIs" x="-60%" y="-60%" width="220%" height="220%"><feGaussianBlur stdDeviation="1.6" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter></defs>';
  var zemin = function (id) { return '<image href="' + (ODA[id] || resim()) + '" width="280" height="' + (ODA[id] ? ODAH : OH) + '" preserveAspectRatio="none"/>'; };
  var oda = function (id) { return '<svg viewBox="0 0 280 ' + ODAH + '" width="100%" style="display:block">' + IS + zemin(id) + masa3(id) + "</svg>"; };
  function masa3(id) {
    var a = AJ[id], h = hal(id), y = YER[id], r = a.renk, uyku = h.uyku && !h.calis, g = y.g, b = (g[1][0] - g[0][0]) / 13, my = (g[0][0] + g[1][0]) / 2, l = y.l, mx = (l[0] + l[2]) / 2 + 1.5, lh = l[3] - l[1];
    var goz = g.map(function (q) { return uyku ? '<path d="M' + (q[0] - 3.6 * b) + " " + q[1] + "q" + 3.6 * b + " " + 3.4 * b + " " + 7.2 * b + ' 0" fill="none" stroke="' + r + '" stroke-width="' + 1.9 * b + '" stroke-linecap="round"/>'
      : '<rect x="' + (q[0] - 2.3 * b) + '" y="' + (q[1] - 3.6 * b) + '" width="' + 4.6 * b + '" height="' + 7.2 * b + '" rx="' + 2.3 * b + '" fill="' + r + '"/>'; }).join("");
    return '<g class="' + (h.calis ? "ajc" : "") + '" data-aj="' + id + '" role="button" aria-label="' + a.ad + ", " + h.yazi + '" style="cursor:pointer"><rect x="' + y.k[0] + '" y="' + y.k[1] + '" width="' + (y.k[2] - y.k[0]) + '" height="' + (y.k[3] - y.k[1]) + '" fill="transparent"/>'
      + '<g filter="url(#ajIs)"><g class="' + (uyku ? "" : "ajg") + '">' + goz + "</g>" + (uyku ? "" : '<path d="M' + (my - 2.6 * b) + " " + (g[0][1] + 5.6 * b) + "q" + 2.6 * b + " " + 2.4 * b + " " + 5.2 * b + ' 0" fill="none" stroke="' + r + '" stroke-width="' + 1.4 * b + '" stroke-linecap="round"/>') + "</g>"
      + (uyku ? '<g class="ajz" fill="#dfe6ff" font-weight="800"><text x="' + (y.z[0] - 3) + '" y="' + (y.z[1] + 9) + '" font-size="9">z</text><text x="' + (y.z[0] + 3) + '" y="' + (y.z[1] + 2) + '" font-size="12">z</text></g>' : "")
      + '<text x="' + mx + '" y="' + (l[1] + lh * .40) + '" text-anchor="middle" font-size="' + Math.min(10.4, (l[2] - l[0]) / (id === "aksam" ? 10.3 : 9.3)).toFixed(1) + '" font-weight="700" fill="#f4f6fc">' + a.ad + '</text><text x="' + mx + '" y="' + (l[1] + lh * .80) + '" text-anchor="middle" font-size="' + Math.min(10.4, (l[2] - l[0]) / 9.3).toFixed(1) + '" font-weight="700" fill="' + (h.calis ? "#4ade80" : h.yakin ? "#ffc46b" : "#b3c1e6") + '">' + h.yazi + "</text></g>";
  }
  function yuz3(id) {
    var y = YER[id], gx = (y.g[0][0] + y.g[1][0]) / 2, b = (y.g[1][0] - y.g[0][0]) / 13, w = 74 * b;
    return '<svg viewBox="' + (gx - w / 2) + " " + (y.g[0][1] - 29 * b) + " " + w + " " + w + '" width="56" height="56" style="border-radius:14px">' + zemin(id) + masa3(id) + "</svg>";
  }
  function ofis3() {
    var d = trz(simdi()), dk = d.getUTCMinutes(), s = d.getUTCHours() % 12 + dk / 60, c = YER.saat[0], R = YER.saat[1][0] - c[0], RY = c[1] - YER.saat[2][1];
    var ibre = function (aci, boy, kal, renk) { return '<path d="M' + c[0] + " " + c[1] + "L" + (c[0] + Math.sin(aci) * R * boy) + " " + (c[1] - Math.cos(aci) * RY * boy) + '" stroke="' + renk + '" stroke-width="' + kal + '" stroke-linecap="round"/>'; };
    return '<svg viewBox="0 0 280 ' + OH + '" width="100%" style="display:block">' + IS + zemin()
      + [0, 3, 6, 9].map(function (i) { var a = i * Math.PI / 6; return '<path d="M' + (c[0] + Math.sin(a) * R * .8) + " " + (c[1] - Math.cos(a) * RY * .8) + "L" + (c[0] + Math.sin(a) * R * .95) + " " + (c[1] - Math.cos(a) * RY * .95) + '" stroke="#333b52" stroke-width="1.2"/>'; }).join("")
      + ibre(s * Math.PI / 6, .5, 2, "#1b2340") + ibre(dk * Math.PI / 30, .78, 1.3, "#d8452f") + SIRA.map(masa3).join("") + "</svg>";
  }

  // ---- tus listesi ----
  var DIS = "Evim dışı", MERT = "Mert'in telefon uygulaması", OTO = ["Evim otomasyonu", "Rapor (kanarya lambası)"];
  var kimAd = function (k) { return k === DIS ? "Duvar tuşu, kumanda ya da Tuya" : k === MERT ? "Telefon uygulaması" : k; };
  var KIMR = { "Köy ekranı": "#5fd3a5", "Burgaz ekranı": "#5aa9ff", "Annemlerin uygulaması": "#ff9db8" };
  function satirlar(l) {       // ard arda ayni cihaz ve ayni yer tek satir
    var out = []; l.forEach(function (x) { var s = out[out.length - 1]; if (s && s.ad === x.ad && s.kim === x.kim && gunNo(s.t) === gunNo(x.t)) { s.n++; s.ilk = x.t; } else out.push({ t: x.t, ilk: x.t, ad: x.ad, acik: x.acik, kim: x.kim, n: 1 }); }); return out;
  }
  var sec = function () { return D.tus.filter(function (x) { return filtre === "dis" ? x.kim === DIS : filtre === "oto" ? OTO.indexOf(x.kim) >= 0 : x.kim !== DIS && OTO.indexOf(x.kim) < 0; }); };
  function satir(x) {
    return '<div class="ajs"><i style="background:' + (x.acik == null ? "#ffc46b" : x.acik ? "#4ade80" : "#69748f") + '"></i><div><b>' + esc(x.ad) + (x.acik == null ? "" : x.acik ? " açıldı" : " kapandı") + "</b><small" + (KIMR[x.kim] ? ' style="color:' + KIMR[x.kim] + '"' : "") + ">" + esc(kimAd(x.kim)) + (x.n > 1 ? " · " + x.n + " kez, " + saat(x.ilk) + "'den beri" : "") + "</small></div><em>" + saat(x.t) + "</em></div>";
  }
  function tusHtml() {
    var g = "", l = satirlar(sec());
    return '<div class="ajf">' + [["ekran", "Ekranlardan"], ["dis", "Duvar / Tuya"], ["oto", "Otomatik"]].map(function (f) { return '<button data-f="' + f[0] + '" class="' + (filtre === f[0] ? "on" : "") + '">' + f[1] + "</button>"; }).join("") + "</div>"
      + (filtre === "dis" ? '<p class="ajn">Bunlar Evim\'den basılmadı: duvardaki tuş, kumanda, Tuya uygulaması ya da cihazın kendisi. Hangisi olduğunu Evim göremez.</p>' : "")
      + (l.length ? l.map(function (x) { var b = gun(x.t), s = b !== g ? '<div class="ajg2">' + b + "</div>" : ""; g = b; return s + satir(x); }).join("") : '<p class="ajn">Henüz kayıt yok.</p>');
  }
  // mudurun su bekcisi: hidroforu kapatma yetkisi (Mert: "daha sonra mudurden yetkiyi alabiliyor muyuz")
  function suHtml() {
    var s = D.su; if (!s) return "";
    var say = function (sn) { return sn < 90 ? sn + " saniye" : Math.round(sn / 60) + " dakika"; }, ADI = { hidrofor: "Hidroforu", kuyu: "Kuyuyu" };
    var kutular = ["hidrofor", "kuyu"].map(function (h) {
      var u = s.uyari[h], k = s.kesildi[h], b = function (is, y) { return '<button data-su="' + h + "." + is + '">' + y + "</button>"; };
      return u ? '<div class="ajsu">' + u.baslik + ". " + ADI[h] + " " + (u.kalan > 5 ? kalan(u.kalan) + " içinde kapatacağım." : "kapatıyorum.") + b("kalsin", "Kapatma, açık kalsın") + "</div>"
        : k ? '<div class="ajsu">' + ADI[h] + " kapattım (" + gun(k.t) + " " + saat(k.t) + "). " + k.baslik + (k.don ? ", su lazım olunca aç." : ", kontrol etmeden açma.") + b("ac", ADI[h] + " aç") + "</div>" : ""; }).join("");
    var yet = function (h, y) { return '<label class="ajsy"><span>' + ADI[h] + " kapatma yetkisi<small>" + (s.yetki[h] ? y : "Yetkisi yok, sadece haber verir.") + '</small></span><button data-su="' + h + '.yetki" role="switch" aria-label="' + ADI[h] + ' kapatma yetkisi" aria-checked="' + !!s.yetki[h] + '" class="ajsw' + (s.yetki[h] ? " on" : "") + '"><i></i></button></label>'; };
    var hal2 = function (h) { var c = s.cihaz[h]; return !c || !c.online ? "çevrim dışı" : s.calisiyor[h] ? "çalışıyor" : c.fis ? "bekliyor" : "kapalı"; };
    return kutular + yet("hidrofor", "Köyde kimse yok, sulama kapalı ama hidrofor 5 dakikadır çalışıyorsa önce haber verir, 3 dakika sonra kapatır.") + yet("kuyu", "Köyde kimse yokken depo dolmuyorsa ya da taşıyorsa önce haber verir, 3 dakika sonra kapatır.")
      + '<label class="ajsy"><span>Donda kapatma yetkisi<small>' + (s.yetki.don ? "Hava 0° ve altındayken köyde kimse yoksa ikisini de kapatır. Yukarıdaki yetkiler de açık olmalı." : "Yetkisi yok, donda bir şey yapmaz.") + '</small></span><button data-su="don.yetki" role="switch" aria-label="Donda kapatma yetkisi" aria-checked="' + !!s.yetki.don + '" class="ajsw' + (s.yetki.don ? " on" : "") + '"><i></i></button></label>'
      + '<label class="ajsy"><span>Sulama süresini uzatma yetkisi<small>' + (s.yetki.sulama ? "Yazın bahçıvan sararan yer yazarsa o bölgeyi 3 günde bir en çok 10 dakika uzatır, haber verir." : "Yetkisi yok, süreye dokunmaz.") + '</small></span><button data-su="sulama.yetki" role="switch" aria-label="Sulama süresini uzatma yetkisi" aria-checked="' + !!s.yetki.sulama + '" class="ajsw' + (s.yetki.sulama ? " on" : "") + '"><i></i></button></label>'
      + '<label class="ajsy"><span>Kamera yanlışını düzeltme yetkisi<small>' + (s.yetki.kamera ? "Kamera aynı yerdeki çalıyı ya da eşyayı tekrar tekrar insan sanarsa orayı öğretir, haber verir." : "Yetkisi yok, sadece yazar.") + '</small></span><button data-su="kamera.yetki" role="switch" aria-label="Kamera yanlışını düzeltme yetkisi" aria-checked="' + !!s.yetki.kamera + '" class="ajsw' + (s.yetki.kamera ? " on" : "") + '"><i></i></button></label>'
      + (s.duzeltme || []).map(function (x) { return '<div class="ajsu" style="background:#2b3a63">' + esc(x.ad) + ": bir yerde yanlış " + ({ person: "insan", cat: "kedi", dog: "köpek" }[x.sinif] || "") + " görüyordu, düzelttim (" + gun(x.t).toLowerCase() + "). " + esc(x.neden) + '<button data-su="kamera.geri.' + esc(x.id) + '">Geri al</button></div>'; }).join("")
      + '<div class="ajdt"><small>Suyun durumu</small><span>Hidrofor ' + hal2("hidrofor") + (s.hidrofor_sn != null ? ", normalde " + say(s.hidrofor_sn) + " çalışıp duruyor" : "") + ".<br>Kuyu " + hal2("kuyu") + (s.kuyu_dk ? ", depo normalde " + s.kuyu_dk + " dakikada doluyor." : ". Dolum süresini öğreniyor, " + s.dolum + " / 3 dolum gördü.")
      + "<br>Köyde son insan izi: " + (s.biri ? once(s.biri) : "bilinmiyor") + "." + ["hidrofor", "kuyu"].map(function (h) { return s.izin[h] ? "<br>" + ADI[h] + " " + gun(s.izin[h]) + " " + saat(s.izin[h]) + "'a kadar kapatmayacak." : ""; }).join("") + "</span></div>";
  }
  function suBas(x) {
    var h = x.split(".")[0], is = x.split(".")[1];
    var git = function () { return fetch("/api/telefon/su-bekci", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ ne: h, is: is, id: x.split(".")[2], on: !D.su.yetki[h] }) }).then(function (r) { return r.json(); }).then(function (j) { if (j.error) throw new Error(j.error); D.su = j.su; if (acik) pencere(); ciz(); }).catch(function (e) { if (typeof toast === "function") toast(e.message || "Olmadı"); }); };
    if (is === "ac" && typeof sor === "function") { kutu.classList.remove("show"); sor((h === "kuyu" ? "Kuyu" : "Hidrofor") + " açılsın mı?" + ((D.su.kesildi[h] || {}).don ? "" : " Boruyu kontrol ettin mi?"), "Evet, aç").then(function (v) { kutu.classList.add("show"); if (v) git(); }); } else git();
  }
  // mudurun / bahcivanin yazisi: ozet + maddeler (renk: bilgi hangi ajandan geldiyse)
  function yazi(y) {
    return '<div class="ajoz">' + esc(y.ozet) + "</div>" + (y.maddeler || []).map(function (m) {
      var a = AJ[m.kim]; return '<div class="ajs"><i style="background:' + (a ? a.renk : "#9fb0d6") + '"></i><div><b' + (m.onem ? ' style="color:#ffb27a"' : "") + ">" + esc(m.metin) + "</b><small>" + (a ? a.ad : "Evin sayıları") + "</small></div></div>"; }).join("");
  }
  function pencere() {
    var a = AJ[acik], h = hal(acik), x = bul(acik), ic = "";
    if (acik === "tus") ic = tusHtml();
    else {
      var sat = function (k, v) { return '<div class="ajdt"><small>' + k + "</small><span>" + v + "</span></div>"; };
      ic = sat("Görevi", a.is) + sat("Ne zaman", a.ne);
      if (acik === "mudur") ic = suHtml() + ic;
      if (x) ic += (x.bit ? sat(h.calis ? "Şu an" : "Sıradaki rapor", h.calis ? "Çalışıyor" : gun(x.bit) + " " + saat(x.bit) + " · <b>" + h.yazi + "</b>") : "")
        + (x.yazilar ? x.yazilar.map(function (y, i) { var b = gun(y.t) + " " + saat(y.t); return i ? '<details class="ajes"><summary>' + b + "</summary>" + yazi(y) + "</details>" : '<div class="ajdt"><small>Son yazısı · ' + b + "</small></div>" + yazi(y) + (x.yazilar[1] ? '<div class="ajg2">Öncekiler</div>' : ""); }).join("")
          : ODA[acik] ? sat("Son yazısı", acik === "mudur" ? "İlk özetini " + (x.bit ? gun(x.bit) + " " + saat(x.bit) + " gibi yazacak." : "bekliyor.") : "Yazın başlayacak.") : sat("Son rapor", x.son ? gun(x.son) + " " + saat(x.son) + (x.yazi ? "<br>" + esc(x.yazi) : "") : x.onceki ? gun(x.onceki) + " " + saat(x.onceki) + " turu" : "Henüz yok"));
      else if (acik === "nobet") ic += sat("Son bakış", D.nobet.son ? once(Date.parse(D.nobet.son.replace(" ", "T") + ":00+03:00") / 1000) : "Henüz bakmadı");
      if (a.rapor && x.son) ic += '<button class="ajr2" data-r="1">Raporu aç</button>';
    }
    kutu.innerHTML = '<div class="ajp" style="border-top-color:' + a.renk + '"><div class="ajh">' + yuz3(acik) + "<b>" + a.ad + '<small class="' + (h.calis ? "c" : "") + '">' + h.yazi + '</small></b><button class="ajx" aria-label="Kapat">✕</button></div><div class="aji">' + ic + "</div></div>";
  }
  var kutu = document.createElement("div"); kutu.className = "alanOv"; kutu.id = "ajOv";
  function ac(id) { if (!D) { bekle = id; return; } acik = id; pencere(); kutu.classList.add("show"); }
  function kapat() { kutu.classList.remove("show"); acik = null; }
  kutu.addEventListener("click", function (e) {
    var f = e.target.closest("[data-f]");
    var su = e.target.closest("[data-su]");
    if (e.target === kutu || e.target.closest(".ajx")) kapat();
    else if (su) { e.preventDefault(); suBas(su.dataset.su); }
    else if (f) { filtre = f.dataset.f; pencere(); }
    else if (e.target.closest("[data-r]")) { kapat(); location.hash = "#rapor"; }
  });

  function mudurNot() {
    var x = bul("mudur"), y = x && x.yazilar && x.yazilar[0], s = D.su, u = !s ? "" : ["hidrofor", "kuyu"].map(function (h) { var a = h === "kuyu" ? "kuyuyu" : "hidroforu"; return s.uyari[h] ? s.uyari[h].baslik + ", " + a + " kapatmak üzereyim. İstemezsen dokun." : s.kesildi[h] ? s.kesildi[h].baslik + " diye " + a + " kapattım. Dokun." : ""; }).filter(Boolean).join("<br>");
    if (u) u = '<div class="ajmn u" data-aj="mudur" role="button">' + u + "</div>";
    return u + (!y ? "" : '<div class="ajmn" data-aj="mudur" role="button"><small>' + gun(y.t) + " " + saat(y.t) + "</small>" + esc(y.ozet) + (y.maddeler.length ? "<em>" + y.maddeler.length + " not daha ›</em>" : "") + "</div>");
  }
  function ciz() {
    var el = document.getElementById("ajOfis"); if (!el || !D) return;
    var z = D.liste.filter(function (x) { return x.bit; }).sort(function (a, b) { return a.bit - b.bit; })[0], h = z && hal(z.id), l = satirlar(D.tus.filter(function (x) { return x.kim !== DIS && OTO.indexOf(x.kim) < 0; })).slice(0, 3);
    var h0 = (z ? '<div class="card ajk1" data-aj="' + z.id + '" role="button"><span><small>' + (h.calis ? "Şu an çalışıyor" : "Sıradaki · " + gun(z.bit) + " " + saat(z.bit)) + "</small>" + AJ[z.id].ad + '</span><b style="color:' + (h.calis ? "#4ade80" : AJ[z.id].renk) + '">' + (h.calis ? "Yazıyor" : kalan(z.bit - simdi())) + "</b></div>" : "")
      + '<div class="ajo">' + oda("mudur") + mudurNot() + "</div>"
      + '<div class="ajo">' + ofis3() + "</div>"
      + '<div class="ajo">' + oda("bahce") + "</div>"
      + '<div class="card ajt" data-aj="tus" role="button"><div class="ajg2" style="margin-top:0">Son basılan tuşlar</div>' + (l.length ? l.map(satir).join("") : '<p class="ajn">Henüz kayıt yok.</p>') + '<div class="ajh2">Hepsini gör</div></div>';
    if (el.ajSon !== h0) { el.ajSon = h0; el.innerHTML = h0; }      // degismediyse dokunma: resim yanip sonmesin
  }
  document.addEventListener("click", function (e) { var m = e.target.closest && e.target.closest("#ajOfis [data-aj]"); if (m) ac(m.getAttribute("data-aj")); });
  function yukle() {
    return fetch("/api/telefon/ajanlar", { cache: "no-store" }).then(function (r) { if (!r.ok) throw 0; return r.json(); }).then(function (j) {
      D = j; fark = j.simdi - Date.now() / 1000; son = Date.now(); ciz(); if (bekle) { var b = bekle; bekle = null; ac(b); } if (acik && acik !== "tus") pencere();
    }).catch(function () { if (!D) { var el = document.getElementById("ajOfis"); if (el) el.innerHTML = '<div class="card"><p class="ajn">Ajanlara ulaşılamadı, birazdan yine denenecek.</p></div>'; } });
  }
  function tik() { if (!gorunur || document.hidden) return; if (Date.now() - son > 55000) yukle(); else if (D) ciz(); }
  window.Ajanlar = { goster: function (v) {
    gorunur = v; if (!v) { kapat(); clearInterval(sayac); sayac = null; return; }
    if (!kutu.parentNode) document.body.appendChild(kutu);
    yukle(); if (!sayac) sayac = setInterval(tik, 20000);
  }, ac: ac };
  document.addEventListener("visibilitychange", function () { if (!document.hidden && gorunur) yukle(); });
  if (document.querySelector("#pg-ajan.show")) window.Ajanlar.goster(true);

  var st = document.createElement("style");
  st.textContent = ".ajmn.u{background:#7d2230;font-weight:600}.ajsu{background:#7d2230;border-radius:12px;padding:10px 12px;font-size:13px;line-height:1.45;text-align:left;margin:4px 0 8px}.ajsu button{display:block;width:100%;margin-top:8px;padding:10px;border:0;border-radius:10px;background:#fff;color:#7d2230;font:inherit;font-weight:700}.ajsy{display:flex;align-items:center;text-align:left;font-size:13.5px;font-weight:600;padding:8px 0 10px}.ajsy span{flex:1;padding-right:10px}.ajsy small{display:block;font-size:11px;font-weight:400;color:#9aa6b6;line-height:1.4;margin-top:2px}.ajsw{flex:0 0 46px;height:26px;border:0;border-radius:13px;background:#465069;padding:3px;text-align:left}.ajsw i{display:block;width:20px;height:20px;border-radius:50%;background:#fff;transition:margin .2s}.ajsw.on{background:#2fae66}.ajsw.on i{margin-left:20px}"
    + ".ajmn{padding:10px 13px 11px;background:#1c2336;font-size:13px;line-height:1.45;color:#eef2fb;text-align:left;cursor:pointer}.ajmn small{display:block;font-size:11px;color:#ffd27a;margin-bottom:2px}.ajmn em{display:block;font-style:normal;font-size:12px;font-weight:600;color:#9fd8ff;margin-top:4px}.ajoz{font-size:14px;line-height:1.5;text-align:left;margin:4px 0 8px}.ajes{border-top:1px solid rgba(150,170,235,.1);text-align:left}.ajes summary{padding:9px 0;font-size:12.5px;color:#c4cede}.ajo{border-radius:18px;overflow:hidden;border:1px solid rgba(150,170,235,.2);margin-bottom:8px;font-family:inherit}.ajo text{font-family:inherit}.ajo g{outline:none}"
    + ".ajk1{display:flex;align-items:center;justify-content:space-between;font-size:14px;font-weight:700;cursor:pointer}.ajk1 small{display:block;font-size:11px;font-weight:500;color:#9aa6b6;margin-bottom:1px}.ajk1 b{font-size:17px;white-space:nowrap;margin-left:8px}"
    + ".ajs{display:flex;align-items:center;padding:7px 0;border-top:1px solid rgba(150,170,235,.1);text-align:left}.ajs i{flex:0 0 8px;height:8px;border-radius:50%;margin-right:10px}.ajs div{flex:1;min-width:0}.ajs b,.alanOv .ajs b{display:block;font-size:12.5px;font-weight:600;margin:0;line-height:1.3}.ajs small{display:block;font-size:11px;color:#9aa6b6;line-height:1.35}.ajs em{font-style:normal;font-size:12px;color:#c4cede;margin-left:8px;font-variant-numeric:tabular-nums}"
    + ".ajg2{font-size:12px;font-weight:700;color:#9fb0d6;margin:12px 0 5px;text-align:left}.ajg2+.ajs{border-top:0}.ajt{cursor:pointer}.ajh2{font-size:12px;font-weight:600;color:#9fd8ff;padding-top:8px;border-top:1px solid rgba(150,170,235,.1)}.ajn{font-size:12px;color:#9aa6b6;line-height:1.45;margin:6px 0;text-align:left}"
    + ".ajp{width:92%;max-width:440px;max-height:84%;display:flex;flex-direction:column;background:#1c2336;border:1px solid rgba(150,170,235,.2);border-top:4px solid;border-radius:20px;overflow:hidden}.ajh{display:flex;align-items:center;padding:10px 14px 8px}.ajh b{flex:1;font-size:16px;margin-left:10px;text-align:left}.ajh b small{display:block;font-size:12px;font-weight:600;color:#9fb0d6;margin-top:2px}.ajh b small.c{color:#4ade80}.ajx{width:36px;height:36px;border:0;border-radius:12px;background:rgba(255,255,255,.08);color:#e9eef5;font-size:15px}"
    + ".aji{overflow-y:auto;padding:4px 14px 14px;-webkit-overflow-scrolling:touch}.ajdt{padding:9px 0;border-top:1px solid rgba(150,170,235,.1);text-align:left}.ajdt small{display:block;font-size:11px;color:#9aa6b6;margin-bottom:2px}.ajdt span{font-size:13px;line-height:1.45}.ajr2{width:100%;margin-top:8px;padding:11px;border:0;border-radius:12px;background:#2f6fe0;color:#fff;font:inherit;font-size:13.5px;font-weight:700}"
    + ".ajf{display:flex;margin:4px 0 6px}.ajf button{flex:1;font:inherit;font-size:12px;font-weight:600;color:#c4cede;background:rgba(255,255,255,.07);border:0;border-radius:10px;padding:8px 4px;margin-right:6px}.ajf button:last-child{margin-right:0}.ajf button.on{background:#2f6fe0;color:#fff}"
    + "@media (prefers-reduced-motion:no-preference){.ajc .ajb{animation:ajB 1.6s ease-in-out infinite}.ajc .aje1{animation:ajE .36s ease-in-out infinite alternate}.ajc .aje2{animation:ajE .36s .18s ease-in-out infinite alternate}.ajy{animation:ajY 1.4s infinite}.ajg{animation:ajG 4.6s infinite;transform-box:fill-box;transform-origin:center}.ajz{animation:ajZ 3s ease-in-out infinite}.ajk{animation:ajB 2.2s ease-in-out infinite}}"
    + "@keyframes ajB{50%{transform:translateY(-1.5px)}}@keyframes ajE{to{transform:translateY(-3px)}}@keyframes ajY{50%{opacity:.25}}@keyframes ajG{0%,94%,100%{transform:scaleY(1)}97%{transform:scaleY(.1)}}@keyframes ajZ{50%{opacity:.35;transform:translateY(-3px)}}";
  document.head.appendChild(st);
})();
