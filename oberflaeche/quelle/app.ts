import { LitElement } from "lit";
import { html as statisch, unsafeStatic } from "lit/static-html.js";
import { html, nothing, glas, linie, weg } from "./basis.js";
import { geh, pfad, ruf, trenne, verbinde, wendeAn, type Stand } from "./kern.js";
import { merkeVon, messung } from "./hilfe.js";
import "./seiten.js";
import "./verbindungen.js";
import "./wetter.js";
import "./energie.js";
import { alarm } from "./melden.js";
import "./tor.js";
import type { Symbol } from "./symbole.js";

const TITEL: Record<string, string> = { heute: "Heute", energie: "Energie", wetter: "Wetter", melden: "Meldungen", verbindungen: "Verbindungen", geraet: "Gerät", protokoll: "Protokoll", einstellen: "Einstellen", updates: "Update-Center", check: "Fehler-Check", tickets: "Tickets", benutzer: "Benutzer", sicherungen: "Sicherungen" };
const NAV: [string, string, Symbol, string, string][] = [["heute", "Heute", "haus", "#6f97e8", ""], ["energie", "Energie", "blitz", "#fbbf24", ""], ["wetter", "Wetter", "wind", "#38bdf8", ""], ["protokoll", "Protokoll", "liste", "#94a3b8", "nurgross"], ["einstellen", "Einstellen", "zahn", "#2dd4bf", ""]];
// Unterseiten: Titel und wohin „Zurück“ führt
const UNTER: Record<string, [string, string]> = { "verbindungen/ha": ["Home Assistant", "verbindungen"], "verbindungen/geraete": ["Geräte auswählen", "verbindungen"], "verbindungen/dienst": ["Dienst verbinden", "verbindungen"], "verbindungen/ort": ["Dein Ort", "verbindungen"],
  "energie/plaetze": ["Quellen", "energie"], "energie/platz": ["Platz", "energie/plaetze"], "energie/alle": ["Gerät auswählen", "energie/plaetze"],
  "energie/verbraucher": ["Verbraucher", "energie/plaetze"], "energie/alt": ["Alte Werte", "energie/plaetze"],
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
    if (!TITEL[seite] || (s.wer.rolle === "tablet" && !["heute", "energie", "wetter", "einstellen"].includes(seite)) || (seite === "sicherungen" && s.wer.rolle !== "admin")) seite = "heute";
    if (["wetter", "energie"].includes(seite) && rest.length && s.wer.rolle !== "admin") rest = [];
    const nav = NAV.some((n) => n[0] === seite) && seite !== "protokoll" ? seite : "einstellen", teil = decodeURIComponent(rest.join("/"));
    const unter = !["heute", "energie", "wetter", "einstellen"].includes(seite) || !!rest.length, hier = UNTER[`${seite}/${rest[0]}`], wand = seite === "heute" && s.wer.rolle === "tablet", tag = unsafeStatic(wand ? "sw-wand" : "sw-" + seite);
    const ruf = s.wer.rolle === "tablet" ? s.alarm : null;
    const titel = hier?.[0] ?? (seite === "tickets" ? (rest[0] ? "Ticket" : "Meine Tickets") : TITEL[seite]);
    document.title = `${titel} · Strom & Wärme`;
    return html`<div class="zimmer"></div><div class="app ${wand ? "an-der-wand" : ""}" ?inert=${!!ruf}><nav class="k leiste" aria-label="Hauptmenü"><img src="/logo.svg" alt="">${NAV.filter((n) => n[0] !== "protokoll" || s.wer!.rolle !== "tablet").map(([z, t, i, f, k]) => {
        const an = seite === "protokoll" ? z === "protokoll" : z === nav;
        return html`<a href="/${z === "heute" ? "" : z}" class="${k} ${z === "einstellen" && (s.update || s.antworten) ? "punkt" : ""}" aria-current=${an ? "page" : nothing} @click=${weg(z)}>${glas(i, f, 32)}${t}</a>`; })}</nav>
      <header class="kopf">${unter ? html`<button class="b rund" aria-label="Zurück" @click=${() => geh(hier?.[1] ?? (seite === "geraet" ? "verbindungen" : rest[0] ? seite : "einstellen"))}>${linie("zurueck")}</button>` : nothing}<h1 tabindex="-1">${titel}</h1></header>
      <main>${statisch`<${tag} .stand=${s} .teil=${teil}></${tag}>`}
        ${s.wer.rolle !== "tablet" && !["check", "tickets"].includes(seite) ? html`<p class="fussnote"><button class="b" @click=${weg("check")}>Stimmt etwas nicht?</button></p>` : nothing}</main></div>
      ${ruf ? alarm(ruf, () => this.hole()) : nothing}
      ${this.misst ? html`<div class="k aufnahme r" role="status">${glas("lupe", "#fb923c", 42)}<b class="w1">${this.misst}</b></div>` : nothing}
      <div role="status">${this.toast ? html`<div class="toast">${this.toast}</div>` : nothing}</div>`;
  }
}
customElements.define("sw-app", App);
