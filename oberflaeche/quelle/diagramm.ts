// Diagramme des Moduls Wetter: 48 Stunden, Regen der nächsten zwei Stunden, sieben Tage.
import { LitElement, svg } from "lit";
import { html, nothing, glas } from "./basis.js";
import type { Symbol } from "./symbole.js";
export const zahl = (v: number, n = 0) => v.toLocaleString("de", { maximumFractionDigits: n, minimumFractionDigits: n }).replace("-", "−");
export const uhr = (s: number) => new Date(s * 1000).toLocaleTimeString("de", { hour: "2-digit", minute: "2-digit" });
export const WFARBE: Record<string, string> = { sonne: "#fbbf24", sonnewolke: "#fbbf24", mond: "#a5b4fc", wolke: "#94a3b8", regen: "#38bdf8", schnee: "#7dd3fc", nebel: "#94a3b8", blitz: "#c084fc" };

class Stunden extends LitElement {
  static properties = { stunden: { attribute: false }, grenze: { attribute: false }, b: { state: true }, i: { state: true } };
  declare stunden: any[]; declare grenze: number | null; declare b: number; declare i: number;
  private ro?: ResizeObserver;
  constructor() { super(); this.stunden = []; this.grenze = null; this.b = 340; this.i = -1; }
  createRenderRoot() { return this; }
  connectedCallback() { super.connectedCallback(); this.ro = new ResizeObserver((e) => { const w = Math.round(e[0].contentRect.width); if (w > 100) this.b = w; }); this.ro.observe(this); }
  disconnectedCallback() { super.disconnectedCallback(); this.ro?.disconnect(); }
  private zeige(e: PointerEvent) { const r = (e.currentTarget as Element).getBoundingClientRect(); this.i = Math.max(0, Math.min(this.stunden.length - 1, Math.round(((e.clientX - r.left) - 4) / (this.b - 8) * (this.stunden.length - 1)))); }
  private taste(e: KeyboardEvent) { const d = { ArrowRight: 1, ArrowLeft: -1 }[e.key]; if (d) { e.preventDefault(); this.i = Math.max(0, Math.min(this.stunden.length - 1, this.i + d)); } }
  render() {
    const s = this.stunden, n = s.length, b = this.b, x = (i: number) => 4 + i / (n - 1) * (b - 8), t = s.map((q) => q.temp ?? 0), bo = s.map((q) => q.boeen ?? 0), re = s.map((q) => q.regen ?? 0);
    const T0 = 24, TH = 44, B0 = 100, BH = 58, R0 = 188, RH = 36, H = 246;      // drei Streifen untereinander
    const tmin = Math.min(...t), tmax = Math.max(...t), ty = (v: number) => T0 + TH - (v - tmin) / Math.max(4, tmax - tmin) * TH, bm = Math.max(60, ...bo, (this.grenze ?? 0) + 8), by = (v: number) => B0 + BH - v / bm * BH, rm = Math.max(3, ...re);
    const linie = (y: (v: number) => number, w: number[]) => w.map((v, i) => `${i ? "L" : "M"}${x(i).toFixed(1)} ${y(v).toFixed(1)}`).join("");
    const imax = bo.indexOf(Math.max(...bo)), rs = re.reduce((a, v) => a + v, 0), q = this.i >= 0 ? s[this.i] : null, d = (z: number) => new Date(z * 1000);
    const text = q ? `${d(q.zeit).toLocaleString("de", { weekday: "short", hour: "2-digit", minute: "2-digit" })}: ${zahl(q.temp ?? 0, 1)} °C, Böen ${zahl(q.boeen ?? 0)} km/h, ${q.regen ? zahl(q.regen, 1) + " mm" : "trocken"}` : `${zahl(tmin)} bis ${zahl(tmax)} °C, Böen bis ${zahl(bo[imax])} km/h, ${rs >= .1 ? zahl(rs, 1) + " mm Regen" : "trocken"}`;
    const kante = (y: number) => svg`<line x1="4" x2=${b - 4} y1=${y} y2=${y} stroke="var(--li)"/>`;
    return html`<p class="ablesen" aria-live="polite">${text}</p>
      <svg class="dia" width=${b} height=${H} viewBox="0 0 ${b} ${H}" role="img" tabindex="0" aria-label="Verlauf der nächsten 48 Stunden. ${text}. Mit den Pfeiltasten Stunde für Stunde." @pointermove=${this.zeige} @pointerdown=${this.zeige} @pointerleave=${() => { this.i = -1; }} @keydown=${this.taste}>
        <defs><linearGradient id="gb" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stop-color="#38bdf8" stop-opacity=".6"/><stop offset="1" stop-color="#38bdf8" stop-opacity=".06"/></linearGradient><linearGradient id="gr" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stop-color="#93c5fd"/><stop offset="1" stop-color="#3b82f6" stop-opacity=".55"/></linearGradient></defs>
        ${s.map((q, i) => { const h = d(q.zeit).getHours(); return h % 6 ? nothing : svg`<line x1=${x(i)} x2=${x(i)} y1="6" y2=${R0 + RH} stroke="var(--li)" stroke-width=${h ? 1 : 2}/>${x(i) > 12 && x(i) < b - 14 ? svg`<text x=${x(i)} y=${H - 5} text-anchor="middle">${h ? h : d(q.zeit).toLocaleDateString("de", { weekday: "short" })}</text>` : nothing}`; })}
        <text x="4" y="13" class="t">Temperatur</text><path d=${linie(ty, t)} fill="none" stroke="#fb923c" stroke-width="2.6" stroke-linejoin="round"/>
        <text x="4" y=${B0 - 8} class="t">Böen in km/h</text><path d="${linie(by, bo)}L${x(n - 1)} ${B0 + BH}L4 ${B0 + BH}Z" fill="url(#gb)"/><path d=${linie(by, bo)} fill="none" stroke="#38bdf8" stroke-width="2.4" stroke-linejoin="round"/>${kante(B0 + BH)}
        ${this.grenze ? svg`<line x1="4" x2=${b - 4} y1=${by(this.grenze)} y2=${by(this.grenze)} stroke="var(--s2)" stroke-width="1.6" stroke-dasharray="5 5"/><text x=${b - 4} y=${by(this.grenze) - 4} text-anchor="end" style="fill:var(--s2)">Grenze ${this.grenze}</text>` : nothing}
        <text x="4" y=${R0 - 8} class="t">Regen in mm</text>${re.map((v, i) => v ? svg`<rect x=${x(i) - Math.max(1.5, b / n * .36)} width=${Math.max(3, b / n * .72)} y=${R0 + RH - Math.max(2, v / rm * RH)} height=${Math.max(2, v / rm * RH)} rx="1.5" fill="url(#gr)"/>` : nothing)}${kante(R0 + RH)}
        ${q ? svg`<line x1=${x(this.i)} x2=${x(this.i)} y1="4" y2=${R0 + RH} stroke="var(--t)" stroke-opacity=".6"/><circle cx=${x(this.i)} cy=${ty(q.temp ?? 0)} r="4.5" fill="#fb923c"/><circle cx=${x(this.i)} cy=${by(q.boeen ?? 0)} r="4.5" fill="#38bdf8"/>` : nothing}</svg>`;
  }
}
customElements.define("sw-stunden", Stunden);

