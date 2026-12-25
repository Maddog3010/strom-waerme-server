// Was gerade deine Aufmerksamkeit braucht. Eine Liste für die Startseite, die Glocke und den Zähler, damit alle drei dasselbe sagen.
import { html, nothing, glas, linie, geh, ruf, sag, type TemplateResult } from "./basis.js";
import { wann, type Stand } from "./kern.js";
import { GBILD, STUFE, zeitraum, neuigkeiten } from "./wetter.js";
import { uhr } from "./diagramm.js";
import type { HdName } from "./hd.js";
import type { Symbol } from "./symbole.js";

export interface Hinweis { id: string; stufe: number; farbe: string; bild: Symbol | HdName; bf?: string; titel: string; text: string; art: string; lang?: unknown; knopf?: TemplateResult; ziel?: string }
const ORANGE = "#fb923c", GRUEN = "#34d399", BLAU = "#60a5fa", GRAU = "#94a3b8";
const STROM: Record<string, [Symbol | HdName, string, string]> = { anlage: ["dach", ORANGE, "Energie"], uebrig: ["energyMix", GRUEN, "Tipp"], mehr: ["haus", ORANGE, "Energie"], quellen: ["achtung", ORANGE, "Energie"] };

export function hinweise(w: any, e: any, stand: Stand, m: any = null, ro: any = null): Hinweis[] {
  const r: Hinweis[] = [], admin = stand.wer?.rolle === "admin";
  if (w?.bereit) {
    const { alt, liste } = neuigkeiten(w, true);
    for (const { g: x, m } of liste) if (x) {
      const s = x.jetzt || x.stufe;
      r.push({ id: "g" + x.art + x.titel, stufe: 10 + Math.max(s, x.spaeter?.stufe ?? 0), farbe: STUFE[Math.max(s, x.spaeter?.stufe ?? 0)][1], bild: GBILD[x.art] ?? "achtung", bf: STUFE[s][1], titel: x.titel, art: `${STUFE[s][0]}, Stufe ${s}`, ziel: "wetter",
        text: `${zeitraum(x)}${x.spaeter ? `, ab ${uhr(x.spaeter.ab)} Uhr Stufe ${x.spaeter.stufe}: ${x.spaeter.titel}` : ""}${x.eigen ? " · eigene Warnung" : ""}`,
        lang: html`${x.gruende.map((t: string) => html`<p>${t}</p>`)}${x.amtlich.map((a: any) => html`<p>${x.amtlich.length > 1 ? html`<b>${a.titel}, ${zeitraum(a)}.</b> ` : nothing}${a.text}</p>${a.rat ? html`<p><b>Was tun?</b> ${a.rat}</p>` : nothing}`)}` });
    } else r.push({ id: "m" + m.titel + m.ab, stufe: 10 + m.stufe, farbe: STUFE[m.stufe][1], bild: "achtung", bf: STUFE[m.stufe][1], titel: m.titel, art: ["", "Hinweis", "Warnung", "Gefahr", "Extreme Gefahr"][m.stufe], text: `${m.von} · ${zeitraum(m)}`, ziel: "wetter", lang: html`${m.text || "Einzelheiten fehlen gerade."}${m.rat ? html`<p><b>Was tun?</b> ${m.rat}</p>` : nothing}` });
    for (const o of w.melden?.offen ?? []) r.push({ id: "o" + o.nr, stufe: 20, farbe: ORANGE, bild: "ton", titel: o.titel, text: "Er erinnert, bis jemand bestätigt.", art: "Erinnerung", knopf: html`<button class="b h" @click=${async (ev: any) => { const b = ev.currentTarget; b.disabled = true; try { await ruf("melden/verstanden", { nr: o.nr }); } catch (x) { sag((x as Error).message); b.disabled = false; } }}>Verstanden</button>` });
    for (const q of alt) if (q.fehler) r.push({ id: "q" + q.name, stufe: 9, farbe: ORANGE, bild: "uhr", bf: ORANGE, titel: `${q.name} antwortet nicht`, text: q.zeit ? `Stand ${wann(q.zeit)}. Neuere Warnungen können fehlen.` : "Ob eine amtliche Warnung gilt, ist gerade unbekannt.", art: "Wetter", ziel: admin ? "verbindungen" : undefined });
  }
  if (e?.bereit) {
    for (const x of e.auffaellig ?? []) { const [b, f, a] = STROM[x.art] ?? STROM.quellen; r.push({ id: "s" + x.titel + x.text, stufe: x.art === "uebrig" ? 4 : 8, farbe: f, bild: b, bf: f, titel: x.titel, text: x.text, art: a, ziel: "energie" }); }
    if (admin) for (const f of e.fragen ?? []) r.push({ id: "f" + f.id, stufe: 5, farbe: BLAU, bild: "energyMix", titel: "Eine kurze Frage", text: `Bei ${f.name} ist noch etwas offen.`, art: "Energie", ziel: "energie" });
  }
  for (const x of m?.liste ?? []) {
    const n = x.naechste, g = x.gruende.find((y: any) => y.hart), mehr = m.liste.length > 1 ? x.name : "Markise";
    if (x.not) r.push({ id: "mk" + x.platz, stufe: 25, farbe: "#f87171", bild: "markise", titel: x.titel, text: x.satz, art: mehr, ziel: "markise" });
    else if (x.probe && x.stand.drin === false && !g && n?.hart && n.los < Date.now() / 1000 + 3 * 3600) r.push({ id: "mw" + x.platz, stufe: 7, farbe: ORANGE, bild: "wind", titel: `${n.was} ab ${uhr(n.ab)}`, text: x.stufe !== "knoepfe" ? `Der Server fährt sie um ${uhr(n.los)} ein.` : "Fahre sie bitte vorher ein.", art: mehr, ziel: "markise" });
    else if (!x.probe && admin) r.push({ id: "mp" + x.platz, stufe: 5, farbe: BLAU, bild: "markise", titel: "Es fehlt noch die Fahrprobe", text: `${x.name} ist noch nicht geschützt.`, art: "Markise", ziel: "markise/probe/" + x.platz });
  }
  const ohne = (ro?.liste ?? []).filter((x: any) => !x.probe), weg = (ro?.liste ?? []).filter((x: any) => x.probe && x.verlauf[0]?.stand === "fehlt" && x.verlauf[0].zeit > Date.now() / 1000 - 43200);
  if (ohne.length && admin) r.push({ id: "rp" + ohne.length, stufe: 5, farbe: BLAU, bild: "rollo", titel: "Es fehlt noch die Fahrprobe", text: `${ohne.length === 1 ? ohne[0].name : `${ohne.length} Rollläden`}. Vorher fährt der Server nichts.`, art: "Rollläden", ziel: "beschattung/probe" });
  for (const x of weg) r.push({ id: "rf" + x.id + x.verlauf[0].zeit, stufe: 8, farbe: ORANGE, bild: "rollo", bf: ORANGE, titel: "Rollladen nicht angekommen", text: `${x.name}, ${wann(x.verlauf[0].zeit)}. Bitte sieh nach.`, art: "Rollläden", ziel: "beschattung/r/" + x.id });
  if (stand.antworten) r.push({ id: "t", stufe: 3, farbe: BLAU, bild: "brief", titel: "Neue Antwort", text: "auf dein Ticket", art: "Hilfe", ziel: "tickets" });
  if (stand.update && admin) r.push({ id: "u", stufe: 2, farbe: GRUEN, bild: "runter", titel: "Update liegt bereit", text: "geladen und geprüft", art: "Server", ziel: "updates" });
  return r.sort((a, b) => b.stufe - a.stufe);
}
/** Wartet eine Quelle noch auf ihre erste Antwort, steht nie „alles in Ordnung“. */
export const unklar = (w: any) => !!w?.bereit && w.quellen.some((q: any) => !q.frisch);

