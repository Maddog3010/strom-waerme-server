// Modul Markise: wo sie steht, wie lange sie draußen bleibt, fahren, Fahrprobe und Grenzen.
import { svg } from "lit";
import { Seite, html, nothing, glas, linie, weg, geh, ruf, sag, schalter, frage, type TemplateResult } from "./basis.js";
import { wann } from "./kern.js";
import { platzKarte } from "./wetter.js";
import { uhr, zahl } from "./diagramm.js";
import type { HdName } from "./hd.js";
import type { Symbol } from "./symbole.js";
const GRUEN = "#34d399", ORANGE = "#fb923c", BLAU = "#60a5fa", ROT = "#f87171", GRAU = "#94a3b8";
const ABILD: Record<string, Symbol> = { boe: "wind", wind: "wind", gewitter: "gewitter", regen: "regen", abend: "mond", blind: "uhr", sonne: "sonne" };
const RICHTUNG = ["Norden", "Nordosten", "Osten", "Südosten", "Süden", "Südwesten", "Westen", "Nordwesten"], KURZ = ["N", "NO", "O", "SO", "S", "SW", "W", "NW"], GELB = "#fbbf24";
const schuetzt = (m: any) => m.stufe !== "knoepfe";
const von_bis = (l: number[][]) => l.map(([a, b]) => `${uhr(a)} bis ${uhr(b)}`).join(" und ");
const draussen = (m: any) => m.stand.drin === false;

/** Die Terrasse von der Seite. Das Tuch ist so weit draußen wie in Wirklichkeit. */
export function szene(p: number | null) {
  const v = Math.max(.06, (p ?? 0) / 100), x0 = 470, y0 = 58, L = 300 * v, x1 = x0 - L, y1 = y0 + L * .27;
  return html`<div class="szene" aria-hidden="true"><svg viewBox="0 0 620 230" preserveAspectRatio="xMaxYMid slice"><defs><linearGradient id="mhi" x2="0" y2="1"><stop class="sz1"/><stop offset="1" class="sz2"/></linearGradient><linearGradient id="mwa" x2="1"><stop class="sz3"/><stop offset="1" class="sz4"/></linearGradient><linearGradient id="mst" x1="1" x2="0"><stop stop-color="#e2570d"/><stop offset="1" stop-color="#ffb45c"/></linearGradient><linearGradient id="mbo" x2="0" y2="1"><stop class="sz5"/><stop offset="1" class="sz6"/></linearGradient><radialGradient id="mso"><stop stop-color="#fff6cf"/><stop offset=".3" stop-color="#ffd75e"/><stop offset="1" stop-color="#ffd75e" stop-opacity="0"/></radialGradient></defs>
    <rect width="620" height="230" fill="url(#mhi)"/><g class="nurtag"><circle cx="250" cy="28" r="66" fill="url(#mso)"/><circle cx="250" cy="28" r="20" fill="#ffe486"/></g><g class="nurnacht"><circle cx="250" cy="34" r="15" fill="#f4efd9"/>${[[190, 24], [310, 52], [352, 20], [150, 60], [282, 84], [390, 40]].map(([x, y]) => svg`<circle cx=${x} cy=${y} r="1.6" fill="#fff" fill-opacity=".8"/>`)}</g>
    <ellipse cx="80" cy="190" rx="150" ry="55" class="sz7"/><ellipse cx="240" cy="196" rx="110" ry="42" class="sz8"/><rect y="186" width="620" height="44" fill="url(#mbo)"/><path d="M0 186h620" stroke="#8a6a44" stroke-width="2"/>
    <path class="nurtag" d="M${x1 - 26} 230 L${x1 + 26} 186 H480 V230Z" fill="#3a2a1a" fill-opacity=".42"/><rect x="478" width="142" height="186" fill="url(#mwa)"/><rect x="516" y="66" width="70" height="120" rx="4" class="sz9" stroke="#fff" stroke-width="6"/><path d="M551 66v120" stroke="#fff" stroke-width="5"/>
    <g stroke-linecap="round" fill="none"><path d="M300 150h70M306 150l-8 36M364 150l8 36" stroke="#6b4a2b" stroke-width="6"/><path d="M398 140v28h26M424 168v18M400 168v18" stroke="#0f766e" stroke-width="7"/></g>
    ${v > .1 ? svg`<path d="M${x0 + 2} ${y0 + 22} L${(x0 + x1) / 2 + 16 * v} ${(y0 + y1) / 2 + 34} L${x1 + 14} ${y1 + 10}" stroke="#e8eef2" stroke-width="5" fill="none" stroke-linejoin="round"/>` : nothing}
    <path d="M${x0} ${y0} L${x1} ${y1} L${x1} ${y1 + 17} L${x1 + 4} ${y1 + 17} L${x1 + 8} ${y1 + 4} L${x0} ${y0 + 12}Z" fill="url(#mst)" stroke="#fff" stroke-opacity=".55" stroke-width="1.5" stroke-linejoin="round"/><rect x="462" y="44" width="24" height="26" rx="8" fill="#f2f5f7" stroke="#b8c4cc"/></svg></div>`;
}
const wieWeit = (m: any) => m.stand.pos ?? (m.stand.drin ? 0 : draussen(m) ? 100 : null);
const wo = (m: any) => { const s = m.stand; return !s.da ? "keine Verbindung" : s.faehrt ? "fährt gerade" : s.pos != null && s.pos > 2 && s.pos < 98 ? `${s.pos} % ausgefahren` : s.drin ? "eingefahren" : draussen(m) ? "ausgefahren" : "Stellung unbekannt"; };

