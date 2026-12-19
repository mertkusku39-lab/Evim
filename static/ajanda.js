/* Enerji ajandasi (Mert 2026-12-19): ortak bilesen. Burgaz ekraninda Gecmis faturalar, koy ekraninda Bu yil penceresinde,
   ayrica Kayitlar sayfasinda. ajandaAc(element) cagrilir. Eski tablet tarayicisi icin: inset / min() / yeni emoji yok. */
(function () {
const $ = id => document.getElementById(id);
const fmtK = v => (+v).toLocaleString("tr-TR", { maximumFractionDigits: v < 10 ? 2 : 0 });
const fmtTL = v => (+v).toLocaleString("tr-TR", { minimumFractionDigits: 2, maximumFractionDigits: 2 }) + " ₺";
const num = (v, dg) => (+v).toLocaleString("tr-TR", { minimumFractionDigits: dg, maximumFractionDigits: dg });
const pad2 = n => (n < 10 ? "0" : "") + n;
// Enerji ajandasi (Mert 2026-12-19): takvimde gune dokun -> koy + Burgaz ev o gun kac kWh / kac TL + tum gunun akim grafigi
const AJ_RENK = { koy: "#f3b35b", ev: "#6cc8ff" };
let ajAy = null, ajGun = null, ajVeri = null;
let ajKok = null;
let ajSadece = null;
function ajKs() { return ajSadece ? [ajSadece] : ["koy", "ev"]; }
function ajandaAc(kok, sadece) { ajKok = kok; ajSadece = sadece || null; const t = new Date(); ajAy = t.getFullYear() + "-" + pad2(t.getMonth() + 1); ajGun = null; ajVeri = null; ajYukle(); }
function ajKay(n) {
  let y = +ajAy.slice(0, 4), m = +ajAy.slice(5) + n;
  if (m < 1) { m = 12; y--; } if (m > 12) { m = 1; y++; }
  ajAy = y + "-" + pad2(m); ajGun = null; ajYukle();
}
async function ajYukle() {
  ajKok.innerHTML = '<div class="ajay">Yükleniyor…</div>';
  try { ajVeri = await (await fetch("/api/enerji-ajanda?ay=" + ajAy, { cache: "no-store" })).json(); } catch (e) { ajKok.innerHTML = '<div class="ajay">Yüklenemedi.</div>'; return; }
  if (!ajGun) ajGun = ajVeri.bugun.slice(0, 7) === ajAy ? ajVeri.bugun : null;
  ajCiz();
}
function ajGunTop(k) {
  const a = ajVeri.analizor || {}, s = { kwh: 0, tl: 0, var: false };
  ajKs().forEach(x => { const g = a[x] && a[x].gunler[k]; if (g) { s.kwh += g.kwh; s.tl += g.tl; s.var = true; } });
  return s;
}
function ajCiz() {
  const y = +ajAy.slice(0, 4), m = +ajAy.slice(5), son = new Date(y, m, 0).getDate(), bas = (new Date(y, m - 1, 1).getDay() + 6) % 7;
  const ayAd = new Date(y, m - 1, 15).toLocaleDateString("tr-TR", { month: "long", year: "numeric" });
  let mx = 0; for (let g = 1; g <= son; g++) mx = Math.max(mx, ajGunTop(ajAy + "-" + pad2(g)).tl);
  let h = ["Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz"].map(x => `<div class="wd">${x}</div>`).join("");
  for (let i = 0; i < bas; i++) h += "<div></div>";
  for (let g = 1; g <= son; g++) {
    const k = ajAy + "-" + pad2(g), s = ajGunTop(k);
    const cls = "ajd" + (s.var ? " var" : "") + (k === ajVeri.bugun ? " bug" : "") + (k === ajGun ? " sec" : "");
    const o = s.var && mx ? (.08 + .4 * s.tl / mx).toFixed(2) : "";
    h += `<div class="${cls}" ${s.var ? `onclick="ajSec('${k}')" style="--o:${o}"` : ""}>${g}${s.var ? `<small>${Math.round(s.tl)} ₺</small>` : ""}</div>`;
  }
  const ileriYok = ajAy >= ajVeri.bugun.slice(0, 7), geriYok = ajVeri.ilk && ajAy <= ajVeri.ilk.slice(0, 7);
  const a = ajVeri.analizor || {};
  const ayT = ajKs().filter(x => a[x]).map(x => `<span style="color:${AJ_RENK[x]}">●</span> ${a[x].ad}: <b>${fmtK(a[x].kwh)} kWh · ${fmtTL(a[x].tl)}</b>`).join("<br>");
  ajKok.innerHTML = `<div class="ajw"><div class="ajcal">
      <div class="ajnav"><button onclick="ajKay(-1)" ${geriYok ? "disabled" : ""}>‹</button><b>${ayAd.charAt(0).toLocaleUpperCase("tr-TR") + ayAd.slice(1)}</b><button onclick="ajKay(1)" ${ileriYok ? "disabled" : ""}>›</button></div>
      <div class="ajgr">${h}</div>
      <div class="ajay">${ayT ? "Bu ay toplam:<br>" + ayT : "Bu ay için kayıt yok."}</div></div>
    <div class="ajdet" id="ajDet"></div></div>`;
  ajDetCiz();
}
function ajSec(k) { ajGun = k; ajCiz(); }
function ajDetCiz() {
  const el = $("ajDet"); if (!el) return;
  if (!ajGun) { el.innerHTML = '<div class="ajay">Takvimden bir güne dokun: o gün ' + (ajSadece === "koy" ? "köyde" : ajSadece === "ev" ? "Burgaz evde" : "köyde ve Burgaz evde") + ' kaç kWh, kaç ₺ harcandığı ve günün grafiği burada çıkar.</div>'; return; }
  const a = ajVeri.analizor || {}, s = ajGunTop(ajGun);
  const ad = new Date(ajGun + "T12:00:00").toLocaleDateString("tr-TR", { day: "numeric", month: "long", weekday: "long" });
  const kart = x => { const g = a[x] && a[x].gunler[ajGun]; return a[x] ? `<div class="ajc"><span><i style="background:${AJ_RENK[x]}"></i>${a[x].ad}</span><b>${g ? fmtK(g.kwh) : "–"} <small>kWh</small></b><em>${g ? fmtTL(g.tl) : "kayıt yok"}</em></div>` : ""; };
  el.innerHTML = `<div class="ajt">${ad}${ajGun === ajVeri.bugun ? " · bugün (devam ediyor)" : ""}</div>
    <div class="ajk">${ajKs().map(kart).join("")}</div>
    ${ajSadece ? "" : `<div class="ajk" style="margin-top:10px"><div class="ajc top"><span>İkisi toplam</span><b>${fmtK(s.kwh)} <small>kWh</small></b><em>${fmtTL(s.tl)}</em></div></div>`}
    <div class="ajch" id="ajCh"><div class="bos">Grafik yükleniyor…</div></div>`;
  ajGrafik(ajGun);
}
async function ajGrafik(gun) {
  let j; try { j = await (await fetch("/api/enerji-gun?gun=" + gun, { cache: "no-store" })).json(); } catch (e) { return; }
  if (gun !== ajGun || !$("ajCh")) return;
  const sr = j.seri || {}, ks = ajKs().filter(x => sr[x] && sr[x].length);
  if (!ks.length) { $("ajCh").innerHTML = '<div class="bos">Bu gün için gün boyu grafik yok. (Gün boyu kayıt 19 Aralık 2026\'da başladı.)</div>'; return; }
  let mx = 0; ks.forEach(x => sr[x].forEach(p => { mx = Math.max(mx, p[1]); }));
  const step = mx > 40 ? 10 : mx > 16 ? 5 : mx > 6 ? 2 : 1, top = Math.max(step, Math.ceil(mx / step) * step);
  const W = 480, H = 170, X = dk => dk / 1440 * W, Y = v => H - 4 - v / top * (H - 10);
  let g = "";
  for (let hh = 3; hh < 24; hh += 3) g += `<line x1="${X(hh * 60)}" y1="0" x2="${X(hh * 60)}" y2="${H}" stroke="rgba(255,255,255,.07)" vector-effect="non-scaling-stroke"/>`;
  let yl = "";
  for (let v = 0; v <= top; v += step) { g += `<line x1="0" y1="${Y(v).toFixed(1)}" x2="${W}" y2="${Y(v).toFixed(1)}" stroke="rgba(255,255,255,.07)" vector-effect="non-scaling-stroke"/>`; yl += `<span class="yl" style="top:${(10 + 14 + Y(v) - 6).toFixed(0)}px">${v}</span>`; }
  const yol = (pts) => { let d = "", son = null; pts.forEach(p => { d += (son !== null && p[0] - son <= 15 ? "L" : "M") + X(p[0]).toFixed(1) + " " + Y(p[1]).toFixed(1) + " "; son = p[0]; }); return d; };
  const cizgi = ks.map(x => `<path d="${yol(sr[x])}" fill="none" stroke="${AJ_RENK[x]}" stroke-width="2" stroke-linejoin="round" vector-effect="non-scaling-stroke"/>`).join("");
  const lg = ks.map(x => `<span><i style="background:${AJ_RENK[x]}"></i>${(ajVeri.analizor[x] || {}).ad || x} · en çok ${num(Math.max(...sr[x].map(p => p[1])), 1)} A</span>`).join("");
  $("ajCh").innerHTML = `<div class="lg">${lg}</div>${yl}<svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="none">${g}${cizgi}</svg>
    <div class="xl"><span>00</span><span>03</span><span>06</span><span>09</span><span>12</span><span>15</span><span>18</span><span>21</span><span>24</span></div>
    <div class="ajay" style="margin-top:2px">Akım (A), 5 dakikalık ortalama</div>`;
}
window.ajandaAc = ajandaAc; window.ajKay = ajKay; window.ajSec = ajSec;
})();
