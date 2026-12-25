// Meldungen: Handys, Wandtablet, Erinnerungen, leiser Betrieb und Verlauf. Dazu die Vollbild-Warnung und die Startseite am Wandtablet.
import { Seite, html, nothing, glas, linie, zeile, weg, schalter, auswahl, frage, ruf, sag } from "./basis.js";
import { wann } from "./kern.js";
import { zuHa } from "./verbindungen.js";
import { STUFE, hausBild, meldungen } from "./wetter.js";
import { siebenTage, uhr, zweiStunden } from "./diagramm.js";
import { markisenWand } from "./markise.js";
import { rolloWand } from "./beschattung.js";
import { wandEnergie } from "./verbrauch.js";
import type { Symbol } from "./symbole.js";
const GRUEN = "#34d399", BLAU = "#60a5fa", ROT = "#f87171", GRAU = "#94a3b8", LILA = "#c084fc", TUERKIS = "#2dd4bf", GELB = "#fbbf24";
const z = (v: number, n = 0) => v.toLocaleString("de", { maximumFractionDigits: n, minimumFractionDigits: n }).replace("-", "−");
const EBILD: Record<string, [Symbol, string]> = { sturm: ["wind", BLAU], regen: ["regen", BLAU], frost: ["schnee", "#7dd3fc"], hitze: ["sonne", GELB] };
const MBILD: Record<string, Symbol> = { gefahr: "wind", wieder: "uhr", nina: "achtung", regen: "regen", ende: "ok", erinnerung: "uhr", ausfall: "wolke", strom: "energyMix" as Symbol, markise: "markise" as Symbol, rollo: "rollo", rollofahrt: "rollo" };
const stufen = (nie = false): [string, string][] => [...(nie ? [["0", "nie"] as [string, string]] : []), ...[1, 2, 3, 4].map((n) => [String(n), `ab Stufe ${n}`] as [string, string])];
const zeiten = Array.from({ length: 48 }, (_, i) => { const t = `${String(i >> 1).padStart(2, "0")}:${i % 2 ? "30" : "00"}`; return [t, `${t} Uhr`] as [string, string]; });
const mitZeit = (v: string) => zeiten.some(([a]) => a === v) ? zeiten : [...zeiten, [v, `${v} Uhr`] as [string, string]].sort();
const VORSCHLAG: [string, string, number][] = [["Markise einfahren", "sturm", 30], ["Gartenmöbel reinholen", "sturm", 60], ["Dachfenster schließen", "regen", 0], ["Wäsche reinholen", "regen", 0], ["Pflanzen abdecken", "frost", 0], ["Rollläden schließen", "hitze", 28]];

export const verstanden = (nr: number) => ruf("melden/verstanden", { nr });

