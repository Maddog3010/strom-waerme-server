// Modul Energie: was gerade fließt, der Tag im Verlauf und die Quellen des Moduls.
import { LitElement, svg } from "lit";
import { Seite, html, nothing, glas, linie, weg, geh, ruf } from "./basis.js";
import { platzKarte } from "./wetter.js";
import { uhr } from "./diagramm.js";
import { auffaellig, geradeAn, wohinKarte } from "./verbrauch.js";
import type { Symbol } from "./symbole.js";
const SONNE = "#fbbf24", AKKU = "#34d399", NETZ = "#f87171", EIN = "#60a5fa", GRAU = "#94a3b8", TUERKIS = "#2dd4bf", HAUS = "#60a5fa", ORANGE = "#fb923c";
export const z = (v: number, n = 1) => v.toLocaleString("de", { minimumFractionDigits: n, maximumFractionDigits: n }).replace("-", "−");
export const kw = (w: number) => Math.abs(w) < 950 ? `${Math.round(Math.abs(w) / 10) * 10} W` : `${z(Math.abs(w) / 1000)} kW`;
export const kwh = (v: number) => `${z(v, v >= 100 ? 0 : 1)} kWh`;
export const euro = (v: number) => v.toLocaleString("de", { minimumFractionDigits: 2, maximumFractionDigits: 2 }).replace("-", "−") + " €";
const MONATE = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember"];
const tagVon = (ab: string) => new Date(ab + "T12:00");
type Art = "tag" | "woche" | "monat" | "jahr" | "alle";

// ---------------------------------------------------------------- Jetzt
export function fluss(l: any, titel = "Jetzt", unten: unknown = nothing) {
  const j = l.jetzt, an = (w: number | null) => w != null && Math.abs(w) >= 30;
  const knoten = (x: number, y: number, i: Symbol, f: string, t: string, u: string) => html`<div class="kn" style="left:${x}%;top:${y}px">${glas(i, f, 60, i === "akku" ? l.ladung : null)}<b>${t}</b><span class="mm">${u}</span></div>`;
  const strecke = (d: string, f: string, w: number | null, zurueck = false) => svg`<path d=${d} stroke=${f} stroke-opacity=${an(w) ? .3 : .16}/>${an(w) ? svg`<path d=${d} stroke=${f} class="lauf ${zurueck ? "rueck" : ""}"/>` : nothing}`;
  const oben = l.hat_solar, m = oben ? 178 : 40, speicher = j.akku as number;
  return html`<section class="k"><h2>${titel}</h2><p class="satz" style="margin:0 0 6px">${l.satz}</p>
    <div class="fluss" style="height:${m + 78}px" role="img" aria-label="Sonne ${j.erz != null ? kw(j.erz) : "unbekannt"}, Haus ${j.last != null ? kw(j.last) : "unbekannt"}, Netz ${j.netz != null ? kw(j.netz) + (j.netz < 0 ? " Einspeisung" : " Bezug") : "unbekannt"}">
      <svg width="100%" height="100%" viewBox="0 0 400 ${m + 78}" preserveAspectRatio="none" fill="none" stroke-width="5" stroke-linecap="round">
        ${oben ? strecke("M200 104V142", SONNE, j.erz) : nothing}${strecke(`M238 ${m}H312`, (j.netz ?? 0) < 0 ? EIN : NETZ, j.netz, (j.netz ?? 0) > 0)}${l.hat_speicher ? strecke(`M88 ${m}H162`, AKKU, speicher, speicher < 0) : nothing}</svg>
      ${oben ? knoten(50, 32, "dach", j.erz ? SONNE : GRAU, j.erz != null ? kw(j.erz) : "–", "Sonne") : nothing}
      ${l.hat_speicher ? knoten(13, m, "akku", l.fehlt.includes("Speicher") ? GRAU : AKKU, l.ladung != null ? `${l.ladung} %` : an(speicher) ? kw(speicher) : "–", l.fehlt.includes("Speicher") ? "kein Wert" : an(speicher) ? `${speicher > 0 ? "gibt" : "lädt"} ${kw(speicher)}` : "Speicher") : nothing}
      ${knoten(50, m, "haus", TUERKIS, j.last != null ? kw(j.last) : "–", "Haus")}
      ${knoten(87, m, "netz", (j.netz ?? 0) < 0 ? EIN : NETZ, j.netz != null ? kw(j.netz) : "–", j.netz == null ? "kein Wert" : j.netz < -30 ? "ins Netz" : j.netz > 30 ? "vom Netz" : "Netz")}</div>
    ${l.reserve ? html`<p class="mm">Der Zähler am Wechselrichter schweigt gerade. Es gilt die Reserve.</p>` : nothing}
    ${l.fehlt.length ? html`<p class="mm" style="color:var(--s2)">Ohne Wert: ${l.fehlt.join(" und ")}.</p>` : nothing}${unten}</section>`;
}

