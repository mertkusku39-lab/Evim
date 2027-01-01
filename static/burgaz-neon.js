/* Burgaz tabletinin yeni ekrani (Mert 2026-12-29, "yükleyelim bunu"). templates/burgaz.html'deki verileri ve islevleri kullanir;
   eski duzen sayfada gizli durur (?eski=1 ile acilir). Ev gorseli depoda degil: /burgaz3d/resim (giris ister). */
(function () {
  if (!document.documentElement.classList.contains("neon")) return;
  const W = 880, H = 528;
  // gorseldeki yerler (0-1): Blender kamerasindan hesaplandi
  const N = { ampul: [.7393, .6187], salon: [.6659, .4898], yatak: [.6518, .2005], giris: [.4839, .6538], mutfak: [.2905, .7732], dis: [.5437, .628], tv: [.6174, .3099], ketil: [.3927, .7033], kombi: [.139, .868], kamera: [.6285, .659], klima: [.8409, .5631], bpriz: [.4099, .1107], bhar: [.4212, .2476], bfan: [.5434, .1298], ayna: [.4535, .16] };
  const SEM = {
    amp: '<path d="M9 18h6M10 21h4M8.500 15c-1.600-1.200-2.500-3-2.500-5a6 6 0 0 1 12 0c0 2-.9 3.800-2.500 5z"/>', ser: '<rect x="3" y="8" width="18" height="8" rx="2"/><path d="M7.500 12h.01M12 12h.01M16.500 12h.01"/>',
    kap: '<path d="M6 21V4h12v17M3.500 21h17M14.500 12.500h.01"/>', gar: '<path d="M3 21V9l9-5 9 5v12M7 21v-9h10v9M7 16h10"/>', tv: '<rect x="3" y="5" width="18" height="12" rx="2"/><path d="M8 21h8"/>',
    ter: '<path d="M10 14V5a2 2 0 0 1 4 0v9a4 4 0 1 1-4 0zM12 9v8"/>', ket: '<path d="M7 9h9l1.500 11h-12zM9 9a3 3 0 0 1 5 0M16.500 11h2.500a1.500 1.500 0 0 1 0 5h-2M6.500 12L4 10"/>',
    ale: '<path d="M12 3c1 4 5 5.500 5 10.500a5 5 0 0 1-10 0c0-2 1-3 2-4 .5 1.500 1 2 2 2.500C11 9 11 6 12 3z"/>', rob: '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="9" r="2.500"/><path d="M7 17h10"/>',
    cik: '<path d="M10 4H5v16h5M14 8l4 4-4 4M18 12H9"/>', net: '<path d="M4 10a12 12 0 0 1 16 0M7 13.500a7.500 7.500 0 0 1 10 0M12 18h.01"/>', sun: '<rect x="4" y="4" width="16" height="7" rx="1.500"/><rect x="4" y="13" width="16" height="7" rx="1.500"/><path d="M8 7.500h.01M8 16.500h.01"/>',
    ilac: '<path d="M10.500 20.500a5 5 0 0 1-7-7l7-7a5 5 0 0 1 7 7zM7 10l7 7M16 3v0"/>', vid: '<rect x="3" y="6" width="12" height="12" rx="2"/><path d="M15 10.500l6-3v9l-6-3z"/>', ay: '<path d="M20 14.500A8.500 8.500 0 0 1 9.500 4 8.500 8.500 0 1 0 20 14.500z"/>', zil: '<path d="M6 17V11a6 6 0 0 1 12 0v6l1.500 2h-15zM10 21h4"/>',
    gun: '<circle cx="12" cy="12" r="4"/><path d="M12 3v2M12 19v2M3 12h2M19 12h2M5.600 5.600L7 7M17 17l1.400 1.400M5.600 18.400L7 17M17 7l1.400-1.400"/>', bul: '<path d="M7 18a4 4 0 0 1 0-8 5.500 5.500 0 0 1 10.500 1A3.500 3.500 0 0 1 17 18z"/>',
    yag: '<path d="M7 14a4 4 0 0 1 0-8 5.500 5.500 0 0 1 10.500 1A3.500 3.500 0 0 1 17 14zM8 17l-1 3M12.500 17l-1 3M17 17l-1 3"/>', kar: '<path d="M12 3v18M4.200 7.500l15.600 9M19.800 7.500l-15.600 9"/>', sis: '<path d="M4 8h16M6 12h12M4 16h16"/>', sim: '<path d="M7 13a4 4 0 0 1 0-8 5.500 5.500 0 0 1 10.500 1A3.500 3.500 0 0 1 17 13M13 11l-3 5h4l-3 5"/>',
    pil: '<rect x="2" y="7" width="17" height="10" rx="2"/><path d="M22 11v2M6 10v4M10 10v4M14 10v4"/>', art: '<path d="M12 5v14M5 12h14"/>', ara: '<path d="M4 16v-3l2-6h12l2 6v3zM4 13h16"/><circle cx="7.500" cy="17.500" r="1.500"/><circle cx="16.500" cy="17.500" r="1.500"/>',
    yak: '<path d="M4 21V5a2 2 0 0 1 2-2h7a2 2 0 0 1 2 2v16M3 21h13M6 9h7M15 11h2a2 2 0 0 1 2 2v4a1.500 1.500 0 0 0 3 0V9l-3-3"/>', top: '<circle cx="12" cy="12" r="9"/><path d="M12 8l4 3-1.500 4.500h-5L8 11zM12 3v5M20.500 10L16 11M17 19.500l-2.500-4M7 19.500l2.500-4M3.500 10L8 11"/>',
    dam: '<path d="M12 3c3 4 6 7.500 6 11a6 6 0 0 1-12 0c0-3.500 3-7 6-11z"/>' };
  // kombi: koy ekranindaki termosifonun cizimi (Mert 2026-12-29: "Köy ekranındaki ısıtıcı gibi olabilir")
  const KOMBI = `<svg class="nkm" viewBox="0 0 44 58"><path class="nkw" d="M12 12 q3 -4 0 -8"/><path class="nkw nkw2" d="M22 12 q3 -4 0 -8"/><path class="nkw nkw3" d="M32 12 q3 -4 0 -8"/><rect class="nkt2" x="6" y="16" width="32" height="40" rx="10"/><path class="nkc" d="M14 46 v-16 q4 -5 8 0 v12 q4 5 8 0 v-12"/></svg>`;
  // kettle: ayni tarzda cam surahi (Mert 2026-12-29); kaynarken su kizarir, kabarcik ve buhar cikar
  const KETIL = `<svg class="nkm" viewBox="0 0 44 58"><path class="nkw" d="M13 12 q3 -4 0 -8"/><path class="nkw nkw2" d="M20 12 q3 -4 0 -8"/><path class="nkw nkw3" d="M27 12 q3 -4 0 -8"/>
    <path class="nkc" d="M31 25h5a4.500 4.500 0 0 1 4.500 4.500v9a6 6 0 0 1-6 6h-1"/><path class="nkt2" d="M10 20h19a2 2 0 0 1 2 1.800l3 27a3 3 0 0 1-3 3.200H8a3 3 0 0 1-3-3.200l2-18-4-6.500a1 1 0 0 1 .9-1.500l4.300-.6A2 2 0 0 1 10 20z"/><path class="nksu" d="M9.300 34q5-3 10 0t11 0l1.600 14.500H7.700z"/><circle class="nkb" cx="14" cy="45" r="1.700"/><circle class="nkb nkb2" cx="20" cy="46" r="2"/><circle class="nkb nkb3" cx="26" cy="45" r="1.500"/><path class="nkc" d="M12 17h15M7 55.500h25"/></svg>`;
  const SIMSEK = `<svg viewBox="0 0 10 14"><path d="M6 0L0 8h4l-1 6 7-9H5.500z"/></svg>`;
  const ik = k => `<svg class="ni" viewBox="0 0 24 24">${SEM[k]}</svg>`;
  const dg = (id, r, i, ad, tik) => `<button class="nb n${r}" id="${id}" onclick="${tik}">${ik(i)}<span><b>${ad}</b><small></small></span></button>`;
  const e = document.createElement("main"); e.id = "ne";
  const olcu = (id, ad, r) => `<div class="nmt n${r}"><div class="nmu"><span>${ad}</span><b id="n${id}v">–</b></div><svg viewBox="0 0 289 30" preserveAspectRatio="none" id="n${id}g"></svg><p id="n${id}t"></p></div>`;
  e.innerHTML = `<div id="nsol"><div><a class="nb ngri ngeri" href="/secim">← Ekran seçimi</a><h1>Burgaz ev</h1><div id="nsaat"></div><div id="ntar"></div><div id="npuan" hidden></div></div>
    <div id="nmac" hidden></div><div class="noda" id="noda"></div>
    <div class="nel"><h3>Elektrik <span id="nelh">son 1 saat</span></h3>${olcu("v", "Voltaj", "amb")}${olcu("a", "Akım", "cam")}${olcu("g", "Güç", "mor")}</div><div id="ntk"></div>
    <div class="ngec"><button class="nb ntur" id="ngaz" onclick="showGaz()"></button><button class="nb namb" onclick="showBills()">Geçmiş faturalar</button></div></div>
    <div id="ns"><img id="nim_gece" alt=""><img id="nim_gunduz" alt="">${["serit", "yatak", "ayna"].map(k => `<img class="nl" id="nim_${k}" alt="">`).join("")}<svg id="nciz" viewBox="0 0 ${W} ${H}"></svg><div id="nkapn" style="left:${N.dis[0] * W}px;top:${N.dis[1] * H}px" hidden></div></div>
    <div id="nust"></div><button class="nb ngri" id="ngun" onclick="doUpdate()">Güncelle</button><div id="nbil" role="status"></div>
    <div id="nsag">${dg("nkapb", "yes", "kap", "Dış kapı", "nKapi(0)")}${dg("ngarb", "mav", "gar", "Garaj kapısı", "nKapi(1)")}${dg("ntvb", "cam", "tv", "Televizyon", "tvOff()")}${dg("nketb", "tur", "ket", "Kettle", "kettleTap()").replace(ik("ket"), KETIL)}${dg("nkomb", "mer", "ale", "Kombi", "kombiPower()").replace(ik("ale"), KOMBI)}${dg("nbilb", "gri", "zil", "Bildirimler", "nBildirim()")}</div>
    <div id="nyer" class="nb ngri" onclick="srvData && srvData.yedek_not ? nBildirim() : toggleSec('srv')"></div><div id="nhar"></div>
    <div id="nara"><button class="nb nyes" id="ilcBtn" onclick="Ilac.ac()">${ik("ilac")}İlaç<span id="ilcN"></span></button><button class="nb ncam" id="nkamb" onclick="bzCamOpen()">${ik("vid")}Salon kamerası</button><button class="nb namb" onclick="softMode()">${ik("ay")}Soft ışık</button><button class="nb npem" onclick="leaveStart()">${ik("cik")}Evden ayrılıyorum</button></div>
    <div id="ndok">${dg("nd_l", "amb", "amp", "Işıklar", "toggleSec('lights')")}${dg("nd_c", "mer", "ter", "İklimlendirme", "toggleSec('clima')")}${dg("nd_r", "yes", "rob", "Robotlar", "toggleSec('robot')")}${dg("nd_t", "pem", "tv", "TV", "tvShow()")}${dg("nd_h", "tur", "zil", "Hatırlatmalar", "toggleSec('rem')")}${dg("nd_i", "mav", "net", "İnternet", "toggleSec('net')")}${dg("nd_s", "gri", "sun", "Sunucu", "toggleSec('srv')")}</div>
    <div id="ninf"><button class="nb nyes" id="necz" onclick="nEczane()"></button><button class="nb ncam" id="ntrf" onclick="trfOpen()"></button><div class="nb ntur" id="nyak"></div></div>`;
  document.body.insertBefore(e, document.body.firstChild);

  // Bildirimler penceresi: eski ekranin uyari kutulari (butun secenekleriyle) buraya tasinir
  const bw = document.createElement("div"); bw.className = "ask"; bw.id = "nbw"; bw.onclick = x => { if (x.target === bw) bw.classList.remove("show"); };
  bw.innerHTML = `<div class="askbox lampbox"><div class="lhead"><b>Bildirimler</b><button class="lx" onclick="document.getElementById('nbw').classList.remove('show')">✕</button></div><div id="nbwi"><div id="nynot" hidden></div></div><div class="empty" id="nbwb">Yeni bildirim yok</div></div>`;
  document.body.appendChild(bw); ["remDue", "wellDue", "kural", "kuralKay"].forEach(k => $("nbwi").appendChild($(k)));
  window.nBildirim = () => bw.classList.add("show");

  // sadece degisince yaz: eski tablet yorulmasin
  const son = {};
  const yaz = (id, h) => { if (son[id] !== h) { son[id] = h; $(id).innerHTML = h; return true; } return false; };
  const alt = (id, t) => { if (son[id] !== t) { son[id] = t; $(id).querySelector("small").textContent = t; } };
  const sinif = (id, k, v) => { const c = $(id).classList; if (c.contains(k) !== !!v) c.toggle(k, !!v); };
  const gizle = (id, v) => { const x = $(id); if (x.hidden !== !!v) x.hidden = !!v; };
  const iki = n => String(n).padStart(2, "0");
  const gunFark = t => { const a = new Date(t * 1000), b = new Date(); a.setHours(12, 0, 0, 0); b.setHours(12, 0, 0, 0); return Math.round((b - a) / 864e5); };
  const zaman = (t, bugun) => { const g = gunFark(t), d = new Date(t * 1000); return g <= 0 ? (bugun || "") + hhmm(t) : g === 1 ? "dün " + hhmm(t) : d.toLocaleDateString("tr-TR", { day: "numeric", month: "short" }); };
  const once = t => { const m = Math.round((Date.now() / 1000 - t) / 60); return m < 1 ? "şimdi" : m < 60 ? m + " dk önce" : m < 1440 ? Math.floor(m / 60) + " sa önce" : Math.floor(m / 1440) + " gün önce"; };

  /* ---- isiklar ---- */
  const bzD = f => devices.find(d => !lowTr(d.name).includes("koy") && d.category !== "sp" && (d.switch_code || d.gangs) && f(lowTr(d.name), d));
  function lamba(k) {   // {d, code, on}
    const tus = c => { const d = bzD((n, d) => n.includes("salon") && (d.gangs || []).some(g => g.code === c)); return d && { d, code: c, on: d.gangs.find(g => g.code === c).on }; };
    const wc = c => { const d = bzD((n, d) => /(^|[^a-z])wc /.test(n) && (d.gangs || []).some(g => g.code === c)); return d && { d, code: c, on: d.gangs.find(g => g.code === c).on }; };   // "Wc sistemi": Tus 2 = ayna arkasi LED, Tus 1 = fan (Mert 2027-01-01)
    const tek = f => { const d = bzD(f); return d && { d, code: d.switch_code || d.gangs[0].code, on: !!d.on }; };
    if (k === "ayna" || k === "fan") return wc(k === "ayna" ? "switch_2" : "switch_1");
    return k === "serit" ? tus("switch_1") || tek(n => n.includes("salon") && n.includes("serit")) : k === "ampul" ? tus("switch_2") || tek(n => n.includes("salon") && n.includes("ampul"))
      : k === "yatak" ? tek(n => n.includes("yatak") && /isi[gk]/.test(n)) || tek(n => n.includes("yatak") && !NOT_LIGHT.some(x => n.includes(x))) : null;   // "Giriş kapısı spotlar" koyde, burada yok (Mert 2026-12-30)
  }
  // Mert 2026-12-29: salonu aydinlatan serit LED'dir (ampul.jpg genis salon isigi); ampul yalniz kendi yerinde parlar
  const LAMBA = [["ampul", "ampul", "amb", "amp", "Salon ampul"], ["serit", "salon", "amb", "ser", "Şerit LED"], ["yatak", "yatak", "amb", "ser", "Yatak odası ışığı"], ["ayna", "ayna", "amb", "ser", "Banyo ayna ışığı"]];
  LAMBA.forEach(([k, yer, r, i, ad]) => {
    const b = document.createElement("button"); b.className = "nam n" + r; b.id = "nam_" + k; b.setAttribute("aria-label", ad); b.hidden = true;
    b.style.left = N[yer][0] * W + "px"; b.style.top = N[yer][1] * H + "px"; b.innerHTML = `<span>${ik(i)}</span>`;
    b.onclick = () => { const x = lamba(k); if (!x) return; if (!x.d.online) { toast(ad + " çevrim dışı"); return; } flip(x.d.id, x.code); ev(); };
    $("ns").appendChild(b);
  });
  // gunes: 0 derecenin 4 altina inene kadar gunduz resmi
  function gunesYuk() {
    const t = Date.now() / 864e5 + 2440587.5 - 2451545, r = Math.PI / 180, g = (357.529 + .98560028 * t) * r, q = 280.459 + .98564736 * t;
    const L = (q + 1.915 * Math.sin(g) + .02 * Math.sin(2 * g)) * r, eg = 23.439 * r, ra = Math.atan2(Math.cos(eg) * Math.sin(L), Math.cos(L)), de = Math.asin(Math.sin(eg) * Math.sin(L));
    const ha = ((18.697374558 + 24.06570982441908 * t) * 15 + 27.36) * r - ra, fi = 41.4 * r;
    return Math.asin(Math.sin(fi) * Math.sin(de) + Math.cos(fi) * Math.cos(de) * Math.cos(ha)) / r;
  }
  let resimV = "";
  async function resimler() {
    let v = ""; try { v = (await (await fetch("/api/burgaz3d")).json()).v || ""; } catch (x) { return; }
    if (v && v !== resimV) { resimV = v; [["gece", "webp"], ["gunduz", "webp"], ["serit", "jpg", "ampul"], ["yatak", "jpg"], ["ayna", "jpg"]].forEach(([k, u, dosya]) => { $("nim_" + k).src = `/burgaz3d/resim?ad=${dosya || k}.${u}&v=${v}`; }); }
  }
  resimler(); setInterval(resimler, 60000);

  /* ---- evin ustundeki etiketler: [ad, renk, sol, ust, hedef, cizgi (0 alttan, 1 ustten, 2 sagdan), cizgi kaymasi] ---- */
  const ET = { salon: ["amb", 716, 322], yatak: ["yes", 560, 2], dis: ["yes", 346, 430, "dis", 1], ketil: ["gri", 300, 474, "ketil", 1], tv: ["gri", 708, 75, "tv", 3], hsalon: ["yes", 588, 452, "kamera", 1], hmutfak: ["gri", 44, 482, "mutfak", 1, 205], kombi: ["gri", 14, 340, "kombi", 0], klima: ["gri", 700, 158, "klima", 0], akim: ["cam", 398, 322], banyo: ["gri", 204, 4, "bpriz", 2], bfan: ["gri", 380, 4, "bfan", 2], bhar: ["gri", 30, 45, "bhar", 2] };
  Object.keys(ET).forEach(k => { const [r, x, y] = ET[k], d = document.createElement(k === "tv" ? "button" : "div"); d.className = "net n" + r; d.id = "net_" + k; d.hidden = true; d.style.left = x + "px"; d.style.top = y + "px"; $("ns").appendChild(d); });
  $("net_tv").onclick = () => tvOff();
  function cizgi() {
    let o = "";
    Object.keys(ET).forEach(k => {
      const [, , , t, tur, kay] = ET[k], d = $("net_" + k); if (!t || d.hidden) return;
      const x = N[t][0] * W, y = N[t][1] * H, X = d.offsetLeft + (kay || (tur === 2 ? d.offsetWidth - 18 : 18)), Y = tur === 1 ? d.offsetTop : d.offsetTop + 33, m = (tur > 1 ? y - 34 : (Y + y) / 2).toFixed(1);
      o += `<path d="M${X} ${Y}V${m}H${x.toFixed(1)}V${y.toFixed(1)}"/><circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="3"/>`;
    });
    yaz("nciz", o);
  }
  const etiket = (k, h) => { gizle("net_" + k, !h); if (h) yaz("net_" + k, h); };
  const RENK = t => t < 19 ? "#7fc4ff" : t > 24.5 ? "#ffcb57" : "#8be8cf";
  const derece = w => { const c = devices.filter(d => typeof d.temp === "number" && !lowTr(d.name).includes("koy") && lowTr(d.name).includes(w)); return c.find(x => x.site === "Lüleburgaz ev") || c[0]; };
  const kapiSen = () => { const L = bzKapi || []; return L.find(d => /dis/.test(lowTr(d.name)) && !/garaj/.test(lowTr(d.name))) || L.find(d => !/garaj/.test(lowTr(d.name))) || null; };
  const harZ = d => Math.max(d.last_motion || 0, presLog[d.id] || 0);
  const harYaz = d => !d.online ? "çevrim dışı" : d.motion_now ? "şu an biri var" : harZ(d) ? once(harZ(d)) : "bilinmiyor";
  const renkKur = (k, r) => { const x = $("net_" + k), c = "net n" + r + (x.classList.contains("nka") ? " nka" : ""); if (x.className !== c) x.className = c; };
  function ev() {
    const gun = gunesYuk() > -4;
    const op = (k, v) => { const s = $("nim_" + k).style; if (s.opacity !== String(v)) s.opacity = String(v); };
    op("gece", 1); op("gunduz", gun ? 1 : 0);
    LAMBA.forEach(([k]) => { const x = lamba(k), y = !!(x && x.d.online && x.on); gizle("nam_" + k, !x); sinif("nam_" + k, "non", y); sinif("nam_" + k, "nyok", x && !x.d.online); if (k !== "ampul") op(k, y ? (gun ? .35 : 1) : 0); });
    const s = derece("salon"), y = derece("yatak"), R = [["salon", "Salon", s], ["yatak", "Yatak odası", y]];
    R.forEach(([k, ad, d]) => etiket(k, d ? `${ad}<b style="color:${RENK(d.temp)}">${num(d.temp, 1)}°</b>` : ""));
    yaz("noda", R.filter(x => x[2]).map(([, ad, d]) => `<div>${ad}<span>${d.online ? (d.humidity != null ? "%" + Math.round(d.humidity) + " nem" : "") : "çevrim dışı"}</span><b style="color:${RENK(d.temp)}">${num(d.temp, 1)}°</b><i style="width:${Math.max(4, Math.min(100, (d.temp - 12) / 18 * 100)).toFixed(0)}%;color:${RENK(d.temp)}"></i></div>`).join(""));
    const kp = kapiSen(), ac = !!(kp && kp.online && kp.open), kt = kp && (kp.son || kp.last_open);
    etiket("dis", kp ? `<i></i>Dış kapı<b>${!kp.online ? "çevrim dışı" : ac ? "açık" : "kapalı"}</b>${kt ? `<span>${ac ? "" : "son "}${zaman(kt)}</span>` : ""}` : "");
    sinif("net_dis", "nka", ac); sinif("nkapb", "nka", ac); gizle("nkapn", !ac);
    alt("nkapb", ac ? "Açık" + (kt ? " · " + zaman(kt) : "") : kt ? (gunFark(kt) > 0 ? "Son: " : "Son açılma ") + zaman(kt) : "Aç / kapa");
    alt("ngarb", "Aç / kapa"); alt("ntvb", "Aç / kapa"); etiket("tv", "TV<b>aç / kapa</b>");
    const kd = kettleDev(), kv = kd && kd.online && kd.on, kay = kv && kd.power > 100, w = kv && typeof kd.power === "number" ? " · " + Math.round(kd.power) + " W" : "";
    const ks = !kd ? "Priz bulunamadı" : !kd.online ? "Çevrim dışı" : kay ? "Kaynatıyor" + w : kv ? "Açık" + w : "Kapalı";
    alt("nketb", ks); sinif("nketb", "nkya", kv); sinif("nketb", "nkis", kay); etiket("ketil", kd ? `${KETIL}Kettle<b>${ks.toLocaleLowerCase("tr-TR").replace(/ w$/, " W")}</b>` : ""); renkKur("ketil", kv ? "tur" : "gri"); sinif("net_ketil", "nkya", kv); sinif("net_ketil", "nkis", kay);
    // Mert 2026-12-30: evin cektigi akim, dis kapinin yanindaki sigorta kutusunun yerinde, ufak
    const an = bzAnalyzer(); etiket("akim", an && an.online && an.current != null ? SIMSEK + num(an.current, 1) + " A" : "");
    const cd = kombiDev(), cv = cd && cd.online && cd.on, cs = !cd ? "Bulunamadı" : !cd.online ? "Çevrim dışı" : !cd.on ? "Kapalı" : cd.heating ? "Isıtıyor" : "Açık";
    alt("nkomb", cs); sinif("nkomb", "nkya", cv); sinif("nkomb", "nkis", cv && cd.heating); etiket("kombi", cd ? `${KOMBI}Kombi<b>${cs.toLocaleLowerCase("tr-TR")}</b>` : ""); renkKur("kombi", cv ? "tur" : "gri"); sinif("net_kombi", "nkya", cv); sinif("net_kombi", "nkis", cv && cd.heating);
    // Mert 2026-12-30: klima ve banyo prizi yalniz durum yazar, dokununca bir sey acmaz
    const kl = bzAc && !bzAc.error, ka = kl && bzAc.on;
    etiket("klima", kl ? `Klima<b>${ka ? "açık" + (bzAc.temp ? " " + bzAc.temp + "°" : "") : "kapalı"}</b>` : ""); renkKur("klima", !ka ? "gri" : bzAc.mode === "heat" ? "tur" : "cam");
    const bp = bzD(n => n.includes("banyo")), ba = bp && bp.online && (bp.gangs && bp.gangs.length ? bp.gangs.some(g => g.on) : bp.on);
    etiket("banyo", bp ? `Banyo prizi<b>${!bp.online ? "kopuk" : ba ? "açık" : "kapalı"}</b>` : ""); renkKur("banyo", ba ? "tur" : "gri");
    const fn = lamba("fan"), fa = fn && fn.d.online && fn.on; etiket("bfan", fn ? `Fan<b>${!fn.d.online ? "kopuk" : fa ? "açık" : "kapalı"}</b>` : ""); renkKur("bfan", fa ? "cam" : "gri");
    const bh = devices.find(d => d.motion !== undefined && /(^|[^a-z])wc |banyo/.test(lowTr(d.name)) && !/koy/.test(lowTr(d.name)));
    etiket("bhar", bh ? `<i></i>Banyo hareket<b>${harYaz(bh)}</b>` : ""); if (bh) renkKur("bhar", bh.online && bh.motion_now ? "yes" : "gri");
    const mut = devices.find(d => d.motion !== undefined && /mutfak/.test(lowTr(d.name)) && !/koy/.test(lowTr(d.name))), H3 = presDevs(), sal = H3.find(d => /insan/.test(lowTr(d.name)));
    etiket("hsalon", sal ? `<i></i>Salon hareket<b>${harYaz(sal)}</b>` : ""); if (sal) renkKur("hsalon", sal.online && sal.motion_now ? "yes" : "gri");
    etiket("hmutfak", mut ? `<i></i>Mutfak hareket<b>${harYaz(mut)}</b>` : ""); if (mut) renkKur("hmutfak", mut.online && mut.motion_now ? "yes" : "gri");
    yaz("nhar", H3.filter(d => d !== sal && d !== mut).slice(0, 2).map(d => `<span class="${d.online && d.motion_now ? "non" : ""}"><i></i>${esc(d.name.trim().slice(0, 22))}<b>${harYaz(d)}</b></span>`).join(""));
    cizgi();
  }
  window.nKapi = garaj => { const i = bzDoors.findIndex(d => !!d.confirm === !!garaj); if (i < 0) { toast("Kapı tuşu bulunamadı"); return; } doorTap(i); };

  /* ---- sol sutun: saat, puan durumu, mac, elektrik ---- */
  function saat() { const n = new Date(); yaz("nsaat", `${iki(n.getHours())}<i>:</i>${iki(n.getMinutes())}`); yaz("ntar", `${n.getDate()} ${MONTHS_TR[n.getMonth()]} ${DAYS_TR[n.getDay()]}`); }
  function macPuan() {
    const t = (puanV && puanV.takimlar) || [];
    gizle("npuan", !t.length); yaz("npuan", t.length ? `<div><span>Süper Lig</span>${puanV.canli ? '<span class="nlv">● CANLI</span>' : ""}${t.map(x => `<i>${x.sira}. ${esc(x.takim)} <b>${x.puan}</b></i>`).join("")}</div>` : "");
    const m = matches.slice(0, 3); gizle("nmac", !m.length); sinif("nmac", "ncok", m.length > 1);
    yaz("nmac", m.map(x => { const o = x.state === "pre", sk = `${esc(x.hs == null ? 0 : x.hs)}–${esc(x.as == null ? 0 : x.as)}`;
      return `<div>${ik("top")}<span>${esc(x.home)} · ${esc(x.away)}</span><b class="${x.state === "in" ? "nlv" : ""}">${o ? (x.start ? hhmm(new Date(x.start) / 1000) : "") : sk + (x.state === "in" ? " " + esc(x.detail === "HT" ? "D.A." : x.clock || "") : " bitti")}</b></div>`; }).join(""));
  }
  function grafik(id, L, dgt) {
    if (L.length < 2) { yaz("n" + id + "g", ""); yaz("n" + id + "t", "<span>veri toplanıyor</span>"); return; }
    const v = L.map(x => x[1]), mn = Math.min(...v), mx = Math.max(...v), ort = v.reduce((a, b) => a + b, 0) / v.length, bit = Date.now() / 1000, bas = bit - 3600, sp = Math.max(mx - mn, id === "v" ? 1 : .05);
    const K = Math.max(1, Math.ceil(L.length / 140)), p = [];
    for (let i = 0; i < L.length; i += K) { const g = L.slice(i, i + K), o = g.reduce((a, b) => a + b[1], 0) / g.length; p.push(`${Math.max(0, (g[0][0] - bas) / 3600 * 289).toFixed(1)} ${(28 - (o - mn) / sp * 26).toFixed(1)}`); }
    const x0 = p[0].split(" ")[0], x1 = p[p.length - 1].split(" ")[0], y = p.join("L");
    yaz("n" + id + "g", `<path class="nd" d="M${x0} 30L${y}L${x1} 30Z"/><path d="M${y}"/>`);
    yaz("n" + id + "t", `<span>en düşük <b>${num(mn, dgt)}</b></span><span>ort <b>${num(ort, dgt)}</b></span><span>en yüksek <b>${num(mx, dgt)}</b></span>`);
  }
  let elKey = "";
  function elektrik() {
    const a = bzAnalyzer(); yaz("nelh", !a ? "analizör bulunamadı" : a.online ? "son 1 saat" : "çevrim dışı"); if (!a) return;
    const h = (a.history || []).filter(x => x[0] >= Date.now() / 1000 - 3600), key = h.length + "/" + (h.length ? h[h.length - 1][0] : 0);
    const kot = ayar("voltaj") && a.voltage != null && (a.voltage < 210 || a.voltage > 230);
    yaz("nvv", a.voltage == null ? "–" : `<span style="${kot ? "color:#ff8f9b" : ""}">${num(a.voltage, 1)}${kot ? " !" : ""}</span><small> V</small>`);
    yaz("nav", a.current == null ? "–" : num(a.current, 2) + "<small> A</small>"); yaz("ngv", a.power == null ? "–" : num(a.power / 1000, 2) + "<small> kW</small>");
    if (key !== elKey) { elKey = key; const c = (i, f) => h.filter(x => x[i] != null && !(i === 3 && x[i] < 50)).map(x => [x[0], f ? f(x[i]) : x[i]]); grafik("v", c(3), 1); grafik("a", c(1), 2); grafik("g", c(2, w => w / 1000), 2); }
    const p = a.price || 0, b = a.bill, y = year && year.devices && year.devices.find(x => x.id === a.id), ay = y && y.months ? y.months.filter(x => x.kwh != null).length : 0;
    const sat = (ad, k, kwh, tl, tik) => `<p${tik ? ` onclick="${tik}"` : ""}>${ad}<small>${k || ""}</small><b>${kwh == null ? "–" : fmtK(kwh)} kWh</b><em>${tl == null ? "" : TL0(tl)}</em></p>`;
    yaz("ntk", sat("Bugün", a.kwh_yesterday != null ? "dün " + fmtK(a.kwh_yesterday) : "", a.kwh_today, p && a.kwh_today != null ? a.kwh_today * p : null)
      + sat("Bu ay", a.tariff ? (a.tariff.low ? `sınıra ${fmtK(a.tariff.left)}` : "ucuz kademe aşıldı") : "", a.kwh_month, a.month_tl != null ? a.month_tl : p && a.kwh_month != null ? a.kwh_month * p : null)
      + (b ? sat("Fatura", b.est_tl ? "tahmini " + TL0(b.est_tl) : "", b.kwh, b.tl, "showBills()") : "") + (y ? sat("Bu yıl", ay ? ay + " ay" : "", y.kwh, y.tl) : ""));
    gizle("ngaz", !(GAZ && GAZ.var)); yaz("ngaz", "Doğalgaz" + (GAZ && GAZ.okuma ? ` <b>${TL0(GAZ.okuma.tl)}</b>` : ""));
  }

  /* ---- ust satir ---- */
  const havaS = (c, gece) => c <= 1 ? (gece ? "ay" : "gun") : c <= 3 ? "bul" : c <= 48 ? "sis" : c <= 67 || (c >= 80 && c <= 82) ? "yag" : c <= 77 || c === 85 || c === 86 ? "kar" : "sim";
  function ust() {
    const g = (wx && wx.days) || [], k = kurV && !kurV.error ? kurV : {};
    const kur = (ad, x, d) => { if (!x || !x.sell) return ""; const c = typeof x.change === "number" ? x.change : null;
      return `<span class="nk ${c > .005 ? "nyk" : c < -.005 ? "nds" : ""}">${ad}<b>${num(x.sell, d)}</b>${c == null ? "" : `<small>${c > .005 ? "▲" : c < -.005 ? "▼" : "•"} %${num(Math.abs(c), 1)}</small>`}</span>`; };
    yaz("nust", (wx ? `<button class="nk nbugun" onclick="showWeekBz()">${ik(havaS(wx.code, gunesYuk() < -1))}<b>${num(wx.temp, 1)}°</b></button>` + g.slice(1, 3).map(x => `<button class="nk" onclick="showWeekBz()">${wDay(x.date).slice(0, 3)}${ik(havaS(x.code))}<b>${Math.round(x.max)}°/${Math.round(x.min)}°</b></button>`).join("") + (g.length ? `<button class="nk nac" onclick="showWeekBz()">7 gün ›</button>` : "") : "")
      + "<i></i>" + kur("$", k.usd, 2) + kur("€", k.eur, 2) + kur("Altın", k.gold, 0) + "<i></i>" + (tbat ? `<span class="nk ${tbat.level <= 20 ? "nds" : tbat.level > 50 ? "nyk" : ""}">${ik("pil")}<b>${tbat.charging ? "⚡" : ""}%${tbat.level}</b></span>` : ""));
    const u = $("updBtn").textContent.replace("⟳", "").trim(); if ($("ngun").textContent !== u) $("ngun").textContent = u;
  }

  /* ---- bildirimler: en cok 2'si yan yana, hepsi "Bildirimler" penceresinde ---- */
  let BL = [];
  function bildirim() {
    const kl = kurallar.filter(k => ayar(k.key) && !k.blink && (!k.ekran || k.ekran === "burgaz")), due = ayar("hatirlatma") ? remDueList() : [];
    BL = wellAlarms().map(d => ["kir", "dam", d.name + " çalışıyor", wellDk(d) + " açık", "Tamam", () => wellAck(d.id)])
      .concat(kl.filter(k => !k.kay).map(k => ["kir", "ale", k.text, k.sub || "", "Tamam", () => kuralTamam(k.key)]), due.map(r => ["tur", "zil", r.text, remLeft(r), "Bak", window.nBildirim]),
        kl.filter(k => k.kay).map(k => ["mav", "bul", k.text, k.sub || "", "Tamam", () => kuralTamam(k.key)]));
    const yn = srvData && srvData.yedek_not; gizle("nynot", !yn); if (yn) yaz("nynot", `<b>Yedek ajanının notu</b>${esc(yn.not)}`);
    if (yn && localStorage.getItem("nYedekNot") !== String(yn.t)) BL.push(["kir", "sun", "Yedeklemede sorun var", yn.not, "Tamam", () => localStorage.setItem("nYedekNot", yn.t)]);
    sinif("ne", "nbv", BL.length); $("nbil").hidden = !BL.length;
    yaz("nbil", BL.slice(0, 2).map((x, i) => `<div class="nbi n${x[0]}">${ik(x[1])}<span><b>${esc(x[2])}</b><small>${esc(x[3])}</small></span><button data-i="${i}">${x[4]}</button></div>`).join(""));
    alt("nbilb", BL.length ? BL.length + " yeni" : "Yeni yok"); const c = "nb n" + (BL.length ? "kir" : "gri"); if ($("nbilb").className !== c) $("nbilb").className = c;
    $("nbwb").style.display = BL.length || yn ? "none" : "";
  }
  $("nbil").onclick = x => { const b = x.target.closest("button"), y = b && BL[+b.dataset.i]; if (y) { y[5](); setTimeout(bildirim, 50); } };

  /* ---- alt dugmeler, bilgi satiri, kalan yer ---- */
  let eczAc = 0;
  window.nEczane = () => { const x = eczList[eczIdx % (eczList.length || 1)]; if (x) { eczAc = Date.now(); toast(`${x.name} · ${x.address} · ${x.phone}`); } };
  function altSatir() {
    alt("nd_l", $("sLights").textContent); alt("nd_c", $("sClima").textContent); alt("nd_r", $("sRobot").textContent); alt("nd_t", "Kanallar · YouTube"); alt("nd_h", $("sRem").textContent);
    const l = net && net.last, m = mdm && mdm.ayarli && !mdm.hata ? mdm : null;
    alt("nd_i", (l ? `↓${mbps(l[1])} ↑${mbps(l[2])}` : net && net.running ? "Ölçülüyor…" : "Ölçüm yok") + (m ? ` · bugün ${gb(m.bugun[0] + m.bugun[1])} · bu ay ${gb(m.ay[0] + m.ay[1])}` : ""));
    alt("nd_s", $("sSrv").textContent + (wsigV && wsigV.ok ? ` · ${String(wsigV.sinyal).replace("-", "−")} dBm` : "")); 
    const t = $("tSrv").classList, c = "nb n" + (t.contains("bad") ? "kir" : t.contains("warn") ? "tur" : "gri"); if ($("nd_s").className !== c) $("nd_s").className = c;
    gizle("nkamb", !bzCamDev());
    const x = eczList[eczIdx % (eczList.length || 1)]; gizle("necz", !x);
    if (x) yaz("necz", `${ik("art")}<span>Nöbetçi <b>${esc(x.name)}</b></span><em>${esc(x.phone)}</em>`);
    const h = (trfData && trfData.hedefler) || [], i = h.find(q => q.id === "ist"), tc = i ? trfSinif(i) : ""; gizle("ntrf", !h.some(q => q.sure != null));
    yaz("ntrf", `${ik("ara")}<span>${i && i.sure != null ? `İstanbul <b>${trfDk(i.sure)}</b>` : "Trafik"}</span>`); sinif("ntrf", "norta", tc === "orta"); sinif("ntrf", "nyogun", tc === "yogun");
    const yk = yakitV || {}, f = [["Benzin", yk.benzin], ["Motorin", yk.motorin], ["LPG", yk.lpg]].filter(q => typeof q[1] === "number"); gizle("nyak", !f.length);
    yaz("nyak", ik("yak") + f.map(q => `<span>${q[0]} <b>${num(q[1], 2)}</b></span>`).join(""));
    yer();
  }
  function yer() {   // Mert 2026-12-29: sunucunun ve USB'nin kalan yeri, iki telefonun son yedegi
    const d = srvData, D = (d && d.diskler) || {}, T = (d && d.telefon) || {}; gizle("nyer", !d); if (!d) return; document.getElementById("nyer").classList.toggle("cok", !!(D.ek || []).length);
    const dk = (ad, bos, top) => { const p = top ? (top - bos) / top * 100 : 0; return `<div class="nd ${p >= 93 ? "nkt" : p >= 85 ? "nuy" : ""}">${ad}<b>${srvGB(bos)} GB</b><i><u style="width:${p.toFixed(0)}%"></u></i></div>`; };
    const yd = (ad, t) => `<div class="${!t || Date.now() / 1000 - t > 3 * 86400 ? "nuy" : ""}">${ad}<b>${t ? zaman(t, "bugün ") : "yok"}</b></div>`;
    yaz("nyer", "<h3>Boş yer</h3>" + (d.disk_bos != null ? dk("Laptop", d.disk_bos, d.disk_top) : "") + (D.usb ? D.usb.yok ? `<div class="nkt">USB disk<b>takılı değil</b></div>` : dk("USB disk", D.usb.bos, D.usb.top) : "") + (D.yedek && !D.yedek.yok ? dk("64 GB USB", D.yedek.bos, D.yedek.top) : "") + (D.ek || []).map(x => x.bos == null ? `<div class="nd">${esc(x.ad)}<b>takılı</b></div>` : dk(esc(x.ad), x.bos, x.top)).join("")
      + `<h3>Son yedek${d.yedek_not ? " <em>sorun var ›</em>" : ""}</h3>` + yd("Mert", T.mert) + yd("Burçin", T.iphone));
  }

  const hepsi = () => { [saat, macPuan, elektrik, ust, bildirim, altSatir, ev].forEach(f => { try { f(); } catch (x) { console.error("burgaz-neon", f.name, x); } }); };
  const boy = () => { if (/^(INPUT|SELECT|TEXTAREA)$/.test((document.activeElement || {}).tagName || "")) return; e.style.transform = `scale(${Math.min(innerWidth / 1280, innerHeight / 800)})`; };
  boy(); addEventListener("resize", boy); hepsi(); setInterval(() => { if (!saverOn) hepsi(); }, 1000);
  if (document.fonts && document.fonts.ready) document.fonts.ready.then(() => { son.nciz = ""; cizgi(); });
})();
