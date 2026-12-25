// Verbindungen: Home Assistant, Dienste, Ort und die Geräte, die der Server nutzen soll.
import { LitElement } from "lit";
import { Seite, html, nothing, glas, linie, chip, weg, geh, ruf, frage, auswahl } from "./basis.js";
import { wann } from "./kern.js";
import type { Symbol } from "./symbole.js";
const GRUEN = "#34d399", TUERKIS = "#2dd4bf", ORANGE = "#fb923c", BLAU = "#60a5fa", GELB = "#fbbf24", ROT = "#f87171", GRAU = "#94a3b8";
const ARTFARBE: Record<string, string> = { wind: "#38bdf8", tropfen: "#38bdf8", auto: GRUEN, akku: GRUEN, blitz: ROT, sonne: GELB, flamme: ORANGE, rollo: "#a78bfa", tor: "#a78bfa", fenster: BLAU, stecker: ORANGE, lampe: GELB, kreis: TUERKIS, ton: "#c084fc", handy: "", thermo: ORANGE, link: "" };
const g = (b: string, n = 42) => glas((b === "link" ? "sensor" : b) as Symbol, ARTFARBE[b] ?? "", n);
export const stand = (s: any) => s.art === "ok" ? chip("verbunden") : s.art === "verbindet" ? chip("verbindet", GRAU) : chip("gestört", "var(--s2)");
const WAS: Record<string, [Symbol, string, string]> = { dwd: ["sonnewolke", "#38bdf8", "Vorhersage, Messwerte, Warnungen"], nina: ["schild", ROT, "Meldungen des Bevölkerungsschutzes"], fronius: ["dach", GELB, "Wechselrichter und Zähler, direkt im Heimnetz"], tibber: ["euro", "#e879f9", "Strompreise für heute und morgen"] };
const FOLGT: [string, [string, Symbol, string, string][]][] = [["Wetter", [["Ecowitt", "wind", "#38bdf8", "eigene Wetterstation"]]], ["Strom", [["go-e, KEBA", "wallbox" as Symbol, GRUEN, "Wallbox"]]], ["Haus", [["Fritzbox", "stecker", BLAU, "Heizkörper und Steckdosen"], ["MQTT", "link", BLAU, "für eigene Geräte"]]]];

// Nach dem Verbinden dorthin zurück, wo jemand angefangen hat
let dann = "";
export function zuHa(zurueck: string) { dann = zurueck; geh("verbindungen/ha"); }

