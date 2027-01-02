// Burgaz evi, donen 3D model. Isiklar onceden hesaplandi (her lamba ayri bir isik haritasi), telefon sadece toplar.
// kur(kutu, {adres: ad -> dosya adresi, lambalar: {ad: katsayi}}) -> {lamba(ad, 0-1), gun(0-1), uc(x, y, z, uzaklik), ekran(x, y, z), ...}
async function ev3dKur(kutu, sec) {
  const T = THREE, yer0 = sec.yer || 0, alan = sec.alan || 9, adres = sec.adres || (u => u), ilerle = sec.ilerle || (() => {});
  const al = async u => { const r = await fetch(adres(u)); if (!r.ok) throw new Error("Model inmedi"); return r.arrayBuffer(); };
  const b = await al("ev.bin"); ilerle(.3);
  const hn = new DataView(b).getUint32(0, true), h = JSON.parse(new TextDecoder().decode(new Uint8Array(b, 4, hn)));
  let o = 4 + hn; const oku = (S, n) => { const a = new S(b, o, n); o += a.byteLength; return a; };
  const ix = oku(Uint32Array, h.i), uv = oku(Float32Array, h.n * 2), pos = oku(Uint16Array, h.n * 4), lm = oku(Uint16Array, h.n * 2), renk = oku(Uint8Array, h.n * 4);
  const r = new T.WebGLRenderer({ antialias: true, alpha: true, powerPreference: "high-performance" });
  r.setPixelRatio(Math.min(devicePixelRatio || 1, 2)); r.setClearColor(0, 0); kutu.appendChild(r.domElement);
  const sahne = new T.Scene(), kam = new T.PerspectiveCamera(32, 1, .3, 120), ev = new T.Group(); sahne.add(ev);
  ev.rotation.x = -Math.PI / 2; ev.position.set(-6.03, 0, 7.75);      // plan (x, y, yukseklik) -> sahne
  const dok = new T.TextureLoader(); let inen = 0;
  const resim = (u, tekrar) => new Promise((ok, no) => dok.load(adres(u), t => { if (tekrar) t.wrapS = t.wrapT = T.RepeatWrapping; t.anisotropy = tekrar ? 4 : 2; ilerle(.3 + .7 * ++inen / say); ok(t); }, undefined, () => no(new Error("Resim inmedi"))));
  const LAMBA = Object.keys(sec.lambalar), dokular = h.g.map(g => g[0]).filter(Boolean), say = LAMBA.length + dokular.length;
  const [L, D] = await Promise.all([Promise.all(LAMBA.map(k => resim("lm_" + k + ".jpg"))), Promise.all(dokular.map(k => resim(k + ".jpg", true)))]);
  const g = new T.BufferGeometry(), ib = (a, n, norm, st) => st ? new T.InterleavedBufferAttribute(new T.InterleavedBuffer(a, st), n, 0, norm) : new T.BufferAttribute(a, n, norm);
  g.setIndex(new T.BufferAttribute(ix, 1)); g.setAttribute("position", ib(pos, 3, false, 4)); g.setAttribute("uv", ib(uv, 2)); g.setAttribute("lm", ib(lm, 2, true)); g.setAttribute("renk", ib(renk, 4, true));
  g.boundingSphere = new T.Sphere(new T.Vector3(6, 7.8, 0), 14);
  const guc = { value: LAMBA.map(() => 0) }, isik = { value: L };
  const mal = t => new T.ShaderMaterial({ uniforms: { guc, isik, dok: { value: t }, poz: { value: 1.12 }, sifir: { value: new T.Vector3(...h.min) } }, defines: t ? { DOKU: 1 } : {}, side: T.DoubleSide,
    vertexShader: `attribute vec2 lm; attribute vec4 renk; uniform vec3 sifir; varying vec2 vL, vU; varying vec3 vR; varying float vZ; void main() { vZ = position.z / ${h.ol}. + sifir.z; vL = lm; vU = uv; vR = pow(renk.rgb, vec3(2.2)); gl_Position = projectionMatrix * modelViewMatrix * vec4(position / ${h.ol}. + sifir, 1.); }`,
    fragmentShader: `uniform sampler2D isik[${LAMBA.length}]; uniform float guc[${LAMBA.length}]; uniform sampler2D dok; uniform float poz; varying vec2 vL, vU; varying vec3 vR; varying float vZ;
      vec3 a(vec3 c) { return c * c * (c * .2 + .8); }
      void main() { vec3 r = vR; 
      #ifdef DOKU
        r *= pow(texture2D(dok, vU).rgb, vec3(2.2));
      #endif
        vec3 t = vec3(0.); ${LAMBA.map((_, i) => `t += a(texture2D(isik[${i}], vL).rgb) * guc[${i}];`).join(" ")}
        t *= smoothstep(${(yer0 - .04).toFixed(3)}, ${(yer0 - .008).toFixed(3)}, vZ); vec3 c = r * t * poz; c = c * (1. + c * .12) / (1. + c * .55) * 1.28; gl_FragColor = vec4(pow(clamp(c, 0., 1.), vec3(1. / 2.2)), 1.); }` });
  let bas = 0; const M = []; let di = 0;
  h.g.forEach(([ad, n], i) => { g.addGroup(bas, n, i); bas += n; M.push(mal(ad ? D[di++] : null)); });
  const ag = new T.Mesh(g, M); ag.frustumCulled = false; ev.add(ag);
  // dus cami
  const cg = new T.BufferGeometry(); cg.setAttribute("position", new T.BufferAttribute(new Float32Array(sec.cam.flat()), 3));
  ev.add(new T.Mesh(cg, new T.MeshBasicMaterial({ color: 0xbfe0ee, transparent: true, opacity: .1, depthWrite: false, side: T.DoubleSide })));
  // evin yere dusen golgesi
  const gc = document.createElement("canvas"); gc.width = gc.height = 256; const c = gc.getContext("2d"), cz = p => { c.beginPath(); p.forEach(q => c.lineTo((q[0] / 100 + 4) * 12.5, (q[1] / 100 + 2.2) * 12.5)); c.fill(); };
  c.filter = "blur(9px)"; c.fillStyle = "#000"; [...h.plan.duvar, ...h.plan.parapet, ...Object.values(h.plan.zemin)].forEach(cz);
  const gt = new T.CanvasTexture(gc), yer = new T.Mesh(new T.PlaneGeometry(20.48, 20.48), new T.MeshBasicMaterial({ map: gt, transparent: true, opacity: .5, depthWrite: false }));
  gt.flipY = false; yer.position.set(6.24, 8.04, -.09); if (!yer0) ev.add(yer);      // bahceli modelde golge zaten haritada
  // kamera
  const k = new T.OrbitControls(kam, r.domElement); Object.assign(k, { enableDamping: true, dampingFactor: .09, rotateSpeed: .75, zoomSpeed: .9, screenSpacePanning: false, minDistance: 3.2, maxDistance: 62, minPolarAngle: .05, maxPolarAngle: 1.32 });
  const S = (x, y, z) => new T.Vector3(x - 6.03, z, 7.75 - y); let uc = null, kir = true, W = 1, H = 1, alt = 0;
  function boy() { W = kutu.clientWidth; H = kutu.clientHeight; r.setSize(W, H); kam.aspect = W / H; kam.setViewOffset(W, H, 0, alt / 2, W, H); kam.updateProjectionMatrix(); kir = true; }
  new ResizeObserver(boy).observe(kutu); boy();
  function git(hedef, yon, uzak, sn) {
    const p1 = hedef.clone().add(new T.Vector3().setFromSpherical(new T.Spherical(uzak, yon[1], yon[0])));
    if (!sn) { kam.position.copy(p1); k.target.copy(hedef); uc = null; kir = true; return; }
    const s0 = new T.Spherical().setFromVector3(kam.position.clone().sub(k.target)); let da = yon[0] - s0.theta; da -= Math.round(da / 6.28318) * 6.28318;
    uc = { t: 0, sn, h0: k.target.clone(), h1: hedef, s0, da, f1: yon[1], u1: uzak };
  }
  k.addEventListener("change", () => { kir = true; }); k.addEventListener("start", () => { uc = null; if (sec.tut) sec.tut(); });
  let once = 0, hedefG = LAMBA.map(() => 0);
  (function don(t) {
    requestAnimationFrame(don); if (document.hidden) return; const dt = Math.min(.05, (t - once) / 1000 || 0); once = t;
    if (uc) { uc.t = Math.min(1, uc.t + dt / uc.sn); const e = uc.t < .5 ? 4 * uc.t ** 3 : 1 - (-2 * uc.t + 2) ** 3 / 2; k.target.lerpVectors(uc.h0, uc.h1, e);
      const s = new T.Spherical(uc.s0.radius * Math.pow(uc.u1 / uc.s0.radius, e), uc.s0.phi + (uc.f1 - uc.s0.phi) * e, uc.s0.theta + uc.da * e); kam.position.copy(k.target).add(new T.Vector3().setFromSpherical(s)); if (uc.t === 1) uc = null; kir = true; }
    guc.value.forEach((v, i) => { const d = hedefG[i] - v; if (Math.abs(d) > .002) { guc.value[i] = v + d * Math.min(1, dt * 7); kir = true; } else guc.value[i] = hedefG[i]; });
    k.update(); k.target.y = Math.max(0, Math.min(1.2, k.target.y)); k.target.x = Math.max(-7, Math.min(7, k.target.x)); k.target.z = Math.max(-alan, Math.min(9, k.target.z));
    if (kir) { kir = false; r.render(sahne, kam); if (sec.cizildi) sec.cizildi(); }
  })(0);
  const yy = new T.Vector3(), isn = new T.Raycaster(), yuz = new T.Plane(new T.Vector3(0, 1, 0), -.1);
  const icinde = (p, x, y) => { let v = false; for (let i = 0, j = p.length - 1; i < p.length; j = i++) if ((p[i][1] > y) !== (p[j][1] > y) && x < (p[j][0] - p[i][0]) * (y - p[i][1]) / (p[j][1] - p[i][1]) + p[i][0]) v = !v; return v; };
  // dokunma: kaydirma degilse hangi oda
  let bs = null; r.domElement.addEventListener("pointerdown", e => { bs = e.isPrimary ? [e.clientX, e.clientY, e.timeStamp] : null; });
  r.domElement.addEventListener("pointerup", e => { if (!bs || Math.hypot(e.clientX - bs[0], e.clientY - bs[1]) > 9 || e.timeStamp - bs[2] > 450) return; const q = kutu.getBoundingClientRect();
    isn.setFromCamera(new T.Vector2((e.clientX - q.left) / W * 2 - 1, 1 - (e.clientY - q.top) / H * 2), kam); const p = isn.ray.intersectPlane(yuz, yy); if (!p) return; const x = (p.x + 6.03) * 100, y = (7.75 - p.z) * 100;
    const od = Object.entries(h.plan.zemin).find(([, v]) => icinde(v, x, y)); if (sec.oda) sec.oda(od ? od[0] : null); });
  return { plan: h.plan, lamba: (ad, v) => { const i = LAMBA.indexOf(ad); if (i >= 0) hedefG[i] = v * sec.lambalar[ad]; kir = true; },
    git: (x, y, yon, uzak, sn) => git(S(x, y, 0), yon, uzak, sn), sigdir: (a, d) => { const t = Math.tan(kam.fov * Math.PI / 360), h2 = Math.max(.4, (H - alt) / H); return Math.max(a / 2 / (t * W / H), d / 2 / (t * h2)); },
    alt: v => { alt = v; boy(); }, yon: () => k.getAzimuthalAngle(), uzak: () => kam.position.distanceTo(k.target), ekran: (x, y, z) => { yy.copy(S(x, y, z)).project(kam); return [(yy.x + 1) / 2 * W, (1 - yy.y) / 2 * H, yy.z < 1]; } };
}
