// Fehler-Check und Tickets.
import { Seite, html, nothing, glas, linie, chip, weg, frage, geh, ruf, sag } from "./basis.js";
import { alsJpeg, geraet, messe, messeRuckeln, messeText, warte, wann, zeichneTippAuf } from "./kern.js";
import type { Symbol } from "./symbole.js";

const GBILD: Record<string, [Symbol, string]> = { anzeige: ["tablet", "#c084fc"], geraete: ["sensor" as Symbol, "#fbbf24"], wetter: ["sonnewolke", "#38bdf8"], energie: ["energyMix" as Symbol, "#fbbf24"], markise: ["markise" as Symbol, ""], rollo: ["rollo", ""], melden: ["ton", "#f472b6"], server: ["zahn", "#2dd4bf"] };
const EBILD: Record<string, [Symbol, string]> = { nichts: ["ok", "#34d399"], einstellung: ["zahn", "#60a5fa"], geraet: ["stecker", "#fb923c"], programm: ["achtung", "#f87171"] };
let von = "heute";            // Seite, von der aus der Fehler-Check geöffnet wurde
let letztes: any = null;      // Ergebnis bleibt beim Zurückgehen stehen
export const merkeVon = (p: string) => { if (!/^(check|tickets|ticket)/.test(p)) von = p; };

class Check extends Seite {
  static properties = { ...Seite.properties, gruppe: { state: true }, erg: { state: true }, zeigt: { state: true }, status: { state: true } };
  declare gruppe: string; declare erg: any; declare zeigt: boolean; declare status: string;
  constructor() { super(); this.gruppe = ""; this.erg = letztes; this.zeigt = false; this.status = ""; }
  async hole() { return ruf("pruefung"); }
  updated() { if (this.d && this.teil && !this.tut) { const t = this.teil; geh("check", true); this.teil = ""; const p = this.punkte.find((x: any) => x.id === t); if (p) this.los(p); } }
  private get punkte() { return this.d.gruppen.flatMap((g: any) => g.punkte); }
  private async los(p: any | null) {
    letztes = this.erg = null; this.fehler = "";
    dispatchEvent(new CustomEvent("sw-messung", { detail: { p, von, fertig: async (mess: any) => {
      try { letztes = await ruf("pruefung", { punkt: p?.id ?? "alles", mess }); } catch (e) { sag((e as Error).message); }
      geh("check");
      dispatchEvent(new CustomEvent("sw-neu", { detail: "pruefung" }));
    } } }));
  }
  hoert = ["pruefung"];
  async lade() { await super.lade(); this.erg = letztes; }
  private tuAktion(a: any) {
    if (a.geraet) { for (const [k, v] of Object.entries(a.geraet)) geraet.setze(k, v as string); sag("Eingeschaltet"); letztes = this.erg = null; } else geh(a.ziel);
  }
  inhalt() {
    if (this.erg) {
      const { ergebnis: r, bericht: b } = this.erg, [i, f] = EBILD[r.ergebnis];
      return html`<div class="g2"><section class="k"><div class="r">${glas(i, f, 50)}<div><span class="mm">${r.titel}</span><h3>${r.ueberschrift}</h3></div></div><p style="margin-top:10px">${r.text}</p>
          <div class="r um" style="margin-top:14px">${r.aktion ? html`<button class="b h" @click=${() => this.tuAktion(r.aktion)}>${r.aktion.titel}</button>` : nothing}<button class="b ${r.aktion ? "" : "h"}" @click=${() => geh("tickets/neu/" + b.nummer)}>Als Ticket senden</button><button class="b" @click=${() => { letztes = this.erg = null; this.gruppe = ""; }}>Neu prüfen</button></div></section>
        ${r.kette.length ? html`<section class="k"><h2>${r.punkt === "alles" ? "Auffällig" : "Geprüft"}</h2>${r.kette.map((g: any) => html`<div class="z">${glas(g.ok === false ? "achtung" : g.ok ? "ok" : "uhr", g.ok === false ? "#f87171" : g.ok ? "#34d399" : "#94a3b8", 34)}<div class="w1"><b>${g.name}<span class="nurlese">${g.ok === false ? " (stimmt nicht)" : g.ok ? " (in Ordnung)" : " (nicht geprüft)"}</span></b><span class="mm">${g.text}</span></div></div>`)}</section>` : nothing}
        <section class="k"><h2>Bericht ${b.nummer}</h2><p class="m">Er bleibt auf deinem Server, bis du ihn sendest. Namen und Adressen sind entfernt.</p>
          <div class="r um" style="margin-top:12px"><button class="b" aria-expanded=${this.zeigt} @click=${() => { this.zeigt = !this.zeigt; }}>${this.zeigt ? "Zuklappen" : "Ganz ansehen"}</button><button class="b" @click=${() => speichere(b)}>Als Datei speichern</button></div>${this.zeigt ? html`<pre style="margin-top:12px" tabindex="0">${JSON.stringify(b, null, 1)}</pre>` : nothing}</section></div>`;
    }
    const g = this.d.gruppen.find((x: any) => x.id === this.gruppe);
    return html`<div class="schmal stapel"><div style="padding:0 4px"><h3>${g ? g.titel : "Was stimmt nicht?"}</h3><p class="m">Zwei Tipps, dann prüft der Server selbst. Er ändert dabei nichts.</p></div>
      ${g ? html`<section class="k">${g.punkte.map((p: any, n: number) => html`<button class="z ${n ? "" : "erst"}" @click=${() => this.los(p)}><div class="w1"><b>${p.titel}</b><span class="mm">${p.was}</span></div></button>`)}</section><button class="b" @click=${() => { this.gruppe = ""; }}>Zurück zur Auswahl</button>`
        : html`${this.d.gruppen.map((x: any) => html`<button class="k karte" @click=${() => { this.gruppe = x.id; }}>${glas(...GBILD[x.id], 46)}<div class="w1"><b>${x.titel}</b><span class="mm">${x.punkte.length} Punkte</span></div></button>`)}<button class="b voll" @click=${() => this.los(null)}>Ich weiß es nicht: alles prüfen</button>`}</div>`;
  }
}
function speichere(b: any) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([JSON.stringify(b, null, 1)], { type: "application/json" }));
  a.download = `Bericht_${b.nummer}.json`; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 5000);
}

