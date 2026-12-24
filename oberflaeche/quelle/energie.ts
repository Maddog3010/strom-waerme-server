// Modul Energie: was gerade fließt, der Tag im Verlauf und die Quellen des Moduls.
import { LitElement, svg } from "lit";
import { Seite, html, nothing, glas, linie, weg, geh, ruf } from "./basis.js";
import { platzKarte } from "./wetter.js";
import { uhr } from "./diagramm.js";
import type { Symbol } from "./symbole.js";
const SONNE = "#fbbf24", AKKU = "#34d399", NETZ = "#a78bfa", EIN = "#60a5fa", GRAU = "#94a3b8", TUERKIS = "#2dd4bf", ORANGE = "#fb923c";
const z = (v: number, n = 1) => v.toLocaleString("de", { minimumFractionDigits: n, maximumFractionDigits: n }).replace("-", "−");
const kw = (w: number) => Math.abs(w) < 950 ? `${Math.round(Math.abs(w) / 10) * 10} W` : `${z(Math.abs(w) / 1000)} kW`;
const kwh = (v: number) => `${z(v)} kWh`;

// ---------------------------------------------------------------- Jetzt
function fluss(l: any) {
  const j = l.jetzt, an = (w: number | null) => w != null && Math.abs(w) >= 30;
  const knoten = (x: number, y: number, i: Symbol, f: string, t: string, u: string) => html`<div class="kn" style="left:${x}%;top:${y}px">${glas(i, f, 58)}<b>${t}</b><span class="mm">${u}</span></div>`;
  const strecke = (d: string, f: string, w: number | null, zurueck = false) => svg`<path d=${d} stroke=${f} stroke-opacity=${an(w) ? .3 : .16}/>${an(w) ? svg`<path d=${d} stroke=${f} class="lauf ${zurueck ? "rueck" : ""}"/>` : nothing}`;
  const oben = l.hat_solar, m = oben ? 178 : 40, speicher = j.akku as number;
  return html`<section class="k"><h2>Jetzt</h2><p class="satz" style="margin:0 0 6px">${l.satz}</p>
    <div class="fluss" style="height:${m + 78}px" role="img" aria-label="Sonne ${j.erz != null ? kw(j.erz) : "unbekannt"}, Haus ${j.last != null ? kw(j.last) : "unbekannt"}, Netz ${j.netz != null ? kw(j.netz) + (j.netz < 0 ? " Einspeisung" : " Bezug") : "unbekannt"}">
      <svg width="100%" height="100%" viewBox="0 0 400 ${m + 78}" preserveAspectRatio="none" fill="none" stroke-width="5" stroke-linecap="round">
        ${oben ? strecke("M200 104V142", SONNE, j.erz) : nothing}${strecke(`M238 ${m}H312`, (j.netz ?? 0) < 0 ? EIN : NETZ, j.netz, (j.netz ?? 0) > 0)}${l.hat_speicher ? strecke(`M88 ${m}H162`, AKKU, speicher, speicher < 0) : nothing}</svg>
      ${oben ? knoten(50, 32, "sonne", j.erz ? SONNE : GRAU, j.erz != null ? kw(j.erz) : "–", "Sonne") : nothing}
      ${l.hat_speicher ? knoten(13, m, "akku", l.fehlt.includes("Speicher") ? GRAU : AKKU, l.ladung != null ? `${l.ladung} %` : an(speicher) ? kw(speicher) : "–", l.fehlt.includes("Speicher") ? "kein Wert" : an(speicher) ? `${speicher > 0 ? "gibt" : "lädt"} ${kw(speicher)}` : "Speicher") : nothing}
      ${knoten(50, m, "haus", TUERKIS, j.last != null ? kw(j.last) : "–", "Haus")}
      ${knoten(87, m, "link", (j.netz ?? 0) < 0 ? EIN : NETZ, j.netz != null ? kw(j.netz) : "–", j.netz == null ? "kein Wert" : j.netz < -30 ? "ins Netz" : j.netz > 30 ? "vom Netz" : "Netz")}</div>
    ${l.reserve ? html`<p class="mm">Der Zähler am Wechselrichter schweigt gerade. Es gilt die Reserve.</p>` : nothing}
    ${l.fehlt.length ? html`<p class="mm" style="color:var(--s2)">Ohne Wert: ${l.fehlt.join(" und ")}.</p>` : nothing}</section>`;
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

const kachel = (i: Symbol, f: string, t: string, v: number, g: number | undefined, heute: boolean) => html`<div class="k kachel"><div class="r">${glas(i, f, 40)}<span class="m">${t}</span></div><b>${kwh(v)}</b><span class="mm">${g === undefined ? nothing : `${heute ? "gestern bis dahin" : "am Tag davor"} ${z(g)}`}</span></div>`;
const ring = (p: number, t: string) => { const u = 2 * Math.PI * 42; return html`<div class="ring"><svg viewBox="0 0 100 100" width="118" aria-hidden="true"><circle cx="50" cy="50" r="42" fill="none" stroke="var(--li)" stroke-width="10"/>${p > 0 ? svg`<circle cx="50" cy="50" r="42" fill="none" stroke=${TUERKIS} stroke-width="10" stroke-linecap="round" stroke-dasharray="${u * p / 100} ${u}" transform="rotate(-90 50 50)"/>` : nothing}</svg><div><b>${p} %</b><span class="mm">${t}</span></div></div>`; };

class EnergieSeite extends Seite {
  static properties = { ...Seite.properties, t: { state: true } };
  declare t: any;
  private welcher = ""; private geholt = 0;
  hoert = ["verbindungen", "werte"];
  constructor() { super(); this.t = null; }
  async hole() {
    const d = await ruf("module/energie");
    if (d.bereit && !this.teil && Date.now() - this.geholt > 55000) await this.holeTag();
    return d;
  }
  private async holeTag() { const w = this.welcher, t = await ruf("energie/tag" + (w ? "?tag=" + w : "")); if (w === this.welcher) { this.t = t; this.geholt = Date.now(); } }
  private blaettere(n: number) {
    const [j, m, t] = this.t.tag.split("-").map(Number), d = new Date(Date.UTC(j, m - 1, t + n)).toISOString().slice(0, 10), heute = this.t.heute ? this.t.tag : null;
    this.welcher = n > 0 && !heute && new Date(d + "T12:00") >= new Date(new Date().toDateString()) ? "" : d;
    this.tue(() => this.holeTag());
  }
  inhalt() {
    const [was, p] = this.teil.split("/"), d = this.d;
    if (was === "platz") return html`<sw-platz modul="energie" .platz=${d.plaetze.find((x: any) => x.id === p)} .fertig=${() => geh("energie/plaetze")}></sw-platz>`;
    if (was === "alle") return html`<sw-auswahl modul="energie" .fuer=${p}></sw-auswahl>`;
    if (was === "plaetze") return html`<div class="schmal stapel">${d.plaetze.map((x: any) => platzKarte("energie", x))}<p class="mm mitte">Strompreis und große Verbraucher folgen mit den nächsten Schritten.</p></div>`;
    if (!this.admin && !d.bereit) return html`<section class="k schmal"><h3>Noch nicht eingerichtet</h3><p class="m">Ein Admin muss zuerst den Stromzähler wählen.</p></section>`;
    if (!d.bereit || (!d.gefuehrt && this.admin)) return html`<sw-fuehrung modul="energie" .plaetze=${d.plaetze} .fertig=${() => this.lade()}></sw-fuehrung>`;
    const l = d.lage, t = this.t;
    if (!t) { this.holeTag(); return html`<p class="m" role="status">Lädt …</p>`; }
    const s = t.summe, g = t.gestern, netz = s.netz + s.akku_n, solar = s.erz > .05, eigen = s.last > .01 ? Math.max(0, Math.min(100, Math.round((s.direkt + s.akku_s) / s.last * 100))) : 0;
    const teile: [string, number, string][] = [["Sonne direkt", s.direkt, SONNE], ["Speicher", s.akku_s, AKKU], ["Netz", netz, NETZ]], sum = s.direkt + s.akku_s + netz;
    const gestern = new Date(Date.now() - 864e5).toDateString() === new Date(t.tag + "T12:00").toDateString();
    return html`${this.admin ? l.fragen.map((f: any) => this.frage(f)) : nothing}
      <div class="blaettern r sp"><button class="b rund" aria-label="Tag davor" ?disabled=${this.tut || !t.erster || t.tag <= t.erster} @click=${() => this.blaettere(-1)}><span class="gespiegelt">${linie("vor")}</span></button><b role="status">${t.heute ? `Heute, bis ${uhr(t.ende)} Uhr` : `${gestern ? "Gestern, " : ""}${new Date(t.tag + "T12:00").toLocaleDateString("de", { weekday: gestern ? undefined : "short", day: "numeric", month: "long" })}`}</b><button class="b rund" aria-label="Tag danach" ?disabled=${this.tut || t.heute} @click=${() => this.blaettere(1)}>${linie("vor")}</button></div>
      <div class="g2 breit"><div class="stapel">${t.heute ? fluss(l) : nothing}
        <div class="kacheln">${solar || l.hat_solar ? kachel("sonne", SONNE, "Erzeugt", s.erz, g?.erz, t.heute) : nothing}${kachel("haus", TUERKIS, "Verbraucht", s.last, g?.last, t.heute)}${kachel("runter", NETZ, "Vom Netz", s.bezug, g?.bezug, t.heute)}${solar || l.hat_solar ? kachel("hoch", EIN, "Ins Netz", s.ein, g?.ein, t.heute) : nothing}</div>
        <section class="k"><h2>Verlauf</h2><sw-verlauf .tag=${t}></sw-verlauf></section></div>
      <div class="stapel">${l.hat_solar || solar ? html`<section class="k"><h2>Selbst versorgt</h2><div class="r um" style="justify-content:space-around">${ring(eigen, "ohne Netz")}${solar ? ring(Math.max(0, Math.min(100, Math.round((1 - s.ein / s.erz) * 100))), "selbst genutzt") : nothing}</div></section>
        <section class="k"><h2>Woher kam der Strom?</h2>${sum > .01 ? html`<div class="anteile" aria-hidden="true">${teile.filter((x) => x[1] / sum > .005).map(([, v, f]) => html`<i style="flex:${v};background:${f}"></i>`)}</div>` : nothing}${teile.filter(([n]) => n !== "Speicher" || l.hat_speicher).map(([n, v, f]) => html`<div class="r sp zeile"><span><i class="stufenfarbe" style="background:${f}"></i>${n}</span><b>${kwh(v)}<span class="mm">${sum > .01 ? Math.round(v / sum * 100) : 0} %</span></b></div>`)}
          ${s.akku_n > .05 ? html`<p class="mm" style="margin-top:6px">Im Netz stecken ${kwh(s.akku_n)}, die der Speicher vorher aus dem Netz geladen hatte.</p>` : nothing}</section>` : nothing}
        ${t.seit || t.deckung < .97 || t.nachgeholt || t.ohne_speicher ? html`<section class="k"><h2>Gut zu wissen</h2>${t.seit ? this.hinweis("uhr", GRAU, `Gezählt seit ${uhr(t.seit)} Uhr`, "Vorher lief das Modul noch nicht.") : nothing}
          ${t.deckung < .97 ? this.hinweis("uhr", ORANGE, `Unvollständig, ${Math.round(t.deckung * 100)} % gezählt`, "In der übrigen Zeit fehlten Werte.") : nothing}${t.nachgeholt ? this.hinweis("ok", AKKU, "Ein Stück nachgeholt", "aus dem Zählerstand, über die Zeit verteilt") : nothing}${t.ohne_speicher ? this.hinweis("akku", ORANGE, "Zeitweise ohne Speicher", "Der Hausverbrauch ist dann etwas ungenau.") : nothing}</section>` : nothing}
        ${this.admin ? html`<button class="b voll" @click=${weg("energie/plaetze")}>${linie("zahn")}Quellen</button>` : nothing}</div></div>`;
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
    return html`<section class="k"><h2>Fronius, direkt im Heimnetz</h2>${this.da?.length ? this.da.map((x) => html`<div class="z erst">${glas("sonne", SONNE, 44)}<div class="w1"><b>Fronius</b><span class="mm">${x.adresse}</span></div><button class="b h" ?disabled=${!!this.tut} @click=${() => this.verbinde(x.adresse)}>${this.tut === "verbinde" ? "Prüft …" : "Verbinden"}</button></div>`) : html`<div class="r">${glas("sonne", SONNE, 46)}<div class="w1"><b>Wechselrichter mit Smart Meter</b><span class="mm">Der Server liest nur und schaltet nichts.</span></div></div>`}
      ${this.da && !this.da.length ? html`<p class="m" style="margin-top:10px">Nicht gefunden. Nachts schlafen manche Geräte. Gib sonst die Adresse ein, sie steht im Router.</p>` : nothing}
      ${this.da?.length ? nothing : html`<button class="b ${this.hand ? "" : "h"} voll" style="margin-top:12px" ?disabled=${!!this.tut} @click=${this.suche}>${this.tut === "suche" ? "Sucht …" : this.da ? "Noch einmal suchen" : "Im Heimnetz suchen"}</button>`}
      ${this.hand ? html`<form style="margin-top:14px" @submit=${(e: Event) => { e.preventDefault(); this.verbinde(String(new FormData(e.target as HTMLFormElement).get("adresse"))); }}><label class="feld">Adresse<input name="adresse" required maxlength="100" autocomplete="off" autocapitalize="off" spellcheck="false" placeholder="192.168.1.20"></label><button class="b h" ?disabled=${!!this.tut}>${this.tut === "verbinde" ? "Prüft …" : "Verbinden"}</button></form>` : html`<button class="b voll" style="margin-top:10px" @click=${() => { this.hand = true; }}>Adresse selbst eingeben</button>`}
      ${this.fehler ? html`<p class="fehler" role="alert" style="margin-top:10px">${this.fehler}</p>` : nothing}</section>`;
  }
}
customElements.define("sw-verlauf", Verlauf); customElements.define("sw-energie", EnergieSeite); customElements.define("sw-fronius", FroniusSuche);