export function hinweisKarte(l: Hinweis[], w: any, wo = "/wetter") {
  return html`<section class="k hinweise"><h2 class="gross-titel">${linie("info", 22)}Hinweise${l.length ? html`<em>${l.length}</em><span>nach Dringlichkeit</span>` : nothing}</h2>
    ${l.map((h) => html`<div class="hz" style="--hf:${h.farbe}">
      ${h.lang ? html`<details><summary><i class="hz-b">${glas(h.bild, h.bf ?? "", 40)}</i><div class="w1"><b>${h.titel}</b><span class="mm">${h.text}</span><small>${h.art}</small></div></summary><div class="lang">${h.lang}</div></details>`
        : html`<div class="r oben"><i class="hz-b">${glas(h.bild, h.bf ?? "", 40)}</i><div class="w1"><b>${h.titel}</b><span class="mm">${h.text}</span><small>${h.art}</small></div></div>`}
      ${h.knopf ?? (h.ziel && !h.lang ? html`<a class="b" href="/${h.ziel}" @click=${(e: Event) => { e.preventDefault(); geh(h.ziel!); }}>Ansehen</a>` : nothing)}</div>`)}
    ${l.length ? nothing : unklar(w) ? html`<div class="r">${glas("uhr", GRAU, 42)}<div class="w1"><b>Warnungen werden abgefragt</b><span class="mm">einen Moment</span></div></div>`
      : html`<div class="r">${glas("ok", GRUEN, 42)}<div class="w1"><b>Alles in Ordnung</b><span class="mm">${w?.bereit ? `Warnungen geprüft ${wann(Math.min(...w.quellen.map((q: any) => q.zeit)))}` : "Gerade gibt es nichts zu tun."}</span></div></div>`}</section>`;
}