// ---------------------------------------------------------------- Der Tag als Diagramm
class Verlauf extends LitElement {
  static properties = { tag: { attribute: false }, b: { state: true }, i: { state: true } };
  declare tag: any; declare b: number; declare i: number;
  private ro?: ResizeObserver;
  constructor() { super(); this.b = 340; this.i = -1; }
  createRenderRoot() { return this; }
  connectedCallback() { super.connectedCallback(); this.ro = new ResizeObserver((e) => { const w = Math.round(e[0].contentRect.width); if (w > 100) this.b = w; }); this.ro.observe(this); }
  disconnectedCallback() { super.disconnectedCallback(); this.ro?.disconnect(); }
  private zeige(e: PointerEvent) { const r = (e.currentTarget as Element).getBoundingClientRect(), t = this.tag.von + (e.clientX - r.left - 38) / (this.b - 42) * (this.tag.bis - this.tag.von), v = this.tag.viertel; let n = 0; v.forEach((q: any, i: number) => { if (Math.abs(q.zeit + 450 - t) < Math.abs(v[n].zeit + 450 - t)) n = i; }); this.i = v.length ? n : -1; }
  private taste(e: KeyboardEvent) { const d = { ArrowRight: 1, ArrowLeft: -1 }[e.key]; if (d) { e.preventDefault(); this.i = Math.max(0, Math.min(this.tag.viertel.length - 1, (this.i < 0 ? this.tag.viertel.length : this.i) + d)); } }
  render() {
    const d = this.tag, v = d.viertel as any[], b = this.b, H = 214, U = H - 24, hat = d.summe.erz > .05;
    const hoch = Math.max(1, ...v.map((q) => Math.max(q.last, q.erz))) * 1.06, schritt = [.5, 1, 2, 5, 10, 20].find((s) => hoch / s <= 4) ?? 50, x = (t: number) => 38 + (t - d.von) / (d.bis - d.von) * (b - 42), y = (w: number) => U - w / hoch * (U - 10), w = 900 / (d.bis - d.von) * (b - 42);
    const teile = (q: any): [number, string][] => [[q.direkt, SONNE], [q.akku_s, AKKU], [q.netz + q.akku_n, NETZ]], q = this.i >= 0 ? v[this.i] : null;
    let linie = "", vor = 0;
    for (const p of v) { linie += `${p.zeit - vor === 900 ? "L" : "M"}${(x(p.zeit) + w / 2).toFixed(1)} ${y(p.erz).toFixed(1)}`; vor = p.zeit; }
    const text = q ? `${uhr(q.zeit)} bis ${uhr(q.zeit + 900)}: Haus ${z(q.last)} kW${hat ? `, Sonne ${z(q.erz)} kW` : ""}, vom Netz ${z(q.netz + q.akku_n)} kW` : v.length ? "Tippe in das Bild, um Werte abzulesen." : "Für diesen Tag gibt es noch keine Werte.";
    return html`<p class="ablesen m" aria-live="polite">${text}</p>
      <svg class="dia" width=${b} height=${H} viewBox="0 0 ${b} ${H}" role="img" tabindex="0" aria-label="Verbrauch im Tagesverlauf. Mit den Pfeiltasten Viertelstunde für Viertelstunde." @pointermove=${this.zeige} @pointerdown=${this.zeige} @pointerleave=${() => { this.i = -1; }} @keydown=${this.taste}>
        ${Array.from({ length: Math.floor(hoch / schritt) + 1 }, (_, n) => n * schritt).map((s) => svg`<line x1="38" x2=${b - 4} y1=${y(s)} y2=${y(s)} stroke="var(--li)"/><text x="0" y=${y(s) + 4}>${s.toLocaleString("de")} kW</text>`)}
        ${[0, 6, 12, 18, 24].map((h) => svg`<text x=${Math.min(38 + h / 24 * (b - 42), b - 9)} y=${H - 5} text-anchor="middle">${h}</text>`)}
        ${v.map((p, n) => { let u = 0; return teile(p).map(([s, f]) => { const r = s > .004 ? svg`<rect x=${x(p.zeit)} width=${Math.max(1, w + .25)} y=${y(u + s)} height=${Math.max(.5, y(u) - y(u + s))} fill=${f} fill-opacity=${this.i < 0 || this.i === n ? .9 : .5}/>` : nothing; u += s; return r; }); })}
        ${hat ? svg`<path d=${linie} fill="none" stroke="var(--t)" stroke-width="2" stroke-dasharray="5 4" stroke-linejoin="round"/>` : nothing}
        ${d.heute ? svg`<line x1=${x(d.ende)} x2=${x(d.ende)} y1="8" y2=${U} stroke="var(--t)" stroke-opacity=".45"/>` : nothing}</svg>
      <div class="legende">${hat ? html`<span><i style="background:${SONNE}"></i>Sonne direkt</span>` : nothing}${d.summe.akku_s > .02 ? html`<span><i style="background:${AKKU}"></i>Speicher</span>` : nothing}<span><i style="background:${NETZ}"></i>Netz</span>${hat ? html`<span><i class="strich"></i>erzeugt</span>` : nothing}</div>`;
  }
}

