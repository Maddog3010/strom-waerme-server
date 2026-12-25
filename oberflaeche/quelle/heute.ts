// Startseite: Begrüßung, vier Zahlen, der Tag als Bild, Hinweise und die Woche. Gleicher Aufbau wie in der Integration.
import { svg } from "lit";
import { Seite, html, nothing, glas, linie, weg, ruf, type TemplateResult } from "./basis.js";
import { mb, dauer, wann } from "./kern.js";
import { hausBild } from "./wetter.js";
import { siebenTage, wbild, zahl } from "./diagramm.js";
import { kwh, euro, kw } from "./energie.js";
import { geradeAn } from "./verbrauch.js";
import { gruss, datumLang } from "./kopf.js";
import { hinweise, hinweisKarte, unklar } from "./hinweise.js";
import { markisenKarte } from "./markise.js";
import { rolloKarte } from "./beschattung.js";
import type { HdName } from "./hd.js";
import type { Symbol } from "./symbole.js";
const GRUEN = "#34d399", TUERKIS = "#2dd4bf", ORANGE = "#fb923c", BLAU = "#60a5fa", GELB = "#fbbf24", ROT = "#f87171", GRAU = "#94a3b8";

// ---------------------------------------------------------------- Feiertage
function ostern(j: number) { const a = j % 19, b = Math.floor(j / 100), c = j % 100, d = (19 * a + b - Math.floor(b / 4) - Math.floor((b - Math.floor((b + 8) / 25) + 1) / 3) + 15) % 30, e = (32 + 2 * (b % 4) + 2 * Math.floor(c / 4) - d - c % 4) % 7, f = d + e - 7 * Math.floor((a + 11 * d + 22 * e) / 451) + 114; return new Date(j, Math.floor(f / 31) - 1, f % 31 + 1); }
/** Feiertage, die in ganz Deutschland gelten, und die Adventszeit mit brennenden Kerzen. */
export function feiertag(h = new Date()): { t: string; kerzen?: number } | null {
  const j = h.getFullYear(), m = h.getMonth() + 1, d = h.getDate(), o = ostern(j), n = Math.round((+new Date(j, m - 1, d) - +o) / 864e5);
  const t = ({ "1.1": "Neujahr", "1.5": "Tag der Arbeit", "3.10": "Tag der Deutschen Einheit", "31.12": "Silvester" } as Record<string, string>)[`${d}.${m}`] ?? ({ "-2": "Karfreitag", 0: "Ostersonntag", 1: "Ostermontag", 39: "Christi Himmelfahrt", 49: "Pfingstsonntag", 50: "Pfingstmontag" } as Record<string, string>)[n];
  if (t) return { t };
  if (m !== 12 || d > 26) return null;
  const w = new Date(j, 11, 25), vierter = 25 - (w.getDay() || 7), k = [21, 14, 7, 0].filter((x) => d >= vierter - x).length;
  if (d >= 24) return { t: ["Heiligabend", "1. Weihnachtsfeiertag", "2. Weihnachtsfeiertag"][d - 24], kerzen: 4 };
  return k ? { t: `${k}. Advent`, kerzen: k } : null;
}
const kranz = (n: number) => svg`<svg width="34" height="20" viewBox="0 0 58 34" aria-hidden="true"><ellipse cx="29" cy="28" rx="27" ry="6" fill="#2d7a5c"/>${[10, 29, 48].map((x, i) => svg`<circle cx=${x} cy=${i === 1 ? 31 : 29} r="2" fill="#e05a6b"/>`)}${[8, 20, 32, 44].map((x, i) => svg`<rect x=${x} y="14" width="6" height="13" rx="1" fill="#e05a6b" opacity=${i < n ? 1 : .38}/>${i < n ? svg`<ellipse cx=${x + 3} cy="10" rx="2.3" ry="3.7" fill="#f4d58d"/>` : nothing}`)}</svg>`;

// ---------------------------------------------------------------- Kennzahlen
const kennzahl = (b: Symbol | HdName, titel: string, wert: string, ein: string, f: string, u: unknown, lvl: number | null = null) =>
  html`<a class="k kz" href="/energie" @click=${weg("energie")} style="--zf:var(--w-${f})"><span class="r">${glas(b, "", 32, lvl)}<span>${titel}</span></span><b>${wert}${ein ? html`<small>${ein}</small>` : nothing}</b>${u}</a>`;