/** Fahren mit Rückfrage, wenn etwas dagegen spricht. Die Entscheidung trifft der Server, hier wird nur gefragt. */
async function fahr(s: Seite, m: any, ziel: number | "halt") {
  let trotz = false;
  if (ziel !== "halt" && ziel > (wieWeit(m) ?? 100) || ziel === 100) {
    const g = m.gruende.find((x: any) => x.art !== "boe")?.text ?? m.frost;
    if (g) { if (!(await frage("Trotzdem ausfahren?", `${g}.`, "Ausfahren"))) return false; trotz = true; }
  }
  return s.tue(async () => { await ruf(`markise/${m.platz}/fahren`, { ziel, trotz }); await s.lade(); });
}
export function knoepfe(s: Seite, m: any, tablet: boolean) {
  const x = m.stand, zu = m.gruende.some((g: any) => g.hart && (g.art === "boe" || schuetzt(m))), aus = s.tut || !x.da;
  return html`<div class="fahr">${tablet ? nothing : html`<button class="b ${x.drin ? "h" : ""}" ?disabled=${aus || zu || x.pos === 100} @click=${() => fahr(s, m, 100)}>${linie("raus")}Ausfahren</button>`}
    ${x.halt ? html`<button class="b" ?disabled=${aus} @click=${() => fahr(s, m, "halt")}>${linie("stop")}Stopp</button>` : nothing}
    <button class="b ${x.drin ? "" : "h"}" ?disabled=${aus || (x.drin && x.sicher)} @click=${() => fahr(s, m, 0)}>${linie("rein")}Einfahren</button></div>`;
}

