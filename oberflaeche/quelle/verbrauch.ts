// Energie: große Verbraucher, alte Werte und die Karten für „Heute“ und das Wandtablet.
import { Seite, html, nothing, glas, linie, weg, ruf, sag, frage } from "./basis.js";
import { fluss, kw, kwh, euro, z } from "./energie.js";
import type { Symbol } from "./symbole.js";
const SONNE = "#fbbf24", AKKU = "#34d399", NETZ = "#a78bfa", EIN = "#60a5fa", GRAU = "#94a3b8", TUERKIS = "#2dd4bf", ORANGE = "#fb923c";
const FARBEN: Record<string, string> = { auto: "#6f97e8", tropfen: "#38bdf8", schnee: "#7dd3fc", thermo: ORANGE, flamme: "#f87171", wind: "#2dd4bf", lampe: SONNE, bild: "#e879f9", stecker: "#a78bfa" };
const symbol = (b: string, g = 40) => glas(b as Symbol, FARBEN[b] ?? NETZ, g);
const tagText = (s: number) => new Date(s * 1000).toLocaleDateString("de", { day: "numeric", month: "long", year: "numeric" });

// ---------------------------------------------------------------- Wohin ging der Strom?
export function wohinKarte(w: any, admin: boolean, ohne: boolean) {
  if (!w.eingerichtet) return admin ? html`<section class="k"><h2>Wohin ging der Strom?</h2><div class="r">${symbol("stecker", 46)}<div class="w1"><b>Große Verbraucher</b><span class="mm">Zum Beispiel Wallbox, Waschmaschine oder Trockner.</span></div></div><button class="b h voll" style="margin-top:12px" @click=${weg("energie/verbraucher")}>Verbraucher wählen</button></section>` : nothing;
  const ganz = Math.max(w.last, w.liste.reduce((s: number, x: any) => s + x.kwh, 0)), pz = (v: number) => ganz > .01 ? Math.round(v / ganz * 100) : 0;
  const reihe = (b: unknown, n: string, v: number, u: string, f: string) => html`<div class="wohin">${b}<div class="w1"><div class="r sp"><b>${n}</b><b>${kwh(v)}</b></div><div class="spur" aria-hidden="true"><i style="width:${Math.max(ganz ? v / ganz * 100 : 0, 1)}%;background:${f}"></i></div><div class="r sp mm"><span>${u}</span><span>${pz(v)} %</span></div></div></div>`;
  return html`<section class="k"><h2>Wohin ging der Strom?</h2>${w.liste.length ? nothing : html`<p class="m">In dieser Zeit hat noch kein Verbraucher gezählt.</p>`}
    ${w.liste.map((x: any) => reihe(symbol(x.bild, 38), x.name, x.kwh, [x.sonne ? `${x.sonne} % Sonne` : "", x.kosten != null ? `${euro(x.kosten)} fürs Netz` : ""].filter(Boolean).join(", "), FARBEN[x.bild] ?? NETZ))}
    ${w.liste.length ? reihe(glas("haus", GRAU, 38), "Rest des Hauses", w.rest, "alles ohne eigene Messung", GRAU) : nothing}${ohne && w.liste.length ? html`<p class="mm">Eingetragene Summen zählen hier nicht mit.</p>` : nothing}
    ${admin ? html`<button class="b voll" style="margin-top:12px" @click=${weg("energie/verbraucher")}>Verbraucher bearbeiten</button>` : nothing}</section>`;
}
export const geradeAn = (l: any) => l.an.length ? html`<section class="k"><h2>Gerade an</h2>${l.an.slice(0, 5).map((x: any) => html`<div class="z">${symbol(x.bild, 36)}<b class="w1">${x.name}</b><b>${kw(x.watt)}</b></div>`)}</section>` : nothing;