const unterzeile = (t: string) => html`<span class="mm">${t}</span>`;
function funke(v: number[]) {
  if (v.length < 3) return unterzeile("heute noch ruhig");
  const n = 48, s = v.length > n ? Array.from({ length: n }, (_, i) => v[Math.floor(i * (v.length - 1) / (n - 1))]) : v, h = Math.max(.1, ...s), p = s.map((x, i) => `${(i / (s.length - 1) * 146 + 2).toFixed(1)},${(29 - x / h * 25).toFixed(1)}`).join(" ");
  return svg`<svg class="funke" viewBox="0 0 150 32" preserveAspectRatio="none" aria-hidden="true"><polygon points="2,32 ${p} 148,32"/><polyline points=${p}/></svg>`;
}
function kennzahlen(e: any, tag: any, admin: boolean) {
  if (!e.bereit) return admin ? html`<section class="k leer"><div class="r">${glas("energyMix", "", 44)}<div class="w1"><b>Energie</b><span class="mm">Wähle deinen Stromzähler. Dann stehen hier Sonne, Haus, Akku und Netz.</span></div></div><button class="b h" @click=${weg("energie")}>Einrichten</button></section>` : nothing;
  const l = e.lage, j = l.jetzt, k = (w: number | null) => w == null ? "–" : zahl(Math.abs(w) / 1000, 1), ein = (w: number | null) => w == null ? "" : "kW", n = j.netz ?? 0;
  const eigen = j.last ? Math.round(Math.max(0, Math.min(1, 1 - Math.max(0, n) / j.last)) * 100) : 0;
  return html`<div class="kzreihe" role="group" aria-label="Jetzt">
    ${l.hat_solar ? kennzahl("dach", "Solar jetzt", k(j.erz), ein(j.erz), "sonne", funke((tag?.viertel ?? []).map((q: any) => q.erz))) : nothing}
    ${kennzahl("haus", "Haus", k(j.last), ein(j.last), "info", unterzeile(j.last == null ? "kein Wert" : l.hat_solar || l.hat_speicher ? `${eigen} % aus ${[l.hat_solar && "Solar", l.hat_speicher && "Akku"].filter(Boolean).join(" und ")}` : "braucht gerade"))}
    ${l.hat_speicher ? kennzahl("akku", "Akku", l.ladung != null ? String(l.ladung) : k(j.akku), l.ladung != null ? "%" : ein(j.akku), "gut", unterzeile(l.fehlt.includes("Speicher") ? "kein Wert" : j.akku < -30 ? `lädt ${kw(j.akku)}` : j.akku > 30 ? `gibt ${kw(j.akku)} ab` : "ruht")) : nothing}
    ${kennzahl("netz", "Netz", (n < -30 ? "−" : "") + k(j.netz), ein(j.netz), n < -30 ? "gut" : n > 30 ? "warnung" : "neutral", unterzeile(j.netz == null ? "kein Wert" : n < -30 ? "Einspeisung" : n > 30 ? "Bezug" : "ausgeglichen"))}</div>`;
}