/** Führt die Messung im Browser durch. Text und Tipp werden auf der Seite gemessen, um die es geht. */
export async function messung(p: any | null, wo: string, zeig: (t: string) => void): Promise<any> {
  const art = p?.messung ?? "seite";
  let mess: any = {};
  zeig("Der Server prüft …");
  if (art === "ruckeln") { geh(wo); await warte(500); mess.bilder = await messeRuckeln(15, (s) => zeig(`Misst die Bewegung, noch ${s} Sekunden`)); }
  if (art === "text") { geh(wo); await warte(1200); mess.abgeschnitten = messeText(); }
  if (art === "tipp") { geh(wo); await warte(400); zeig("Tippe jetzt auf den Knopf, der nichts tut."); mess.tipp = await zeichneTippAuf(); }
  zeig("Der Server prüft …");
  return { ...(await messe()), ...mess, seite: wo };
}

// ---------------------------------------------------------------- Tickets
const STATUS: Record<string, [string, string]> = { wartet_versand: ["wird gesendet", "#94a3b8"], offen: ["Offen", "#60a5fa"], arbeit: ["In Arbeit", "#fbbf24"], wartet: ["Antwort da", "#fb923c"], geloest: ["Gelöst", "#34d399"] };
const TART: Record<string, [string, Symbol, string]> = { fehler: ["Fehler", "blitz", "#f87171"], frage: ["Frage", "lupe", "#60a5fa"], wunsch: ["Wunsch", "plus", "#fbbf24"] };
class Tickets extends Seite {
  static properties = { ...Seite.properties, art: { state: true }, bild: { state: true } };
  declare art: string; declare bild: string;
  constructor() { super(); this.art = ""; this.bild = ""; }
  hoert = ["tickets"];
  async hole() {
    const [a] = this.teil.split("/");
    return /^\d+$/.test(a) ? ruf("tickets/" + a) : ruf("tickets");
  }
  willUpdate(x: Map<string, unknown>) { if (x.has("teil") && x.get("teil") !== undefined && this.hasUpdated) { this.d = null; this.bild = ""; this.art = ""; this.lade(); } }
  private bildwahl = async (e: Event) => { const i = e.target as HTMLInputElement; if (i.files?.[0]) await this.tue(async () => { this.bild = await alsJpeg(i.files![0]); }); i.value = ""; };
  private bildteil = () => html`<div class="r um"><label class="b">${linie("bild")}${this.bild ? "Anderes Bild" : "Bild anhängen"}<input type="file" accept="image/*" class="nurlese" @change=${this.bildwahl}></label>${this.bild ? html`<img alt="Angehängtes Bild" src="data:image/jpeg;base64,${this.bild}" style="height:52px;border-radius:9px"><button type="button" class="b rund" aria-label="Bild entfernen" @click=${() => { this.bild = ""; }}>${linie("kreuz")}</button>` : nothing}</div>`;
  private async sende(e: Event, bericht: string) {
    e.preventDefault();
    const d = Object.fromEntries(new FormData(e.target as HTMLFormElement)) as any;
    await this.tue(async () => { const { nr } = await ruf("tickets", { ...d, art: this.art || "fehler", bild: this.bild, bericht }); if (bericht) letztes = null; geh("tickets/" + nr, true); });
  }
  private async antworte(e: Event, nr: number) {
    e.preventDefault();
    const f = e.target as HTMLFormElement, text = new FormData(f).get("text");
    if (await this.tue(async () => { this.d = await ruf(`tickets/${nr}/antworten`, { text, bild: this.bild }); })) { f.reset(); this.bild = ""; }
  }
  inhalt() {
    const [a, b = ""] = this.teil.split("/");
    if (a === "neu") {
      const art = this.art || "fehler";
      return html`<form class="schmal" @submit=${(e: Event) => this.sende(e, b)}><div class="wahl">${Object.entries(TART).map(([k, x]) => html`<button type="button" class="b ${k === art ? "h" : ""}" aria-pressed=${k === art} @click=${() => { this.art = k; }}>${x[0]}</button>`)}</div>
        <div class="k stapel"><label class="feld">Worum geht es?<input name="betreff" required minlength="3" maxlength="80" .value=${b ? letztes?.ergebnis.titel ?? "" : ""}></label><label class="feld">Beschreibung<textarea name="text" maxlength="2000" ?required=${!b && !this.bild}></textarea></label>${this.bildteil()}
          ${b ? html`<div class="r">${glas("lupe", "#fb923c", 38)}<div><b>Bericht ${b} hängt an</b><span class="mm">Er geht mit dem Ticket raus.</span></div></div>` : html`<p class="mm">Bei einem Fehler hilft vorher der <a href="/check" @click=${weg("check")}>Fehler-Check</a>.</p>`}</div>
        <div class="k r">${glas("schloss", "#34d399", 44)}<div class="w1"><b>Du bleibst anonym</b><span class="mm">Ohne Konto, Name und E-Mail. Schreib bitte keine Namen in Text oder Bild.</span></div></div>
        ${this.d.abwesend ? html`<p class="k">${this.d.abwesend}</p>` : nothing}<button class="b h voll" ?disabled=${this.tut}>${this.tut ? "Sendet …" : "Anonym senden"}</button><p class="mm">Die Antwort erscheint hier im Server.</p></form>`;
    }
    if (this.d.ticket) {
      const t = this.d.ticket, s = STATUS[t.status];
      return html`<div class="schmal stapel"><section class="k"><div class="r sp um"><h3>${t.betreff}</h3>${t.behoben ? chip(`Behoben in ${t.behoben}`) : chip(...s)}</div><span class="mm">${TART[t.art][0]}, ${wann(t.angelegt)}</span>${t.fehler ? html`<p class="fehler" style="margin-top:8px">${t.fehler}</p>` : nothing}</section>
        <section class="k stapel">${t.nachrichten.map((m: any) => html`<div class="blase ${m.wer === "ich" ? "ich" : ""}">${m.bild ? html`<img alt="Angehängtes Bild" src="data:image/jpeg;base64,${m.bild}">` : nothing}${m.text || (m.hat_bericht ? "Bericht vom Fehler-Check" : "")}<small>${m.wer === "ich" ? "Du" : "Entwickler"}, ${m.offen ? "noch nicht gesendet" : wann(m.zeit)}${m.hat_bericht && m.text ? ", mit Bericht" : ""}</small></div>`)}
          ${t.behoben ? html`<button class="b h voll" @click=${weg("updates")}>Zum Update-Center</button>` : nothing}</section>
        <form class="k" @submit=${(e: Event) => this.antworte(e, t.nr)}><label class="feld">Antworten<textarea name="text" maxlength="2000" style="min-height:76px"></textarea></label>${this.bildteil()}<div class="r um"><button class="b h" ?disabled=${this.tut}>Senden</button>${t.status === "geloest" ? nothing : html`<button type="button" class="b" ?disabled=${this.tut} @click=${() => this.tue(async () => { this.d = await ruf(`tickets/${t.nr}/schliessen`, {}); }, "Als gelöst markiert")}>Ist gelöst</button>`}</div></form></div>`;
    }
    const l = this.d.tickets ?? [];
    return html`<div class="schmal stapel"><button class="b h voll" @click=${weg("tickets/neu")}>${linie("plus")}Neues Ticket</button>${this.d.abwesend ? html`<p class="k">${this.d.abwesend}</p>` : nothing}
      ${l.length ? html`<section class="k">${l.map((t: any, n: number) => html`<button class="z ${n ? "" : "erst"}" @click=${weg("tickets/" + t.nr)}>${glas(TART[t.art][1], TART[t.art][2], 38)}<div class="w1"><b>${t.betreff}</b><span class="mm">${wann(t.geaendert)}</span></div>${t.neu ? chip("neu", "#60a5fa") : t.behoben ? chip("Behoben") : chip(...STATUS[t.status])}</button>`)}</section>
        ${this.admin ? html`<button class="b rot" ?disabled=${this.tut} @click=${async () => { if (await frage("Alle Tickets löschen?", "Sie verschwinden hier und beim Entwickler. Das lässt sich nicht rückgängig machen.", "Löschen", { rot: true })) this.tue(() => ruf("tickets", undefined, "DELETE").then(() => this.lade()), "Gelöscht"); }}>Alle meine Tickets löschen</button>` : nothing}`
        : html`<section class="k"><div class="r">${glas("brief", "#60a5fa", 46)}<div><b>Noch kein Ticket</b><span class="mm">Hier kannst du anonym fragen, Fehler melden und Wünsche schreiben.</span></div></div></section>`}</div>`;
  }
}
customElements.define("sw-check", Check);
customElements.define("sw-tickets", Tickets);
