// Modul Wetter: das Wetter jetzt, amtliche Meldungen und die Plätze des Moduls.
import { LitElement } from "lit";
import { Seite, html, nothing, glas, linie, chip, weg, geh, ruf, sag } from "./basis.js";
import { wann } from "./kern.js";
import { stand, zuHa } from "./verbindungen.js";
import { siebenTage, uhr, wbild, zweiStunden } from "./diagramm.js";
import "./radar.js";
import type { Symbol } from "./symbole.js";
const GRUEN = "#34d399", BLAU = "#38bdf8", GELB = "#fbbf24", ORANGE = "#fb923c", ROT = "#f87171", GRAU = "#94a3b8";
export const STUFE: [string, string][] = [["", GRAU], ["Hinweis", GELB], ["Warnung", ORANGE], ["Unwetter", ROT], ["Extremes Unwetter", "#c026d3"]];
export const GBILD: Record<string, Symbol> = { sturm: "wind", gewitter: "gewitter", regen: "regen", glaette: "schnee", hitze: "sonne" };
const z = (v: number, n = 0) => v.toLocaleString("de", { maximumFractionDigits: n, minimumFractionDigits: n }).replace("-", "−");
const RICHTUNG = ["Nord", "Nordost", "Ost", "Südost", "Süd", "Südwest", "West", "Nordwest"];

/** Das Haus passend zum Wetter, bei Tag oder Nacht, mit oder ohne Solarmodule. Regen, Schnee und Laub liegen als eigene Ebene darüber. */
export function hausBild(l: any, solar = true) {
  const b = l?.bereit ? l.bild : "sonne", boe = l?.werte?.boeen?.wert ?? 0;
  let a = ({ wolke: "wolken", regen: "regen", schnee: "schnee", nebel: "nebel", blitz: "gewitter" } as Record<string, string>)[b] ?? "";
  if ((!a || a === "wolken") && boe >= 50) a = "wind";
  const n = (t: string) => `url(/bilder/${a ? "w-" + a : "haus"}-${t}${solar ? "" : "-ohne"}.webp)`, f = { regen: "regen", gewitter: "regen schwer", schnee: "schnee", wind: "blatt" }[a];
  return html`<div class="hausbild" aria-hidden="true" style="--tag:${n("tag")};--nacht:${n("nacht")}">${f ? html`<i class="fall ${f}"></i>` : nothing}</div>`;
}
/** Großes Bild oben auf der Wetterseite. */
export function kopf(l: any) {
  const w = l.werte, t = w.temp;
  return html`<section class="k held">${hausBild(l)}<div class="heldtext"><div class="r um"><span class="c">${glas(wbild(l.bild), "", 24)}${l.text || "Wetter"}</span>${w.boeen ? html`<span class="c">Böen ${z(w.boeen.wert)} km/h</span>` : nothing}</div>
    <p class="gross">${t ? `${z(t.wert, 1)} °C` : l.laedt ? "Lädt …" : "–"}</p><p class="satz">${l.satz || l.ort}</p>${l.satz ? html`<p class="m">${l.ort}</p>` : nothing}</div></section>`;
}
export const zeitraum = (m: any) => { const j = Date.now() / 1000, u = (s: number) => new Date(s * 1000).toLocaleString("de", { weekday: "short", hour: "2-digit", minute: "2-digit" }); return m.ab > j ? `ab ${u(m.ab)}${m.bis ? ` bis ${u(m.bis)}` : ""}` : m.bis ? `bis ${u(m.bis)}` : `seit ${u(m.ab)}`; };

