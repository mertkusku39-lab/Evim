/* Sunucu (Mert 2027-01-01 "telefon uygulamasinda sunucu ile ilgili bolum ac"): laptopun durumu, yalniz bakmak icin. */
(function () {
  const g = id => document.getElementById(id), k = s => String(s == null ? "" : s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
  let D = null, acik = false, hata = false, sayac = 0;
  const say = (x, b) => x.toLocaleString("tr-TR", { maximumFractionDigits: b });
  const GB = b => b >= 1073741824 ? say(b / 1073741824, b >= 107374182400 ? 0 : 1) + " GB" : Math.round(b / 1048576) + " MB";
  const sure = s => s < 3600 ? Math.max(1, Math.round(s / 60)) + " dakika" : s < 86400 ? Math.floor(s / 3600) + " saat" : Math.floor(s / 86400) + " gün" + (s % 86400 >= 3600 ? " " + Math.floor(s % 86400 / 3600) + " saat" : "");
  const zaman = t => {
    if (!t) return "bilinmiyor";
    const d = new Date(t * 1000), b = new Date(), s = d.toLocaleTimeString("tr-TR", { hour: "2-digit", minute: "2-digit" }), f = Math.round((new Date(b.getFullYear(), b.getMonth(), b.getDate()) - new Date(d.getFullYear(), d.getMonth(), d.getDate())) / 864e5);
    return (f === 0 ? "bugün " : f === 1 ? "dün " : d.toLocaleDateString("tr-TR", { day: "numeric", month: "long" }) + " ") + s;
  };
  document.head.insertAdjacentHTML("beforeend", `<style>
#snSayfa .k{background:rgba(255,255,255,.05);border:1px solid rgba(255,255,255,.09);border-radius:16px;padding:12px 14px;margin-top:10px}
#snSayfa .d{display:flex;align-items:center}#snSayfa .d>i{flex:0 0 11px;height:11px;border-radius:50%;background:#3ad07a;margin-right:11px}#snSayfa .d.u>i{background:#ffb04d}#snSayfa .d.x>i{background:#ff5f5f}
#snSayfa .d b{display:block;font-size:15px}#snSayfa small{display:block;color:#a9b6ca;font-size:12px;margin-top:2px;line-height:1.4}
#snSayfa .u4{display:flex;flex-wrap:wrap;margin:6px -4px 0}#snSayfa .u4>div{box-sizing:border-box;width:calc(50% - 8px);margin:4px;background:rgba(255,255,255,.05);border:1px solid rgba(255,255,255,.09);border-radius:14px;padding:10px 12px}
#snSayfa .u4 span{display:block;font-size:12px;color:#a9b6ca}#snSayfa .u4 b{display:block;font-size:20px;margin-top:2px;font-variant-numeric:tabular-nums}
#snSayfa .sr b.sar,#snSayfa .u4 b.sar{color:#ffc06a}#snSayfa .sr b.kir,#snSayfa .u4 b.kir{color:#ff8a8a}
#snSayfa .t{font-size:12px;color:#8e9bb0;font-weight:700;letter-spacing:.06em;margin:16px 4px 0}
#snSayfa .sr{display:flex;align-items:baseline;font-size:13.500px;padding:6px 0}#snSayfa .sr span{flex:1;min-width:0;padding-right:8px}#snSayfa .sr b{font-size:13.500px;font-weight:600;text-align:right;font-variant-numeric:tabular-nums}#snSayfa .sr+.sr{border-top:1px solid rgba(255,255,255,.06)}#snSayfa .sr small{margin-top:1px}
#snSayfa .cb{height:6px;border-radius:3px;background:rgba(255,255,255,.1);overflow:hidden;margin:1px 0 9px}#snSayfa .cb i{display:block;height:100%;border-radius:3px;background:#4fa0ff}#snSayfa .cb i.sar{background:#ffb04d}#snSayfa .cb i.kir{background:#ff5f5f}
#snSayfa .gr{display:block;width:100%;height:64px;margin-top:8px}#snSayfa .al{display:flex;justify-content:space-between;font-size:11px;color:#8e9bb0;margin-top:3px}</style>`);
  const esc = s => String(s).replace(/[&<>"]/g, "");
  const sr = (a, b, alt, r) => `<div class="sr"><span>${a}${alt ? "<small>" + alt + "</small>" : ""}</span><b class="${r || ""}">${b}</b></div>`;
  const kutu = (a, b, alt, r) => `<div><span>${a}</span><b class="${r || ""}">${b}</b><small>${alt || "&nbsp;"}</small></div>`;
  function sorunlar(j) {      // [metin, kirmizi mi]
    const S = [], d = j.diskler || {};
    if (j.fis === false) S.push(["Fiş takılı değil, pille çalışıyor", 1]);
    if (j.sicaklik >= 95) S.push([`Çok ısındı: ${j.sicaklik} °C`, 1]);
    if (d.usb && d.usb.yok) S.push(["Büyük USB disk takılı değil", 1]);
    if (d.yedek && d.yedek.yok) S.push(["64 GB disk takılı değil", 0]);
    if (d.pc && d.pc.bos < 10 * 1073741824) S.push(["Laptop diski dolmak üzere", 1]);
    if (j.pil_durum === "dolmuyor") S.push(["Pil şarj olmuyor", 0]);
    if (j.yedek_son && j.yedek_son.hata) S.push(["Son yedek alınamadı", 1]);
    else if (j.yedek_son && j.yedek_son.son && Date.now() / 1000 - j.yedek_son.son > 2 * 86400) S.push(["2 gündür yedek alınmadı", 1]);
    return S;
  }
  function grafik(G) {
    G = (G || []).filter(x => x.length > 2 && x[2] != null); if (G.length < 5) return "";
    const V = G.map(x => x[2]), a = Math.min(...V) - 2, b = Math.max(...V) + 2, t0 = G[0][0], t1 = G[G.length - 1][0] || t0 + 1;
    const P = G.map(x => ((x[0] - t0) / (t1 - t0) * 300).toFixed(1) + " " + (60 - (x[2] - a) / (b - a) * 56).toFixed(1)).join("L");
    const st = t => new Date(t * 1000).toLocaleTimeString("tr-TR", { hour: "2-digit", minute: "2-digit" });
    return `<div class="k"><div class="sr" style="padding:0"><span>Son 1 saatte sıcaklık</span><b>${Math.min(...V)} – ${Math.max(...V)} °C</b></div><svg class="gr" viewBox="0 0 300 64" preserveAspectRatio="none"><path d="M${P}L300 64L0 64Z" fill="#ffb04d" opacity=".14"/><path d="M${P}" fill="none" stroke="#ffb04d" stroke-width="2" vector-effect="non-scaling-stroke"/></svg><div class="al"><span>${st(t0)}</span><span>${st(t1)}</span></div></div>`;
  }
  function disk(ad, d) {
    if (!d) return ""; if (d.yok) return sr(ad, "takılı değil", "", "kir"); if (d.bos == null) return sr(ad, "takılı", GB(d.top) + ", henüz açılmadı");
    const y = Math.round(100 * (1 - d.bos / d.top)), r = y >= 95 ? "kir" : y >= 85 ? "sar" : "";
    return sr(ad, GB(d.bos) + " boş", `${GB(d.top)} diskin %${y} kadarı dolu`) + `<div class="cb"><i class="${r}" style="width:${y}%"></i></div>`;
  }
  function kopya(f) {   // Mert 2027-01-01: fotograflarin 500 GB SSD'deki ikinci kopyasi
    if (!f) return ""; const ad = "Burçin foto, 2. kopya", sn = f.son ? "son tam kopya: " + zaman(f.son) : "500 GB SSD'ye";
    if (f.durum === "bitti") return sr(ad, zaman(f.son), "500 GB SSD'de, " + f.n + " dosya");
    if (f.durum === "kopya" || f.durum === "sayiliyor") return sr(ad, f.durum === "kopya" ? "%" + f.yuzde : "sayılıyor", "kopyalanıyor · " + sn);
    return sr(ad, f.durum === "disk_yok" ? "disk takılı değil" : "sorun var", sn, "kir");
  }
  function ciz() {
    const e = g("snSayfa"); if (!acik || !e) return;
    if (!D) { e.innerHTML = `<div class="k"><small style="margin:0">${hata ? "Sunucuya ulaşılamıyor" : "Yükleniyor…"}</small></div>`; return; }
    const j = D, S = sorunlar(j), kir = S.some(x => x[1]), dk = j.diskler || {}, tl = j.telefon || {}, ys = j.yedek_son;
    const ram = j.ram_top ? Math.round(100 * j.ram_kul / j.ram_top) : null, renk = (v, a, b) => v >= b ? "kir" : v >= a ? "sar" : "";
    const pd = { pilde: "pille çalışıyor", dolu: "dolu, prizde", dolmuyor: "şarj olmuyor", sarj: "doluyor" }[j.pil_durum] || "";
    let h = hata ? '<div class="k d x"><i></i><div><b>Sunucuya ulaşılamıyor</b><small>Aşağıdakiler son bilinenler</small></div></div>'
      : `<div class="k d ${S.length ? kir ? "x" : "u" : ""}"><i></i><div><b>${S.length ? S.map(x => k(x[0])).join("<br>") : "Her şey yolunda"}</b><small>${j.acik_sn ? "Laptop açık kalma: " + sure(j.acik_sn) + "<br>" : ""}Evim son başlama: ${zaman(j.evim)}</small></div></div>`;
    h += '<div class="u4">' + kutu("Sıcaklık", j.sicaklik != null ? j.sicaklik + " °C" : "–", "işlemci", renk(j.sicaklik, 90, 95)) + kutu("İşlemci yükü", j.cpu != null ? "%" + j.cpu : "–", "şu an")
      + kutu("Bellek", ram != null ? "%" + ram : "–", ram != null ? `${say(j.ram_kul / 1073741824, 1)} / ${say(j.ram_top / 1073741824, 1)} GB` : "", renk(ram, 85, 95))
      + kutu("Pil", j.pil != null ? "%" + j.pil : "yok", j.pil != null ? pd + (j.pil_durum === "sarj" && j.pil_amper ? " · " + say(j.pil_amper, 1) + " A" : "") : j.fis === false ? "" : "prizde", j.pil_durum === "pilde" ? j.pil <= 20 ? "kir" : "sar" : "") + "</div>";
    h += grafik(j.gecmis);
    h += '<div class="t">DİSKLER</div><div class="k">' + disk("Laptop", dk.pc) + disk("Büyük USB disk", dk.usb) + disk("64 GB disk", dk.yedek) + (dk.ek || []).map(x => disk(esc(x.ad), x)).join("") + "</div>";
    if (!j.kameralar) h += '<div class="t">KAMERA KAYITLARI</div><div class="k"><small style="margin:0">Hesaplanıyor…</small></div>';
    else if (j.kameralar.length) {
      const top = j.kameralar.reduce((a, x) => a + x.boy, 0);
      h += '<div class="t">KAMERA KAYITLARI</div><div class="k">' + j.kameralar.slice().sort((a, b) => b.boy - a.boy).map(x => {
        const y = x.yer || {}, n = (y.yedek ? "64 GB diskte" : "") + (y.yedek && y.pc ? " ve " : "") + (y.pc ? "laptopta" : "");
        return sr(k(x.ad), GB(x.boy), [x.kaydediyor ? "kaydediyor" : '<span style="color:#ffc06a">şu an kaydetmiyor</span>', x.gun ? x.gun + " günlük" : "", n].filter(Boolean).join(" · "));
      }).join("") + sr("Toplam", GB(top)) + "</div>";
    }
    h += '<div class="t">SON YEDEKLER</div><div class="k">' + (ys ? sr("Evim ayarları ve notlar", ys.yok ? "disk takılı değil" : zaman(ys.son), ys.hata ? "son deneme olmadı" : "her gece", ys.yok || ys.hata ? "kir" : "") : "")
      + sr("Mert'in telefonu", zaman(tl.mert)) + sr("Burçin'in iPhone'u", zaman(tl.iphone)) + kopya(j.foto_kopya) + "</div>";
    const p = j.ping;
    if (j.net || p) h += '<div class="t">İNTERNET</div><div class="k">' + (j.net ? sr("Hız", `↓${Math.round(j.net[1])} ↑${Math.round(j.net[2])} Mbit`, "ölçüm: " + zaman(j.net[0])) : "") + (p ? sr("Gecikme", p[1] != null ? Math.round(p[1]) + " ms" : "internet yok", "", p[1] != null ? "" : "kir") : "") + "</div>";
    e.innerHTML = h;
  }
  async function yukle() {
    clearTimeout(sayac); if (!acik || document.hidden) return;
    try { const r = await fetch("/api/telefon/sunucu?tam=1", { cache: "no-store" }); if (!r.ok) throw 0; D = await r.json(); hata = false; } catch (e) { hata = true; }
    ciz(); clearTimeout(sayac); if (acik) sayac = setTimeout(yukle, D && !D.kameralar && !hata ? 4000 : 20000);
  }
  window.Sunucu = { goster(a) { acik = a; clearTimeout(sayac); if (a) setTimeout(() => { ciz(); yukle(); }, 30); } };
  if (g("pg-sunucu").classList.contains("show")) Sunucu.goster(true);
  document.addEventListener("visibilitychange", () => { if (!document.hidden && acik) yukle(); });
})();