class Verbindungen extends Seite {
  hoert = ["verbindungen", "werte"];
  async hole() { return ruf("verbindungen"); }
  inhalt() {
    const t = this.admin ? this.teil : "";
    return t === "ha" ? this.ha() : t === "geraete" ? html`<sw-auswahl></sw-auswahl>` : t === "dienst" ? this.dienst() : t === "ort" ? this.ort() : this.alles();
  }
  private v = (art: string) => this.d.verbindungen.find((x: any) => x.art === art);
  private alles() {
    const ha = this.v("ha"), dienste = this.d.verbindungen.filter((x: any) => x.art !== "ha"), ge = this.d.geraete;
    return html`<div class="g2"><div class="stapel"><section class="k"><div class="r">${glas("haus", TUERKIS, 50)}<div class="w1"><b style="font-size:1.1rem">Home Assistant</b><span class="mm">${!ha ? "noch nicht verbunden" : ha.stand.art === "gestoert" ? ha.stand.text : this.d.ha?.geladen ? `${ge.length} von ${this.d.ha.geraete} Geräten genutzt` : "Geräte werden geladen"}</span></div>${ha ? stand(ha.stand) : nothing}</div>
        ${this.admin ? ha ? html`<div class="r um" style="margin-top:14px"><button class="b h w1" ?disabled=${!this.d.ha?.geladen} @click=${weg("verbindungen/geraete")}>Geräte auswählen</button><button class="b" @click=${weg("verbindungen/ha")}>Einstellen</button></div>` : html`<button class="b h voll" style="margin-top:14px" @click=${() => zuHa("verbindungen/geraete")}>Verbinden</button>` : nothing}</section>
      <section class="k"><h2>Direkt verbunden</h2>${dienste.length ? dienste.map((x: any) => html`<div class="z">${glas(WAS[x.art][0], WAS[x.art][1], 40)}<div class="w1"><b>${x.name}</b><span class="mm">${x.stand.art === "gestoert" ? x.stand.text : `${x.art === "fronius" ? x.adresse.replace(/^http:\/\//, "") : x.art === "tibber" ? "Strompreise" : this.d.ort?.name ?? ""}${x.stand.zeit ? ", " + wann(x.stand.zeit) : ""}`}</span></div>${stand(x.stand)}
          ${this.admin ? html`<button class="b rund rot" aria-label="${x.name} trennen" @click=${() => this.trenne(x)}>${linie("weg")}</button>` : nothing}</div>`) : html`<p class="m">Noch kein Dienst.</p>`}
        ${this.admin ? html`<div class="r um" style="margin-top:10px"><button class="b" @click=${weg("verbindungen/dienst")}>${linie("plus")}Dienst verbinden</button>${this.d.ort ? html`<button class="b" @click=${weg("verbindungen/ort")}>Ort ändern</button>` : nothing}</div>` : nothing}</section></div>
      <section class="k"><h2>Geräte, die der Server nutzt</h2>${ge.length ? ge.map((x: any) => html`<a class="z" href="/geraet/${x.id}" @click=${weg("geraet/" + x.id)}>${g(x.bild, 40)}<div class="w1"><b>${x.name}</b><span class="mm">${[x.arttitel, x.raum].filter(Boolean).join(", ")}</span></div>${geraetStand(x)}</a>`) : html`<p class="m">Noch keines. ${ha ? "Wähle aus, was der Server nutzen soll." : "Sie kommen aus Home Assistant."}</p>`}</section></div>`;
  }
  private async trenne(x: any) {
    const ha = x.art === "ha";
    if (await frage(`${x.name} trennen?`, ha ? "Die Auswahl deiner Geräte geht dabei verloren. In Home Assistant ändert sich nichts." : x.art === "fronius" ? "Das Modul Energie bekommt dann keine Werte mehr. Was schon gezählt ist, bleibt." : x.art === "tibber" ? "Neue Preise kommen dann nicht mehr. Die bisherigen bleiben." : x.art === "dwd" ? "Das Modul Wetter arbeitet dann nicht mehr." : "Meldungen des Bevölkerungsschutzes kommen dann nicht mehr.", "Trennen", { rot: true })) if (await this.tue(() => ruf("verbindungen/" + x.art, undefined, "DELETE").then(() => this.lade()), "Getrennt") && ha) geh("verbindungen");
  }
  private ha() {
    const ha = this.v("ha");
    const los = async (e: Event) => {
      e.preventDefault();
      if (await this.tue(() => ruf("verbindungen/ha", Object.fromEntries(new FormData(e.target as HTMLFormElement))), "Verbunden")) { const z = dann || "verbindungen/geraete"; dann = ""; geh(z); }
    };
    if (this.d.direkt && (!ha || ha.direkt)) return html`<section class="k schmal"><div class="r">${glas("haus", TUERKIS, 50)}<div class="w1"><h3>Home Assistant</h3>${ha ? nothing : html`<span class="mm">Der Server läuft dort als App. Adresse und Schlüssel braucht er nicht.</span>`}</div>${ha ? stand(ha.stand) : nothing}</div>
      ${ha?.stand.art === "gestoert" ? html`<p class="fehler" style="margin-top:12px">${ha.stand.text}</p>` : nothing}<p class="m" style="margin:12px 0">Der Server liest nur. Auf Wunsch schickt er Meldungen an deine Handys und fährt die Markise, die du auswählst. Sonst schaltet er nichts.</p>
      ${ha ? html`<button class="b rot" @click=${() => this.trenne(ha)}>Trennen</button>` : html`<button class="b h voll" ?disabled=${this.tut} @click=${async () => { if (await this.tue(() => ruf("verbindungen/ha", { direkt: true }), "Verbunden")) { const z = dann || "verbindungen/geraete"; dann = ""; geh(z); } }}>${this.tut ? "Verbindet …" : "Verbinden"}</button>`}</section>`;
    return html`<div class="g2"><form class="k" @submit=${los}><h2>${ha ? "Zugang ändern" : "Home Assistant verbinden"}</h2>
        <label class="feld">Adresse<input name="adresse" required maxlength="200" autocomplete="off" autocapitalize="off" spellcheck="false" placeholder="192.168.1.5:8123" .value=${ha?.adresse ?? ""}></label>
        <label class="feld">Zugriffsschlüssel${ha ? ", leer lassen, wenn er gleich bleibt" : ""}<input name="schluessel" type="password" ?required=${!ha} autocomplete="off"></label>
        <button class="b h" ?disabled=${this.tut}>${this.tut ? "Prüft …" : ha ? "Prüfen und speichern" : "Verbinden"}</button><p class="mm">Der Server liest nur. Auf Wunsch schickt er Meldungen an deine Handys und fährt die Markise, die du auswählst. Sonst schaltet und ändert er nichts.</p></form>
      <div class="stapel"><section class="k"><h2>So bekommst du den Schlüssel</h2><ol class="folge"><li>Öffne Home Assistant und tippe unten links auf deinen Namen.</li><li>Öffne den Reiter „Sicherheit“.</li><li>Ganz unten bei „Langlebige Zugriffstoken“: „Token erstellen“.</li><li>Nenne ihn „Strom & Wärme“ und kopiere ihn hierher. Er wird nur einmal gezeigt.</li></ol><p class="mm" style="margin-top:8px">Ein Benutzer ohne Adminrechte reicht dafür aus.</p></section>
      ${ha ? html`<section class="k"><h2>Stand</h2><div class="z erst"><div class="w1"><b>${ha.stand.art === "gestoert" ? ha.stand.text : ha.stand.art === "ok" ? `Home Assistant ${this.d.ha?.version}` : "Wird verbunden"}</b><span class="mm">${ha.stand.zeit ? "letzter Wert " + wann(ha.stand.zeit) : ""}</span></div>${stand(ha.stand)}</div><button class="b rot" @click=${() => this.trenne(ha)}>Trennen</button></section>` : nothing}</div></div>`;
  }
  private dienst() {
    const neu = Object.keys(WAS).filter((a) => !this.v(a)), name: Record<string, string> = { dwd: "DWD", nina: "NINA", fronius: "Fronius", tibber: "Tibber" };
    const nimm = (a: string) => a === "fronius" ? geh("energie/platz/solar") : a === "tibber" ? geh("energie/platz/preis") : this.d.ort ? this.tue(() => ruf("verbindungen/" + a, { ort: "" }), "Verbunden").then((ok) => ok && geh("verbindungen")) : geh("verbindungen/ort");
    return html`<div class="schmal stapel">${neu.length ? html`<section class="k"><h2>Jetzt verfügbar</h2>${neu.map((a) => html`<div class="z">${glas(WAS[a][0], WAS[a][1], 40)}<div class="w1"><b>${name[a]}</b><span class="mm">${WAS[a][2]}</span></div><button class="b h" ?disabled=${this.tut} @click=${() => nimm(a)}>Verbinden</button></div>`)}</section>` : nothing}
      <section class="k"><h2>Folgt mit den nächsten Modulen</h2>${FOLGT.flatMap(([, l]) => l.map(([n, i, f, u]) => html`<div class="z">${glas(i, f, 38)}<div class="w1"><b>${n}</b><span class="mm">${u}</span></div>${chip("folgt", GRAU)}</div>`))}<p class="mm" style="margin-top:8px">Bis dahin gehen diese Geräte über Home Assistant.</p></section></div>`;
  }
  private ort() {
    return html`<section class="k schmal"><h2>${this.d.ort ? `Bisher: ${this.d.ort.name}` : "Wo wohnst du?"}</h2><p class="m" style="margin-bottom:10px">Der Ort gilt für alle Dienste. Er bleibt auf deinem Server, DWD und NINA bekommen nur die Abfrage für das Gebiet.</p>
      <sw-ort .gewaehlt=${(o: any) => this.tue(() => ruf("ort", { ort: o.id }, "PUT"), "Gespeichert").then((ok) => ok && geh(this.v("dwd") ? "verbindungen" : "verbindungen/dienst"))}></sw-ort></section>`;
  }
}
const geraetStand = (x: any) => x.stand === "ok" ? (x.frage ? chip("kurze Frage", BLAU) : x.haupt ? chip(x.haupt) : nothing) : chip({ fehlt: "gibt es nicht mehr", getrennt: "getrennt", leer: "Sensor fehlt", still: "kein Wert" }[x.stand as string], x.stand === "getrennt" ? GRAU : "var(--s2)");