/** Regen der nächsten zwei Stunden, je fünf Minuten ein Balken. */
export function zweiStunden(r: any) {
  if (!r) return nothing;
  const w: [number, number][] = r.reihe, m = Math.max(5, ...w.map((q) => q[1])), min = (a: number, b: number) => Math.max(5, Math.round((b - a) / 300) * 5);
  const text = r.art === "trocken" ? `Trocken bis mindestens ${uhr(r.bis)} Uhr` : r.art === "jetzt" ? `Es regnet ${r.staerke}, ${r.offen ? "mindestens zwei Stunden" : `noch bis etwa ${uhr(r.bis)} Uhr`}` : `Regen ab ${uhr(r.ab)} Uhr, ${r.staerke}${r.offen ? "" : `, etwa ${min(r.ab, r.bis) + 5} Minuten`}`;
  return html`<section class="k"><h2>Regen in den nächsten zwei Stunden</h2><p>${text}${r.menge ? html`<span class="m">, zusammen ${zahl(r.menge, 1)} mm</span>` : nothing}</p>
    ${r.art === "trocken" ? nothing : html`<div class="saeulen" aria-hidden="true">${w.map(([, v]) => html`<i style="height:${v < .1 ? 3 : Math.max(8, Math.min(100, Math.sqrt(v / m) * 100))}%;opacity:${v < .1 ? .3 : 1}"></i>`)}</div><div class="r sp mm"><span>${uhr(w[0][0])}</span><span>${uhr(w[Math.floor(w.length / 2)][0])}</span><span>${uhr(w[w.length - 1][0])}</span></div>`}</section>`;
}

export function siebenTage(tage: any[]) {
  if (tage.length < 2) return nothing;
  const lo = Math.min(...tage.map((t) => t.min)), hi = Math.max(...tage.map((t) => t.max)), p = (v: number) => (v - lo) / Math.max(1, hi - lo) * 100;
  return html`<section class="k"><h2>${tage.length === 7 ? "Sieben Tage" : "Die nächsten Tage"}</h2>${tage.map((t, i) => html`<div class="z tag"><b>${i ? new Date(t.tag + "T12:00").toLocaleDateString("de", { weekday: "short" }) : "Heute"}</b>${glas(t.bild as Symbol, WFARBE[t.bild] ?? "#94a3b8", 32)}
      <div class="spanne"><span>${zahl(t.min)}°</span><i><u style="left:${p(t.min)}%;right:${100 - p(t.max)}%"></u></i><span>${zahl(t.max)}°</span></div><span class="mm neben">${t.regen >= .1 ? `${zahl(t.regen, 1)} mm` : "trocken"}<br>${zahl(t.boeen)} km/h</span></div>`)}</section>`;
}