// ---------------------------------------------------------------- Woche, Monat und Jahr als Balken
class Balken extends LitElement {
  static properties = { zeit: { attribute: false }, oeffne: { attribute: false }, b: { state: true }, i: { state: true } };
  declare zeit: any; declare oeffne: (ab: string) => void; declare b: number; declare i: number;
  private ro?: ResizeObserver;
  constructor() { super(); this.b = 340; this.i = -1; }
  createRenderRoot() { return this; }
  connectedCallback() { super.connectedCallback(); this.ro = new ResizeObserver((e) => { const w = Math.round(e[0].contentRect.width); if (w > 100) this.b = w; }); this.ro.observe(this); }
  disconnectedCallback() { super.disconnectedCallback(); this.ro?.disconnect(); }
  willUpdate(c: Map<PropertyKey, unknown>) { const alt = c.get("zeit") as any; if (alt && (alt.art !== this.zeit.art || alt.ab !== this.zeit.ab)) this.i = -1; }
  private get rand() { return Math.max(...this.zeit.balken.map((x: any) => Math.max(x.last, x.erz))) >= 9400 ? 46 : 34; }
  private zeige(e: PointerEvent) { const r = (e.currentTarget as Element).getBoundingClientRect(), n = Math.floor((e.clientX - r.left - this.rand) / (this.b - this.rand - 4) * this.zeit.balken.length); if (n >= 0 && n < this.zeit.balken.length && this.zeit.balken[n].da) this.i = n; }
  private taste(e: KeyboardEvent) {
    const v = this.zeit.balken, d = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
    if (e.key === "Enter" && this.i >= 0) this.oeffne(v[this.i].ab);
    if (!d) return;
    e.preventDefault();
    let n = this.i < 0 ? (d > 0 ? -1 : v.length) : this.i;
    do n += d; while (v[n] && !v[n].da);
    if (v[n]) this.i = n;
  }
  render() {
    const d = this.zeit, v = d.balken as any[], b = this.b, L = this.rand, H = 214, U = H - 24, jahr = d.art === "jahr", alle = d.art === "alle", hat = d.summe.erz > .05, w = (b - L - 4) / v.length, q = this.i >= 0 ? v[this.i] : null;
    const hoch = Math.max(1, ...v.map((x) => Math.max(x.last, x.erz))) * 1.06, schritt = [.5, 1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 2000, 5000].find((s) => hoch / s <= 4) ?? 10000, y = (n: number) => U - n / hoch * (U - 10);
    const name = (x: any) => alle ? x.ab.slice(0, 4) : jahr ? MONATE[tagVon(x.ab).getMonth()] : tagVon(x.ab).toLocaleDateString("de", { weekday: "short", day: "numeric", month: "long" });
    const unten = (x: any, n: number) => alle ? (v.length > 8 ? "’" + x.ab.slice(2, 4) : x.ab.slice(0, 4)) : jahr ? MONATE[n][0] : d.art === "woche" ? tagVon(x.ab).toLocaleDateString("de", { weekday: "short" }).replace(".", "") : n % 7 ? "" : String(n + 1);
    return html`<div class="r sp ablesen"><p class="m" aria-live="polite">${q ? `${name(q)}: Haus ${kwh(q.last)}${hat ? `, erzeugt ${kwh(q.erz)}` : ""}, vom Netz ${kwh(q.bezug)}${q.kosten ? `, ${euro(q.kosten)}` : ""}` : v.some((x) => x.da) ? "Tippe auf einen Balken, um Werte abzulesen." : "Für diese Zeit gibt es noch keine Werte."}</p>${q ? html`<button class="b" @click=${() => this.oeffne(q.ab)}>Öffnen</button>` : nothing}</div>
      <svg class="dia" width=${b} height=${H} viewBox="0 0 ${b} ${H}" role="img" tabindex="0" aria-label="Verbrauch ${alle ? "je Jahr" : jahr ? "je Monat" : "je Tag"}. Mit den Pfeiltasten von Balken zu Balken, mit Enter öffnen." @pointermove=${this.zeige} @pointerdown=${this.zeige} @keydown=${this.taste}>
        ${Array.from({ length: Math.floor(hoch / schritt) + 1 }, (_, n) => n * schritt).map((s) => svg`<line x1=${L} x2=${b - 4} y1=${y(s)} y2=${y(s)} stroke="var(--li)"/><text x="0" y=${y(s) + 4}>${s.toLocaleString("de")}</text>`)}
        ${v.map((x, n) => { let u = 0; const l = L + n * w, dicke = Math.min(w * .78, 44), links = l + (w - dicke) / 2; return svg`${([[x.direkt, SONNE], [x.akku_s, AKKU], [x.netz + x.akku_n, NETZ]] as [number, string][]).map(([s, f]) => { const r = s / hoch > .002 ? svg`<rect x=${links} width=${dicke} y=${y(u + s)} height=${Math.max(.5, y(u) - y(u + s))} rx="1.5" fill=${f} fill-opacity=${this.i < 0 || this.i === n ? .92 : .5}/>` : nothing; u += s; return r; })}
          ${hat && x.da ? svg`<line x1=${links - 1} x2=${links + dicke + 1} y1=${y(x.erz)} y2=${y(x.erz)} stroke="var(--t)" stroke-width="2" stroke-linecap="round"/>` : nothing}<text x=${l + w / 2} y=${H - 5} text-anchor="middle">${unten(x, n)}</text>`; })}</svg>
      <div class="legende">${hat ? html`<span><i style="background:${SONNE}"></i>Sonne direkt</span>` : nothing}${d.summe.akku_s > .02 ? html`<span><i style="background:${AKKU}"></i>Speicher</span>` : nothing}<span><i style="background:${NETZ}"></i>Netz</span>${hat ? html`<span><i class="voll"></i>erzeugt</span>` : nothing}<span class="mm">kWh ${alle ? "je Jahr" : jahr ? "je Monat" : "je Tag"}</span></div>`;
  }
}