const STAND = (m: any, wort: string) => html`<b>${m.titel}</b><span class="mm">${wort}</span>`;
/** Was gilt. Knapp heißt: nur die nächsten 24 Stunden und nur, was dich betrifft. */
export function neuigkeiten(l: any, knapp: boolean): { alt: any[]; liste: { g?: any; m?: any }[] } {
  const g = knapp ? l.gefahren.filter((x: any) => x.laeuft || x.ab < Date.now() / 1000 + 86400) : l.gefahren;
  return { alt: l.quellen.filter((q: any) => !q.frisch), liste: [...g.map((x: any) => ({ g: x })), ...l.meldungen.filter((m: any) => !knapp || m.hier !== false).map((m: any) => ({ m }))] };
}
/** Alle Gefahren und Meldungen. Fehlt der Abruf, steht das hier und nie „keine Warnung“. */
export function meldungen(l: any, knapp = false, hoechstens = 3) {
  const { alt, liste: alle } = neuigkeiten(l, knapp), liste = knapp ? alle.slice(0, hoechstens) : alle;
  const mehr = l.gefahren.length + l.meldungen.length - liste.length;
  if (knapp && !liste.length && !alt.length) return nothing;
  return html`<section class="k"><h2>Warnungen</h2>
    ${alt.map((q: any) => html`<div class="z">${glas("uhr", q.fehler ? ORANGE : GRAU, 38)}<div class="w1"><b>${q.fehler ? `${q.name} antwortet nicht` : `${q.name} wird abgefragt`}</b><span class="mm">${q.zeit ? `Stand ${wann(q.zeit)}. Neuere Warnungen können fehlen.` : q.fehler ? "Ob eine amtliche Warnung gilt, ist gerade unbekannt." : "einen Moment"}</span></div></div>`)}
    ${liste.map(({ g: x, m }: any) => x ? html`<details class="z meldung"><summary>${glas(GBILD[x.art] ?? "achtung", STUFE[x.jetzt || x.stufe][1], 38)}<div class="w1">${STAND(x, `${STUFE[x.jetzt || x.stufe][0]}, Stufe ${x.jetzt || x.stufe}${x.spaeter ? `, ab ${uhr(x.spaeter.ab)} Uhr Stufe ${x.spaeter.stufe}: ${x.spaeter.titel}` : ""} · ${zeitraum(x)}${x.eigen ? " · eigene Warnung" : ""}`)}</div></summary>
        <div class="lang">${x.gruende.map((t: string) => html`<p>${t}</p>`)}${x.amtlich.map((a: any) => html`<p style="margin-top:8px">${x.amtlich.length > 1 ? html`<b>${a.titel}, ${zeitraum(a)}.</b> ` : nothing}${a.text}</p>${a.rat ? html`<p style="margin-top:8px"><b>Was tun?</b> ${a.rat}</p>` : nothing}`)}</div></details>`
      : html`<details class="z meldung"><summary>${glas("achtung", STUFE[m.stufe][1], 38)}<div class="w1">${STAND(m, `${["", "Hinweis", "Warnung", "Gefahr", "Extreme Gefahr"][m.stufe]} · ${m.von} · ${zeitraum(m)}${m.hier === false ? " · im Landkreis, nicht bei dir" : ""}`)}</div></summary>
        <div class="lang">${m.text || "Einzelheiten fehlen gerade."}${m.rat ? html`<p style="margin-top:8px"><b>Was tun?</b> ${m.rat}</p>` : nothing}</div></details>`)}
    ${(l.melden?.offen ?? []).map((o: any) => html`<div class="z"><span class="w1 m">${o.titel}: Er erinnert, bis jemand bestätigt.</span><button class="b h" @click=${async (e: any) => { const b = e.currentTarget; b.disabled = true; try { await ruf("melden/verstanden", { nr: o.nr }); } catch (x) { sag((x as Error).message); b.disabled = false; } }}>Verstanden</button></div>`)}
    ${!liste.length && !alt.length ? html`<div class="z">${glas("ok", GRUEN, 38)}<div class="w1"><b>Keine Warnung</b><span class="mm">${l.quellen.map((q: any) => q.name).join(" und ")}, geprüft ${wann(Math.min(...l.quellen.map((q: any) => q.zeit)))}</span></div></div>` : nothing}
    ${knapp && mehr > 0 ? html`<button class="b voll" style="margin-top:8px" @click=${weg("wetter")}>${mehr} weitere</button>` : nothing}</section>`;
}

const WERTE: [string, string, Symbol, string, (v: any) => string][] = [["temp", "Temperatur", "thermo", ORANGE, (v) => `${z(v, 1)} °C`], ["wind", "Wind", "wind", BLAU, (v) => `${z(v)} km/h`], ["boeen", "Böen", "wind", "#60a5fa", (v) => `${z(v)} km/h`], ["richtung", "Wind aus", "kompass" as Symbol, BLAU, (v) => RICHTUNG[Math.round(v / 45) % 8]],
  ["feuchte", "Luftfeuchte", "tropfen", "#2dd4bf", (v) => `${z(v)} %`], ["nass", "Regen vor Ort", "regen", BLAU, (v) => v ? "ja" : "nein"], ["regenrate", "Regen jetzt", "regen", BLAU, (v) => `${z(v, 1)} mm/h`], ["regensumme", "Regen heute", "tropfen", BLAU, (v) => `${z(v, 1)} mm`], ["regen", "Regen letzte Stunde", "regen", BLAU, (v) => `${z(v, 1)} mm`], ["druck", "Luftdruck", "gauge" as Symbol, "#a78bfa", (v) => `${z(v)} hPa`]];