// ---------------------------------------------------------------- Der Tag als Bild
function tagesbild(t: any, l: any, stunden: any[]) {
  const spanne = t.bis - t.von, x = (s: number) => (s - t.von) / spanne * 960, jetzt = Date.now() / 1000, B = 960, H = 56, v = t.viertel as any[], s = t.summe;
  const spur = (b: Symbol | HdName, titel: string, u: string, inhalt: unknown, was: string) => html`<div class="spurname">${glas(b, "", 34)}<div><b>${titel}</b><span class="mm">${u}</span></div></div><div class="spurbild" role="img" aria-label="${titel}: ${was}"><svg viewBox="0 0 ${B} ${H}" preserveAspectRatio="none">${inhalt}${jetzt < t.bis ? svg`<line class="nurlinie" x1=${x(jetzt)} x2=${x(jetzt)} y1="0" y2=${H} vector-effect="non-scaling-stroke"/>` : nothing}</svg></div>`;
  const balken = (ab: number, bis: number, h: number, f: string, o = 1, y = 0) => svg`<rect x=${x(ab) + 1.5} width=${Math.max(1, x(bis) - x(ab) - 3)} y=${H - y - h} height=${h} rx="4" fill=${f} fill-opacity=${o}/>`;
  const r: TemplateResult[] = [];
  if (s.erz > .02 || l.hat_solar) {
    const hoch = Math.max(.5, ...v.map((q) => q.erz)), p = v.map((q) => `${x(q.zeit + 450).toFixed(1)},${(H - 2 - q.erz / hoch * (H - 10)).toFixed(1)}`);
    r.push(spur("sonne", "Sonne", kwh(s.erz), p.length > 1 ? svg`<polygon points="${x(v[0].zeit + 450)},${H} ${p.join(" ")} ${x(v[v.length - 1].zeit + 450)},${H}" fill=${GELB} fill-opacity=".4"/><polyline points=${p.join(" ")} fill="none" stroke=${GELB} stroke-width="3" stroke-linejoin="round" vector-effect="non-scaling-stroke"/>` : nothing, `${kwh(s.erz)} erzeugt`));
  }
  const std: Record<number, any> = {};
  for (const q of v) { const h = Math.floor((q.zeit - t.von) / 3600), a = std[h] ??= { d: 0, a: 0, n: 0 }; a.d += q.direkt / 4; a.a += q.akku_s / 4; a.n += (q.netz + q.akku_n) / 4; }
  const hh = Math.max(.3, ...Object.values(std).map((a: any) => a.d + a.a + a.n));
  r.push(spur("haus", "Haus", kwh(s.last), Object.entries(std).map(([h, a]: any) => { let u = 0; const ab = t.von + h * 3600; return [[a.d, GELB], [a.a, GRUEN], [a.n, ROT]].map(([w, f]: any) => { const g = w / hh * (H - 6), z = g > .6 ? balken(ab, ab + 3600, g, f, .92, u) : nothing; u += g; return z; }); }), `${kwh(s.last)} verbraucht`));
  if (t.preise.length > 1) {
    const st: Record<number, number[]> = {};
    for (const [z, c] of t.preise) (st[Math.floor((z - t.von) / 3600)] ??= []).push(c);
    const m = Object.entries(st).map(([h, c]) => [+h, c.reduce((a, b) => a + b, 0) / c.length]), w = m.map((q) => q[1]), lo = Math.min(...w), hi = Math.max(...w), mitte = w.reduce((a, b) => a + b, 0) / w.length, unten = Math.min(0, lo) + Math.max(0, lo) * .75;
    r.push(spur("price", "Strompreis", hi - lo < .5 ? `${zahl(mitte, 1)} ct` : `${zahl(lo)} bis ${zahl(hi)} ct`, m.map(([h, c]) => { const ab = t.von + h * 3600; return balken(ab, ab + 3600, 5 + (c - unten) / Math.max(.1, hi - unten) * (H - 10), hi - lo < .5 ? GRAU : c <= mitte * .9 ? GRUEN : c >= mitte * 1.1 ? ROT : GRAU, ab + 3600 <= jetzt ? .38 : .92); }), `${zahl(lo)} bis ${zahl(hi)} Cent je Kilowattstunde`));
  }
  const kommt = stunden.filter((q) => q.zeit < t.bis - 1800);
  if (kommt.length > 1) {
    const regen = kommt.reduce((a, q) => a + (q.regen ?? 0), 0), te = kommt.map((q) => q.temp ?? 0), lo = Math.min(...te), hi = Math.max(...te), rm = Math.max(3, ...kommt.map((q) => q.regen ?? 0)), y = (g: number) => H - 14 - (g - lo) / Math.max(4, hi - lo) * (H - 28);
    r.push(spur(wbild(regen >= .1 ? "regen" : "thermo"), "Wetter", `${zahl(lo)} bis ${zahl(hi)} °C, ${regen >= .1 ? `${zahl(regen, regen < 9.95 ? 1 : 0)} mm` : "trocken"}`, svg`${kommt.map((q) => q.regen >= .05 ? balken(q.zeit, q.zeit + 3600, Math.max(3, q.regen / rm * (H - 8)), BLAU, .75) : nothing)}<polyline points=${kommt.map((q) => `${Math.min(B, x(q.zeit)).toFixed(1)},${y(q.temp ?? 0).toFixed(1)}`).join(" ")} fill="none" stroke=${ORANGE} stroke-width="3" stroke-linejoin="round" vector-effect="non-scaling-stroke"/>`, `ab jetzt ${zahl(lo)} bis ${zahl(hi)} Grad, ${regen >= .1 ? `${zahl(regen, 1)} Millimeter Regen` : "trocken"}`));
  }
  const p = Math.max(0, Math.min(100, (jetzt - t.von) / spanne * 100)), h = l.heute;
  return html`<section class="k"><h2>Dein Tag</h2><div class="tagesbild">${r}<div class="skalazeile" aria-hidden="true"><div>${[0, 3, 6, 9, 12, 15, 18, 21, 24].map((n) => html`<span class=${n % 6 ? "nurbreit" : ""} style="left:${n / 24 * 100}%">${String(n).padStart(2, "0")}</span>`)}</div></div>
      <div class="nun" aria-hidden="true"><div><i style="left:${p}%"><span>${new Date().toLocaleTimeString("de", { hour: "numeric", minute: "2-digit" })}</span></i></div></div></div>
    <div class="legende">${s.erz > .02 ? html`<span><i style="background:${GELB}"></i>Sonne</span>` : nothing}${l.hat_speicher ? html`<span><i style="background:${GRUEN}"></i>Akku</span>` : nothing}<span><i style="background:${ROT}"></i>Netz</span></div>
    <div class="r sp um fuss"><span>${h.kosten != null ? html`<b>${euro(h.kosten)}</b> Strom heute` : html`<b>${kwh(h.bezug)}</b> vom Netz`}${l.hat_solar ? ` · ${h.selbst} % selbst versorgt` : ""}</span><a class="mehr" href="/energie" @click=${weg("energie")}>Zu Energie ${linie("vor", 16)}</a></div></section>`;
}

