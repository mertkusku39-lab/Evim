/* Mert 2026-12-30: salon kamerasi ozel, acilirken ikinci PIN. await salonPin() -> true (acildi) / false (vazgecildi). Eski tabletlerde de calisir. */
(function () {
  let kutu = null, bekleyen = null;
  const stil = ".spn{position:fixed;top:0;left:0;right:0;bottom:0;z-index:9500;background:rgba(5,8,14,.78);display:flex;align-items:center;justify-content:center}"
    + ".spk{width:264px;padding:18px 18px 14px;border-radius:20px;background:#182033;border:1px solid rgba(150,185,235,.3);color:#eef3fa;text-align:center;font-family:inherit}"
    + ".spk b{display:block;font-size:16px;font-weight:600}.spy{height:18px;margin-top:4px;font-size:12px;color:#9fb0c9}.spy.h{color:#ff9d93}"
    + ".spd{height:30px;margin:6px 0 8px;font-size:26px;line-height:30px;letter-spacing:9px;padding-left:9px}"
    + ".spt{display:grid;grid-template-columns:1fr 1fr 1fr;grid-gap:8px}.spt button{height:48px;font:inherit;font-size:20px;color:#eef3fa;background:rgba(255,255,255,.08);border:0;border-radius:13px;cursor:pointer}"
    + ".spt button:active{background:rgba(255,255,255,.2)}.spt .k{font-size:14px;color:#b9c6da}.spt .t{font-size:14px;font-weight:600;background:#3f7bf0}.spt button:disabled{opacity:.5}";
  window.salonPin = function (o) {   // o: {baslik, yazi, url, gelince(j)} baska bir is icin de PIN sorabilir
    o = o || {};
    if (bekleyen) return bekleyen;
    bekleyen = new Promise(function (res) {
      if (!document.getElementById("spStil")) { const s = document.createElement("style"); s.id = "spStil"; s.textContent = stil; document.head.appendChild(s); }
      kutu = document.createElement("div"); kutu.className = "spn"; kutu.setAttribute("role", "dialog"); kutu.setAttribute("aria-label", (o.baslik || "Salon kamerası") + " PIN");
      kutu.innerHTML = '<div class="spk"><b>' + (o.baslik || "Salon kamerası") + '</b>' + (o.yazi ? '<div style="margin-top:6px;font-size:12px;line-height:1.4;color:#c3cfe2">' + o.yazi + '</div>' : '') + '<div class="spy">PIN gir</div><div class="spd"></div><div class="spt"></div><button class="spv" style="margin-top:10px;font:inherit;font-size:14px;color:#9fb0c9;background:none;border:0;padding:8px 20px;cursor:pointer">Vazgeç</button></div>';
      const y = kutu.querySelector(".spy"), d = kutu.querySelector(".spd"), t = kutu.querySelector(".spt");
      let p = "", mesgul = false;
      const ciz = function () { d.textContent = p.replace(/./g, "•"); };
      const bit = function (v) { document.removeEventListener("keydown", tus, true); kutu.remove(); kutu = null; bekleyen = null; res(v); };
      const yaz = function (m, hata) { y.textContent = m; y.className = "spy" + (hata ? " h" : ""); };
      const gonder = async function () {
        if (mesgul || !p) return;
        mesgul = true; yaz("Bakılıyor…");
        try {
          const r = await fetch(o.url || "/api/telefon/salon-pin", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ pin: p }) }), j = await r.json();
          if (r.ok && j.ok) { if (o.gelince) o.gelince(j); return bit(true); }
          yaz(j.error || "Olmadı", true);
        } catch (e) { yaz("Bağlantı yok", true); }
        p = ""; ciz(); mesgul = false;
      };
      const bas = function (k) {
        if (mesgul) return;
        if (k === "Tamam") return gonder();
        if (k === "Sil") p = p.slice(0, -1); else if (p.length < 8) p += k;
        ciz(); if (p.length === 1) yaz("PIN gir");
      };
      const tus = function (e) {
        if (/^[0-9]$/.test(e.key)) bas(e.key); else if (e.key === "Backspace") bas("Sil"); else if (e.key === "Enter") bas("Tamam"); else if (e.key === "Escape") bit(false); else return;
        e.preventDefault(); e.stopPropagation();
      };
      ["1", "2", "3", "4", "5", "6", "7", "8", "9", "Sil", "0", "Tamam"].forEach(function (k) {
        const b = document.createElement("button"); b.textContent = k; b.className = k === "Sil" ? "k" : k === "Tamam" ? "t" : ""; b.onclick = function () { bas(k); }; t.appendChild(b);
      });
      kutu.querySelector(".spv").onclick = function () { bit(false); };
      document.addEventListener("keydown", tus, true); document.body.appendChild(kutu);
    });
    return bekleyen;
  };
})();