interface Probe { p: string; was: string; schritt: "start" | "frage" | "nichts"; angehalten?: boolean }
class Markise extends Seite {
  static properties = { ...Seite.properties, zieht: { state: true }, probe: { state: true }, welche: { state: true }, datei: { state: true } };
  declare zieht: number | null; declare probe: Probe | null; declare welche: string; declare datei: { datei: string; inhalt: string; adresse: string } | null;
  private uhr = 0;
  hoert = ["markise", "verbindungen", "werte", "melden", "einstellungen"];
  constructor() { super(); this.zieht = null; this.probe = null; this.welche = ""; this.datei = null; }
  connectedCallback() { super.connectedCallback(); this.uhr = window.setInterval(() => this.lade(), 60000); }
  disconnectedCallback() { super.disconnectedCallback(); clearInterval(this.uhr); }
  async hole() { return ruf("module/markise"); }
  private setze = (p: string, d: object, t = "Gespeichert") => this.tue(async () => { await ruf("markise/" + p, d, "PUT"); await this.lade(); }, t);
  inhalt(): TemplateResult {
    const [was, p] = this.teil.split("/"), d = this.d, m = d.lage.liste.find((x: any) => x.platz === p), tablet = this.wer.rolle === "tablet";
    if (was === "platz") return html`<sw-platz modul="markise" .platz=${d.plaetze.find((x: any) => x.id === p)} .fertig=${() => geh("markise/plaetze")}></sw-platz>`;
    if (was === "alle") return html`<sw-auswahl modul="markise" .fuer=${p}></sw-auswahl>`;
    if (was === "plaetze") return this.plaetze();
    if (was === "probe" && m) return this.fahrprobe(m);
    if (was === "grenzen" && m) return this.grenzen(m);
    if (was === "notfall") return this.notfall();
    if (was === "sonne" && m) return this.sonne(m);
    if (!this.admin && !d.bereit) return html`<section class="k schmal"><h3>Noch nicht eingerichtet</h3><p class="m">Ein Admin muss zuerst die Markise auswählen.</p></section>`;
    if (!d.bereit || (!d.gefuehrt && this.admin)) return html`<sw-fuehrung modul="markise" .plaetze=${d.plaetze.filter((x: any) => !x.mehr && !x.geerbt)} .fertig=${() => this.lade()}></sw-fuehrung>`;
    const l = d.lage.liste, j = l.find((x: any) => x.platz === this.welche) ?? l[0];
    return html`<div class="stapel">${l.length > 1 ? html`<div class="k reiter" role="group" aria-label="Markise wählen">${l.map((x: any) => html`<button aria-pressed=${x === j} @click=${() => { this.welche = x.platz; this.zieht = null; }}>${x.name}</button>`)}</div>` : nothing}
      ${this.held(j, tablet)}${j.probe ? html`<div class="heute"><div class="stapel">${this.kacheln(j)}${this.tag(j)}${this.probelauf(j)}</div>
      <div class="stapel seite">${this.dagegen(j)}${this.deineHand(j)}${this.stufe(j)}${this.verlauf(j)}${this.admin ? html`<div class="r dreier spaet"><button class="b w1" @click=${weg("markise/grenzen/" + j.platz)}>${linie("wind")}Grenzen</button><button class="b w1" @click=${weg("markise/plaetze")}>${linie("zahn")}Quellen</button><button class="b w1" @click=${weg("melden")}>${linie("ton")}Meldungen</button></div>` : nothing}
        ${this.notfallKarte(j)}<p class="mm mitte spaet">Der Server ersetzt keinen Windwächter am Motor. Fällt WLAN, Strom oder Home Assistant aus, fährt er nichts.</p></div></div>` : nothing}</div>`;
  }
  private held(m: any, tablet: boolean) {
    const s = m.stand, z = this.zieht ?? s.pos ?? 0;
    const lage: [string, string] = !m.probe ? ["Noch nicht fertig", "var(--bl)"] : m.not ? ["Bitte nachsehen", "var(--s3)"] : m.stufe === "beschatten" ? ["Schützt und beschattet", "var(--gut)"] : schuetzt(m) ? ["Schützt", "var(--gut)"] : ["Nur Knöpfe", "var(--bl)"];
    return html`<section class="k held marke">${szene(m.probe ? this.zieht ?? wieWeit(m) : 0)}<div class="heldtext"><div class="r um"><span class="c lage" style="--cc:${lage[1]}"><i></i>${lage[0]}</span>${m.probe ? html`<span class="c">${wo(m)}</span>` : nothing}</div>
      <p class="hallo" role="status">${m.titel}</p><p class="satz">${m.satz}</p>
      ${!m.probe ? this.admin ? html`<button class="b h" @click=${weg("markise/probe/" + m.platz)}>Fahrprobe starten</button>` : html`<p class="m">Die macht ein Admin.</p>` : html`${knoepfe(this, m, tablet)}
        ${s.stellung && s.da && !tablet ? html`<label class="stellung"><span class="nurlese">Stellung in Prozent</span><input type="range" min="0" max="100" step="5" .value=${String(z)} ?disabled=${this.tut} aria-valuetext="${z} Prozent ausgefahren" @input=${(e: any) => { this.zieht = +e.target.value; }} @change=${async (e: any) => { await fahr(this, m, +e.target.value); this.zieht = null; e.target.value = String(this.d.lage.liste.find((x: any) => x.platz === m.platz)?.stand.pos ?? 0); }}><b>${z} %</b></label>` : nothing}`}</div></section>`;
  }
  private kacheln(m: any) {
    const l = this.d.lage, w = l.wind, n = m.naechste, k = (b: Symbol | HdName, t: string, v: string, e: string, f: string, u: string) => html`<div class="k kz" style="--zf:var(--w-${f})"><span class="r">${glas(b, "", 32)}<span>${t}</span></span><b class=${v.length > 6 ? "lang-wort" : ""}>${v}${e ? html`<small>${e}</small>` : nothing}</b><span class="mm">${u}</span></div>`;
    const p = wieWeit(m);
    return html`<div class="kzreihe vierer" role="group" aria-label="Jetzt">${k("wind", "Böen jetzt", w ? zahl(w.wert) : "–", w ? "km/h" : "", !w || w.wert >= m.grenze ? "warnung" : "info", w ? `Grenze ${m.grenze}, ${w.von}` : "kein Messwert")}
      ${k("regen", "Regen", l.regen.text, "", l.regen.text === "trocken" ? "gut" : "info", l.regen.von ? `laut ${l.regen.von}` : "kein Messwert")}
      ${m.richtung >= 0 ? this.sonnenKachel(m, k) : k(n ? ABILD[n.art] : "ok", "Als Nächstes", n ? uhr(n.art === "abend" ? n.ab : n.los) : "nichts", "", "neutral", n ? { wind: n.was, abend: "Sonnenuntergang", regen: "Regen kommt", gewitter: "Gewitter kommt" }[n.art as string] ?? n.was : "in 24 Stunden")}
      ${k("markise", "Markise", p == null ? "–" : p <= 2 ? "drin" : p >= 98 ? "aus" : String(p), p != null && p > 2 && p < 98 ? "%" : "", p ? "warnung" : "neutral", !m.stand.da ? "keine Verbindung" : m.stand.sicher ? "vom Antrieb gemeldet" : "nach dem letzten Befehl")}</div>`;
  }
  private sonnenKachel(m: any, k: (...x: any[]) => TemplateResult) {
    const j = Date.now() / 1000, jetzt = m.sonne.find(([a, b]: number[]) => a <= j && j < b), bald = m.sonne.find(([a]: number[]) => a > j), l = this.d.lage;
    return k("sonne", "Sonne", jetzt ? `bis ${uhr(jetzt[1])}` : bald ? `ab ${uhr(bald[0])}` : "weg", "", jetzt ? "sonne" : "neutral", jetzt ? l.staerke != null ? `gemessen ${l.staerke} W/m²` : l.wolken != null ? `${l.wolken} % Wolken` : "auf der Terrasse" : bald ? "auf der Terrasse" : "heute nicht mehr hier");
  }
  private tag(m: any) {
    const l = this.d.lage, B = 960, H = 56, sp = l.bis - l.von, x = (s: number) => Math.max(0, Math.min(B, (s - l.von) / sp * B)), jetzt = Date.now() / 1000, st = l.stunden as any[];
    const spur = (b: Symbol | HdName, t: string, u: string, inhalt: unknown) => html`<div class="spurname">${glas(b, "", 34)}<div><b>${t}</b><span class="mm">${u}</span></div></div><div class="spurbild" role="img" aria-label="${t}: ${u}"><svg viewBox="0 0 ${B} ${H}" preserveAspectRatio="none">${inhalt}<line class="nurlinie" x1=${x(jetzt)} x2=${x(jetzt)} y1="0" y2=${H} vector-effect="non-scaling-stroke"/></svg></div>`;
    const balken = (s: any, h: number, f: string, o: number) => { const a = x(s.zeit - 3600) + 1.5, b = x(s.zeit) - 1.5; return b > a ? svg`<rect x=${a} width=${b - a} y=${H - h} height=${h} rx="4" fill=${f} fill-opacity=${o}/>` : nothing; };
    const hoch = Math.max(m.grenze * 1.35, ...st.map((s) => s.boeen)), spitze = Math.max(0, ...st.map((s) => s.boeen)), y = (v: number) => v / hoch * (H - 2), regen = st.reduce((a, s) => a + s.regen, 0), rm = Math.max(3, ...st.map((s) => s.regen)), n = m.naechste;
    const ein = draussen(m) ? Math.min(l.bis, n ? n.los : l.bis) : 0, plan = ein > jetzt && schuetzt(m);
    const block = (a: number, b: number, offen = false) => svg`<rect x=${x(a)} width=${Math.max(5, x(b) - x(a))} y="12" height="32" rx="9" fill=${ORANGE} fill-opacity=${offen ? .32 : 1} stroke=${offen ? ORANGE : "none"} stroke-width="2" stroke-dasharray="7 5" vector-effect="non-scaling-stroke"/>`;
    const p = (jetzt - l.von) / sp * 100, summe = m.draussen.reduce((a: number, [v, b]: number[]) => a + b - v, 0), min = Math.round(summe / 60);
    const wolke = (t: number) => st.find((s) => s.zeit - 3600 <= t && t < s.zeit)?.wolken ?? null;
    const licht = m.sonne.flatMap(([a, b]: number[]) => { const r = []; for (let t = a; t < b;) { const e = Math.min(b, (Math.floor(t / 3600) + 1) * 3600), w = wolke(t); r.push(svg`<rect x=${x(t)} width=${Math.max(0, x(e) - x(t))} y="8" height="40" fill=${GELB} fill-opacity=${w == null ? .35 : .95 - w / 125}/>`); t = e; } return r; });
    return html`<section class="k"><h2>Dein Tag</h2><div class="tagesbild">
      ${m.richtung >= 0 ? spur("sonne", "Sonne", m.sonne.length ? von_bis(m.sonne) : "heute nicht hier", licht) : nothing}
      ${spur("wind", "Böen", st.length ? `noch bis ${zahl(spitze)} km/h` : "keine Vorhersage", svg`${st.map((s) => balken(s, y(s.boeen), s.boeen >= m.grenze ? ROT : BLAU, .92))}<line x1="0" x2=${B} y1=${H - y(m.grenze)} y2=${H - y(m.grenze)} stroke=${ORANGE} stroke-width="2" stroke-dasharray="9 7" vector-effect="non-scaling-stroke"/>`)}
      ${spur("regen", "Regen", !st.length ? "keine Vorhersage" : regen >= .1 ? `noch ${zahl(regen, regen < 9.95 ? 1 : 0)} mm` : "bleibt trocken", st.map((s) => s.regen >= .05 ? balken(s, Math.max(3, s.regen / rm * (H - 8)), BLAU, .8) : nothing))}
      ${spur("markise", "Markise", plan && n && n.los < l.bis ? `fährt um ${uhr(n.los)} ein` : min ? `heute ${min >= 60 ? `${zahl(min / 60, 1)} Std.` : `${min} Min.`} draußen` : "heute noch drin", svg`${m.draussen.map(([a, b]: number[]) => block(a, b))}${plan ? block(jetzt, ein, true) : nothing}`)}
      <div class="skalazeile" aria-hidden="true"><div>${[0, 3, 6, 9, 12, 15, 18, 21, 24].map((h) => html`<span class=${h % 6 ? "nurbreit" : ""} style="left:${h / 24 * 100}%">${String(h).padStart(2, "0")}</span>`)}</div></div><div class="nun" aria-hidden="true"><div><i style="left:${Math.max(0, Math.min(100, p))}%"><span>${uhr(jetzt)}</span></i></div></div></div>
      <div class="legende"><span><i class="strich" style="border-color:${ORANGE}"></i>deine Grenze, ${m.grenze} km/h</span><span><i style="background:${ROT}"></i>zu windig</span><span><i style="background:${ORANGE}"></i>Markise draußen</span>${m.richtung >= 0 ? html`<span><i style="background:${GELB}"></i>Sonne auf der Terrasse, blass bei Wolken</span>` : nothing}</div></section>`;
  }
  private dagegen(m: any) {
    if (!m.gruende.length && !m.frost) return nothing;
    return html`<section class="k hinweise"><h2 class="gross-titel">${linie("info", 22)}${draussen(m) ? "Das spricht fürs Einfahren" : "Das spricht gegen das Ausfahren"}</h2>${[...m.gruende, ...(m.frost ? [{ art: "frost", text: m.frost }] : [])].map((g: any) => { const f = g.hart ? ROT : ORANGE; return html`<div class="hz" style="--hf:${f}"><div class="r oben"><i class="hz-b">${glas(ABILD[g.art] ?? "schnee", "", 40)}</i><div class="w1"><b>${g.text}</b><span class="mm">${g.hart ? "gilt immer" : g.art === "blind" ? "sicherheitshalber" : "fährst du trotzdem aus, lässt der Server sie deswegen in Ruhe"}</span></div></div></div>`; })}</section>`;
  }
  private stufe(m: any) {
    const w = (v: string, t: string, u: string) => html`<label class=${m.stufe === v ? "an" : ""}><input type="radio" name="stufe" .checked=${m.stufe === v} ?disabled=${!this.admin || this.tut} @change=${() => this.setze(m.platz, { stufe: v }, v === "schuetzen" ? "Der Server schützt sie jetzt" : "Der Server fährt nichts mehr von selbst")}><span><b>${t}</b><span class="mm">${u}</span></span></label>`;
    const r = m.regeln, bei = ["Wind", r.gewitter && "Gewitter", r.regen && "Regen", r.abend && "am Abend"].filter(Boolean) as string[];
    return html`<section class="k"><h2>Wie viel darf der Server?</h2><div class="wahlz" role="radiogroup" aria-label="Wie viel darf der Server?">${w("knoepfe", "Nur Knöpfe", "Du fährst, er fährt nichts von selbst")}${w("schuetzen", "Schützen", `Er fährt sie ein bei ${bei.length > 1 ? `${bei.slice(0, -1).join(", ")} und ${bei.at(-1)}` : bei[0]}`)}${this.dritte(m)}</div>${m.stufe === "beschatten" ? html`<button class="b voll" style="margin-top:10px" ?hidden=${!this.admin} @click=${weg("markise/sonne/" + m.platz)}>Sonne einstellen</button>` : nothing}${schuetzt(m) && this.d.lage.stumm ? html`<p class="mm" style="margin-top:8px"><b>Noch ohne Handy:</b> Bleibt sie bei Gefahr draußen, steht das nur hier. Wähle unter „Meldungen“ ein Handy und schalte den Server laut.</p>` : nothing}</section>`;
  }
  /** Die dritte Stufe gibt es erst nach dem Probelauf. Bis dahin steht hier, was noch fehlt. */
  private dritte(m: any) {
    const p = m.probelauf, an = m.stufe === "beschatten", wind = this.d.lage.eigener_wind, noch = p.von - p.tage;
    const text = an ? "Er fährt sie bei Sonne auch aus" : !wind ? "Er fährt sie bei Sonne auch aus. Dafür fehlt der eigene Windmesser" : m.richtung < 0 || !p.an ? "Er fährt sie bei Sonne auch aus. Erst nach dem Probelauf" : p.fertig ? "Er fährt sie bei Sonne auch aus. Der Probelauf ist fertig" : `Der Probelauf läuft noch ${noch > 0 ? noch === 1 ? "einen Tag" : `${noch} Tage` : "bis zu genug Sonnentagen"}`;
    const frei = an || (p.fertig && wind);
    return html`<label class=${an ? "an" : ""}><input type="radio" name="stufe" .checked=${an} ?disabled=${!this.admin || this.tut || !frei} @change=${async (e: any) => {
      if (await frage("Fährt sie sonst noch jemand aus?", "Schalte vorher jede Regel in Home Assistant oder in der Integration ab, die deine Markise ausfährt. Sonst arbeiten beide gegeneinander. Einfahren dürfen beide.", "Nur noch der Server")) this.setze(m.platz, { stufe: "beschatten", allein: true }, "Der Server beschattet jetzt");
      else { e.target.checked = false; const alt = this.querySelectorAll<HTMLInputElement>("input[name=stufe]")[schuetzt(m) ? 1 : 0]; alt.checked = true; alt.focus(); } }}><span><b>Schützen und beschatten</b><span class="mm">${text}</span></span></label>
      ${!this.admin || an || p.an ? nothing : html`<button class="b voll" @click=${weg(wind ? "markise/sonne/" + m.platz : "markise/platz/wind")}>${wind ? "Probelauf einrichten" : "Windmesser auswählen"}</button>`}`;
  }
  private deineHand(m: any) {
    if (m.stufe !== "beschatten" || !m.hand) return nothing;
    return html`<section class="k"><div class="r">${glas("person", "", 42)}<div class="w1"><b>Du hast übernommen</b><span class="mm">Bis morgen um 5 Uhr fährt der Server nicht für den Schatten. Er schützt weiter.</span></div></div>${this.wer.rolle === "admin" ? html`<button class="b voll" style="margin-top:12px" ?disabled=${this.tut} @click=${() => this.setze(m.platz, { weiter: true }, "Der Server beschattet wieder")}>Server wieder beschatten lassen</button>` : nothing}</section>`;
  }
  private probelauf(m: any) {
    const p = m.probelauf;
    if (!p.an || m.stufe === "beschatten") return nothing;
    const tag = (t: string) => { const d = new Date(t + "T12:00"), h = new Date(); return d.toDateString() === h.toDateString() ? "Heute" : d.toLocaleDateString("de", { weekday: "short", day: "numeric", month: "numeric" }); }, spanne = (l: any[]) => l.map(([a, b]) => b ? `${uhr(a)} bis ${uhr(b)}` : `ab ${uhr(a)}`).join(", ");
    return html`<section class="k spaet"><h2>${p.fertig ? "Probelauf, fertig" : `Probelauf, ${p.tage} von ${p.von} Tagen`}</h2><p class="m">Er schreibt nur auf, was er für den Schatten getan hätte.${p.fertig ? " Passt es, wähle oben „Schützen und beschatten“." : p.sonne < p.braucht ? ` Dazu braucht er ${p.braucht} Tage mit Sonne, bisher ${p.sonne === 1 ? "einer" : p.sonne || "keiner"}.` : ""}</p>
      ${m.stand.drin && m.warum ? html`<p class="mm" style="margin-top:8px"><b>Gerade nicht:</b> ${m.warum}.</p>` : nothing}
      ${p.liste.map((x: any) => html`<div class="z">${glas("sonne", "", 36)}<div class="w1"><b>${tag(x.tag)}</b><span class="mm">Er: ${spanne(x.er)}${x.er.at(-1)?.[2] ? ` (${x.er.at(-1)[2]})` : ""}</span><span class="mm">Du: ${x.du.length ? spanne(x.du) : "nicht draußen"}</span></div></div>`)}
      ${this.admin ? html`<button class="b voll" style="margin-top:10px" @click=${weg("markise/sonne/" + m.platz)}>Sonne einstellen</button>` : nothing}</section>`;
  }