class Wetter extends Seite {
  hoert = ["verbindungen", "werte", "melden"];
  async hole() { return ruf("module/wetter"); }
  inhalt() {
    const [was, p] = this.teil.split("/"), d = this.d;
    if (was === "platz") return html`<sw-platz .platz=${d.plaetze.find((x: any) => x.id === p)} .fertig=${() => geh("wetter/plaetze")}></sw-platz>`;
    if (was === "alle") return html`<sw-auswahl .fuer=${p}></sw-auswahl>`;
    if (was === "plaetze") return this.plaetze();
    if (was === "warnungen") return html`<sw-warnungen .lage=${d.lage}></sw-warnungen>`;
    if (!this.admin && !d.lage.bereit) return html`<section class="k schmal"><h3>Noch nicht eingerichtet</h3><p class="m">Ein Admin muss zuerst den Ort wählen.</p></section>`;
    if (!d.lage.bereit || (!d.gefuehrt && this.admin)) return html`<sw-fuehrung modul="wetter" .plaetze=${d.plaetze} .fertig=${() => this.lade()}></sw-fuehrung>`;
    const l = d.lage;
    return html`<div class="g2 breit"><div class="stapel">${kopf(l)}${meldungen(l)}${zweiStunden(l.regen)}<sw-radar></sw-radar></div><div class="stapel">
      ${l.stunden.length ? html`<section class="k"><h2>Nächste 48 Stunden</h2><sw-stunden .stunden=${l.stunden} .grenze=${l.grenze}></sw-stunden></section>` : nothing}${siebenTage(l.tage)}
      <section class="k"><h2>Jetzt</h2>${l.seltsam.length ? html`<p class="fehler">${l.seltsam.join(" und ")} von deinem Gerät passt nicht zur Umgebung und zählt gerade nicht.</p>` : nothing}${WERTE.filter(([w]) => l.werte[w] && !(w === "regen" && (l.werte.regenrate || l.werte.regensumme))).map(([w, t, i, f, s]) => { const x = l.werte[w]; return html`<div class="z">${glas(i, f, 34)}<div class="w1"><b>${t}</b><span class="mm">${x.von}${x.art === "messung" ? `, ${uhr(x.zeit)} Uhr` : ""}</span></div><b class="wert">${s(x.wert)}</b></div>`; })}</section>
      ${this.admin ? html`<div class="r um"><button class="b w1" @click=${weg("wetter/warnungen")}>${linie("schild")}Eigene Warnungen</button><button class="b w1" @click=${weg("melden")}>${linie("ton")}Meldungen</button><button class="b w1" @click=${weg("wetter/plaetze")}>${linie("zahn")}Quellen</button></div>` : nothing}
      <p class="mm mitte">Quelle: Deutscher Wetterdienst${l.quellen.length > 1 ? " und BBK (NINA)" : ""}${l.station ? `. Messwerte von ${l.station.name}, ${z(l.station.km)} km entfernt` : ""}</p></div></div>`;
  }
  private plaetze() {
    return html`<div class="schmal stapel">${this.d.plaetze.map((p: any) => platzKarte("wetter", p))}
      <a class="k karte" href="/melden" @click=${weg("melden")}>${glas("ton", GELB, 46)}<div class="w1"><span class="mm">Wohin er meldet</span><b>Handys und Wandtablet</b></div></a></div>`;
  }
}
const BILD: Record<string, Symbol> = { vorhersage: "sonnewolke", schutz: "schild", station: "wind", regen: "tropfen", zaehler: "netz", solar: "dach", speicher: "akku", reserve: "uhr", preis: "euro", antrieb: "markise" as Symbol, antrieb2: "markise" as Symbol, antrieb3: "markise" as Symbol, wind: "wind" };
const PFARBE: Record<string, string> = { solar: GELB, speicher: GRUEN, reserve: "#a78bfa", preis: "#e879f9" };
export const platzKarte = (modul: string, p: any) => { const x = p.inhalt, z = `${modul}/platz/${p.id}`; return html`<a class="k karte ${x ? "" : "frei"}" href="/${z}" @click=${weg(z)}>${glas(BILD[p.id], x ? PFARBE[p.id] ?? BLAU : GRAU, 46)}
        <div class="w1"><span class="mm">${p.titel}${p.geerbt ? ", aus dem Modul Wetter" : p.pflicht ? "" : ", freiwillig"}</span><b>${x ? x.name : "frei"}</b></div>${x ? platzStand(x) : linie("plus", 24)}</a>`; };

