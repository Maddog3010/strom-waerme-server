import { LitElement } from "lit";
import { html as statisch, unsafeStatic } from "lit/static-html.js";
import { html, nothing, glas, linie, weg } from "./basis.js";
import "./kopf.js";
import { gruss, datumLang } from "./kopf.js";
import type { HdName } from "./hd.js";
import { geh, pfad, ruf, trenne, verbinde, wendeAn, type Stand } from "./kern.js";
import { merkeVon, messung } from "./hilfe.js";
import "./seiten.js";
import "./verbindungen.js";
import "./wetter.js";
import "./energie.js";
import "./markise.js";
import "./beschattung.js";
import { alarm } from "./melden.js";
import "./tor.js";
import type { Symbol } from "./symbole.js";

const TITEL: Record<string, string> = { heute: "Heute", energie: "Energie", wetter: "Wetter", beschattung: "Beschattung", markise: "Markise", melden: "Meldungen", verbindungen: "Verbindungen", geraet: "Gerät", protokoll: "Protokoll", einstellen: "Einstellen", updates: "Update-Center", check: "Fehler-Check", tickets: "Tickets", benutzer: "Benutzer", sicherungen: "Sicherungen" };
type Bild = Symbol | HdName;
// Oben die Module, unten alles für den Server. Am Handy steht nur, was keinen Zusatz hat.
const NAV: [string, string, Bild, string][] = [["heute", "Heute", "haus", ""], ["energie", "Energie", "energyMix", "modul"], ["wetter", "Wetter", "sonnewolke", "modul"], ["beschattung", "Beschattung", "rollo", "modul"], ["melden", "Meldungen", "ton", "nurgross"], ["check", "Fehler-Check", "lupe", "nurgross"], ["protokoll", "Protokoll", "liste", "nurgross"], ["einstellen", "Einstellen", "zahn", ""]];
const BILD: Record<string, [Bild, string]> = { heute: ["haus", ""], energie: ["energyMix", "Sonne, Speicher, Haus und Netz"], wetter: ["sonnewolke", "Warnungen, Vorhersage und Regenradar"], beschattung: ["rollo", "Rollläden und Markise"], markise: ["markise", "Fahren und schützen"], melden: ["ton", "Handys, Wandtablet, Erinnerungen"], verbindungen: ["link", "Home Assistant und Dienste"], geraet: ["sensor", "Sensoren und Verwendung"], protokoll: ["liste", "Wer, wann, was"], einstellen: ["zahn", "Alles für deinen Server"], updates: ["runter", "Version und Kanal"], check: ["lupe", "Prüft und erklärt"], tickets: ["brief", "Anonym fragen und melden"], benutzer: ["person", "Admin, Familie, Tablet"], sicherungen: ["schloss", "Jede Nacht von selbst"] };
let schmaleLeiste = false; try { schmaleLeiste = localStorage.getItem("sw.leiste") === "klein"; } catch { /* ohne Speicher bleibt sie breit */ }
// Unterseiten: Titel und wohin „Zurück“ führt
const UNTER: Record<string, [string, string]> = { "verbindungen/ha": ["Home Assistant", "verbindungen"], "verbindungen/geraete": ["Geräte auswählen", "verbindungen"], "verbindungen/dienst": ["Dienst verbinden", "verbindungen"], "verbindungen/ort": ["Dein Ort", "verbindungen"],
  "energie/plaetze": ["Quellen", "energie"], "energie/platz": ["Platz", "energie/plaetze"], "energie/alle": ["Gerät auswählen", "energie/plaetze"],
  "energie/verbraucher": ["Verbraucher", "energie/plaetze"], "energie/alt": ["Alte Werte", "energie/plaetze"],
  "beschattung/wahl": ["Auswählen", "beschattung"], "beschattung/probe": ["Fahrprobe", "beschattung"], "beschattung/r": ["Rollladen", "beschattung"], "beschattung/zeiten": ["Zeiten", "beschattung"], "beschattung/hitze": ["Hitze", "beschattung"], "beschattung/urlaub": ["Urlaub", "beschattung"],
  "markise/plaetze": ["Quellen", "markise"], "markise/platz": ["Platz", "markise/plaetze"], "markise/alle": ["Gerät auswählen", "markise/plaetze"], "markise/probe": ["Fahrprobe", "markise"], "markise/grenzen": ["Grenzen", "markise"], "markise/sonne": ["Sonne", "markise"], "markise/notfall": ["Notfall", "markise"],
  "wetter/plaetze": ["Quellen", "wetter"], "wetter/warnungen": ["Eigene Warnungen", "wetter"], "wetter/platz": ["Platz", "wetter/plaetze"], "wetter/alle": ["Gerät auswählen", "wetter/plaetze"], "tickets/neu": ["Neues Ticket", "tickets"] };