function woche(w: any, solar: boolean) {
  const b = w.balken as any[], wert = (x: any) => solar ? x.erz : x.last, hoch = Math.max(.1, ...b.map(wert)), heute = new Date().toDateString(), s = w.summe, eigen = s.last > .01 ? Math.round(Math.min(1, (s.direkt + s.akku_s) / s.last) * 100) : 0;
  return html`<section class="k"><h2>Diese Woche</h2><div class="woche" role="img" aria-label="${solar ? "Erzeugt" : "Verbraucht"} je Tag, zusammen ${kwh(solar ? s.erz : s.last)}">${b.map((x) => { const d = new Date(x.ab + "T12:00"); return html`<div class=${d.toDateString() === heute ? "jetzt" : ""}>${x.da ? html`<small>${zahl(wert(x), wert(x) < 9.95 ? 1 : 0)}</small>` : nothing}<i style="height:${x.da ? Math.max(4, wert(x) / hoch * 84) : 3}px;${solar ? "" : "--bf:#60a5fa"}" class=${x.da ? "" : "ohne"}></i><span>${d.toLocaleDateString("de", { weekday: "short" }).replace(".", "")}</span></div>`; })}</div>
    <div class="r sp fuss"><span>${solar ? "Sonne" : "Verbrauch"} <b>${kwh(solar ? s.erz : s.last)}</b></span>${solar ? html`<span>Selbst versorgt <b>${eigen} %</b></span>` : nothing}</div></section>`;
}

// ---------------------------------------------------------------- Seite
class Heute extends Seite {
  hoert = ["updates", "sicherungen", "tickets", "verbindungen", "werte", "melden", "markise", "rollo"];
  private bild: any = null; private geholt = 0;
  async hole() {
    const [ueb, w, e, u, m, ro] = await Promise.all([ruf("uebersicht"), ruf("module/wetter"), ruf("module/energie"), ruf("updates"), ruf("module/markise"), ruf("beschattung")]);
    // Der Tag und die Woche ändern sich langsam, einmal in der Minute genügt
    if (e.bereit && Date.now() - this.geholt > 55000) { const [t, wo] = await Promise.all([ruf("energie/tag"), ruf("energie/zeitraum/woche")]); this.bild = { t, wo }; this.geholt = Date.now(); }
    return { ...ueb, w, e, u, m, ro: ro.lage, b: e.bereit ? this.bild : null };
  }
  private held(l: any[], w: any) {
    const f = feiertag(), warn = l.filter((h) => h.stufe >= 12).length, t = w.werte?.temp;
    const rest = l.length - warn, wort = (n: number, a: string, b: string) => n ? `${n} ${n === 1 ? a : b}` : "";
    const stand: [string, string] = warn ? [[wort(warn, "Warnung", "Warnungen"), wort(rest, "Hinweis", "Hinweise")].filter(Boolean).join(", "), "var(--s3)"] : l.length ? [`${l.length} ${l.length === 1 ? "Hinweis" : "Hinweise"}`, "var(--s2)"] : !w.bereit ? ["Noch einzurichten", "var(--bl)"] : unklar(w) ? ["wird geprüft", "var(--ll)"] : ["Alles in Ordnung", "var(--gut)"];
    return html`<section class="k held gruss">${hausBild(w, this.d.e.lage?.hat_solar ?? false)}<div class="heldtext"><div class="r um"><span class="c lage" style="--cc:${stand[1]}"><i></i>${stand[0]}</span>${w.bereit && t ? html`<span class="c nurschmal">${glas(wbild(w.bild), "", 24)}${zahl(t.wert)}° · ${w.text}</span>` : nothing}${f ? html`<span class="c">${f.kerzen ? kranz(f.kerzen) : nothing}${f.t}</span>` : nothing}</div>
      <p class="hallo">${gruss()}, ${this.wer.name}</p>${w.bereit ? html`<p class="satz">${w.satz}</p><p class="m">${datumLang()}</p>` : html`<p class="satz">${this.admin ? "Fang mit dem Wetter an. Du brauchst nur deinen Ort." : "Ein Admin muss zuerst das Wetter einrichten."}</p>${this.admin ? html`<button class="b h" @click=${weg("wetter")}>Wetter einrichten</button>` : nothing}`}</div></section>`;
  }
  inhalt() {
    const d = this.d, { u, b } = d, w = d.w.lage, e = d.e, r = u.ergebnis, zeig = r && r.zeit > u.gesehen && this.admin && (r.zurueck || !r.ok), l = hinweise(w, e.bereit ? e.lage : null, this.stand, d.m.bereit ? d.m.lage : null, d.ro), neu = u.neu && !u.neu.uebersprungen ? u.neu : null;
    return html`<div class="stapel">${this.held(l, w)}<div class="heute"><div class="stapel">${kennzahlen(e, b?.t, this.admin)}
        ${b ? tagesbild(b.t, e.lage, w.stunden ?? []) : nothing}${w.bereit ? siebenTage(w.tage) : nothing}</div>
      <div class="stapel seite">${zeig ? html`<section class="k"><div class="r">${glas("zurueck", ORANGE, 46)}<div class="w1"><b>${r.zurueck && !r.ok ? `Zurück auf ${r.zurueck}` : r.ok ? `Wieder auf ${r.version}` : "Update nicht möglich"}</b><span class="mm">${r.grund ?? "Der Stand von vor dem Update ist wieder da."}</span></div></div>
          <div class="r um" style="margin-top:12px"><button class="b h" @click=${() => this.tue(() => ruf("updates/gesehen", {}).then(() => this.lade()))}>Verstanden</button>${r.ok ? nothing : html`<button class="b" @click=${weg("check/server.update")}>Fehler-Check</button>`}</div></section>` : nothing}
        ${w.bereit || l.length ? hinweisKarte(l, w) : nothing}${markisenKarte(d.m)}${rolloKarte(d.ro)}
        ${w.bereit && d.schritte.length ? html`<section class="k"><h2>Erste Schritte</h2>${d.schritte.map((x: any) => x.fertig ? html`<div class="z">${glas("ok", GRUEN, 36)}<b class="w1 m">${x.titel}</b></div>` : html`<a class="z" href="/${x.ziel}" @click=${weg(x.ziel)}>${glas("kreis", BLAU, 36)}<div class="w1"><b>${x.titel}</b><span class="mm">${x.text}</span></div></a>`)}
          <button class="b" style="margin-top:8px" @click=${() => this.tue(() => ruf("schritte/weg", {}).then(() => this.lade()))}>Ausblenden</button></section>` : nothing}
        ${b ? woche(b.wo, e.lage.hat_solar || b.wo.summe.erz > .05) : nothing}${e.bereit ? geradeAn(e.lage) : nothing}
        <section class="k"><h2>Server</h2><a class="z" href="/updates" @click=${weg("updates")}>${glas(d.abstuerze ? "achtung" : "ok", d.abstuerze ? ORANGE : TUERKIS, 36)}<div class="w1"><b>Version ${d.version}</b><span class="mm">${d.abstuerze ? `${d.abstuerze} Neustarts in 24 Stunden` : `läuft ${dauer(Date.now() / 1000 - d.seit)}`}${neu ? `, ${neu.version} liegt bereit` : ""}</span></div></a>
          <div class="z">${glas("schloss", "", 36)}<div class="w1"><b>Gesichert</b><span class="mm">${d.sicherung ? wann(d.sicherung) : "zum ersten Mal in der kommenden Nacht"}, ${mb(d.frei)} frei</span></div></div></section></div></div></div>`;
  }
}
customElements.define("sw-heute", Heute);
