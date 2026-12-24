// Regenradar: Karte und Bilder kommen vom eigenen Server, nichts von fremden Kartendiensten.
import { LitElement } from "lit";
import { html, nothing, linie, ruf } from "./basis.js";
import { uhr } from "./diagramm.js";
import { wann } from "./kern.js";
const FARBEN = ["", "#93c5fd", "#60a5fa", "#3b82f6", "#22c55e", "#facc15", "#fb923c", "#ef4444", "#d946ef", "#a21caf"];
const RGB = FARBEN.map((f) => f ? [1, 3, 5].map((i) => parseInt(f.slice(i, i + 2), 16)) : [0, 0, 0]);

class Radar extends LitElement {
  static properties = { d: { state: true }, i: { state: true }, laeuft: { state: true }, nah: { state: true }, fehler: { state: true } };
  declare d: any; declare i: number; declare laeuft: boolean; declare nah: boolean; declare fehler: string;
  private bilder: Uint8Array | null = null; private takt = 0; private film = 0; private ro?: ResizeObserver; private thema = new MutationObserver(() => this.male()); private puffer = document.createElement("canvas");
  constructor() { super(); this.d = null; this.i = 0; this.laeuft = false; this.nah = false; this.fehler = ""; }
  createRenderRoot() { return this; }
  connectedCallback() { super.connectedCallback(); this.lade(); this.takt = window.setInterval(() => document.hidden || this.lade(), 60_000); this.ro = new ResizeObserver(() => this.male()); this.ro.observe(this); this.thema.observe(document.documentElement, { attributes: true, attributeFilter: ["data-design"] }); }
  disconnectedCallback() { super.disconnectedCallback(); clearInterval(this.takt); clearInterval(this.film); this.ro?.disconnect(); this.thema.disconnect(); }
  private async lade() {
    try {
      const d = await ruf("wetter/radar");
      if (!d.da) { this.fehler = d.fehler || "Das Radar wird geladen …"; if (!d.fehler) setTimeout(() => this.isConnected && this.lade(), 4000); return; }
      if (d.stand !== this.d?.stand) {
        const a = await fetch("/api/wetter/radar/bilder?stand=" + d.stand), b = new Uint8Array(await a.arrayBuffer());
        if (!a.ok || b.length !== d.zeiten.length * d.kante * d.kante) throw new Error("Das Radar ließ sich nicht laden.");
        this.bilder = b;
        if (!this.laeuft) this.i = this.jetzt(d);
      }
      this.d = d; this.fehler = d.fehler;
    } catch (e) { this.fehler = (e as Error).message; }
  }
  private jetzt(d: any) { const t = Date.now() / 1000; let b = 0; d.zeiten.forEach((z: number, i: number) => { if (Math.abs(z - t) < Math.abs(d.zeiten[b] - t)) b = i; }); return b; }
  private spiele() {
    this.laeuft = !this.laeuft; clearInterval(this.film);
    if (this.laeuft) this.film = window.setInterval(() => { this.i = this.i + 1 >= this.d.zeiten.length ? this.jetzt(this.d) : this.i + 1; }, 380);
  }
  updated() { this.male(); }
  private male = () => {
    const c = this.querySelector("canvas"), d = this.d;
    if (!c || !d || !this.bilder) return;
    const px = c.clientWidth, r = Math.min(3, devicePixelRatio || 1), n = d.kante, g = c.getContext("2d")!, dunkel = document.documentElement.dataset.design !== "hell";
    if (!px) return;
    if (c.width !== Math.round(px * r)) { c.width = Math.round(px * r); c.height = Math.round(px * r); }
    const s = (this.nah ? 2.4 : 1) * c.width / n, v = this.nah ? n / 2 - n / 4.8 : 0, x = (a: number) => (a + .5 - v) * s;
    g.setTransform(1, 0, 0, 1, 0, 0); g.fillStyle = dunkel ? "#16202c" : "#e8eef2"; g.fillRect(0, 0, c.width, c.height);
    const strich = (l: number[][][], f: string, w: number) => { g.strokeStyle = f; g.lineWidth = w * r; g.lineJoin = "round"; g.beginPath(); for (const z of l) z.forEach(([a, b], i) => i ? g.lineTo(x(a), x(b)) : g.moveTo(x(a), x(b))); g.stroke(); };
    strich(d.karte.kreise, dunkel ? "#2c3b4b" : "#cfdae1", 1); strich(d.karte.nachbarn, dunkel ? "#5b7087" : "#93a7b5", 1.3); strich(d.karte.laender, dunkel ? "#5b7087" : "#93a7b5", 1.3);
    this.puffer.width = this.puffer.height = n;
    const p = this.puffer.getContext("2d")!, im = p.createImageData(n, n), b = this.bilder.subarray(this.i * n * n, (this.i + 1) * n * n);
    for (let i = 0; i < b.length; i++) { const k = b[i]; if (!k) continue; const o = i * 4; if (k === 255) { im.data[o] = im.data[o + 1] = im.data[o + 2] = 128; im.data[o + 3] = 46; } else { [im.data[o], im.data[o + 1], im.data[o + 2]] = RGB[k]; im.data[o + 3] = k < 2 ? 120 : 205; } }
    p.putImageData(im, 0, 0); g.imageSmoothingEnabled = true; g.imageSmoothingQuality = "high"; g.drawImage(this.puffer, -v * s, -v * s, n * s, n * s);
    const m = c.width / 2; g.textAlign = "center";
    g.strokeStyle = dunkel ? "#ffffff44" : "#0f172a40"; g.lineWidth = r; g.setLineDash([4 * r, 5 * r]);
    const km = this.nah ? 25 : 50; g.beginPath(); g.arc(m, m, km * s, 0, 7); g.stroke(); g.setLineDash([]);
    const schrift = (t: string, a: number, y: number, fett = false) => { g.font = `${fett ? 700 : 500} ${12.5 * r}px Roboto, sans-serif`; g.lineWidth = 3.5 * r; g.strokeStyle = dunkel ? "#16202ce6" : "#ffffffe6"; g.lineJoin = "round"; g.strokeText(t, a, y); g.fillStyle = dunkel ? "#e2e8f0" : "#1e293b"; g.fillText(t, a, y); };
    for (const [t, a, y] of d.karte.orte) { const X = x(a), Y = x(y); if (X < 20 * r || Y < 20 * r || X > c.width - 20 * r || Y > c.height - 10 * r) continue; g.fillStyle = dunkel ? "#94a3b8" : "#64748b"; g.beginPath(); g.arc(X, Y, 2 * r, 0, 7); g.fill(); schrift(t, X, Y - 6 * r); }
    schrift(km + " km", m, m + km * s + 14 * r);
    g.fillStyle = "#fff"; g.beginPath(); g.arc(m, m, 7 * r, 0, 7); g.fill(); g.fillStyle = "#0f766e"; g.beginPath(); g.arc(m, m, 4.6 * r, 0, 7); g.fill(); schrift(d.ort, m, m - 13 * r, true);
  };
  render() {
    const d = this.d;
    if (!d) return html`<section class="k"><h2>Radar</h2><p class="m">${this.fehler || "Das Radar wird geladen …"}</p></section>`;
    const t = d.zeiten[this.i], j = this.jetzt(d), regen = !!this.bilder && this.bilder.some((k) => k > 0 && k < 255);
    return html`<section class="k"><div class="r sp"><h2 style="margin:0">Radar</h2><button class="b" @click=${() => { this.nah = !this.nah; }}>${this.nah ? "Weiter weg" : "Näher"}</button></div>
      <canvas class="karte-r" role="img" aria-label="Regenradar um ${d.ort}, ${uhr(t)} Uhr"></canvas>
      <div class="r"><button class="b rund h" aria-label=${this.laeuft ? "Anhalten" : "Abspielen"} @click=${() => this.spiele()}>${linie(this.laeuft ? "pause" : "spiel", 22)}</button>
        <input type="range" min="0" max=${d.zeiten.length - 1} .value=${String(this.i)} aria-label="Zeit" aria-valuetext="${uhr(t)} Uhr" @input=${(e: any) => { this.laeuft = false; clearInterval(this.film); this.i = +e.target.value; }}><b class="wert" style="min-width:5.4em">${this.i === j ? "jetzt" : uhr(t) + " Uhr"}</b></div>
      ${regen ? html`<div class="skala" aria-hidden="true">${FARBEN.slice(1).map((f) => html`<i style="background:${f}"></i>`)}</div><div class="r sp mm"><span>leicht</span><span>mäßig</span><span>stark</span><span>extrem</span></div>` : html`<p class="mm">Im Umkreis von 120 km fällt in den nächsten zwei Stunden kein Regen.</p>`}
      ${this.fehler ? html`<p class="fehler">${this.fehler} Stand ${wann(d.stand)}.</p>` : nothing}<p class="mm">Radar: Deutscher Wetterdienst. Grenzen: © GeoBasis-DE / BKG (verändert)</p></section>`;
  }
}
customElements.define("sw-radar", Radar);