wendeAn();

class App extends LitElement {
  static properties = { stand: { state: true }, weg: { state: true }, toast: { state: true }, misst: { state: true }, weggebrochen: { state: true } };
  declare stand: Stand | null; declare weg: string; declare toast: string; declare misst: string; declare weggebrochen: boolean;
  private uhr = 0;
  constructor() { super(); this.stand = null; this.weg = pfad(); this.toast = ""; this.misst = ""; this.weggebrochen = false; }
  createRenderRoot() { return this; }
  connectedCallback() {
    super.connectedCallback();
    const neu = () => { const p = pfad(); if (p !== this.weg) { merkeVon(this.weg); this.weg = p; scrollTo(0, 0); this.updateComplete.then(() => this.querySelector<HTMLElement>("main h1")?.focus({ preventScroll: true })); } };
    addEventListener("popstate", neu); addEventListener("sw-weg", neu);
    addEventListener("sw-sag", (e) => { this.toast = (e as CustomEvent).detail; clearTimeout(this.uhr); this.uhr = setTimeout(() => { this.toast = ""; }, 3500); });
    addEventListener("sw-angemeldet", () => this.hole()); addEventListener("sw-abgemeldet", () => { trenne(); this.hole(); });
    addEventListener("sw-neu", (e) => { if ((e as CustomEvent).detail !== "pruefung" && (e as CustomEvent).detail !== "werte") this.hole(); });
    addEventListener("sw-version", () => { try { if (sessionStorage.getItem("sw.neu") === "1") return; sessionStorage.setItem("sw.neu", "1"); } catch { return; } location.reload(); });
    addEventListener("sw-messung", async (e) => {
      const { p, von, fertig } = (e as CustomEvent).detail;
      const m = await messung(p, von, (t) => { this.misst = t; });
      await fertig(m); this.misst = "";
    });
    this.hole();
  }
  private async hole() {
    try {
      this.stand = await ruf<Stand>("stand"); this.weggebrochen = false;
      if (this.stand.wer) verbinde();
    } catch { this.weggebrochen = true; if (!this.stand) setTimeout(() => this.hole(), 3000); }
  }
  render() {
    const s = this.stand;
    if (!s) return html`<div class="zimmer"></div><main class="tor"><p class="m" role="status">${this.weggebrochen ? "Der Server antwortet noch nicht. Die Seite versucht es weiter." : "Lädt …"}</p></main>`;
    if (!s.wer) return html`<div class="zimmer"></div><sw-tor art=${s.eingerichtet ? "anmelden" : "einrichten"} version=${s.version} auf=${s.laeuft_auf ?? ""}></sw-tor>`;
    let [seite, ...rest] = this.weg.split("/");
    if (!TITEL[seite] || (s.wer.rolle === "tablet" && !["heute", "energie", "wetter", "markise", "beschattung", "einstellen"].includes(seite)) || (seite === "sicherungen" && s.wer.rolle !== "admin")) seite = "heute";
    if (["wetter", "energie", "markise"].includes(seite) && rest.length && s.wer.rolle !== "admin") rest = [];
    const reiter = seite === "beschattung" && ["fassade", "tagesplan", "automatik"].includes(rest[0]);
    const klein = ["melden", "check", "protokoll"], teil = decodeURIComponent(rest.join("/")), tablet = s.wer.rolle === "tablet";
    const nav = seite === "tickets" ? "check" : seite === "markise" ? "beschattung" : NAV.some((n) => n[0] === seite) ? seite : "einstellen";
    const unter = !["heute", "energie", "wetter", "beschattung", "einstellen"].includes(seite) || (!!rest.length && !reiter), hier = UNTER[`${seite}/${rest[0]}`], wand = seite === "heute" && s.wer.rolle === "tablet", tag = unsafeStatic(wand ? "sw-wand" : "sw-" + seite);
    const ruf = s.wer.rolle === "tablet" ? s.alarm : null;
    const titel = hier?.[0] ?? (seite === "tickets" ? (rest[0] ? "Ticket" : "Meine Tickets") : TITEL[seite]);
    document.title = `${titel} · Strom & Wärme`;
    const punkt = (z: string) => z === "einstellen" && s.update ? "neu" : z === "check" && s.antworten ? "neu" : "";
    return html`<div class="zimmer"></div><div class="app ${wand ? "an-der-wand" : ""} ${schmaleLeiste ? "schmaleleiste" : ""}" ?inert=${!!ruf}><nav class="k leiste" aria-label="Hauptmenü"><a class="logo nurgross" href="/updates" title="Strom & Wärme ${s.version}" aria-label="Strom & Wärme, Version ${s.version}" @click=${weg(tablet ? "einstellen" : "updates")}><img src="/logo.svg" alt="">${s.kanal === "beta" ? html`<i>B</i>` : nothing}</a>
      ${NAV.filter((n) => !tablet || !klein.includes(n[0])).map(([z, t, i, k], n, alle) => html`${k === "modul" && alle[n - 1][3] !== "modul" ? html`<hr class="nurgross"><small class="nurgross">MODULE</small>` : k !== "modul" && alle[n - 1]?.[3] === "modul" ? html`<span class="luft nurgross"></span>` : nothing}<a href="/${z === "heute" ? "" : z}" class="${k} ${z === "einstellen" && klein.includes(seite) ? "auchhier" : ""}" title=${t} aria-current=${z === nav ? "page" : nothing} @click=${weg(z)}>${glas(i, "", 32)}${z === "beschattung" ? html`<span class="nurgross">${t}</span><span class="nurschmal">Schatten</span>` : html`<span>${t}</span>`}${punkt(z) ? html`<em aria-label="Neues"></em>` : nothing}</a>`)}
      <button class="zuklappen nurgross" aria-label=${schmaleLeiste ? "Leiste ausklappen" : "Leiste einklappen"} @click=${() => { schmaleLeiste = !schmaleLeiste; try { localStorage.setItem("sw.leiste", schmaleLeiste ? "klein" : "breit"); } catch { /* gilt bis zum Neuladen */ } this.requestUpdate(); }}>${linie("vor", 18)}</button></nav>
      ${wand ? nothing : html`<sw-kopf .stand=${s} titel=${titel} unter=${seite === "heute" ? `${gruss()}, ${s.wer.name} · ${datumLang()}` : hier ? TITEL[seite] : BILD[seite][1]} .symbol=${BILD[seite][0]} .oben=${klein.includes(seite) && !rest.length} .zurueck=${unter ? () => geh(hier?.[1] ?? (seite === "geraet" ? "verbindungen" : seite === "markise" && !rest[0] ? "beschattung" : rest[0] ? seite : "einstellen")) : null}></sw-kopf>`}
      <main>${statisch`<${tag} .stand=${s} .teil=${teil}></${tag}>`}
        ${s.wer.rolle !== "tablet" && !["check", "tickets"].includes(seite) ? html`<p class="fussnote"><button class="b" @click=${weg("check")}>Stimmt etwas nicht?</button></p>` : nothing}</main></div>
      ${ruf ? alarm(ruf, () => this.hole()) : nothing}
      ${this.misst ? html`<div class="k aufnahme r" role="status">${glas("lupe", "#fb923c", 42)}<b class="w1">${this.misst}</b></div>` : nothing}
      <div role="status">${this.toast ? html`<div class="toast">${this.toast}</div>` : nothing}</div>`;
  }
}
customElements.define("sw-app", App);