/** Was dem Server gerade auffällt. Steht auch da, wenn kein Handy es wissen will. */
const AUFFALL: Record<string, [Symbol, string]> = { anlage: ["sonne", ORANGE], uebrig: ["blitz", AKKU], mehr: ["haus", ORANGE], quellen: ["link", ORANGE] };
export const auffaellig = (l: any) => l.auffaellig?.length ? html`<section class="k auffall" role="status">${l.auffaellig.map((x: any) => html`<div class="z">${glas(AUFFALL[x.art][0], AUFFALL[x.art][1], 40)}<div class="w1"><b>${x.titel}</b><span class="mm">${x.text}</span></div></div>`)}</section>` : nothing;

// ---------------------------------------------------------------- Karten
const heuteReihe = (l: any) => { const h = l.heute, feld = (t: string, v: string) => html`<div><b>${v}</b><span class="mm">${t}</span></div>`; return html`<div class="heutewerte">${l.hat_solar ? feld("erzeugt", kwh(h.erz)) : nothing}${feld("verbraucht", kwh(h.last))}${l.hat_solar ? feld("selbst versorgt", `${h.selbst} %`) : feld("vom Netz", kwh(h.bezug))}${h.kosten != null ? feld("fürs Netz", euro(h.kosten)) : nothing}</div>`; };
export const energieKarte = (e: any) => e?.bereit ? html`${auffaellig(e.lage)}<a class="blank" href="/energie" @click=${weg("energie")}>${fluss(e.lage, "Energie", heuteReihe(e.lage))}</a>` : nothing;
export function wandEnergie(e: any) {
  if (!e?.bereit) return nothing;
  const l = e.lage, j = l.jetzt, feld = (i: Symbol, f: string, w: number | null, t: string) => html`<div>${glas(i, f, 40)}<b>${w != null ? kw(w) : "–"}</b><span class="mm">${t}</span></div>`;
  return html`<a class="k wandenergie" href="/energie" @click=${weg("energie")}><p class="satz">${l.auffaellig?.find((x: any) => x.art !== "uebrig")?.text ?? l.satz}</p><div class="vier">${l.hat_solar ? feld("sonne", j.erz ? SONNE : GRAU, j.erz, "Sonne") : nothing}${l.hat_speicher ? feld("akku", AKKU, j.akku, l.ladung != null ? `${j.akku < -30 ? "lädt, " : j.akku > 30 ? "gibt, " : ""}${l.ladung} %` : "Speicher") : nothing}${feld("haus", TUERKIS, j.last, "Haus")}${feld("link", (j.netz ?? 0) < 0 ? EIN : NETZ, j.netz, (j.netz ?? 0) < -30 ? "ins Netz" : "vom Netz")}</div>${heuteReihe(l)}</a>`;
}

