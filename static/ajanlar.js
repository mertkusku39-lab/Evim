/* Telefondaki "Ajanlar" ofisi (Mert 2026-12-30: "ofis gibi bir sey yap, gorsel", "rapor vermesine kac dakika kaldigini yaz",
   "kimden ne tusa basti, onlar da gozuksun; acilir pencere olabilir, istersen onu da ajan olarak goster").
   Masaya dokununca o ajanin penceresi acilir. Veri: /api/telefon/ajanlar, saatler ajanlar.py'de. */
(function () {
  "use strict";
  var AJ = {
    aksam:    { ad: "Akşam raporcusu", renk: "#ff9f5a", is: "Köy kameralarının gün boyu gördüklerine bakar, akşam raporunu yazar.", ne: "Her gün 21:00 gibi", rapor: 1 },
    gece:     { ad: "Gece raporcusu", renk: "#8f8cff", is: "Gece kameralarda ne olduğuna bakar, tavukların çıkış saatini bulur, sabah raporunu yazar.", ne: "Her gün 10:00 gibi", rapor: 1 },
    kanarya:  { ad: "Kanarya bakıcısı", renk: "#ffd84d", is: "Kanaryaların suluklarına kameradan bakar, su azaldıysa bildirim yollar.", ne: "Her gün 21:15 gibi" },
    foto:     { ad: "Yedek kontrolcüsü", renk: "#5fd3a5", is: "Fotoğraf yedekleri ve gece yedeği sağlam mı diye bakar. Sorun varsa Burgaz ekranına not düşer.", ne: "Her gün 13:30 gibi" },
    guvenlik: { ad: "Güvenlik devriyesi", renk: "#5aa9ff", is: "Sunucuda virüs, dışarı veri kaçışı ve açık kapı var mı diye gezer, sonucu sohbete yazar.", ne: "3 günde bir 19:25 gibi" },
    durum:    { ad: "Durum raporcusu", renk: "#ff7fa8", is: "Kameralar, laptop, yedekler, boş yer ve elektriğe bakar, sohbete kısa bir rapor yazar.", ne: "2 günde bir 13:18 gibi" },
    nobet:    { ad: "Laptop nöbetçisi", renk: "#63d8e8", is: "Laptopun içinde durur. Tanımadığı program, yeni bağlantı ve yanlış PIN denemelerine bakar.", ne: "Durmadan çalışır" },
    tus:      { ad: "Tuş takipçisi", renk: "#c98bff", is: "Hangi ekrandan neye basıldığını yazar.", ne: "Durmadan çalışır" }
  };
  var SIRA = ["aksam", "gece", "kanarya", "foto", "guvenlik", "durum", "nobet", "tus"];
  var D = null, fark = 0, acik = null, filtre = "ekran", gorunur = false, sayac = null, son = 0;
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
    if (simdi() >= x.bas) return { calis: 1, yazi: k > 0 ? "Yazıyor · " + kalan(k) : "Bitmek üzere" };
    return { yazi: kalan(k) + " kaldı", uyku: k > 43200, yakin: k < 3600 };
  }

  // ---- cizim: her masa 128 x 126, robot masanin arkasinda ----
  var ESYA = {
    aksam: '<g transform="translate(88 40)"><rect x="0" y="0" width="22" height="13" rx="3" fill="#e9edf6"/><path d="M22 4l7-3v11l-7-3z" fill="#b9c2d6"/><circle cx="7" cy="6.500" r="3.600" fill="#27304a"/><circle cx="7" cy="6.500" r="1.500" fill="#ff9f5a"/><circle class="ajy" cx="17" cy="3.500" r="1.500" fill="#ff4d4d"/><path d="M11 13v7M5 21h12" stroke="#b9c2d6" stroke-width="2.500" stroke-linecap="round"/></g>',
    gece: '<g transform="translate(90 34)"><circle cx="11" cy="9" r="15" fill="#ffe9a0" opacity=".13"/><path d="M15 1a9 9 0 1 0 4.500 13A8 8 0 0 1 15 1z" fill="#ffe28a"/><path d="M11 18v8M4 27h14" stroke="#8a93ab" stroke-width="2.500" stroke-linecap="round"/></g>',
    kanarya: '<g transform="translate(86 26)"><path d="M2 34V13a12 12 0 0 1 24 0v21z" fill="rgba(255,255,255,.07)" stroke="#d9c07a" stroke-width="1.600"/><path d="M8 33V4.500M14 33V1M20 33V4.500" stroke="#d9c07a" stroke-width="1"/><g class="ajk"><ellipse cx="14" cy="21" rx="6.500" ry="5" fill="#ffdf3f"/><circle cx="18.500" cy="16" r="3.800" fill="#ffdf3f"/><path d="M22 15.500l3.500 1-3.500 1.400z" fill="#ff8f2e"/><circle cx="19.300" cy="15.400" r=".9" fill="#222"/><path d="M8 20l-5-1.500 4 5z" fill="#f2c420"/></g><path d="M1 34.500h26" stroke="#d9c07a" stroke-width="2.500" stroke-linecap="round"/></g>',
    foto: '<g transform="translate(86 36)"><rect x="6" y="-1" width="23" height="19" rx="2" fill="#cfd6e6" transform="rotate(9 17 8)"/><rect x="0" y="3" width="25" height="20" rx="2" fill="#fff"/><rect x="2.500" y="5.500" width="20" height="13" fill="#7fc6ff"/><path d="M2.500 18.500l6-7 4.500 4.500 3.500-3 6 5.500z" fill="#3f9e6b"/><circle cx="17.500" cy="9" r="2" fill="#ffe27a"/></g>',
    guvenlik: '<g transform="translate(90 34)"><path d="M12 0l11 4v8c0 7-4.500 11.500-11 14C5.500 23.500 1 19 1 12V4z" fill="#3d86e8"/><path d="M12 3l8 3v6c0 5.400-3.300 8.900-8 11z" fill="#6cb0ff"/><path d="M7 12.500l3.600 3.600L17.500 9" fill="none" stroke="#fff" stroke-width="2.600" stroke-linecap="round" stroke-linejoin="round"/></g>',
    durum: '<g transform="translate(90 32)"><rect x="0" y="2" width="22" height="28" rx="3" fill="#b9825a"/><rect x="2.500" y="5" width="17" height="23" rx="1.500" fill="#fff"/><rect x="7" y="0" width="8" height="5" rx="2" fill="#8f98ad"/><path d="M5.500 24v-5M9.500 24v-9M13.500 24v-6M17 24V12" stroke="#ff7fa8" stroke-width="2.600"/></g>',
    nobet: '<g transform="translate(83 40)"><rect x="3" y="0" width="28" height="18" rx="2" fill="#3a4562"/><rect x="5" y="2" width="24" height="14" rx="1" fill="#0f1a2c"/><path class="ajr" d="M7 10h5l2.500-5 3.500 8 2-3h7" fill="none" stroke="#63d8e8" stroke-width="1.500" stroke-linejoin="round"/><path d="M0 19h34l-2 3H2z" fill="#8f98ad"/></g>',
    tus: '<g transform="translate(88 34)"><rect x="0" y="0" width="24" height="28" rx="4" fill="#f1f3f9"/><rect x="3" y="3" width="8" height="22" rx="2" fill="#d5dbe8"/><rect x="13" y="3" width="8" height="22" rx="2" fill="#d5dbe8"/><circle class="ajy" cx="7" cy="8" r="1.700" fill="#36d97c"/><circle cx="17" cy="8" r="1.700" fill="#9aa3b8"/></g>'
  };
  var SAPKA = {
    gece: '<path d="M38 20c2-15 20-20 32-8l9 9-6 2-9-6c2 2 3 4 3 5z" fill="#5b57c9"/><circle cx="78" cy="23" r="3.500" fill="#fff"/><rect x="36" y="17" width="34" height="5.500" rx="2.700" fill="#e9e8ff"/>',
    guvenlik: '<path d="M35 18c-1-9 6-13 17-13s18 4 17 13z" fill="#23407a"/><path d="M33 18h38c1 3-3 5-6 4.500H39c-3 .5-7-1.500-6-4.500z" fill="#16294f"/><path d="M52 8l1.600 3.200 3.500.5-2.500 2.500.6 3.500-3.200-1.700-3.200 1.700.6-3.500-2.500-2.500 3.500-.5z" fill="#ffd45e"/>',
    tus: '<path d="M34 34c-3-32 39-32 36 0" fill="none" stroke="#8e5fd0" stroke-width="3.500"/><rect x="29" y="28" width="7" height="13" rx="3.500" fill="#8e5fd0"/><rect x="68" y="28" width="7" height="13" rx="3.500" fill="#8e5fd0"/>'
  };
  function masa(id, x, y) {
    var a = AJ[id], h = hal(id), r = a.renk, uyku = h.uyku && !h.calis;
    var goz = uyku ? '<path d="M43 33q3 3 6 0M55 33q3 3 6 0" fill="none" stroke="' + r + '" stroke-width="2" stroke-linecap="round"/>'
      : '<g class="ajg"><rect x="43.500" y="29" width="5" height="7" rx="2.500" fill="' + r + '"/><rect x="55.500" y="29" width="5" height="7" rx="2.500" fill="' + r + '"/></g>' + '<path d="M49 39.500q3 2.500 6 0" fill="none" stroke="' + r + '" stroke-width="1.600" stroke-linecap="round"/>';
    return '<g class="ajm' + (h.calis ? " ajc" : "") + '" data-aj="' + id + '" role="button" tabindex="0" aria-label="' + a.ad + ", " + h.yazi + '" transform="translate(' + x + " " + y + ')" style="cursor:pointer">'
      + '<rect width="128" height="126" fill="transparent"/><ellipse cx="64" cy="121" rx="60" ry="5" fill="#000" opacity=".28"/>'
      + '<rect x="31" y="36" width="42" height="34" rx="12" fill="#2a3350"/>'                                     // koltuk
      + (h.calis ? '<ellipse cx="52" cy="40" rx="42" ry="34" fill="' + r + '" opacity=".13"/>' : "")
      + '<g class="ajb"><rect x="37" y="46" width="30" height="24" rx="9" fill="' + r + '"/><rect x="37" y="46" width="30" height="24" rx="9" fill="#000" opacity=".12"/><circle cx="52" cy="57" r="3.300" fill="#fff" opacity=".8"/>'
      + (SAPKA[id] && id !== "tus" ? "" : '<path d="M52 19v-7" stroke="#aeb7cc" stroke-width="2.200"/><circle class="' + (h.calis ? "ajy" : "") + '" cx="52" cy="10" r="3.200" fill="' + r + '"/>')
      + '<rect x="34" y="18" width="36" height="28" rx="11" fill="#e8ecf6"/><rect x="34" y="34" width="36" height="12" rx="6" fill="#c3cbdd" opacity=".55"/><rect x="38" y="23" width="28" height="19" rx="8" fill="#141b2e"/>' + goz + (SAPKA[id] || "") + "</g>"
      + (uyku ? '<g class="ajz" fill="#b9c4e6" font-weight="800"><text x="73" y="22" font-size="10">z</text><text x="80" y="13" font-size="13">z</text></g>' : "")
      + ESYA[id]
      + '<path d="M4 65h120l4 8H0z" fill="#c99a6b"/><path d="M4 65h120l1 2H3z" fill="#e3b98b"/>'                    // masa ustu
      + '<g class="aje1"><rect x="31" y="61" width="13" height="7" rx="3.500" fill="' + r + '"/></g><g class="aje2"><rect x="60" y="61" width="13" height="7" rx="3.500" fill="' + r + '"/></g>'
      + '<g transform="translate(9 52)"><path d="M0 2h11v9a3 3 0 0 1-3 3H3a3 3 0 0 1-3-3z" fill="#fff" opacity=".9"/><path d="M11 4c5-1 5 6 0 5" fill="none" stroke="#fff" stroke-width="1.800" opacity=".9"/></g>'
      + '<rect x="3" y="73" width="122" height="45" rx="4" fill="#7d5636"/><rect x="3" y="73" width="122" height="5" fill="#000" opacity=".18"/>'
      + '<rect x="8" y="79" width="112" height="35" rx="7" fill="#141a2b"/><rect x="8" y="79" width="3.500" height="35" rx="1.700" fill="' + r + '"/>'
      + '<text x="65.500" y="93" text-anchor="middle" font-size="11.300" font-weight="700" fill="#eef2fa">' + a.ad + '</text>'
      + '<text x="65.500" y="107.500" text-anchor="middle" font-size="11.300" font-weight="700" fill="' + (h.calis ? "#4ade80" : h.yakin ? "#ffc46b" : "#9fb0d6") + '" data-yz="' + id + '">' + h.yazi + "</text></g>";
  }
  function ofis() {
    var d = trz(simdi()), s = d.getUTCHours() + d.getUTCMinutes() / 60, gece = s < 7 || s >= 18.5, alaca = (s >= 7 && s < 8.5) || (s >= 17 && s < 18.5);
    var gok = gece ? ["#0b1230", "#25306a"] : alaca ? ["#4a5a9c", "#ff9e6b"] : ["#4aa3ee", "#bfe3ff"], ev = "", W = 280, i;
    for (i = 0; i < 9; i++) ev += '<rect x="' + (14 + i * 14) + '" y="' + (58 - [14, 22, 10, 26, 17, 12, 24, 15, 19][i]) + '" width="12" height="40" fill="' + (gece ? "#0a0f22" : "#3f5a86") + '" opacity=".85"/>' + (gece ? '<path d="M' + (17 + i * 14) + " " + (52 - [8, 14, 4, 17, 9, 5, 15, 8, 11][i]) + 'h3m2 5h3" stroke="#ffd98a" stroke-width="2"/>' : "");
    var ust = '<rect width="' + W + '" height="98" fill="#33406a"/><rect y="92" width="' + W + '" height="6" fill="#222b49"/>'
      + '<svg x="12" y="12" width="132" height="62" viewBox="12 12 132 62"><rect x="12" y="12" width="132" height="62" rx="5" fill="url(#ajGok)"/>'
      + (gece ? '<circle cx="122" cy="26" r="6.500" fill="#ffeeb5"/><circle cx="119" cy="24.500" r="6" fill="#141c43"/><path d="M30 22h.1M52 18h.1M74 27h.1M96 19h.1" stroke="#fff" stroke-width="1.800" stroke-linecap="round"/>' : '<circle cx="122" cy="28" r="8" fill="#ffe27a"/><path d="M34 28h18a4 4 0 0 0-3-7 7 7 0 0 0-13 1 4 4 0 0 0-2 6z" fill="#fff" opacity=".85"/>') + ev + "</svg>"
      + '<rect x="12" y="12" width="132" height="62" rx="5" fill="none" stroke="#dfe5f3" stroke-width="4"/><path d="M78 12v62" stroke="#dfe5f3" stroke-width="3"/><rect x="7" y="74" width="142" height="5" rx="2" fill="#dfe5f3"/>'
      + '<g transform="translate(182 42)"><circle r="21" fill="#f5f7fc"/><circle r="21" fill="none" stroke="#1b2340" stroke-width="3.500"/><path d="M0-16v3M16 0h-3M0 16v-3M-16 0h3" stroke="#1b2340" stroke-width="2"/><path d="M0 0V-9" id="ajAk" stroke="#1b2340" stroke-width="3" stroke-linecap="round" transform="rotate(' + (s % 12) * 30 + ')"/><path d="M0 0V-14" id="ajYe" stroke="#e2543f" stroke-width="2" stroke-linecap="round" transform="rotate(' + d.getUTCMinutes() * 6 + ')"/><circle r="2" fill="#1b2340"/></g>'
      + '<g transform="translate(219 14)"><rect width="50" height="58" rx="4" fill="#f3e9d2"/><rect width="50" height="58" rx="4" fill="none" stroke="#a87445" stroke-width="3"/><path d="M8 13h22M8 21h34" stroke="#a49a83" stroke-width="2.500"/><rect x="8" y="29" width="14" height="12" fill="#ffd84d"/><rect x="27" y="27" width="14" height="12" fill="#8fd3ff"/><rect x="18" y="43" width="14" height="10" fill="#ff9db8"/></g>'
      + '<g transform="translate(150 68)"><path d="M2 12h14l-2 15H4z" fill="#d97b4f"/><path d="M9 12C7 2 1 0-2-1 0 6 4 10 9 12c0-9 6-13 10-14 0 7-4 12-10 14-1-9 0-14 1-18 4 6 3 12-1 18z" fill="#4fb87b"/></g>';
    var H = 104 + Math.ceil(SIRA.length / 2) * 130 + 4, zemin = "";
    for (i = 98; i < H; i += 22) zemin += '<path d="M0 ' + i + "h" + W + '" stroke="#000" stroke-opacity=".13"/>';
    return '<svg viewBox="0 0 ' + W + " " + H + '" width="100%" style="display:block"><defs><linearGradient id="ajGok" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="' + gok[0] + '"/><stop offset="1" stop-color="' + gok[1] + '"/></linearGradient><linearGradient id="ajYer" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#3a3f5c"/><stop offset="1" stop-color="#272c45"/></linearGradient></defs>'
      + '<rect width="' + W + '" height="' + H + '" fill="url(#ajYer)"/>' + zemin + ust + SIRA.map(function (id, n) { return masa(id, n % 2 ? 146 : 6, 102 + Math.floor(n / 2) * 130); }).join("") + "</svg>";
  }


  // ---- gercekci ofis: Blender resmi (static/ajan-ofis.jpg) + canli gozler, saat ve isim levhalari ----
  var YER = {"aksam":{"l":[34.7,190.3,128.1,220.1],"g":[[75.2,127.5],[87.8,127.5]],"z":[109.3,116.5],"k":[29.7,96.2,133.1,227.3]},"gece":{"l":[152.0,190.3,244.6,220.1],"g":[[192.2,127.5],[204.8,127.5]],"z":[226.0,116.5],"k":[146.9,96.2,249.5,227.3]},"kanarya":{"l":[28.6,312.6,127.4,343.3],"g":[[71.5,245.9],[84.8,245.9]],"z":[107.5,234.0],"k":[23.3,213.0,132.7,350.6]},"foto":{"l":[152.7,312.6,250.5,343.3],"g":[[195.2,245.9],[208.5,245.9]],"z":[230.9,234.0],"k":[147.3,213.0,255.7,350.6]},"guvenlik":{"l":[21.9,449.8,126.7,481.2],"g":[[67.3,378.8],[81.4,378.8]],"z":[105.5,365.7],"k":[16.2,344.1,132.3,488.9]},"durum":{"l":[153.4,449.8,257.2,481.2],"g":[[198.6,378.8],[212.7,378.8]],"z":[236.4,365.7],"k":[147.8,344.1,262.7,488.9]},"nobet":{"l":[14.2,604.8,125.8,637.1],"g":[[62.6,528.8],[77.6,528.8]],"z":[103.3,514.5],"k":[8.1,492.3,131.8,645.0]},"tus":{"l":[154.3,604.8,264.8,637.1],"g":[[202.4,528.8],[217.4,528.8]],"z":[242.7,514.5],"k":[148.3,492.3,270.6,645.0]},"saat":[[189.5,79.0],[204.0,79.0],[189.6,66.5]]}, OH = 655.2;
  function masa3(id) {
    var a = AJ[id], h = hal(id), y = YER[id], r = a.renk, uyku = h.uyku && !h.calis, g = y.g, b = (g[1][0] - g[0][0]) / 13, my = (g[0][0] + g[1][0]) / 2, l = y.l, mx = (l[0] + l[2]) / 2 + 1.5, lh = l[3] - l[1];
    var goz = g.map(function (q) { return uyku ? '<path d="M' + (q[0] - 3.6 * b) + " " + q[1] + "q" + 3.6 * b + " " + 3.4 * b + " " + 7.2 * b + ' 0" fill="none" stroke="' + r + '" stroke-width="' + 1.9 * b + '" stroke-linecap="round"/>'
      : '<rect x="' + (q[0] - 2.3 * b) + '" y="' + (q[1] - 3.6 * b) + '" width="' + 4.6 * b + '" height="' + 7.2 * b + '" rx="' + 2.3 * b + '" fill="' + r + '"/>'; }).join("");
    return '<g class="' + (h.calis ? "ajc" : "") + '" data-aj="' + id + '" role="button" aria-label="' + a.ad + ", " + h.yazi + '" style="cursor:pointer"><rect x="' + y.k[0] + '" y="' + y.k[1] + '" width="' + (y.k[2] - y.k[0]) + '" height="' + (y.k[3] - y.k[1]) + '" fill="transparent"/>'
      + '<g filter="url(#ajIs)"><g class="' + (uyku ? "" : "ajg") + '">' + goz + "</g>" + (uyku ? "" : '<path d="M' + (my - 2.6 * b) + " " + (g[0][1] + 5.6 * b) + "q" + 2.6 * b + " " + 2.4 * b + " " + 5.2 * b + ' 0" fill="none" stroke="' + r + '" stroke-width="' + 1.4 * b + '" stroke-linecap="round"/>') + "</g>"
      + (uyku ? '<g class="ajz" fill="#dfe6ff" font-weight="800"><text x="' + (y.z[0] - 3) + '" y="' + (y.z[1] + 9) + '" font-size="9">z</text><text x="' + (y.z[0] + 3) + '" y="' + (y.z[1] + 2) + '" font-size="12">z</text></g>' : "")
      + '<text x="' + mx + '" y="' + (l[1] + lh * .40) + '" text-anchor="middle" font-size="' + Math.min(10.4, (l[2] - l[0]) / 9.3).toFixed(1) + '" font-weight="700" fill="#f4f6fc">' + a.ad + '</text><text x="' + mx + '" y="' + (l[1] + lh * .80) + '" text-anchor="middle" font-size="' + Math.min(10.4, (l[2] - l[0]) / 9.3).toFixed(1) + '" font-weight="700" fill="' + (h.calis ? "#4ade80" : h.yakin ? "#ffc46b" : "#b3c1e6") + '">' + h.yazi + "</text></g>";
  }
  function yuz3(id) {
    var y = YER[id], gx = (y.g[0][0] + y.g[1][0]) / 2, b = (y.g[1][0] - y.g[0][0]) / 13, w = 74 * b;
    return '<svg viewBox="' + (gx - w / 2) + " " + (y.g[0][1] - 29 * b) + " " + w + " " + w + '" width="56" height="56" style="border-radius:14px">' + '<image href="/static/ajan-ofis.jpg?v=1" width="280" height="' + OH + '" preserveAspectRatio="none"/>' + masa3(id) + "</svg>";
  }
  function ofis3() {
    var d = trz(simdi()), dk = d.getUTCMinutes(), s = d.getUTCHours() % 12 + dk / 60, c = YER.saat[0], R = YER.saat[1][0] - c[0], RY = c[1] - YER.saat[2][1];
    var ibre = function (aci, boy, kal, renk) { return '<path d="M' + c[0] + " " + c[1] + "L" + (c[0] + Math.sin(aci) * R * boy) + " " + (c[1] - Math.cos(aci) * RY * boy) + '" stroke="' + renk + '" stroke-width="' + kal + '" stroke-linecap="round"/>'; };
    return '<svg viewBox="0 0 280 ' + OH + '" width="100%" style="display:block"><defs><filter id="ajIs" x="-60%" y="-60%" width="220%" height="220%"><feGaussianBlur stdDeviation="1.6" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter></defs><image href="/static/ajan-ofis.jpg?v=1" width="280" height="' + OH + '" preserveAspectRatio="none"/>'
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
  function pencere() {
    var a = AJ[acik], h = hal(acik), x = bul(acik), ic = "";
    if (acik === "tus") ic = tusHtml();
    else {
      var sat = function (k, v) { return '<div class="ajdt"><small>' + k + "</small><span>" + v + "</span></div>"; };
      ic = sat("Görevi", a.is) + sat("Ne zaman", a.ne);
      if (x) ic += (x.bit ? sat(h.calis ? "Şu an" : "Sıradaki rapor", h.calis ? "Çalışıyor" : gun(x.bit) + " " + saat(x.bit) + " · <b>" + h.yazi + "</b>") : "")
        + sat("Son rapor", x.son ? gun(x.son) + " " + saat(x.son) + (x.yazi ? "<br>" + esc(x.yazi) : "") : x.onceki ? gun(x.onceki) + " " + saat(x.onceki) + " turu" : "Henüz yok");
      else if (acik === "nobet") ic += sat("Son bakış", D.nobet.son ? once(Date.parse(D.nobet.son.replace(" ", "T") + ":00+03:00") / 1000) : "Henüz bakmadı");
      if (a.rapor && x.son) ic += '<button class="ajr2" data-r="1">Raporu aç</button>';
    }
    kutu.innerHTML = '<div class="ajp" style="border-top-color:' + a.renk + '"><div class="ajh">' + yuz3(acik) + "<b>" + a.ad + '<small class="' + (h.calis ? "c" : "") + '">' + h.yazi + '</small></b><button class="ajx" aria-label="Kapat">✕</button></div><div class="aji">' + ic + "</div></div>";
  }
  var kutu = document.createElement("div"); kutu.className = "alanOv"; kutu.id = "ajOv";
  function ac(id) { if (!D) return; acik = id; pencere(); kutu.classList.add("show"); }
  function kapat() { kutu.classList.remove("show"); acik = null; }
  kutu.addEventListener("click", function (e) {
    var f = e.target.closest("[data-f]");
    if (e.target === kutu || e.target.closest(".ajx")) kapat();
    else if (f) { filtre = f.dataset.f; pencere(); }
    else if (e.target.closest("[data-r]")) { kapat(); location.hash = "#rapor"; }
  });

  function ciz() {
    var el = document.getElementById("ajOfis"); if (!el || !D) return;
    var z = D.liste.filter(function (x) { return x.bit; }).sort(function (a, b) { return a.bit - b.bit; })[0], h = z && hal(z.id), l = satirlar(D.tus.filter(function (x) { return x.kim !== DIS && OTO.indexOf(x.kim) < 0; })).slice(0, 3);
    el.innerHTML = (z ? '<div class="card ajk1" data-aj="' + z.id + '" role="button"><span><small>' + (h.calis ? "Şu an çalışıyor" : "Sıradaki rapor · " + gun(z.bit) + " " + saat(z.bit)) + "</small>" + AJ[z.id].ad + '</span><b style="color:' + (h.calis ? "#4ade80" : AJ[z.id].renk) + '">' + (h.calis ? "Yazıyor" : kalan(z.bit - simdi())) + "</b></div>" : "")
      + '<div class="ajo">' + ofis3() + "</div>"
      + '<div class="card ajt" data-aj="tus" role="button"><div class="ajg2" style="margin-top:0">Son basılan tuşlar</div>' + (l.length ? l.map(satir).join("") : '<p class="ajn">Henüz kayıt yok.</p>') + '<div class="ajh2">Hepsini gör</div></div>';
  }
  document.addEventListener("click", function (e) { var m = e.target.closest && e.target.closest("#ajOfis [data-aj]"); if (m) ac(m.getAttribute("data-aj")); });
  function yukle() {
    return fetch("/api/telefon/ajanlar", { cache: "no-store" }).then(function (r) { if (!r.ok) throw 0; return r.json(); }).then(function (j) {
      D = j; fark = j.simdi - Date.now() / 1000; son = Date.now(); ciz(); if (acik && acik !== "tus") pencere();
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
  st.textContent = ".ajo{border-radius:18px;overflow:hidden;border:1px solid rgba(150,170,235,.2);margin-bottom:8px;font-family:inherit}.ajo text{font-family:inherit}.ajo g{outline:none}"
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