// ---------------------------------------------------------------- Strompreis im Tagesverlauf
class Preis extends LitElement {
  static properties = { heute: { attribute: false }, morgen: { attribute: false }, live: { type: Boolean }, m: { state: true }, b: { state: true }, i: { state: true } };
  declare heute: [number, number][]; declare morgen: [number, number][]; declare live: boolean; declare m: boolean; declare b: number; declare i: number;
  private ro?: ResizeObserver;
  constructor() { super(); this.b = 340; this.i = -1; this.m = false; this.morgen = []; this.live = false; }
  createRenderRoot() { return this; }
  connectedCallback() { super.connectedCallback(); this.ro = new ResizeObserver((e) => { const w = Math.round(e[0].contentRect.width); if (w > 100) this.b = w; }); this.ro.observe(this); }
  disconnectedCallback() { super.disconnectedCallback(); this.ro?.disconnect(); }
  private zeige(e: PointerEvent, l: any[]) { const r = (e.currentTarget as Element).getBoundingClientRect(), n = Math.floor((e.clientX - r.left - 34) / (this.b - 38) * l.length); this.i = Math.max(0, Math.min(l.length - 1, n)); }
  render() {
    const m = this.m && this.morgen.length > 0, l = m ? this.morgen : this.heute, jetzt = Date.now() / 1000, b = this.b, H = 170, U = H - 24;
    const nun = this.live ? this.heute.find(([t]) => t <= jetzt && jetzt < t + 900) : undefined, ct = (v: number) => `${z(v)} ct`;
    const schnitt = l.reduce((s, x) => s + x[1], 0) / l.length, farbe = (c: number) => c <= schnitt * .9 ? AKKU : c >= schnitt * 1.1 ? NETZ : GRAU;
    // Die günstigsten zwei Stunden am Stück, heute nur aus dem Rest des Tages
    const rest = m || !this.live ? l : l.filter(([t]) => t + 900 > jetzt);
    let best = -1, summe = Infinity;
    for (let i = 0; i + 8 <= rest.length; i++) { const s = rest.slice(i, i + 8).reduce((a, x) => a + x[1], 0); if (s < summe - 1e-9 && rest[i + 7][0] - rest[i][0] === 6300) { summe = s; best = i; } }
    const oben = Math.max(...l.map((x) => x[1]), 1) * 1.08, tief = Math.min(0, ...l.map((x) => x[1])), y = (v: number) => U - (v - tief) / (oben - tief) * (U - 8), w = (b - 38) / l.length, schritt = [5, 10, 20, 50].find((s) => oben / s <= 4) ?? 100, q = this.i >= 0 ? l[this.i] : null;
    return html`<section class="k"><div class="r sp"><h2>Strompreis</h2>${this.morgen.length ? html`<div class="reiter klein mulde" role="group" aria-label="Tag">${[false, true].map((x) => html`<button aria-pressed=${x === m} @click=${() => { this.m = x; this.i = -1; }}>${x ? "Morgen" : "Heute"}</button>`)}</div>` : nothing}</div>
      ${nun && !m ? html`<div class="r" style="margin:6px 0 2px">${glas("euro", farbe(nun[1]), 46)}<div class="w1"><b style="font-size:1.35rem">${ct(nun[1])}</b><span class="mm">jetzt, ${nun[1] <= schnitt * .9 ? "günstiger als sonst heute" : nun[1] >= schnitt * 1.1 ? "teurer als sonst heute" : "etwa der Durchschnitt von heute"}</span></div></div>` : nothing}
      <p class="ablesen m" aria-live="polite">${q ? `${uhr(q[0])} bis ${uhr(q[0] + 900)}: ${ct(q[1])}` : best >= 0 && (m || this.live) ? html`Am günstigsten von <b>${uhr(rest[best][0])} bis ${uhr(rest[best + 7][0] + 900)}</b>, im Schnitt ${ct(summe / 8)}.` : `Im Schnitt ${ct(schnitt)}.`}</p>
      <svg class="dia" width=${b} height=${H} viewBox="0 0 ${b} ${H}" role="img" aria-label="Strompreis im Tagesverlauf, im Schnitt ${ct(schnitt)}" @pointermove=${(e: PointerEvent) => this.zeige(e, l)} @pointerdown=${(e: PointerEvent) => this.zeige(e, l)} @pointerleave=${() => { this.i = -1; }}>
        ${Array.from({ length: Math.floor(oben / schritt) + 1 }, (_, n) => n * schritt).map((s) => svg`<line x1="34" x2=${b - 4} y1=${y(s)} y2=${y(s)} stroke="var(--li)"/><text x="0" y=${y(s) + 4}>${s}</text>`)}
        ${l.map(([t, c], n) => svg`<rect x=${34 + n * w} width=${Math.max(1, w - .6)} y=${Math.min(y(c), y(0))} height=${Math.max(1, Math.abs(y(0) - y(c)))} fill=${farbe(c)} fill-opacity=${this.i === n ? 1 : this.live && !m && t + 900 <= jetzt ? .4 : .85}/>`)}
        ${l.map(([t], n) => { const h = new Date(t * 1000); return h.getMinutes() === 0 && h.getHours() % 6 === 0 ? svg`<text x=${34 + n * w} y=${H - 5} text-anchor=${n ? "middle" : "start"}>${h.getHours()}</text>` : nothing; })}
        ${nun && !m ? svg`<line x1=${34 + (this.heute.indexOf(nun) + .5) * w} x2=${34 + (this.heute.indexOf(nun) + .5) * w} y1="4" y2=${U} stroke="var(--t)" stroke-opacity=".6"/>` : nothing}</svg>
      <p class="mm">Cent je kWh, mit Steuern und Abgaben.</p></section>`;
  }
}

function geldKarte(g: any, tarif: any, admin: boolean, solar: boolean, ein: number) {
  const rechnung = g.kosten + g.grund, zeile = (t: unknown, v: string, u: unknown = nothing) => html`<div class="r sp zeile"><span>${t}${u}</span><b>${v}</b></div>`;
  return html`<section class="k"><h2>Geld</h2><div class="r" style="margin-bottom:8px">${solar ? glas("dach", g.vorteil >= 0 ? SONNE : GRAU, 46) : glas("euro", TUERKIS, 46)}<div class="w1"><b style="font-size:1.35rem">${solar ? `${euro(Math.abs(g.vorteil))} ${g.vorteil >= 0 ? "Vorteil" : "Mehrkosten"}` : euro(rechnung)}</b><span class="mm">${solar ? "gegenüber einem Haus ohne Anlage" : "Stromkosten in dieser Zeit"}</span></div></div>
    ${solar ? zeile("Verbrauch ohne Anlage", euro(g.ohne)) : nothing}${zeile("Strom vom Netz", euro(g.kosten), g.ct != null ? html`<span class="mm">im Schnitt ${z(g.ct)} ct</span>` : nothing)}
    ${solar && tarif.verg != null ? zeile("Bekommen für Einspeisung", euro(g.verg)) : nothing}${g.grund ? zeile("Grundpreis, anteilig", euro(g.grund)) : nothing}${g.grund ? zeile(html`<b>Stromrechnung</b>`, euro(rechnung)) : nothing}
    ${g.offen > .1 ? html`<p class="mm" style="color:var(--s2);margin-top:8px">Für ${kwh(g.offen)} fehlt der Preis. Sie sind hier nicht dabei.</p>` : nothing}
    ${admin && ((solar && ein > .05 && tarif.verg == null) || tarif.grund == null) ? html`<button class="b voll" style="margin-top:12px" @click=${weg("energie/platz/preis")}>${tarif.verg == null && solar ? "Vergütung" : ""}${tarif.verg == null && solar && tarif.grund == null ? " und " : ""}${tarif.grund == null ? "Grundpreis" : ""} eintragen</button>` : nothing}</section>`;
}