// ---------------------------------------------------------------- Ort suchen
class Ort extends LitElement {
  static properties = { gewaehlt: { attribute: false }, liste: { state: true }, text: { state: true } };
  declare gewaehlt: (o: any) => void; declare liste: any[]; declare text: string;
  private nr = 0;
  constructor() { super(); this.liste = []; this.text = ""; }
  createRenderRoot() { return this; }
  private async suche(q: string) {
    const n = ++this.nr;
    try { const l = (await ruf("orte?q=" + encodeURIComponent(q))).orte; if (n === this.nr) { this.liste = l; this.text = l.length || q.trim().length < 3 ? "" : "Kein Ort gefunden. Versuche es mit der Postleitzahl."; } } catch (e) { this.text = (e as Error).message; }
  }
  render() {
    return html`<label class="feld">Postleitzahl oder Ort<input type="search" autocomplete="postal-code" enterkeyhint="search" @input=${(e: any) => this.suche(e.target.value)}></label>
      <div style="margin-top:8px">${this.liste.map((o) => html`<button type="button" class="z" @click=${() => this.gewaehlt(o)}><div class="w1"><b>${o.plz} ${o.name}</b><span class="mm">${o.kreis}</span></div>${linie("vor", 18)}</button>`)}${this.text ? html`<p class="m" role="status">${this.text}</p>` : nothing}</div>`;
  }
}

