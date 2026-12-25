import { LitElement, html, nothing, type TemplateResult } from "lit";
import { ruf, sag, geh, trenne, type Stand, type Wer } from "./kern.js";
import { glas, geraeteBild, linie, type Symbol } from "./symbole.js";

export type { TemplateResult };
export { html, nothing, glas, geraeteBild, linie, geh, ruf, sag };

/** Gemeinsame Grundlage aller Seiten: lädt Daten, hört auf Änderungen und zeigt Fehler. */
export abstract class Seite extends LitElement {
  static properties = { stand: { attribute: false }, teil: {}, d: { state: true }, fehler: { state: true }, tut: { state: true } };
  declare stand: Stand; declare teil: string; declare d: any; declare fehler: string; declare tut: boolean;
  hoert: string[] = [];
  private horch = (e: Event) => { const w = (e as CustomEvent).detail; if (w === "alles" || this.hoert.includes(w)) this.lade(); };
  constructor() { super(); this.fehler = ""; this.tut = false; this.teil = ""; }
  createRenderRoot() { return this; }
  connectedCallback() { super.connectedCallback(); addEventListener("sw-neu", this.horch); this.lade(); }
  disconnectedCallback() { super.disconnectedCallback(); removeEventListener("sw-neu", this.horch); }
  willUpdate(c: Map<PropertyKey, unknown>) { if (c.has("teil") && this.d) this.lade(); }
  get wer(): Wer { return this.stand.wer!; }
  get admin() { return this.wer?.rolle === "admin"; }
  async hole(): Promise<any> { return {}; }
  private ladefehler = false;        // ein Nachladen im Hintergrund löscht nie die Meldung einer Aktion
  async lade() { try { this.d = await this.hole(); if (this.ladefehler) this.fehler = ""; this.ladefehler = false; } catch (e) { this.fehler = (e as Error).message; this.ladefehler = true; } }
  /** Eine Aktion ausführen, dabei Knöpfe sperren. */
  async tue(f: () => Promise<unknown>, text = "") {
    if (this.tut) return false;
    this.tut = true; this.fehler = "";
    try { await f(); if (text) sag(text); return true; } catch (e) { this.fehler = (e as Error).message; return false; } finally { this.tut = false; }
  }
  abstract inhalt(): TemplateResult;
  render() {
    return html`${this.fehler ? html`<div class="k" style="margin-bottom:14px" role="alert"><p class="fehler">${this.fehler}</p></div>` : nothing}
      ${this.d ? this.inhalt() : this.fehler ? nothing : html`<p class="m" role="status">Lädt …</p>`}`;
  }
}

export const zeile = (i: Symbol, farbe: string, titel: unknown, text: unknown, rechts: unknown = nothing) =>
  html`<div class="z">${glas(i, farbe, 36)}<div class="w1"><b>${titel}</b><span class="mm">${text}</span></div>${rechts}</div>`;
export const chip = (t: unknown, farbe = "var(--gut)") => html`<span class="c"><i style="background:${farbe}"></i>${t}</span>`;
export const weg = (ziel: string) => (e: Event) => { e.preventDefault(); geh(ziel); };
export const schalter = (titel: string, text: string, an: boolean, f: (v: boolean) => void, fest = false, erst = false) =>
  html`<label class="schalter ${erst ? "erst" : ""}"><span><b>${titel}</b><span class="mm">${text}</span></span><input type="checkbox" role="switch" .checked=${an} ?disabled=${fest} @change=${(e: any) => f(e.target.checked)}></label>`;
export const auswahl = (titel: string, wert: string, werte: [string, string][], f: (v: string) => void, fest = false, erst = false) =>
  html`<label class="schalter ${erst ? "erst" : ""}"><span><b>${titel}</b></span><select ?disabled=${fest} @change=${(e: any) => f(e.target.value)}>${werte.map(([v, t]) => html`<option value=${v} ?selected=${v === wert}>${t}</option>`)}</select></label>`;

/** Rückfrage im eigenen Fenster. Mit Eingabefeld gibt sie den Text zurück. */
export function frage(titel: string, text: string, knopf: string, x: { rot?: boolean; feld?: string; typ?: string } = {}): Promise<string | null> {
  return new Promise((ok) => {
    const d = document.createElement("dialog"), el = (t: string, k = "", s = "") => { const e = document.createElement(t); e.className = k; e.textContent = s; return e; };
    const f = document.createElement("form"); f.method = "dialog"; f.className = "k";
    const h = el("h1", "", titel); h.id = "ft"; d.setAttribute("aria-labelledby", "ft");
    f.append(h, el("p", "m", text));
    let feld: HTMLInputElement | null = null;
    if (x.feld) { const l = el("label", "feld", x.feld); feld = document.createElement("input"); feld.type = x.typ ?? "text"; feld.required = true; feld.autocomplete = "off"; l.append(feld); f.append(l); }
    const r = el("div", "r um"), ja = el("button", "b " + (x.rot ? "rot" : "h"), knopf) as HTMLButtonElement, nein = el("button", "b", "Abbrechen") as HTMLButtonElement;
    ja.value = "ja"; nein.type = "button"; nein.onclick = () => d.close("");
    r.append(ja, nein); f.append(r); d.append(f); document.body.append(d);
    d.onclose = () => { d.remove(); ok(d.returnValue === "ja" ? feld?.value ?? "ja" : null); };
    d.showModal();
  });
}

export async function abmelden(wer: Wer) {
  if (wer.rolle === "tablet" && !(await frage("Tablet trennen?", "Danach braucht es einen neuen Code vom Admin.", "Trennen", { rot: true }))) return;
  await ruf("abmelden", {}); trenne(); geh("heute", true); dispatchEvent(new Event("sw-abgemeldet"));
}