class Melden extends Seite {
  static properties = { ...Seite.properties, neu: { state: true }, wahl: { state: true }, probe: { state: true } };
  declare neu: any; declare wahl: any[] | null; declare probe: any;
  hoert = ["melden", "einstellungen", "verbindungen", "benutzer"];
  constructor() { super(); this.neu = null; this.wahl = null; this.probe = null; }
  async hole() { return ruf("melden"); }
  private e = (d: object, t = "Gespeichert") => this.tue(async () => { await ruf("einstellungen", d, "PUT"); await this.lade(); }, t);
  private mach = (p: string, d: object | undefined, art: string | undefined, t = "Gespeichert") => this.tue(async () => { await ruf("melden/" + p, d, art); await this.lade(); }, t);
  private handys = () => this.tue(async () => { this.wahl = (await ruf("melden/handys")).handys; });
  inhalt() {
    const d = this.d, fest = !this.admin || this.tut;
    return html`<div class="g2"><div class="stapel">${this.betrieb(d, fest)}
      <section class="k"><h2>Handys</h2>${d.empfaenger.map((x: any) => this.handy(x, fest))}${!d.empfaenger.length ? html`<p class="m">Noch keines. Handys mit der Home-Assistant-App lassen sich antippen.</p>` : nothing}${this.admin ? this.dazu(d) : nothing}</section>
      <section class="k"><h2>Wandtablet</h2>${auswahl("Vollbild-Warnung", String(d.ab_tablet), stufen(true), (v) => this.e({ m_tablet: +v }), fest, true)}
        ${d.tablets.map((t: any) => zeile("tablet", t.offen ? GRUEN : GRAU, t.name, t.offen ? "Seite ist offen" : t.verbunden ? `zuletzt ${wann(t.zuletzt)}` : "wartet auf den Code"))}
        ${!d.tablets.length && this.admin ? html`<button class="b voll" style="margin-top:8px" @click=${weg("benutzer")}>Tablet einrichten</button>` : nothing}</section>
      <section class="k"><h2>Ruhe</h2>${schalter("Ruhezeit", "Unwetter ab Stufe 3 kommen trotzdem", d.ruhe.an, (v) => this.e({ m_ruhe_an: v }), fest, true)}
        ${d.ruhe.an ? html`${auswahl("Von", d.ruhe.von, mitZeit(d.ruhe.von), (v) => this.e({ m_ruhe_von: v }), fest)}${auswahl("Bis", d.ruhe.bis, mitZeit(d.ruhe.bis), (v) => this.e({ m_ruhe_bis: v }), fest)}` : nothing}
        ${schalter("Heute stumm", d.stumm ? "bis Mitternacht, Unwetter kommen trotzdem" : "gilt bis Mitternacht", !!d.stumm, (v) => this.mach("stumm", { an: v }, undefined, v ? "Heute stumm" : "Wieder an"), this.tut)}</section></div>
      <div class="stapel">${this.erinnerungen(d, fest)}${this.strom(d.strom, fest)}${this.admin ? this.probealarm() : nothing}
      <section class="k"><h2>${d.leise ? "Das hätte er gemeldet" : "Gemeldet"}</h2>
        ${d.wartet.map((w: any) => zeile("uhr", GELB, w.titel, w.warum === "ruhe" ? "wartet bis nach der Ruhezeit" : "wartet, weil heute stumm ist"))}
        ${d.letzte.length ? d.letzte.slice(0, 15).map((m: any) => html`<details class="z meldung"><summary>${glas(MBILD[m.art] ?? "ton", ["gefahr", "wieder", "nina"].includes(m.art) ? STUFE[m.stufe][1] : BLAU, 36)}<div class="w1"><b>${m.titel}</b><span class="mm">${wann(m.zeit)} · ${this.an(m)}</span></div></summary>
          <div class="lang"><p>${m.text}</p>${m.weil ? html`<p class="mm" style="margin-top:6px">Weil: ${m.weil}</p>` : nothing}${m.an.filter((x: any) => x.text).map((x: any) => html`<p class="fehler" style="margin-top:6px">${x.name}: ${x.text}</p>`)}</div></details>`) : d.wartet.length ? nothing : html`<p class="m">Noch nichts. Hier steht jede Meldung mit ihrem Grund.</p>`}</section></div></div>`;
  }
  private an(m: any) {
    const n = (l: any[]) => l.map((x) => x.name).join(", "), f = m.an.filter((x: any) => x.stand === "fehlt"), o = m.an.filter((x: any) => x.stand === "offen");
    return !m.an.length ? "kein Handy wollte das" : m.leise ? `nur notiert, für ${n(m.an)}` : f.length ? `nicht angekommen: ${n(f)}` : o.length ? `wird gesendet an ${n(o)}` : `an ${n(m.an)}`;
  }
  private betrieb(d: any, fest: boolean) {
    return html`<section class="k"><div class="r">${glas("ton", d.leise ? GELB : GRUEN, 46)}<div class="w1"><b>${d.leise ? "Der Server ist noch leise" : "Der Server meldet"}</b><span class="mm">${d.leise ? "Er schreibt nur auf, was er gemeldet hätte." : d.still === "stumm" ? "Heute stumm, nur Unwetter kommen durch." : d.still === "ruhe" ? "Gerade ist Ruhezeit." : "Jede Gefahr einmal je Stufe."}</span></div></div>
      ${this.admin ? d.leise ? html`<p class="m" style="margin:10px 0">Schau ein paar Tage zu. Passt es, schalte ihn laut. Nutzt du noch die Integration in Home Assistant, stelle dort Modul 9 ab. Sonst kommt alles doppelt.</p>
        <button class="b h voll" ?disabled=${fest || !d.empfaenger.length} @click=${async () => { if (await frage("Laut schalten?", "Ab jetzt gehen Meldungen an die Handys und ans Wandtablet. Nutzt du noch die Integration in Home Assistant, stelle dort Modul 9 ab.", "Laut schalten")) this.e({ m_leise: false }, "Der Server meldet jetzt"); }}>Laut schalten</button>${d.empfaenger.length ? nothing : html`<p class="mm" style="margin-top:8px">Wähle zuerst ein Handy aus.</p>`}`
        : html`<button class="b" style="margin-top:12px" ?disabled=${fest} @click=${() => this.e({ m_leise: true }, "Wieder leise")}>Wieder leise schalten</button>` : nothing}</section>`;
  }
  private handy(x: any, fest: boolean) {
    const s = (d: object) => this.mach("empfaenger/" + x.id, d, "PUT");
    const mit = [x.nina && "NINA", x.regen && "Regen", x.erinnern && "Erinnerungen", x.strom && "Strom", x.markise && "Markise", x.rollo && "Rollläden", x.ende && "Entwarnung"].filter(Boolean).join(", ");
    return html`<details class="z meldung"><summary>${glas("handy", x.an ? TUERKIS : GRAU, 40)}<div class="w1"><b>${x.name}</b><span class="mm">${x.an ? `ab Stufe ${x.ab}${mit ? ", dazu " + mit : ""}` : "ausgeschaltet"}</span></div>${linie("zahn")}</summary>
      <div style="padding:8px 0 4px">${schalter("Bekommt Meldungen", "", !!x.an, (v) => s({ an: +v }), fest, true)}
      ${x.an ? html`${auswahl("Wetterwarnungen", String(x.ab), stufen(), (v) => s({ ab: +v }), fest)}
        ${schalter("Bevölkerungsschutz", "NINA: Gefahrstoffe, Trinkwasser, Stromausfall", !!x.nina, (v) => s({ nina: +v }), fest)}${schalter("Erinnerungen", "Markise, Wäsche und was du anlegst", !!x.erinnern, (v) => s({ erinnern: +v }), fest)}
        ${schalter("Strom", "Anlage, Verbrauch, Strom übrig", !!x.strom, (v) => s({ strom: +v }), fest)}${schalter("Markise", "wenn der Server sie bei Gefahr einfährt oder sie draußen bleibt", !!x.markise, (v) => s({ markise: +v }), fest)}${auswahl("Rollläden", String(x.rollo), [["0", "nichts"], ["1", "wenn etwas hakt"], ["2", "auch jede Fahrt"]], (v) => s({ rollo: +v }), fest)}${x.rollo ? html`<p class="mm" style="margin:2px 0 8px">Nur zwischen 7 und 22 Uhr.${x.rollo === 2 ? " Fahren mehrere zugleich, kommt eine Meldung für alle." : " Etwa wenn einer nicht ankommt oder abends eine Tür noch offen steht."}</p>` : nothing}${schalter("Wenn es anfängt zu regnen", "", !!x.regen, (v) => s({ regen: +v }), fest)}${schalter("Entwarnung", "wenn eine Warnung vorbei ist", !!x.ende, (v) => s({ ende: +v }), fest)}
        ${schalter("Laut trotz „Nicht stören“", "nur iPhone, ab Stufe 3", !!x.kritisch, (v) => s({ kritisch: +v }), fest)}` : nothing}
      ${this.admin ? html`<div class="r um" style="margin-top:10px"><button class="b" ?disabled=${this.tut} @click=${() => this.mach(`empfaenger/${x.id}/test`, {}, undefined, "An Home Assistant übergeben. Schau aufs Handy.")}>Test senden</button><button class="b rot" ?disabled=${this.tut} @click=${async () => { if (await frage(`${x.name} entfernen?`, "Dieses Handy bekommt dann nichts mehr.", "Entfernen", { rot: true })) this.mach("empfaenger/" + x.id, undefined, "DELETE", "Entfernt"); }}>Entfernen</button></div>` : nothing}</div></details>`;
  }
  private dazu(d: any) {
    if (!d.ha.da) return html`<button class="b h voll" style="margin-top:10px" @click=${() => zuHa("melden")}>Home Assistant verbinden</button>`;
    if (!this.wahl) return html`<button class="b ${d.empfaenger.length ? "" : "h"} voll" style="margin-top:10px" ?disabled=${this.tut} @click=${this.handys}>${linie("plus")}Handy hinzufügen</button>${d.empfaenger.length && d.ha.stand?.art === "ok" && !d.ha.knoepfe ? html`<p class="mm" style="margin-top:8px">„Verstanden“ direkt in der Meldung geht nur mit dem Schlüssel eines HA-Admins. Sonst öffnet ein Tipp den Server.</p>` : nothing}`;
    const l = this.wahl.filter((x) => !x.da);
    return html`<h3 style="font-size:1rem;margin:14px 0 2px">In Home Assistant gefunden</h3>${l.length ? l.map((x) => html`<div class="z">${glas("handy", BLAU, 38)}<b class="w1">${x.name}</b><button class="b h" aria-label="${x.name} nehmen" ?disabled=${this.tut} @click=${() => this.tue(async () => { await ruf("melden/empfaenger", { dienst: x.dienst, adresse: location.origin }); this.wahl = null; await this.lade(); }, `${x.name} ist dabei`)}>Nehmen</button></div>`) : html`<p class="m">${this.wahl.length ? "Alle gefundenen Handys sind schon dabei." : "Kein Handy gefunden. Installiere dort die Home-Assistant-App, melde dich an und erlaube Mitteilungen."}</p>`}<button class="b voll" style="margin-top:8px" @click=${() => { this.wahl = null; }}>Schließen</button>`;
  }
  private bedingung = (x: any, w: any) => x.art === "regen" ? "vor Regen" : x.art === "sturm" ? `Böen ab ${x.grenze} km/h` : x.art === "frost" ? `${z(x.grenze)} °C und kälter` : `ab ${x.grenze} °C`;
  private erinnerungen(d: any, fest: boolean) {
    const l = d.erinnerungen, da = new Set(l.map((x: any) => x.text)), frei = VORSCHLAG.filter(([t]) => !da.has(t));
    return html`<section class="k"><h2>Erinnerungen</h2><p class="m">Du schreibst, was zu tun ist. Den Zeitpunkt bestimmt das Wetter.</p>
      ${l.map((x: any) => html`<details class="z meldung"><summary>${glas(EBILD[x.art][0], x.an ? EBILD[x.art][1] : GRAU, 40)}<div class="w1"><b>${x.text}</b><span class="mm">${this.bedingung(x, d.wetter)}${x.an ? x.wann ? ` · fällig ${x.wann * 1000 - Date.now() < 60000 ? "jetzt" : `bis ${uhr(x.wann)} Uhr`}` : "" : " · aus"}</span></div>${this.admin ? linie("zahn") : nothing}</summary>${this.admin ? this.felder(x, d, fest) : nothing}</details>`)}
      ${this.admin ? this.neu ? html`<form class="z" style="display:grid" @submit=${(e: Event) => { e.preventDefault(); const n = this.neu; this.tue(async () => { await ruf("melden/erinnerungen", n); this.neu = null; await this.lade(); }, "Erinnerung angelegt"); }}>
          <label class="feld">Was ist zu tun?<input name="text" required minlength="2" maxlength="60" .value=${this.neu.text} @input=${(e: any) => { this.neu = { ...this.neu, text: e.target.value }; }}></label>${this.regler(this.neu, d, (x) => { this.neu = { ...this.neu, ...x }; }, fest)}
          <div class="r um"><button class="b h" ?disabled=${fest}>Anlegen</button><button type="button" class="b" @click=${() => { this.neu = null; }}>Abbrechen</button></div></form>`
        : html`<div class="r um" style="margin-top:12px">${frei.slice(0, 4).map(([text, art, grenze]) => html`<button class="b" @click=${() => { this.neu = { text, art, grenze, vorlauf: 60 }; }}>${linie("plus")}${text}</button>`)}<button class="b" @click=${() => { this.neu = { text: "", art: "sturm", grenze: 40, vorlauf: 60 }; }}>${linie("plus")}Eigene</button></div>` : nothing}</section>`;
  }
  private regler(x: any, d: any, f: (y: any) => void, fest: boolean) {
    const [, , lo, hi, schritt, ein] = d.wetter[x.art], g = []; for (let v = lo; v <= hi; v += schritt) g.push(v); if (!g.includes(x.grenze)) g.push(x.grenze);
    return html`<div>${auswahl("Wenn", x.art, [["sturm", "Böen kommen"], ["regen", "Regen kommt"], ["frost", "Frost kommt"], ["hitze", "Hitze kommt"]], (v) => f({ art: v, grenze: d.wetter[v][1] ?? 0 }), fest, true)}
      ${x.art === "regen" ? nothing : auswahl(x.art === "frost" ? "Grenze, und kälter" : "Grenze, ab", String(x.grenze), g.sort((a, b) => a - b).map((v) => [String(v), `${z(v)} ${ein}`]), (v) => f({ grenze: +v }), fest)}
      ${auswahl("Vorher", String(x.vorlauf), [["30", "30 Minuten"], ["60", "1 Stunde"], ["120", "2 Stunden"], ["180", "3 Stunden"]], (v) => f({ vorlauf: +v }), fest)}</div>`;
  }
  private felder(x: any, d: any, fest: boolean) {
    const s = (y: object) => this.mach("erinnerungen/" + x.id, y, "PUT");
    return html`<div style="padding:8px 0 4px">${schalter("Eingeschaltet", "", !!x.an, (v) => s({ an: +v }), fest, true)}${this.regler(x, d, s, fest)}
      <div class="r um" style="margin-top:10px"><button class="b rot" ?disabled=${fest} @click=${() => this.mach("erinnerungen/" + x.id, undefined, "DELETE", "Gelöscht")}>Löschen</button></div></div>`;
  }
  private strom(s: any, fest: boolean) {
    if (!s.bereit) return nothing;
    const watt = (l: number[], w: number): [string, string][] => [...new Set([...l, w])].sort((a, b) => a - b).map((v) => [String(v), v >= 1000 ? `${z(v / 1000, 1)} kW` : `${v} W`]);
    return html`<section class="k"><h2>Strom</h2><p class="m">Jedes meldet sich einmal, bis es vorbei ist.</p>
      ${s.dach ? html`${schalter("Anlage liefert nichts", s.ort ? "wenn es seit zwei Stunden hell genug ist" : "braucht deinen Ort, richte dafür das Wetter ein", s.anlage, (v) => this.e({ s_anlage: v }), fest, true)}` : nothing}
      ${schalter("Eine Quelle schweigt", "Zähler, Solaranlage oder Speicher, nach einer Stunde", s.quellen, (v) => this.e({ s_quellen: v }), fest, !s.dach)}
      ${s.solar ? html`${schalter("Strom übrig", "höchstens zweimal am Tag", s.uebrig, (v) => this.e({ s_uebrig: v }), fest)}${s.uebrig ? html`${auswahl("Ab", String(s.uebrig_watt), watt([500, 1000, 1500, 2000, 3000, 4000, 6000], s.uebrig_watt), (v) => this.e({ s_uebrig_watt: +v }), fest)}
        <label class="feld" style="padding:4px 0 12px">Was dann zu tun ist<input maxlength="80" .value=${s.uebrig_text} ?disabled=${fest} placeholder="Gute Zeit für die Waschmaschine." @change=${(e: any) => this.e({ s_uebrig_text: e.target.value.trim().replace(/\s+/g, " ") })}></label>` : nothing}` : nothing}
      ${schalter("Ungewöhnlicher Verbrauch", s.tage >= s.braucht ? "drei Stunden lang mehr als sonst um diese Zeit" : `lernt noch, ${s.tage} von ${s.braucht} Tagen`, s.mehr, (v) => this.e({ s_mehr: v }), fest)}
      ${s.mehr ? html`${auswahl("Mehr als sonst, ab", String(s.mehr_watt), watt([200, 300, 500, 800, 1200, 2000], s.mehr_watt), (v) => this.e({ s_mehr_watt: +v }), fest)}<p class="mm">Geräte, die du unter „Verbraucher“ gewählt hast, zählen hier nicht mit. Ein ladendes Auto löst also nichts aus.</p>` : nothing}</section>`;
  }
  private probealarm() {
    return html`<section class="k"><h2>Probealarm</h2><p class="m">Geht an alle Handys, die diese Stufe wollen, und ans Wandtablet. Auch im leisen Betrieb.</p>
      <div class="r" style="margin-top:10px;gap:8px">${[1, 2, 3, 4].map((n) => html`<button class="b w1" style="padding:9px 4px" aria-label="Probealarm Stufe ${n}" ?disabled=${this.tut} @click=${() => this.tue(async () => { this.probe = null; this.probe = await ruf("melden/probe", { stufe: n }); })}><i class="stufenfarbe" style="background:${STUFE[n][1]}"></i>${n}</button>`)}</div>
      ${this.probe ? html`<div role="status" style="margin-top:6px">${this.probe.handys.map((h: any) => zeile(h.ok === false ? "achtung" : "handy", h.ok === false ? ROT : h.ok ? GRUEN : GRAU, h.name, h.ok ? "an Home Assistant übergeben" : h.text))}${zeile("tablet", this.probe.tablet ? GRUEN : GRAU, "Wandtablet", this.probe.tablet ? "zeigt die Warnung zwei Minuten lang" : "bleibt bei dieser Stufe ruhig")}${!this.probe.handys.length ? zeile("handy", GRAU, "Handys", "keines ausgewählt") : nothing}</div>` : nothing}</section>`;
  }
}
customElements.define("sw-melden", Melden);

