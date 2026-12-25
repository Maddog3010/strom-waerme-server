// Suche: jede Seite, jede wichtige Einstellung und ein paar Befehle, erreichbar über die Kopfleiste oder Strg K.
import { LitElement } from "lit";
import { html, nothing, glas, linie, geh, ruf, sag, abmelden } from "./basis.js";
import { geraet, type Stand } from "./kern.js";
import type { HdName } from "./hd.js";
import type { Symbol } from "./symbole.js";

interface Treffer { t: string; u: string; w: string; b: Symbol | HdName; ziel?: string; tu?: () => unknown; wer?: "admin" | "mensch" }
const SEITEN: Treffer[] = [
  { t: "Heute", u: "Startseite", w: "start übersicht", b: "haus", ziel: "heute" },
  { t: "Energie", u: "Tag, Woche, Monat, Jahr", w: "strom solar verbrauch netz hausfluss kosten geld", b: "energyMix", ziel: "energie" },
  { t: "Wetter", u: "Warnungen, Vorhersage, Regenradar", w: "regen radar wind temperatur dwd vorhersage", b: "sonnewolke", ziel: "wetter" },
  { t: "Markise", u: "Fahren und schützen", w: "ausfahren einfahren sonnenschutz beschattung terrasse schatten", b: "markise", ziel: "markise" },
  { t: "Beschattung", u: "Rollläden und Markise", w: "rollladen rolladen jalousie hoch runter schatten fenster", b: "rollo", ziel: "beschattung" },
  { t: "Fassade und Sonnenbahn", u: "Beschattung", w: "sonne süden westen osten haus 3d wann scheint", b: "sonne", ziel: "beschattung/fassade" },
  { t: "Tagesplan der Rollläden", u: "Beschattung", w: "heute noch wann öffnet schließt", b: "uhr", ziel: "beschattung/tagesplan" },
  { t: "Morgens und abends", u: "Beschattung", w: "zeiten uhrzeit dämmerung hell dunkel feiertag wochenende ausnahme automatisch", b: "uhr", ziel: "beschattung/zeiten", wer: "admin" },
  { t: "Hitze draußen halten", u: "Beschattung", w: "hitzeschutz sommer heiß kühl sonne schatten automatisch", b: "sonne", ziel: "beschattung/hitze", wer: "admin" },
  { t: "Sonnenwärme nutzen", u: "Beschattung", w: "winter kalt heizen sonne öffnen", b: "flamme", ziel: "beschattung/hitze", wer: "admin" },
  { t: "Urlaub", u: "Beschattung", w: "verreist abwesend anwesenheit einbrecher bewohnt unregelmäßig ferien reise zufall", b: "house", ziel: "beschattung/urlaub", wer: "admin" },
  { t: "Rollläden aufs Handy melden", u: "Meldungen", w: "benachrichtigung push nicht angekommen tür offen rollladen", b: "ton", ziel: "melden", wer: "mensch" },
  { t: "Schutz bei Sturm", u: "Beschattung", w: "automatik wind rollladen regeln", b: "wind", ziel: "beschattung/automatik" },
  { t: "Rollläden auswählen", u: "Beschattung", w: "hinzufügen neu entfernen antrieb", b: "zahn", ziel: "beschattung/wahl", wer: "admin" },
  { t: "Fahrprobe der Rollläden", u: "Beschattung", w: "richtung falsch herum", b: "rollo", ziel: "beschattung/probe", wer: "admin" },
  { t: "Quellen für Markise", u: "Antrieb, Windmesser, Regenmelder", w: "platz plätze motor somfy weitere markise", b: "zahn", ziel: "markise/plaetze", wer: "admin" },
  { t: "Sonne und Schatten", u: "Markise", w: "beschatten probelauf richtung terrasse süden westen", b: "sonne", ziel: "markise/sonne/antrieb", wer: "admin" },
  { t: "Notfall für die Markise", u: "wenn der Server ausfällt", w: "automation yaml home assistant ausfall", b: "schild", ziel: "markise/notfall", wer: "admin" },
  { t: "Meldungen", u: "Handys, Ruhezeit, Erinnerungen", w: "handy push ruhe leise laut nachricht benachrichtigung probealarm", b: "ton", ziel: "melden", wer: "mensch" },
  { t: "Strom übrig", u: "Meldungen", w: "überschuss waschmaschine einspeisung", b: "energyMix", ziel: "melden", wer: "mensch" },
  { t: "Ungewöhnlicher Verbrauch", u: "Meldungen", w: "herd vergessen mehr", b: "haus", ziel: "melden", wer: "mensch" },
  { t: "Eigene Warnungen", u: "Wetter", w: "sturm böen grenze hitze glätte gewitter", b: "schild", ziel: "wetter/warnungen", wer: "admin" },
  { t: "Quellen für Wetter", u: "Wetterstation, Regenmelder", w: "platz plätze station dwd nina", b: "zahn", ziel: "wetter/plaetze", wer: "admin" },
  { t: "Dein Ort", u: "Wetter", w: "adresse stadt plz postleitzahl", b: "kompass", ziel: "verbindungen/ort", wer: "admin" },
  { t: "Quellen für Energie", u: "Zähler, Solaranlage, Speicher", w: "platz plätze fronius tibber pulse akku batterie", b: "zahn", ziel: "energie/plaetze", wer: "admin" },
  { t: "Strompreis", u: "Tibber, Home Assistant oder fest", w: "tarif cent vergütung grundpreis tibber", b: "price", ziel: "energie/platz/preis", wer: "admin" },
  { t: "Verbraucher", u: "Wallbox, Waschmaschine und Co.", w: "geräte steckdose auto spülmaschine", b: "stecker", ziel: "energie/verbraucher", wer: "admin" },
  { t: "Alte Werte", u: "aus Home Assistant oder von Abrechnungen", w: "statistik übernehmen jahre früher", b: "uhr", ziel: "energie/alt", wer: "admin" },
  { t: "Verbindungen", u: "Home Assistant, Fronius, DWD", w: "ha dienst nina tibber", b: "link", ziel: "verbindungen", wer: "mensch" },
  { t: "Geräte aus Home Assistant", u: "auswählen, was der Server nutzt", w: "entität sensor", b: "sensor", ziel: "verbindungen/geraete", wer: "admin" },
  { t: "Update-Center", u: "Version, Kanal, Zurück", w: "aktualisieren neu beta stabil", b: "runter", ziel: "updates", wer: "mensch" },
  { t: "Fehler-Check", u: "prüft und erklärt", w: "problem kaputt hilfe geht nicht", b: "lupe", ziel: "check", wer: "mensch" },
  { t: "Meine Tickets", u: "anonym fragen und melden", w: "hilfe support wunsch frage", b: "brief", ziel: "tickets", wer: "mensch" },
  { t: "Neues Ticket", u: "Hilfe", w: "melden schreiben support", b: "brief", ziel: "tickets/neu", wer: "mensch" },
  { t: "Benutzer", u: "Familie, Tablet, Passwort", w: "passwort wandtablet konto person", b: "person", ziel: "benutzer", wer: "mensch" },
  { t: "Sicherungen", u: "jede Nacht von selbst", w: "backup wiederherstellen", b: "schloss", ziel: "sicherungen", wer: "admin" },
  { t: "Protokoll", u: "wer, wann, was", w: "verlauf log", b: "liste", ziel: "protokoll", wer: "mensch" },
  { t: "Aussehen", u: "Einstellungen", w: "hell dunkel design glas farbe farbton meer abend polar glut durchsichtig", b: "palette", ziel: "einstellen" },
];
const rollos = (was: string) => ruf("beschattung/alle", { was }).then((r) => sag(r.zahl ? `${r.zahl} fahren ${was}` : "Es gibt nichts zu fahren"));
const stumm = (an: boolean) => ruf("melden/stumm", { an }).then(() => sag(an ? "Heute stumm. Unwetter kommen trotzdem." : "Meldungen sind wieder an"));