const kachel = (i: Symbol, f: string, t: string, v: number, g: number | undefined, wie: string) => html`<div class="k kachel" style="--zf:${f}"><div class="r">${glas(i, f, 34)}<span class="m">${t}</span></div><b>${z(v, v >= 100 ? 0 : 1)}<small>kWh</small></b><span class="mm">${g === undefined ? nothing : `${wie} ${z(g, g >= 100 ? 0 : 1)}`}</span></div>`;
const ring = (p: number, t: string) => { const u = 2 * Math.PI * 42; return html`<div class="ring"><svg viewBox="0 0 100 100" width="118" aria-hidden="true"><circle cx="50" cy="50" r="42" fill="none" stroke="var(--li)" stroke-width="10"/>${p > 0 ? svg`<circle cx="50" cy="50" r="42" fill="none" stroke=${TUERKIS} stroke-width="10" stroke-linecap="round" stroke-dasharray="${u * p / 100} ${u}" transform="rotate(-90 50 50)"/>` : nothing}</svg><div><b>${p} %</b><span class="mm">${t}</span></div></div>`; };

class EnergieSeite extends Seite {
  static properties = { ...Seite.properties, t: { state: true }, art: { state: true } };
  declare t: any; declare art: Art;
  private welcher = ""; private geholt = 0;
  hoert = ["verbindungen", "werte"];
  constructor() { super(); this.t = null; this.art = "tag"; }
  async hole() {
    const d = await ruf("module/energie");
    if (d.bereit && !this.teil && Date.now() - this.geholt > 55000) await this.holeTag();
    return d;
  }
  private async holeTag() { const w = this.welcher, a = this.art, f = w ? "?tag=" + w : "", t = await ruf(a === "tag" ? "energie/tag" + f : `energie/zeitraum/${a}${f}`); if (w === this.welcher && a === this.art) { this.t = { ...t, sicht: a }; this.geholt = Date.now(); } }
  private blaettere(n: number) {
    const t = this.t;
    if (t.sicht !== "tag") this.welcher = n < 0 ? t.vor : t.nach;
    else { const [j, m, d] = t.tag.split("-").map(Number); this.welcher = new Date(Date.UTC(j, m - 1, d + n)).toISOString().slice(0, 10); }
    this.tue(() => this.holeTag());
  }
  /** Beim Wechsel bleibt die Zeit stehen: vom November-Tag zum November. */
  private zu(a: Art, tag = "") { const t = this.t; this.welcher = tag || (!t || t.heute === true || t.aktuell ? "" : t.sicht === "tag" ? t.tag : t.letzter < t.heute ? t.letzter : ""); this.art = a; this.tue(() => this.holeTag()); }
  private name() {
    const t = this.t, d = (x: string, o: object) => tagVon(x).toLocaleDateString("de", o as any), lang = { day: "numeric", month: "long" };
    if (t.sicht === "tag") { const gestern = new Date(Date.now() - 864e5).toDateString() === tagVon(t.tag).toDateString(); return t.heute ? `Heute, bis ${uhr(t.ende)} Uhr` : `${gestern ? "Gestern, " : ""}${d(t.tag, { weekday: gestern ? undefined : "short", ...lang })}`; }
    if (t.sicht === "woche") return t.aktuell ? "Diese Woche" : `${d(t.ab, t.ab.slice(0, 7) === t.letzter.slice(0, 7) ? { day: "numeric" } : lang)}${t.ab.slice(0, 7) === t.letzter.slice(0, 7) ? "." : ""} bis ${d(t.letzter, lang)}`.replace("..", ".");
    if (t.sicht === "alle") return t.balken.length > 1 ? `${t.ab.slice(0, 4)} bis heute` : t.ab.slice(0, 4);
    return t.sicht === "monat" ? `${d(t.ab, { month: "long", year: "numeric" })}${t.aktuell ? ", bis heute" : ""}` : t.ab.slice(0, 4) + (t.aktuell ? ", bis heute" : "");
  }
  inhalt() {
    const [was, p] = this.teil.split("/"), d = this.d;
    if (was === "platz") return html`<sw-platz modul="energie" .platz=${d.plaetze.find((x: any) => x.id === p)} .fertig=${() => geh("energie/plaetze")}></sw-platz>`;
    if (was === "alle") return html`<sw-auswahl modul="energie" .fuer=${p}></sw-auswahl>`;
    if (was === "verbraucher" && this.admin) return html`<sw-verbraucher></sw-verbraucher>`;
    if (was === "alt" && this.admin) return html`<sw-alt></sw-alt>`;
    if (was === "plaetze") return html`<div class="schmal stapel">${d.plaetze.map((x: any) => platzKarte("energie", x))}${this.admin && d.bereit ? html`<a class="k karte" href="/energie/verbraucher" @click=${weg("energie/verbraucher")}>${glas("stecker", NETZ, 46)}<div class="w1"><span class="mm">Wallbox, Waschmaschine und Co.</span><b>Verbraucher</b></div>${linie("vor")}</a><a class="k karte" href="/energie/alt" @click=${weg("energie/alt")}>${glas("uhr", TUERKIS, 46)}<div class="w1"><span class="mm">Aus Home Assistant und von Abrechnungen</span><b>Alte Werte</b></div>${linie("vor")}</a>` : nothing}</div>`;
    if (!this.admin && !d.bereit) return html`<section class="k schmal"><h3>Noch nicht eingerichtet</h3><p class="m">Ein Admin muss zuerst den Stromzähler wählen.</p></section>`;
    if (!d.bereit || (!d.gefuehrt && this.admin)) return html`<sw-fuehrung modul="energie" .plaetze=${d.plaetze} .fertig=${() => this.lade()}></sw-fuehrung>`;
    const l = d.lage, t = this.t;
    if (!t) { this.holeTag(); return html`<p class="m" role="status">Lädt …</p>`; }
    const tag = t.sicht === "tag", s = t.summe, g = tag ? t.gestern : t.vorher, netz = s.netz + s.akku_n, solar = l.hat_solar || s.erz > .05, eigen = s.last > .01 ? Math.max(0, Math.min(100, Math.round((s.direkt + s.akku_s) / s.last * 100))) : 0;
    const teile: [string, number, string][] = [["Sonne direkt", s.direkt, SONNE], ["Speicher", s.akku_s, AKKU], ["Netz", netz, NETZ]], sum = s.direkt + s.akku_s + netz, vorn = tag ? t.heute : t.aktuell;
    const wie = { tag: t.heute ? "gestern bis dahin" : "am Tag davor", woche: "Woche davor", monat: "Monat davor", jahr: "Jahr davor", alle: "" }[t.sicht as Art] + (!tag && t.aktuell ? " bis dahin" : "");
    const zurueck = tag ? !!t.erster && t.tag > t.erster : t.zurueck, seit = t.seit && (tag ? `${uhr(t.seit)} Uhr` : new Date(t.seit * 1000).toLocaleDateString("de", { day: "numeric", month: "long", year: "numeric" }));
    return html`${this.admin ? l.fragen.map((f: any) => this.frage(f)) : nothing}
      <div class="zeitwahl"><div class="k reiter" role="group" aria-label="Zeitraum">${(["tag", "woche", "monat", "jahr", "alle"] as Art[]).map((a) => html`<button aria-pressed=${a === this.art} @click=${() => a !== this.art && this.zu(a)}>${a[0].toUpperCase() + a.slice(1)}</button>`)}</div>
        <div class="blaettern r sp" style=${t.sicht === "alle" ? "justify-content:center;min-height:44px" : ""}><button class="b rund" aria-label="Zurück blättern" ?hidden=${t.sicht === "alle"} ?disabled=${this.tut || !zurueck} @click=${() => this.blaettere(-1)}><span class="gespiegelt">${linie("vor")}</span></button><b role="status">${this.name()}</b><button class="b rund" aria-label="Vor blättern" ?hidden=${t.sicht === "alle"} ?disabled=${this.tut || vorn} @click=${() => this.blaettere(1)}>${linie("vor")}</button></div></div>
      <div class="g2 breit"><div class="stapel">${tag && t.heute ? html`${auffaellig(l)}${fluss(l)}${geradeAn(l)}` : nothing}
        <div class="kacheln">${solar ? kachel("dach", SONNE, "Erzeugt", s.erz, g?.erz, wie) : nothing}${kachel("haus", HAUS, "Verbraucht", s.last, g?.last, wie)}${kachel("netz", NETZ, "Vom Netz", s.bezug, g?.bezug, wie)}${solar ? kachel("hoch", AKKU, "Ins Netz", s.ein, g?.ein, wie) : nothing}</div>
        ${tag ? html`<section class="k"><h2>Verlauf</h2><sw-verlauf .tag=${t}></sw-verlauf></section>` : t.eingetragen.length && !t.balken.some((b: any) => b.da) ? nothing : html`<section class="k"><h2>${{ alle: "Jahr für Jahr", jahr: "Monat für Monat" }[t.sicht as string] ?? "Tag für Tag"}</h2><sw-balken .zeit=${t} .oeffne=${(ab: string) => this.zu(t.sicht === "alle" ? "jahr" : t.sicht === "jahr" ? "monat" : "tag", ab)}></sw-balken></section>`}
        ${tag && t.preise.length > 1 ? html`<sw-preis .heute=${t.preise} .morgen=${t.morgen} .live=${t.heute}></sw-preis>` : nothing}
        ${wohinKarte(t.wohin, this.admin, !!t.eingetragen?.length)}</div>
      <div class="stapel">${solar ? html`<section class="k"><h2>Selbst versorgt</h2><div class="r um" style="justify-content:space-around">${ring(eigen, "ohne Netz")}${s.erz > .05 ? ring(Math.max(0, Math.min(100, Math.round((1 - s.ein / s.erz) * 100))), "selbst genutzt") : nothing}</div></section>` : nothing}
        ${t.geld ? geldKarte(t.geld, l.preis.tarif, this.admin, solar, s.ein) : this.admin ? html`<section class="k"><h2>Geld</h2><div class="r">${glas("euro", GRAU, 46)}<div class="w1"><b>Was kostet dein Strom?</b><span class="mm">Mit dem Preis rechnet die Seite auch in Euro.</span></div></div><button class="b h voll" style="margin-top:12px" @click=${weg("energie/platz/preis")}>Strompreis einrichten</button></section>` : nothing}
        ${solar ? html`<section class="k"><h2>Woher kam der Strom?</h2>${sum > .01 ? html`<div class="anteile" aria-hidden="true">${teile.filter((x) => x[1] / sum > .005).map(([, v, f]) => html`<i style="flex:${v};background:${f}"></i>`)}</div>` : nothing}${teile.filter(([n, v]) => n !== "Speicher" || (l.hat_speicher && !t.eingetragen?.length) || v > .05).map(([n, v, f]) => html`<div class="r sp zeile"><span><i class="stufenfarbe" style="background:${f}"></i>${n}</span><b>${kwh(v)}<span class="mm">${sum > .01 ? Math.round(v / sum * 100) : 0} %</span></b></div>`)}
          ${s.akku_n > .05 ? html`<p class="mm" style="margin-top:6px">Im Netz stecken ${kwh(s.akku_n)}, die der Speicher vorher aus dem Netz geladen hatte.</p>` : nothing}</section>` : nothing}
        ${seit || t.eingetragen?.length || t.uebernommen || t.deckung < .97 || t.nachgeholt || t.ohne_speicher ? html`<section class="k"><h2>Gut zu wissen</h2>${seit ? this.hinweis("uhr", GRAU, `Gezählt seit ${seit}`, t.uebernommen ? "Weiter reicht Home Assistant nicht zurück." : "Ältere Werte lassen sich übernehmen.") : nothing}${t.eingetragen?.length ? this.hinweis("liste", NETZ, `${t.eingetragen.join(", ")} eingetragen`, "nur als Summe, ohne Monate und ohne Grundpreis") : nothing}${t.uebernommen ? this.hinweis("ok", AKKU, tag ? "Übernommen" : "Zum Teil übernommen", "aus Home Assistant, Stunde für Stunde") : nothing}
          ${t.deckung < .97 ? this.hinweis("uhr", ORANGE, `Unvollständig, ${Math.floor(t.deckung * 100)} % gezählt`, "In der übrigen Zeit fehlten Werte.") : nothing}${t.nachgeholt ? this.hinweis("ok", AKKU, "Ein Stück nachgeholt", "aus dem Zählerstand, über die Zeit verteilt") : nothing}${t.ohne_speicher ? this.hinweis("akku", ORANGE, "Zeitweise ohne Speicher", "Der Hausverbrauch ist dann etwas ungenau.") : nothing}</section>` : nothing}
        ${this.admin ? html`<button class="b voll" @click=${weg("energie/plaetze")}>${linie("zahn")}Quellen</button><button class="b voll" @click=${weg("melden")}>${linie("ton")}Meldungen</button>` : nothing}</div></div>`;
  }
  private hinweis = (i: Symbol, f: string, a: string, b: string) => html`<div class="z">${glas(i, f, 36)}<div class="w1"><b>${a}</b><span class="mm">${b}</span></div></div>`;
  private frage(f: any) {
    const sp = f.platz === "speicher", setze = (positiv: boolean) => this.tue(async () => { await ruf("geraete/" + f.id, { richtung: (f.watt > 0) === positiv ? 1 : -1 }, "PUT"); await this.lade(); }, "Danke, die Richtung stimmt jetzt");
    return html`<section class="k" style="margin-bottom:14px"><h2>Eine kurze Frage</h2>${f.geht ? html`<p>${f.name} zeigt gerade <b>${z(f.watt, 0)} W</b>. ${sp ? "Lädt der Speicher, oder gibt er ab?" : "Kaufst du Strom, oder speist du ein?"}</p><div class="r um" style="margin-top:12px"><button class="b h" ?disabled=${this.tut} @click=${() => setze(true)}>${sp ? "Er gibt ab" : "Ich kaufe"}</button><button class="b" ?disabled=${this.tut} @click=${() => setze(false)}>${sp ? "Er lädt" : "Ich speise ein"}</button></div>`
      : html`<p class="m">Bei ${f.name} ist noch offen, was ein positiver Wert bedeutet. Gerade fließt fast nichts, schau später noch einmal herein.</p>`}</section>`;
  }
}