// ---------------------------------------------------------------- Vollbild-Warnung am Wandtablet
export function alarm(a: any, fertig: () => void) {
  const st = a.jetzt || a.stufe, j = Date.now() / 1000, t = (s: number) => `${uhr(s)} Uhr`;
  return html`<div class="alarm" role="alertdialog" aria-modal="true" aria-labelledby="al" style="--af:${STUFE[a.stufe][1]}"><div>
    ${glas(a.probe ? "ton" : "achtung", STUFE[a.stufe][1], 120)}<p class="stufe">${a.probe ? "Nur eine Probe" : a.nina ? "Bevölkerungsschutz" : `${STUFE[a.stufe][0]}, Stufe ${a.stufe}`}</p><h1 id="al" tabindex="-1">${a.titel}</h1>
    <p class="wann">${a.probe ? "Es besteht keine Gefahr." : a.ab > j ? `ab ${t(a.ab)}${a.bis ? ` bis ${t(a.bis)}` : ""}` : st < a.stufe ? "wird noch stärker" : a.bis ? `jetzt, bis ${t(a.bis)}` : "jetzt"}</p>
    <button class="b h" @click=${async (e: any) => { e.target.disabled = true; try { await verstanden(a.nr); fertig(); } catch (x) { sag((x as Error).message); e.target.disabled = false; } }}>Verstanden</button></div></div>`;
}

