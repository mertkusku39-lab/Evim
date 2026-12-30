/* Yeni cihaz onayi ve girmis cihazlar (Mert 2026-12-30). /telefon Otomasyon sayfasi ve tabletlerdeki /ayarlar. */
window.Cihazlar = (function () {
  var API = "/api/telefon/cihazlar", kart = null, acik = null, tum = false, sonra = {};
  var esc = function (s) { return String(s == null ? "" : s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); };
  var st = document.createElement("style");
  st.textContent = ".czb{font-size:15px;font-weight:700}.czs{font-size:12px;opacity:.7;margin-top:2px}.czr{display:flex;align-items:center;padding:9px 0;border-top:1px solid rgba(255,255,255,.1)}" +
    ".czr .m{flex:1;min-width:0}.czr .m b{display:block;font-size:14px;font-weight:600}.czr .m span{display:block;font-size:12px;opacity:.7;margin-top:1px}" +
    ".czr button,.czt{font:inherit;font-size:12px;color:inherit;background:rgba(255,255,255,.12);border:0;border-radius:9px;padding:7px 10px;margin-left:6px;cursor:pointer;flex:none}.czt{margin:8px 0 0}" +
    ".czr .ev,.czo .ev{background:#2f9e62;color:#fff}.czr .ha,.czo .ha{background:#b8433f;color:#fff}.czl{margin-top:9px}" +
    ".czo{position:fixed;top:0;left:0;right:0;bottom:0;background:rgba(5,8,14,.7);display:flex;align-items:center;justify-content:center;z-index:60}" +
    ".czk{width:88%;max-width:350px;background:#1f2636;color:#eef2f8;border:1px solid rgba(255,255,255,.14);border-radius:22px;padding:20px;text-align:center}" +
    ".czk h3{font-size:18px;margin:0 0 4px}.czk p{font-size:13px;color:#aeb8c8;margin:6px 0;line-height:1.4}.czk .kd{font-size:46px;font-weight:700;letter-spacing:4px;color:#ffc46b;margin:8px 0 2px}" +
    ".czk .iki{display:flex;margin-top:14px}.czk button{font:inherit;font-size:15px;font-weight:700;border:0;border-radius:13px;padding:12px;cursor:pointer;flex:1;background:#3a4352;color:#e9eef5}.czk button+button{margin-left:10px}" +
    ".czk .tek{background:none;color:#aeb8c8;font-weight:400;font-size:13px;padding:12px 0 0}.czk input{width:100%;font:inherit;font-size:16px;padding:11px;border-radius:12px;border:0;box-sizing:border-box;margin-top:8px}";
  document.head.appendChild(st);
  function istek(b) {
    return fetch(API, b ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(b) } : { cache: "no-store" })
      .then(function (r) { return r.json().then(function (j) { if (!r.ok) throw new Error(j.error || r.status); return j; }); });
  }
  function zaman(t, s) {
    var d = s - t;
    if (d < 120) return "şimdi"; if (d < 3600) return Math.round(d / 60) + " dk önce"; if (d < 86400) return Math.round(d / 3600) + " saat önce";
    return Math.round(d / 86400) + " gün önce";
  }
  function kapat() { if (acik) { acik.remove(); acik = null; } }
  function kutu(h) { kapat(); acik = document.createElement("div"); acik.className = "czo"; acik.innerHTML = '<div class="czk">' + h + "</div>"; document.body.appendChild(acik); return acik; }
  function bas(k, sel, f) { k.querySelector(sel).onclick = f; }
  function mesaj(t) { var k = kutu("<h3>" + esc(t) + '</h3><div class="iki"><button class="tm">Tamam</button></div>'); bas(k, ".tm", kapat); }
  function karar(id, ne) { kapat(); istek({ islem: ne, id: id }).then(function (j) { goster(j); mesaj(ne === "onay" ? "Onaylandı, cihaz şimdi açılıyor" : "Reddedildi, cihaz giremedi"); }).catch(function (e) { mesaj(e.message); yenile(); }); }
  function pencere(x) {
    var k = kutu("<h3>Yeni cihaz girmek istiyor</h3><p>" + esc(x.tur) + " · " + esc(x.nereden) + " · " + (x.sn < 60 ? "şimdi" : Math.round(x.sn / 60) + " dk önce") + '</p><div class="kd">' + esc(x.kod) +
      '</div><p>PIN\'i doğru yazdı. Karşı cihazın ekranında da bu sayı yazıyorsa onayla. Tanımıyorsan reddet.</p><div class="iki"><button class="ha">Reddet</button><button class="ev">Onayla</button></div><button class="tek">Sonra bakarım</button>');
    bas(k, ".ha", function () { karar(x.id, "ret"); }); bas(k, ".ev", function () { karar(x.id, "onay"); });
    bas(k, ".tek", function () { sonra[x.id] = 1; kapat(); });
  }
  function goster(j) {
    if (!kart) return;
    var L = tum ? j.liste : j.liste.slice(0, 5);
    kart.innerHTML = '<div class="czb">Giriş yapan cihazlar</div><div class="czs">' + (j.acik ? "Yeni bir cihaz PIN'i bilse bile senden onay ister" : "Onay kapalı, PIN yetiyor (Ayarlar'dan açılır)") + '</div><div class="czl">' +
      j.bekleyen.map(function (x) { return '<div class="czr"><div class="m"><b>' + esc(x.tur) + " · kod " + esc(x.kod) + "</b><span>Girmek istiyor · " + esc(x.nereden) + '</span></div><button class="ha" data-i="ret" data-n="' + x.id + '">Reddet</button><button class="ev" data-i="onay" data-n="' + x.id + '">Onayla</button></div>'; }).join("") +
      L.map(function (x) {
        return '<div class="czr"><div class="m"><b>' + esc(x.ad || x.tur) + (x.ben ? " · bu cihaz" : "") + "</b><span>" + esc((x.ad ? [x.tur] : []).concat((x.sayfa || []).join(", ") || [], zaman(x.son, j.simdi)).join(" · ")) +
          '</span></div><button data-i="ad" data-n="' + x.id + '">Ad ver</button>' + (x.ben ? "" : '<button data-i="sil" data-n="' + x.id + '">Çıkar</button>') + "</div>";
      }).join("") + "</div>" + (j.liste.length > 5 ? '<button class="czt">' + (tum ? "Daha az göster" : "Hepsini göster (" + j.liste.length + ")") + "</button>" : "");
    var t = kart.querySelector(".czt"); if (t) t.onclick = function () { tum = !tum; goster(j); };
    [].forEach.call(kart.querySelectorAll("[data-i]"), function (b) {
      b.onclick = function () {
        var no = b.getAttribute("data-n"), ne = b.getAttribute("data-i"), x = j.liste.filter(function (y) { return y.id === no; })[0], k;
        if (ne === "onay" || ne === "ret") return karar(no, ne);
        if (ne === "sil") {
          k = kutu("<h3>Bu cihaz çıkarılsın mı?</h3><p>" + esc(x.ad || x.tur) + '. Bir daha girmek isterse PIN ve senin onayın gerekir.</p><div class="iki"><button class="tm">Vazgeç</button><button class="ha">Çıkar</button></div>');
          bas(k, ".ha", function () { kapat(); istek({ islem: "sil", id: no }).then(goster).catch(function (e) { mesaj(e.message); }); });
        } else {
          k = kutu("<h3>Cihazın adı</h3><p>" + esc(x.tur) + '</p><input maxlength="30" placeholder="Örnek: Burçin\'in telefonu"><div class="iki"><button class="tm">Vazgeç</button><button class="ev">Kaydet</button></div>');
          k.querySelector("input").value = x.ad || "";
          bas(k, ".ev", function () { var v = k.querySelector("input").value; kapat(); istek({ islem: "ad", id: no, ad: v }).then(goster).catch(function (e) { mesaj(e.message); }); });
        }
        bas(k, ".tm", kapat);
      };
    });
  }
  function yenile() { if (kart) istek().then(goster).catch(function () { if (!kart.innerHTML) kart.textContent = "Cihaz listesi alınamadı"; }); }
  return {
    ciz: function (el) { kart = el; if (!acik) yenile(); },
    sor: function (zorla) {      // bekleyen istek varsa onay penceresini ac
      if (acik) return;
      istek().then(function (j) {
        if (acik) return;
        var x = j.bekleyen.filter(function (y) { return zorla || !sonra[y.id]; })[0];
        if (x) pencere(x); else if (zorla) mesaj("Bekleyen giriş isteği yok");
      }).catch(function () {});
    }
  };
})();
