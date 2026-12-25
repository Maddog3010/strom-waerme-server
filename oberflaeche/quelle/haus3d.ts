// @ts-nocheck
// Das Haus mit der Sonnenbahn. Wird erst geladen, wenn jemand „Fassade“ öffnet, und zeichnet nur, wenn sich etwas bewegt.
import * as T from "three";
import { RoundedBoxGeometry } from "three/examples/jsm/geometries/RoundedBoxGeometry.js";
import { RoomEnvironment } from "three/examples/jsm/environments/RoomEnvironment.js";
import { sonnenstand, trifft } from "./sonne.js";
const G = Math.PI / 180, NAME = { 0: "N", 90: "O", 180: "S", 270: "W" };
const dir = (h, a) => new T.Vector3(Math.sin(a * G) * Math.cos(h * G), Math.sin(h * G), -Math.cos(a * G) * Math.cos(h * G));
export const uhr = (m) => `${String(Math.floor(m / 60)).padStart(2, "0")}:${String(Math.floor(m % 60)).padStart(2, "0")}`;

export class Haus {
  /** d: { ort, von, haus: {dreh, weg}, solar, fenster: [{id, seite, name, etage, tuer, zu}], markisen: [{seite, p}] } */
  constructor(el, o) {
    this.el = el; this.hell = !!o.hell; this.ruhig = !!o.ruhig; this.seite = o.seite; this.min = o.min; this.d = o.d; this.punkte = [];
    const r = this.r = new T.WebGLRenderer({ antialias: true, alpha: true, powerPreference: "low-power" });
    r.shadowMap.enabled = true; r.shadowMap.type = T.PCFSoftShadowMap; r.toneMapping = T.ACESFilmicToneMapping; r.toneMappingExposure = this.hell ? 1 : 1.12;
    el.append(r.domElement); this.lab = document.createElement("div"); this.lab.className = "schilder"; el.append(this.lab);
    const s = this.s = new T.Scene(); this.cam = new T.PerspectiveCamera(20, 1, 1, 200);
    const pm = new T.PMREMGenerator(r), raum = new RoomEnvironment(); this.umg = pm.fromScene(raum, .04); s.environment = this.umg.texture; s.environmentIntensity = this.hell ? .45 : .2; pm.dispose(); raum.dispose?.();
    s.add(this.himmel = new T.HemisphereLight(0x8fb4d8, 0x1a222c, .5));
    const l = this.licht = new T.DirectionalLight(0xffe2b0, 3); l.castShadow = true; l.shadow.mapSize.set(2048, 2048); l.shadow.radius = 5; l.shadow.bias = -.0004; l.shadow.normalBias = .03;
    Object.assign(l.shadow.camera, { left: -11, right: 11, top: 11, bottom: -11, near: 1, far: 50 }); s.add(l, l.target);
    for (const n of ["ringG", "hausG", "bahnG", "strahl"]) s.add(this[n] = new T.Group());
    this.gt = this.glut(); this.ring();
    s.add(this.sonne = new T.Mesh(new T.SphereGeometry(.34, 32, 24), new T.MeshBasicMaterial({ color: this.hell ? 0xffc21f : 0xfff1b8, toneMapped: false })));
    s.add(this.schein = new T.Sprite(new T.SpriteMaterial({ map: this.gt, color: this.hell ? 0xffb31a : 0xffd25e, blending: this.misch(), depthWrite: false, transparent: true }))); this.schein.scale.setScalar(4.6);
    this.sm = new T.MeshBasicMaterial({ vertexColors: true, transparent: true, blending: this.misch(), side: T.DoubleSide, depthWrite: false, toneMapped: false });
    this.wische(); r.domElement.addEventListener("webglcontextrestored", () => this.zeige());
    this.setze(o.d, true); this.az = this.blick(o.seite);
    this.ro = new ResizeObserver(() => this.passe()); this.ro.observe(el); this.passe();
  }
  weg() { cancelAnimationFrame(this.anim); this.ro.disconnect(); this.leere(this.s); this.umg.dispose(); this.gt.dispose(); this.lg?.dispose(); this.r.dispose(); this.r.forceContextLoss(); this.r.domElement.remove(); this.lab.remove(); }
  misch() { return this.hell ? T.NormalBlending : T.AdditiveBlending; }
  richtung(seite) { return seite + this.d.haus.dreh; }
  blick(seite) { return this.richtung(seite) + 38; }
  leere(g) { g.traverse((x) => { if (x.geometry !== this.lg) x.geometry?.dispose(); for (const m of [x.material ?? []].flat()) if (m !== this.sm) { if (m.map !== this.gt) m.map?.dispose(); m.dispose(); } }); g.clear(); }
  wische() {
    let x0 = null, a0 = 0; const e = this.r.domElement; e.style.touchAction = "pan-y";
    e.addEventListener("pointerdown", (v) => { x0 = v.clientX; a0 = this.az; cancelAnimationFrame(this.anim); e.setPointerCapture(v.pointerId); });
    e.addEventListener("pointermove", (v) => { if (x0 != null) { this.az = a0 + (v.clientX - x0) * .45; this.zeige(); } });
    for (const n of ["pointerup", "pointercancel"]) e.addEventListener(n, () => { x0 = null; });
  }