// ---------------------------------------------------------------- Geräte aus Home Assistant auswählen
class Auswahl extends Seite {
  static properties = { ...Seite.properties, modul: {}, fuer: { attribute: false }, q: { state: true }, alle: { state: true }, raum: { state: true }, offen: { state: true }, wahl: { state: true } };
  declare modul: string; declare fuer: string; declare q: string; declare alle: boolean; declare raum: boolean; declare offen: string; declare wahl: Map<string, boolean>;
  constructor() { super(); this.modul = "wetter"; this.fuer = ""; this.q = ""; this.alle = false; this.raum = false; this.offen = ""; this.wahl = new Map(); }
  hoert = ["verbindungen"];
  async hole() { return ruf("ha/geraete"); }
  private an = (x: any) => this.wahl.get(x.fremd) ?? x.da;
  private tippe(x: any) {
    if (this.fuer) return this.tue(() => ruf(`module/${this.modul}/plaetze/${this.fuer}`, { fremd: x.fremd }, "PUT").then((r) => geh(this.modul === "markise" ? "markise" : "geraet/" + r.geraet)), `${x.name} ist auf dem Platz`);
    const w = new Map(this.wahl), neu = !this.an(x);
    neu === x.da ? w.delete(x.fremd) : w.set(x.fremd, neu);
    this.wahl = w;
  }
  private async uebernimm() {
    const alle = this.d.gruppen.flatMap((x: any) => x.geraete), dazu = [...this.wahl].filter(([, v]) => v).map(([f]) => f), weg_ = [...this.wahl].filter(([, v]) => !v).map(([f]) => f);
    if (weg_.length && !(await frage(weg_.length === 1 ? `${alle.find((x: any) => x.fremd === weg_[0])?.name ?? "Gerät"} abwählen?` : `${weg_.length} Geräte abwählen?`, "Ihre Plätze in den Modulen werden frei. In Home Assistant ändert sich nichts.", "Abwählen", { rot: true }))) return;
    if (await this.tue(() => ruf("ha/geraete", { dazu, weg: weg_ }, "PUT"), "Gespeichert")) { this.wahl = new Map(); geh("verbindungen"); }
  }
  private gruppen(): any[] {
    let l = this.d.gruppen;
    if (this.raum) { const r = new Map<string, any>(); for (const x of l) for (const y of x.geraete) { const n = y.raum || "Ohne Raum"; if (!r.has(n)) r.set(n, { id: "r:" + n, name: n, geraete: [] }); r.get(n).geraete.push({ ...y, von: x.name }); } l = [...r.values()].sort((a, b) => +(a.name === "Ohne Raum") - +(b.name === "Ohne Raum") || a.name.localeCompare(b.name, "de")); }
    const q = this.q.trim().toLowerCase();
    return l.map((x: any) => ({ ...x, geraete: x.geraete.filter((y: any) => (this.alle || q || y.passt.length || this.an(y)) && (!q || `${y.name} ${y.modell} ${y.hersteller} ${y.arttitel} ${y.raum} ${x.name}`.toLowerCase().includes(q))) })).filter((x: any) => x.geraete.length);
  }
  inhalt() {
    const l = this.gruppen(), breit = matchMedia("(min-width:900px)").matches, q = !!this.q.trim(), auf = l.find((x) => x.id === this.offen) ?? (breit ? l[0] : null), n = this.wahl.size;
    const gewaehlt = this.d.gruppen.flatMap((x: any) => x.geraete).filter(this.an).length;
    const zeig = q ? l : auf ? [auf] : [];
    const suche = html`<input type="search" placeholder="Suchen" aria-label="Geräte suchen" .value=${this.q} @input=${(e: any) => { this.q = e.target.value; }} style="width:100%">`;
    const links = html`<section class="k gruppen">${suche}<div style="margin-top:8px">${l.map((x) => html`<button class="gruppe" aria-pressed=${!q && x.id === auf?.id} @click=${() => { this.offen = x.id; this.q = ""; }}>${glas(x.id.startsWith("r:") ? "haus" : x.id === "ohne" ? "liste" : "link", x.id === "ohne" ? "#a78bfa" : TUERKIS, 34)}<div class="w1"><b>${x.name}</b><span class="mm">${x.id === "ohne" ? `${x.geraete.length} einzelne Entitäten` : x.geraete.length === 1 ? "1 Gerät" : `${x.geraete.length} Geräte`}${(() => { const m = x.geraete.filter(this.an).length; return m && !this.fuer ? `, ${m} gewählt` : ""; })()}</span></div></button>`)}</div></section>`;
    return html`${this.fuer ? html`<p class="m" style="padding:0 6px 12px">Tippe auf das Gerät, das auf den Platz soll.</p>` : nothing}
      <div class="r um" style="margin-bottom:12px"><select aria-label="Welche Geräte zeigen" @change=${(e: any) => { this.alle = e.target.value === "alle"; }}><option value="passt" ?selected=${!this.alle}>Passende Geräte</option><option value="alle" ?selected=${this.alle}>Alle Geräte</option></select>
        <select aria-label="Geräte ordnen" @change=${(e: any) => { this.raum = e.target.value === "raum"; this.offen = ""; }}><option value="i" ?selected=${!this.raum}>nach Integration</option><option value="raum" ?selected=${this.raum}>nach Raum</option></select></div>
      <div class="waehler">${breit || (!auf && !q) || (q && !breit) ? (q && !breit ? html`<section class="k">${suche}</section>` : links) : nothing}
        <div class="stapel">${!breit && auf && !q ? html`<button class="b" style="justify-self:start" @click=${() => { this.offen = ""; }}>${linie("zurueck")}Alle Gruppen</button>` : nothing}
          ${zeig.map((x) => html`<h2 style="margin:4px 6px 0">${x.name}</h2>${x.geraete.map((y: any) => html`<button class="k geraet ${this.an(y) ? "an" : ""}" role=${this.fuer ? nothing : "checkbox"} aria-checked=${this.fuer ? nothing : this.an(y)} ?disabled=${this.tut} @click=${() => this.tippe(y)}>${g(y.bild, 44)}<div class="w1"><b>${y.name}</b><span class="mm">${[y.arttitel, y.kurz, y.raum && !this.raum ? y.raum : ""].filter(Boolean).join(" · ")}</span><span class="mm zu">${y.passt.length ? "Passt zu: " + y.passt.join(", ") : "Wird noch von keinem Modul gebraucht"}</span></div>${this.fuer ? nothing : html`<span class="haken" aria-hidden="true">${this.an(y) ? linie("ok", 18) : nothing}</span>`}</button>`)}`)}
          ${!l.length ? html`<section class="k"><p class="m">${q ? "Nichts gefunden." : "Kein passendes Gerät. Schalte oben auf „Alle Geräte“ um."}</p></section>` : nothing}</div></div>
      ${this.fuer ? nothing : html`<div class="k unten r sp"><b>${gewaehlt} gewählt</b><button class="b h" ?disabled=${!n || this.tut} @click=${() => this.uebernimm()}>Übernehmen</button></div>`}`;
  }
}