  // ---- Sonne auf der Terrasse
  private sonne(m: any) {
    const fest = !this.admin || this.tut, s = (d: object, t = "Gespeichert") => this.setze(m.platz, d, t), wahl = (titel: string, u: string, n: string, w: [number, string][]) => html`<label class="schalter"><span><b>${titel}</b><span class="mm">${u}</span></span><select ?disabled=${fest} @change=${(e: any) => s({ [n]: +e.target.value })}>${w.map(([v, t]) => html`<option value=${v} ?selected=${v === m[n]}>${t}</option>`)}</select></label>`;
    const da = m.richtung >= 0, p = m.probelauf;
    return html`<div class="g2"><section class="k"><h2>Wohin zeigt deine Terrasse?</h2><p class="m" style="margin-bottom:12px">Stell dich mit dem Rücken zur Hauswand. Wohin schaust du? Der Kompass im Handy hilft.</p>
        <div class="rose" role="radiogroup" aria-label="Richtung">${[7, 0, 1, 6, -1, 2, 5, 4, 3].map((i) => i < 0 ? html`<span class="mitte">${glas("sonne", "", 46)}</span>` : html`<button class="b ${m.richtung === i * 45 ? "h" : ""}" role="radio" aria-checked=${m.richtung === i * 45} aria-label=${RICHTUNG[i]} ?disabled=${fest} @click=${() => s({ richtung: i * 45 })}>${KURZ[i]}</button>`)}</div>
        <p class="satz" role="status">${!da ? "Tippe eine Richtung an." : m.sonne.length ? html`Nach ${RICHTUNG[m.richtung / 45]}. Heute scheint die Sonne dort von <b>${von_bis(m.sonne)}</b>, wenn der Himmel klar ist.` : `Nach ${RICHTUNG[m.richtung / 45]}. Heute kommt die Sonne dort nicht hin.`}</p></section>
      <div class="stapel"><section class="k"><h2>Wann er ausfährt</h2>${wahl("Steht etwas im Weg?", "Haus, Hecke oder Bäume gegenüber", "hoehe", [[5, "nein"], [15, "wenig"], [25, "deutlich"], [35, "sehr viel"]])}${wahl("Erst ab", "im Kalten ist Sonne willkommen", "warm", [5, 10, 15, 18, 20, 22, 25].map((v) => [v, `${v} °C`]))}${m.stand.stellung ? wahl("So weit", "ausfahren", "weit", [30, 40, 50, 60, 70, 80, 90, 100].map((v) => [v, v === 100 ? "ganz" : `${v} %`])) : nothing}
          <p class="mm" style="margin-top:10px">Außerdem muss es ruhig sein: Böen höchstens ${Math.round(m.grenze * .75)} km/h, jetzt und in der nächsten Stunde, und kein Regen in Sicht. Ist die Sonne weg, fährt er sie wieder ein.</p></section>
        ${m.stufe === "beschatten" ? html`<button class="b voll" @click=${weg("markise")}>Fertig</button>` : p.an ? html`<button class="b voll" @click=${weg("markise")}>Zurück zur Markise</button><button class="b voll" ?disabled=${fest} @click=${async () => { if (await frage("Von vorn beginnen?", "Die Aufzeichnungen dieses Probelaufs werden gelöscht.", "Von vorn", { rot: true })) s({ probelauf: true }, "Der Probelauf beginnt neu"); }}>Probelauf von vorn beginnen</button>`
          : html`<section class="k"><h2>Probelauf</h2><p class="m">Der Server schaut ${p.von} Tage lang zu und schreibt auf, wann er ausgefahren wäre. Er bewegt dabei nichts. Danach entscheidest du.</p><button class="b h voll" style="margin-top:12px" ?disabled=${fest || !da} @click=${async () => { if (await s({ probelauf: true }, "Der Probelauf läuft")) geh("markise"); }}>Probelauf starten</button></section>`}</div></div>`;
  }
  private verlauf(m: any) {
    const name = (f: any) => f.ziel === 0 ? "Eingefahren" : f.ziel === 100 ? "Ausgefahren" : `Auf ${f.ziel} % gefahren`;
    const zusatz: Record<string, string> = { laeuft: "fährt gerade", fehlt: "nicht angekommen", gestoppt: "unterwegs angehalten", abgebrochen: "abgebrochen", offen: "ohne Rückmeldung" };
    return html`<section class="k spaet"><h2>Was sie getan hat</h2>${m.verlauf.length ? m.verlauf.slice(0, 6).map((f: any) => { const s = f.wer === "Server", g = s ? f.grund : f.wer === "Hand" ? "am Schalter oder in Home Assistant" : `von ${f.wer}`;
      return html`<div class="z">${glas(f.stand === "fehlt" ? "achtung" : f.art === "schatten" ? "sonne" : s ? "schild" : "person", f.stand === "fehlt" ? ORANGE : s ? GRUEN : "", 36)}<div class="w1"><b>${name(f)}${zusatz[f.stand] ? html`<span class="mm">${zusatz[f.stand]}${f.text ? `: ${f.text}` : ""}</span>` : nothing}</b><span class="mm">${wann(f.zeit)}${g ? ` · ${g}` : ""}</span></div></div>`; }) : html`<p class="m">Noch nichts. Hier steht jede Fahrt mit ihrem Grund.</p>`}</section>`;
  }