  // ---- Bausteine
  glut() { const c = document.createElement("canvas"); c.width = c.height = 256; const x = c.getContext("2d"), g = x.createRadialGradient(128, 128, 0, 128, 128, 128); g.addColorStop(0, "rgba(255,255,255,1)"); g.addColorStop(.16, "rgba(255,230,150,.75)"); g.addColorStop(.42, "rgba(255,200,80,.2)"); g.addColorStop(1, "rgba(255,190,60,0)"); x.fillStyle = g; x.fillRect(0, 0, 256, 256); return new T.CanvasTexture(c); }
  stoff(f, x = {}) { return new T.MeshStandardMaterial({ color: f, roughness: .82, metalness: .02, ...x }); }
  box(w, h, d, m, x, y, z, r = .03, p = this.hausG) { const k = new T.Mesh(r ? new RoundedBoxGeometry(w, h, d, 3, r) : new T.BoxGeometry(w, h, d), m); k.position.set(x, y, z); k.castShadow = k.receiveShadow = true; p.add(k); return k; }
  textur(w, h, f, rx, ry) { const c = document.createElement("canvas"); c.width = w; c.height = h; f(c.getContext("2d"), w, h); const t = new T.CanvasTexture(c); t.wrapS = t.wrapT = T.RepeatWrapping; t.repeat.set(rx, ry); t.colorSpace = T.SRGBColorSpace; t.anisotropy = 8; return t; }
  ring() {
    const H = this.hell, boden = new T.Mesh(new T.CircleGeometry(11.2, 96), this.stoff(H ? 0x8fb27f : 0x26343a, { roughness: 1 })); boden.rotation.x = -Math.PI / 2; boden.receiveShadow = true; this.ringG.add(boden);
    const m = new T.MeshBasicMaterial({ color: H ? 0x5b7082 : 0x7f97ad, transparent: true, opacity: .75, side: T.DoubleSide }), ring = new T.Mesh(new T.RingGeometry(10.55, 10.64, 128), m); ring.rotation.x = -Math.PI / 2; ring.position.y = .015; this.ringG.add(ring);
    for (let a = 0; a < 360; a += 15) { const g = a % 90 === 0, s = new T.Mesh(new T.PlaneGeometry(g ? .1 : .045, g ? .55 : .25), m); s.rotation.x = -Math.PI / 2; s.position.set(0, .02, -(10.6 - (g ? .28 : .13))); const q = new T.Group(); q.add(s); q.rotation.y = -a * G; this.ringG.add(q); }
    const laub = this.stoff(H ? 0x5f9a55 : 0x3b5f4c, { roughness: 1 }), stamm = this.stoff(0x5b4636); this.laub = laub;
    for (const [x, z, k] of [[-7.9, .9, .95], [7.9, -.7, 1.05], [.6, -7.8, .85]]) { const st = new T.Mesh(new T.CylinderGeometry(.1 * k, .15 * k, 1.5 * k, 10), stamm); st.position.set(x, .75 * k, z); st.castShadow = true; this.ringG.add(st); for (const [a, b, c, r] of [[0, 2.1, 0, .85], [.5, 1.75, .2, .6], [-.45, 1.8, -.2, .62], [.1, 1.7, -.5, .58], [-.1, 2.65, .1, .55]]) { const b1 = new T.Mesh(new T.IcosahedronGeometry(r * k, 4), laub); b1.position.set(x + a * k, b * k, z + c * k); b1.castShadow = b1.receiveShadow = true; this.ringG.add(b1); } }
  }