// ---------------------------------------------------------------- Ein Gerät
class Geraet extends Seite {
  hoert = ["verbindungen", "werte"];
  async hole() { return (await ruf("geraete/" + this.teil)).geraet; }
  private aendere = (d: object, text = "Gespeichert") => this.tue(async () => { this.d = (await ruf("geraete/" + this.teil, d, "PUT")).geraet; }, text);
  inhalt() {
    const d = this.d, l = d.rollen.find((r: any) => r.id === "leistung"), rest = d.entitaeten.filter((e: any) => !d.rollen.some((r: any) => r.e === e.e)), seltsam = rest.filter((e: any) => e.hinweis), fest = !this.admin || this.tut;
    const kaufe = (ja: boolean) => this.aendere({ richtung: (l.roh > 0) === ja ? 1 : -1 }, "Danke, die Richtung stimmt jetzt");
    return html`<div class="g2 breit"><div class="stapel"><section class="k"><div class="r">${g(d.bild, 54)}<div class="w1"><h3>${d.name}</h3><p class="m">${[d.arttitel, d.raum].filter(Boolean).join(", ")}</p></div>${geraetStand({ ...d, frage: false })}</div>${d.stand === "fehlt" ? html`<p class="fehler" style="margin-top:10px">In Home Assistant gibt es dieses Gerät nicht mehr. Wähle es ab oder ersetze es.</p>` : nothing}</section>
      ${d.frage && this.admin && d.stand === "ok" ? html`<section class="k"><h2>Eine kurze Frage</h2>${Math.abs(l.roh ?? 0) < 20 ? html`<p class="m">Gerade fließt fast kein Strom. Schau später noch einmal herein, dann lässt sich die Richtung klären.</p>` : html`<p>Der Zähler zeigt gerade <b>${l.wert}</b>. Kaufst du Strom oder speist du ein?</p><div class="r um" style="margin-top:12px"><button class="b h" ?disabled=${fest} @click=${() => kaufe(true)}>Ich kaufe</button><button class="b" ?disabled=${fest} @click=${() => kaufe(false)}>Ich speise ein</button></div>`}</section>` : nothing}
      ${d.rollen.length ? html`<section class="k"><h2>Das nutzt der Server</h2>${d.rollen.map((r: any) => html`<div class="z rolle"><div class="w1"><b>${r.titel}</b>${this.admin && d.entitaeten.length ? html`<select aria-label="Sensor für ${r.titel}" ?disabled=${fest} @change=${(e: any) => this.aendere({ zuordnung: { [r.id]: e.target.value } })}><option value="" ?selected=${!r.e}>nicht vorhanden</option>${d.entitaeten.filter((e: any) => r.wahl.includes(e.e) || e.e === r.e).map((e: any) => html`<option value=${e.e} ?selected=${e.e === r.e}>${e.name} (${e.wert})</option>`)}</select>` : html`<span class="mm">${d.entitaeten.find((e: any) => e.e === r.e)?.name ?? "nicht vorhanden"}</span>`}</div><b class="wert">${r.wert || (r.e ? "kein Wert" : "")}</b></div>`)}</section>` : nothing}
      ${seltsam.length ? html`<section class="k"><h2>Diese Werte sehen falsch aus</h2><p class="m">Der Server benutzt sie nicht. Die Ursache liegt in Home Assistant.</p>${seltsam.map((e: any) => html`<div class="z"><div class="w1"><b>${e.name}</b><span class="mm" style="color:var(--s2)">${e.hinweis}</span></div><b class="wert">${e.wert}</b></div>`)}</section>` : nothing}</div>
      <div class="stapel"><section class="k"><h2>Genutzt von</h2>${d.genutzt.map((x: string) => html`<div class="z">${glas("ok", GRUEN, 34)}<b class="w1">${x}</b></div>`)}${d.genutzt.length ? nothing : html`<p class="m">${d.passt.length ? `Noch keinem Modul. Passt zu: ${d.passt.join(", ")}.` : "Noch keinem Modul."}</p>`}</section>
        ${this.admin ? html`<section class="k"><h2>Gerät</h2>${auswahl("Das ist ein", d.art, d.arten, (v) => this.aendere({ art: v }), fest, true)}<div class="z"><div class="w1"><b>Weg</b><span class="mm">${d.integration ? d.integration + " → " : ""}Home Assistant → Server</span></div></div><button class="b rot" @click=${async () => { if (await frage(`${d.name} abwählen?`, "Seine Plätze in den Modulen werden frei. In Home Assistant ändert sich nichts.", "Abwählen", { rot: true })) if (await this.tue(() => ruf("geraete/" + d.id, undefined, "DELETE"), "Abgewählt")) geh("verbindungen"); }}>Abwählen</button></section>` : nothing}
        ${rest.length > seltsam.length ? html`<details class="k"><summary><b>Weitere Sensoren (${rest.length - seltsam.length})</b></summary>${rest.filter((e: any) => !e.hinweis).map((e: any) => html`<div class="z"><div class="w1"><b>${e.name}</b><span class="mm">${e.id}</span></div><span class="wert">${e.wert}</span></div>`)}</details>` : nothing}</div></div>`;
  }
}
for (const [n, k] of Object.entries({ verbindungen: Verbindungen, ort: Ort, auswahl: Auswahl, geraet: Geraet })) customElements.define("sw-" + n, k);