  // ---- Fahrprobe
  private fahrprobe(m: any) {
    const x: Probe = this.probe && this.probe.p === m.platz ? this.probe : { p: m.platz, was: "open", schritt: "start" }, hart = m.gruende.find((g: any) => g.hart);
    const los = () => this.tue(async () => { const r = await ruf(`markise/${m.platz}/probe`, { was: x.was }); this.probe = { ...x, schritt: "frage", angehalten: r.angehalten }; });
    const sah = (was: string) => this.tue(async () => {
      const r = await ruf(`markise/${m.platz}/probe`, { sah: was });
      if (r.fertig) { this.probe = null; await this.lade(); sag("Die Richtung stimmt jetzt"); geh("markise/grenzen/" + m.platz); }
      else this.probe = r.naechste ? { p: m.platz, was: r.naechste, schritt: "start" } : { p: m.platz, was: "open", schritt: "nichts" };
    });
    return html`<div class="schmal stapel"><section class="k held marke">${szene(x.schritt === "frage" ? 18 : 4)}<div class="heldtext"><p class="hallo">${x.schritt === "frage" ? "Was ist passiert?" : x.schritt === "nichts" ? "Sie hat sich nicht bewegt" : x.was === "close" ? "Jetzt in die andere Richtung" : "Stell dich so hin, dass du sie siehst"}</p>
      <p class="satz">${x.schritt === "frage" ? x.angehalten ? "Der Server hat sie kurz fahren lassen und angehalten." : "Dein Antrieb kennt kein Anhalten. Er fährt ganz durch." : x.schritt === "nichts" ? "Bewege sie einmal in Home Assistant. Geht es dort auch nicht, liegt es am Antrieb oder an seiner Verbindung." : m.stand.halt ? "Der Server fährt sie zwei Sekunden lang und hält dann an." : "Der Server fährt sie einmal. Dein Antrieb kennt kein Anhalten, also fährt sie ganz durch."}</p></div></section>
      ${x.schritt === "frage" ? html`<section class="k stapel"><button class="b h voll" ?disabled=${this.tut} @click=${() => sah("raus")}>Sie kam heraus</button><button class="b voll" ?disabled=${this.tut} @click=${() => sah("rein")}>Sie fuhr hinein</button><button class="b voll" ?disabled=${this.tut} @click=${() => sah("nichts")}>Nichts hat sich bewegt</button></section>`
        : html`<section class="k"><p class="m">Halte den Platz unter der Markise frei. Manche Antriebe zählen andersherum. Nach der Probe weiß der Server, wo „ein“ ist.</p>${hart ? html`<p class="fehler" style="margin-top:10px">Gerade nicht: ${hart.text}.</p>` : !m.stand.da ? html`<p class="fehler" style="margin-top:10px">Der Antrieb antwortet gerade nicht.</p>` : nothing}
          <button class="b h voll" style="margin-top:12px" ?disabled=${this.tut || !!hart || !m.stand.da} @click=${los}>${this.tut ? "Sie fährt …" : x.schritt === "nichts" ? "Noch einmal versuchen" : "Kurz fahren"}</button></section>`}</div>`;
  }

