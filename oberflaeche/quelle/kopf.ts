// Die Kopfleiste: Titel der Seite, Suche, Wetter, Glocke und Profil. Gleicher Aufbau wie in der Integration.
import { LitElement } from "lit";
import { html, nothing, glas, linie, weg, geh, ruf, abmelden } from "./basis.js";
import { geraet, type Stand } from "./kern.js";
import { hinweise, type Hinweis } from "./hinweise.js";
import { wbild } from "./diagramm.js";
import type { HdName } from "./hd.js";
import type { Symbol } from "./symbole.js";
import "./suche.js";

export const gruss = (d = new Date()) => { const h = d.getHours(); return h < 5 ? "Gute Nacht" : h < 11 ? "Guten Morgen" : h < 17 ? "Guten Tag" : "Guten Abend"; };
export const datumLang = (d = new Date()) => d.toLocaleDateString("de", { weekday: "long", day: "numeric", month: "long" });
const ROLLE = { admin: "Admin", familie: "Familie", tablet: "Wandtablet" };

class Kopf extends LitElement {
  static properties = { stand: { attribute: false }, titel: {}, unter: {}, symbol: {}, zurueck: { attribute: false }, oben: { attribute: false }, offen: { state: true }, w: { state: true }, e: { state: true }, m: { state: true } };
  declare stand: Stand; declare titel: string; declare unter: string; declare symbol: Symbol | HdName; declare zurueck: (() => void) | null; declare oben: boolean;
  declare offen: "" | "glocke" | "profil" | "suche"; declare w: any; declare e: any; declare m: any; declare r: any;
  constructor() { super(); this.offen = ""; this.w = this.e = this.m = this.r = null; this.zurueck = null; }
  createRenderRoot() { return this; }
  private lade = async (ev?: Event) => {
    const was = (ev as CustomEvent)?.detail;
    if (was && !["alles", "werte", "melden", "verbindungen", "markise", "rollo"].includes(was)) return;
    try { const [w, e, m, r] = await Promise.all([ruf("module/wetter"), ruf("module/energie"), ruf("module/markise"), ruf("beschattung")]); this.r = r.lage; this.w = w.lage; this.m = m.bereit ? m.lage : null; this.e = e.bereit ? e.lage : null; } catch { /* die Seite selbst sagt, wenn der Server fehlt */ }
  };
  private aussen = (ev: Event) => { if ((this.offen === "glocke" || this.offen === "profil") && !this.contains(ev.target as Node)) this.offen = ""; };
  private taste = (ev: KeyboardEvent) => {
    if (ev.key === "Escape" && this.offen && this.offen !== "suche") { const k = this.querySelector<HTMLElement>(this.offen === "glocke" ? ".glocke" : ".ich"); this.offen = ""; k?.focus(); }
    if ((ev.ctrlKey || ev.metaKey) && ev.key.toLowerCase() === "k") { ev.preventDefault(); this.offen = "suche"; }
  };
  private um = () => this.requestUpdate();
  connectedCallback() { super.connectedCallback(); addEventListener("sw-neu", this.lade); addEventListener("sw-weg", this.zuMenue); document.addEventListener("pointerdown", this.aussen, true); addEventListener("keydown", this.taste); this.lade(); }
  disconnectedCallback() { super.disconnectedCallback(); removeEventListener("sw-neu", this.lade); removeEventListener("sw-weg", this.zuMenue); document.removeEventListener("pointerdown", this.aussen, true); removeEventListener("keydown", this.taste); }
  private zuMenue = () => { this.offen = ""; };
  private glockeListe(l: Hinweis[]) {
    return html`<div class="k klappe" role="dialog" aria-label="Hinweise"><h2>Hinweise</h2>
      ${l.length ? l.map((h) => html`<button class="z" @click=${() => { this.offen = ""; geh(h.ziel ?? "heute"); }}>${glas(h.bild, h.bf ?? "", 34)}<div class="w1"><b>${h.titel}</b><span class="mm">${h.text}</span></div></button>`) : html`<p class="m">Gerade gibt es nichts zu tun.</p>`}
      ${this.stand.wer!.rolle !== "tablet" ? html`<button class="b voll" style="margin-top:10px" @click=${weg("melden")}>${linie("ton")}Alle Meldungen</button>` : nothing}</div>`;
  }
  private profil() {
    const wer = this.stand.wer!, d = geraet.lies("design"), mensch = wer.rolle !== "tablet";
    const punkt = (ziel: string, b: Symbol, t: string) => html`<a class="z" href="/${ziel}" @click=${weg(ziel)}>${glas(b, "", 30)}<b class="w1">${t}</b></a>`;
    return html`<div class="k klappe" role="dialog" aria-label="Profil"><div class="r" style="padding-bottom:10px"><span class="ich" aria-hidden="true">${wer.name[0]}</span><div class="w1"><b>${wer.name}</b><span class="mm">${ROLLE[wer.rolle]}</span></div></div>
      <div class="reiter klein mulde" role="group" aria-label="Hell oder dunkel">${[["auto", "Wie Gerät"], ["hell", "Hell"], ["dunkel", "Dunkel"]].map(([v, t]) => html`<button aria-pressed=${d === v} @click=${() => { geraet.setze("design", v); this.um(); }}>${t}</button>`)}</div>
      <div style="margin-top:8px">${mensch ? html`${punkt("melden", "ton", "Meldungen")}${punkt("benutzer", "person", wer.rolle === "admin" ? "Benutzer" : "Mein Passwort")}${punkt("tickets", "brief", "Meine Tickets")}` : nothing}${punkt("einstellen", "zahn", "Einstellungen")}
        <button class="z" @click=${() => { this.offen = ""; abmelden(wer); }}>${glas("zurueck", "", 30)}<b class="w1">Abmelden</b></button></div>
      <p class="mm" style="margin-top:8px">Version ${this.stand.version}${this.stand.kanal === "beta" ? ", Kanal Beta" : ""}</p></div>`;
  }
  render() {
    const w = this.w, t = w?.werte?.temp, l = hinweise(w, this.e, this.stand, this.m, this.r), schlimm = l.some((h) => h.stufe >= 12), auf = (x: "glocke" | "profil") => () => { this.offen = this.offen === x ? "" : x; };
    const mac = /Mac/.test(navigator.platform) && navigator.maxTouchPoints < 2;
    return html`<header class="k kopf">${this.zurueck ? html`<button class="b rund ${this.oben ? "nurschmal" : ""}" aria-label="Zurück" @click=${this.zurueck}>${linie("zurueck")}</button>` : nothing}${!this.zurueck || this.oben ? html`<span class="kopfbild ${this.oben ? "nurweit" : ""}">${glas(this.symbol, "", 38)}</span>` : nothing}
      <div class="titel"><h1 tabindex="-1">${this.titel}</h1>${this.unter ? html`<span>${this.unter}</span>` : nothing}</div>
      <button class="such" aria-label="Suchen oder Befehl" @click=${() => { this.offen = "suche"; }}>${linie("lupe", 19)}<span>Suchen oder Befehl …</span><kbd>${mac ? "⌘ K" : "Strg K"}</kbd></button>
      ${w?.bereit && t ? html`<a class="wetterpille" href="/wetter" @click=${weg("wetter")} aria-label="Wetter: ${Math.round(t.wert)} Grad, ${w.text}">${glas(wbild(w.bild), "", 30)}<span>${`${Math.round(t.wert)}`.replace("-", "−")}°${w.text ? ` · ${w.text}` : ""}</span></a>` : nothing}
      <button class="b rund glocke" aria-label=${l.length ? `Hinweise: ${l.length}` : "Hinweise, keine"} aria-expanded=${this.offen === "glocke"} @click=${auf("glocke")}>${linie("glocke", 22)}${l.length ? html`<em class=${schlimm ? "schlimm" : ""}>${l.length}</em>` : nothing}</button>
      <button class="ich" aria-label="Profil von ${this.stand.wer!.name}" aria-expanded=${this.offen === "profil"} @click=${auf("profil")}>${this.stand.wer!.name[0]}</button>
      ${this.offen === "glocke" ? this.glockeListe(l) : this.offen === "profil" ? this.profil() : nothing}</header>
      ${this.offen === "suche" ? html`<sw-suche .stand=${this.stand} @zu=${() => { this.offen = ""; }}></sw-suche>` : nothing}`;
  }
}
customElements.define("sw-kopf", Kopf);
