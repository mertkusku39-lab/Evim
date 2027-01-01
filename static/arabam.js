/* Arabam (Mert 2026-12-31): arabadaki Samsung SmartTag. Ana sayfada kart, #araba sayfasinda harita. Harita: OpenStreetMap + Leaflet. */
(function () {
  const g = id => document.getElementById(id), P = n => String(n).padStart(2, "0"), YER = { ev: "Evde", koy: "Köyde" };
  const k = s => String(s == null ? "" : s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
  let D = null, acik = false, adres = null, H = {}, kap = "", mesaj = "", isde = false, lf = null, ekle = null, zorla = null, Y = null, donem = "bugun", ySec = null, yAyar = false;   // ekle: yeni favori yer {ad, lat, lon}
  document.head.insertAdjacentHTML("beforeend", `<style>
#arKart{display:flex;align-items:center;padding:9px 14px;font-size:13.500px;cursor:pointer}#arKart svg{flex:0 0 17px;margin-right:8px}#arKart b{font-weight:600;margin-right:8px}#arKart .z{flex:1;min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;color:#dfe6f0}#arKart small{color:#a9b6ca;font-size:12px;margin-left:8px;white-space:nowrap}
#arKart .n{color:#5ff0a8;font-weight:600}#arKart .u,#arSayfa .u{color:#ffb86b}
#arHar{height:300px;border-radius:18px;overflow:hidden;border:1px solid rgba(255,255,255,.1);background:#17202f;position:relative;z-index:0}
#arHar .leaflet-tile{filter:invert(1) hue-rotate(180deg) brightness(.95) contrast(.88) saturate(.7)}#arHar .leaflet-control-attribution{background:rgba(15,21,33,.75);color:#a9b6ca;font-size:10px}#arHar .leaflet-control-attribution a{color:#a9b6ca}
#arHar .leaflet-bar a{background:#1b2436;color:#eef3fa;border-color:rgba(255,255,255,.12)}
#arSayfa .d{display:flex;align-items:center;margin:14px 2px 12px}#arSayfa .d b{font-size:22px}#arSayfa .d small{display:block;color:#a9b6ca;font-size:13px;margin-top:2px}
#arSayfa .bt{font:inherit;font-size:14px;font-weight:600;border:0;border-radius:12px;padding:11px 15px;background:#4fa0ff;color:#08121f;text-decoration:none;display:inline-block;cursor:pointer;white-space:nowrap}#arSayfa .d .bt{margin-left:auto}
#arSayfa .bt.s{background:rgba(255,255,255,.08);color:#dfe6f0;border:1px solid rgba(255,255,255,.14);padding:9px 13px}#arSayfa .bt:disabled{opacity:.5}
#arSayfa .t{font-size:12px;color:#8e9bb0;font-weight:700;letter-spacing:.06em;margin:14px 4px 7px}
#arSayfa .k{background:rgba(255,255,255,.05);border:1px solid rgba(255,255,255,.09);border-radius:16px;padding:4px 14px;margin-bottom:10px}#arSayfa .r{display:flex;align-items:center;font-size:14.5px;padding:11px 0;border-top:1px solid rgba(255,255,255,.07)}#arSayfa .r:first-child{border:0}#arSayfa .r em{font-style:normal;margin-left:auto;color:#a9b6ca;font-size:13px}
#arSayfa .sw{margin-left:auto;flex:0 0 42px;width:42px;height:24px;border:0;padding:0;border-radius:12px;background:#3b475c;position:relative;cursor:pointer}#arSayfa .sw.a{background:#3ad07a}#arSayfa .sw:after{content:"";position:absolute;left:3px;top:3px;width:18px;height:18px;border-radius:50%;background:#fff}#arSayfa .sw.a:after{left:21px}
#arSayfa .p{font-size:14px;line-height:1.45;color:#c6d0df;margin:10px 2px}#arSayfa textarea{width:100%;box-sizing:border-box;height:84px;font:inherit;font-size:14px;border-radius:12px;border:1px solid rgba(255,255,255,.18);background:rgba(0,0,0,.25);color:#eef3fa;padding:10px;margin:0 0 10px}
#arSayfa .f{padding:4px 0}#arSayfa .fa{flex:1;min-width:0;display:flex;align-items:center;text-align:left;font:inherit;font-size:14.5px;color:#eef3fa;background:none;border:0;padding:6px 0;cursor:pointer}#arSayfa .fa i{font-style:normal;color:#ffc45e;font-size:18px;margin-right:10px}#arSayfa .fa span{min-width:0;overflow:hidden;text-overflow:ellipsis}#arSayfa .fa small{display:block;color:#a9b6ca;font-size:12px;margin-top:1px}#arSayfa .fa .n{color:#5ff0a8;font-weight:600}
#arSayfa .fz{flex:0 0 40px;height:40px;border:0;background:none;color:#66738a;font-size:15px;cursor:pointer;padding:0}#arSayfa .fz svg{vertical-align:middle}#arSayfa .fz.a{color:#ffc45e}
#arSayfa input{width:100%;box-sizing:border-box;font:inherit;font-size:16px;border-radius:12px;border:1px solid rgba(255,255,255,.18);background:rgba(0,0,0,.25);color:#eef3fa;padding:10px 12px}
#arSayfa .cp{display:flex;margin:0 -3px 10px}#arSayfa .cp button{flex:1;margin:0 3px;font:inherit;font-size:13px;font-weight:600;padding:9px 0;border-radius:11px;border:1px solid rgba(255,255,255,.12);background:rgba(255,255,255,.05);color:#c6d0df;cursor:pointer;white-space:nowrap}#arSayfa .cp button.a{background:#4fa0ff;border-color:#4fa0ff;color:#08121f}
#arSayfa .oz{display:flex;padding:11px 0 9px}#arSayfa .oz div{flex:1;text-align:center;border-left:1px solid rgba(255,255,255,.08)}#arSayfa .oz div:first-child{border:0}#arSayfa .oz b{display:block;font-size:19px;white-space:nowrap}#arSayfa .oz small{color:#a9b6ca;font-size:12px}
#arSayfa .y{display:flex;width:100%;text-align:left;font:inherit;color:#eef3fa;background:none;border:0;border-top:1px solid rgba(255,255,255,.07);padding:10px 0;cursor:pointer}#arSayfa .y span{flex:1;min-width:0;font-size:14.5px}#arSayfa .y small{display:block;color:#a9b6ca;font-size:12px;margin-top:2px}#arSayfa .y em{font-style:normal;text-align:right;margin-left:10px;font-size:14px;white-space:nowrap}#arSayfa .y.a span{color:#ffc45e}
#arSayfa .al{font:inherit;font-size:12.5px;color:#a9b6ca;background:none;border:0;border-top:1px solid rgba(255,255,255,.07);width:100%;text-align:left;padding:10px 0;cursor:pointer}#arSayfa .al u{color:#8cc2ff;text-decoration:none;white-space:nowrap}#arSayfa .ay{display:flex;margin-bottom:10px}#arSayfa .ay label{flex:1;font-size:12px;color:#a9b6ca}#arSayfa .ay label+label{margin-left:10px}#arSayfa .ay input{margin-top:4px}
.arYil{color:#ffc45e;font-size:25px;line-height:26px;text-align:center;text-shadow:0 0 3px #000,0 1px 4px #000}.arYil.y{color:#fff;font-size:32px;line-height:32px}
#arSayfa .yb{display:flex;flex-wrap:wrap;margin:0 -4px}#arSayfa .yb .bt{margin:0 4px 8px}</style>`);
  const once = t => { const d = Math.max(0, Math.round((D.simdi - t) / 60)); return d < 1 ? "şimdi görüldü" : d < 60 ? d + " dk önce görüldü" : d < 1440 ? Math.floor(d / 60) + " saat önce görüldü" : Math.floor(d / 1440) + " gün önce görüldü"; };
  const saat = t => { const x = new Date(t * 1000); return P(x.getHours()) + ":" + P(x.getMinutes()); };
  const gun = t => new Date(t * 1000).toDateString();
  const favAd = () => { const f = D.favori.find(x => x.id === D.fav_yer); return f && f.ad; };
  const yerAd = () => !D.son ? "Yeri bekleniyor" : favAd() ? k(favAd()) : D.yer ? YER[D.yer] : D.yerler.length === 2 ? "Yolda" : D.yerler.length ? "Başka yerde" : "Haritada";
  const pil = p => p == null ? "" : p > 40 ? " · etiketin pili iyi" : p > 10 ? " · <span class=\"u\">etiketin pili az</span>" : " · <span class=\"u\">etiketin pili bitiyor</span>";
  function leaflet() {   // harita kodu sadece araba bagliyken iner
    return lf || (lf = new Promise((ok, no) => {
      document.head.insertAdjacentHTML("beforeend", '<link rel="stylesheet" href="/static/leaflet.css?v=1">');
      const s = document.createElement("script"); s.src = "/static/leaflet.js?v=1"; s.onload = ok; s.onerror = () => { lf = null; no(); }; document.head.appendChild(s);
    }));
  }
  const IKON = '<svg viewBox="0 0 34 42" width="34" height="42"><path d="M17 40C3 25 2 21 2 16a15 15 0 0 1 30 0c0 5-1 9-15 24z" fill="#4fa0ff" stroke="#fff" stroke-width="2"/><path d="M10 17l2-5h10l2 5zM9 16h16v5H9z" fill="#fff"/></svg>';
  function harita(id, kucuk) {
    const e = g(id); if (!e || !D.son) return;
    leaflet().then(() => {
      const el = g(id); if (!el || !D.son) return;
      const m = [D.son.lat, D.son.lon];
      if (!H[id] || H[id].el !== el) {
        if (H[id]) try { H[id].h.remove(); } catch (x) { /* */ }
        const h = L.map(el, kucuk ? { zoomControl: false, attributionControl: false, dragging: false, touchZoom: false, scrollWheelZoom: false, doubleClickZoom: false, keyboard: false, boxZoom: false } : { zoomControl: true });
        h.setView(m, kucuk ? 14 : 15);
        L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", { maxZoom: 19, attribution: '&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">OpenStreetMap</a>' }).addTo(h);
        if (!kucuk) h.attributionControl.setPrefix(false);
        const i = L.marker(m, { icon: L.divIcon({ html: IKON, className: "", iconSize: [34, 42], iconAnchor: [17, kucuk ? 22 : 40] }), interactive: false }).addTo(h);
        const c = kucuk ? null : L.circle(m, { radius: D.son.hassas || 0, color: "#4fa0ff", weight: 1, fillOpacity: .12, interactive: false }).addTo(h);
        H[id] = { el, h, i, c, m: "" + m };
      } else if (H[id].m !== "" + m) { H[id].m = "" + m; H[id].i.setLatLng(m); H[id].h.setView(m, H[id].h.getZoom()); if (H[id].c) { H[id].c.setLatLng(m); H[id].c.setRadius(D.son.hassas || 0); } }
      H[id].h.invalidateSize();
      if (!kucuk) { yildizlar(H[id]); cizgi(H[id]); }
    }).catch(() => {});
  }
  function yildizlar(x) {   // kayitli yerler ve eklenmekte olan
    const imza = JSON.stringify([D.favori, ekle && [ekle.lat, ekle.lon]]); if (x.y && x.yi === imza) return;
    if (x.y) x.y.remove(); else x.h.on("click", e => { if (ekle) { ekle.lat = e.latlng.lat; ekle.lon = e.latlng.lng; yildizlar(x); } });
    x.yi = imza; x.y = L.layerGroup().addTo(x.h);
    const koy = (f, s) => L.marker([f.lat, f.lon], { interactive: false, zIndexOffset: s ? 900 : -10, icon: L.divIcon({ html: "★", className: "arYil" + (s ? " y" : ""), iconSize: s ? [32, 32] : [26, 26] }) }).addTo(x.y);
    D.favori.forEach(f => koy(f)); if (ekle) koy(ekle, 1);
  }
  // --- guzergah (Mert 2027-01-01): nereleri gezmis, kac km, kac litre, kac lira ---
  function cizgi(x, sigdir) {
    const L0 = Y ? (ySec == null ? Y.yol : Y.yol.filter(y => y.bas === ySec)) : [], imza = donem + ySec + L0.map(y => y.bas + "/" + y.nokta.length).join();
    if (x.zi !== imza) {
      x.zi = imza; if (x.z) x.z.remove(); x.z = L.layerGroup().addTo(x.h);
      L0.forEach(y => {
        L.polyline(y.nokta, { color: "#ffb84d", weight: 4, opacity: .9, interactive: false }).addTo(x.z);
        [y.nokta[0], y.nokta[y.nokta.length - 1]].forEach((p, i) => L.circleMarker(p, { radius: 5, color: "#0f1521", weight: 2, fillColor: i ? "#ff7a6b" : "#5ff0a8", fillOpacity: 1, interactive: false }).addTo(x.z));
      });
    }
    if (sigdir && L0.length) x.h.fitBounds([].concat(...L0.map(y => y.nokta)), { padding: [28, 28], maxZoom: 15 });
  }
  const say = (v, b) => v.toLocaleString("tr-TR", { minimumFractionDigits: b, maximumFractionDigits: b }), YK = { benzin: "Benzin", motorin: "Motorin", lpg: "LPG" };
  function guzergah() {
    let h = '<div class="t" id="arGz">GÜZERGAH</div><div class="cp">' + [["bugun", "Bugün"], ["dun", "Dün"], ["hafta", "7 gün"], ["ay", "Bu ay"]].map(x => `<button data-dn="${x[0]}"${x[0] === donem ? ' class="a"' : ""}>${x[1]}</button>`).join("") + "</div>";
    if (!Y) return h + '<div class="k"><div class="r" style="color:#a9b6ca">Yükleniyor</div></div>';
    const a = Y.ayar, gunlu = donem === "hafta" || donem === "ay", km = v => say(v, v < 100 ? 1 : 0);
    h += `<div class="k"><div class="oz"><div><b>${km(Y.km)}</b><small>km</small></div><div><b>${say(Y.lt, 1)}</b><small>litre</small></div><div><b>${say(Y.tl, 0)} ₺</b><small>yakıt</small></div></div>`;
    h += Y.yol.map(y => `<button class="y${y.bas === ySec ? " a" : ""}" data-yl="${y.bas}"><span>${y.yer[0] === y.yer[1] ? k(y.yer[0]) + " çevresi" : k(y.yer[0]) + " → " + (y.suruyor ? "yolda" : k(y.yer[1]))}<small>${gunlu ? new Date(y.bas * 1000).toLocaleDateString("tr-TR", { day: "numeric", month: "short", weekday: "short" }) + " · " : ""}${saat(y.bas)} - ${y.suruyor ? "sürüyor" : saat(y.son)}${y.ara.length ? "<br>" + y.ara.map(k).join(", ") + " üzerinden" : ""}</small></span><em>${km(y.km)} km<small>${say(y.tl, 0)} ₺</small></em></button>`).join("")
      || `<div class="r" style="color:#a9b6ca">${donem === "bugun" ? "Bugün yolculuk yok" : "Bu dönemde yolculuk yok"}</div>`;
    h += `<button class="al" data-ya="1">100 km'de ${say(a.tuketim, a.tuketim % 1 ? 1 : 0)} litre · ${YK[a.yakit]} ${say(a.fiyat, 2)} ₺ &nbsp;<u>${yAyar ? "Kapat" : "Değiştir"}</u></button>`;
    if (yAyar) h += `<div class="cp">${Object.keys(YK).map(x => `<button data-yk="${x}"${x === a.yakit ? ' class="a"' : ""}>${YK[x]}</button>`).join("")}</div><div class="ay"><label>100 km'de litre<input id="arTuk" inputmode="decimal" autocomplete="off" value="${say(a.tuketim, a.tuketim % 1 ? 1 : 0)}"></label><label>Litresi (₺)<input id="arFiy" inputmode="decimal" autocomplete="off" placeholder="${say(a.fiyat, 2)}" value="${a.elle ? say(a.fiyat, 2) : ""}"></label></div><div class="p" style="font-size:12.5px;color:#8e9bb0;margin-top:0">Litre fiyatını boş bırakırsan Lüleburgaz pompa fiyatı kullanılır.</div><button class="bt" data-yt="1" style="margin-bottom:12px">Kaydet</button>`;
    return h + `</div><div class="p" style="font-size:12.5px;color:#8e9bb0;margin-top:0">Km etiketin göründüğü noktalardan hesaplanır, yaklaşıktır.${Y.ilk && Y.simdi - Y.ilk < 30 * 86400 ? " İlk kayıt: " + new Date(Y.ilk * 1000).toLocaleDateString("tr-TR", { day: "numeric", month: "long" }) + "." : ""}</div>`;
  }
  let yNo = 0;
  async function yolAl(b, sigdir) {
    const no = ++yNo;
    try {
      const r = await fetch("/api/telefon/araba-yol?g=" + donem, b ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(b) } : {}), j = await r.json();
      if (!r.ok) { alt(j.error || "Olmadı"); return false; }
      if (no !== yNo) return true;
      j.simdi = Date.now() / 1000; Y = j; if (ySec != null && !Y.yol.some(y => y.bas === ySec)) ySec = null;
    } catch (e) { if (b) alt("Olmadı"); return false; }
    ciz(); if (sigdir && H.arHar) cizgi(H.arHar, true); return true;
  }
  document.addEventListener("click", async o => {
    const t = o.target.closest && o.target.closest("#arSayfa [data-dn],#arSayfa [data-yl],#arSayfa [data-ya],#arSayfa [data-yk],#arSayfa [data-yt]"); if (!t) return; const v = t.dataset;
    if (v.dn) { donem = v.dn; ySec = null; Y = null; ciz(); yolAl(null, true); }
    else if (v.yl) { ySec = ySec === +v.yl ? null : +v.yl; ciz(); if (H.arHar) { cizgi(H.arHar, true); g("arHar").scrollIntoView({ block: "center", behavior: "smooth" }); } }
    else if (v.ya) { yAyar = !yAyar; ciz(); }
    else if (v.yk) yolAl({ yakit: v.yk });
    else if (v.yt) { if (await yolAl({ tuketim: g("arTuk").value, fiyat: g("arFiy").value })) { yAyar = false; ciz(); } }
  });
  function kart() {   // ana sayfada tek satir (Mert 2027-01-01: "sadece ufak bisi olsun, arabam nerdeyse orda yazsin")
    const e = g("arKart"); if (!e) return; const y = D.yakin;
    const yer = !D.bagli || D.kopuk ? '<span class="u">Samsung girişi gerekiyor</span>' : !D.son ? k(D.hata || "yeri bekleniyor") : D.yer || favAd() ? `<span class="n">${yerAd()}</span>`
      : y ? (y[0] === "eve" || y[0] === "köye" ? y[0] + " " + km(y[1]) : k(y[0]) + " yerine " + km(y[1])) : "haritada gör";
    e.style.display = ""; e.innerHTML = `<svg viewBox="0 0 24 24" width="17" height="17" fill="none" stroke="#4fa0ff" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M5 12l2-5h10l2 5v5H5zM7 17v2M17 17v2M8 14.500h.01M16 14.500h.01"/></svg><b>Arabam</b><span class="z">${yer}</span>${D.son && D.bagli ? "<small>" + once(D.son.t).replace(" görüldü", "") + "</small>" : ""}`;
  }
  function bugun() {
    const L = D.olaylar.filter(o => gun(o.t) === gun(D.simdi)), S = [], ad = { koy: ["Köye vardı", "Köyden çıktı"], ev: ["Eve vardı", "Evden çıktı"] };
    L.forEach((o, i) => {
      if (o.yer === "fav") return S.push([k(o.ad) + (o.ne === "vardi" ? ": vardı" : ": ayrıldı"), saat(o.t)]);
      const n = L.slice(i + 1).find(x => x.yer !== "fav");
      S.push([ad[o.yer][o.ne === "vardi" ? 0 : 1], saat(o.t)]);
      if (o.ne === "cikti") S.push(["Yolda", saat(o.t) + " - " + (n ? saat(n.t) : "")]);
    });
    return S.reverse().map(x => `<div class="r">${x[0]}<em>${x[1]}</em></div>`).join("") || `<div class="r" style="color:#a9b6ca">${D.yerler.length ? "Bugün yer değiştirmedi" : "Önce evin ve köyün yerini kaydet"}</div>`;
  }
  function mesafe(a, b) {
    const r = Math.PI / 180, x = Math.sin((b.lat - a.lat) * r / 2) ** 2 + Math.cos(a.lat * r) * Math.cos(b.lat * r) * Math.sin((b.lon - a.lon) * r / 2) ** 2, m = 12742000 * Math.asin(Math.sqrt(x));
    return km(m);
  }
  function km(m) {
    return m < 950 ? Math.round(m / 50) * 50 + " m" : (m / 1000).toFixed(m < 9500 ? 1 : 0).replace(".", ",") + " km";
  }
  const ZIL = '<svg viewBox="0 0 24 24" width="19" height="19" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M6 16V11a6 6 0 0 1 12 0v5l1.500 2h-15zM10 21h4"/></svg>';
  function yerlerim() {
    const L = D.favori.map(f => `<div class="r f"><button class="fa" data-git="${k(f.id)}"><i>★</i><span>${k(f.ad)}<small>${f.id === D.fav_yer ? '<b class="n">Araba burada</b>' : "arabaya " + mesafe(f, D.son)}</small></span></button><button class="fz${f.bildir ? " a" : ""}" data-is="favbil" data-id="${k(f.id)}" aria-label="${k(f.ad)}: varınca haber ver">${ZIL}</button><button class="fz" data-sil="${k(f.id)}" aria-label="${k(f.ad)}: sil">✕</button></div>`).join("");
    return '<div class="t">YERLERİM</div>' + (L ? `<div class="k">${L}</div>` : "") + (ekle
      ? `<div class="k" style="padding:12px 14px"><div class="p" style="margin:0 0 9px">Yıldız arabanın olduğu yerde. Başka yer için yukarıdaki haritada oraya dokun.</div><input id="arFad" maxlength="30" autocomplete="off" placeholder="Adı, örneğin İş yeri"><div class="yb" style="margin-top:10px"><button class="bt" data-is="favori">Kaydet</button><button class="bt s" data-vaz="1">Vazgeç</button></div></div>`
      : `<div class="yb"><button class="bt s" data-yeni="1">★ Favori yer ekle</button></div>`) + (D.favori.length ? '<div class="p" style="font-size:12.5px;color:#8e9bb0;margin-top:0">Zili açarsan araba oraya varınca haber gelir.</div>' : "");
  }
  const SATIR = String.raw`a=document.documentElement.innerHTML.replace(/&amp;/g,"&").replace(/\\u0026|\\x26/gi,"&").replace(/\\\//g,"/").match(/ms-app:\/\/[^"'\s<>]+[?#][^"'\s<>]+/g)||[];b=a.find(x=>/[?&#]code=/.test(x));b?(copy(b),"KOPYALANDI"):"YOK "+a.length`;   // Samsung sayfasinin konsoluna: iki ms-app adresinden code= olani panoya kopyalar
  const giris = () => `<div class="p">${D.kopuk ? "Samsung girişi düştü, yeniden bağlamak gerekiyor. " : ""}Arabadaki SmartTag, telefonun ve saatin için Samsung hesabına bir kez girilir. İzin yalnız evdeki laptopta durur. Şifreni yalnız Samsung'un kendi sayfasına yazarsın.</div>
    <div class="t">1. SAMSUNG'A GİR</div>${adres ? `<a class="bt" data-tek="1" href="${k(adres)}" target="_blank" rel="noopener noreferrer">Samsung sayfasını aç</a>` : '<button class="bt" data-is="giris">Giriş sayfasını hazırla</button>'}
    <div class="t">2. ÇIKAN ADRESİ YAPIŞTIR</div><div class="p" style="margin-top:0">Bilgisayarda: Samsung sayfası dönmeye başlayınca yenileme. Sağ tık, İncele, Console. Aşağıdaki satırı oraya yapıştır, Enter. KOPYALANDI yazınca buraya dön, kutuya yapıştır.</div><button class="bt s" data-satir="1" style="margin-bottom:10px">Satırı kopyala</button><textarea id="arAdr" autocomplete="off" autocapitalize="off" spellcheck="false" placeholder="ms-app://…"></textarea><button class="bt" data-is="bitir">Bağla</button>`;
  function ciz() {
    const e = g("arSayfa"); if (!e || !D || !acik) return;
    let h = mesaj ? `<div class="p u">${k(mesaj)}</div>` : "";
    if (!D.bagli || D.kopuk || zorla) h += giris();
    else {
      if (D.etiketler.length > 1 && !D.etiket) h += '<div class="t">ARABADAKİ ETİKET HANGİSİ?</div><div class="yb">' + D.etiketler.map(x => `<button class="bt s" data-is="etiket" data-id="${k(x.id)}">${k(x.ad)}</button>`).join("") + "</div>";
      if (D.hata) h += `<div class="p u">${k(D.hata)}</div>`;
      if (D.son) {
        h += `<div id="arHar"></div><div class="d"><div><b>${yerAd()}</b><small>${once(D.son.t)}${pil(D.son.pil)}</small></div><a class="bt" target="_blank" rel="noopener" href="https://www.google.com/maps/dir/?api=1&amp;destination=${D.son.lat},${D.son.lon}">Yol tarifi</a></div>`;
        const eksik = ["ev", "koy"].filter(x => D.yerler.indexOf(x) < 0);
        if (eksik.length) h += `<div class="p">Araba şu an ${eksik.length === 2 ? "evdeyse ya da köydeyse" : eksik[0] === "ev" ? "evdeyse" : "köydeyse"} dokun, orayı tanısın.</div><div class="yb">` + eksik.map(x => `<button class="bt s" data-is="yer" data-yer="${x}">Burası ${x === "ev" ? "ev" : "köy"}</button>`).join("") + "</div>";
        h += `<div class="t">BUGÜN</div><div class="k">${bugun()}</div>` + guzergah() + yerlerim();
      } else if (!D.hata) h += '<div class="p">Etiketin yeri bekleniyor.</div>';
      h += `<div class="t">BİLDİRİM</div><div class="k">` + [["hareket", "Hareket edince"], ["koy", "Köye varınca"], ["ev", "Evden ayrılınca"]].map(x => `<div class="r">${x[1]}<button class="sw${D.bildirim[x[0]] ? " a" : ""}" data-is="bildirim" data-ne="${x[0]}" aria-label="${x[1]}"></button></div>`).join("") + "</div>";
      h += '<div class="yb"><button class="bt s" data-is="bak">Şimdi bak</button>' + (D.yerler.length === 2 && D.son && !D.yer ? '<button class="bt s" data-is="yer" data-yer="ev">Burası ev</button><button class="bt s" data-is="yer" data-yer="koy">Burası köy</button>' : "") + "</div>";
    }
    const imza = h.replace(/\d+ (dk|saat|gün) önce görüldü|şimdi görüldü/g, "");
    if (imza === kap) { const s = e.querySelector(".d small"); if (s && D.son) s.innerHTML = once(D.son.t) + pil(D.son.pil); return harita("arHar"); }
    const yazi = g("arAdr") ? g("arAdr").value : "", eski = g("arHar"), fad = g("arFad") ? g("arFad").value : "", odak = document.activeElement && document.activeElement.id === "arFad";
    const ya = ["arTuk", "arFiy"].map(i => { const x = g(i); return x && x.value !== x.defaultValue ? [i, x.value] : null; }).filter(Boolean), of = document.activeElement && /^ar(Tuk|Fiy)$/.test(document.activeElement.id) ? document.activeElement.id : "";
    kap = imza; e.innerHTML = h; if (yazi && g("arAdr")) g("arAdr").value = yazi;
    if (g("arFad")) { g("arFad").value = fad; if (odak) g("arFad").focus(); }
    ya.forEach(x => { if (g(x[0])) g(x[0]).value = x[1]; }); if (of && g(of)) g(of).focus();
    const yeni = g("arHar"); if (yeni && eski) yeni.parentNode.replaceChild(eski, yeni);   // harita kaybolup yeniden yuklenmesin
    harita("arHar");
  }
  async function iste(b) {
    const r = await fetch("/api/telefon/araba", b ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(b) } : {});
    const j = await r.json(); if (!r.ok) throw new Error(j.error || "Olmadı"); return j;
  }
  async function yukle(b) {
    try { D = await iste(b); mesaj = ""; if (D.adres) { adres = D.adres; } } catch (e) { if (b) mesaj = e.message || "Olmadı"; }
    if (D) { kart(); ciz(); if (window.Konum) Konum.araba(); }
  }
  const alt = m => window.toast ? toast(m) : 0;
  document.addEventListener("click", o => {
    const t = o.target.closest && o.target.closest("#arSayfa [data-yeni],#arSayfa [data-vaz],#arSayfa [data-git],#arSayfa [data-sil]"); if (!t || !D) return;
    const v = t.dataset;
    if (v.yeni) ekle = { lat: D.son.lat, lon: D.son.lon };
    if (v.vaz) ekle = null;
    if (v.git || v.sil) {
      const f = D.favori.find(x => x.id === (v.git || v.sil)); if (!f) return;
      if (v.sil) { if (confirm(f.ad + " silinsin mi?")) yukle({ is: "favsil", id: f.id }); return; }
      if (H.arHar) H.arHar.h.setView([f.lat, f.lon], 16); g("arHar").scrollIntoView({ block: "center", behavior: "smooth" }); return;
    }
    kap = ""; ciz();
    if (v.yeni) g("arHar").scrollIntoView({ block: "start", behavior: "smooth" });
  });
  document.addEventListener("click", o => {   // Samsung baglantisi tek kullanimlik: acildiktan sonra yenisi hazirlansin
    if (o.target.closest && o.target.closest("#arSayfa a[data-tek]")) setTimeout(() => { adres = null; kap = ""; ciz(); }, 1500);
  });
  document.addEventListener("click", o => {
    const t = o.target.closest && o.target.closest("#arSayfa [data-satir]"); if (!t) return;
    navigator.clipboard.writeText(SATIR).then(() => { t.textContent = "Kopyalandı, Console'a yapıştır"; }, () => alt("Kopyalanamadı"));
  });
  document.addEventListener("click", async o => {
    const t = o.target.closest && o.target.closest("#arSayfa [data-is]"); if (!t || isde) return;
    const b = { is: t.dataset.is, id: t.dataset.id, yer: t.dataset.yer, ne: t.dataset.ne };
    if (b.is === "bitir") { b.adres = g("arAdr").value; if (!b.adres.trim()) { mesaj = "Önce adresi yapıştır"; return ciz(); } }
    if (b.is === "favori") { b.ad = g("arFad").value; b.lat = ekle.lat; b.lon = ekle.lon; }
    if (b.is === "favbil") b.on = !t.classList.contains("a");
    if (b.is === "bildirim") b.on = !D.bildirim[b.ne];
    isde = true; t.disabled = true; await yukle(b); isde = false; if (b.is === "bitir" && !mesaj) { adres = null; if (zorla) { const z = zorla; zorla = null; z(); } } if (b.is === "favori") { if (mesaj) { alt(mesaj); mesaj = ""; } else ekle = null; } kap = ""; ciz();
  });
  window.Arabam = { leaflet, veri: () => D && { d: D, yer: D.son ? favAd() || yerAd() : "" }, giris(sonra) { zorla = sonra; kap = ""; }, goster(a) { acik = a; if (!a) zorla = null; if (a) { kap = ""; ciz(); yukle(); yolAl(); } else if (D) setTimeout(kart, 60); } };
  yukle().then(() => { if (g("pg-araba").classList.contains("show")) Arabam.goster(true); });
  setInterval(() => { if (!document.hidden && !isde && (acik || g("pg-ana").classList.contains("show") || g("pg-konum").classList.contains("show"))) { yukle(); if (acik && !yAyar) yolAl(); } }, 60000);
  document.addEventListener("visibilitychange", () => { if (!document.hidden && !isde) yukle(); });
})();