  // ---- Das Haus aus deinen Angaben
  setze(d, neu = false) {
    const bau = JSON.stringify([d.fenster.map((f) => [f.id, f.seite, f.name, f.etage, f.tuer]), d.markisen.map((m) => m.seite), d.solar, d.haus.dreh]), bahn = JSON.stringify([d.von, d.ort, d.haus]);
    this.d = d;
    if (bau !== this.alsBau) { this.alsBau = bau; this.baue(); }
    for (const f of this.fenster) if (f.id) { const q = d.fenster.find((x) => x.id === f.id); if (q) this.rollo(f, q.zu); }
    this.tuecher.forEach((t, i) => this.tuch(t, d.markisen[t.i]?.p ?? 0));
    if (bahn !== this.alsBahn || neu) { this.alsBahn = bahn; this.punkte = []; for (let m = 0; m <= 1440; m += 5) { const [h, a] = sonnenstand(d.ort.lat, d.ort.lon, d.von + m * 60); this.punkte.push([m, h, a]); } this.gr = null; if (!neu) this.bahn(); }
    if (!neu) this.zeige();
  }
  baue() {
    this.leere(this.hausG); this.fenster = []; this.tuecher = [];
    const H = this.hell, d = this.d, zwei = d.fenster.some((f) => f.etage), wh = zwei ? 5.75 : 3.1, k = zwei ? .84 : 1; this.wh = wh; this.hausG.rotation.y = -d.haus.dreh * G; this.hausG.scale.setScalar(k);
    const wand = this.stoff(H ? 0xf1ebe1 : 0xaeb8c4), sockel = this.stoff(H ? 0x9b958c : 0x59636f), weiss = this.weiss = this.stoff(H ? 0xffffff : 0xe3e8ee, { roughness: .5 }); this.lam = this.stoff(H ? 0xd8dde2 : 0xc3ccd6, { roughness: .45, metalness: .15 });
    const ziegel = this.textur(256, 256, (x, w, h) => { x.fillStyle = H ? "#8d5140" : "#56606c"; x.fillRect(0, 0, w, h); for (let r = 0; r < 8; r++) for (let c = 0; c < 9; c++) { const v = Math.sin(r * 12.9 + c % 8 * 78.2) * .5 + .5; x.fillStyle = H ? `rgb(${138 + v * 26},${76 + v * 14},${58 + v * 12})` : `rgb(${80 + v * 16},${90 + v * 16},${102 + v * 16})`; x.beginPath(); x.roundRect(c * 32 + (r % 2) * 16 - 15, r * 32 + 1, 30, 29, [0, 0, 10, 10]); x.fill(); } }, 4.6, 2.3), dach = this.stoff(0xffffff, { map: ziegel, roughness: .75 });
    this.koerper = [this.box(8, wh, 6, wand, 0, wh / 2 + .05, 0, .02)]; this.box(8.12, .34, 6.12, sockel, 0, .17, 0, .02);
    const gi = new T.Shape(); gi.moveTo(-3, 0); gi.lineTo(3, 0); gi.lineTo(0, 2.55); gi.closePath();
    const giebel = new T.Mesh(new T.ExtrudeGeometry(gi, { depth: 7.98, bevelEnabled: false }), wand); giebel.rotation.y = Math.PI / 2; giebel.position.set(-3.99, wh + .04, 0); giebel.castShadow = giebel.receiveShadow = true; this.hausG.add(giebel); this.koerper.push(giebel);
    const nei = Math.atan2(2.55, 3), lang = Math.hypot(2.55, 3) + .62;
    for (const v of [1, -1]) {
      const g = new T.Group(); g.position.set(0, wh + 2.69, 0); g.rotation.x = v * nei; this.hausG.add(g);
      this.koerper.push(this.box(8.9, .17, lang, dach, 0, 0, v * lang / 2, .02, g)); this.box(8.94, .1, .1, weiss, 0, -.03, v * lang, .02, g);
      if (v === 1 && d.solar) {
        const zelle = this.textur(128, 192, (x, w, h) => { x.fillStyle = "#0d1723"; x.fillRect(0, 0, w, h); x.strokeStyle = "rgba(140,170,205,.35)"; x.lineWidth = 1.5; for (let i = 0; i <= 6; i++) { x.beginPath(); x.moveTo(i * w / 6, 0); x.lineTo(i * w / 6, h); x.stroke(); } for (let i = 0; i <= 10; i++) { x.beginPath(); x.moveTo(0, i * h / 10); x.lineTo(w, i * h / 10); x.stroke(); } }, 1, 1), pv = this.stoff(0xffffff, { map: zelle, roughness: .5, metalness: .1, envMapIntensity: .5 }), ra = this.stoff(0xb9c4d0, { metalness: .6, roughness: .35 });
        for (let i = 0; i < 6; i++) for (let j = 0; j < 2; j++) { const x = -2.95 + i * 1.18, z = .98 + j * 1.6; this.box(1.12, .06, 1.52, ra, x, .13, z, .02, g); this.box(1.05, .07, 1.45, pv, x, .135, z, 0, g); }
      }
    }
    this.box(8.95, .16, .34, dach, 0, wh + 2.73, 0, .06); this.box(.62, 1.5, .62, sockel, 2.6, wh + 2.6, -1.1, .03); this.box(.74, .1, .74, weiss, 2.6, wh + 3.38, -1.1, .02);
    for (const se of [90, 180, 270, 0]) {
      const giebelseite = se % 180 === 90, breit = giebelseite ? 5.3 : 7.3, tiefe = giebelseite ? 4 : 3;
      for (const et of zwei ? [0, 1] : [0]) {
        const echt = d.fenster.filter((f) => f.seite === se && +f.etage === et), l = echt.length ? echt : Array.from({ length: giebelseite ? 2 : 3 }, () => ({}));
        const teile = l.map((f) => f.tuer && !et ? 1.6 : 1), sum = teile.reduce((a, b) => a + b, 0), eins = Math.min(2.1, breit / sum); let x = -eins * sum / 2;
        l.forEach((f, i) => { const w0 = eins * teile[i], tuer = !!f.tuer && !et, w = Math.min(tuer ? 2.1 : 1.2, w0 * .68), h = tuer ? 2.15 : 1.3; this.fensterBau(f, se, x + w0 / 2, tuer ? 1.32 : (et ? 4.35 : 1.75), w, h, tuer, tiefe); x += w0; });
      }
      if (giebelseite) this.fensterBau({}, se, 0, wh + 1, 1, 1.05, false, tiefe);
    }
    const da = new Set(), plaetze = d.markisen.map((m, i) => [m.seite, i]).filter(([s]) => s >= 0); const tuer = d.fenster.find((f) => f.tuer && !f.etage && f.seite >= 0);
    if (!plaetze.length && tuer) plaetze.push([tuer.seite, -1]);
    for (const [s, i] of plaetze) if (!da.has(s)) { da.add(s); this.terrasse(s, i); }
  }
  auf(se, x, y, tiefe) { const g = new T.Group(), a = -(se - 180) * G; g.rotation.y = a; g.position.set(Math.cos(a) * x + Math.sin(a) * tiefe, y, -Math.sin(a) * x + Math.cos(a) * tiefe); this.hausG.add(g); return g; }
  fensterBau(f, se, x, y, w, h, tuer, tiefe) {
    const g = this.auf(se, x, y, tiefe), weiss = this.weiss, glas = new T.MeshPhysicalMaterial({ color: this.hell ? 0x9ec4d8 : 0x2b3a48, roughness: .08, metalness: .1, clearcoat: 1, emissive: 0xffc27a, emissiveIntensity: 0 });
    this.box(w + .22, h + .22, .1, weiss, 0, 0, .03, .03, g); this.box(w, h, .06, glas, 0, 0, .07, 0, g); this.box(.07, h, .05, weiss, 0, 0, .11, .01, g); if (!tuer) this.box(w + .34, .07, .26, weiss, 0, -h / 2 - .13, .12, .02, g);
    if (f.id) { this.box(w + .26, .24, .24, weiss, 0, h / 2 + .19, .12, .04, g); for (const s of [-1, 1]) this.box(.06, h + .1, .13, weiss, s * (w / 2 + .06), 0, .13, .01, g); }
    const rahmen = new T.Mesh(new T.PlaneGeometry(w + .9, h + .9), new T.MeshBasicMaterial({ map: this.gt, color: 0xffc04d, transparent: true, opacity: 0, blending: this.misch(), depthWrite: false })); rahmen.position.z = .3; g.add(rahmen);
    const pan = new T.Group(); g.add(pan); this.fenster.push({ id: f.id, name: f.name, se, w, h, x, tuer, g, pan, glas, rahmen, zu: 0 });
  }
  rollo(f, zu) {
    if (f.zu === zu) return; f.zu = zu; f.pan.clear(); const n = Math.round((f.h + .04) / .098 * zu); if (!n) return;
    const m = new T.InstancedMesh(this.lg ??= new RoundedBoxGeometry(1, .088, .05, 2, .022), this.lam, n), q = new T.Matrix4(); for (let i = 0; i < n; i++) { q.makeScale(f.w, 1, 1).setPosition(0, f.h / 2 - i * .098 - .02, .15); m.setMatrixAt(i, q); } m.castShadow = m.receiveShadow = true; f.pan.add(m);
  }
  terrasse(se, i) {
    const tiefe = se % 180 === 90 ? 4 : 3, breit = tiefe === 4 ? 6 : 8, t = this.fenster.find((f) => f.se === se && f.tuer), x = Math.max(-breit / 2 + 2.3, Math.min(breit / 2 - 2.3, t?.x ?? -.6)), g = this.auf(se, x, 0, tiefe), H = this.hell;
    const holz = this.textur(256, 256, (c, w) => { for (let q = 0; q < 8; q++) { const v = (q * 37 % 11) * 2; c.fillStyle = H ? `rgb(${186 + v},${146 + v},${104 + v})` : `rgb(${128 + v},${100 + v},${74 + v})`; c.fillRect(0, q * 32, w, 31); c.fillStyle = "rgba(0,0,0,.4)"; c.fillRect(0, q * 32 + 30, w, 2); } }, 2, 1);
    this.box(4.6, .14, 2.7, this.stoff(0xffffff, { map: holz, roughness: .8 }), 0, .07, 1.45, .02, g);
    const moe = this.stoff(H ? 0x7a5a3c : 0x8b6a4a), kis = this.stoff(0x1f8a7c); this.box(1.3, .07, .8, moe, 0, .82, 1.7, .03, g); for (const [a, b] of [[-.55, -.3], [.55, -.3], [-.55, .3], [.55, .3]]) this.box(.07, .68, .07, moe, a, .47, 1.7 + b, .01, g);
    for (const s of [-1, 1]) { this.box(.5, .1, .5, kis, s * 1.12, .56, 1.7, .04, g); this.box(.09, .6, .5, kis, s * 1.36, .85, 1.7, .03, g); for (const q of [-.2, .2]) this.box(.05, .4, .05, moe, s * 1.12, .34, 1.7 + q, .01, g); }
    const platz = breit / 2 - x - 2.6, li = breit / 2 + x - 2.6, hx = platz > li ? 2.75 : -2.75 - Math.floor(Math.max(0, li) / .52) * .52; for (let q = 0; q <= Math.max(platz, li) / .52; q++) { const b = new T.Mesh(new T.IcosahedronGeometry(.42, 3), new T.MeshStandardMaterial({ color: this.laub.color, roughness: 1 })); b.position.set(hx + q * .52, .3, .62); b.scale.y = .85; b.castShadow = b.receiveShadow = true; g.add(b); }
    if (i < 0) return;
    const m = new T.Group(); m.position.set(0, 2.86, .06); g.add(m); this.box(3.5, .24, .26, this.weiss, 0, 0, .1, .06, m); const tu = new T.Group(); tu.rotation.x = .27; m.add(tu);
    const streif = this.textur(256, 32, (c, w, h) => { for (let q = 0; q < 8; q++) { c.fillStyle = q % 2 ? "#f3ece0" : "#e8772e"; c.fillRect(q * 32, 0, 32, h); } }, 1.6, 1);
    this.tuecher.push({ i, se, g: tu, p: -1, tuch: this.stoff(0xffffff, { map: streif, side: T.DoubleSide, roughness: .9 }), arm: this.stoff(0xcfd7df, { metalness: .5, roughness: .4 }) });
  }
  tuch(t, p) {
    if (t.p === p) return; t.p = p; t.g.traverse((x) => x.geometry?.dispose()); t.g.clear(); if (p < .03) return; const l = .1 + p * 2.6;
    this.box(3.4, .035, l, t.tuch, 0, .02, .16 + l / 2, 0, t.g); this.box(3.44, .13, .1, this.weiss, 0, -.02, .18 + l, .03, t.g); this.box(3.38, .24, .02, t.tuch, 0, -.17, .2 + l, 0, t.g);
    if (p > .1) for (const s of [-1, 1]) for (const [z, r] of [[.27, -1], [.76, 1]]) this.box(.06, .06, l * .56, t.arm, s * 1.32, -.1, .1 + l * z, .02, t.g).rotation.y = r * s * .3;
  }

