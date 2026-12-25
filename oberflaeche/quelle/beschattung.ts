// Beschattung: Rollläden und Markise auf einer Seite. Räume mit Knöpfen, Fassade mit Sonnenbahn, Schutz, Auswahl und Fahrprobe.
import { LitElement, svg } from "lit";
import { Seite, html, nothing, glas, linie, weg, geh, ruf, sag, schalter, auswahl, chip, frage, type TemplateResult } from "./basis.js";
import { wann } from "./kern.js";
import { uhr, zahl } from "./diagramm.js";
import { sonnenstand, trifft } from "./sonne.js";
import type { HdName } from "./hd.js";
import type { Symbol } from "./symbole.js";
const GRUEN = "#34d399", ORANGE = "#fb923c", BLAU = "#60a5fa", GELB = "#fbbf24", GRAU = "#94a3b8", ROT = "#f87171";
export const SEITEN: [number, string, string][] = [[90, "Ost", "Osten"], [180, "Süd", "Süden"], [270, "West", "Westen"], [0, "Nord", "Norden"]];
const lang = (s: number) => SEITEN.find((x) => x[0] === s)?.[2] ?? "Ohne Seite";
const pos = (r: any): number | null => r.stand.pos ?? (r.stand.zu == null ? null : r.stand.zu ? 100 : 0);
const wo = (r: any) => { const p = pos(r); return !r.stand.da ? "–" : p == null ? "unbekannt" : p <= 2 ? "offen" : p >= 98 ? "zu" : `${p} % zu`; };
const spanne = (l: number[][]) => l.map(([a, b]) => `${uhr(a)} bis ${uhr(b)}`).join(" und ");
const jetztS = () => Date.now() / 1000;
const sonneText = (l: number[][]) => { const j = jetztS(), d = l.find(([a, b]) => a <= j && j < b), n = l.find(([a]) => a > j); return d ? `Sonne bis ${uhr(d[1])}` : n ? `Sonne ab ${uhr(n[0])}` : l.length ? "Sonne ist weg" : "heute keine Sonne"; };

/** Das Fenster von außen. Der Behang ist so weit unten wie in Wirklichkeit. */
export function fensterBild(p: number | null, offen = false, tuer = false) {
  const h = 92 * (p ?? 0) / 100, n = Math.floor(h / 7);
  return html`<div class="fe ${p == null ? "blass" : ""}" aria-hidden="true"><svg viewBox="0 0 200 116" preserveAspectRatio="xMidYMid slice"><rect width="200" height="116" class="fe1"/><rect x="20" y="8" width="160" height=${tuer ? 110 : 104} rx="3" fill="#fff"/><rect x="26" y="14" width="148" height=${tuer ? 102 : 92} class="fe2"/><path d="M26 74 q40 -26 76 -8 t72 -6 V${tuer ? 116 : 106} H26Z" class="fe3"/><path d="M100 14V${tuer ? 116 : 106}" stroke="#fff" stroke-width="7"/>
    ${offen ? svg`<path d="M100 14 L70 24 V112 L100 106Z" fill="#dff0f8" fill-opacity=".85" stroke="#fff" stroke-width="4"/>` : nothing}
    ${h > 3 ? svg`<rect x="26" y="14" width="148" height=${h} class="fe4"/>${Array.from({ length: n + 1 }, (_, i) => svg`<rect x="26" y=${Math.max(14, 14 + h - 6 - i * 7)} width="148" height="6" rx="1.5" class=${i % 2 ? "fe5" : "fe6"}/>`)}` : nothing}<rect x="16" y="4" width="168" height="12" rx="4" fill="#eceff2"/></svg></div>`;
}
/** Das Haus im Kopf der Seite. Sechs Fenster zeigen deine ersten sechs Rollläden. */
function hausSzene(l: any[]) {
  const p = [[322, 100], [392, 100], [488, 100], [322, 150], [488, 150]].map(([x, y], i) => [x, y, (pos(l[i % Math.max(1, l.length)] ?? { stand: { pos: 0 } }) ?? 0) / 100]);
  return html`<div class="szene" aria-hidden="true"><svg viewBox="0 0 620 230" preserveAspectRatio="xMaxYMid slice"><defs><linearGradient id="bhi" x2="0" y2="1"><stop class="sz1"/><stop offset="1" class="sz2"/></linearGradient><radialGradient id="bso"><stop stop-color="#fff6cf"/><stop offset=".3" stop-color="#ffd75e"/><stop offset="1" stop-color="#ffd75e" stop-opacity="0"/></radialGradient></defs><rect width="620" height="230" fill="url(#bhi)"/>
    <g class="nurtag"><circle cx="215" cy="44" r="80" fill="url(#bso)"/><circle cx="215" cy="44" r="22" fill="#ffe486"/></g><g class="nurnacht"><circle cx="215" cy="44" r="16" fill="#f4efd9"/>${[[170, 24], [262, 70], [300, 22], [140, 74]].map(([x, y]) => svg`<circle cx=${x} cy=${y} r="1.6" fill="#fff" fill-opacity=".8"/>`)}</g>
    <ellipse cx="90" cy="206" rx="170" ry="46" class="sz7"/><rect y="196" width="620" height="34" class="sz8"/><path d="M280 92 L430 18 L580 92Z" class="bdach"/><rect x="300" y="90" width="260" height="110" class="bwand"/>${p.map(([x, y, z]) => svg`<rect x=${x} y=${y} width="44" height="46" rx="3" fill="#fff"/><rect x=${x + 4} y=${y + 4} width="36" height="38" class="fe2"/><rect x=${x + 4} y=${y + 4} width="36" height=${38 * z} fill="#c4cad1"/>${Array.from({ length: Math.floor(38 * z / 5) }, (_, k) => svg`<path d="M${x + 4} ${y + 9 + k * 5}h36" stroke="#9aa3ac"/>`)}`)}
    <rect x="392" y="150" width="60" height="50" rx="3" fill="#fff"/><rect x="396" y="154" width="52" height="46" class="fe2"/></svg></div>`;
}