// ---------------------------------------------------------------- Fronius verbinden
class FroniusSuche extends LitElement {
  static properties = { fertig: { attribute: false }, da: { state: true }, tut: { state: true }, fehler: { state: true }, hand: { state: true } };
  declare fertig: (zaehler: boolean) => void; declare da: any[] | null; declare tut: string; declare fehler: string; declare hand: boolean;
  constructor() { super(); this.da = null; this.tut = ""; this.fehler = ""; this.hand = false; }
  createRenderRoot() { return this; }
  private async suche() { this.tut = "suche"; this.fehler = ""; try { this.da = (await ruf("fronius/suche", {})).gefunden; if (!this.da!.length) this.hand = true; } catch (e) { this.fehler = (e as Error).message; } finally { this.tut = ""; } }
  private async verbinde(adresse: string) { this.tut = "verbinde"; this.fehler = ""; try { this.fertig((await ruf("verbindungen/fronius", { adresse })).zaehler); } catch (e) { this.fehler = (e as Error).message; } finally { this.tut = ""; } }
  render() {
    return html`<section class="k"><h2>Fronius, direkt im Heimnetz</h2>${this.da?.length ? this.da.map((x) => html`<div class="z erst">${glas("dach", SONNE, 44)}<div class="w1"><b>Fronius</b><span class="mm">${x.adresse}</span></div><button class="b h" ?disabled=${!!this.tut} @click=${() => this.verbinde(x.adresse)}>${this.tut === "verbinde" ? "Prüft …" : "Verbinden"}</button></div>`) : html`<div class="r">${glas("dach", SONNE, 46)}<div class="w1"><b>Wechselrichter mit Smart Meter</b><span class="mm">Der Server liest nur und schaltet nichts.</span></div></div>`}
      ${this.da && !this.da.length ? html`<p class="m" style="margin-top:10px">Nicht gefunden. Nachts schlafen manche Geräte. Gib sonst die Adresse ein, sie steht im Router.</p>` : nothing}
      ${this.da?.length ? nothing : html`<button class="b ${this.hand ? "" : "h"} voll" style="margin-top:12px" ?disabled=${!!this.tut} @click=${this.suche}>${this.tut === "suche" ? "Sucht …" : this.da ? "Noch einmal suchen" : "Im Heimnetz suchen"}</button>`}
      ${this.hand ? html`<form style="margin-top:14px" @submit=${(e: Event) => { e.preventDefault(); this.verbinde(String(new FormData(e.target as HTMLFormElement).get("adresse"))); }}><label class="feld">Adresse<input name="adresse" required maxlength="100" autocomplete="off" autocapitalize="off" spellcheck="false" placeholder="192.168.1.20"></label><button class="b h" ?disabled=${!!this.tut}>${this.tut === "verbinde" ? "Prüft …" : "Verbinden"}</button></form>` : html`<button class="b voll" style="margin-top:10px" @click=${() => { this.hand = true; }}>Adresse selbst eingeben</button>`}
      ${this.fehler ? html`<p class="fehler" role="alert" style="margin-top:10px">${this.fehler}</p>` : nothing}</section>`;
  }
}
// ---------------------------------------------------------------- Tibber verbinden
class TibberKarte extends LitElement {
  static properties = { fertig: { attribute: false }, neu: { type: Boolean }, tut: { state: true }, fehler: { state: true }, haeuser: { state: true } };
  declare fertig: () => void; declare neu: boolean; declare tut: boolean; declare fehler: string; declare haeuser: any[];
  private s = "";
  constructor() { super(); this.tut = false; this.fehler = ""; this.haeuser = []; this.neu = false; }
  createRenderRoot() { return this; }
  private async los(haus = "") { this.tut = true; this.fehler = ""; try { const r = await ruf("verbindungen/tibber", { schluessel: this.s, haus }); if (r.haeuser.length) this.haeuser = r.haeuser; else { this.s = ""; await this.fertig(); } } catch (e) { this.fehler = (e as Error).message; } finally { this.tut = false; } }
  render() {
    return html`<section class="k"><h2>Tibber, direkt</h2><div class="r">${glas("euro", "#e879f9", 46)}<div class="w1"><b>${this.neu ? "Neuen Schlüssel eintragen" : "Preise für heute und morgen"}</b><span class="mm">Jede Viertelstunde, samt Steuern und Abgaben.</span></div></div>
      ${this.haeuser.length ? html`<p style="margin-top:12px">Um welches Haus geht es?</p>${this.haeuser.map((h) => html`<div class="z">${glas("haus", TUERKIS, 38)}<div class="w1"><b>${h.name}</b><span class="mm">${h.ort}</span></div><button class="b h" ?disabled=${this.tut} @click=${() => this.los(h.id)}>Nehmen</button></div>`)}`
        : html`<form style="margin-top:12px" @submit=${(e: Event) => { e.preventDefault(); this.s = String(new FormData(e.target as HTMLFormElement).get("schluessel")); this.los(); }}><label class="feld">Schlüssel von Tibber<input name="schluessel" type="password" required maxlength="400" autocomplete="off"></label><button class="b h voll" ?disabled=${this.tut}>${this.tut ? "Prüft …" : "Verbinden"}</button></form>
      <details><summary>So bekommst du den Schlüssel</summary><ol class="folge"><li>Öffne <a href="https://developer.tibber.com/settings/access-token" target="_blank" rel="noopener noreferrer">developer.tibber.com</a> und melde dich mit deinem Tibber-Konto an.</li><li>Lege dort einen Zugriffsschlüssel an („Access Token“).</li><li>Kopiere ihn und füge ihn hier ein.</li></ol><p class="mm">Der Schlüssel gilt für dein ganzes Tibber-Konto. Er bleibt auf deinem Server, und der Server fragt damit nur Preise ab.</p></details>`}
      ${this.fehler ? html`<p class="fehler" role="alert" style="margin-top:10px">${this.fehler}</p>` : nothing}</section>`;
  }
}