  // ---- Die Sonnenbahn
  bahn() {
    this.leere(this.bahnG); const R = this.R = this.el.clientWidth < 560 ? 9.3 : 10.6, az = this.richtung(this.seite), ab = this.d.haus.weg[this.seite], oben = this.punkte.filter((p) => p[1] > -.6), v = (p) => dir(Math.max(0, p[1]), p[2]).multiplyScalar(R);
    this.ringG.scale.set(R / 10.6, 1, R / 10.6); this.gr = null; this.std = []; if (oben.length < 3) return;
    const neu = (g, m) => { const x = new T.Mesh(g, m); this.bahnG.add(x); return x; }, grund = (f, x = {}) => new T.MeshBasicMaterial({ color: f, toneMapped: false, ...x }), k = new T.CatmullRomCurve3(oben.map(v)), n = Math.round(k.getLength() / .3);
    const kug = new T.InstancedMesh(new T.SphereGeometry(.045, 10, 8), grund(this.hell ? 0xd98e12 : 0xffdf94, { transparent: true, opacity: .85 }), n), q = new T.Matrix4(); for (let i = 0; i < n; i++) { q.setPosition(k.getPointAt(i / (n - 1))); kug.setMatrixAt(i, q); } this.bahnG.add(kug);
    let st = []; const alle = []; for (const p of oben) if (trifft(p[1], p[2], az, ab)) st.push(p); else { if (st.length) alle.push(st); st = []; } if (st.length) alle.push(st);
    for (const a of alle) if (a.length > 2) {
      const c = new T.CatmullRomCurve3(a.map(v)); neu(new T.TubeGeometry(c, a.length * 2, .085, 12), grund(this.hell ? 0xf5a300 : 0xffbe2e)); neu(new T.TubeGeometry(c, a.length * 2, .24, 12), grund(0xffb020, { transparent: true, opacity: .16, blending: this.misch(), depthWrite: false }));
      const g = new T.BufferGeometry(), pos = [], idx = [], col = []; a.forEach((p, i) => { const o = v(p); pos.push(o.x, o.y, o.z, o.x, .02, o.z); col.push(1, .75, .25, .16, 1, .75, .25, 0); if (i) idx.push(2 * i - 2, 2 * i - 1, 2 * i, 2 * i - 1, 2 * i + 1, 2 * i); });
      g.setAttribute("position", new T.Float32BufferAttribute(pos, 3)); g.setAttribute("color", new T.Float32BufferAttribute(col, 4)); g.setIndex(idx); neu(g, new T.MeshBasicMaterial({ vertexColors: true, transparent: true, side: T.DoubleSide, depthWrite: false, toneMapped: false }));
    }
    this.std = oben.filter((p) => p[0] % 60 === 0 && p[1] > 1); for (const p of this.std) neu(new T.SphereGeometry(.105, 16, 12), grund(this.hell ? 0x9a5a00 : 0xffffff)).position.copy(v(p));
  }
  waehle(se) {
    this.seite = se; this.bahn(); cancelAnimationFrame(this.anim); let z = this.blick(se); while (z - this.az > 180) z -= 360; while (z - this.az < -180) z += 360;
    if (this.ruhig) { this.az = z; return this.zeige(); }
    const v = this.az, t0 = performance.now(), f = (t) => { const k = Math.min(1, Math.max(0, (t - t0) / 700)), e = k < .5 ? 2 * k * k : 1 - (2 - 2 * k) ** 2 / 2; this.az = v + (z - v) * e; this.zeige(); if (k < 1) this.anim = requestAnimationFrame(f); }; this.anim = requestAnimationFrame(f);
  }
  passe() { const w = this.el.clientWidth, h = this.el.clientHeight; if (!w || !h) return; this.r.setPixelRatio(Math.min(2, devicePixelRatio)); this.r.setSize(w, h); this.cam.aspect = w / h; this.bahn(); this.zeige(); }
  /** Kamera so weit weg, dass Kompass und höchste Sonnenbahn ins Bild passen, gleich ob hochkant oder quer. */
  rahme() {
    const c = this.cam, hoch = c.aspect < 1.25, el = (hoch ? 19 : 16) * G, a = this.az * G, blick = new T.Vector3(Math.sin(a) * Math.cos(el), Math.sin(el), -Math.cos(a) * Math.cos(el)), ziel = new T.Vector3(0, 2.9, 0);
    this.gr ??= (() => { const r = []; for (let m = 0; m < 1440; m += 20) { const [h, z] = sonnenstand(this.d.ort.lat, this.d.ort.lon, 1781994000 + m * 60); if (h > 0) r.push(dir(h, z).multiplyScalar(this.R * 1.03)); } for (let i = 0; i < 360; i += 10) r.push(dir(0, i).multiplyScalar(this.R * 1.05)); return r; })();
    let d = 60; const steh = () => { c.position.copy(ziel).addScaledVector(blick, d); c.lookAt(ziel); c.updateMatrixWorld(); c.updateProjectionMatrix(); };
    for (let i = 0; i < 5; i++) { steh(); let x0 = 9, x1 = -9, y0 = 9, y1 = -9; for (const p of this.gr) { const q = p.clone().project(c); x0 = Math.min(x0, q.x); x1 = Math.max(x1, q.x); y0 = Math.min(y0, q.y); y1 = Math.max(y1, q.y); } ziel.y += ((y0 + y1) / 2 + .05) * d * Math.tan(10 * G); d *= Math.max((x1 - x0) / 2 / (hoch ? .97 : .92), (y1 - y0) / 2 / (hoch ? .8 : .84)); }
    steh();
  }
  zeige(min = this.min) {
    this.min = min; if (!this.R || !this.el.clientWidth) return; this.rahme(); const [h, a] = sonnenstand(this.d.ort.lat, this.d.ort.lon, this.d.von + min * 60), d = dir(h, a), H = this.hell, tag = Math.min(1, Math.max(0, (h + 3) / 14)); this.stand = [h, a];
    this.sonne.position.copy(d).multiplyScalar(this.R); this.schein.position.copy(this.sonne.position); this.sonne.visible = this.schein.visible = h > -.6;
    const l = this.licht; if (h > -1) { l.position.copy(d).multiplyScalar(24); l.color.setHSL(.075 + .035 * tag, .9 - .25 * tag, .62 + .16 * tag); l.intensity = (H ? 2.5 : 2.1) * tag; } else { l.position.set(-9, 15, 9); l.color.set(0x8fb0dd); l.intensity = .55; }
    this.himmel.intensity = (H ? .9 : .42) * (.45 + .55 * tag) + (h < 0 ? .12 : 0); this.strahl.traverse((x) => x.geometry?.dispose()); this.strahl.clear(); this.hausG.updateMatrixWorld(true);
    for (const f of this.fenster) {
      const dach = this.tuecher.some((t) => t.se === f.se && t.p > .4 && f.tuer) && h > 42; f.sonne = trifft(h, a, this.richtung(f.se), this.d.haus.weg[f.se]) && !dach;
      f.glas.emissiveIntensity = h < 0 && f.zu < 1 ? .85 : f.sonne ? .06 : H ? 0 : .05; f.rahmen.material.opacity = f.sonne ? (H ? .22 : .16) : 0; if (!f.sonne || f.se !== this.seite) continue;
      const e = [[-1, -1], [1, -1], [1, 1], [-1, 1]].map(([x, y]) => f.g.localToWorld(new T.Vector3(x * f.w / 2, y * f.h / 2, .16))), g = new T.BufferGeometry(), p = [], c = [], add = (x, o) => { const q = o ? x : x.clone().addScaledVector(d, 5.2); p.push(q.x, q.y, q.z); c.push(1, H ? .72 : .82, H ? .2 : .48, o ? (H ? .26 : .11) : 0); };
      for (let i = 0; i < 4; i++) { const n = (i + 1) % 4; add(e[i], 1); add(e[n], 1); add(e[n], 0); add(e[i], 1); add(e[n], 0); add(e[i], 0); }
      g.setAttribute("position", new T.Float32BufferAttribute(p, 3)); g.setAttribute("color", new T.Float32BufferAttribute(c, 4)); this.strahl.add(new T.Mesh(g, this.sm));
    }
    this.r.render(this.s, this.cam); this.schilder(); this.beiStand?.(this);
  }
  verdeckt(p) { const v = p.clone().sub(this.cam.position), l = v.length(); (this.rc ??= new T.Raycaster()).set(this.cam.position, v.normalize()); this.rc.far = l - .4; return this.rc.intersectObjects(this.koerper, false).length > 0; }
  schilder() {
    const w = this.el.clientWidth, hh = this.el.clientHeight, klein = w < 560, t = [], an = this.richtung(this.seite), auf = this.stand[0] > 0, sp = this.sonne.position.clone().project(this.cam);
    const s = (p, x, k, dy = 0, u = "") => { const q = p.clone().project(this.cam), e = document.createElement("span"); e.className = k; e.style.left = Math.min(w - (k === "jetzt" ? 34 : 13), Math.max(13, (q.x + 1) / 2 * w)).toFixed(1) + "px"; e.style.top = ((1 - q.y) / 2 * hh + dy).toFixed(1) + "px"; e.textContent = x; if (u) { const m = document.createElement("small"); m.textContent = u; e.append(m); } t.push(e); };
    const nah = (p, b, o, un) => { const q = p.clone().project(this.cam); return auf && Math.abs(q.x - sp.x) / 2 * w < b && (sp.y - q.y) / 2 * hh > -o && (sp.y - q.y) / 2 * hh < un; };
    for (const a of [0, 90, 180, 270]) { const p = dir(0, a).multiplyScalar(this.R * 1.1); if (!nah(p, 45, 70, 20)) s(p, NAME[a], "hr" + (Math.abs((a - an + 540) % 360 - 180) < 45 ? " an" : "")); }
    for (const p of this.std) { if (p[0] % (klein ? 180 : 120) || Math.abs(p[0] - this.min) < 50) continue; const o = dir(p[1], p[2]).multiplyScalar(this.R + .62); if (!nah(o, 46, 66, 14) && !this.verdeckt(dir(p[1], p[2]).multiplyScalar(this.R))) s(o, String(p[0] / 60), "st"); }
    if (auf) s(this.sonne.position, uhr(this.min), "jetzt", klein ? -34 : -46, `${Math.round(this.stand[0])}° hoch`);
    if (!klein && this.fenster.filter((f) => f.id && f.se === this.seite).length < 6) for (const f of this.fenster) if (f.id && f.se === this.seite) s(f.g.localToWorld(new T.Vector3(0, -f.h / 2 - (f.tuer ? -.35 : .42), .35)), f.name, "fn" + (f.sonne ? " an" : ""));
    this.lab.replaceChildren(...t);
  }
}
