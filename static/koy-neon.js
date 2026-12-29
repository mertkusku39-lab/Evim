/* Koy ana ekrani, yatay iPad duzeni (Mert 2026-12-25). index.html'in ustune biner: veriler, kurallar, onay sorulari, sifre ve
   kamera kodu index.html'de kalir; burasi sadece yerlesimi cizer. <html class="neon"> yoksa hicbir sey yapmaz (eski duzen kalir). */
(function () {
  const H = document.documentElement;
  if (!H.classList.contains("neon")) return;
  const TEL = H.classList.contains("tel");   // telefon yan (Mert 2026-12-29): tasarim yuksekligi 400, kameralar tusla acilir
  const CIZ = {
    gar: '<path d="M3 21V9l9-5 9 5v12M7 21v-9h10v9M7 16h10"/>', kap: '<path d="M6 21V4h12v17M3 21h18M14.5 12.5v.5"/>',
    amp: '<path d="M9 18h6M10 21h4M8.5 14.5a6 6 0 1 1 7 0c-.6.6-.9 1.2-1 2h-5c-.1-.8-.4-1.4-1-2z"/>', der: '<path d="M10 14V5a2 2 0 1 1 4 0v9a4 4 0 1 1-4 0zM12 10v7"/>',
    dam: '<path d="M12 3s6.5 7 6.5 11.5a6.5 6.5 0 0 1-13 0C5.5 10 12 3 12 3z"/>', sen: '<path d="M12 12v.01M8.5 15.5a5 5 0 0 1 0-7M15.5 8.5a5 5 0 0 1 0 7M5.6 18.4a9 9 0 0 1 0-12.8M18.4 5.6a9 9 0 0 1 0 12.8"/>',
    kil: '<path d="M6 11h12v9H6zM8.5 11V8a3.5 3.5 0 0 1 7 0v3"/>', cik: '<path d="M10 4H5v16h5M9 12h11M16 8l4 4-4 4"/>', kam: '<path d="M3 7h12v10H3zM15 11l6-3v8l-6-3"/>',
    guz: '<circle cx="6" cy="19" r="2.500"/><circle cx="18" cy="5" r="2.500"/><path d="M8.500 19H15a3.500 3.500 0 0 0 0-7H9a3.500 3.500 0 0 1 0-7h6.500"/>',
    kay: '<circle cx="12" cy="12" r="8.5"/><path d="M12 7.5V12l3 2"/>', sim: '<path d="M13 3 5 14h6l-1 7 8-11h-6z"/>', rap: '<path d="M6 3h9l4 4v14H6zM9.5 11h6M9.5 14.5h6M9.5 18h3.5"/>',
    oyn: '<path d="M8 5.5v13l10.5-6.5z"/>', uya: '<path d="M12 4 2.8 20h18.4zM12 10v4.500M12 17v.01"/>',
    ay: '<path d="M19 14.5A7.5 7.5 0 0 1 9.5 5a7.5 7.5 0 1 0 9.5 9.5z"/>', gun: '<circle cx="12" cy="12" r="4"/><path d="M12 3v2M12 19v2M3 12h2M19 12h2M5.6 5.6 7 7M17 17l1.400 1.400M5.6 18.400 7 17M17 7l1.400-1.400"/>',
    pbu: '<circle cx="9" cy="8" r="3.2"/><path d="M9 2v1M3 8h1M4.800 3.800l.7.7M13.200 3.800l-.7.7M8 19h9a3.500 3.500 0 0 0 .3-7A5 5 0 0 0 8 13.500 2.800 2.800 0 0 0 8 19z"/>',
    bul: '<path d="M7 18h10a4 4 0 0 0 .4-8A6 6 0 0 0 6 11.200 3.500 3.500 0 0 0 7 18z"/>', sis: '<path d="M4 8h16M6 12h12M4 16h16"/>',
    yag: '<path d="M7 14h10a3.700 3.700 0 0 0 .4-7.400A6 6 0 0 0 6 7.800 3.200 3.200 0 0 0 7 14zM8.500 17l-1 3M12.500 17l-1 3M16.500 17l-1 3"/>',
    kar: '<path d="M7 13h10a3.700 3.700 0 0 0 .4-7.400A6 6 0 0 0 6 6.800 3.200 3.200 0 0 0 7 13zM8 17v.01M12 17v.01M16 17v.01M10 20v.01M14 20v.01"/>', fir: '<path d="M7 13h10a3.700 3.700 0 0 0 .4-7.400A6 6 0 0 0 6 6.800 3.200 3.200 0 0 0 7 13zM12.500 14.500l-2 3.500h3l-2 3.500"/>',
  };
  const ik = ad => `<svg viewBox="0 0 24 24" class="i">${CIZ[ad]}</svg>`;
  const eski = {}, yaz = (id, h) => { if (eski[id] !== h) { eski[id] = h; $(id).innerHTML = h; } };   // ayni icerik yeniden yazilmaz: dokunus ve animasyon kesilmesin
  const nokta = (n, k) => Number(n).toFixed(k).replace(".", ",");

  /* ---- iskelet ---- */
  const kok = document.createElement("div"); kok.id = "neon";
  kok.innerHTML = `<section id="nSol"><div><div id="nSaat"></div><div id="nTarih"></div></div><div id="nHava"></div><div id="nOda"></div><div id="nMac"></div><div id="nDur"></div><div id="nEn"></div>
      <div id="nGec"><button class="b mor" data-y="showYear">Bu yıl</button><button class="b cya" data-y="showWell">Kuyu</button><button class="b amb" data-y="showPump">Hidrofor</button></div></section>
    <div id="nSahne"><div id="nKoyu"></div><div id="nYolK"><img id="nYol" alt=""></div><svg id="nCiz" viewBox="356 38 740 578.55"></svg><div id="nEtk"></div><svg id="nGz" viewBox="0 0 2200 1720"></svg><div id="nHal"><i></i><i></i><i></i><b>Hareket burada</b></div></div>
    <div id="nUst"></div><div id="nKapi"></div><div id="nUyari"></div>
    <div id="nSon"><button id="nSur" aria-pressed="false" aria-label="Kameralar sürekli açık" hidden>${ik("kam")}<i></i></button><button class="b amb" data-y="allLightsOff">${ik("amp")}Tüm ışıkları kapat</button><button class="b pem" data-y="leaveStart">${ik("cik")}Evden ayrılıyorum</button></div>
    <nav id="nDok"></nav>
    <section id="nKam"><div id="nIki"><button class="b cya canli" data-y="camWallOpen">${ik("kam")}Hepsi canlı</button><a class="b kir" href="/kayitlar">${ik("kay")}Kayıtlar</a><button class="b yes" id="nRapB" data-s="rapor">${ik("rap")}Rapor<i hidden></i></button><button class="b cya" id="nGzB" data-s="guzergah">${ik("guz")}Güzergah</button></div></section>
    <aside id="nPan"><header><span id="nPanB" style="display:flex;align-items:center;gap:1rem"></span><button class="b" data-s="" aria-label="Kapat">✕</button></header>
      <div id="nPanG"><div data-p="fav"><div id="nIsik" style="display:flex;flex-direction:column;flex:1 0 auto"></div><button class="b amb alt" data-y="allLightsOff">Hepsini kapat</button></div>
        <div data-p="klima"></div><div data-p="sulama"><div id="nSu" style="display:flex;flex-direction:column"></div><button class="b alt" data-y="nHarita">Bölgeleri düzenle</button></div>
        <div data-p="sensor"><h4>Kapılar</h4><div id="nKapL"></div></div><div data-p="all"></div><div data-p="enerji"></div>
        <div data-p="rapor"><div id="nRap"></div></div><div data-p="guzergah"><div id="nGzL"></div></div><div data-p="uyari"><div id="nUyL"></div></div></div></aside>`;
  document.body.insertBefore(kok, document.body.firstChild);
  const oyn = document.createElement("div"); oyn.id = "nOyn";
  oyn.innerHTML = '<p></p><video playsinline controls></video><div><span></span><button hidden>Tekrar izle</button><button>Kapat</button></div>'; document.body.appendChild(oyn);
  // hazir parcalar yeni yerlerine: tuslarin dokunma kodu ve durum yazilari index.html'den aynen gelir
  const bol = p => kok.querySelector(`[data-p="${p}"]`);
  ["gold", "tbat", "updBtn"].forEach(i => $("nUst").appendChild($(i)));
  $("nSaat").parentNode.insertBefore($("backSel"), $("nSaat"));   // Mert 2026-12-25: ekran secimi sol ustte, saatin ustunde
  $("nKapi").appendChild($("garages")); $("nKapi").appendChild($("musWrap"));
  $("nKam").insertBefore($("cams"), $("nIki"));
  $("nSahne").insertBefore($("ek3"), $("nSahne").firstChild);
  bol("fav").insertBefore($("spots"), bol("fav").lastChild); bol("klima").appendChild($("klima"));
  bol("sensor").appendChild($("batt")); bol("sensor").appendChild($("lastseen")); bol("enerji").appendChild($("energy"));
  bol("all").appendChild($("grid")); bol("all").appendChild($("summary")).className = "not"; bol("all").appendChild($("ver")).className = "not";
  $("ver").style.display = "block";

  /* ---- olcu: tasarim 1180x820; ekran oranina gore bos yer 3D koye ve kameralara gider ---- */
  function olc() {
    if (/^(INPUT|SELECT)$/.test((document.activeElement || {}).tagName || "")) return;   // klavye acikken ekran oynamasin
    if (!nEkran()) return;   // dik tutuldu: sayfa eski duzenle yeniden acilir
    if (TEL) {
      const k = Math.min(innerHeight / 400, innerWidth / 860), w = innerWidth / k, h = innerHeight / k, us = H.classList.contains("uyari") ? 46 : 0, yer = h - 76 - us, gen = Math.min(w - 392, yer * 2200 / 1720), s = $("nSahne").style, px = x => Math.round(x * k) + "px";
      H.style.fontSize = k * 10 + "px"; s.width = px(gen); s.height = Math.floor(parseInt(s.width) * 1290 / 1650) + "px"; s.left = px(205 + (w - 392 - gen) / 2); s.top = px(8 + us + (yer - gen * 1720 / 2200) / 2);
      $("cams").style.setProperty("--dw", Math.floor(Math.min((innerWidth - 34) / 2, (innerHeight - 70) / 2 * 16 / 9)) + "px"); return;
    }
    const k = Math.min(innerWidth / 1180, innerHeight / 820), w = innerWidth / k, h = innerHeight / k;
    H.style.fontSize = k * 10 + "px";
    const kam = Math.min((w - 596 - 8 * (olc.n = Math.max(3, sirada()))) / olc.n * (olc.n > 4 ? 1.24 : olc.n > 3 ? .9 : .72), 142 + (h - 820) * .5), alt = kam + 90;   // kameralar (Mert 2026-12-25: buyuk; sagda kayitlar ve rapor) + menu cubugu
    $("nKam").style.height = kam / 10 + "rem"; $("nDok").style.bottom = (kam + 36) / 10 + "rem"; $("nSon").style.bottom = (alt + 14) / 10 + "rem";
    const yer = h - 38 - alt - 8, gen = Math.min(w - 440, yer * 2200 / 1720), yuk = gen * 1720 / 2200;
    const s = $("nSahne").style; px = x => Math.round(x * k) + "px";   // tam piksel: koyulastirma katmaninin kenarinda ince cizgi kalmasin
    s.width = px(gen); s.height = px(yuk); s.left = px(356 + Math.max(0, (w - 440 - gen) / 3)); s.top = px(38 + (yer - yuk) / 2);
    const L = parseInt(s.left), G = parseInt(s.width), yl = Math.round(L - G * .254545), y = $("nYol").style, m = `linear-gradient(90deg,transparent ${Math.round(327 * k) - yl}px,#000 ${Math.round(350 * k) - yl}px)`;   // yol sol sutundaki yazilara girmez
    y.left = yl + "px"; y.top = Math.round(parseInt(s.top) + G * 1720 / 2200 * .087209) + "px"; y.width = Math.round(G * 1.572727) + "px"; y.webkitMaskImage = y.maskImage = m;
    $("cams").style.setProperty("--dw", Math.floor(olc.t = camList().length > 4 ? Math.min((innerWidth - 44) / 3, (innerHeight - 98) / 3 * 16 / 9) : Math.min((innerWidth - 34) / 2, (innerHeight - 88) / 2 * 16 / 9)) + "px"); $("cams").style.setProperty("--dk", camList().length > 4 ? 3 : 2);   // kamera duvarinda bir karenin eni
    sigdir();
  }
  function sigdir() {   // oda ya da mac cok olunca sol sutun tasmasin
    const e = $("nSol"); e.className = "";
    for (const c of ["s1", "s1 s2", "s1 s2 s3"]) { if (e.scrollHeight <= e.clientHeight + 1) return; e.className = c; }
  }
  addEventListener("resize", () => { clearTimeout(olc.t); olc.t = setTimeout(olc, 150); });

  /* ---- sol sutun ---- */
  const HAVA = c => c === 0 ? ["gun", "açık"] : c <= 2 ? ["pbu", "parçalı bulutlu"] : c === 3 ? ["bul", "bulutlu"] : c <= 48 ? ["sis", "sisli"] : c <= 67 || (c >= 80 && c <= 82) ? ["yag", "yağmurlu"] : c <= 77 || c === 85 || c === 86 ? ["kar", "karlı"] : ["fir", "fırtınalı"];
  function saat() {
    const d = new Date(), i = n => String(n).padStart(2, "0");
    yaz("nSaat", i(d.getHours()) + "<i>:</i>" + i(d.getMinutes())); yaz("nTarih", `${d.getDate()} ${MONTHS[d.getMonth()]} ${DAYS[d.getDay()]}`);
  }
  // Mert 2026-12-25: solda sadece koydeki odalar, Burgaz dereceleri yok
  const burgaz = d => { const n = lowTr(d.name); return !/koy|kanarya/.test(n) && (n.includes("burgaz") || n.includes("kombi") || d.site === "Lüleburgaz ev" || (!d.site && /salon|yatak odasi derece/.test(n))); };
  const isi = t => t < 17.5 ? "#58d6ff" : t < 19 ? "#7fe9d0" : t < 22 ? "#ffcb57" : "#ff9d6e";
  const odaAd = d => lowTr(d.name).includes("kanarya") ? "Kanarya odası" : d.name.replace(/\s+(sıcaklık|derece(si)?|sens[öo]r[üu]?|nem)\b.*$/i, "").trim() || d.name;
  const TAKIM = [["galatasaray", "gs", "GS"], ["fenerbahce", "fb", "FB"], ["trabzonspor", "ts", "TS"], ["besiktas", "bjk", "BJK"]], takim = a => TAKIM.find(t => lowTr(a).includes(t[0]));
  const GUN = ["Paz", "Pzt", "Sal", "Çar", "Per", "Cum", "Cmt"];
  let puanlar = [];
  function sol() {
    saat();
    const w = weather && !weather.error && typeof weather.temp === "number" ? weather : null;
    if (w) { const h = HAVA(w.code); yaz("nHava", `${ik(!w.day && w.code <= 1 ? "ay" : h[0])}<b>${Math.round(w.temp)}°</b><div class="y">${esc(w.place)}<br>${h[1]}</div>`
      + (w.days && w.days.length > 1 ? `<div class="g">${w.days.slice(1, 4).map(x => `<span>${GUN[new Date(x.date + "T12:00").getDay()]}<i>${Math.round(x.max)}°</i></span>`).join("")}</div>` : "")); }
    else yaz("nHava", "");
    // cevrim disi oda da satirda kalir; ayni odanin calisan baska sensoru varsa o gosterilir (Mert 2026-12-25: kanaryada iki sensor var)
    const cevrimici = d => !isEnergy(d) && !panoMu(d) && d.online && d.info.length && /°C/.test(d.info[0]), sensor = d => !panoMu(d) && ["wsdcg", "wk", "hjjcy"].includes(d.category);
    yaz("nOda", devices.filter(d => !burgaz(d) && (cevrimici(d) || (!d.online && sensor(d) && !devices.some(x => cevrimici(x) && !burgaz(x) && odaAd(x) === odaAd(d))))).map(d => {
      if (!d.online) return `<div data-s="sensor"><em>${esc(odaAd(d))}</em><span style="margin-right:0;color:#ff9d6e">${d.battery !== undefined && bLevel(d.battery) === "low" ? "pili zayıf, " : ""}çevrim dışı</span></div>`;
      const t = d.temp != null ? d.temp : parseFloat(d.info[0].replace(",", ".")), r = isi(t);
      const kk = !TEL && /kanarya/.test(lowTr(odaAd(d))) && camList().some(c => /kanarya/.test(lowTr(c.name)));   // dokununca kanarya kamerasi
      return `<div${kk ? ' data-y="kanarya"' : ""}><em>${esc(odaAd(d))}${kk ? ik("kam") : ""}</em>${d.humidity != null ? `<span>%${Math.round(d.humidity)} nem</span>` : ""}<b style="color:${r}">${nokta(t, 1)}°</b><i style="width:${Math.max(3, Math.min(100, (t - 10) / 18 * 100)).toFixed(0)}%;color:${r}"></i></div>`;
    }).join(""));
    const mac = matches.slice(0, 3).map((m, i) => {
      const t = takim(m.home) || takim(m.away), c = m.state === "in", s = m.start ? new Date(m.start).toLocaleTimeString("tr-TR", { hour: "2-digit", minute: "2-digit" }) : "";
      return `<p class="mac${i + 1} ${c ? "can" : ""}"><span>${c ? esc(m.detail === "HT" ? "Devre" : m.clock || "Canlı") : m.state === "post" ? "MS" : s}</span><em><u class="f ${t ? t[1] : ""}"></u>${esc(m.home)} – ${esc(m.away)}</em>${m.state === "pre" ? "<span></span>" : `<b>${esc(m.hs ?? 0)} – ${esc(m.as ?? 0)}</b>`}</p>`;
    }).join("");
    const lig = puanlar.slice(0, 4).map(x => { const t = takim(x.takim); return `<em><u class="f ${t ? t[1] : ""}"></u>${x.sira} ${t ? t[2] : esc(x.takim.slice(0, 3).toLocaleUpperCase("tr"))}</em>`; }).join("");
    yaz("nMac", (mac ? "<h3>Bugünkü maçlar</h3>" + mac : "") + (lig ? `<div class="lig"><span>Süper Lig</span>${lig}</div>` : ""));
    durum(); enerji(); sigdir();
  }
  const kapilar = () => devices.filter(isDoor);
  const kapiAd = d => (d.name.replace(/\s*(kapı\s*)?sens[öo]r[üu]?\s*/i, " ").trim() || d.name).replace(/(^|\s)ev(im)?(?=\s|$)/i, "$1Burgaz");
  function durum() {
    const d = devices.find(x => x.heater), k = kapilar(), ac = k.filter(x => x.online && x.door_open);
    let h = "";
    if (d) {   // Mert 2026-12-25: rezistansli sekil eski ekrandaki gibi; isitirken kizarir, ustunden sicak dalgalar cikar
      const on = d.online && d.heater.on, hot = on && d.heater.heating;
      h += `<button class="b term heater show ${!d.online || !on ? "gri off" : hot ? "mer hot renk" : "amb on renk"}" data-y="heaterTap"><svg viewBox="0 0 44 58"><path class="wave" d="M12 12 q3 -4 0 -8"/><path class="wave w2" d="M22 12 q3 -4 0 -8"/><path class="wave w3" d="M32 12 q3 -4 0 -8"/>`
        + `<rect class="tank" x="6" y="16" width="32" height="40" rx="10"/><path class="coil" d="M14 46 v-16 q4 -5 8 0 v12 q4 5 8 0 v-12"/></svg><span>Termosifon<b>${!d.online ? "Çevrim dışı" : hot ? "Isıtıyor" : on ? "Su sıcak" : "Kapalı"}</b></span></button>`;
    }
    if (k.length) h += `<button class="b ${ac.length ? "kir renk" : "yes"}" data-s="sensor">${ik("kap")}<span>Kapılar<b>${!ac.length ? "Hepsi kapalı" : ac.length === 1 ? esc(kapiAd(ac[0])) + " açık" : ac.length + " kapı açık"}</b></span></button>`;
    yaz("nDur", h);
  }
  function cizgi(hist) {   // son 1 saatin akimi
    const t0 = Date.now() / 1000 - 3600, L = (hist || []).filter(h => h[0] >= t0 - 30 && h[1] != null); if (L.length < 2) return "";
    const v = L.map(h => h[1]), en = Math.min(...v), a = Math.max(.4, Math.max(...v) - en); let p = "", son = 0;
    L.forEach((h, i) => { p += (i && h[0] - son < 180 ? "L" : "M") + Math.max(0, (h[0] - t0) / 3600 * 139).toFixed(1) + " " + (31 - (h[1] - en) / a * 28).toFixed(1); son = h[0]; });
    return `<path d="${p}" fill="none" stroke="rgb(var(--n))" stroke-width="1.8" stroke-linejoin="round" vector-effect="non-scaling-stroke"/>`;
  }
  const panoMu = d => /(^| )pano( |$)/.test(lowTr(d.name));
  function pano(d) {   // Mert 2026-12-25: bahce sigortasinin icindeki sicaklik; ayri "pano" sensoru varsa o
    const p = devices.find(x => panoMu(x) && x.online && x.temp != null) || (d.online && d.temp != null ? d : null);
    return p ? `<br>Pano <b${p.temp >= 60 ? ' style="color:#ff8577"' : ""}>${nokta(p.temp, 1).replace(",0", "")}°</b>` : "";
  }
  function enerji() {
    const L = devices.filter(isEnergy), koy = L.find(d => energyLabel(d.name) === "Köy enerji analizörü" && !/bah[cç]e/i.test(d.name)), bah = L.find(d => /bah[cç]e/i.test(d.name));
    yaz("nEn", [[koy, "Köy", "amb"], [bah, "Bahçe sigortası", "yes"]].filter(x => x[0]).map(([d, ad, r]) => `<div class="${r}" data-s="enerji"><h3>${ad}</h3><div class="a">${d.online && d.current !== undefined ? fmtA(d.current) : "–"}<small>A</small></div>`
      + `<svg viewBox="0 0 139 34" preserveAspectRatio="none">${cizgi(d.history)}</svg><div class="k">${!d.online ? "Çevrim dışı" : [d.power !== undefined ? nokta(d.power / 1000, 2) + " kW" : "", d.voltage !== undefined ? voltHTML({ ...d, voltage: Math.round(d.voltage) }).replace(",0 V", " V") : ""].filter(Boolean).join(" · ")}`
      + (d.kwh_today !== undefined ? `<br>Bugün <b>${fmtK(d.kwh_today)} kWh</b>` + (d.price ? `<br>Tutarı <b>${fmtTL(d.kwh_today * d.price)}</b>` : "") : "") + (d === bah ? pano(d) : "") + "</div></div>").join(""));
    const t = $("nGec").children; t[1].style.display = devices.some(d => d.well) ? "" : "none"; t[2].style.display = devices.some(d => d.pump) ? "" : "none";
  }

  /* ---- 3D koy ---- */
  const HAL = [[/kanarya/, 24.5, 20.9], [/kumes/, 81, 59.7], [/bahce/, 63.5, 51.8]];   // kameranin gordugu yer (gorselin yuzdesi)
  let maske = "";
  function sahne() {
    H.classList.toggle("gece", isNight());
    k3Yukle(); if (k3) k3Ciz(isNight());
    if (k3v && maske !== k3v) {   // zemini sayfayla ayni koyuya cevirir; maske gelmeden acilmaz, yoksa ev de kararir
      const v = maske = k3v, u = "/koy3d/resim?ad=maske.png&v=" + v, i = new Image();
      i.onload = () => { const s = $("nKoyu").style; s.webkitMaskImage = s.maskImage = `url("${u}")`; s.display = "block"; };
      i.onerror = () => { setTimeout(() => { if (maske === v) maske = ""; }, 60000); }; i.src = u;
    }
    const yol = k3v ? `/koy3d/resim?ad=${isNight() ? "n" : "d"}_cadde.webp&v=${k3v}` : "", yr = $("nYol");   // Mert 2026-12-26: evin solundan ve onunden gecen yol
    if (yol && yr.dataset.u !== yol) {
      yr.dataset.u = yol; const i = new Image(); i.onload = () => { if (yr.dataset.u === yol) { yr.src = yol; yr.style.opacity = 1; } };
      i.onerror = () => setTimeout(() => { if (yr.dataset.u === yol) yr.dataset.u = ""; }, 60000); i.src = yol;
    }
    const kuyu = k3Cihaz("well"), depo = k3Cihaz("tank"), c = klima && klima.temp != null ? klima.temp : null; let h = "", s = "";
    const koy = (sl, l, t, sin, ic) => `<div class="etk ${sin}" style="left:${l}%;top:${t}%" ${sl}>${ic}</div>`;
    if (k3 && c != null) { h += koy('data-s="klima"', 1.1, 4.1, "", `Ev içi <b style="color:#ffcb57">${nokta(c, 1)}°</b>`); s += '<path d="' + (TEL ? "M417 108V118" : "M417 92V103") + 'H518V143"/><circle cx="518" cy="145" r="2.5"/>'; }
    // Mert 2026-12-25: kuyu ve hidrofor da depo gibi okla sagda; cizgiler kesismesin diye sira soldaki hedeften baslar
    const T = TEL ? [0, 8.8, 17.6] : [3.8, 10, 16.2], Y = TEL ? T.map(t => 61 + t * 5.785) : [76, 112, 148];
    const ok = (y, x, yol, cx, cy) => { s += `<path d="M738 ${y}H${x}${yol}"/><circle cx="${cx}" cy="${cy}" r="2.5"/>`; }, pompa = k3Cihaz("pump");
    if (k3 && kuyu) {
      const r = kuyu.online && kuyu.well.running, sn = r && kuyu.well_since ? Date.now() / 1000 - kuyu.well_since : 0;
      h += koy('data-y="showWell"', 51.7, T[0], !r ? "gri" : kuyu.well_alarm && ayar("kuyu_30dk") ? "kir" : "cya", `<i></i>Kuyu <b>${!kuyu.online ? "çevrim dışı" : !r ? "duruyor" : sn ? fmtMin(sn).trim() + "'dır" + (sn < 3600 ? " çalışıyor" : "") : "çalışıyor"}</b>`);
      ok(Y[0], 683.5, "V243H660", 658, 243);
    }
    if (k3 && pompa) {
      const p = pompa.pump, c2 = pompa.online && p.running, a = pompa.online && p.on;
      h += koy('data-y="showPump"', 51.7, T[1], c2 ? "cya" : a ? "amb" : "gri", `<i></i>Hidrofor <b>${!pompa.online ? "çevrim dışı" : c2 ? "çalışıyor" : a ? "hazır" : "kapalı"}</b>`);
      ok(Y[1], 699.5, "V226", 699.5, 228);
    }
    if (k3 && depo) {
      const f = depo.online ? depo.tank.full : null;
      h += koy('data-y="nDepo"', 51.7, T[2], f ? "yes" : f === false ? "kir" : "gri", `<i></i>Depo <b>${f ? "dolu" : f === false ? "dolu değil" : "bilinmiyor"}</b>`);
      ok(Y[2], 719, "V201", 719, 203);
    }
    yaz("nEtk", h); yaz("nCiz", s);
    const m = k3 && devices.filter(d => d.motion_now && isCam(d) && !ALERT_HIDE(d)).map(d => HAL.find(x => x[0].test(lowTr(d.name)))).find(Boolean);
    $("nHal").className = m ? "acik" : ""; if (m) { $("nHal").style.left = m[1] + "%"; $("nHal").style.top = m[2] + "%"; }
  }

  /* ---- uyarilar: kurallar index.html ile ayni, sadece gorunusu farkli ---- */
  function uyarilar() {
    const U = [], now = Date.now() / 1000, ek = (r, i, b, k, t, y) => U.push({ r, i, b, k: k || "", t: t || "", y: y || "" }), tus = (ad, f) => `<button ${f}>${ad}</button>`;
    const har = devices.filter(d => d.motion_now && !ALERT_HIDE(d));
    if (har.length) ek("kir", "sen", "Hareket var: " + har.map(d => d.name).join(", "), har.some(isCam) ? "Kamerada, şimdi" : "Sensörde, şimdi");
    devices.filter(d => d.well && d.well_since && d.well_alarm && ayar("kuyu_30dk")).forEach(d => ek("kir", "dam", `${d.name} ${fmtMin(now - d.well_since)} çalışıyor`, "30 dakikayı geçti", tus("Tamam", `data-kuyu="${esc(d.id)}"`), "showWell"));
    if (weather && typeof weather.temp === "number" && weather.temp <= FROST_TEMP && ayar("don") && Date.now() > frostSnooze) {
      const l = [...new Set(frostDevs().map(x => x.name ? x.name + " vanası" : x.d.name))];
      if (l.length) ek("buz", "der", `Don riski, dışarısı ${nokta(weather.temp, 1)}°`, "Açık: " + l.join(", "), tus("Kapat", 'data-y="frostOff"') + tus("Açık kalsın", 'data-y="frostLater"'));
    }
    if (ayar("kesinti")) {
      if (failSince && Date.now() - failSince > 60000) ek("tur", "sim", "Evim Tuya'ya ulaşamıyor", `${hhmm(failSince / 1000)}'den beri, internet gitmiş olabilir`, "", "showOutages");
      outages.open.forEach(o => ek("tur", "sim", `${o.site}: elektrik${o.kind === "power" ? "" : " ya da internet"} gitti`, `${fmtMin(now - o.start)} oldu`, "", "showOutages"));
    }
    const K = kurallar.filter(k => ayar(k.key) && (!k.ekran || k.ekran === "koy"));
    K.forEach(k => ek(k.kay ? "buz" : "tur", k.kay ? "uya" : "sim", k.text, k.sub, tus("Tamam", `data-kural="${esc(k.key)}"`)));
    const kus = !ayar("kanarya") ? null : lastSeen.find(x => x.bird && !x.error && (!x.last || now - x.last > BIRD_DAYS * 86400));
    if (kus) ek("amb", "uya", `Kanaryalara ${kus.last ? Math.floor((now - kus.last) / 86400) : BIRD_DAYS} gündür bakılmadı`, "Kontrol etmek gerekir");
    if (ayar("kesinti") && !outages.open.length) outages.log.filter(o => now - o.end < 3 * 3600).slice(0, 1).forEach(o => ek("tur", "sim", `${o.site}: kesinti bitti`, `${hhmm(o.start)}–${hhmm(o.end)} arası`, "", "showOutages"));
    const c = u => `<div class="uy ${u.r}" ${u.y ? `data-y="${u.y}"` : ""}>${ik(u.i)}<span>${esc(u.b)}<small>${esc(u.k)}</small></span>${u.t}</div>`;
    yaz("nUyari", U.slice(0, 2).map(c).join("") + (U.length > 2 ? `<button class="b kir cok" data-s="uyari">+${U.length - 2}</button>` : ""));
    yaz("nUyL", U.map(c).join("") || '<div class="bos">Şu an uyarı yok.</div>');
    const once = H.classList.contains("uyari"); H.classList.toggle("uyari", U.length > 0); if (TEL && once !== U.length > 0) olc();   // telefonda serit gorseli asagi iter
  }

  /* ---- menuler ---- */
  const AD = { projektor: "Bahçe projektörü", kanarya: "Kanarya odası" };
  // Kamelya ışıkları 2. tuş bozuk, listede yok (Mert 2026-12-26; telefondaki menüyle aynı)
  function isiklar() {   // 3D'deki lambalar + Isiklar listesindeki diger cihazlar, her tus bir satir
    const L = [], var_ = new Set();
    EV3D.forEach((g, i) => { if (g.cok) return; const c = ev3dCtl(g); if (!c) return; L.push({ g, c, ad: AD[K3_LAMBA[i]] || g.label }); c.all ? c.d.gangs.forEach(x => var_.add(c.d.id + x.code)) : var_.add(c.d.id + c.code); });
    matchNames(FAVORITES, devices.filter(d => !isEnergy(d) && !isCam(d) && !isGarage(d) && !isDoor(d) && (d.switch_code || d.gangs))).forEach(d => {
      const ad = d.name.trim().replace(/müşteminat$/i, "Müştemilat 1").replace(/müşteminat/i, "Müştemilat").replace(/^./, x => x.toLocaleUpperCase("tr"));   // Tuya'daki adi yanlis yazili
      (d.gangs || [{ code: d.switch_code, on: d.on }]).forEach((x, i) => { if (!var_.has(d.id + x.code) && !(x.code === "switch_2" && /^kamelya isiklari/.test(lowTr(d.name).trim()))) L.push({ g: { name: d.name, code: x.code, label: d.gangs ? `${ad} ${i + 1}` : ad }, c: { d, code: x.code, on: x.on }, ad: d.gangs ? `${ad} · ${i + 1}` : ad }); });
    });
    return L;
  }
  const satir = (ad, d, on, i, ne) => `<button class="r ${d && d.online && on ? "on" : ""} ${d && d.online ? "" : "yok"}" data-${ne}="${i}">${esc(ad)}${d && d.online ? "" : `<small>${d ? "çevrim dışı" : "vana yok"}</small>`}<s></s></button>`;
  let IS = [], SUL = [];
  // Mert 2026-12-25: ev muslugu ana ekranda oldugu icin listede yok; yerine kumes onu sulama (cizimde bolgesi yoksa cihaz adindan bulunur)
  function sulama() {
    const L = sZones.filter(z => !/musl/.test(lowTr(z.name || ""))).map(z => ({ ad: z.name, z, c: zoneCtl(z) }));
    if (!L.some(x => /kumes/.test(lowTr(x.ad)))) {
      const d = devices.find(x => { const n = lowTr(x.name); return (x.switch_code || x.gangs) && /kumes/.test(n) && /sula|onu|vana|valf|fiskiye/.test(n) && !/lamba|isik/.test(n); });
      const g = d && { name: d.name, code: d.gangs ? null : d.switch_code, label: "Kümes önü sulama" };
      L.push({ ad: "Kümes önü sulama", g: g || {}, c: g ? ev3dCtl(g) : null });
    }
    return L;
  }
  function menuler() {
    IS = isiklar(); const acik = IS.filter(x => x.c.d.online && x.c.on).length, suA = (SUL = sulama()).filter(x => x.c && x.c.d.online && x.c.on).length;
    const pil = devices.filter(d => d.battery !== undefined && bLevel(d.battery) === "low").length, s = section;
    const T = [["fav", "amp", "Işıklar", "amb", acik ? acik + " açık" : ""], ["klima", "der", "İklimlendirme", "mer", klima && klima.ac_on ? "açık" : ""], ["sulama", "dam", "Sulama", "cya", suA ? suA + " açık" : ""], ["sensor", "sen", "Sensörler", "mor", pil ? pil + " pil" : ""], ["all", "kil", "Tüm cihazlar", "gri", ""]];
    yaz("nDok", T.map(t => `<button class="b ${t[3]} ${s === t[0] ? "sec" : ""}" data-s="${t[0]}">${ik(t[1])}${t[2]}<em>${t[4]}</em></button>`).join(""));
    $("nRapB").classList.toggle("sec", s === "rapor"); $("nGzB").classList.toggle("sec", s === "guzergah");
    yaz("nIsik", IS.map((x, i) => satir(x.ad, x.c.d, x.c.on, i, "l")).join("") || '<div class="bos">Işık bulunamadı.</div>');
    yaz("nSu", SUL.map((x, i) => satir(x.ad, x.c && x.c.d, x.c && x.c.on, i, "z")).join(""));
    yaz("nKapL", kapilar().map(d => `<div class="kap ${d.online && d.door_open ? "ac" : ""}">${esc(kapiAd(d))}<b>${!d.online ? "Çevrim dışı" : d.door_open ? "Açık" : "Kapalı"}</b></div>`).join("") || '<div class="bos">Kapı sensörü yok.</div>');
    const B = { enerji: ["", "sim", "Elektrik", "amb"], rapor: ["", "rap", "Kamera raporu", "yes"], guzergah: ["", "guz", "Güzergah", "cya"], uyari: ["", "uya", "Uyarılar", "kir"] }[s] || T.find(t => t[0] === s);
    H.classList.toggle("panel", !!B); if (!s) H.classList.remove("harita");
    if (B) { yaz("nPanB", ik(B[1]) + B[2]); $("nPan").className = B[3]; }
    kok.querySelectorAll("#nPanG > div").forEach(e => { const a = e.dataset.p === s; if (a && !e.classList.contains("acik")) $("nPanG").scrollTop = 0; e.classList.toggle("acik", a); });
  }

  /* ---- guzergah (Mert 2026-12-29): kameralarin gordugu yuruyus, buyuk koy resminin ustune cizilir ---- */
  let GZ = { gunler: [], gezinti: [] }, gzGun = "", gzT = 0, gzBak = 0, gzCizili = "", gzDur = null;
  const gzAd = g => { const f = gunF(new Date(+g.slice(0, 4), g.slice(4, 6) - 1, +g.slice(6)) / 1000); return f === 0 ? "Bugün" : f === 1 ? "Dün" : new Date(+g.slice(0, 4), g.slice(4, 6) - 1, +g.slice(6)).toLocaleDateString("tr-TR", { day: "numeric", month: "short" }); };
  async function gzYukle() { gzBak = Date.now(); try { const r = await fetch("/api/telefon/guzergah?gun=" + gzGun, { cache: "no-store" }); if (r.ok) { GZ = await r.json(); gzGun = GZ.gun; guzergah(); } } catch (e) { /* sonra */ } }
  function guzergah() {
    const ac = section === "guzergah"; H.classList.toggle("guzergah", ac);
    if (ac && Date.now() - gzBak > 30000) gzYukle();
    const g = ac && (GZ.gezinti.find(x => x.t0 === gzT) || GZ.gezinti[0]), k = g ? g.t0 + "|" + g.t1 : "";
    if (k !== gzCizili) { gzCizili = k; if (gzDur) gzDur(); gzDur = null; $("nGz").innerHTML = ""; if (g) gzDur = Guzergah.yol($("nGz"), g, 0, 0, .75); }
    if (!ac) return;
    yaz("nGzL", `<div class="sek gun">${GZ.gunler.map(x => `<button class="b cya ${x === GZ.gun ? "sec" : ""}" data-gz="g${x}">${gzAd(x)}</button>`).join("")}</div>`
      + (GZ.gezinti.map(x => `<button class="m b gzs ${x === g ? "acik" : ""}" data-gz="${x.t0}"><b>${Guzergah.sa(x.t0)} – ${Guzergah.sa(x.t1)}</b><span>${Guzergah.sure(x.t1 - x.t0)} · ${x.metre} m</span></button>`).join("") || '<div class="bos">Bu gün için kayıtlı yürüyüş yok.</div>')
      + '<div class="not">Yeşil nokta başlangıç, kırmızı nokta bitiş. Yaklaşık 1 metre hata olabilir. Kamera görmeyen yerde çizgi düz gider. 7 gün saklanır.</div>');
  }

  /* ---- kamera raporu ---- */
  let RAP = [], rapT = 0;
  const gunF = t => { const a = new Date(t * 1000), b = new Date(); a.setHours(0, 0, 0, 0); b.setHours(0, 0, 0, 0); return Math.round((b - a) / 864e5); };
  const rapAd = r => { const g = gunF(r.t - (r.tur === "gece" ? 0 : 6 * 3600)),   // gece yarisindan sonra yazilan aksam raporu onceki aksamin
      n = r.tur === "gece"; return g === 0 ? (n ? "Bu sabah" : "Bu akşam") : g === 1 ? (n ? "Dün sabah" : "Dün akşam") : new Date(r.t * 1000).toLocaleDateString("tr-TR", { day: "numeric", month: "short" }); };
  const kamAd = id => { const d = devices.find(x => x.id === id) || xiCam.find(x => x.id === id); return !d ? "" : d.xi ? (n => n.charAt(0).toLocaleUpperCase("tr") + n.slice(1))(d.name.replace(/^(Evin|Ev) /, "").replace(/ çimler$/, "")) : d.name.replace(/\s*kamera(sı)?\s*$/i, ""); };
  const SIRA = [/bah[cç]e/, /kamelya/, /çimler/, /arka/, /k[uü]mes/, /kanarya/], sira = d => { const i = SIRA.findIndex(r => r.test(d.name.toLocaleLowerCase("tr"))); return i < 0 ? 9 : i; };
  const sirada = () => camList().filter(d => !camKus(d)).length;
  function rapor() {
    const L = RAP.slice(0, 3), r = L.find(x => x.t === rapT) || L[0];
    const yeni = !!L[0] && store.get("koy-rapor") !== String(L[0].t);
    if (section === "rapor" && r) { if (yeni && r === L[0]) store.set("koy-rapor", L[0].t); }
    $("nRapB").querySelector("i").hidden = !yeni || section === "rapor";
    if (section === "rapor" && Date.now() - garBak > 30000) garYukle();
    const sek = `<div class="sek">${L.map(x => `<button class="b yes ${x === r && !garSec ? "sec" : ""}" data-r="${x.t}">${rapAd(x)}</button>`).join("")}<button class="b yes ${garSec ? "sec" : ""}" data-r="garaj">Garaj kapısı</button></div>`;
    if (garSec) {   // Mert 2026-12-29: kapi her acildiginda kisa kaydi
      yaz("nRap", sek + (GAR.length ? GAR.slice(0, 15).map((o, i) => `<button class="m b ${o.klip ? "oyn" : ""}" data-m="g|${i}"><span><b>${gunF(o.t) === 0 ? "Bugün" : gunF(o.t) === 1 ? "Dün" : new Date(o.t * 1000).toLocaleDateString("tr-TR", { day: "numeric", month: "short" })}</b>${hhmm(o.t)}</span>${esc(garAd(o))}${o.klip ? ik("oyn") : ` · ${esc(o.neden || "kayıt yok")}`}</button>`).join("") : '<div class="bos">Son 7 günde kapının açıldığını görmedim.</div>'));
      return;
    }
    yaz("nRap", !r ? sek + '<div class="bos">Henüz rapor yok. Akşam 21:00\'e doğru ve sabah 10:00\'a doğru yazılır.</div>'
      : sek + `<p class="oz">${esc(r.ozet)}</p>`
        + r.maddeler.map((m, i) => `<button class="m b ${m.klip ? "oyn" : ""} ${m.onem ? "tur" : ""}" data-m="${r.t}|${i}">${m.t || m.cid ? `<span><b>${esc(kamAd(m.cid))}</b>${m.t ? hhmm(m.t) : ""}</span>` : ""}${esc(m.metin)}${m.klip ? ik("oyn") : ""}</button>`).join("")
        + `<div class="not">${hhmm(r.t)}'de yazıldı.${r.maddeler.some(m => m.klip) ? " Oklu satıra dokun, o anın kaydı açılsın." : ""}</div>`);
  }
  let GAR = [], garSec = false, garBak = 0;
  const garAd = o => o.arabalar.length ? o.arabalar.map(x => x.charAt(0).toLocaleUpperCase("tr") + x.slice(1)).join(", ") : "Kapı açıldı" + (o.kapandi ? `, ${o.kapandi - o.t < 90 ? o.kapandi - o.t + " sn" : Math.round((o.kapandi - o.t) / 60) + " dk"} sonra kapandı` : "");
  async function garYukle() { garBak = Date.now(); try { const r = await fetch("/api/telefon/garaj-kayit", { cache: "no-store" }); if (r.ok) { GAR = (await r.json()).olaylar || []; rapor(); } } catch (e) { /* */ } }
  async function rapYukle() { try { const r = await fetch("/api/telefon/rapor", { cache: "no-store" }); if (r.ok) { RAP = (await r.json()).raporlar || []; rapor(); } } catch (e) { /* */ } }
  const V = oyn.querySelector("video"), [tekrar, kapat] = oyn.querySelectorAll("button"), not = oyn.querySelector("span"); let oy = null, parca = 0;
  function oynat(m) { oy = m; parca = 0; oyn.querySelector("p").textContent = `${kamAd(m.cid)} · ${hhmm(m.t)} · ${m.metin}`; oyn.classList.add("acik"); parcaAc(); }
  function parcaAc() {
    const o = oy, p = o.klip[parca]; not.textContent = "Kayıt açılıyor…"; tekrar.hidden = true;
    V.src = "/api/telefon/kayit?id=" + encodeURIComponent(o.cid) + "&dosya=" + encodeURIComponent(p.dosya);
    V.onloadedmetadata = () => { try { V.currentTime = p.bas; } catch (e) { /* */ } V.play().catch(() => {}); };
    V.onplaying = () => { not.textContent = ""; }; V.onerror = () => { if (oy) not.textContent = "Kayıt açılamadı."; };
    V.ontimeupdate = () => { lastTouch = Date.now(); if (oy !== o || V.currentTime < p.bit) return; if (parca + 1 < o.klip.length) { parca++; parcaAc(); return; } V.ontimeupdate = null; V.pause(); not.textContent = "Bitti."; tekrar.hidden = false; };
  }
  tekrar.onclick = () => { parca = 0; parcaAc(); }; kapat.onclick = () => { oy = null; V.ontimeupdate = null; V.pause(); V.removeAttribute("src"); V.load(); oyn.classList.remove("acik"); };

  /* ---- kameralar: kapaliyken son goruntu durur ---- */
  const resT = {};
  async function resimler() {
    if (document.hidden) return;
    for (const d of camList()) {
      const st = camState[d.id]; if (!st || st.el.classList.contains("playing")) continue;
      try {
        const r = await fetch("/api/koy/kamera-kare?id=" + encodeURIComponent(d.id)); if (!r.ok) continue;
        const u = URL.createObjectURL(await r.blob()), c = st.el.querySelector(".cover"), z = +r.headers.get("X-Zaman");
        c.style.backgroundImage = `url("${u}")`; c.classList.add("resim"); if (st.resim) { const e = st.resim; setTimeout(() => URL.revokeObjectURL(e), 3000); } st.resim = u; resT[d.id] = z;
      } catch (e) { /* */ }
    }
    kameralar();
  }
  // Tek tik: butun kameralar surekli acik / kapali (Mert 2026-12-26). Her cihaz kendi secimini hatirlar.
  // Nokta: gri = kapali, yesil = hepsi, turuncu = bazilari surekli acik. Biri bile aciksa dokununca hepsi kapanir.
  const surSay = () => { const L = camList().filter(d => !camKus(d)).map(d => camState[d.id]).filter(Boolean), n = L.filter(st => st.always).length; return !n ? "false" : n < L.length ? "mixed" : "true"; };
  $("nSur").onclick = () => {
    const ac = surSay() === "false";
    camList().filter(d => !camKus(d)).forEach(d => { const st = camState[d.id]; if (!st) return; const cb = st.el.querySelector(".always");
      cb.checked = st.always = ac; store.set("cam-always-" + d.id, ac ? "1" : "0");
      if (ac) { if (d.online && !camAcik(st)) playCam(d.id); } else { st.auto = false; if (camAcik(st)) stopCam(d.id); } });
    toast(ac ? "Kameralar sürekli açık" : "Kameralar kapatıldı, sürekli açık değil"); kameralar();
  };
  function kameralar() {
    $("nSur").hidden = !camList().length; $("nSur").setAttribute("aria-pressed", surSay());
    camList().forEach(d => {
      const st = camState[d.id]; if (!st) return;
      if (!st.kz) { st.el.querySelector(".cname").textContent = kamAd(d.id); st.kz = document.createElement("span"); st.kz.className = "kz"; st.el.querySelector(".ctop").appendChild(st.kz); st.el.style.order = sira(d); st.el.classList.toggle("kus", camKus(d)); }
      const m = resT[d.id] ? Math.floor((Date.now() / 1000 - resT[d.id]) / 60) : 0; st.kz.textContent = !d.online ? "çevrim dışı" : m > 1 ? m < 60 ? m + " dk önce" : hhmm(resT[d.id]) : "";
      st.el.querySelector(".cover").classList.toggle("bag", !!st.busy);
    });
  }

  /* ---- Hepsi canli: dort esit kare; kamera sayisi tekse son karede saat, son hareketler ve tuslar (Mert 2026-12-25) ---- */
  const duv = document.createElement("div"); duv.id = "nDuv"; $("cams").appendChild(duv);
  duv.innerHTML = `<div id="nDuvU"></div><div id="nDuvH"></div><div class="tus"><a class="b kir" href="/kayitlar">${ik("kay")}Kayıtlar</a><button class="b yes" data-d="rapor">${ik("rap")}Rapor</button><button class="b cya" data-d="">${ik("cik")}Kapat</button></div>`;
  duv.addEventListener("click", e => { const b = e.target.closest("[data-d]"); if (!b) return; camWallClose(); if (b.dataset.d && section !== b.dataset.d) openSection(b.dataset.d); });
  function duvar() {
    const n = camList().length, s = !TEL && n > 4 ? 3 : 2; duv.classList.toggle("var", n % s > 0); duv.classList.toggle("dar", s > 2); duv.style.gridColumn = "span " + (s - n % s); if (olc.n !== Math.max(3, sirada()) || olc.h !== n) { olc.h = n; olc(); }   // cihazlar gelince kamera sayisina gore olc
    if (!camWall) return;
    const d = new Date(), i = n => String(n).padStart(2, "0"), bugun = new Date(d.getFullYear(), d.getMonth(), d.getDate()) / 1000, simdi = d / 1000;
    yaz("nDuvU", `<b>${i(d.getHours())}:${i(d.getMinutes())}</b><span>${d.getDate()} ${MONTHS[d.getMonth()]} ${DAYS[d.getDay()]}</span>`);
    const L = lastSeen.filter(x => x.last && !x.error).sort((a, b) => b.last - a.last).slice(0, duv.classList.contains("dar") ? 2 : 3);
    yaz("nDuvH", L.length ? "<h4>Son hareketler</h4>" + L.map(x => { const dk = Math.round((simdi - x.last) / 60);
      return `<div><span>${esc(x.name)}</span><b>${dk < 1 ? "az önce" : dk < 60 ? dk + " dk önce" : x.last >= bugun ? hhmm(x.last) : x.last >= bugun - 86400 ? "dün " + hhmm(x.last) : Math.ceil((bugun - x.last) / 86400) + " gün önce"}</b></div>`; }).join("") : "");
  }

  /* ---- dokunma ---- */
  const YAP = { nHarita() { sEdit = true; H.classList.add("harita"); render(); }, nDepo() { k3Bilgi("depo"); }, showYear, showWell, showPump, allLightsOff, leaveStart, camWallOpen() { camWallOpen(); duvar(); }, kanarya() { const c = camList().find(x => /kanarya/.test(lowTr(x.name))), st = c && camState[c.id]; if (st) st.el.querySelector(".zoom").click(); }, heaterTap, frostOff, frostLater() { frostLater(); render(); }, showOutages };
  kok.addEventListener("click", e => {
    const b = e.target.closest("[data-y],[data-s],[data-l],[data-z],[data-r],[data-m],[data-kural],[data-kuyu],[data-gz]"); if (!b || !kok.contains(b)) return;
    const v = b.dataset;
    if (v.gz) { if (v.gz[0] === "g") { gzGun = v.gz.slice(1); gzT = 0; gzYukle(); } else { gzT = +v.gz; guzergah(); } }
    else if (v.kural) kuralTamam(v.kural).then(render); else if (v.kuyu) wellAck(v.kuyu);
    else if (v.y) YAP[v.y](); else if (v.s === "") { section = ""; render(); } else if (v.s) openSection(v.s);
    else if (v.l) ev3dTap(IS[+v.l].g); else if (v.z) { sEdit = false; const x = SUL[+v.z]; x.g ? x.c ? ev3dTap(x.g) : toast("Kümes önü sulama vanası Tuya'da bulunamadı") : zoneTap(x.z); }
    else if (v.r) { garSec = v.r === "garaj"; if (!garSec) rapT = +v.r; rapor(); } else if (v.m && v.m.startsWith("g|")) { const o = GAR[+v.m.slice(2)]; if (o.klip) oynat({ ...o, metin: garAd(o) }); else toast(o.neden || "Bu ana ait kayıt yok"); } else if (v.m) { const [t, i] = v.m.split("|"), m = RAP.find(x => x.t === +t).maddeler[+i]; if (m.klip) oynat(m); }
  });
  $("nHava").onclick = showWeek;

  /* ---- index.html'in cizimlerine baglan ---- */
  const _render = render, _mus = renderMusluk, _macY = renderMatches, _gar = renderGarages;
  renderGarages = function () { _gar(); kok.querySelectorAll("#garages .gbtn").forEach(e => { if (e._dev) e.classList.toggle("tekli", e._dev.id === "tekli"); }); };   // garaj mavi, tekli kapi yesil ve altta
  renderMusluk = function () { _mus(); const t = $("musName"), h = t.parentNode.querySelector(".ghint"), b = $("musBtn"); if (eski.mus !== b.className + t.textContent) { eski.mus = b.className + t.textContent; const on = b.classList.contains("on"), off = b.classList.contains("off"); t.textContent = "Ev musluğu"; h.textContent = off ? "Çevrim dışı" : on ? "Açık" : "Kapalı"; eski.mus = b.className + "Ev musluğu"; } };
  renderEv3d = sahne;   // hareket ve kapi kodlari da bunu cagirir
  renderMatches = function () { _macY(); ciz(); };
  function ciz() { for (const f of [sol, sahne, uyarilar, menuler, rapor, guzergah, kameralar, duvar]) try { f(); } catch (e) { console.error("neon", e); } }
  render = function () { _render(); [...$("energy").children].forEach(e => { if (/Lüleburgaz/.test(e.querySelector(".ename").textContent)) e.remove(); }); ciz(); };   // Mert: Burgaz ev elektrigi bu ekranda yok
  const puan = async () => { try { puanlar = (await (await fetch("/api/puan")).json()).takimlar || []; sol(); } catch (e) { /* */ } };
  olc(); saat(); setInterval(saat, 5000); puan(); setInterval(puan, 2 * 60000); rapYukle(); setInterval(rapYukle, 2 * 60000);
  setTimeout(resimler, 2500); setInterval(resimler, 60000); render();
})();