/** Beim ersten Mal: ein Platz nach dem anderen. Die Stelle bleibt beim Umweg über Home Assistant erhalten. */
const merk: Record<string, number> = {};
class Fuehrung extends LitElement {
  static properties = { modul: {}, plaetze: { attribute: false }, fertig: { attribute: false }, stelle: { state: true } };
  declare modul: string; declare plaetze: any[]; declare fertig: () => void; declare stelle: number;
  constructor() { super(); this.stelle = -1; }
  createRenderRoot() { return this; }
  render() {
    const p = this.plaetze;
    // Die Stelle steht fest, bis jemand weitergeht. Sonst springt die Führung, sobald ein Platz im Hintergrund belegt wird.
    const i = merk[this.modul] ??= Math.max(0, p.findIndex((x: any) => !x.inhalt)), platz = p[i];
    const weiter = async () => { if (i + 1 < p.length) { this.stelle = merk[this.modul] = i + 1; scrollTo(0, 0); } else { try { await ruf(`module/${this.modul}/gefuehrt`, {}); delete merk[this.modul]; this.fertig(); } catch (e) { sag((e as Error).message); } } };
    return html`<div class="schmal stapel"><sw-platz .modul=${this.modul} .platz=${platz} .gross=${true} .fertig=${weiter}></sw-platz>
      <div class="r sp um">${platz.pflicht && !platz.inhalt ? html`<span class="mm">Das braucht das Modul, um zu arbeiten.</span>` : html`<button class="b" @click=${weiter}>${platz.inhalt ? "Weiter" : "Überspringen"}</button>`}
        <div class="pkt" style="margin:0" role="img" aria-label="Platz ${i + 1} von ${p.length}">${p.map((_: any, n: number) => html`<i class=${n === i ? "an" : ""}></i>`)}</div></div></div>`;
  }
}
customElements.define("sw-fuehrung", Fuehrung);
const platzStand = (x: any) => x.art === "dienst" ? stand(x.stand) : x.stand === "ok" ? chip(x.haupt || "verbunden") : chip({ fehlt: "gibt es nicht mehr", getrennt: "getrennt", leer: "Sensor fehlt" }[x.stand as string] ?? "kein Wert", "var(--s2)");

