/* Güzergah kartı (Mert 2026-12-28 fikri): köy görselinde kameraların gördüğü yürüyüşün çizgisi.
   Guzergah(kutu, { tarih: gg => "yazı" }) -> { yenile } */
(function () {
  const W = 2200, H = 1720, KES = [200, 420, 1560, 1000];   // görselden gösterilen parça (x, y, en, boy)
  const f = 2500, cx = 701, cy = 561, ph = 26.6 * Math.PI / 180, th = 19.6 * Math.PI / 180;   // koy3d.js pr() ile aynı kamera
  const c1 = Math.cos(ph), s1 = Math.sin(ph), c2 = Math.cos(-th), s2 = Math.sin(-th), T = [(700 - cx) / f * 36, (800 - cy) / f * 36, 36];
  const pr = (x, y) => { const X = c2 * x - s2 * y, Y = s2 * x + c2 * y, q = -c1 * Y + T[2]; return [(X + T[0]) / q * f + cx + 20, (s1 * Y + T[1]) / q * f + cy + 10]; };
  const st = document.createElement("style"); st.textContent = `
  .gz .gun{display:flex;gap:6px;overflow-x:auto;padding:8px 0;scrollbar-width:none}
  .gz .gun button{flex:none;border:0;border-radius:14px;padding:6px 11px;font:600 12px system-ui,sans-serif;background:rgba(127,160,200,.16);color:inherit;min-height:32px}
  .gz .gun .sec{background:#2f7df0;color:#fff}
  .gz .res{position:relative;border-radius:14px;overflow:hidden;padding-top:${KES[3] / KES[2] * 100}%;background:#2a3142}
  .gz .res img{position:absolute;width:${W / KES[2] * 100}%;left:${-KES[0] / KES[2] * 100}%;top:${-KES[1] / KES[3] * 100}%;max-width:none}
  .gz .res svg{position:absolute;left:0;top:0;width:100%;height:100%}
  .gz .sat{display:flex;align-items:center;gap:8px;width:100%;border:0;background:none;color:inherit;font:500 13px system-ui,sans-serif;text-align:left;padding:9px 6px;border-radius:10px;min-height:40px}
  .gz .sat.sec{background:rgba(47,125,240,.16)} .gz .sat b{font-weight:650;flex:1} .gz .sat span{opacity:.7;font-size:12px}
  .gz .bos{padding:14px 6px;opacity:.75;font-size:13px}`; document.head.appendChild(st);
  const sa = t => new Date(t * 1000).toLocaleTimeString("tr-TR", { hour: "2-digit", minute: "2-digit" });
  const sure = s => s < 60 ? s + " sn" : Math.round(s / 60) + " dk";
  // S: svg, g: gezinti, ox/oy: gorselin sol ust kosesi, n: kalinlik carpani (köy tabletinde ayni cizgi buyuk resmin ustunde). Donen fonksiyon hareketi durdurur.
  const yol = (S, g, ox, oy, n) => {
    const P = g.nokta.map(q => { const p = pr(q[1], q[2]); return [p[0] - ox, p[1] - oy]; }), d = P.map((p, i) => (i ? "L" : "M") + p[0].toFixed(0) + " " + p[1].toFixed(0)).join(""), a = P[0], b = P[P.length - 1];
    const et = (p, t, r, alt) => `<g transform="translate(${p[0]} ${p[1]}) scale(${n})"><circle r="24" fill="${r}" stroke="#fff" stroke-width="8"/><g transform="translate(0 ${alt ? 92 : -66})"><rect x="-104" y="-50" width="208" height="76" rx="22" fill="rgba(16,24,38,.88)"/><text text-anchor="middle" y="8" font-size="62" font-weight="700" fill="#fff" font-family="system-ui,sans-serif">${sa(t)}</text></g></g>`;
    const cz = (r, w, c) => `<path class="${c}" d="${d}" fill="none" style="stroke:${r};stroke-width:${w * n};opacity:1" stroke-linejoin="round" stroke-linecap="round"/>`;
    S.innerHTML = cz("rgba(10,18,32,.55)", 24, "") + cz("#54e0ff", 13, "yol") + et(a, g.t0, "#2fbf71", a[1] > b[1]) + et(b, g.t1, "#f0553a", a[1] <= b[1]) + `<circle class="k" r="${19 * n}" fill="#fff" stroke="#2f7df0" stroke-width="${7 * n}"/>`;
    const y = S.querySelector(".yol"), k = S.querySelector(".k"), boy = y.getTotalLength(); let q = 0;
    if (boy <= 40) { k.remove(); return () => {}; }
    const z = setInterval(() => { if (!S.isConnected || document.hidden || !S.getClientRects().length) return; q = (q + 7) % (boy + 180); const p = y.getPointAtLength(Math.min(q, boy)); k.setAttribute("cx", p.x); k.setAttribute("cy", p.y); }, 50);
    return () => clearInterval(z);
  };
  window.Guzergah = function (kutu, o) {
    kutu.classList.add("gz"); kutu.innerHTML = '<div class="gun"></div><div class="res"><img alt=""><svg viewBox="0 0 ' + KES[2] + " " + KES[3] + '"></svg></div><div class="lis"></div>';
    const [G, R, L] = kutu.children, S = R.lastChild; let D = { gunler: [], gezinti: [] }, gun = "", sec = 0, dur = null;
    function cizgi() {
      const g = D.gezinti[sec]; if (dur) dur(); if (!g) { S.innerHTML = ""; return; }
      dur = Guzergah.yol(S, g, KES[0], KES[1], 1);
    }
    function ciz() {
      G.innerHTML = D.gunler.map(g => `<button class="${g === gun ? "sec" : ""}" data-g="${g}">${o.tarih(g)}</button>`).join("");
      L.innerHTML = D.gezinti.length ? D.gezinti.map((g, i) => `<button class="sat${i === sec ? " sec" : ""}" data-i="${i}"><b>${sa(g.t0)} – ${sa(g.t1)}</b><span>${sure(g.t1 - g.t0)} · ${g.metre} m</span></button>`).join("") : '<div class="bos">Bu gün için kayıtlı yürüyüş yok.</div>';
      cizgi();
    }
    G.onclick = e => { const b = e.target.closest("button"); if (b) { gun = b.dataset.g; sec = 0; yenile(); } };
    L.onclick = e => { const b = e.target.closest("button"); if (b) { sec = +b.dataset.i; ciz(); } };
    async function yenile() {
      const im = R.firstChild, u = "/koy3d/resim?ad=" + (window.koy3dGece && koy3dGece() ? "n" : "d") + ".jpg&v=" + (o.surum || ""); if (im.dataset.u !== u) { im.dataset.u = u; im.src = u; }
      try { const r = await fetch("/api/telefon/guzergah?gun=" + gun, { cache: "no-store" }); if (!r.ok) return; const j = await r.json(), eski = (D.gezinti[sec] || {}).t0; D = j; gun = j.gun; const i = j.gezinti.findIndex(g => g.t0 === eski); sec = i < 0 ? 0 : i; ciz(); } catch (e) { /* sonra yine */ }
    }
    return { yenile, son: () => D.gezinti[0] };
  };
  Guzergah.yol = yol; Guzergah.sa = sa; Guzergah.sure = sure;
})();