  // ---- Grenzen
  private grenzen(m: any) {
    const fest = !this.admin || this.tut, r = m.regeln, k = this.d.lage.klassen, alle = [20, 25, 28, 30, 33, 38, 42, 45, 49, 55, 60]; if (!alle.includes(m.grenze)) alle.push(m.grenze);
    const w = (v: string, t: string) => html`<label class=${m.klasse === v ? "an" : ""}><input type="radio" name="klasse" .checked=${m.klasse === v} ?disabled=${fest} @change=${() => this.setze(m.platz, { klasse: v })}><span><b>${t}</b><span class="mm">${v === "?" ? `vorerst ab ${k[v]} km/h, bitte nachsehen` : `fährt ein ab ${k[v]} km/h`}</span></span></label>`;
    return html`<div class="g2"><section class="k"><h2>Was verträgt deine Markise?</h2><p class="m" style="margin-bottom:12px">Die Windklasse steht auf dem Typenschild oder in der Anleitung.</p>
        <div class="wahlz" role="radiogroup" aria-label="Windklasse">${w("0", "Klasse 0")}${w("1", "Klasse 1")}${w("2", "Klasse 2")}${w("3", "Klasse 3")}${w("?", "Weiß ich nicht")}</div>
        <label class="schalter" style="margin-top:8px"><span><b>Eigene Grenze</b><span class="mm">Böen, ab denen sie einfährt</span></span><select ?disabled=${fest} @change=${(e: any) => this.setze(m.platz, { grenze: +e.target.value })}>${alle.sort((a, b) => a - b).map((v) => html`<option value=${v} ?selected=${v === m.grenze}>${v} km/h</option>`)}</select></label></section>
      <div class="stapel"><section class="k"><h2>Außerdem einfahren</h2>${schalter("Bei Regen", "sobald es bei dir ankommt", r.regen, (v) => this.setze(m.platz, { regen: v }), fest, true)}${schalter("Bei Gewitter", "eine Stunde vorher", r.gewitter, (v) => this.setze(m.platz, { gewitter: v }), fest)}${schalter("Am Abend", "bei Sonnenuntergang", r.abend, (v) => this.setze(m.platz, { abend: v }), fest)}</section>
        <section class="k"><h2>Wann er bei Wind fährt</h2><p class="m">Sofort, wenn eine Böe die Grenze erreicht. Kündigt die Vorhersage solche Böen an, fährt sie ${this.d.lage.wind?.eigen ? "eine halbe Stunde" : "eine Stunde"} vorher ein.${this.d.lage.wind?.eigen ? "" : " Mit einem eigenen Windmesser reicht eine halbe Stunde."}</p></section>
        ${m.stufe === "knoepfe" ? html`<button class="b h voll" ?disabled=${fest} @click=${async () => { if (await this.setze(m.platz, { stufe: "schuetzen" }, "Der Server schützt sie jetzt")) geh("markise"); }}>${linie("schild")}Jetzt schützen</button><button class="b voll" @click=${weg("markise")}>Erst einmal nur Knöpfe</button>` : html`<button class="b voll" @click=${weg("markise")}>Fertig</button>`}
        <button class="b voll" @click=${weg("markise/probe/" + m.platz)}>Fahrprobe wiederholen</button></div></div>`;
  }
  // ---- Wenn der Server ausfällt
  private notfallKarte(m: any) {
    const n = this.d.lage.notfall;
    if (!this.admin || !schuetzt(m)) return nothing;
    const [b, f, t, u]: [Symbol, string, string, string] = n.art === "laeuft" ? ["ok", GRUEN, "Notfall ist abgesichert", "Fällt der Server aus, fährt Home Assistant sie ein"] : n.art === "fehlt" ? ["schild", BLAU, "Und wenn der Server ausfällt?", "Eine Automation in Home Assistant fährt sie dann ein"]
      : n.art === "unbekannt" ? ["uhr", GRAU, "Notfall", "gerade nicht zu sehen"] : ["achtung", ORANGE, "Notfall-Automation prüfen", { aus: "Sie ist in Home Assistant ausgeschaltet", blind: "Sie erreicht den Server nicht", alt: "Sie passt nicht mehr zu deinen Einstellungen" }[n.art as string] ?? ""];
    return html`<a class="k karte spaet" href="/markise/notfall" @click=${weg("markise/notfall")}>${glas(b, f, 42)}<div class="w1"><b>${t}</b><span class="mm">${u}</span></div>${linie("vor", 18)}</a>`;
  }
  private notfall() {
    const n = this.d.lage.notfall, x = this.datei, zeile = "homeassistant:\n  packages:\n    strom_waerme: !include strom_waerme_notfall.yaml";
    const kopiere = async (t: string) => { try { await navigator.clipboard.writeText(t); sag("Kopiert"); } catch { sag("Kopieren geht hier nicht. Markiere den Text von Hand."); } };
    const sicher = window.isSecureContext;      // nur dann darf eine Seite in die Zwischenablage schreiben
    const wort: Record<string, [Symbol, string, string, string]> = { laeuft: ["ok", GRUEN, "Sie wacht", "Die Automation ist da, eingeschaltet und erreicht den Server."], fehlt: ["uhr", GRAU, "Noch nicht eingerichtet", "Home Assistant kennt die Automation noch nicht."], aus: ["achtung", ORANGE, "Sie ist ausgeschaltet", "Schalte „Markise Notfall“ in Home Assistant unter Automationen wieder ein."],
      blind: ["achtung", ORANGE, "Sie erreicht den Server nicht", "Prüfe die Adresse, hole die Datei neu und ersetze sie. Solange fährt sie die Markise nach zehn Minuten ein."], alt: ["achtung", ORANGE, "Sie passt nicht mehr", "An deinen Markisen hat sich etwas geändert. Hole die Datei neu und ersetze sie."], unbekannt: ["uhr", GRAU, "Gerade nicht zu sehen", "Home Assistant ist nicht verbunden."] };
    const [b, f, t, u] = wort[n.art];
    return html`<div class="g2"><div class="stapel"><section class="k"><div class="r">${glas(b, f, 46)}<div class="w1"><h3>${t}</h3><p class="m">${u}</p></div></div></section>
        <section class="k"><h2>Was sie tut</h2><p class="m">Ist der Server aus, kann er nichts mehr schützen. Diese Automation läuft deshalb in Home Assistant. Antwortet der Server zehn Minuten lang nicht, fährt sie deine Markise ein, auch bei schönem Wetter. Nach einer halben Stunde lässt sie dich wieder selbst fahren.</p><p class="m" style="margin-top:8px">Einen Neustart oder ein Update merkt sie nicht, das dauert nur kurz.</p></section>
        <form class="k" @submit=${(e: Event) => { e.preventDefault(); const a = new FormData(e.target as HTMLFormElement).get("adresse"); this.tue(async () => { this.datei = await ruf("markise/notfall", { adresse: a }); await this.lade(); }); }}><h2>1. Datei erstellen</h2><label class="feld">Adresse dieses Servers<input name="adresse" required maxlength="200" autocapitalize="off" autocomplete="off" spellcheck="false" .value=${n.adresse || location.origin}><span class="mm">So muss Home Assistant ihn erreichen. Eine Adresse mit Zahlen ist sicherer als eine mit „.local“.</span></label>
          <button class="b h voll" ?disabled=${this.tut || !n.moeglich}>Datei erstellen</button>${n.moeglich ? nothing : html`<p class="mm">Schalte zuerst bei deiner Markise „Schützen“ ein.</p>`}</form></div>
      <div class="stapel">${x ? html`<section class="k"><h2>${x.datei}</h2><div class="r um"><button class="b h" @click=${() => { const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([x.inhalt], { type: "text/yaml" })); a.download = x.datei; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 5000); }}>${linie("runter")}Speichern</button>${sicher ? html`<button class="b" @click=${() => kopiere(x.inhalt)}>Kopieren</button>` : nothing}</div><pre style="margin-top:12px" tabindex="0">${x.inhalt}</pre></section>` : nothing}
        <section class="k"><h2>2. In Home Assistant eintragen</h2><ol class="folge"><li>Lege die Datei neben deine <b>configuration.yaml</b>. Das geht zum Beispiel mit der App „File editor“ oder „Studio Code Server“.</li><li>Trage in der configuration.yaml diese Zeilen ein:<pre style="margin:8px 0" tabindex="0">${zeile}</pre>Gibt es <b>homeassistant:</b> dort schon, ergänze nur die Zeilen darunter. Gibt es auch <b>packages:</b>, dann nur die letzte.</li><li>Öffne „Entwicklerwerkzeuge“, prüfe die Konfiguration und starte Home Assistant neu.</li></ol></section>
        <section class="k"><h2>3. Einmal ausprobieren</h2><p class="m">Nach ein bis zwei Minuten steht oben „Sie wacht“. Fahre die Markise dann aus, öffne in Home Assistant die Automation „Markise Notfall“ und führe sie dort von Hand aus. Sie muss einfahren.</p></section></div></div>`;
  }
  private plaetze() {
    const l = this.d.plaetze, mehr = l.filter((x: any) => x.mehr), frei = mehr.find((x: any) => !x.inhalt);
    return html`<div class="schmal stapel">${l.filter((x: any) => !x.mehr || x.inhalt).map((x: any) => platzKarte("markise", x))}
      ${frei ? html`<button class="b voll" @click=${weg("markise/platz/" + frei.id)}>${linie("plus")}Weitere Markise</button>` : nothing}
      <p class="mm mitte">Der Server bewegt nur, was hier als Markise sitzt. Tore und Türen nimmt er nicht an.</p></div>`;
  }
}
customElements.define("sw-markise", Markise);

