/* Fotografli koy gorunumu (Mert 2026-12-23): ana ekrandaki "3D ev görünümü" ve annemlerin "Ev görsel" sekmesi ayni dosyayi kullanir.
   Ev gorseli depoda DEGIL (depo herkese acik): sadece sunucuda veri/koy3d/ icinde, /koy3d/resim?ad=... giris yapana verir.
   Her lamba grubu taban resmin ustune "screen" katmani olarak biner. Koordinatlar 2200x1720 gorsel pikseli. */
(function () {
  const W = 2200, H = 1720, META = {"d_bahce": [240, 536, 1816, 880], "d_yol": [56, 632, 760, 1072], "d_agac": [304, 1256, 240, 360], "d_spot": [360, 408, 576, 304], "d_kanarya": [464, 280, 152, 160], "d_projektor": [616, 304, 432, 560], "d_pveranda": [104, 496, 368, 472], "d_pkumes1": [1160, 760, 456, 328], "d_pkumes2": [1344, 1016, 520, 344], "d_psacak": [1256, 656, 592, 624], "d_aplik": [1248, 680, 216, 224], "d_mcam": [1224, 656, 272, 288], "d_vsacak": [304, 496, 456, 384], "n_bahce": [72, 504, 2064, 1040], "n_yol": [40, 576, 960, 1136], "n_agac": [264, 1224, 352, 424], "n_spot": [304, 352, 672, 392], "n_kanarya": [432, 256, 224, 208], "n_projektor": [520, 280, 616, 656], "n_pveranda": [56, 488, 472, 560], "n_pkumes1": [1080, 744, 616, 400], "n_pkumes2": [1248, 968, 728, 488], "n_psacak": [1224, 640, 632, 640], "n_aplik": [1224, 664, 248, 264], "n_mcam": [1168, 632, 344, 336], "n_vsacak": [248, 488, 568, 1224], "d_on": [340, 1100, 1800, 560], "d_kapi": [392, 1370, 384, 230], "d_yaya": [800, 1370, 112, 230], "n_on": [340, 1100, 1800, 560], "n_kapi": [392, 1370, 384, 230], "n_yaya": [800, 1370, 112, 230], "d_bos": [176, 648, 272, 268], "d_beyaz_uzak": [296, 972, 356, 448], "d_beyaz_yakin": [196, 676, 224, 268], "d_gri_uzak": [312, 1012, 264, 292], "n_bos": [176, 648, 272, 268], "n_beyaz_uzak": [296, 972, 356, 448], "n_beyaz_yakin": [196, 676, 224, 276], "n_gri_uzak": [312, 1012, 264, 292], "cardak": [256, 852, 504, 560], "d_gri_yakin": [192, 680, 188, 212], "d_beyaz_s1": [152, 544, 196, 216], "d_gri_s1": [132, 524, 196, 220], "d_beyaz_s3": [276, 840, 280, 384], "d_gri_s3": [256, 860, 244, 268], "d_beyaz_s4": [300, 1024, 404, 476], "d_gri_s4": [352, 1108, 268, 304], "n_gri_yakin": [192, 680, 188, 212], "n_beyaz_s1": [148, 544, 196, 220], "n_gri_s1": [132, 524, 196, 220], "n_beyaz_s3": [268, 840, 288, 384], "n_gri_s3": [256, 860, 244, 268], "n_beyaz_s4": [296, 1032, 408, 468], "n_gri_s4": [352, 1108, 268, 304], "d_abla_uzak": [296, 976, 356, 444], "d_abla_yakin": [196, 680, 224, 268], "d_abla_s1": [152, 544, 196, 220], "d_abla_s3": [276, 844, 280, 380], "d_abla_s4": [300, 1024, 404, 476], "n_abla_uzak": [296, 976, 356, 444], "n_abla_yakin": [196, 680, 224, 272], "n_abla_s1": [148, 544, 196, 220], "n_abla_s3": [268, 844, 288, 380], "n_abla_s4": [296, 1024, 408, 476], "d_mert_uzak": [296, 964, 356, 456], "d_mert_yakin": [192, 668, 232, 296], "d_mert_s1": [144, 540, 204, 240], "d_mert_s3": [264, 832, 292, 392], "d_mert_s4": [300, 1024, 404, 476], "n_mert_uzak": [292, 964, 360, 456], "n_mert_yakin": [192, 668, 236, 296], "n_mert_s1": [144, 540, 204, 240], "n_mert_s3": [264, 832, 292, 392], "n_mert_s4": [296, 1020, 408, 480]};
  const HIT = {"bahce": [[529, 917], [1171, 829], [1362, 951], [603, 988], [1617, 1056], [780, 1172], [1747, 1175], [424, 715], [918, 615]], "yol": [[202, 769], [283, 967], [376, 1215], [475, 1433]], "agac": [[421, 1379], [471, 1500]], "spot": [[823, 505], [640, 590], [480, 620]], "kanarya": [[545, 355]], "projektor": [[704, 385]], "pveranda": [[372, 577]], "pkumes1": [[1452, 826]], "pkumes2": [[1758, 1094]], "psacak": [[1306, 695], [1363, 744], [1424, 797], [1489, 854], [1560, 915], [1637, 982], [1720, 1054], [1811, 1134]], "aplik": [[1338, 748], [1389, 793]], "mcam": [[1310, 720], [1412, 822]], "vsacak": [[437, 561], [481, 555], [526, 549], [570, 543], [615, 537], [659, 532], [704, 526]]}, HR = { bahce: 42, yol: 44, agac: 74, spot: 78, kanarya: 78, projektor: 46, pveranda: 46, pkumes1: 46, pkumes2: 46, psacak: 34, vsacak: 30, aplik: 26, mcam: 32 };
  const DOKUNMAZ = ["aplik", "mcam"];   // sadece gosterir, dokununca bir sey olmaz (Mert 2026-12-27); yandaki projektor de yanlislikla acilmaz
  const SIG = {"kuyu": [898, 559], "depo": [1100, 497], "hazir": [1015, 550], "calisiyor": [1033, 547]};
  // kamera: dunya metresi (X sag, Y izleyiciye, Z yukari) -> gorsel pikseli
  const f = 2500, cx = 701, cy = 561, ph = 26.6 * Math.PI / 180, th = 19.6 * Math.PI / 180;
  const c1 = Math.cos(ph), s1 = Math.sin(ph), c2 = Math.cos(-th), s2 = Math.sin(-th), T = [(700 - cx) / f * 36, (800 - cy) / f * 36, 36];
  const pr = (x, y, z) => { const X = c2 * x - s2 * y, Y = s2 * x + c2 * y, qz = -c1 * Y - s1 * z + T[2];
    return [(X + T[0]) / qz * f + cx + 20, (s1 * Y - c1 * z + T[1]) / qz * f + cy + 10, f / qz]; };
  const rnd = n => { const s = Math.sin(n * 127.1 + 311.7) * 43758.5453; return s - Math.floor(s); };

  // sulama bolgeleri: donen fiskiyeler. a = agiz sayisi, d = damla sayisi
  const SU = {
    cim1: [{ x: 1.9, y: -.55, h: .38, r: 2.15 }], cim2: [{ x: 1.5, y: 5, h: .38, r: 2.6 }],
    sebze: [2.3, 4.45, 6.6].map(x => ({ x, y: 10.25, h: .5, r: 1.25 })),
    cit: [.2, 2.6, 5, 7.4, 9.8].map(y => ({ x: -7.5, y, h: 1.12, r: .5, a: 2, d: 12 })),
    musluk: [{ x: 5.05, y: -4.45, h: .45, r: .4, a: 3, d: 10 }],
  };
  function suCiz(c, F, t, g, gece) {
    const w = 1.25, G = 9.8, el = .6, v = Math.sqrt(F.r * g * G / Math.sin(2 * el)), vh = v * Math.cos(el), vz = v * Math.sin(el),
      tf = (vz + Math.sqrt(vz * vz + 2 * G * F.h)) / G, K = gece ? .62 : 1, A = F.a || 3, DN = F.d || 44, R = F.r * g;
    const [bx, by, bs] = pr(F.x, F.y, 0);
    if (!F.d) {   // islak zemin + ince sis
      c.save(); c.translate(bx, by); c.scale(1, .47); const q = c.createRadialGradient(0, 0, 0, 0, 0, R * bs * 1.08);
      q.addColorStop(0, "rgba(8,30,40,.10)"); q.addColorStop(.8, "rgba(8,30,40,.20)"); q.addColorStop(1, "rgba(8,30,40,0)");
      c.fillStyle = q; c.beginPath(); c.arc(0, 0, R * bs * 1.08, 0, 7); c.fill(); c.restore();
      for (let i = 0; i < 12; i++) {
        const a = rnd(i) * 6.283 + t * w * .4, r = R * (.35 + .65 * rnd(i + 50)), [px, py, ps] = pr(F.x + Math.cos(a) * r, F.y + Math.sin(a) * r, .3), m = .5 * ps;
        const s = c.createRadialGradient(px, py, 0, px, py, m); s.addColorStop(0, `rgba(225,242,255,${.10 * K * g})`); s.addColorStop(1, "rgba(225,242,255,0)");
        c.fillStyle = s; c.fillRect(px - m, py - m, 2 * m, 2 * m);
      }
    }
    for (let k = 0; k < A; k++) {
      const a0 = t * w + k * 6.2832 / A + F.y, N = F.d ? 8 : 18;
      const at = (u, da = 0, dz = 0) => { const s = u * tf, a = a0 - w * s + da; return pr(F.x + Math.cos(a) * (.1 + vh * s), F.y + Math.sin(a) * (.1 + vh * s), Math.max(0, F.h + vz * s - G * s * s / 2 + dz)); };
      let p = at(0);
      for (let i = 1; i <= N; i++) {
        const u = i / N, n = at(u), al = (1 - u * .72) * K;
        c.strokeStyle = `rgba(190,222,245,${al * .3})`; c.lineWidth = p[2] * (.03 + .13 * u) * (F.d ? .5 : 1); c.beginPath(); c.moveTo(p[0], p[1]); c.lineTo(n[0], n[1]); c.stroke();
        c.strokeStyle = `rgba(248,253,255,${al * .92})`; c.lineWidth = p[2] * (.034 - .012 * u); c.beginPath(); c.moveTo(p[0], p[1]); c.lineTo(n[0], n[1]); c.stroke(); p = n;
      }
      c.fillStyle = `rgba(250,254,255,${.8 * K})`;
      for (let i = 0; i < DN; i++) {
        const sd = i + k * 200 + F.x * 31, u = (rnd(sd) + t / tf) % 1, j = u * u, [px, py, ps] = at(u, (rnd(sd + 7) - .5) * .42 * j, (rnd(sd + 3) - .55) * .42 * j), r = ps * (.012 + .013 * rnd(sd + 5));
        c.fillRect(px - r, py - r, 2 * r, 2 * r);
      }
    }
  }
  // su borusu hatti (Mert 2026-12-27 resme cizdi: evden cikip catilarin ustunden gider, uc yere iner; cit hatti ayri). Seffaf durur, sulama acilinca icinden su akar.
  // [x, y, kalinlik]: her kol evden baslar, ortak kisim ayni noktalardir. olay.boru verilmezse cizilmez (annesinin uygulamasi).
  const HAT = [[964, 392, 9], [1100, 408, 9.6], [1228, 441, 10.2], [1246, 482, 10.2], [1392, 620, 10.8], [1650, 824, 12.6]],
    BORU = {
      cim1: [...HAT.slice(0, 4), [1142, 497, 10.2], [1127, 503, 10.2], [1125, 592, 10.2], [936, 636, 10.2]],
      cim2: [...HAT, [1533, 861, 12.6], [1520, 868, 12.6], [1518, 956, 12.6], [1488, 932, 12.6], [1296, 970, 12.6]],
      sebze: [...HAT, [1980, 1075, 14.4], [1858, 1130, 14.4], [1846, 1138, 14.4], [1844, 1248, 14.4], [1694, 1216, 14.4]],
      cit: [[183, 508, 9.6], [121, 518, 9.6], [55, 529, 10.2], [97, 667, 10.8], [136, 800, 11.4], [161, 909, 12], [175, 940, 12], [204, 1067, 13.2], [237, 1200, 13.8], [281, 1337, 14.4]],   // agacin arkasindan cikar, cit duvarinin ustunden iner; cok ince (Mert)
    }, BB = [20, 370, 2000, 1000], BO = .75;
  // koseleri yuvarlatilmis, esit aralikli noktalar: [x, y, kalinlik, normal x, normal y]
  const boruNokta = P => {
    const q = [P[0]], ara = (a, b, u) => a.map((v, i) => v + (b[i] - v) * u);
    for (let i = 1; i < P.length - 1; i++) {
      const A = P[i - 1], B = P[i], C = P[i + 1], r = 20, a = ara(B, A, Math.min(.5, r / Math.hypot(A[0] - B[0], A[1] - B[1]))), c = ara(B, C, Math.min(.5, r / Math.hypot(C[0] - B[0], C[1] - B[1])));
      for (let k = 0; k <= 6; k++) q.push(ara(ara(a, B, k / 6), ara(B, c, k / 6), k / 6));
    }
    q.push(P[P.length - 1]);
    const o = []; let kalan = 0;
    for (let i = 1; i < q.length; i++) {
      const L = Math.hypot(q[i][0] - q[i - 1][0], q[i][1] - q[i - 1][1]); if (!L) continue;
      for (; kalan < L; kalan += 5) o.push(ara(q[i - 1], q[i], kalan / L)); kalan -= L;
    }
    return o.map((n, i) => { const a = o[Math.max(0, i - 1)], b = o[Math.min(o.length - 1, i + 1)], l = Math.hypot(b[0] - a[0], b[1] - a[1]) || 1; return [...n, (a[1] - b[1]) / l, (b[0] - a[0]) / l]; });
  };
  // a..b arasini serit olarak yola ekler: k kalinlik carpani, o yana kayma
  const serit = (c, N, a, b, k, o = 0) => {
    a = Math.max(0, Math.round(a)); b = Math.min(N.length - 1, Math.round(b)); if (b <= a) return;
    for (let i = a; i <= b; i++) { const n = N[i], d = n[2] * (o + k / 2); c[i === a ? "moveTo" : "lineTo"](n[0] + n[3] * d, n[1] + n[4] * d); }
    for (let i = b; i >= a; i--) { const n = N[i], d = n[2] * (o - k / 2); c.lineTo(n[0] + n[3] * d, n[1] + n[4] * d); }
    c.closePath();
  };
  const BK = .52;   // boru kalinligi (Mert 2026-12-27: "biraz incelt", "incelt az daha"; cati hatti cit kadar ince)
  const boruBoya = (c, renk, f) => { c.fillStyle = renk; c.beginPath(); f(); c.fill(); };
  function boruBos(c, N, gece) {   // bos, seffaf boru: bir kez cizilir
    const hep = (renk, k, o) => boruBoya(c, renk, () => { for (const z in N) serit(c, N[z], 0, N[z].length, k * BK, o ? o * BK : 0); }), sil = k => { c.globalCompositeOperation = "destination-out"; hep("#000", k); c.globalCompositeOperation = "source-over"; };
    c.save(); c.translate(3, 6); hep(gece ? "rgba(8,14,24,.35)" : "rgba(20,30,40,.28)", 1.05); c.restore();
    sil(1); hep(gece ? "rgba(150,180,205,.75)" : "rgba(70,95,115,.8)", 1);
    sil(.76); hep(gece ? "rgba(150,185,215,.28)" : "rgba(222,240,250,.5)", .76); hep(`rgba(255,255,255,${gece ? .45 : .75})`, .14, -.2);
  }
  function boruSu(c, N, dolu, t, gece) {   // icindeki su: yuvarlak govde, kayan parlaklik, kabarciklar
    for (const z in N) {
      const n = N[z], u = (dolu[z] || 0) * (n.length - 1), yol = (renk, k, o, a = 0, b = u) => boruBoya(c, renk, () => serit(c, n, a, b, k * BK, (o || 0) * BK)); if (u < 1) continue;
      yol("rgba(60,165,255,.13)", 2.5); yol("rgba(60,165,255,.18)", 1.7);
      yol(gece ? "#0b4fae" : "#0846a3", .84); yol(gece ? "#1a7fe6" : "#0f6fdc", .58, -.04); yol("#2b90f5", .28, -.1);
      for (let i = 0; i < u; i += 2) {   // kuyruklu yildiz gibi kayan isiltilar: basi parlak, arkasi soner
        const f = (((i - t * 38) % 38) + 38) % 38 / 38, a = f < .93 ? Math.pow(f / .93, 2.2) : (1 - f) / .07;
        if (a > .04) yol(`rgba(205,243,255,${a * .95})`, .26 + .36 * a, -.03, i, Math.min(u, i + 2));
      }
      for (let i = 0; i < n.length / 7; i++) {
        const y = (rnd(i + 2) * n.length + t * (34 + 16 * rnd(i + 40))) % n.length; if (y > u) continue;
        const q = n[Math.floor(y)], d = q[2] * BK * (rnd(i + 70) - .5) * .5; c.fillStyle = "rgba(255,255,255,.9)"; c.beginPath(); c.arc(q[0] + q[3] * d, q[1] + q[4] * d, q[2] * BK * (.06 + .07 * rnd(i + 11)), 0, 7); c.fill();
      }
      yol("rgba(255,255,255,.5)", .1, -.25);
      if (dolu[z] < 1 || z === "cit") continue;   // cit hatti damlatir, ucundan dokulmez
      const q = n[n.length - 1], g = q[2] * BK, yx = q[4], yy = -q[3];   // agizdan yay cizerek dokulen su
      for (let i = 0; i < 60; i++) {
        const k = (rnd(i) + t * (1.3 + .5 * rnd(i + 21))) % 1, h = g * (2.6 + 1.6 * rnd(i + 5)), x = q[0] + yx * h * k + (rnd(i + 9) - .5) * g * (.5 + k), y = q[1] + yy * h * k + (rnd(i + 13) - .5) * g * .5 + g * 1.9 * k * k;
        c.fillStyle = `rgba(${i % 3 ? "214,242,255" : "90,180,255"},${(1 - k * .75) * (gece ? .75 : .95)})`; c.beginPath(); c.arc(x, y, g * (.09 + .1 * rnd(i + 3)), 0, 7); c.fill();
      }
    }
  }
  // duz bir levhayi (kapi resmi) ince seritlerle yeni yerine tasir: dogru perspektif
  function levha(c, img, M, a, b, n, y0, yer, h) {
    for (let i = 0; i < n; i++) {
      const x0 = a + (b - a) * i / n, x1 = a + (b - a) * (i + 1) / n, m = (x, z) => pr(x, y0(x), z), h2 = (x, z) => { const q = yer(x); return pr(q[0], q[1], z); };
      const P = m(x0, 0), Q = m(x1, 0), U = m(x0, h), p = h2(x0, 0), q = h2(x1, 0), u = h2(x0, h), d = (Q[0] - P[0]) * (U[1] - P[1]) - (U[0] - P[0]) * (Q[1] - P[1]);
      const A = ((q[0] - p[0]) * (U[1] - P[1]) - (u[0] - p[0]) * (Q[1] - P[1])) / d, C = ((u[0] - p[0]) * (Q[0] - P[0]) - (q[0] - p[0]) * (U[0] - P[0])) / d,
        B = ((q[1] - p[1]) * (U[1] - P[1]) - (u[1] - p[1]) * (Q[1] - P[1])) / d, E = ((u[1] - p[1]) * (Q[0] - P[0]) - (q[1] - p[1]) * (U[0] - P[0])) / d;
      const V = m(x1, h + .05), Z = m(x1, -.06), Y = m(x0, -.06), X = m(x0, h + .05), o = .6;
      c.save(); c.transform(A, B, C, E, p[0] - A * P[0] - C * P[1], p[1] - B * P[0] - E * P[1]);
      c.beginPath(); c.moveTo(X[0] - o, X[1]); c.lineTo(V[0] + o, V[1]); c.lineTo(Z[0] + o, Z[1]); c.lineTo(Y[0] - o, Y[1]); c.clip();
      c.drawImage(img, M[0], M[1], M[2], M[3]); c.restore();
    }
  }
  const duvar = x => 12 + (x + 7.6) * .0975, yum = x => { x = Math.max(0, Math.min(1, x)); return x * x * (3 - 2 * x); };
  // hareket: acilis / acik kalma / kapanis sureleri (ms)
  const ARABALI = /^(yol|pveranda|bahce|vsacak)$/;   // bu lambalarin isik resminde gri arabanin parlamasi da var; araba yokken _b hali
  const HAREKET = { kapi: [8000, 14000, 8000], yaya: [1400, 9000, 1400] };

  const CSS = `.k3{position:relative;line-height:0;overflow:hidden;isolation:isolate;cursor:pointer;background:#e0dbd8}.k3.gece{background:#2a3344}.k3 .k3t{display:block;width:100%;height:auto}
  .k3 img.k3l,.k3 canvas,.k3 svg{position:absolute;pointer-events:none}.k3 svg{left:0;top:0;width:100%;height:100%;pointer-events:auto;touch-action:manipulation}
  .k3 .k3s{mix-blend-mode:screen;opacity:0;visibility:hidden;transition:opacity .5s,visibility 0s .5s}.k3 .k3s.on{opacity:1;visibility:visible;transition:opacity .5s}
  .k3 img.k3a{opacity:0;transition:opacity .8s}.k3 img.k3a.on{opacity:1}.k3.gece .k3a.lam{filter:sepia(.5) saturate(1.5) brightness(2.1)}
  .k3 .k3e{position:absolute;z-index:3;pointer-events:none;transform:translate(-50%,-100%);line-height:1;white-space:nowrap;font-size:13px;font-weight:600;color:#f3f6fb;background:rgba(22,31,48,.92);box-shadow:inset 0 0 0 1px rgba(150,185,235,.4);border-radius:8px;padding:5px 9px}.k3 .k3e[hidden]{display:none}.k3 .k3ek{position:absolute;pointer-events:none}.k3 .k3ek[hidden],.k3u[hidden]{display:none}.k3 .k3ek svg{display:block;width:100%;height:100%;overflow:visible}.k3 .k3ek path{fill:#f03a2e;fill-opacity:.42;stroke:#ff5548;stroke-opacity:.85;stroke-width:3;stroke-linejoin:round}.k3u{position:absolute;z-index:3;pointer-events:none}.k3u svg{position:absolute;left:0;top:0;width:100%;height:100%}.k3u path{fill:none;stroke:#e6edf7;stroke-opacity:.6;stroke-width:2.6}.k3u circle{fill:#fff}.k3u div{position:absolute;transform:translate(-100%,-50%);font-size:11px;line-height:1;font-weight:600;white-space:nowrap;text-align:center;padding:4px 7px;border-radius:7px;color:#f3f6fb;background:rgba(22,31,48,.92);box-shadow:inset 0 0 0 1px rgba(150,185,235,.4)}.k3u b{color:#ff9d93}.k3u small{display:block;margin-top:3px;font-size:.88em;font-weight:500;color:#c3cddb}.k3 .k3kisi{transform:translate(-50%,0);box-shadow:inset 0 0 0 1px rgba(95,240,168,.8);color:#8ff5c0}
  .k3 .yan{animation:k3yan 1.2s ease-in-out infinite}@keyframes k3yan{0%,100%{opacity:1}50%{opacity:.3}}`;
  const pct = (el, m) => { el.style.left = m[0] / W * 100 + "%"; el.style.top = m[1] / H * 100 + "%"; el.style.width = m[2] / W * 100 + "%"; el.style.height = m[3] / H * 100 + "%"; };
  const RENK = { yesil: ["#d9ffe6", "#2ed573", "#0f7a34"], kirmizi: ["#ffd9d2", "#f0392b", "#8e120d"], turuncu: ["#fff0d0", "#ffa726", "#a85c05"], sonuk: ["#c9ced4", "#7d8791", "#3c444d"] };

  // olay: {lamba(ad), kapi(), yaya(), su(ad), bilgi(ad)} - verilmeyen alan dokunulmaz olur
  window.Koy3D = function (kutu, surum, olay) {
    if (!document.getElementById("k3css")) { const s = document.createElement("style"); s.id = "k3css"; s.textContent = CSS; document.head.appendChild(s); }
    const url = ad => `/koy3d/resim?ad=${ad}&v=${surum}`, UZ = ad => ad + (/_(on|kapi|yaya|bos|kisi|(gri|beyaz|abla|mert)_(uzak|yakin|s1|s3|s4))$|^cardak$/.test(ad) ? ".webp" : ".jpg");
    kutu.classList.add("k3"); kutu.innerHTML = "";
    const ekle = (tag, cls, m) => { const e = document.createElement(tag); e.className = cls; if (m) pct(e, m); kutu.appendChild(e); return e; };
    const taban = ekle("img", "k3t"); taban.width = 1650; taban.height = 1290; taban.alt = "Köy evi";
    // Mert 2026-12-29: araba yolunda kameranin gordugu arabalar durur. Taban resimde evin yaninda gri araba zaten var; yoksa bos yol parcasi onu orter
    const AR = { bos: ekle("img", "k3l k3a") };
    const AE = {}; for (const y of ["ic", "yakin", "uzak", "kapi"]) { const e = AE[y] = ekle("div", "k3e"); e.hidden = true; }
    const SB = [130, 440, 1640, 1130], KB = [330, 1350, 860, 320], SO = .5, KO = .75;
    const su = ekle("canvas", "", SB), isik = {};
    for (const ad in HIT) isik[ad] = ekle("img", "k3l k3s");
    for (const y of ["ic", "yakin", "uzak", "kapi"]) AR[y] = ekle("img", "k3l k3a");   // arabalar isigin ustunde: yerdeki lamba isigi arabanin icinden gecmesin
    const kap = ekle("canvas", "", KB);   // kapilar isigin ustunde: gece aydinlik yolun onunde secilsin
    su.width = SB[2] * SO; su.height = SB[3] * SO; kap.width = KB[2] * KO; kap.height = KB[3] * KO;
    const boru = olay.boru ? ekle("canvas", "", BB) : null, bN = {}, dolu = {};   // boru isik katmanlarinin ustunde
    if (boru) { boru.width = BB[2] * BO; boru.height = BB[3] * BO; for (const z in BORU) bN[z] = boruNokta(BORU[z]); }
    const bos = boru ? document.createElement("canvas") : null; let bosMod = "";
    function boruYap(t) {
      const c = boru.getContext("2d"), on = getir(mod + "_on"), q = META[mod + "_on"];
      if (bosMod !== mod) { bosMod = mod; bos.width = boru.width; bos.height = boru.height; const e = bos.getContext("2d"); e.setTransform(BO, 0, 0, BO, -BB[0] * BO, -BB[1] * BO); boruBos(e, bN, mod === "n"); }
      c.setTransform(1, 0, 0, 1, 0, 0); c.clearRect(0, 0, boru.width, boru.height); c.drawImage(bos, 0, 0); c.setTransform(BO, 0, 0, BO, -BB[0] * BO, -BB[1] * BO); boruSu(c, bN, dolu, t, mod === "n");
      if (on.hazir) { c.globalCompositeOperation = "destination-out"; c.drawImage(on, q[0], q[1], q[2], q[3]); c.globalCompositeOperation = "source-over"; }   // on duvar ve direkler borunun onunde
    }
    const KC = [130, 420, 1700, 1180], KK = .6, kis = olay.kisi ? ekle("canvas", "", KC) : null, KE = kis ? ekle("div", "k3e k3kisi") : null; let kisiler = {}, kisiZ = null;
    if (kis) { kis.width = KC[2] * KK; kis.height = KC[3] * KK; KE.hidden = true; }
    // Mert 2026-12-29: verandadaki camli evin kapisi (Köy Kapı Sensörü): sadece acikken hafif kirmizi; durum ve son acilma kucuk yaziyla, ince cizgi sola cikar.
    // Yazi gorselin sol kenarindan tasabilir, yol resminin altinda kalmasin diye gorselin ustunde ayri katmanda durur (EU)
    const EK = ekle("div", "k3ek"); EK.hidden = true; pct(EK, [500, 520, 120, 100]);
    EK.innerHTML = '<svg viewBox="500 520 120 100"><path d="M516 545L606 532L606 595L516 606Z"/></svg>';
    const ana = kutu.parentElement; ana.querySelectorAll(":scope > .k3u").forEach(e => e.remove());
    const EU = document.createElement("div"); EU.className = "k3u"; EU.hidden = true; ana.insertBefore(EU, kutu.nextSibling);
    EU.innerHTML = `<svg viewBox="0 0 ${W} ${H}"><path d="M300 505H490V566H548"/><circle cx="550" cy="566" r="7"/></svg><div style="left:${304 / W * 100}%;top:${505 / H * 100}%"></div>`;
    // garaj kapisinin yazisi kapinin altinda (Mert 2026-12-29)
    const GU = document.createElement("div"); GU.className = "k3u k3gu"; GU.hidden = true; ana.insertBefore(GU, EU.nextSibling);
    GU.innerHTML = `<svg viewBox="0 0 ${W} ${H}"><path d="M556 1530V1640"/><circle cx="556" cy="1528" r="7"/></svg><div style="left:${556 / W * 100}%;top:${1640 / H * 100}%"></div>`;
    const saat = t => { const z = new Date(t * 1000), i = n => ("0" + n).slice(-2); return i(z.getHours()) + ":" + i(z.getMinutes()); };
    const kapiYazi = (ad, acik, t) => {   // acik: true / false / null (kamera secemiyor)
      const z = t && new Date(t * 1000), iki = n => ("0" + n).slice(-2), gun = z && Math.round((new Date().setHours(0, 0, 0, 0) - new Date(z).setHours(0, 0, 0, 0)) / 864e5);
      return (acik ? `<b>${ad} açık</b>` : ad + (acik === false ? " kapalı" : "")) + (z ? `<small>${acik ? "açıldı" : "son açılma"} ${gun < 1 ? "" : gun === 1 ? "dün " : z.getDate() + " " + z.toLocaleDateString("tr-TR", { month: "short" }) + " "}${iki(z.getHours())}:${iki(z.getMinutes())}</small>` : "");
    };
    const euYer = () => [EU, GU].forEach(e => { e.style.left = kutu.offsetLeft + "px"; e.style.top = kutu.offsetTop + "px"; e.style.width = kutu.offsetWidth + "px"; e.style.height = kutu.offsetHeight + "px"; });
    window.addEventListener("resize", euYer);
    const kutuSvg = document.createElement("div"); kutu.appendChild(kutuSvg);
    let h = `<svg viewBox="0 0 ${W} ${H}"><defs>` + Object.keys(RENK).map(r => `<radialGradient id="k3${r}" cx=".36" cy=".32" r=".75"><stop offset="0" stop-color="${RENK[r][0]}"/><stop offset=".45" stop-color="${RENK[r][1]}"/><stop offset="1" stop-color="${RENK[r][2]}"/></radialGradient>`
      + `<radialGradient id="k3h${r}"><stop offset="0" stop-color="${RENK[r][1]}" stop-opacity=".75"/><stop offset=".4" stop-color="${RENK[r][1]}" stop-opacity=".25"/><stop offset="1" stop-color="${RENK[r][1]}" stop-opacity="0"/></radialGradient>`).join("") + "</defs>";
    for (const ad in SIG) h += `<g data-s="${ad}"><circle class="k3hale" cx="${SIG[ad][0]}" cy="${SIG[ad][1]}" r="34"/><circle class="k3top" cx="${SIG[ad][0]}" cy="${SIG[ad][1]}" r="9.5"/></g>`;
    kutuSvg.innerHTML = h + "</svg>";
    // dokunma: parmagin altindaki en yakin hedef (kucuk ekranda en az 24 px)
    const hedef = [], ek = (o, ad, x, y, r) => { if (olay[o]) hedef.push([o, ad, x, y, r]); };
    [[460, 1490], [580, 1470], [700, 1445]].forEach(p => ek("kapi", "", p[0], p[1], 85)); ek("yaya", "", 840, 1420, 85);
    for (const z in SU) for (const F of SU[z]) { const p = pr(F.x, F.y, F.h * .7); ek("su", z, p[0], p[1], z === "musluk" ? 30 : 55); }
    ek("bilgi", "kuyu", 868, 625, 48); ek("bilgi", "depo", 1083, 525, 46); ek("bilgi", "hidrofor", 1023, 572, 34);
    for (const ad in HIT) for (const p of HIT[ad]) if (DOKUNMAZ.includes(ad)) hedef.push(["", ad, p[0], p[1], HR[ad]]); else ek("lamba", ad, p[0], p[1], HR[ad]);
    kutuSvg.firstChild.onclick = v => {
      const b = kutu.getBoundingClientRect(), k = W / b.width, x = (v.clientX - b.left) * k, y = (v.clientY - b.top) * k; let en = null, ep = 1e9;
      for (const q of hedef) { const d = Math.hypot(q[2] - x, q[3] - y), l = Math.max(q[4], 24 * k); if (d < l && d / l < ep) { ep = d / l; en = q; } }
      if (en) { v.stopPropagation(); if (en[0]) olay[en[0]](en[1]); }
    };

    const res = {}, getir = ad => { if (!res[ad]) { const i = res[ad] = new Image(); i.onload = () => { i.hazir = true; kapiCiz(); }; i.src = url(UZ(ad)); } return res[ad]; };
    let D = { lamba: {}, su: {} }, mod = "", guc = {}, t0 = { kapi: 0, yaya: 0 }, zaman = null;
    const evre = ne => { const t = Date.now() - t0[ne], [a, b, k] = HAREKET[ne]; return !t0[ne] || t > a + b + k ? "" : t < a ? "Açılıyor…" : t < a + b ? "Açık" : "Kapanıyor…"; };
    const oran0 = ne => { const t = Date.now() - t0[ne], [a, b, k] = HAREKET[ne]; return !evre(ne) ? 0 : t < a ? yum(t / a) : t < a + b ? 1 : yum(1 - (t - a - b) / k); };
    // Mert 2026-12-29: garaj kapisi kumes kamerasinin gordugu gibi durur. Tusa basinca kamera gorene kadar bilinen sureyle oynar.
    let gk = null, gt = 0;
    const kam = () => (D.arac && D.arac.kapi) || {}, gHedef = () => kam().acik === true ? 1 : oran0("kapi");
    const gAdim = () => { const n = Date.now(), h = gHedef(), v = (n - gt) / 5000; gt = n; if (gk === null) gk = h; else gk += Math.max(-v, Math.min(v, h - gk)); };
    const oran = ne => ne === "kapi" ? gk || 0 : oran0(ne);
    function kapiCiz() {
      if (!mod) return;
      if (boru) boruYap(0);
      const c = kap.getContext("2d"), a = getir(mod + "_kapi"), b = getir(mod + "_yaya"), d = getir(mod + "_on");
      c.setTransform(1, 0, 0, 1, 0, 0); c.clearRect(0, 0, kap.width, kap.height); c.setTransform(KO, 0, 0, KO, -KB[0] * KO, -KB[1] * KO);
      const k = oran("kapi"), dx = 3.4 * k, g = dx * .0975 - .1 * Math.min(1, k * 8), y = oran("yaya") * 1.35, m = -3.46;
      if (k > .02) {   // acikken kapinin yeri saydam kirmizi
        const L = [[-7.4, 0], [-3.9, 0], [-3.9, 1.55], [-7.4, 1.55]].map(p => pr(p[0], duvar(p[0]) - .12, p[1]));
        c.globalAlpha = Math.min(1, k * 2); c.fillStyle = "rgba(240,58,46,.42)"; c.strokeStyle = "rgba(240,58,46,.9)"; c.lineWidth = 4;
        c.beginPath(); L.forEach((p, i) => i ? c.lineTo(p[0], p[1]) : c.moveTo(p[0], p[1])); c.closePath(); c.fill(); c.stroke(); c.globalAlpha = 1;
      }
      if (a.hazir) levha(c, a, META[mod + "_kapi"], -7.45, -3.85, k ? 24 : 12, x => duvar(x) - .12, x => [x + dx, duvar(x) - .12 + g], 1.7);
      if (b.hazir) levha(c, b, META[mod + "_yaya"], -3.5, -2.57, 8, duvar, x => [m + (x - m) * Math.cos(y), duvar(m) + (x - m) * (.0975 * Math.cos(y) - Math.sin(y))], 1.55);
      if (d.hazir) { const q = META[mod + "_on"]; c.globalCompositeOperation = "destination-out"; c.drawImage(d, q[0], q[1], q[2], q[3]); c.globalCompositeOperation = "source-over"; }   // direk ve duvar kapinin onunde
    }
    // tek zamanlayici: sadece su akarken ya da kapi oynarken calisir (eski tablet yorulmasin)
    function adim() {
      if (!kutu.isConnected || !kutu.offsetParent || document.hidden) { zaman = setTimeout(adim, 1000); return; }
      const t = performance.now() / 1000, c = su.getContext("2d"); let is = false, akan = false;
      c.setTransform(1, 0, 0, 1, 0, 0); c.clearRect(0, 0, su.width, su.height); c.setTransform(SO, 0, 0, SO, -SB[0] * SO, -SB[1] * SO); c.lineCap = "round";
      for (const z in SU) {
        guc[z] = Math.max(0, Math.min(1, (guc[z] || 0) + (D.su[z] && (!boru || !BORU[z] || dolu[z] >= 1) ? .09 : -.12)));
        if (guc[z] > .02) { akan = true; for (const F of SU[z]) suCiz(c, F, t, guc[z], mod === "n"); }
      }
      if (boru) {   // su once boruyu doldurur, kapaninca bosalir
        let oynar = false;
        for (const z in BORU) { const e = dolu[z] || 0; dolu[z] = Math.max(0, Math.min(1, e + (D.su[z] ? .02 : -.04))); if (e || dolu[z]) oynar = true; }
        if (oynar) { akan = true; boruYap(t); }
      }
      const oyna = !!(evre("kapi") || evre("yaya")) || Math.abs(gHedef() - gk) > .001;
      if (oyna || adim.son) { adim.son = oyna; gAdim(); kapiCiz(); is = true; if (olay.evre) olay.evre(evre("kapi"), evre("yaya")); }
      zaman = akan || is ? setTimeout(adim, boru ? 50 : 80) : null;
    }
    /* ---- arabalar ve insanlar ---- */
    function aracCiz() {
      const a = D.arac, R = a && a.arac, m = mod;
      const koy = (e, ad) => { if (!ad) { e.classList.remove("on"); return; } const u = url(ad + ".webp"); if (e.dataset.u !== u) { e.dataset.u = u; pct(e, META[ad]); e.onload = () => e.classList.toggle("on", e.dataset.u === u && !!e.dataset.ac); e.src = u; } else if (e.complete && e.naturalWidth) e.classList.add("on"); };
      // Mert 2026-12-29: 4 arabaya kadar. ic: evin yanindakinin ilerisi, kapi: sokak kapisinin dibi (o doluysa "uzak" biraz ileri kayar)
      // mert: onun arabasi (gri), abla / beyaz (babaninki) ornekten taninir, gri: rengi belli olmayan
      const kimde = (a && a.arac_ad) || {}, res = (r, y, yer) => r ? `${m}_${r === "beyaz" ? (kimde[yer] === "abla" ? "abla" : "beyaz") : r === "gri" ? "mert" : "gri"}_${y}` : "";
      const hedef = R ? { bos: R.yakin !== "belirsiz" || R.ic ? m + "_bos" : "", ic: res(R.ic, "s1", "ic"), yakin: R.yakin !== "belirsiz" || R.ic ? res(R.yakin, "yakin", "yakin") : "", uzak: res(R.uzak, R.kapi ? "s3" : "uzak", "uzak"), kapi: res(R.kapi, "s4", "kapi") } : { bos: META[m + "_bos"] ? m + "_bos" : "" };   // bilgi yokken arabasiz
      for (const y in AR) { AR[y].dataset.ac = hedef[y] ? "1" : ""; koy(AR[y], hedef[y]); }
      AR.uzak.classList.toggle("lam", D.lamba.yol === true); AR.kapi.classList.toggle("lam", D.lamba.yol === true); AR.ic.classList.toggle("lam", D.lamba.yol === true || D.lamba.pveranda === true); AR.yakin.classList.toggle("lam", D.lamba.yol === true || D.lamba.pveranda === true);
      const YE = { ic: [118, 640], yakin: R && R.ic ? [292, 742] : [272, 690], uzak: R && R.kapi ? [470, 1002] : [495, 1328], kapi: [500, 1238] }, var_ = {};
      for (const y of ["yakin", "uzak", "ic", "kapi"]) { const c = R && R[y], kim = a && a.arac_ad, ad = c && (c === "beyaz" && kim ? { abla: "Abla", baba: "Baba" }[kim[y]] || "Beyaz araba" : !var_[c] && (olay.aracAd || {})[c] || "Araba"); var_[c] = 1; AE[y].hidden = !c; if (c) { AE[y].textContent = ad; AE[y].style.left = YE[y][0] / W * 100 + "%"; AE[y].style.top = YE[y][1] / H * 100 + "%"; } }
    }
    function kisiAdim() {
      kisiZ = null; if (!kutu.isConnected || !kutu.offsetParent || document.hidden) { kisiZ = setTimeout(kisiAdim, 1000); return; }
      const L = Object.values(kisiler), img = getir(mod + "_kisi"), c = kis.getContext("2d"), t = performance.now() / 1000; let yuru = false;
      c.setTransform(1, 0, 0, 1, 0, 0); c.clearRect(0, 0, kis.width, kis.height);
      if (!L.length) { KE.hidden = true; return; }
      c.setTransform(KK, 0, 0, KK, -KC[0] * KK, -KC[1] * KK); c.imageSmoothingQuality = "high";
      L.sort((a, b) => a.y - b.y).forEach(p => {
        const dx = p.hx - p.x, dy = p.hy - p.y, u = Math.hypot(dx, dy), v = Math.min(u, Math.max(1.1, u / 4) * .066);
        if (u > .12) {
          p.x += dx / u * v; p.y += dy / u * v; p.yol += v; yuru = true;
          const a = Math.atan2(-(s2 * dx + c2 * dy), c2 * dx - s2 * dy), e = Math.atan2(Math.sin(a - p.a), Math.cos(a - p.a)); p.a += e * .25;
        }
        const q = pr(p.x, p.y, 0), BOY = .95, m = q[2] * BOY; p.ekr = q;
        for (const j of [0, .5]) { const z = (t * .5 + j) % 1; c.strokeStyle = `rgba(${mod === "n" ? "110,240,225" : "255,255,255"},${.8 * (1 - z)})`; c.lineWidth = 3; c.beginPath(); c.ellipse(q[0], q[1], m * (.3 + .7 * z), m * (.3 + .7 * z) * .47, 0, 0, 7); c.stroke(); }
        if (!img.hazir) return;
        const sw = img.naturalWidth / 8, sh = img.naturalHeight / 16, h = ((Math.round(p.a / (Math.PI / 8)) % 16) + 16) % 16, f = u > .12 ? Math.floor(p.yol / (1.45 * BOY) * 8) % 8 : 2, o = m / 101.5;
        c.drawImage(img, f * sw, h * sh, sw, sh, q[0] - 99 * o, q[1] - 206.4 * o, 198 * o, 264 * o);
      });
      c.globalCompositeOperation = "destination-out"; const on = getir(mod + "_on"), cd = getir("cardak"), a = META[mod + "_on"], b = META.cardak;
      if (on.hazir) c.drawImage(on, a[0], a[1], a[2], a[3]); if (cd.hazir) c.drawImage(cd, b[0], b[1], b[2], b[3]); c.globalCompositeOperation = "source-over";
      const ilk = L[L.length - 1].ekr; KE.hidden = false; KE.textContent = L.length + " kişi"; KE.style.left = ilk[0] / W * 100 + "%"; KE.style.top = (ilk[1] + ilk[2] * .55) / H * 100 + "%";
      kisiZ = setTimeout(kisiAdim, yuru ? 66 : 120);
    }
    function kisiCiz() {
      if (!kis || !mod) return;
      const yeni = {}; ((D.arac || {}).kisi || []).forEach(([no, x, y]) => { const e = kisiler[no]; yeni[no] = e ? Object.assign(e, { hx: x, hy: y }) : { x, y, hx: x, hy: y, a: -Math.PI / 2, yol: 0 }; });
      const once = Object.keys(kisiler).length; kisiler = yeni; if ((once || Object.keys(yeni).length) && !kisiZ) kisiAdim();
    }
    const baslat = () => { if (!zaman) zaman = setTimeout(adim, 0); };
    return {
      evre,
      oynat(ne, t) { t0[ne] = t === undefined ? Date.now() : t; if (evre(ne)) baslat(); },
      // d: {gece, lamba:{ad:true|false|null}, su:{ad:bool}, kuyu, depo, hazir, calisiyor: true|false|null}
      ciz(d) {
        D = d; const m = d.gece ? "n" : "d";
        if (m !== mod) {
          mod = m; kutu.classList.toggle("gece", d.gece); taban.src = url(m + ".jpg");
          for (const ad in isik) { isik[ad].removeAttribute("src"); isik[ad].classList.remove("on"); pct(isik[ad], META[m + "_" + ad]); }
          kapiCiz();
        }
        aracCiz();
        if (gk === null) { gAdim(); kapiCiz(); } else if (gHedef() !== gk) { if (!adim.son) gt = Date.now(); adim.son = true; baslat(); }
        const gz = kam().t; GU.hidden = !(kam().acik !== undefined && (gz || kam().acik !== null)); if (!GU.hidden) { GU.lastChild.innerHTML = kapiYazi("Garaj kapısı", kam().acik, gz) + (kam().bak ? `<small>${saat(kam().bak)} bakıldı</small>` : ""); euYer(); }
        const ek = d.evkapi === true || d.evkapi === false; EK.hidden = d.evkapi !== true; EU.hidden = !ek;   // true: acik, false: kapali, digeri: bilinmiyor
        if (ek) { EU.lastChild.innerHTML = kapiYazi("Kapı", d.evkapi, d.evkapi_t); euYer(); }
        for (const ad in isik) { const a = d.lamba[ad] === true; const b = ARABALI.test(ad) && AR.bos.dataset.ac ? "_b" : ""; if (a && isik[ad].dataset.b !== m + b) { isik[ad].dataset.b = m + b; isik[ad].src = url(m + "_" + ad + b + ".jpg"); } isik[ad].classList.toggle("on", a); }
        const S = { kuyu: [d.kuyu, "yesil", "kirmizi", 1], depo: [d.depo, "yesil", "kirmizi", 0], hazir: [d.hazir, "turuncu", "sonuk", 0], calisiyor: [d.calisiyor, "yesil", "sonuk", 1] };
        for (const ad in S) {
          const [v, a, b, y] = S[ad], r = v === true ? a : v === false ? b : "sonuk", g = kutuSvg.querySelector(`[data-s="${ad}"]`);
          g.lastChild.setAttribute("fill", `url(#k3${r})`); g.firstChild.setAttribute("fill", r === "sonuk" ? "none" : `url(#k3h${r})`); g.setAttribute("class", v === true && y ? "yan" : "");
        }
        kisiCiz();
        if (Object.keys(SU).some(z => D.su[z] || guc[z] > .02)) baslat();
      },
    };
  };
  window.koy3dGece = function () {
    const g = new URLSearchParams(location.search).get("gece"); if (g === "1" || g === "0") return g === "1";   // Luleburgaz gun dogumu / batimi, +-5 dk
    const n = new Date(), r = Math.PI / 180, day = Math.floor((Date.UTC(n.getFullYear(), n.getMonth(), n.getDate()) - Date.UTC(n.getFullYear(), 0, 0)) / 864e5);
    const dec = 23.44 * r * Math.sin(2 * Math.PI * (284 + day) / 365), ha = Math.acos((Math.sin(-.833 * r) - Math.sin(41.4 * r) * Math.sin(dec)) / (Math.cos(41.4 * r) * Math.cos(dec))) / r;
    const B = 2 * Math.PI * (day - 81) / 364, oglen = 720 - 4 * 27.36 - (9.87 * Math.sin(2 * B) - 7.53 * Math.cos(B) - 1.5 * Math.sin(B)) - n.getTimezoneOffset(), m = n.getHours() * 60 + n.getMinutes();
    return m < oglen - 4 * ha || m > oglen + 4 * ha;
  };
})();
