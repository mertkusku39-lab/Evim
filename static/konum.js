/* Konum (Mert 2027-01-01 "solda yeni menu acalim, telefonu falan gorursek hepsini, Konum diye"): araba + telefon + saat tek haritada. Araba verisi arabam.js'ten. */
(function () {
  const g = id => document.getElementById(id), k = s => String(s == null ? "" : s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
  let D = null, acik = false, sec = null, H = null, kap = "", gizliAc = false, takip = 0;
  const RENK = { araba: "#4fa0ff", telefon: "#3ad07a", saat: "#c08bff", tablet: "#ffb86b", kulaklik: "#ff8fb0", bilgisayar: "#7fd4e8" };
  const IK = { araba: '<path d="M5 12l2-5h10l2 5v5H5zM7 17v2M17 17v2M8 14.500h.01M16 14.500h.01"/>', telefon: '<rect x="7" y="3" width="10" height="18" rx="2.500"/><path d="M11 18h2"/>',
    saat: '<circle cx="12" cy="12" r="5.500"/><path d="M9.500 7l.7-4h3.600l.7 4M9.500 17l.7 4h3.600l.7-4M12 9.800V12l1.500 1"/>', tablet: '<rect x="4" y="3" width="16" height="18" rx="2.500"/><path d="M11 18h2"/>',
    kulaklik: '<path d="M4 14v-2a8 8 0 0 1 16 0v2"/><rect x="3" y="14" width="4" height="6" rx="1.500"/><rect x="17" y="14" width="4" height="6" rx="1.500"/>', bilgisayar: '<rect x="4" y="5" width="16" height="11" rx="1.500"/><path d="M2 19h20"/>' };
  const svg = (t, r, b, ek) => `<svg viewBox="0 0 24 24" width="${b}" height="${b}" fill="none" stroke="${r}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"${ek || ""}>${IK[t] || IK.telefon}</svg>`;
  document.head.insertAdjacentHTML("beforeend", `<style>
#knHar{height:300px;border-radius:18px;overflow:hidden;border:1px solid rgba(255,255,255,.1);background:#17202f;position:relative;z-index:0}
#knHar .leaflet-tile{filter:invert(1) hue-rotate(180deg) brightness(.95) contrast(.88) saturate(.7)}#knHar .leaflet-control-attribution{background:rgba(15,21,33,.75);color:#a9b6ca;font-size:10px}#knHar .leaflet-control-attribution a{color:#a9b6ca}#knHar .leaflet-bar a{background:#1b2436;color:#eef3fa;border-color:rgba(255,255,255,.12)}
.knP{width:38px;height:38px;border-radius:50% 50% 50% 4px;transform:rotate(-45deg);border:2px solid #fff;box-shadow:0 2px 8px rgba(0,0,0,.5);box-sizing:border-box;display:flex;align-items:center;justify-content:center}.knP svg{transform:rotate(45deg)}
#knSayfa .t{font-size:12px;color:#8e9bb0;font-weight:700;letter-spacing:.06em;margin:16px 4px 7px}#knSayfa .p{font-size:13px;line-height:1.45;color:#a9b6ca;margin:8px 4px}#knSayfa .p.u{color:#ffb86b}
#knSayfa .k{background:rgba(255,255,255,.05);border:1px solid rgba(255,255,255,.09);border-radius:16px;padding:2px 14px;margin-top:12px}
#knSayfa .kr{display:flex;align-items:center;width:100%;text-align:left;font:inherit;color:#eef3fa;background:none;border:0;padding:11px 0;cursor:pointer}#knSayfa .ks+.ks{border-top:1px solid rgba(255,255,255,.07)}
#knSayfa .ki{flex:0 0 40px;height:40px;border-radius:12px;display:flex;align-items:center;justify-content:center;margin-right:12px}#knSayfa .kr span{flex:1;min-width:0}#knSayfa .kr b{display:block;font-size:15px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}#knSayfa .kr small{display:block;color:#a9b6ca;font-size:12.500px;margin-top:2px}#knSayfa .kr small i{font-style:normal;font-weight:600;color:#5ff0a8}#knSayfa .kr em{font-style:normal;font-size:12.500px;color:#a9b6ca;margin-left:8px}
#knSayfa .kb2{display:flex;flex-wrap:wrap;margin:0 -4px 6px}#knSayfa .bt{font:inherit;font-size:13px;font-weight:600;border:1px solid rgba(255,255,255,.14);border-radius:11px;padding:8px 12px;margin:0 4px 6px;background:rgba(255,255,255,.08);color:#dfe6f0;text-decoration:none;cursor:pointer}#knSayfa .bt.m{background:#4fa0ff;color:#08121f;border-color:#4fa0ff}#knSayfa .bt:disabled{opacity:.5}
.knY{color:#ffc45e;font-size:24px;line-height:26px;text-align:center;text-shadow:0 0 3px #000}</style>`);
  const once = t => { const d = Math.max(0, Math.round((Date.now() / 1000 - t) / 60)); return d < 1 ? "şimdi" : d < 60 ? d + " dk önce" : d < 1440 ? Math.floor(d / 60) + " saat önce" : Math.floor(d / 1440) + " gün önce"; };
  const A = () => window.Arabam && Arabam.veri();
  function hepsi() {
    const a = A(), L = [];
    if (a && a.d.bagli && a.d.son) L.push({ id: "araba", ad: "Arabam", tur: "araba", son: a.d.son, yer: a.yer });
    if (D) D.cihazlar.filter(c => !c.gizli).forEach(c => L.push(c));
    return L;
  }
  function harita(L, git) {
    const P = L.filter(c => c.son); g("knHar").style.display = P.length ? "" : "none"; if (!P.length || !window.Arabam) return;
    Arabam.leaflet().then(() => {
      if (!acik) return;
      const ilk = !H;
      if (ilk) {
        H = { h: L_().map("knHar", { zoomControl: true }), m: null };
        L_().tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", { maxZoom: 19, attribution: '&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">OpenStreetMap</a>' }).addTo(H.h); H.h.attributionControl.setPrefix(false);
      }
      H.h.invalidateSize();
      if (H.m) H.m.remove(); 
      const s = P.find(c => c.id === sec);
      if (ilk || git) { if (s) H.h.setView([s.son.lat, s.son.lon], 16, { animate: !ilk }); else H.h.fitBounds(P.map(c => [c.son.lat, c.son.lon]), { padding: [46, 46], maxZoom: 15, animate: !ilk }); }
      H.m = L_().layerGroup().addTo(H.h);
      const a = A(); if (a) (a.d.favori || []).forEach(f => L_().marker([f.lat, f.lon], { interactive: false, zIndexOffset: -500, icon: L_().divIcon({ html: "★", className: "knY", iconSize: [26, 26] }) }).addTo(H.m));
      if (s && s.son.hassas) L_().circle([s.son.lat, s.son.lon], { radius: s.son.hassas, color: RENK[s.tur], weight: 1, fillOpacity: .12, interactive: false }).addTo(H.m);
      const cak = {};
      P.forEach(c => {      // ayni yerdekiler ust uste binmesin
        const y = c.son.lat.toFixed(4) + c.son.lon.toFixed(3), n = cak[y] = (cak[y] || 0) + 1;
        L_().marker([c.son.lat, c.son.lon], { zIndexOffset: c.id === sec ? 900 : 0, icon: L_().divIcon({ html: `<div class="knP" style="background:${RENK[c.tur]}">${svg(c.tur, "#fff", 21)}</div>`, className: "", iconSize: [38, 38], iconAnchor: [19 - (n - 1) * 26, 45] }) }).on("click", () => { sec = c.id; ciz(true); }).addTo(H.m);
      });
    }).catch(() => {});
  }
  const L_ = () => window.L;
  function satir(c) {
    const r = RENK[c.tur], alt = c.soruluyor && !c.son ? "yeri soruluyor…" : c.son ? `${c.yer ? "<i>" + k(c.yer) + "</i> · " : ""}${once(c.son.t)}${c.soruluyor ? " · soruluyor…" : ""}` : c.sifreli ? "Şifreli konum açık, okunamıyor" : "Yeri bilinmiyor";
    const y = c.son ? `<a class="bt" target="_blank" rel="noopener" href="https://www.google.com/maps/dir/?api=1&amp;destination=${c.son.lat},${c.son.lon}">Yol tarifi</a>` : "";
    const alti = c.id !== sec ? "" : `<div class="kb2">${c.id === "araba" ? '<button class="bt m" data-ar="gz">Güzergah ›</button><button class="bt m" data-ar="1">Bildirim, yer ekle</button>' + y : (c.tur === "telefon" || c.tur === "saat" ? `<button class="bt m" data-sor="${c.id}"${c.soruluyor ? " disabled" : ""}>Şimdi sor</button>` : "") + y + `<button class="bt" data-giz="${c.id}">Gizle</button>`}</div>`;
    return `<div class="ks"><button class="kr" data-c="${c.id}"><span class="ki" style="flex:0 0 40px;background:${r}26">${svg(c.tur, r, 23)}</span><span><b>${k(c.ad)}</b><small>${alt}</small></span>${c.pil != null ? `<em>%${c.pil}</em>` : ""}</button>${c.id === "araba" && c.id !== sec ? '<div class="kb2"><button class="bt m" data-ar="gz">Güzergah ›</button></div>' : ""}${alti}</div>`;
  }
  function ciz(git) {
    if (!acik || !g("knListe")) return;
    const L = hepsi(), a = A(), G = D ? D.cihazlar.filter(c => c.gizli) : []; let h = "";
    if (D && D.hata) h += `<div class="p u">${k(D.hata)}</div>`;
    if (L.length) h += `<div class="k">${L.map(satir).join("")}</div>`;
    if (D && (!D.bagli || D.kopuk)) h += `<div class="k" style="padding:12px 14px"><div class="p" style="margin:0 0 10px">Telefonunla saatin de burada görünsün diye Samsung hesabına bir kez daha girilir.</div><button class="bt m" style="margin-left:0" data-gir="1">Samsung'a gir</button></div>`;
    if (a && (a.d.favori || []).length) h += '<div class="t">YERLERİM</div><div class="k">' + a.d.favori.map(f => { const b = L.filter(c => c.yer === f.ad).map(c => c.ad); return `<div class="ks"><button class="kr" data-f="${k(f.id)}"><span class="ki" style="flex:0 0 26px;color:#ffc45e;font-size:18px;height:26px">★</span><span><b>${k(f.ad)}</b>${b.length ? `<small><i>${k(b.join(", "))} burada</i></small>` : ""}</span></button></div>`; }).join("") + "</div>";
    if (G.length) h += `<div class="kb2" style="margin-top:12px"><button class="bt" data-gz="1">Gizlenenler (${G.length})</button>${gizliAc ? G.map(c => `<button class="bt" data-goster="${c.id}">+ ${k(c.ad)}</button>`).join("") : ""}</div>`;
    if (D && D.bagli) h += '<div class="p" style="color:#8e9bb0">Telefon ve saate bu sayfa açılınca sorulur, arada pil harcamaz. <button class="bt" style="padding:4px 9px;margin:0 0 0 4px;font-size:12px" data-kes="1">Bağlantıyı kes</button></div>';
    if (h !== kap) { kap = h; g("knListe").innerHTML = h; }
    harita(L, git);
  }
  async function iste(b) {
    try {
      const r = await fetch("/api/telefon/konum", b ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(b) } : {}), j = await r.json();
      if (!r.ok) throw new Error(j.error || "Olmadı");
      const ilk = !D || !D.cihazlar.some(c => c.son); D = j; ciz(ilk && !sec);
      clearTimeout(takip); if (acik && (D.mesgul || D.cihazlar.some(c => c.soruluyor))) takip = setTimeout(() => iste(), 3000);
    } catch (e) { if (b && window.toast) toast(e.message || "Olmadı"); }
  }
  document.addEventListener("click", async o => {
    const t = o.target.closest && o.target.closest("#knSayfa button"); if (!t) return;
    const v = t.dataset;
    if (v.c) { sec = sec === v.c ? null : v.c; ciz(true); }
    else if (v.ar) {   // Mert 2027-01-01 20:02: guzergahi bulamadi, Arabam satirinin altindan dogrudan oraya gidilir
      arGirdi = true; location.hash = "#araba"; let n = 0;
      if (v.ar === "gz") { const z = setInterval(() => { const e = g("arGz"); if (e && e.offsetParent) { e.scrollIntoView({ block: "center" }); if (++n > 3) clearInterval(z); } else if (++n > 20) clearInterval(z); }, 250); }
    }
    else if (v.f) { const f = A().d.favori.find(x => x.id === v.f); if (f && H) { sec = null; ciz(); H.h.setView([f.lat, f.lon], 16); window.scrollTo(0, 0); } }
    else if (v.sor) { t.disabled = true; iste({ is: "sor", id: v.sor }); }
    else if (v.giz) { sec = null; iste({ is: "gizle", id: v.giz, on: true }); }
    else if (v.goster) iste({ is: "gizle", id: v.goster, on: false });
    else if (v.gz) { gizliAc = !gizliAc; ciz(); }
    else if (v.gir) { Arabam.giris(() => { sayfa("konum"); }); arGirdi = true; location.hash = "#araba"; }
    else if (v.kes) { if (typeof sor !== "function" || await sor("Telefon ve saat bağlantısı kesilsin mi?", "Evet, kes")) iste({ is: "cikis" }); }
  });
  window.Konum = { goster(a) { acik = a; clearTimeout(takip); if (a) { kap = ""; setTimeout(() => { ciz(true); iste({ is: "ac" }); }, 40); } }, araba() { if (acik) ciz(); } };
  if (g("pg-konum").classList.contains("show")) Konum.goster(true);
  setInterval(() => { if (acik && !document.hidden) iste(); }, 60000);
  document.addEventListener("visibilitychange", () => { if (!document.hidden && acik) iste({ is: "ac" }); });
})();
