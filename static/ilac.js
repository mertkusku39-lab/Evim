/* İlaç çizelgesi (Mert 2027-01-01 "cocuga ilac icin cizelge, ustte tarih altina sabah aksam tik"): Burgaz ekrani, salon kamerasinin yaninda. Kayit: /api/ilac */
(function () {
  const g = id => document.getElementById(id), P = n => String(n).padStart(2, "0"), GUN = ["Paz", "Pzt", "Sal", "Çar", "Per", "Cum", "Cmt"], AY = ["Oca", "Şub", "Mar", "Nis", "May", "Haz", "Tem", "Ağu", "Eyl", "Eki", "Kas", "Ara"];
  const k = s => String(s).replace(/[&<>"']/g, c => "&#" + c.charCodeAt(0) + ";"), vak = () => [["s", "Sabah"], ["a", "Akşam"]].concat(D.gunluk.map((x, i) => ["g" + i, k(bol(x.ad)[0]), x]).filter(v => v[2].ad));      // g0, g1: gunde bir
  const gunU = (s, n) => { const a = s.split("-"); return new Date(Date.UTC(+a[0], a[1] - 1, +a[2] + n)).toISOString().slice(0, 10); };
  let D = null, kay = 0, isde = false, kapT = 0;
  document.head.insertAdjacentHTML("beforeend", `<style>
#ilcBtn i{display:inline-block;width:9px;height:9px;border-radius:50%;margin-left:7px;box-shadow:inset 0 0 0 1.500px #7f8da3}#ilcBtn i.v{background:#5ff0a8;box-shadow:none}
#ilac{position:fixed;top:0;left:0;right:0;bottom:0;z-index:60;background:rgba(8,10,14,.66);display:none;align-items:center;justify-content:center}#ilac.show{display:flex}
#ilac .w{width:1160px;max-width:96%;box-sizing:border-box;background:#161c28;border:1px solid rgba(95,240,168,.4);border-radius:22px;padding:18px 20px 20px;color:#eef3fa}
#ilac .b{display:flex;flex-wrap:wrap;align-items:center;margin-bottom:16px}#ilac .b b{font-size:24px;font-weight:700}#ilac button{font:inherit;color:#eef3fa;border:0;cursor:pointer}
#ilac .b button{height:44px;min-width:44px;padding:0 16px;border-radius:13px;background:#2a3446;font-size:16px;margin-left:8px}#ilac .b .kl{background:none;padding:0 10px;color:#8cc2ff;font-size:14px}#ilac .b em{flex:1}#ilac .b button:disabled{opacity:.35}
#ilac .t{display:flex}#ilac .l{flex:0 0 132px;min-width:0}#ilac .l span{min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}#ilac .l div{height:66px;height:var(--h);display:flex;align-items:center;font-size:16.500px;font-weight:600;margin-top:10px}#ilac .l small{display:block;font-size:13px;font-weight:500;color:#a9b6ca;margin-top:2px}#ilac .l u{text-decoration:none;color:#ffc45e;font-weight:600}#ilac .l div.h{height:54px;margin:0}
#ilac .g{flex:1;min-width:0;margin-left:5px;text-align:center;border-radius:16px;padding-bottom:0}#ilac .g .h{height:54px;border-radius:14px;padding-top:8px;box-sizing:border-box;white-space:nowrap;font-size:16px;font-weight:700;color:#c6d0df}#ilac .g .h small{display:block;font-size:13px;font-weight:500;color:#8e9bb0;margin-top:2px}
#ilac .g.bu .h{background:#4fa0ff;color:#08121f}#ilac .g.bu .h small{color:#08121f}
#ilac .c{display:block;width:100%;height:66px;height:var(--h);margin-top:10px;border-radius:16px;background:rgba(255,255,255,.05);box-shadow:inset 0 0 0 1px rgba(255,255,255,.13);font-size:14px;padding:0}#ilac .c svg{display:block;margin:0 auto 1px;height:30px;height:var(--t)}#ilac .c.v{background:rgba(58,208,122,.2);box-shadow:inset 0 0 0 1.500px #3ad07a;color:#9ff5c6}#ilac .c.x{background:rgba(255,160,90,.14);box-shadow:inset 0 0 0 1.500px #ff9d5c;color:#ffc59d}#ilac .b .sy{font-size:17px;color:#a9b6ca;margin-right:8px}#ilac .b .sy u{text-decoration:none;color:#5ff0a8;font-weight:700;font-size:22px}#ilac .dz{font-size:17px;color:#ffc45e;font-weight:600;margin-left:12px}#ilac .s button .dz{font-size:15px;margin-left:8px;color:inherit;font-weight:500}#ilac .c:disabled{opacity:.35;cursor:default}#ilac .g.bu .c:not(.v){box-shadow:inset 0 0 0 2px #4fa0ff}
#ilac .w{position:relative}#ilac .m{position:absolute;left:20px;right:20px;bottom:18px;box-shadow:0 0 30px 14px #0b0f17;display:none;align-items:center;margin-top:16px;padding:12px 14px;border-radius:14px;background:#2a3446;font-size:16px}#ilac .m.show{display:flex}#ilac .m span{flex:1}#ilac .m button{height:42px;padding:0 18px;border-radius:12px;background:#3b475c;margin-left:8px}#ilac .m button.e{background:#ff7a6b;color:#1b0b08;font-weight:700}
#ilac .s{display:flex;align-items:center;margin-top:18px;padding-top:16px;border-top:1px solid rgba(255,255,255,.1)}#ilac .s .so{flex:1;font-size:19px;font-weight:700}#ilac .s .so small{display:block;font-size:14px;font-weight:500;color:#a9b6ca;margin-top:3px}
#ilac .s button{height:56px;padding:0 20px;border-radius:15px;font-size:18px;font-weight:700;margin-left:10px;background:#2a3446}#ilac .s button.i0{box-shadow:inset 0 0 0 2px #ffb84d}#ilac .s button.i1{box-shadow:inset 0 0 0 2px #c08bff}#ilac .i0 em{color:#ffb84d}#ilac .i1 em{color:#c08bff}#ilac .s button.n{color:#14100a}#ilac .s button.n.i0{background:#ffb84d}#ilac .s button.n.i1{background:#c08bff}
#ilac .z{display:flex;margin-top:14px;min-height:88px}#ilac .z>div{flex:0 0 12.500%;box-sizing:border-box;padding:0 4px;text-align:center}#ilac .z p{margin:0;border-radius:14px;padding:8px 2px 9px;background:rgba(255,255,255,.05);font-size:14px;color:#c6d0df}#ilac .z em{display:block;font-style:normal;font-weight:700;font-size:14px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;padding:0 4px}#ilac .z svg{display:block;margin:1px auto}#ilac .z .son p{box-shadow:inset 0 0 0 2px #5ff0a8;color:#eef3fa}#ilac .z .yok{flex:1;text-align:left;color:#a9b6ca;font-size:15px}
#ilcN b{font-weight:500;color:#c6d0df;margin-left:10px;font-size:13px}
#ilac .m input{width:165px;flex:none;margin:0 4px 0 0;font-size:20px;color-scheme:dark}#ilac .m small{color:#a9b6ca;margin-left:12px;font-size:15px}#ilac .m button.k{background:#4fa0ff;color:#08121f;font-weight:700}#ilac .z p{cursor:pointer}#ilac .fo{width:100%}#ilac .fo>div{display:flex;margin-bottom:10px}#ilac .fo span{flex:1;font-size:14px;color:#a9b6ca}#ilac label{flex:1;font-size:13px;color:#a9b6ca;margin-right:10px}#ilac input{display:block;width:100%;box-sizing:border-box;margin-top:4px;font:inherit;font-size:18px;padding:9px 12px;border-radius:12px;border:1px solid rgba(255,255,255,.25);background:#0f1521;color:#eef3fa}</style>`);
  document.body.insertAdjacentHTML("beforeend", '<div id="ilac"><div class="w"><div class="b" id="ilB"></div><div class="t" id="ilT"></div><div id="ilS"></div><div class="m" id="ilM"></div></div></div>');
  const TIK = '<svg width="38" height="38" viewBox="0 0 24 24" fill="none" stroke="#5ff0a8" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><path d="M5 12.500l4.500 4.500L19 7.500"/></svg>', BOS = '<svg width="30" height="30" viewBox="0 0 24 24" fill="none" stroke="#7f8da3" stroke-width="1.800"><circle cx="12" cy="12" r="9"/></svg>';
  const NS = 14;      // ekrandaki gun sayisi
  function ilkGun(V) {      // tedavinin ilk gunu: arada 3 gunden uzun bosluk varsa yeni tedavidir
    const G = Object.keys(D.tik).filter(t => !V || V.some(v => D.tik[t][v])).sort().reverse(); let b = D.bugun;
    for (const x of G) { if (x < gunU(b, -4)) break; b = x < b ? x : b; }
    return b;
  }
  const bas = () => { const b = ilkGun(), en = gunU(D.bugun, 2 - NS); return gunU(b > en ? b : en, kay * NS); };      // uzarsa tarih ilerler, bugun hep gorunur
  const say = V => { const b = ilkGun(V); let n = 0; for (const t in D.tik) if (t >= b) V.forEach(v => { if (D.tik[t][v] && D.tik[t][v][0] !== "k") n++; }); return n; }, SA = ["s", "a"];
  const bol = s => { const m = /^(.*?)\s+(\d.*)$/.exec(s); return m ? [m[1], m[2]] : [s, ""]; }, adi = i => k(bol(D.sira[i])[0]);      // "Ad 5 ml" -> ad ve doz
  const TIKX = '<svg width="34" height="34" viewBox="0 0 24 24" fill="none" stroke="#ff9d5c" stroke-width="2.600" stroke-linecap="round"><path d="M7 7l10 10M17 7L7 17"/></svg>';
  function dugme() { const n = g("ilcN"); if (n && D) { const t = D.tik[D.bugun] || {}; n.innerHTML = vak().map(v => `<i${t[v[0]] && t[v[0]][0] !== "k" ? ' class="v"' : ""}></i>`).join("") + (son() ? `<b>${adi(son().i)} ${saat(son().t)}</b>` : ""); } }
  const son = () => D.kayit[D.kayit.length - 1], saat = t => { const x = new Date(t * 1000); return P(x.getHours()) + ":" + P(x.getMinutes()); };
  const gecti = t => { const m = Math.max(0, Math.round((D.simdi - t) / 60)); return m < 1 ? "şimdi" : m < 60 ? m + " dk önce" : m < 2880 ? Math.floor(m / 60) + " sa" + (m % 60 && m < 1440 ? " " + m % 60 + " dk" : "") + " önce" : Math.floor(m / 1440) + " gün önce"; };
  const ne = (t, kisa) => {   // gece 5'e kadar bir onceki gunun gecesi sayilir (Mert: "31'inin gecesi olur")
    const d = new Date(t * 1000), gece = d.getHours() < 5, o = new Date(d); if (gece) o.setDate(o.getDate() - 1);
    const b = d.toDateString() === new Date(D.simdi * 1000).toDateString();
    return (b && !gece ? "" : o.getDate() + " " + AY[o.getMonth()] + " ") + (gece ? "gece " : "") + saat(t);
  };
  function zaman(t, sa) {   // yazilan saatin gecmisteki en yakin ani: son 24 saat, daha eskide eski tikin yakini
    const a = sa.split(":"), d = new Date((D.simdi - t < 86400 ? D.simdi : t + 43200) * 1000), s = d.getTime(); d.setHours(+a[0], +a[1], 0, 0);
    if (d.getTime() > s) d.setDate(d.getDate() - 1); return Math.floor(d.getTime() / 1000);
  }
  function saatSor(yazi, sa, x, sil) {   // x: {t} sirali tik ya da {gun, vakit} cizelge tiki
    const m = g("ilM"); m.innerHTML = `<span>${yazi}<small id="ilSn"></small></span><input id="ilSa" type="time" value="${sa}"><button data-s="h">Vazgeç</button>${sil ? '<button class="e" data-s="e">Sil</button>' : ""}<button class="k" data-sk="1">Saati kaydet</button>`;
    m.className = "m show"; m.saat = x; m.evet = sil; m.dig = null;
    const y = () => { const v = g("ilSa").value; g("ilSn").textContent = x.t && v ? ne(zaman(x.t, v)) : ""; }; g("ilSa").oninput = y; y();
  }
  function sirali() {   // Mert 2027-01-01: iki ilac sirayla, arka arkaya tik, son verilen belli
    const s = son(), K = D.kayit.slice(-8), n = s ? 1 - s.i : -1, KT = TIK.replace('width="38" height="38"', 'width="28" height="28"');
    g("ilS").innerHTML = `<div class="s"><div class="so">${s ? "Son verilen: " + adi(s.i) + `<small>${ne(s.t)} · ${gecti(s.t)}</small>` : "Sırayla verilenler<small>Verince adına dokun</small>"}</div>${s ? '<button data-geri="1" style="font-size:15px;font-weight:500;background:none;color:#8cc2ff;padding:0 6px">Son tiki sil</button>' : ""}${[0, 1].map(i => `<button class="i${i}${i === n ? " n" : ""}" data-ver="${i}">${adi(i)}${bol(D.sira[i])[1] ? `<span class="dz">${k(bol(D.sira[i])[1])}</span>` : ""}</button>`).join("")}</div>
      <div class="z">${K.map(x => {  return `<div class="i${x.i}${x === s ? " son" : ""}"><p data-kt="${x.t}"><em>${adi(x.i)}</em>${KT}${ne(x.t, 1)}</p></div>`; }).join("") || '<div class="yok">Henüz tik yok</div>'}</div>`;
  }
  function ciz() {
    dugme(); if (!D || !g("ilac").classList.contains("show")) return;
    if (g("ilAd")) return;      // adlar yazilirken
    g("ilB").innerHTML = `<b>${k(bol(D.ad || "İlaç")[0])}</b>${bol(D.ad)[1] ? `<span class="dz">her doz ${k(bol(D.ad)[1])}</span>` : ""}<button class="kl" data-ad="1">Adları değiştir</button><em></em><span class="sy">${D.hedef && say(SA) >= D.hedef ? "Tamamlandı · " : ""}<u>${say(SA)}</u>${D.hedef ? " / " + D.hedef : ""} doz</span><button data-kay="-1" aria-label="Önceki günler">‹</button><button data-kay="1" aria-label="Sonraki günler"${kay >= 0 ? " disabled" : ""}>›</button><button data-kapat="1">✕ Kapat</button>`;
    const b0 = bas(); let h = '<div class="l"><div class="h"></div>' + vak().map(v => `<div><span>${v[1]}${v[2] ? `<small><u>${bol(v[2].ad)[1] ? k(bol(v[2].ad)[1]) + "</u> · " : "</u>"}${say([v[0]])}${v[2].hedef ? " / " + v[2].hedef : ""} gün</small>` : ""}</span></div>`).join("") + "</div>";
    for (let i = 0; i < NS; i++) {
      const t = gunU(b0, i), d = new Date(t + "T00:00:00Z"), x = D.tik[t] || {}, bu = t === D.bugun;
      h += `<div class="g${bu ? " bu" : ""}"><div class="h">${d.getUTCDate()} ${AY[d.getUTCMonth()]}<small>${bu ? "Bugün" : GUN[d.getUTCDay()]}</small></div>` + vak().map(v => `<button class="c${x[v[0]] ? x[v[0]][0] === "k" ? " x" : " v" : ""}" data-g="${t}" data-v="${v[0]}"${t > D.bugun ? " disabled" : ""} aria-label="${d.getUTCDate()} ${AY[d.getUTCMonth()]} ${v[1]}">${!x[v[0]] ? BOS : x[v[0]][0] === "k" ? TIKX + "kustu" : TIK + k(x[v[0]] === "-" ? "verildi" : x[v[0]])}</button>`).join("") + "</div>";
    }
    const sh = Math.min(66, Math.floor(330 / vak().length) - 10); g("ilT").style.setProperty("--h", sh + "px"); g("ilT").style.setProperty("--t", (sh < 50 ? 22 : 30) + "px");      // satir artinca incelir, pencere ekrana sigar
    g("ilT").innerHTML = h; sirali();
  }
  async function iste(b) {
    try {
      const r = await fetch("/api/ilac", b ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(b) } : {}), j = await r.json();
      if (!r.ok) throw new Error(j.error); D = j; ciz(); return true;
    } catch (e) { if (b) sor("Kaydedilemedi, bir daha dokun."); return false; }
  }
  function sor(yazi, evet, dug, dig) {
    const m = g("ilM"); m.innerHTML = `<span>${yazi}</span>` + (evet ? `<button data-s="h">Vazgeç</button>${dig ? `<button data-s="d">${dig[0]}</button>` : ""}<button class="e" data-s="e">${dug || "Sil"}</button>` : '<button data-s="h">Tamam</button>');
    m.className = "m show"; m.evet = evet; m.dig = dig && dig[1]; return m;
  }
  const sus = () => { g("ilM").className = "m"; };
  const kapat = () => { g("ilac").classList.remove("show"); g("ilB").innerHTML = ""; sus(); };
  function bekle() { clearTimeout(kapT); kapT = setTimeout(kapat, 180000); }      // acik unutulursa 3 dk sonra kapanir
  g("ilac").addEventListener("click", async o => {
    bekle(); if (o.target === g("ilac")) return kapat();
    const kt = o.target.closest("[data-kt]");
    if (kt && !isde) { const x = D.kayit.find(y => y.t === +kt.dataset.kt); return x && saatSor(adi(x.i), saat(x.t), { t: x.t }, { geri: x.t }); }
    const t = o.target.closest("button"); if (!t || isde) return; const v = t.dataset;
    if (v.sk) {
      const x = g("ilM").saat, sa = g("ilSa").value; if (!/^\d\d:\d\d$/.test(sa)) return;
      sus(); isde = true; await iste(x.t ? { eski: x.t, yeni: zaman(x.t, sa) } : { gun: x.gun, vakit: x.vakit, saat: sa }); isde = false; return;
    }
    if (v.cs) { const a = v.cs.split("|"), w = ((D.tik[a[0]] || {})[a[1]] || "").replace("k", ""); return saatSor("Verildiği saat", w === "-" ? "" : w, { gun: a[0], vakit: a[1] }); }
    if (v.kapat) return kapat();
    if (v.s) { const e = v.s === "d" ? g("ilM").dig : g("ilM").evet; sus(); if (v.s !== "h" && e) { isde = true; await iste(e); isde = false; } return; }
    if (v.kay) { kay += +v.kay; sus(); return ciz(); }
    if (v.ad) {
      const G = [0, 1, 2, 3].map(i => D.gunluk[i] || { ad: "", hedef: null }), al = (b, id, y, n) => `<label>${b}<input id="${id}" maxlength="30" autocomplete="off"${n ? ' inputmode="numeric" class="n"' : ""} value="${k(y == null ? "" : y)}"></label>`;
      g("ilB").innerHTML = `<div class="fo"><div>${al("Sabah ve akşam", "ilAd", D.ad)}${al("Kaç doz", "ilH", D.hedef, 1)}${al("Sırayla 1", "ilA0", D.sira[0])}${al("Sırayla 2", "ilA1", D.sira[1])}</div>${[0, 2].map(s => `<div>${G.slice(s, s + 2).map((x, i) => al("Günde bir", "ilG" + (s + i), x.ad) + al("Kaç gün", "ilGH" + (s + i), x.hedef, 1)).join("")}</div>`).join("")}<div style="align-items:center"><span>Adın yanına dozu yaz, örneğin 2 ml. Günde bir ilaç bitince adını sil, satırı kalkar.</span><button data-adk="1">Kaydet</button><button data-vz="1">Vazgeç</button></div></div>`; g("ilT").innerHTML = g("ilS").innerHTML = ""; return;
    }
    if (v.vz) { g("ilB").innerHTML = ""; return ciz(); }
    if (v.adk) { isde = true; if (await iste({ ad: g("ilAd").value, sira: [g("ilA0").value, g("ilA1").value], hedef: g("ilH").value, gunluk: [0, 1, 2, 3].map(i => ({ ad: g("ilG" + i).value, hedef: g("ilGH" + i).value })) })) { g("ilB").innerHTML = ""; ciz(); } isde = false; return; }
    if (v.geri) { const s = son(); return sor(`Son tik silinsin mi? ${adi(s.i)} ${saat(s.t)}`, { geri: s.t }); }
    if (v.ver) {
      const s = son(), b = { ver: +v.ver };
      if (s && s.i === b.ver && D.simdi - s.t < 86400) return sor(`Son verilen de ${adi(s.i)}, ${gecti(s.t)}. Yine de işaretlensin mi?`, b, "Evet, verdim");
      sus(); isde = true; await iste(b); isde = false; return;
    }
    if (v.g) {
      const d = D.tik[v.g] || {}, b = { gun: v.g, vakit: v.v, on: !d[v.v] };
      if (!b.on) {
        const a = v.g.split("-"), ne = `${+a[2]} ${AY[a[1] - 1]} ${v.v[0] === "g" ? k(bol(D.gunluk[+v.v[1]].ad)[0]) : v.v === "s" ? "sabah" : "akşam"}`, c = { gun: v.g, vakit: v.v };
        return d[v.v][0] === "k" ? sor(ne + ": kustu, sayılmıyor.", b, "Sil", ["Yeniden verildi", Object.assign({ on: true }, c)])
          : sor(ne + " dozu", b, "Tiki sil", ["Kustu, sayılmasın", Object.assign({ kustu: true }, c)]).querySelector("span").insertAdjacentHTML("afterend", `<button data-cs="${v.g}|${v.v}">Saati değiştir</button>`);
      }
      sus(); isde = true; await iste(b); isde = false;
    }
  });
  window.Ilac = { ac() { kay = 0; sus(); g("ilac").classList.add("show"); bekle(); ciz(); iste(); } };
  setTimeout(iste, 1500); setInterval(() => { if (!document.hidden && !isde) iste(); }, 60000);
})();