/** Am Wandtablet: wo sie steht, und einfahren mit einem Tipp. */
export function markisenWand(s: Seite, d: any) {
  const m = d?.bereit ? d.lage.liste.filter((x: any) => x.probe).sort((a: any, b: any) => +b.not - +a.not || +draussen(b) - +draussen(a))[0] : null;
  if (!m) return nothing;
  return html`<section class="k wandmarkise ${m.not ? "not" : ""}"><a class="blank r w1" href="/markise" @click=${weg("markise")}>${glas("markise", m.stand.da ? "" : GRAU, 46)}<div class="w1"><b>${m.titel}</b><span class="mm">${m.satz}</span></div></a>
    ${m.stand.da && m.stand.drin !== true ? html`<button class="b h" ?disabled=${s.tut} @click=${() => fahr(s, m, 0)}>Einfahren</button>` : nothing}</section>`;
}

/** Kleine Karte für die Startseite. */
export function markisenKarte(d: any) {
  if (!d?.bereit || !d.lage.liste.some((m: any) => m.probe)) return nothing;
  return html`<section class="k"><h2>Markise</h2>${d.lage.liste.filter((m: any) => m.probe).map((m: any) => html`<a class="z" href="/markise" @click=${weg("markise")}>${glas("markise", m.stand.da ? "" : GRAU, 40)}<div class="w1"><b>${m.titel}</b><span class="mm">${d.lage.liste.length > 1 ? m.name + ". " : ""}${m.satz}</span></div>${linie("vor", 18)}</a>`)}</section>`;
}