// ---------------------------------------------------------------- Die Fassade mit der Sonnenbahn
class Fassade extends LitElement {
  static properties = { lage: { attribute: false }, seite: { type: Number }, min: { state: true }, laeuft: { state: true }, flach: { state: true } };
  declare lage: any; declare seite: number; declare min: number | null; declare laeuft: boolean; declare flach: boolean;
  private haus: any = null; private lauf = 0; private takt = 0; private wach: MutationObserver | null = null; private weg = false;
  constructor() { super(); this.seite = 180; this.min = null; this.laeuft = false; this.flach = false; }
  createRenderRoot() { return this; }
  connectedCallback() { super.connectedCallback(); this.weg = false; this.takt = window.setInterval(() => { if (this.min == null) this.zeig(); }, 60000); this.wach = new MutationObserver(() => this.baue()); this.wach.observe(document.documentElement, { attributes: true, attributeFilter: ["data-design"] }); if (this.hasUpdated) this.baue(); }
  disconnectedCallback() { super.disconnectedCallback(); this.weg = true; clearInterval(this.takt); cancelAnimationFrame(this.lauf); this.laeuft = false; this.wach?.disconnect(); this.haus?.weg(); this.haus = null; }
  firstUpdated() { this.baue(); }
  private get jetzt() { return Math.max(0, Math.min(1439, (jetztS() - this.lage.von) / 60)); }
  private get zeit() { return this.min ?? this.jetzt; }
  private get daten() {
    const l = this.lage;
    return { ort: l.ort, von: l.von, haus: l.haus, solar: l.solar, fenster: l.liste.map((r: any) => ({ id: r.id, seite: r.seite, name: r.name, etage: r.etage, tuer: r.tuer, zu: Math.round((pos(r) ?? 0) / 5) / 20 })), markisen: l.markisen.map((m: any) => ({ seite: m.seite, p: m.pos / 100 })) };
  }
  private async baue() {
    try {
      const { Haus } = await import("./haus3d.js"), el = this.querySelector<HTMLElement>(".buehne");
      if (this.weg || !el) return;
      this.haus?.weg(); this.haus = null;
      const w = document.documentElement.dataset;
      this.haus = new Haus(el, { d: this.daten, seite: this.seite, min: this.zeit, hell: w.design === "hell", ruhig: w.bewegung === "wenig" || matchMedia("(prefers-reduced-motion:reduce)").matches });
      this.flach = false;
    } catch (e) { console.warn("3D geht hier nicht:", e); this.haus = null; this.flach = true; }
  }
  updated(c: Map<string, unknown>) { if (!this.haus) return; if (c.has("lage")) this.haus.setze(this.daten); if (c.has("seite") && c.get("seite") !== undefined) this.haus.waehle(this.seite); }
  private zeig() { this.haus?.zeige(this.zeit); this.requestUpdate(); }
  private halt() { cancelAnimationFrame(this.lauf); this.laeuft = false; }
  private spiel() {
    if (this.laeuft) return this.halt();
    const l = this.lage, hell: number[] = []; for (let m = 0; m < 1440; m += 5) if (sonnenstand(l.ort.lat, l.ort.lon, l.von + m * 60)[0] > -1) hell.push(m);
    const a = hell[0] ?? 0, z = hell.at(-1) ?? 1439; let m = this.zeit; if (m < a || m > z - 5) m = a;
    this.laeuft = true; let v = performance.now();
    const f = (t: number) => { m = Math.min(z, m + Math.max(0, Math.min(60, t - v)) * (z - a) / 14000); v = t; this.min = m; this.zeig(); if (m < z) this.lauf = requestAnimationFrame(f); else this.laeuft = false; };
    this.lauf = requestAnimationFrame(f);
  }
  /** Für Geräte ohne 3D: dieselbe Bahn als einfache Zeichnung. */
  private einfach() {
    const l = this.lage, W = 1000, H = 560, hz = 450, X = (a: number) => W / 2 + (((a - 180 + 540) % 360) - 180) / 130 * W / 2, Y = (h: number) => hz - h / 66 * 390, ri = this.seite + l.haus.dreh, ab = l.haus.weg[this.seite];
    const p = Array.from({ length: 145 }, (_, i) => sonnenstand(l.ort.lat, l.ort.lon, l.von + i * 600)), oben = p.filter(([h]) => h > 0), an = oben.filter(([h, a]) => trifft(h, a, ri, ab)), pkt = (q: number[][]) => q.map(([h, a]) => `${X(a).toFixed(0)},${Y(h).toFixed(0)}`).join(" "), [h, a] = sonnenstand(l.ort.lat, l.ort.lon, l.von + this.zeit * 60);
    const f = l.liste.filter((r: any) => r.seite === this.seite), b = 560 / Math.max(1, f.length);
    return html`<svg class="flachbild" viewBox="0 0 ${W} ${H}" role="img" aria-label="Sonnenbahn heute"><rect y=${hz} width=${W} height="110" fill="#3f7a52"/><path d="M180 340 L500 250 L820 340Z" fill="#8d5140"/><rect x="220" y="340" width="560" height="160" fill="#e8dccb"/>
      ${f.map((r: any, i: number) => { const x = 220 + b * i + b * .2, w = b * .6; return svg`<rect x=${x - 6} y="362" width=${w + 12} height="92" fill=${h > 0 && trifft(h, a, ri, ab) ? "#fbbf24" : "#fff"}/><rect x=${x} y="368" width=${w} height="80" fill="#8fc6e2"/><rect x=${x} y="368" width=${w} height=${(pos(r) ?? 0) * .8} fill="#b8bfc7"/><text x=${x + w / 2} y="482" text-anchor="middle" font-size="20" font-weight="600" fill="#3a2a1a">${r.name.slice(0, 14)}</text>`; })}<polyline points=${pkt(oben)} fill="none" stroke="#ffdf94" stroke-width="4" stroke-dasharray="2 11" stroke-linecap="round"/><polyline points=${pkt(an)} fill="none" stroke="#ffbe2e" stroke-width="10" stroke-linecap="round"/>${h > 0 ? svg`<circle cx=${X(a)} cy=${Y(h)} r="24" fill="#ffe486"/>` : nothing}</svg>`;
  }
  render() {
    const l = this.lage, m = this.zeit, t = `${String(Math.floor(m / 60)).padStart(2, "0")}:${String(Math.floor(m % 60)).padStart(2, "0")}`, [h, a] = sonnenstand(l.ort.lat, l.ort.lon, l.von + m * 60);
    const f = l.liste.filter((r: any) => r.seite === this.seite), scheint = trifft(h, a, this.seite + l.haus.dreh, l.haus.weg[this.seite]);
    return html`<div class="buehne" role="img" aria-label="Haus mit Sonnenbahn, ${lang(this.seite)}, ${t} Uhr">${this.flach ? this.einfach() : nothing}</div>
      <div class="zieh"><button class="b rund" aria-label=${this.laeuft ? "Anhalten" : "Tag abspielen"} @click=${() => this.spiel()}>${this.laeuft ? linie("stop") : html`<svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true"><path d="M4 2l10 6-10 6Z" fill="currentColor"/></svg>`}</button><input type="range" min="0" max="1439" step="5" .value=${String(Math.round(m))} aria-label="Uhrzeit" aria-valuetext="${t} Uhr" @input=${(e: any) => { this.halt(); this.min = +e.target.value; this.zeig(); }}><b>${t}</b>${this.min != null ? html`<button class="b" @click=${() => { this.halt(); this.min = null; this.zeig(); }}>Jetzt</button>` : nothing}</div>
      <div class="fz">${f.map((r: any) => html`<a href="/beschattung/r/${r.id}" class=${scheint ? "an" : ""} @click=${weg("beschattung/r/" + r.id)}><i></i><b>${r.name}</b><em>${wo(r)}</em></a>`)}${l.markisen.filter((x: any) => x.seite === this.seite).map((x: any) => html`<a href="/markise" @click=${weg("markise")}><i style="background:${ORANGE}"></i><b>${x.name}</b><em>${x.pos ? `${x.pos} % draußen` : "drin"}</em></a>`)}${f.length ? nothing : html`<p class="mm">Auf dieser Seite ist noch kein Rollladen.</p>`}</div>`;
  }
}
customElements.define("sw-fassade", Fassade);

// ---------------------------------------------------------------- Fahren
const nenne = (l: any[]) => l.map((x) => `${x.name}: ${x.grund}`).join(". ");
async function alle(s: Seite, l: any, was: string) {
  let trotz = false;
  if (was !== "halt" && l.frost) { if (!(await frage("Trotzdem fahren?", `${l.frost}.`, "Fahren"))) return; trotz = true; }
  await s.tue(async () => { const r = await ruf("beschattung/alle", { was, trotz }); sag(was === "halt" ? (r.zahl ? "Angehalten" : "Gerade fährt keiner") : !r.zahl && !r.ohne.length ? `Alle sind schon ${was === "hoch" ? "oben" : "unten"}` : r.ohne.length ? `Nicht dabei: ${nenne(r.ohne)}` : `${r.zahl === 1 ? "Einer fährt" : `${r.zahl} fahren`} ${was}`); await s.lade(); });
}
async function fahr(s: Seite, r: any, ziel: number | "halt") {
  const f = ziel === "halt" ? "" : r.frage[ziel === 0 ? "hoch" : ziel === 100 ? "zu" : "halb"];
  if (f && !(await frage("Trotzdem fahren?", `${r.name}: ${f}.`, "Fahren"))) return;
  await s.tue(async () => { await ruf(`beschattung/${r.id}/fahren`, { ziel, trotz: !!f }); await s.lade(); });
}
const alleKnoepfe = (s: Seite, l: any) => html`<div class="fahr"><button class="b" ?disabled=${s.tut} @click=${() => alle(s, l, "hoch")}>${linie("rein")}Alle hoch</button><button class="b" ?disabled=${s.tut} @click=${() => alle(s, l, "halt")}>${linie("stop")}Stopp</button><button class="b" ?disabled=${s.tut} @click=${() => alle(s, l, "runter")}>${linie("raus")}Alle runter</button></div>`;
function zustand(r: any): [string, string, string] {
  const f = r.verlauf[0], s = r.stand;
  if (r.fehlt) return ["gibt es in Home Assistant nicht mehr", "Fehlt", ROT];
  if (!s.da) return ["Home Assistant erreicht ihn nicht", "Keine Verbindung", ROT];
  if (!r.probe) return ["Der Server fährt ihn noch nicht", "Fahrprobe fehlt", BLAU];
  if (s.faehrt) return [`fährt ${s.faehrt}`, "In Fahrt", BLAU];
  const wer = !f ? "noch nicht gefahren" : f.wer === "Server" ? `${f.grund || "vom Server"}, ${wann(f.zeit)}` : `${f.wer === "Hand" ? "am Schalter" : `von ${f.wer}`}, ${wann(f.zeit)}`;
  if (f?.stand === "fehlt") return [f.text || "bitte nachsehen", "Nicht angekommen", ORANGE];
  if (r.offen) return [wer, r.tuer ? "Tür ist offen" : "Fenster ist offen", ORANGE];
  if (r.gesperrt) return [r.gesperrt, "Zu windig", ORANGE];
  return [wer, f?.wer === "Server" ? "Schutz" : f && f.stand === "gestoppt" ? "Angehalten" : "Bereit", GRUEN];
}
export function rolloKarte(l: any) {
  const p = l?.liste?.filter((r: any) => r.probe) ?? []; if (!p.length) return nothing;
  const zu = p.filter((r: any) => (pos(r) ?? 0) > 2).length;
  return html`<section class="k"><h2>Rollläden</h2><a class="z" href="/beschattung" @click=${weg("beschattung")}>${glas("rollo", "", 40)}<div class="w1"><b>${!zu ? "Alle sind offen" : zu === p.length ? "Alle sind unten" : `${zu} von ${p.length} sind unten`}</b><span class="mm">${l.sturm || l.frost || (l.haus.sturm ? "Bei Sturm schützt der Server sie" : "Du fährst sie, der Server schaut zu")}</span></div>${linie("vor", 18)}</a></section>`;
}

interface Lauf { id: number; stand: "wartet" | "laeuft" | "ok" | "fehler"; soll?: string; text?: string; sah: string }
class Beschattung extends Seite {
  static properties = { ...Seite.properties, seite: { state: true }, wahl: { state: true }, lauf: { state: true }, probt: { state: true }, kontakte: { state: true }, q: { state: true } };
  declare seite: number; declare wahl: { liste: any[]; an: Set<string> } | null; declare lauf: Lauf[]; declare probt: number; declare kontakte: any[] | null; declare q: string;
  private uhr = 0; private abbruch = false;
  hoert = ["rollo", "markise", "verbindungen", "werte", "einstellungen"];
  constructor() { super(); this.seite = -1; this.wahl = null; this.lauf = []; this.probt = 0; this.kontakte = null; this.q = ""; }
  connectedCallback() { super.connectedCallback(); this.uhr = window.setInterval(() => this.lade(), 60000); }
  disconnectedCallback() { super.disconnectedCallback(); clearInterval(this.uhr); this.abbruch = true; }
  async hole() {
    const [b, m] = await Promise.all([ruf("beschattung"), ruf("module/markise")]), was = this.teil.split("/")[0];
    if (was === "wahl" && !this.wahl) { const w = await ruf("beschattung/wahl").catch((e) => { this.fehler = e.message; return { liste: [] }; }); this.wahl = { liste: w.liste, an: new Set(w.liste.filter((x: any) => x.da).map((x: any) => x.fremd + "|" + x.e)) }; }
    if (was === "r" && !this.kontakte && this.admin) this.kontakte = (await ruf("beschattung/kontakte").catch(() => ({ liste: [] }))).liste;
    return { l: b.lage, m };
  }
  willUpdate(c: Map<PropertyKey, unknown>) { super.willUpdate(c); if (c.has("teil")) { const a = this.teil.split("/")[0]; if (a !== "wahl") this.wahl = null; if (a !== "probe") { this.lauf = []; this.abbruch = true; } if (a !== "r") this.kontakte = null; } }
  private setze = (p: string, d: object, t = "Gespeichert") => this.tue(async () => { await ruf("beschattung/" + p, d, "PUT"); await this.lade(); }, t);

  inhalt(): TemplateResult {
    const [was, i] = this.teil.split("/"), { l, m } = this.d, r = l.liste.find((x: any) => String(x.id) === i);
    if (this.admin && was === "wahl") return this.waehlen();
    if (this.admin && was === "probe") return this.fahrprobe();
    if (was === "r" && r) return this.einzeln(r);
    if (!l.liste.length && !m.bereit) return this.leer();
    const tab = was === "fassade" || was === "automatik" ? was : "";
    if (this.seite < 0) this.seite = this.sonnenseite();
    return html`<div class="stapel">${tab ? nothing : this.kopf()}<div class="k reiter breit" role="group" aria-label="Ansicht">${[["", "Räume"], ["fassade", "Fassade"], ["automatik", "Automatik"]].map(([k, t]) => html`<button aria-pressed=${k === tab} @click=${() => geh("beschattung" + (k ? "/" + k : ""), true)}>${t}</button>`)}</div>${tab === "fassade" ? this.fassade() : tab === "automatik" ? this.automatik() : this.raeume()}</div>`;
  }
  private leer() {
    const ha = html`<button class="b h" @click=${weg("beschattung/wahl")}>Rollläden auswählen</button>`;
    return html`<section class="k held marke">${hausSzene([])}<div class="heldtext"><p class="hallo">Rollläden und Markise</p><p class="satz">${this.admin ? "Wähle aus, was der Server fahren soll. Danach prüft ihr zusammen die Richtung." : "Ein Admin muss zuerst Rollläden oder eine Markise auswählen."}</p>${this.admin ? html`<div class="fahr">${ha}<button class="b" @click=${weg("markise")}>Markise einrichten</button></div>` : nothing}</div></section>`;
  }
  /** Die Seite, auf die gerade die Sonne scheint, sonst die mit den meisten Rollläden. */
  private sonnenseite() {
    const l = this.d.l, j = jetztS(), zahl = (s: number) => l.liste.filter((r: any) => r.seite === s).length, an = SEITEN.map((s) => s[0]).filter((s) => l.sonne[s].some(([a, b]: number[]) => a <= j && j < b)).sort((a, b) => zahl(b) - zahl(a));
    return an[0] ?? SEITEN.map((s) => s[0]).sort((a, b) => zahl(b) - zahl(a))[0] ?? 180;
  }

  // ---- Räume
  private kopf() {
    const l = this.d.l, p = l.liste.filter((r: any) => r.probe), unten = p.filter((r: any) => (pos(r) ?? 0) > 2), fehlt = l.liste.length - p.length, weg_ = p.filter((r: any) => !r.stand.da || r.verlauf[0]?.stand === "fehlt"), faehrt = p.filter((r: any) => r.stand.faehrt).length, auf = p.filter((r: any) => r.offen);
    if (!l.liste.length) return html`<section class="k held marke">${hausSzene([])}<div class="heldtext"><p class="hallo">Noch keine Rollläden</p><p class="satz">Deine Markise ist da. Rollläden kommen dazu, wenn du sie auswählst.</p>${this.admin ? html`<div class="fahr"><button class="b h" @click=${weg("beschattung/wahl")}>Rollläden auswählen</button></div>` : nothing}</div></section>`;
    const lage: [string, string] = weg_.length ? ["Bitte nachsehen", "var(--s3)"] : l.sturm ? [l.haus.sturm ? "Schützt bei Sturm" : "Sturm", l.haus.sturm ? "var(--gut)" : "var(--s2)"] : fehlt ? ["Fast fertig", "var(--bl)"] : l.haus.sturm ? ["Bei Sturm geschützt", "var(--gut)"] : ["Nur Knöpfe", "var(--bl)"];
    const titel = faehrt ? (faehrt === 1 ? "Einer fährt" : `${faehrt} fahren`) : !p.length ? "Es fehlt die Fahrprobe" : !unten.length ? "Alle sind offen" : unten.length === p.length ? "Alle sind unten" : `${unten.length} von ${p.length} sind unten`;
    const satz = l.sturm ? `${l.sturm}.${l.haus.sturm ? " Halb geschlossene fährt der Server ganz auf oder ganz zu." : " Fahre halb geschlossene ganz auf oder ganz zu."}` : l.frost ? `${l.frost}.` : weg_.length ? `${weg_.map((r: any) => r.name).join(", ")}: ${weg_[0].stand.da ? "nicht angekommen" : "keine Verbindung"}.` : fehlt ? `${fehlt === 1 ? "Ein Rollladen fährt" : `${fehlt} Rollläden fahren`} erst nach der Fahrprobe.` : auf.length ? `${auf.map((r: any) => r.name).join(", ")}: ${auf[0].tuer ? "Tür" : "Fenster"} ist offen und bleibt bei „Alle runter“ oben.` : "Gerade spricht nichts gegen das Fahren.";
    return html`<section class="k held marke">${hausSzene(l.liste)}<div class="heldtext"><div class="r um"><span class="c lage" style="--cc:${lage[1]}"><i></i>${lage[0]}</span>${l.temp != null ? html`<span class="c">${zahl(l.temp)} °C draußen</span>` : nothing}</div><p class="hallo" role="status">${titel}</p><p class="satz">${satz}</p>
      ${p.length ? alleKnoepfe(this, l) : nothing}${fehlt && this.admin ? html`<button class="b h" @click=${weg("beschattung/probe")}>Fahrprobe starten</button>` : nothing}</div></section>`;
  }
  private kacheln() {
    const l = this.d.l, k = (b: Symbol | HdName, t: string, v: string, e: string, f: string, u: string) => html`<div class="k kz" style="--zf:var(--w-${f})"><span class="r">${glas(b, "", 32)}<span>${t}</span></span><b>${v}${e ? html`<small>${e}</small>` : nothing}</b><span class="mm">${u}</span></div>`;
    const [h, a] = l.ort ? sonnenstand(l.ort.lat, l.ort.lon, jetztS()) : [null, 0], auf = h == null ? [] : SEITEN.filter(([s]) => trifft(h, a, s + l.haus.dreh, l.haus.weg[s])).map((s) => s[2]), p = l.liste.filter((r: any) => r.probe), zu = p.filter((r: any) => (pos(r) ?? 0) > 2).length;
    return html`<div class="kzreihe vierer" role="group" aria-label="Jetzt">${k("sonne", "Sonne", h == null ? "–" : h > 0 ? String(Math.round(h)) : "weg", h != null && h > 0 ? "°" : "", h != null && h > 0 ? "sonne" : "neutral", h == null ? "es fehlt dein Ort" : h <= 0 ? "unter dem Horizont" : auf.length ? `auf ${auf.join(" und ")}` : "trifft keine Seite")}
      ${k("thermo", "Draußen", l.temp == null ? "–" : zahl(l.temp), l.temp == null ? "" : "°C", l.frost ? "info" : "warnung", l.frost ? "nass und kalt" : l.temp == null ? "kein Wert" : l.wolken != null ? `${l.wolken} % Wolken` : "laut Vorhersage")}
      ${k("wind", "Böen", l.wind ? zahl(l.wind.wert) : "–", l.wind ? "km/h" : "", l.sturm ? "warnung" : "info", l.wind ? `Sturm ab ${l.haus.ab}, ${l.wind.von}` : "kein Messwert")}${k("rollo", "Unten", String(zu), `von ${p.length}`, "neutral", p.length ? "ganz oder halb" : "nach der Fahrprobe")}</div>`;
  }
  private raeume() {
    const l = this.d.l, g = [...SEITEN.map((s) => s[0]), -1].map((s) => [s, l.liste.filter((r: any) => r.seite === s)] as [number, any[]]).filter((x) => x[1].length), ohne = l.liste.some((r: any) => r.seite < 0);
    return html`<div class="heute"><div class="stapel">${this.kacheln()}${g.map(([s, r]) => html`<section class="hausseite"><h2><span>${lang(s)}</span><span class="mm">${s < 0 ? "Tippe einen an und wähle die Seite" : l.ort ? sonneText(l.sonne[s]) : ""}</span></h2><div class="rg">${r.map((x: any) => this.karte(x))}</div></section>`)}</div>
      <div class="stapel seite">${this.markise()}${ohne && this.admin ? html`<section class="k"><div class="r">${glas("kompass", "", 42)}<div class="w1"><b>Wo sind deine Fenster?</b><span class="mm">Mit der Hausseite zeigt „Fassade“, wann die Sonne hereinscheint.</span></div></div></section>` : nothing}
        ${this.admin ? html`<div class="r dreier spaet"><button class="b w1" @click=${weg("beschattung/wahl")}>${linie("zahn")}Auswählen</button><button class="b w1" @click=${weg("beschattung/probe")}>${linie("rollo")}Fahrprobe</button></div>` : nothing}</div></div>`;
  }
  private karte(r: any) {
    const [u, t, f] = zustand(r), s = r.stand, aus = this.tut || !s.da || !r.probe, p = pos(r);
    return html`<div class="k rl"><a href="/beschattung/r/${r.id}" aria-label="${r.name} öffnen" @click=${weg("beschattung/r/" + r.id)}>${fensterBild(p, r.offen === true, r.tuer)}<div class="r sp"><b>${r.name}</b><b>${wo(r)}</b></div><span class="mm">${u}</span></a>${chip(t, f)}
      <div class="vier4"><button class="b" aria-label="${r.name} auf" ?disabled=${aus} @click=${() => fahr(this, r, 0)}>Auf</button>${s.faehrt && s.halt ? html`<button class="b h" aria-label="${r.name} anhalten" ?disabled=${aus} @click=${() => fahr(this, r, "halt")}>Stopp</button>` : nothing}<button class="b" aria-label="${r.name} zu" ?disabled=${aus || !!r.gesperrt} @click=${() => fahr(this, r, 100)}>Zu</button>${s.stellung && !(s.faehrt && s.halt) ? html`<button class="b" aria-label="${r.name} auf ${r.schatten} Prozent" ?disabled=${aus || !!r.gesperrt} @click=${() => fahr(this, r, r.schatten)}>Schatten</button>` : nothing}</div></div>`;
  }
  private markise() {
    const m = this.d.m;
    if (!m.bereit) return this.admin ? html`<section class="k spaet"><h2>Markise</h2><a class="z" href="/markise" @click=${weg("markise")}>${glas("markise", GRAU, 40)}<div class="w1"><b>Noch keine ausgewählt</b><span class="mm">Der Server kann sie bei Wind einfahren.</span></div>${linie("vor", 18)}</a></section>` : nothing;
    return html`<section class="k"><h2>Markise</h2>${m.lage.liste.map((x: any) => html`<a class="z" href="/markise" @click=${weg("markise")}>${glas("markise", x.stand.da ? "" : GRAU, 40)}<div class="w1"><b>${x.titel}</b><span class="mm">${m.lage.liste.length > 1 ? x.name + ". " : ""}${x.satz}</span></div>${linie("vor", 18)}</a>`)}</section>`;
  }

  // ---- Fassade
  private fassade() {
    const l = this.d.l, fest = !this.admin || this.tut;
    if (!l.ort) return html`<section class="k schmal"><h3>Es fehlt dein Ort</h3><p class="m">Ohne ihn weiß der Server nicht, wo die Sonne steht.</p>${this.admin ? html`<button class="b h" style="margin-top:12px" @click=${weg("verbindungen/ort")}>Ort eingeben</button>` : nothing}</section>`;
    const zahl_ = (s: number) => { const n = l.liste.filter((r: any) => r.seite === s).length; return n === 1 ? "ein Rollladen" : n ? `${n} Rollläden` : "kein Rollladen"; };
    return html`<div class="heute"><div class="stapel"><section class="k"><h2>Fassade und Sonnenbahn</h2><div class="reiter klein mulde seitenwahl" role="group" aria-label="Seite des Hauses">${SEITEN.map(([s, t]) => html`<button aria-pressed=${s === this.seite} @click=${() => { this.seite = s; }}>${t}</button>`)}</div><sw-fassade .lage=${l} .seite=${this.seite}></sw-fassade>
        <div class="legende"><span><i style="background:${GELB}"></i>scheint auf diese Seite</span><span><i class="strich" style="border-color:${GELB}"></i>Sonnenbahn heute</span></div><p class="mm" style="margin-top:8px">Wisch im Bild, um das Haus zu drehen. Das Haus ist ein Muster, die Sonnenbahn gilt für deinen Ort.</p></section></div>
      <div class="stapel seite"><section class="k"><h2>Sonne je Seite, heute</h2>${SEITEN.map(([s, , t]) => html`<div class="z">${glas("sonne", l.sonne[s].length ? "" : GRAU, 34)}<div class="w1"><b>${t}</b><span class="mm">${zahl_(s)}</span></div><b class="wert rechtsum">${l.sonne[s].length ? spanne(l.sonne[s]) : "keine"}</b></div>`)}<p class="mm" style="margin-top:8px">Bei klarem Himmel.</p></section>
        ${this.admin ? html`<section class="k"><h2>Dein Haus</h2>${auswahl("Steht es schräg?", String(l.haus.dreh), [["0", "Nein"], ["15", "15° nach rechts"], ["30", "30° nach rechts"], ["45", "45° nach rechts"], ["-15", "15° nach links"], ["-30", "30° nach links"], ["-45", "45° nach links"]], (v) => this.setze("haus", { dreh: +v }), fest)}<p class="mm">Nach rechts heißt: Die Südseite schaut Richtung Westen.</p>
          <h2 style="margin-top:18px">Steht etwas im Weg?</h2>${SEITEN.map(([s, , t]) => auswahl(t, String(l.haus.weg[s]), [["5", "nein"], ["15", "wenig"], ["25", "deutlich"], ["35", "sehr viel"]], (v) => this.setze("haus", { weg: { [s]: +v } }), fest))}<p class="mm" style="margin-top:8px">Haus, Baum oder Hügel gegenüber. Das gelbe Band wird dann kürzer.</p></section>` : nothing}</div></div>`;
  }

  // ---- Automatik
  private automatik() {
    const l = this.d.l, h = l.haus, fest = !this.admin || this.tut, regel = (b: Symbol, t: string, u: string) => html`<div class="z">${glas(b, "", 36)}<div class="w1"><b>${t}</b><span class="mm">${u}</span></div></div>`;
    return html`<div class="g2"><div class="stapel"><section class="k"><h2>Das macht der Server von selbst</h2>${schalter("Bei Sturm nie halb", "Er fährt halb geschlossene Rollläden ganz auf oder ganz zu, was näher liegt. Ist das Fenster offen, immer auf", h.sturm, (v) => this.setze("haus", { sturm: v }, v ? "Der Server schützt sie bei Sturm" : "Der Server fährt nichts mehr von selbst"), fest)}
        ${auswahl("Ab Böen von", String(h.ab), [["50", "50 km/h"], ["62", "62 km/h"], ["75", "75 km/h"], ["89", "89 km/h"]], (v) => this.setze("haus", { ab: +v }), fest || !h.sturm)}<p class="mm" style="margin-top:10px">Außenjalousien und Stoffrollos fährt er dabei hoch, ab ihrer eigenen Windgrenze. Die Art stellst du beim einzelnen Rollladen ein.</p></section></div>
      <div class="stapel"><section class="k"><h2>Gilt immer</h2>${regel("fenster", "Tür oder Fenster offen", "fährt bei „Alle runter“ nicht mit. Geht die Tür unterwegs auf, hält er an")}${regel("schild", "Tür ohne Kontakt", "fährt nie von selbst und nicht mit „Alle runter“ herunter. So sperrt er dich nicht aus")}${regel("schnee", "Frost und Nässe", "Unter 4 °C nach Regen oder Schnee fährt er nichts von selbst. Du wirst vorher gefragt")}</section>
        ${this.d.m.bereit ? html`<button class="b voll" @click=${weg("markise")}>Regeln der Markise</button>` : nothing}</div></div>`;
  }

  // ---- Ein Rollladen
  private einzeln(r: any) {
    const fest = !this.admin || this.tut, s = (d: object, t?: string) => this.setze(String(r.id), d, t), [u, t, f] = zustand(r), st = r.stand, aus = this.tut || !st.da || !r.probe, p = pos(r), k = r.kontakt ? r.kontakt.fremd + "|" + r.kontakt.e : "", kl = this.kontakte ?? [];
    const kopf = html`<section class="k">${fensterBild(p, r.offen === true, r.tuer)}<div class="r sp" style="margin-top:12px"><h3>${r.name}</h3><b>${wo(r)}</b></div><p class="mm">${u}</p>${chip(t, f)}
      ${r.probe ? html`<div class="fahr"><button class="b" ?disabled=${aus} @click=${() => fahr(this, r, 0)}>Auf</button>${st.halt ? html`<button class="b" ?disabled=${aus} @click=${() => fahr(this, r, "halt")}>Stopp</button>` : nothing}<button class="b" ?disabled=${aus || !!r.gesperrt} @click=${() => fahr(this, r, 100)}>Zu</button></div>
        ${st.stellung && st.da ? html`<label class="stellung"><span class="nurlese">Wie weit zu, in Prozent</span><input type="range" min="0" max="100" step="5" .value=${String(p ?? 0)} ?disabled=${aus || !!r.gesperrt} @input=${(e: any) => { e.target.nextElementSibling.textContent = e.target.value + " %"; }} @change=${async (e: any) => { await fahr(this, r, +e.target.value); const q = pos(this.d.l.liste.find((x: any) => x.id === r.id) ?? r) ?? 0; e.target.value = String(q); e.target.nextElementSibling.textContent = q + " %"; }}><b>${p ?? 0} %</b></label><p class="mm">0 % ist offen, 100 % ist zu.</p>` : nothing}` : this.admin ? html`<button class="b h voll" style="margin-top:12px" @click=${weg("beschattung/probe")}>Fahrprobe starten</button>` : nothing}</section>`;
    const zusatz: Record<string, string> = { laeuft: "fährt gerade", fehlt: "nicht angekommen", gestoppt: "angehalten", abgebrochen: "abgebrochen", offen: "ohne Rückmeldung" };
    const verlauf = html`<section class="k"><h2>Was er getan hat</h2>${r.verlauf.length ? r.verlauf.map((x: any) => html`<div class="z">${glas(x.stand === "fehlt" ? "achtung" : x.wer === "Server" ? "schild" : "person", x.stand === "fehlt" ? ORANGE : x.wer === "Server" ? GRUEN : "", 36)}<div class="w1"><b>${x.ziel === 0 ? "Hoch" : x.ziel === 100 ? "Runter" : `Auf ${x.ziel} % zu`}${zusatz[x.stand] ? html`<span class="mm">${zusatz[x.stand]}${x.text ? `: ${x.text}` : ""}</span>` : nothing}</b><span class="mm">${wann(x.zeit)} · ${x.wer === "Server" ? x.grund : x.wer === "Hand" ? "am Schalter oder in Home Assistant" : `von ${x.wer}`}</span></div></div>`) : html`<p class="m">Noch nichts. Hier steht jede Fahrt mit ihrem Grund.</p>`}</section>`;
    if (!this.admin) return html`<div class="g2">${kopf}${verlauf}</div>`;
    return html`<div class="g2"><div class="stapel">${kopf}${verlauf}</div><div class="stapel"><section class="k"><h2>Wo ist er?</h2>${auswahl("Seite des Hauses", String(r.seite), [["-1", "wählen"], ...SEITEN.map(([v, , x]) => [String(v), x] as [string, string])], (v) => s({ seite: +v }), fest)}${auswahl("Stockwerk", String(r.etage), [["0", "unten"], ["1", "oben"]], (v) => s({ etage: +v }), fest)}
          <label class="feld" style="margin-top:14px">Name<input type="text" maxlength="40" .value=${r.name} ?disabled=${fest} @change=${(e: any) => s({ name: e.target.value })}></label></section>
      <section class="k"><h2>Tür oder Fenster</h2>${schalter("Das ist eine Tür", "Ohne Kontakt schließt der Server sie nie von selbst", r.tuer, (v) => s({ tuer: v }), fest)}${auswahl("Kontakt", k, [["", "keiner"], ...(k && !kl.some((x) => x.fremd + "|" + x.e === k) ? [[k, "ausgewählt"] as [string, string]] : []), ...kl.map((x) => [x.fremd + "|" + x.e, x.name + (x.raum ? `, ${x.raum}` : "")] as [string, string])], (v) => { const x = kl.find((y) => y.fremd + "|" + y.e === v); s({ kontakt: x ? { fremd: x.fremd, e: x.e } : null }); }, fest)}
          <p class="mm" style="margin-top:8px">${r.kontakt ? r.offen == null ? "Der Kontakt meldet gerade nichts." : `Gerade ${r.offen ? "offen" : "geschlossen"}.` : "Mit Kontakt bleibt er oben, solange offen ist."}</p></section>
      <section class="k"><h2>Behang</h2>${auswahl("Art", r.art, [["rollladen", "Rollladen"], ["jalousie", "Außenjalousie"], ["stoff", "Stoffrollo außen"]], (v) => s({ art: v }), fest)}${r.art !== "rollladen" ? auswahl("Im Wind hochfahren ab", String(r.grenze), [...new Set([30, 38, 45, 50, 60, r.grenze])].sort((a, b) => a - b).map((v) => [String(v), `${v} km/h`] as [string, string]), (v) => s({ grenze: +v }), fest) : nothing}
          ${st.stellung ? auswahl("Knopf „Schatten“", String(r.schatten), [50, 60, 70, 80, 90].map((v) => [String(v), `${v} % zu`] as [string, string]), (v) => s({ schatten: +v }), fest) : nothing}</section>
      <button class="b voll" ?disabled=${fest} @click=${async () => { if (await frage("Nicht mehr fahren?", `Der Server lässt „${r.name}“ dann in Ruhe. In Home Assistant ändert sich nichts.`, "Entfernen", { rot: true })) { if (await this.tue(() => ruf("beschattung/" + r.id, undefined, "DELETE"))) geh("beschattung"); } }}>Rollladen entfernen</button></div></div>`;
  }

  // ---- Auswählen
  private waehlen() {
    const w = this.wahl; if (!w) return html`<p class="m" role="status">Lädt …</p>`;
    const id = (x: any) => x.fremd + "|" + x.e, q = this.q.trim().toLowerCase(), l = w.liste.filter((x) => !q || `${x.name} ${x.raum}`.toLowerCase().includes(q)), alleAn = l.every((x) => w.an.has(id(x))), um = (x: any) => { w.an.has(id(x)) ? w.an.delete(id(x)) : w.an.add(id(x)); this.requestUpdate(); };
    if (!w.liste.length) return html`<section class="k schmal"><h3>Keine Rollläden gefunden</h3><p class="m">Der Server zeigt Rollläden, die Home Assistant kennt. Tore und Markisen stehen hier nicht.</p><button class="b" style="margin-top:12px" @click=${weg("verbindungen/ha")}>Zu Home Assistant</button></section>`;
    return html`<div class="schmal stapel"><div style="padding:0 6px"><h3>Welche soll der Server fahren?</h3><p class="m">Gefunden in Home Assistant. Tore und Markisen zeigt er hier nicht.</p></div>${w.liste.length > 8 ? html`<input type="text" class="k" placeholder="Suchen" aria-label="Suchen" .value=${this.q} @input=${(e: any) => { this.q = e.target.value; }}>` : nothing}
      <section class="k">${l.map((x) => html`<label class="z wahlzeile">${glas("rollo", "", 36)}<div class="w1"><b>${x.name}</b><span class="mm">${[x.raum, x.kurz && `gerade ${x.kurz.includes("%") ? `${x.kurz} offen` : x.kurz}`].filter(Boolean).join(", ")}</span></div><input type="checkbox" .checked=${w.an.has(id(x))} @change=${() => um(x)}></label>`)}
        <button class="b voll" style="margin-top:12px" @click=${() => { for (const x of l) alleAn ? w.an.delete(id(x)) : w.an.add(id(x)); this.requestUpdate(); }}>${alleAn ? "Keinen auswählen" : "Alle auswählen"}</button></section>
      <button class="b h voll unten" ?disabled=${this.tut} @click=${async () => { const neu = w.liste.some((x) => !x.da && w.an.has(id(x))), fort = w.liste.filter((x) => x.da && !w.an.has(id(x))); if (fort.length && !(await frage("Nicht mehr fahren?", `${fort.map((x) => x.name).join(", ")}: Einstellungen und Verlauf werden gelöscht.`, "Übernehmen", { rot: true }))) return;
        if (await this.tue(() => ruf("beschattung/wahl", { liste: w.liste.filter((x) => w.an.has(id(x))).map((x) => [x.fremd, x.e]) }, "PUT"))) geh(neu ? "beschattung/probe" : "beschattung"); }}>${w.an.size ? `Weiter mit ${w.an.size === 1 ? "einem Rollladen" : `${w.an.size} Rollläden`}` : "Ohne Rollläden weiter"}</button></div>`;
  }

  // ---- Fahrprobe
  private async probe(liste: any[], trotz: boolean) {
    this.abbruch = false; this.probt = 1; this.lauf = liste.map((r) => ({ id: r.id, stand: "wartet", sah: "" }));
    const s = (i: number, x: Partial<Lauf>) => { this.lauf = this.lauf.map((y, n) => n === i ? { ...y, ...x } : y); };
    for (let i = 0; i < liste.length && !this.abbruch; i++) {
      s(i, { stand: "laeuft" });
      try { const r = await ruf(`beschattung/${liste[i].id}/probe`, { trotz }); s(i, { stand: "ok", soll: r.soll, sah: "richtig" }); } catch (e) { s(i, { stand: "fehler", text: (e as Error).message }); }
      await new Promise((f) => setTimeout(f, 900));
    }
    this.probt = 0;
  }
  private fahrprobe() {
    const l = this.d.l, offen = l.liste.filter((r: any) => !r.probe), liste = offen.length ? offen : l.liste, fertig = this.lauf.length && !this.probt, gut = this.lauf.filter((x) => x.stand === "ok"), name = (i: number) => l.liste.find((r: any) => r.id === i)?.name ?? "", tuer = liste.some((r: any) => r.tuer);
    if (!this.lauf.length) return html`<div class="schmal stapel"><section class="k held marke">${hausSzene(l.liste)}<div class="heldtext"><p class="hallo">Fahrprobe</p><p class="satz">Der Server fährt ${liste.length === 1 ? "ihn" : `alle ${liste.length} nacheinander`} kurz an. Danach tippst du nur die an, die falsch herum liefen.</p></div></section>
      <section class="k">${liste.map((r: any) => html`<div class="z">${glas("rollo", r.stand.da ? "" : GRAU, 34)}<div class="w1"><b>${r.name}</b><span class="mm">${!r.stand.da ? "keine Verbindung" : r.offen ? "Fenster ist offen" : (pos(r) ?? 0) >= 90 ? "fährt kurz hoch" : "fährt kurz runter"}</span></div></div>`)}
        <p class="mm" style="margin-top:10px">Manche Antriebe zählen andersherum, das merkt er sich.${tuer ? " Geh solange nicht durch die Türen." : ""}</p>${l.frost ? html`<p class="fehler" style="margin-top:10px">${l.frost}. Warte besser auf wärmeres Wetter.</p>` : nothing}${l.sturm ? html`<p class="fehler" style="margin-top:10px">Gerade nicht: ${l.sturm}.</p>` : nothing}
        <button class="b h voll" style="margin-top:12px" ?disabled=${!!l.sturm || !liste.some((r: any) => r.stand.da)} @click=${async () => { if (l.frost && !(await frage("Trotzdem fahren?", `${l.frost}.`, "Fahren"))) return; this.probe(liste, !!l.frost); }}>Los geht es</button></section></div>`;
    return html`<div class="schmal stapel"><section class="k"><h3>${fertig ? "Lief alles in die richtige Richtung?" : "Sieh auf deine Rollläden"}</h3><p class="m" role="status">${fertig ? "Tippe an, was nicht gestimmt hat." : `${name(this.lauf.find((x) => x.stand === "laeuft")?.id ?? 0) || "Gleich geht es weiter"}`}</p>
      ${this.lauf.map((x, i) => html`<div class="z probe">${glas(x.stand === "fehler" ? "achtung" : x.stand === "ok" ? "ok" : x.stand === "laeuft" ? "rollo" : "uhr", x.stand === "fehler" ? ORANGE : x.stand === "ok" ? GRUEN : x.stand === "wartet" ? GRAU : "", 36)}<div class="w1"><b>${name(x.id)}</b><span class="mm">${x.stand === "ok" ? `sollte kurz ${x.soll} fahren` : x.stand === "laeuft" ? "fährt jetzt" : x.stand === "fehler" ? x.text : "kommt noch"}</span>
        ${x.stand === "ok" && fertig ? html`<div class="reiter klein mulde" role="group" aria-label="${name(x.id)}: Was hast du gesehen?">${[["richtig", "Stimmt"], ["falsch", "Falsch herum"], ["nichts", "Nichts"]].map(([v, t]) => html`<button aria-pressed=${x.sah === v} @click=${() => { this.lauf = this.lauf.map((y, n) => n === i ? { ...y, sah: v } : y); }}>${t}</button>`)}</div>` : nothing}</div></div>`)}</section>
      ${fertig && !l.haus.gefragt ? html`<section class="k"><h2>Darf der Server bei Sturm helfen?</h2>${schalter("Bei Sturm nie halb", "Er fährt halb geschlossene ganz auf oder ganz zu. Sonst fährt er nichts von selbst", this.sturm, (v) => { this.sturm = v; this.requestUpdate(); })}</section>` : nothing}
      ${fertig ? html`${gut.length ? html`<button class="b h voll" ?disabled=${this.tut} @click=${async () => { const alt = this.lauf, nichts = gut.filter((x) => x.sah === "nichts").length; if (await this.tue(async () => { await ruf("beschattung/antwort", { antworten: Object.fromEntries(gut.map((x) => [x.id, x.sah])) }); if (!l.haus.gefragt) await ruf("beschattung/haus", { sturm: this.sturm }, "PUT"); })) { sag(nichts || alt.length > gut.length ? "Gespeichert. Einer fehlt noch" : "Die Richtungen stimmen jetzt"); geh("beschattung"); } }}>Fertig</button>` : nothing}<button class="b voll" @click=${() => { this.lauf = []; }}>Noch einmal</button>` : html`<button class="b voll" @click=${() => { this.abbruch = true; }}>Abbrechen</button>`}</div>`;
  }
  private sturm = true;
}
customElements.define("sw-beschattung", Beschattung);