// ---------------------------------------------------------------- Startseite am Wandtablet: alles auf einen Blick, ohne Scrollen
class Wand extends Seite {
  static properties = { ...Seite.properties, jetzt: { state: true } };
  declare jetzt: Date;
  private uhr = 0;
  hoert = ["werte", "verbindungen", "melden", "markise", "rollo"];
  constructor() { super(); this.jetzt = new Date(); }
  connectedCallback() { super.connectedCallback(); this.uhr = window.setInterval(() => { const n = new Date(); if (n.getMinutes() !== this.jetzt.getMinutes()) { this.jetzt = n; if (n.getMinutes() % 5 === 0) this.lade(); } }, 1000); }
  disconnectedCallback() { super.disconnectedCallback(); clearInterval(this.uhr); }
  async hole() { return { ...(await ruf("module/wetter")), e: await ruf("module/energie"), m: await ruf("module/markise"), ro: (await ruf("beschattung")).lage }; }
  inhalt() {
    const l = this.d.lage, t = this.jetzt;
    if (!l.bereit) return html`<section class="k schmal"><h3>Noch nichts eingerichtet</h3><p class="m">Ein Admin muss zuerst das Wetter einrichten.</p></section>`;
    const w = l.werte, g = l.melden.stumm, eng = this.d.e.bereit && this.d.m.bereit && this.d.ro.liste.some((r: any) => r.probe) && innerHeight < 900, warn = meldungen(l, true, eng ? 1 : 2);
    const feld = (i: Symbol, f: string, titel: string, wert: string) => html`<div class="r">${glas(i, f, 40)}<div><span class="mm">${titel}</span><b>${wert}</b></div></div>`;
    return html`<div class="wand ${l.gefahren.length + l.meldungen.length > (this.d.m.bereit || this.d.ro.liste.length ? 0 : 1) && this.d.e.bereit ? "voll" : ""} ${this.d.ro.liste.some((r: any) => r.probe) && this.d.e.bereit ? (this.d.m.bereit ? "sehrvoll" : "voll") : ""}"><section class="k held">${hausBild(l, this.d.e.lage?.hat_solar ?? true)}<div class="heldtext"><div class="r uhrzeile"><div><p class="gross">${t.toLocaleTimeString("de", { hour: "2-digit", minute: "2-digit" })}</p><p class="m">${t.toLocaleDateString("de", { weekday: "long", day: "numeric", month: "long" })}</p></div>
          <div><p class="gross">${w.temp ? `${z(w.temp.wert, 1)} °C` : "–"}</p><p class="m">${l.text}</p></div></div>${l.satz ? html`<p class="satz">${l.satz}</p>` : nothing}</div></section>
      <div class="stapel rechts">${warn === nothing ? html`<section class="k"><div class="r">${glas("ok", GRUEN, 46)}<div class="w1"><b>Keine Warnung</b><span class="mm">geprüft ${wann(Math.min(...l.quellen.map((q: any) => q.zeit)))}</span></div></div></section>` : warn}
        ${rolloWand(this, this.d.ro)}${markisenWand(this, this.d.m)}${wandEnergie(this.d.e)}
        <section class="k werte ${this.d.e.bereit ? "schmaler" : ""}">${w.boeen ? feld("wind", BLAU, "Böen", `${z(w.boeen.wert)} km/h`) : nothing}${w.feuchte ? feld("tropfen", TUERKIS, "Luftfeuchte", `${z(w.feuchte.wert)} %`) : nothing}${w.regenrate ? feld("regen", BLAU, "Regen", `${z(w.regenrate.wert, 1)} mm/h`) : nothing}${w.druck ? feld("gauge" as Symbol, LILA, "Luftdruck", `${z(w.druck.wert)} hPa`) : nothing}</section>
        <button class="b" aria-pressed=${!!g} ?disabled=${this.tut} @click=${() => this.tue(async () => { await ruf("melden/stumm", { an: !g }); await this.lade(); }, g ? "Meldungen sind wieder an" : "Heute stumm. Unwetter kommen trotzdem.")}>${linie("ton")}${g ? "Heute stumm, wieder anschalten" : "Heute stumm"}</button></div>
      <div class="unten2">${siebenTage(l.tage.slice(0, 5))}${zweiStunden(l.regen)}</div></div>`;
  }
}
customElements.define("sw-wand", Wand);