// ---------------------------------------------------------------- Eigene Warnungen und Rückblick
class Warnungen extends Seite {
  static properties = { ...Seite.properties, lage: { attribute: false } };
  declare lage: any;
  hoert = ["einstellungen"];
  async hole() { return ruf("wetter/rueckblick"); }
  private setze = (d: object) => this.tue(async () => { await ruf("einstellungen", d, "PUT"); await this.lade(); }, "Gespeichert");
  inhalt() {
    const d = this.d, w = this.lage?.werte ?? {}, t = d.tage, jetzt: Record<string, string> = { sturm: w.boeen ? `Böen jetzt ${z(w.boeen.wert)} km/h` : "", regen: w.regenrate ? `Jetzt ${z(w.regenrate.wert, 1)} mm je Stunde` : "", glaette: w.temp ? `Jetzt ${z(w.temp.wert, 1)} °C` : "", hitze: w.temp ? `Jetzt ${z(w.temp.wert, 1)} °C` : "" };
    const schritt: Record<string, number> = { sturm: 5, regen: 1, glaette: 1, hitze: 1 }, wort: Record<string, string> = { sturm: "Böen ab", regen: "In einer Stunde ab", glaette: "Temperatur ab", hitze: "Temperatur ab" };
    const hoch = (a: string, f: (...v: number[]) => number) => { const v = t.map((x: any) => x[a]).filter((x: any) => x != null); return v.length ? f(...v) : null; }, b = hoch("boeen", Math.max), k = hoch("tmin", Math.min), h = hoch("tmax", Math.max);
    return html`<div class="g2"><div class="stapel"><p class="m" style="padding:0 6px">Der Server warnt zusätzlich mit deinen Messwerten, der Vorhersage und dem Radar. Warnungen des DWD zeigt er immer.</p>
      ${Object.entries(d.arten).map(([a, [titel, , min, max, ein]]: any) => { const an = d.grenzen[`w_${a}_an`], g = d.grenzen["w_" + a], n = d.treffer[a], alle = []; for (let v = min; v <= max; v += schritt[a] ?? 1) alle.push(v); if (g !== undefined && !alle.includes(g)) alle.push(g);
        return html`<section class="k warnart"><label class="r"><span aria-hidden="true">${glas(GBILD[a], an ? BLAU : GRAU, 42)}</span><b class="w1">${titel}</b><input type="checkbox" role="switch" .checked=${an} ?disabled=${this.tut} @change=${(e: any) => this.setze({ [`w_${a}_an`]: e.target.checked })}></label>
          ${an && a === "gewitter" ? html`<p class="m">Sobald die Vorhersage für die nächsten 48 Stunden Gewitter zeigt.</p>` : nothing}
          ${an && g !== undefined ? html`<label class="r um"><span>${wort[a]}</span><select ?disabled=${this.tut} @change=${(e: any) => this.setze({ ["w_" + a]: +e.target.value })}>${alle.sort((x, y) => x - y).map((v) => html`<option value=${v} ?selected=${v === g}>${z(v)} ${ein}</option>`)}</select>${a === "glaette" ? html`<span>und kälter</span>` : nothing}</label>
            <p class="mm">${[jetzt[a], t.length ? `In ${t.length === 1 ? "einem Tag" : `den letzten ${t.length} Tagen`} ${n ? `${n}-mal` : "nie"} erreicht` : ""].filter(Boolean).join(". ")}.${a === "glaette" ? " Bei Nässe warnt er schon ab 1 °C vor Glätte." : ""}</p>` : nothing}</section>`; })}</div>
      <div class="stapel"><section class="k"><h2>Rückblick</h2>${t.length ? html`<p>${[b != null ? `Stärkste Böe ${z(b)} km/h` : "", k != null ? `${z(k, 1)} bis ${z(h!, 1)} °C` : ""].filter(Boolean).join(", ")}</p><div class="streifen">${t.map((x: any) => html`<i title="${new Date(x.tag + "T12:00").toLocaleDateString("de")}: ${x.stufe ? "Stufe " + x.stufe : "ruhig"}" style="background:${x.stufe ? STUFE[x.stufe][1] : "var(--li)"}"></i>`)}</div><p class="mm">Je Tag ein Feld, höchstens 30. Farbig heißt: Es galt eine Warnung.</p>` : html`<p class="m">Noch leer. Der Server schreibt ab jetzt jeden Tag mit.</p>`}</section>
      <section class="k"><h2>Die Stufen</h2>${[1, 2, 3, 4].map((n) => html`<div class="z"><i class="stufenfarbe" style="background:${STUFE[n][1]}"></i><b class="w1">${n} · ${STUFE[n][0]}</b><span class="mm">Böen ab ${["", 50, 65, 105, 140][n]} km/h</span></div>`)}</section></div></div>`;
  }
}

