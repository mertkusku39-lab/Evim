/* Köy ışıkları menüsü (Mert 2026-12-26: "ev görseliyle birleştirelim, görsel üstte, tuşlar altta ve küçük; annemde de bende de aynı").
   Annemlerin uygulaması (anne.html) ve Mert'in telefon sayfası (telefon.html) aynı kodu kullanır. Görseli static/koy3d.js çizer.
   EvGorsel(kutu, { acik, toast, sor, say, kapiOldu }) -> { yenile, kapi }
   o.renk: renkli ampulün renk ve parlaklık kutusu da çıkar (Mert 2026-12-27; sadece onun telefon sayfasında).
   Su borusu hattı ikisinde de çizilir (Mert 2026-12-29; önce sadece onundaydı).
   Sulama, kuyu, depo ve hidrofor sadece gösterilir. Kapı tuşu yok (Mert 2026-12-26), kapılar görselde dokununca sorup açılır. */
(function () {
  // Mert 2026-12-26: köy ekranındaki yol ve sokak lambaları burada da var; gece resminde lambalar yanık. Ölçüler ev görselinin enine (G) göre:
  // yol resmi G*1.5727 eninde, soldan -G*.2545, üstten G*.0682. Çerçeve: solda G*.066, sağda G*.004 pay, boy G*.955.
  const CSS = `.evg .cer{overflow:hidden;box-shadow:0 10px 30px rgba(0,0,0,.35)}
  .evg .sahne{position:relative;overflow:hidden;background:#e0dbd8}.evg .sahne.gece{background:#2a3344}.evg .sahne::before{content:"";display:block;padding-top:89.25%}
  .evg .sahne>.k3{position:absolute;left:6.17%;top:0;width:93.46%}.evg .sahne>.yol{position:absolute;left:-17.62%;top:7.15%;width:146.98%;max-width:none;height:auto;pointer-events:none;opacity:0;transition:opacity .5s}.evg .sahne>.yol.var{opacity:1}
  /* Mert 2026-12-26: fotografa dokununca hicbir sey olmasin, sadece alttaki tuslar */
  .evg .sahne{isolation:isolate;pointer-events:none}.evg .sahne *{pointer-events:none!important}.evg .not:empty{display:none}.evg .not:empty+.dur{margin-top:10px}.evg .sahne>.zem{position:absolute;left:6.17%;top:0;width:93.46%;padding-top:73.07%;display:none;mix-blend-mode:multiply;pointer-events:none;background:rgb(23,32,49);-webkit-mask-size:100% 100%;mask-size:100% 100%}.evg .sahne.gece>.zem{background:rgb(121,135,154)}
  .evg .sahne.koyu{background:#141b29}.evg .sahne.koyu>.zem{display:block}.evg .sahne.koyu>.ok{stroke:#e6edf7}
  .evg .sahne>.ok{position:absolute;left:0;top:0;width:100%;height:100%;pointer-events:none;fill:none;stroke:#3a4557;stroke-width:2.6}.evg .sahne>.ok circle{fill:#fff}.evg .sahne.gece>.ok{stroke:#e6edf7}
  .evg .sahne>.ev{position:absolute;right:2.6%;top:2.6%;font-size:12px;line-height:1;white-space:nowrap;padding:6px 7px;border-radius:9px;background:#161f30;color:#f3f6fb;pointer-events:none}.evg .sahne>.ev b{color:#ffcb57}.evg .sahne>.bah{top:16.4%;font-size:7.5px;line-height:1.4;padding:2.5px 5px}.evg .sahne>.bah b{color:#5ff0a8}.evg .sahne>.gen{right:auto;left:2.2%;top:2.6%;font-size:10px;line-height:1.4;padding:3px 7px}.evg .sahne>.gen b{color:#7fd3ff;font-size:1.25em}
  /* ev içi hareket sensörü: derecenin solunda minik yürüyen adam (Mert 2027-01-01) */
  .evg .sahne>.ev .yuru{position:absolute;right:100%;top:50%;width:20px;height:20px;margin:-10px 5px 0 0;border-radius:50%;background:#161f30;color:#7d8791}.evg .sahne>.ev .yuru svg{display:block;width:14px;height:14px;margin:3px}
  .evg .sahne>.ev .yuru.var{background:#2ed573;color:#06240f;animation:evgYuru 1.6s ease-in-out infinite}@keyframes evgYuru{50%{box-shadow:0 0 0 4px rgba(46,213,115,.3)}}
  .evg .k3 .k3e{font-size:7.5px;padding:2px 4px;border-radius:4px}
  .evg .k3u div{font-size:6.5px;padding:2px 3px;border-radius:4px}.evg .k3u small{margin-top:1.5px}
  .evg .not{font-size:12px;color:#8e99a8;text-align:center;margin:8px 0}
  .evg .dur{display:flex;flex-wrap:wrap;gap:5px;margin:0 0 8px}.evg .dur span{display:flex;align-items:center;gap:5px;font-size:11.5px;padding:4px 7px;border-radius:9px;background:rgba(255,255,255,.06);color:#c9d1dc}
  .evg .dur i{width:8px;height:8px;border-radius:50%;background:#7d8791}
  .evg .tus{display:grid;grid-template-columns:repeat(3,1fr);gap:6px}
  .evg .tus button{position:relative;min-height:46px;min-width:0;font:inherit;font-size:12.5px;line-height:1.2;font-weight:600;text-align:left;border:1px solid rgba(255,255,255,.12);border-radius:11px;padding:7px 8px 7px 20px;background:rgba(255,255,255,.06);color:#dfe6f0;cursor:pointer;overflow-wrap:anywhere}
  .evg .tus button::before{content:"";position:absolute;left:8px;top:50%;width:7px;height:7px;margin-top:-3.5px;border-radius:50%;background:#5d6777}
  .evg .tus button.on{background:rgba(255,210,90,.18);border-color:rgba(255,210,90,.55);color:#ffe08a}.evg .tus button.on::before{background:#ffd75a;box-shadow:0 0 8px #ffd75a}
  .evg .tus button.yok{opacity:.45}
  .evg .rgk{margin-top:7px;padding:7px 10px;border:1px solid rgba(255,255,255,.12);border-radius:11px;background:rgba(255,255,255,.05);font-size:12px;color:#dfe6f0}.evg .rgk.yok>div{opacity:.4;pointer-events:none}.evg .rgk p{display:flex;justify-content:space-between;margin:0 0 6px;font-weight:600}.evg .rgk p span{font-weight:400;color:#9aa6b8}
  .evg .rgk .rs{display:grid;grid-template-columns:repeat(5,1fr);gap:5px 6px}.evg .rgk .rs button{height:23px;min-width:0;padding:0;border:2px solid transparent;border-radius:7px;cursor:pointer}.evg .rgk .rs button.sec{border-color:#fff;box-shadow:0 0 0 2px rgba(255,255,255,.25)}
  .evg .rgk label{display:flex;align-items:center;gap:8px;margin-top:5px}.evg .rgk input{flex:1;min-width:0;height:20px;margin:0;accent-color:#ffd75a}.evg .rgk label b{width:34px;text-align:right}
  .evg .kapat{width:100%;margin-top:8px;font:inherit;font-size:13.5px;font-weight:700;border:1px solid rgba(255,110,110,.4);border-radius:11px;padding:10px;background:rgba(255,90,90,.12);color:#ffb3b3;cursor:pointer}.evg .kapat:disabled{opacity:.6}
  @media (min-width:700px) and (min-height:521px){.evg .tus{gap:9px}.evg .tus button{min-height:58px;font-size:15px;padding-left:24px}.evg .dur span{font-size:14px;padding:6px 11px}.evg .sahne>.ev{font-size:16px;padding:9px 12px}.evg .sahne>.bah,.evg .sahne>.gen{font-size:13px;padding:5px 12px}.evg .kapat{font-size:15.5px;padding:14px}}
  @media (max-width:699px),(max-height:520px){.evg .sahne.gece{filter:brightness(1.25)}}`;
  // Görselde yeri olan lambaların kısa adı; diğerleri cihaz adı + tuş adıyla yazılır
  const LAMBA = { yol: "Yol ışıkları", agac: "Ağaç lambası", bahce: "Bahçe ışıkları", projektor: "Projektör", pveranda: "Veranda projektörü", vsacak: "Veranda saçak altı",
    pkumes1: "Kümes projektörü 1", pkumes2: "Kümes projektörü 2", psacak: "Kümes saçak altı", aplik: "Dış aplik" };
  const GRUP = { spot: "Ev içi spot ışıklar", kanarya: "Kanaryalar ampulü" };   // cihazın bütün tuşları birlikte
  const AD = { cim1: "Çim 1 sulama", cim2: "Çim 2 sulama", cit: "Çit boyu sulama", sebze: "Sebze sulama", musluk: "Ev musluğu" };
  const acikMi = v => v === true ? "açık" : v === false ? "kapalı" : "çevrim dışı";
  const esc = t => String(t).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const post = async (u, b) => { const j = await (await fetch(u, { method: "POST", headers: { "Content-Type": "application/json" }, body: b ? JSON.stringify(b) : "{}" })).json(); if (j.error) throw new Error(j.error); return j; };

  window.EvGorsel = function (kutu, o) {
    if (!document.getElementById("evgCss")) { const s = document.createElement("style"); s.id = "evgCss"; s.textContent = CSS; document.head.appendChild(s); }
    kutu.classList.add("evg");
    kutu.innerHTML = `<div class="cer"></div><div class="not">Yükleniyor…</div><div class="dur"></div><div class="tus"></div><div class="rgb"></div><button class="kapat" style="display:none">Köydeki tüm ışıkları kapat</button>`;
    const cer = kutu.children[0], not = kutu.children[1], dur = kutu.children[2], tus = kutu.children[3], rgb = kutu.children[4], kapat = kutu.children[5];
    if (o.ust) { o.ust.classList.add("evg"); o.ust.append(cer, not); }   // Mert 2026-12-29: onun telefonunda görsel Köy menüsünün başında, tuşlar ayrı sayfada
    // Mert 2026-12-26: görselin zemini köy ekranındaki gibi koyu. Maske gelmeden açılmaz, yoksa ev de kararır.
    const zemin = (s, v, n) => {
      const u = "/koy3d/resim?ad=maske.png&v=" + v, i = new Image();
      i.onload = () => { const z = s.querySelector(".zem").style; z.webkitMaskImage = z.maskImage = `url("${u}")`; s.classList.add("koyu"); };
      i.onerror = () => { if (n < 5) setTimeout(() => zemin(s, v, n + 1), 60000); }; i.src = u;
    };
    let gor = null, sahne = null, surum = "", D = null, L = [], bekle = 0, sonHtml = "";

    // tek liste: önce görseldeki lambalar (kısa adla), sonra kalan tuşlar
    function tuslar() {
      const kim = (D && D.kim) || {}, sira = Object.keys(LAMBA), out = [];
      L.forEach(d => d.tuslar.forEach(t => {
        const k = sira.find(k => kim[k] && kim[k].id === d.id && kim[k].code === t.code), g = Object.keys(GRUP).find(k => kim[k] && !kim[k].code && kim[k].id === d.id);
        out.push({ d, t, k, g, ad: k ? LAMBA[k] : t.tam ? t.ad : g && d.tuslar.length < 2 ? GRUP[g] : g === "spot" ? "Ev içi spot ışıklar " + (d.tuslar.indexOf(t) + 1) : d.tuslar.length > 1 ? d.ad.trim() + " · " + t.ad : d.ad.trim(), s: k ? sira.indexOf(k) : 99 });
      }));
      return out.sort((a, b) => a.s - b.s);
    }
    const sinyal = () => [["Kuyu", D.kuyu, "çalışıyor", "duruyor", "#2ed573", "#f0392b"], ["Depo", D.depo, "dolu", "dolu değil", "#2ed573", "#f0392b"],
      ["Hidrofor", D.calisiyor || D.hazir, D.calisiyor ? "çalışıyor" : "hazır", "kapalı", D.calisiyor ? "#2ed573" : "#ffa726", "#7d8791"]];
    function ciz() {
      const T = tuslar(), acik = T.filter(x => x.t.on && x.d.online !== false).length;
      if (o.say) o.say(acik, T.length);
      if (D && o.kapiDurum) o.kapiDurum((D.arac && D.arac.kapi) || null);
      if (!o.acik()) return;
      if (D && gor) {
        const gece = koy3dGece(), y = sahne.lastChild, u = `/koy3d/resim?ad=${gece ? "n" : "d"}_cadde.webp&v=${surum}`;
        gor.ciz(Object.assign({ gece }, D)); sahne.classList.toggle("gece", gece);
        const v = typeof D.ev_ici === "number", e = sahne.querySelector(".ev");   // Mert 2026-12-26: ev içi derecesi okla görselin üstünde
        e.style.display = sahne.querySelector(".o1").style.display = v ? "" : "none"; if (v) {
          const yz = `Ev içi <b>${D.ev_ici.toFixed(1).replace(".", ",")}°</b>` + (o.hareket && typeof D.ic_har === "boolean" ? `<span class="yuru${D.ic_har ? " var" : ""}" role="img" aria-label="${D.ic_har ? "Evde hareket var" : "Evde hareket yok"}"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"><circle cx="13.5" cy="3.6" r="2.1" fill="currentColor" stroke="none"/><path d="M12.5 8.2l-1.6 6.3 3.6 3 1 5M10.9 14.5L9.6 18.4 6.6 22M12.5 8.2L8.3 10l-1.2 3.6M12.5 8.2l2.3 3.3 3.4 1.3"/></svg></span>` : "");
          if (e.dataset.h !== yz) e.innerHTML = e.dataset.h = yz;
        }
        // bahçe sigortası: anlık amper ve bugünkü tutar (Mert 2026-12-26)
        const B = D.bahce, be = sahne.querySelector(".bah"), say = (x, n) => x.toLocaleString("tr-TR", { minimumFractionDigits: n, maximumFractionDigits: n });
        be.style.display = sahne.querySelector(".o2").style.display = B ? "" : "none";
        if (B) be.innerHTML = `Bahçe sigortası<br><b>${B.a == null ? "çevrim dışı" : say(B.a, 2) + " A"}</b>` + (B.tl == null ? "" : ` · bugün <b>${say(B.tl, 2)} ₺</b>`);
        // köyün genel anlık akımı solda (Mert 2026-12-26)
        const K = D.koy, ge = sahne.querySelector(".gen");
        ge.style.display = sahne.querySelector(".o3").style.display = K ? "" : "none";
        if (K) ge.innerHTML = `Köy genel<br><b>${K.a == null ? "çevrim dışı" : say(K.a, 1) + " A"}</b>`;
        if (y.dataset.u !== u) { y.dataset.u = u; y.className = "yol"; y.src = u; }
      }
      dur.innerHTML = D ? sinyal().map(([ad, v, a, b, r1, r2]) => `<span><i style="background:${v === true ? r1 : v === false ? r2 : "#7d8791"}"></i>${ad}: ${v === true ? a : v === false ? b : "bilinmiyor"}</span>`).join("") : "";
      const h = T.map((x, i) => { const y = x.d.online === false, on = x.t.on && !y; return `<button class="${y ? "yok" : on ? "on" : ""}" data-i="${i}" aria-pressed="${!!on}" title="${y ? "Çevrim dışı" : on ? "Açık" : "Kapalı"}">${esc(x.ad)}</button>`; }).join("");
      if (h !== sonHtml) tus.innerHTML = sonHtml = h;
      kapat.style.display = T.length ? "" : "none";
      if (o.renk) renkCiz();
    }
    // Renkli ampul: 9 renk + beyaz, altında parlaklık
    const RENK = [[0, "Kırmızı"], [25, "Turuncu"], [50, "Sarı"], [120, "Yeşil"], [175, "Turkuaz"], [205, "Açık mavi"], [235, "Mavi"], [275, "Mor"], [320, "Pembe"]];
    let sonRgb = "", kayiyor = false;
    function renkCiz() {
      if (kayiyor) return;
      const h = L.filter(d => d.renk).map(d => {
        const r = d.renk, y = d.online === false, on = d.tuslar.some(t => t.on) && !y;
        const renkler = RENK.map(([a, ad]) => `<button data-h="${a}" aria-label="${ad}" class="${on && r.renkli && Math.abs(r.h - a) < 8 ? "sec" : ""}" style="background:hsl(${a} 90% 56%)"></button>`).join("");
        return `<div class="rgk${y ? " yok" : ""}" data-id="${esc(d.id)}"><p>${esc(d.ad.trim())} rengi<span>${y ? "Çevrim dışı" : on ? "Açık" : "Kapalı"}</span></p>
          <div class="rs">${renkler}<button data-h="b" aria-label="Beyaz" class="${on && !r.renkli ? "sec" : ""}" style="background:#fff6e2"></button></div>
          <div><label>Parlaklık<input type="range" min="1" max="100" value="${r.p}"><b>%${r.p}</b></label></div></div>`;
      }).join("");
      if (h !== sonRgb) rgb.innerHTML = sonRgb = h;
    }
    async function renkBas(el, g) {
      const d = L.find(x => x.id === el.closest(".rgk").dataset.id); if (!d) return;
      const eski = JSON.stringify([d.renk, d.tuslar]);
      bekle = Date.now() + 4500; d.tuslar[0].on = true;
      if (g.p) d.renk.p = g.p; else { d.renk.renkli = !g.beyaz; if (!g.beyaz) d.renk.h = g.h; }
      ciz();
      try { await post("/api/telefon/ampul-renk", Object.assign({ id: d.id }, g)); }
      catch (e) { [d.renk, d.tuslar] = JSON.parse(eski); sonRgb = ""; ciz(); o.toast("Olmadı: " + e.message); }
      setTimeout(yenile, 4600);
    }
    rgb.addEventListener("click", e => { const b = e.target.closest("button"); if (b) renkBas(b, b.dataset.h === "b" ? { beyaz: true } : { h: +b.dataset.h }); });
    rgb.addEventListener("input", e => { kayiyor = true; e.target.nextElementSibling.textContent = "%" + e.target.value; });
    rgb.addEventListener("change", e => { kayiyor = false; renkBas(e.target, { p: +e.target.value }); });
    async function yenile() {
      if (document.hidden || Date.now() < bekle) return;
      const al = async u => { const r = await fetch(u, { cache: "no-store" }); if (!r.ok) throw 0; return r.json(); };
      const [a, b] = await Promise.all([al("/api/anne/isiklar").catch(() => null), o.acik() ? al("/api/anne/koy3d").catch(() => null) : null]);
      if (Date.now() < bekle) return;
      if (a) L = a.isiklar || [];
      if (b) {
        D = b;
        if (b.v && surum !== b.v) {
          cer.innerHTML = '<div class="sahne"><div></div><div class="zem"></div><svg class="ok" viewBox="0 0 1060 946"><g class="o1" style="display:none"><path d="M960 60V128H458"/><circle cx="456" cy="128" r="6"/></g><g class="o2" style="display:none"><path d="M860 190H524V216"/><circle cx="524" cy="218" r="6"/></g><g class="o3" style="display:none"><path d="M74 80V163H254"/><circle cx="256" cy="163" r="6"/></g></svg><span class="ev" style="display:none"></span><span class="ev bah" style="display:none"></span><span class="ev gen" style="display:none"></span><img class="yol" alt=""></div>'; sahne = cer.firstChild; surum = b.v;
          sahne.lastChild.onload = e => e.target.classList.add("var");
          sahne.lastChild.onerror = e => { const y = e.target; setTimeout(() => { y.dataset.u = ""; }, 60000); };
          zemin(sahne, b.v, 0);
          gor = Koy3D(sahne.firstChild, b.v, { boru: true, kisi: true, aracAd: { gri: "Mert", beyaz: "Baba" }, lamba: lamba, kapi: () => kapi("garaj"), yaya: () => kapi("tekli"),
          su: ad => o.toast(AD[ad] + ": " + acikMi(D.su[ad])),
          bilgi: ne => { const m = sinyal()[{ kuyu: 0, depo: 1, hidrofor: 2 }[ne]]; o.toast(m[0] + ": " + (m[1] === true ? m[2] : m[1] === false ? m[3] : "bilinmiyor")); },
          evre: () => {} }); }
        not.textContent = b.v ? "" : "Görsel henüz yüklenmedi.";
      } else if (o.acik() && !gor) not.textContent = "Görsel alınamadı, tekrar deneniyor…";
      ciz();
    }
    async function bas(X, v) {   // X: birlikte açılıp kapanacak tuşlar
      if (X[0].d.online === false) return o.toast(X[0].ad + ": çevrim dışı");
      for (const x of X) {
        const eski = x.t.on; if (eski === v) continue;
        const koy = v => { x.t.on = v; if (x.k && D) D.lamba[x.k] = v; if (x.g && D) D.lamba[x.g] = x.d.tuslar.some(t => t.on);
          if (D) for (const k in D.cok || {}) D.lamba[k] = L.some(d => d.tuslar.some(t => t.on && D.cok[k].some(c => c[0] === d.id && c[1] === t.code)));   // müştemilat camları
          ciz(); };
        bekle = Date.now() + 4500; koy(v);
        try { await post("/api/anne/isiklar", { id: x.d.id, code: x.t.code, on: v }); } catch (e) { koy(eski); o.toast("Olmadı: " + e.message); break; }
      }
      setTimeout(yenile, 4600);
    }
    function lamba(ad) {   // resimdeki lambaya dokunuldu
      const X = tuslar().filter(x => x.k === ad || x.g === ad); if (X.length) return bas(X, !X.some(x => x.t.on));
      o.toast((LAMBA[ad] || GRUP[ad] || "Işık") + ": " + (D && ad in D.lamba ? acikMi(D.lamba[ad]) : "bulunamadı"));
    }
    async function kapi(ne) {
      const ad = ne === "garaj" ? "Köy garaj kapısı" : "Köy tekli kapı";
      if (!(await o.sor(ad + " açılsın mı?", "Evet, aç"))) return false;
      if (o.kapiOldu) o.kapiOldu(ne, "gidiyor");
      try {
        await post("/api/anne/koy-kapi/" + ne);
        if (gor) gor.oynat(ne === "garaj" ? "kapi" : "yaya");
        if (o.kapiOldu) o.kapiOldu(ne, "oldu");
        if (o.acik()) o.toast(ad + ": sinyal gönderildi ✓");
      } catch (e) { if (o.kapiOldu) o.kapiOldu(ne, "hata", e.message); if (o.acik()) o.toast("Açılamadı: " + e.message); }
    }
    tus.addEventListener("click", e => { const b = e.target.closest("button"); if (!b) return; const x = tuslar()[+b.dataset.i]; if (x) bas([x], !x.t.on); });
    kapat.addEventListener("click", async () => {
      if (!(await o.sor("Köydeki tüm ışıklar kapansın mı?", "Evet, kapat"))) return;
      kapat.disabled = true;
      try { const j = await post("/api/anne/koy-hepsi-kapat"); o.toast(j.kapatilan ? j.kapatilan + " ışık kapatıldı" + (j.hata && j.hata.length ? " (bazıları olmadı)" : "") : "Açık ışık yoktu"); } catch (e) { o.toast("Olmadı: " + e.message); }
      kapat.disabled = false; bekle = 0; setTimeout(yenile, 1500);
    });
    let n = 0; setInterval(() => { if (o.acik() || ++n % 2 === 0) yenile(); }, 5000);   // kapalıyken sadece ışık sayısı, 10 sn'de bir
    document.addEventListener("visibilitychange", yenile);
    yenile();
    return { yenile, kapi };
  };
})();