// ---------------------------------------------------------------- Verbraucher wählen
class VerbraucherSeite extends Seite {
  static properties = { ...Seite.properties, q: { state: true }, offen: { state: true }, mehr: { state: true } };
  declare q: string; declare offen: number; declare mehr: boolean;
  hoert = ["verbindungen"];
  constructor() { super(); this.q = ""; this.offen = 0; this.mehr = false; }
  private uhr = 0; private mal = 0;
  disconnectedCallback() { super.disconnectedCallback(); clearTimeout(this.uhr); }
  /** Ein frisch gewähltes Gerät meldet seinen ersten Wert erst nach ein paar Sekunden. */
  async hole() { const d = await ruf("energie/verbraucher"); clearTimeout(this.uhr); if (d.verbraucher.some((x: any) => x.stand === "still") && this.mal++ < 6) this.uhr = window.setTimeout(() => this.lade(), 2000); return d; }
  private dazu = (x: any) => this.tue(async () => { await ruf("energie/verbraucher", { fremd: x.fremd }); this.mal = 0; await this.lade(); }, `${x.name} zählt jetzt mit`);
  private async speichere(e: Event, x: any) {
    e.preventDefault();
    const f = new FormData(e.target as HTMLFormElement);
    if (await this.tue(async () => { await ruf("energie/verbraucher/" + x.id, { name: f.get("name"), leistung: f.get("leistung"), energie: f.get("energie") }, "PUT"); await this.lade(); }, "Gespeichert")) this.offen = 0;
  }
  private async weg(x: any) { if (await frage(`${x.name} entfernen?`, "Auch seine gezählten Werte verschwinden. Der Verbrauch des Hauses bleibt, wie er ist.", "Entfernen", { rot: true })) this.tue(async () => { await ruf("energie/verbraucher/" + x.id, undefined, "DELETE"); this.offen = 0; await this.lade(); }, "Entfernt"); }
  inhalt() {
    const d = this.d, q = this.q.trim().toLowerCase(), alle = d.vorschlaege.filter((x: any) => !q || `${x.name} ${x.raum} ${x.text}`.toLowerCase().includes(q)), l = q || this.mehr ? alle : alle.slice(0, 8);
    const wahl = (n: string, t: string, x: any) => html`<label class="feld">${t}<select name=${n}><option value="">keiner</option>${x.wahl[n].map(([e, name]: [string, string]) => html`<option value=${e} ?selected=${x.zuordnung[n] === e}>${name}</option>`)}</select></label>`;
    return html`<div class="schmal stapel"><p class="m" style="padding:0 6px">Wähle Geräte, die viel Strom brauchen. Der Server zählt sie einzeln und schaltet nichts.</p>
      ${d.verbraucher.length ? html`<section class="k"><h2>Zählen mit</h2>${d.verbraucher.map((x: any) => html`<button class="z blankknopf" aria-expanded=${this.offen === x.id} @click=${() => { this.offen = this.offen === x.id ? 0 : x.id; }}>${symbol(x.bild)}<div class="w1"><b>${x.name}</b><span class="mm" style=${x.stand === "ok" ? "" : "color:var(--s2)"}>${x.stand === "ok" ? [x.watt != null ? `gerade ${kw(x.watt)}` : "", x.kwh != null ? `Zähler ${kwh(x.kwh)}` : ""].filter(Boolean).join(", ") : { weg: "Gerät fehlt, die Werte bleiben", getrennt: "Home Assistant ist getrennt", still: "gerade ohne Wert" }[x.stand as string]}</span></div><span class=${this.offen === x.id ? "auf" : "zu"}>${linie("vor", 18)}</span></button>
        ${this.offen === x.id ? html`<form class="innen" @submit=${(e: Event) => this.speichere(e, x)}><label class="feld">Name<input name="name" required maxlength="60" .value=${x.name}></label>${wahl("leistung", "Leistung jetzt", x)}${wahl("energie", "Zählerstand", x)}<p class="mm">Mit Zählerstand gehen auch bei einer Pause des Servers keine Werte verloren.</p><div class="r um" style="margin-top:12px"><button class="b h" ?disabled=${this.tut}>Speichern</button><button type="button" class="b rot" ?disabled=${this.tut} @click=${() => this.weg(x)}>Entfernen</button></div></form>` : nothing}`)}</section>` : nothing}
      <section class="k"><h2>Aus Home Assistant</h2>${!d.ha ? html`<p class="m">Verbinde zuerst Home Assistant.</p><button class="b h voll" style="margin-top:12px" @click=${weg("verbindungen/ha")}>Home Assistant verbinden</button>` : d.ha.art !== "ok" ? html`<p class="m">${d.ha.text || "Home Assistant wird gerade verbunden."}</p>` : html`
        ${d.vorschlaege.length > 8 ? html`<input type="search" placeholder="Suchen" aria-label="Verbraucher suchen" style="width:100%;margin-bottom:6px" .value=${this.q} @input=${(e: any) => { this.q = e.target.value; }}>` : nothing}
        ${l.map((x: any) => html`<div class="z">${symbol(x.bild)}<div class="w1"><b>${x.name}</b><span class="mm">${[x.kurz, x.raum || x.text].filter(Boolean).join(", ")}</span></div><button class="b" ?disabled=${this.tut} aria-label="${x.name} dazunehmen" @click=${() => this.dazu(x)}>Dazu</button></div>`)}
        ${!l.length ? html`<p class="m">${q ? "Nichts gefunden." : d.verbraucher.length ? "Kein weiteres Gerät misst Strom." : "Kein Gerät misst Strom. Es braucht einen Sensor in Watt oder kWh, zum Beispiel eine Steckdose mit Messung."}</p>` : nothing}
        ${!q && !this.mehr && alle.length > 8 ? html`<button class="b voll" style="margin-top:8px" @click=${() => { this.mehr = true; }}>Alle ${alle.length} zeigen</button>` : nothing}`}</section></div>`;
  }
}