// ---------------------------------------------------------------- Einen Platz füllen
class Platz extends Seite {
  static properties = { ...Seite.properties, modul: {}, platz: { attribute: false }, fertig: { attribute: false }, gross: { attribute: false } };
  declare modul: string; declare platz: any; declare fertig: () => void; declare gross: boolean;
  constructor() { super(); this.modul = "wetter"; }
  hoert = ["verbindungen"];
  async hole(): Promise<any> {
    const i = this.platz.id, v = await ruf("verbindungen"), r = { ...(await ruf(this.wo + i)), ort: v.ort, verbunden: v.verbindungen.map((x: any) => x.art), preis: i === "preis" ? (await ruf("module/energie")).lage.preis : null };
    return i === this.platz.id ? r : this.hole();       // inzwischen ist ein anderer Platz dran
  }
  private get wo() { return `module/${this.modul}/plaetze/`; }
  willUpdate(c: Map<PropertyKey, unknown>) { const alt = c.get("platz") as any; if (alt && alt.id !== this.platz.id) { this.d = null; this.lade(); } }
  private setze = (d: object, text: string) => this.tue(async () => { const r = await ruf(this.wo + this.platz.id, d, "PUT"); if (r.geraet) await this.lade(); }, text).then((ok) => ok && this.fertig());
  private dienst = (art: string, ort = "", id = this.platz.id) => this.tue(async () => { await ruf("verbindungen/" + art, { ort }); await ruf(this.wo + id, { dienst: art }, "PUT"); }, "Verbunden").then((ok) => ok && this.fertig());
  inhalt() {
    const p = this.d.platz, x = p.inhalt, v = this.d.vorschlaege, admin = !this.tut;
    return html`<div class="schmal stapel"><div style="padding:0 6px">${this.gross ? html`<h3>${p.frage}</h3>` : html`<h3>${p.titel}</h3>`}<p class="m">${TEXT[p.id]}</p></div>
      ${x && x.art !== "fest" ? html`<section class="k"><h2>Hier ist gerade</h2><div class="z erst">${glas((x.bild ?? BILD[p.id]) as Symbol, BLAU, 40)}<div class="w1"><b>${x.name}</b></div>${platzStand(x)}</div>
        <div class="r um" style="margin-top:8px">${x.art === "geraet" ? html`<button class="b" @click=${weg("geraet/" + x.id)}>Sensoren ansehen</button>` : html`<button class="b" @click=${weg(["fronius", "tibber"].includes(x.dienst) ? "verbindungen" : "verbindungen/ort")}>${["fronius", "tibber"].includes(x.dienst) ? "Verbindung ansehen" : "Ort ändern"}</button>`}
        ${p.geerbt ? html`<p class="mm">Kommt aus dem Modul Wetter. Wählst du hier etwas anderes, gilt es nur für die Markise.</p>` : p.pflicht ? nothing : html`<button class="b rot" ?disabled=${!admin} @click=${() => this.tue(() => ruf(this.wo + p.id, {}, "PUT").then(() => this.lade()), "Der Platz ist frei")}>Platz leeren</button>`}</div></section>` : nothing}
      ${p.id === "preis" ? x?.art === "dienst" && x.stand.art !== "gestoert" ? nothing : this.d.verbunden.includes("tibber") && x?.art !== "dienst" ? html`<section class="k"><div class="z erst">${glas("euro", "#e879f9", 42)}<div class="w1"><b>Tibber</b><span class="mm">ist schon verbunden</span></div><button class="b h" ?disabled=${!admin} @click=${() => this.setze({ dienst: "tibber" }, "Tibber liefert jetzt den Preis")}>Nehmen</button></div></section>`
          : html`<sw-tibber .neu=${x?.art === "dienst"} .fertig=${async () => { if (x?.art === "geraet") await ruf(this.wo + p.id, { dienst: "tibber" }, "PUT"); sag("Tibber ist verbunden"); await this.lade(); }}></sw-tibber>`
        : p.dienste[0] === "fronius" ? x ? nothing : this.d.verbunden.includes("fronius") ? html`<section class="k"><div class="z erst">${glas("sonne", GELB, 42)}<div class="w1"><b>Fronius</b><span class="mm">ist schon verbunden</span></div><button class="b h" ?disabled=${!admin} @click=${() => this.setze({ dienst: "fronius" }, "Fronius ist auf dem Platz")}>Nehmen</button></div></section>`
          : html`<sw-fronius .fertig=${(z: boolean) => { if (p.id === "zaehler" && !z) { sag("Verbunden, aber ohne Smart Meter. Wähle hier einen anderen Zähler."); this.lade(); } else { sag("Verbunden"); this.fertig(); } }}></sw-fronius>` : p.dienste.length && !x ? (p.id === "vorhersage" && !this.d.ort ? html`<section class="k"><h2>Wo wohnst du?</h2><sw-ort .gewaehlt=${(o: any) => this.dienst("dwd", o.id)}></sw-ort></section>`
        : html`<section class="k"><div class="z erst">${glas(BILD[p.id], BLAU, 42)}<div class="w1"><b>${p.id === "schutz" ? "NINA" : "DWD"}</b><span class="mm">für ${this.d.ort?.name ?? "deinen Ort"}</span></div>${this.d.ort ? html`<button class="b h" ?disabled=${!admin} @click=${() => this.dienst(p.dienste[0])}>Verbinden</button>` : nothing}</div>${this.d.ort ? nothing : html`<sw-ort .gewaehlt=${(o: any) => this.dienst(p.dienste[0], o.id)}></sw-ort>`}</section>`) : nothing}
      ${!p.geraete ? nothing : !this.d.ha ? html`<section class="k"><div class="r">${glas("haus", "#2dd4bf", 46)}<div class="w1"><b>Aus Home Assistant</b><span class="mm">Einmal verbinden, dann alle Geräte nutzen</span></div></div><button class="b h voll" style="margin-top:12px" @click=${() => zuHa(this.gross ? this.modul : `${this.modul}/platz/${p.id}`)}>Home Assistant verbinden</button></section>`
        : html`<section class="k"><h2>Aus Home Assistant, passt</h2>${this.d.ha.art === "gestoert" ? html`<p class="fehler">${this.d.ha.text}</p>` : v.length ? v.filter((g: any) => !(x && x.id === g.id)).slice(0, 8).map((g: any) => html`<div class="z">${glas(g.bild, BLAU, 40)}<div class="w1"><b>${g.name}</b><span class="mm">${g.text}${g.kurz ? `, gerade ${g.kurz}` : ""}</span></div><button class="b h" aria-label="${g.name} nehmen" ?disabled=${!admin} @click=${() => this.setze(g.id ? { geraet: g.id } : { fremd: g.fremd }, p.id.startsWith("antrieb") ? `${g.name} ist auf dem Platz` : `${g.name} liefert jetzt Werte`)}>Nehmen</button></div>`) : html`<p class="m">${this.d.ha.art === "verbindet" ? "Die Geräte werden geladen …" : "Hier ist nichts dabei, was sicher passt."}</p>`}
          <button class="b voll" style="margin-top:10px" @click=${weg(`${this.modul}/alle/${p.id}`)}>Anderes Gerät wählen</button></section>`}
      ${p.id === "preis" ? html`<sw-tarif .tarif=${this.d.preis.tarif} .quelle=${this.d.preis.quelle} .fertig=${async () => { sag("Gespeichert"); await this.lade(); }}></sw-tarif>` : nothing}
      ${this.modul === "wetter" && !p.dienste.length ? html`<p class="mm mitte">Eigene Wetterstationen direkt, ohne Home Assistant, folgen später.</p>` : nothing}</div>`;
  }
}
const NOCH = "Jede Markise hat ihre eigene Fahrprobe und ihre eigene Grenze.";
const TEXT: Record<string, string> = { antrieb: "Der Server fährt sie ein, bevor Wind oder Regen ihr schaden. Er bewegt nur, was hier sitzt.", antrieb2: NOCH, antrieb3: NOCH, wind: "Er sieht jede Böe sofort. Ohne ihn verlässt sich der Server auf die Vorhersage und fährt früher ein.", vorhersage: "Der DWD liefert Vorhersage, Messwerte und amtliche Warnungen. Kostenlos und ohne Konto.", schutz: "NINA meldet Gefahrstoffe, Trinkwasser, Hochwasser und mehr. Kostenlos und ohne Konto.", station: "Eigene Werte gehen immer vor. Ohne sie gilt die nächste Station des DWD.", regen: "Weiß als Erster, dass es bei dir regnet. Ohne ihn gilt der DWD.",
  preis: "Mit dem Preis rechnet das Modul auch in Euro. Nimm Tibber, einen Sensor aus Home Assistant oder einen festen Preis.",
  zaehler: "Ohne diesen Wert kann das Modul nicht rechnen.", solar: "Wechselrichter auf dem Dach. Module, die direkt an einem Speicher hängen, kommen mit dem Speicher.", speicher: "Der Server liest nur. Laden und Entladen regelt weiter dein Speicher selbst.", reserve: "Springt ein, wenn der erste Zähler schweigt. Nachts schlafen manche Wechselrichter samt Zähler. Gut geeignet ist zum Beispiel ein Tibber Pulse." };
customElements.define("sw-wetter", Wetter); customElements.define("sw-platz", Platz); customElements.define("sw-warnungen", Warnungen);
export { sag };