// ---------------------------------------------------------------- Fester Preis, Vergütung, Grundpreis
class Tarif extends LitElement {
  static properties = { tarif: { attribute: false }, quelle: {}, fertig: { attribute: false }, tut: { state: true }, fehler: { state: true } };
  declare tarif: any; declare quelle: string; declare fertig: () => void; declare tut: boolean; declare fehler: string;
  constructor() { super(); this.tut = false; this.fehler = ""; this.quelle = ""; }
  createRenderRoot() { return this; }
  private async los(e: Event) {
    e.preventDefault();
    const f = new FormData(e.target as HTMLFormElement), d: Record<string, unknown> = { ab: f.get("ab") ?? "immer" };
    this.fehler = "";
    for (const n of ["fest", "verg", "grund"]) { const t = String(f.get(n)).trim().replace(",", "."); if (t && !/^\d{1,4}(\.\d{1,4})?$/.test(t)) { this.fehler = "Bitte nur Zahlen eingeben, zum Beispiel 32,5."; return; } d[n] = t ? +t : null; }
    this.tut = true;
    try { await ruf("energie/tarif", d, "PUT"); await this.fertig(); } catch (x) { this.fehler = (x as Error).message; } finally { this.tut = false; }
  }
  render() {
    const t = this.tarif, da = t.fest != null || t.verg != null || t.grund != null, feld = (n: string, titel: string, ein: string, hilfe: string) => html`<label class="feld">${titel}<span class="mit-einheit"><input name=${n} inputmode="decimal" maxlength="9" autocomplete="off" placeholder="leer" .value=${t[n] != null ? String(t[n]).replace(".", ",") : ""}><span>${ein}</span></span><span class="mm">${hilfe}</span></label>`;
    return html`<form class="k" @submit=${this.los}><h2>Dein Tarif</h2>${feld("fest", "Fester Strompreis", "ct je kWh", this.quelle && this.quelle !== "fest" ? "Springt ein, wo der Preis von oben fehlt, auch für Tage davor." : "Wenn dein Strom immer gleich viel kostet. Mit Steuern, ohne Grundpreis.")}
      ${feld("verg", "Vergütung für Einspeisung", "ct je kWh", "Steht auf der Abrechnung deines Netzbetreibers.")}${feld("grund", "Grundpreis", "€ im Monat", "Alles, was unabhängig vom Verbrauch anfällt.")}
      ${da ? html`<label class="feld">Die Änderung gilt<select name="ab"><option value="immer">von Anfang an</option><option value="heute">ab heute</option></select></label>` : nothing}
      <button class="b ${this.quelle ? "" : "h"} voll" ?disabled=${this.tut}>${this.tut ? "Speichert …" : "Tarif speichern"}</button>${this.fehler ? html`<p class="fehler" role="alert" style="margin-top:10px">${this.fehler}</p>` : nothing}</form>`;
  }
}
customElements.define("sw-tibber", TibberKarte); customElements.define("sw-tarif", Tarif); customElements.define("sw-balken", Balken); customElements.define("sw-preis", Preis); customElements.define("sw-verlauf", Verlauf); customElements.define("sw-energie", EnergieSeite); customElements.define("sw-fronius", FroniusSuche);