// ---------------------------------------------------------------- Alte Werte
const ROLLE: Record<string, [Symbol, string, string]> = { bezug: ["runter", NETZ, "Muss sein."], einspeisung: ["hoch", EIN, ""], solar: ["sonne", SONNE, "Dach und Balkon, auch mehrere."], aus: ["akku", AKKU, "Was der Speicher abgegeben hat."], ein: ["akku", AKKU, "Was er geladen hat."] };
class AlteWerte extends Seite {
  static properties = { ...Seite.properties, quellen: { state: true }, wahl: { state: true }, preis: { state: true }, fehler: { state: true }, jahr: { state: true } };
  declare quellen: any; declare wahl: Record<string, string[]>; declare preis: string; declare fehler: string; declare jahr: number;
  private uhr = 0;
  hoert = ["verbindungen"];
  constructor() { super(); this.quellen = null; this.wahl = {}; this.preis = ""; this.fehler = ""; this.jahr = 0; }
  disconnectedCallback() { super.disconnectedCallback(); clearTimeout(this.uhr); }
  async hole() {
    const d = await ruf("energie/alt");
    clearTimeout(this.uhr);
    if (["liest", "schreibt"].includes(d.lauf.art)) this.uhr = window.setTimeout(() => this.lade(), 700);
    else if (!this.quellen && !this.fehler) try { const q = await ruf("energie/alt/quellen"); this.quellen = q; this.wahl = q.wahl; this.preis = q.preis; } catch (e) { this.fehler = (e as Error).message; }
    return d;
  }
  private setze(n: string, f: (l: string[]) => string[]) { this.wahl = { ...this.wahl, [n]: f(this.wahl[n]) }; }
  private los = (was: string, d: object) => this.tue(async () => { await ruf("energie/alt/" + was, d); await this.lade(); scrollTo(0, 0); });
  inhalt() {
    const l = this.d.lauf, da = this.d.da;
    if (l.art === "liest" || l.art === "schreibt") return html`<section class="k schmal" role="status"><h2>${l.art === "liest" ? "Der Server liest" : "Werte werden übernommen"}</h2><p class="m">${l.text} …</p><div class="spur gross"><i style="width:${Math.max(3, l.anteil * 100)}%;background:${TUERKIS}"></i></div><p class="mm">Du kannst die Seite verlassen. Der Server macht weiter.</p></section>`;
    if (l.art === "gerechnet") return this.vorschau(l);
    return html`<div class="schmal stapel">
      ${l.art === "fehler" ? html`<p class="fehler" role="alert">${l.text}</p>` : nothing}
      ${da ? html`<section class="k"><div class="r">${glas("ok", AKKU, 46)}<div class="w1"><b>Übernommen</b><span class="mm">${tagText(da.von)} bis ${tagText(da.bis)}</span></div></div><div class="r um" style="margin-top:12px"><button class="b h" @click=${weg("energie")}>Ansehen</button><button class="b rot" ?disabled=${this.tut} @click=${async () => { if (await frage("Übernommene Werte entfernen?", "Was der Server selbst gezählt hat, bleibt. In Home Assistant ändert sich nichts.", "Entfernen", { rot: true })) this.tue(async () => { await ruf("energie/alt", undefined, "DELETE"); await this.lade(); }, "Entfernt"); }}>Wieder entfernen</button></div></section>` : nothing}
      ${this.sensoren(!!da)}${this.jahre()}</div>`;
  }
  private sensoren(nochmal: boolean) {
    const q = this.quellen;
    if (!q) return html`<section class="k"><h2>Aus Home Assistant</h2><p class="m">${this.fehler || "Sensoren werden gesucht …"}</p>${this.fehler ? html`<button class="b voll" style="margin-top:12px" @click=${() => { this.fehler = ""; this.lade(); }}>Noch einmal</button>` : nothing}</section>`;
    const name = (i: string) => q.sensoren.find((x: any) => x.id === i)?.name ?? i, benutzt = Object.values(this.wahl).flat();
    return html`<section class="k"><h2>${nochmal ? "Noch einmal übernehmen" : "Aus Home Assistant"}</h2><p class="m">Home Assistant merkt sich Stundenwerte über Jahre. ${q.dashboard ? "Die Sensoren stammen aus deinem Energie-Dashboard." : "Prüfe, ob die Sensoren stimmen."} Zuerst siehst du nur das Ergebnis.</p>
      ${Object.entries(q.rollen as Record<string, string>).map(([n, titel]) => html`<div class="z oben">${glas(ROLLE[n][0], ROLLE[n][1], 38)}<div class="w1"><b>${titel}</b>${this.wahl[n].map((i) => html`<div class="r sp gewaehlt"><span title=${i}>${name(i)}</span><button class="b rund" aria-label="${name(i)} herausnehmen" @click=${() => this.setze(n, (x) => x.filter((y) => y !== i))}>${linie("kreuz", 16)}</button></div>`)}
        <select aria-label="Sensor für ${titel}" @change=${(e: any) => { const v = e.target.value; e.target.value = ""; if (v) this.setze(n, (x) => [...x, v]); }}><option value="">${this.wahl[n].length ? "Weiteren Sensor dazunehmen" : "Sensor wählen"}</option>${q.sensoren.filter((x: any) => !benutzt.includes(x.id)).map((x: any) => html`<option value=${x.id}>${x.name}</option>`)}</select>${ROLLE[n][2] ? html`<span class="mm">${ROLLE[n][2]}</span>` : nothing}</div></div>`)}
      <div class="z oben">${glas("euro", "#e879f9", 38)}<div class="w1"><b>Strompreis</b><select aria-label="Sensor für den Strompreis" @change=${(e: any) => { this.preis = e.target.value; }}><option value="">keiner, fester Preis gilt</option>${q.preise.map((x: any) => html`<option value=${x.id} ?selected=${x.id === this.preis}>${x.name}</option>`)}</select></div></div>
      ${q.verbraucher.length ? html`<div class="z oben">${symbol("stecker", 38)}<div class="w1"><b>Verbraucher</b><span class="mm">${q.verbraucher.map((x: any) => x.name + (x.da ? "" : " (ohne Statistik)")).join(", ")}</span></div></div>` : html`<p class="mm" style="margin-top:8px">Sollen auch alte Werte deiner Verbraucher dabei sein, dann wähle sie zuerst unter „Verbraucher“.</p>`}
      <button class="b h voll" style="margin-top:14px" ?disabled=${this.tut || !this.wahl.bezug?.length} @click=${() => this.los("pruefen", { wahl: this.wahl, preis: this.preis })}>Ausrechnen und ansehen</button></section>`;
  }
  private vorschau(l: any) {
    return html`<div class="schmal stapel"><section class="k"><h2>Das käme dazu</h2><p class="satz" style="margin:0 0 8px">${tagText(l.von)} bis ${tagText(l.bis)}</p>
        <table class="jahre"><thead><tr><th>Jahr</th><th>erzeugt</th><th>verbraucht</th><th>vom Netz</th><th>ins Netz</th></tr></thead><tbody>${l.jahre.map((j: any) => html`<tr><th>${j.jahr}</th>${[j.erz, j.last, j.bezug, j.ein].map((v) => html`<td>${z(v, 0)}</td>`)}</tr>`)}</tbody></table><p class="mm">Alles in kWh. Vergleiche die Zahlen mit deiner Abrechnung oder dem Energie-Dashboard.</p>
        ${l.verbraucher.map((x: any) => html`<div class="r sp zeile"><span>${x.name}</span><b>${kwh(x.kwh)}</b></div>`)}${l.preise ? html`<p class="mm" style="margin-top:8px">Strompreise sind dabei.</p>` : nothing}</section>
      ${l.hinweise.length ? html`<section class="k"><h2>Gut zu wissen</h2>${l.hinweise.map((h: string) => html`<div class="z">${glas("uhr", ORANGE, 34)}<p class="w1">${h}</p></div>`)}</section>` : nothing}
      <div class="r um"><button class="b h" ?disabled=${this.tut} @click=${() => this.los("uebernehmen", {})}>Übernehmen</button><button class="b" ?disabled=${this.tut} @click=${() => { this.d = { ...this.d, lauf: { art: "" } }; if (!this.quellen) this.lade(); }}>Sensoren ändern</button></div><p class="mm">Was der Server selbst gezählt hat, bleibt unverändert.</p></div>`;
  }
  private jahre() {
    const l = this.d.jahre as any[], erste = new Date((this.d.da?.von ?? this.d.grenze) * 1000), bis = erste.getFullYear(), ganz = erste.getMonth() === 0 && erste.getDate() === 1, frei = Array.from({ length: 15 }, (_, i) => bis - i).filter((j) => !(ganz && j === bis) && !l.some((x) => x.jahr === j));
    const teil = (j: number) => j === bis ? `nur die Zeit vor dem ${tagText(erste.getTime() / 1000)}` : "ganzes Jahr", x = l.find((y) => y.jahr === this.jahr), feld = (n: string, t: string) => html`<label class="feld">${t}<span class="mit-einheit"><input name=${n} inputmode="decimal" maxlength="9" autocomplete="off" .value=${x ? String(x[n]).replace(".", ",") : ""}><span>kWh</span></span></label>`;
    return html`<section class="k"><h2>Jahre davor</h2><p class="m">Trage ein, was auf deinen Abrechnungen steht. Diese Jahre erscheinen als Summe unter „Jahr“ und „Alle“.</p>
      ${l.map((j) => html`<button class="z blankknopf" @click=${() => { this.jahr = this.jahr === j.jahr ? 0 : j.jahr; }}>${glas("liste", NETZ, 38)}<div class="w1"><b>${j.jahr}</b><span class="mm">${kwh(j.erz)} erzeugt, ${kwh(j.bezug)} vom Netz, ${kwh(j.ein)} ins Netz</span></div></button>`)}
      ${this.jahr ? html`<form class="innen" @submit=${(e: Event) => this.speichere(e)}><b>${this.jahr}, ${teil(this.jahr)}</b>${feld("erz", "Erzeugt")}${feld("bezug", "Vom Netz")}${feld("ein", "Ins Netz")}<div class="r um" style="margin-top:12px"><button class="b h" ?disabled=${this.tut}>Speichern</button>${x ? html`<button type="button" class="b rot" @click=${() => this.jahrWeg()}>Entfernen</button>` : html`<button type="button" class="b" @click=${() => { this.jahr = 0; }}>Abbrechen</button>`}</div></form>`
        : frei.length ? html`<select style="margin-top:10px;width:100%" aria-label="Jahr eintragen" @change=${(e: any) => { this.jahr = +e.target.value; e.target.value = ""; }}><option value="">Jahr eintragen</option>${frei.map((j) => html`<option value=${j}>${j}${j === bis ? ", der Anfang" : ""}</option>`)}</select>` : nothing}</section>`;
  }
  private jahrWeg() { this.tue(async () => { await ruf("energie/jahre", { jahr: this.jahr }, "PUT"); this.jahr = 0; await this.lade(); }, "Entfernt"); }
  private speichere(e: Event) {
    e.preventDefault();
    const f = new FormData(e.target as HTMLFormElement), d: Record<string, number> = { jahr: this.jahr };
    for (const n of ["erz", "bezug", "ein"]) { const t = String(f.get(n)).trim().replace(/\.(?=\d{3}(\D|$))/g, "").replace(",", "."); if (t && !/^\d{1,7}(\.\d{1,3})?$/.test(t)) return sag("Bitte nur Zahlen eingeben, zum Beispiel 6250."); d[n] = t ? +t : 0; }
    this.tue(async () => { await ruf("energie/jahre", d, "PUT"); this.jahr = 0; await this.lade(); }, "Gespeichert");
  }
}
customElements.define("sw-verbraucher", VerbraucherSeite); customElements.define("sw-alt", AlteWerte);