class Suche extends LitElement {
  static properties = { stand: { attribute: false }, q: { state: true }, i: { state: true } };
  declare stand: Stand; declare q: string; declare i: number;
  constructor() { super(); this.q = ""; this.i = 0; }
  createRenderRoot() { return this; }
  firstUpdated() { const d = this.querySelector("dialog")!; d.showModal(); this.querySelector("input")!.focus(); }
  private zu() { this.dispatchEvent(new Event("zu")); }
  private los(x: Treffer) { this.zu(); if (x.ziel) geh(x.ziel); else Promise.resolve(x.tu!()).catch((e) => sag(e.message)); }
  private get liste() {
    const wer = this.stand.wer!, design = document.documentElement.dataset.design, q = this.q.trim().toLowerCase().split(/\s+/).filter(Boolean);
    const befehle: Treffer[] = [
      { t: "Heute stumm", u: "Befehl", w: "ruhe leise aus meldungen", b: "ton", tu: () => stumm(true) }, { t: "Meldungen wieder an", u: "Befehl", w: "stumm aus laut", b: "ton", tu: () => stumm(false) },
      { t: "Alle Rollläden hoch", u: "Befehl", w: "öffnen auf", b: "rollo", tu: () => rollos("hoch") }, { t: "Alle Rollläden runter", u: "Befehl", w: "schließen zu", b: "rollo", tu: () => rollos("runter") },
      design === "hell" ? { t: "Dunkel schalten", u: "Befehl", w: "design nacht", b: "mond", tu: () => geraet.setze("design", "dunkel") } : { t: "Hell schalten", u: "Befehl", w: "design tag", b: "sonne", tu: () => geraet.setze("design", "hell") },
      { t: "Abmelden", u: "Befehl", w: "raus logout", b: "zurueck", tu: () => abmelden(wer) }];
    const da = [...SEITEN, ...befehle].filter((x) => !x.wer || wer.rolle === "admin" || (x.wer === "mensch" && wer.rolle === "familie"));
    if (!q.length) return da.filter((x) => ["Heute", "Energie", "Wetter", "Beschattung", "Meldungen", "Heute stumm", "Fehler-Check", "Dunkel schalten", "Hell schalten"].includes(x.t));
    const punkte = (x: Treffer) => { const t = x.t.toLowerCase(), a = `${t} ${x.u} ${x.w}`.toLowerCase(); return q.every((s) => a.includes(s)) ? (t.startsWith(q[0]) ? 0 : t.includes(q[0]) ? 1 : 2) : 9; };
    return da.map((x) => [punkte(x), x] as [number, Treffer]).filter(([p]) => p < 9).sort((a, b) => a[0] - b[0]).map(([, x]) => x).slice(0, 8);
  }
  private taste(e: KeyboardEvent, l: Treffer[]) {
    const d = { ArrowDown: 1, ArrowUp: -1 }[e.key];
    if (d) { e.preventDefault(); this.i = (this.i + d + l.length) % Math.max(1, l.length); this.updateComplete.then(() => this.querySelector(".an")?.scrollIntoView({ block: "nearest" })); }
    if (e.key === "Enter" && l[this.i]) { e.preventDefault(); this.los(l[this.i]); }
  }
  render() {
    const l = this.liste;
    return html`<dialog class="suchfenster" aria-label="Suche" @close=${() => this.zu()} @click=${(e: Event) => { if ((e.target as Element).tagName === "DIALOG") this.zu(); }}><div class="k">
      <div class="suchzeile">${linie("lupe", 22)}<input type="text" role="combobox" aria-expanded="true" aria-controls="treffer" aria-activedescendant=${l.length ? "tr" + this.i : nothing} aria-label="Suchen oder Befehl" placeholder="Suchen oder Befehl …" autocomplete="off" autocapitalize="off" spellcheck="false" .value=${this.q} @input=${(e: any) => { this.q = e.target.value; this.i = 0; }} @keydown=${(e: KeyboardEvent) => this.taste(e, l)}><button class="b rund" aria-label="Schließen" @click=${() => this.zu()}>${linie("kreuz")}</button></div>
      <div id="treffer" role="listbox" aria-label="Treffer">${l.map((x, n) => html`<div role="option" id="tr${n}" aria-selected=${n === this.i} class="treffer ${n === this.i ? "an" : ""}" @pointermove=${() => { this.i = n; }} @click=${() => this.los(x)}>${glas(x.b, "", 34)}<div class="w1"><b>${x.t}</b><span class="mm">${x.u}</span></div>${linie("vor", 18)}</div>`)}</div>
      ${l.length ? nothing : html`<p class="m" style="padding:14px 8px">Dazu gibt es nichts. Versuche ein anderes Wort.</p>`}</div></dialog>`;
  }
}
customElements.define("sw-suche", Suche);
