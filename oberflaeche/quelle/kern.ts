// Verbindung zum Server, Navigation, Gerät-Einstellungen und Messungen.
declare const __VERSION__: string;
export const OBERFLAECHE = __VERSION__;

export interface Wer { id: number; name: string; rolle: "admin" | "familie" | "tablet" }
export interface Stand { eingerichtet: boolean; wer: Wer | null; version: string; laeuft_auf?: string; update?: boolean; antworten?: number; alarm?: any; kanal?: string }

// ---- Anfragen
export class Fehler extends Error { constructor(text: string, public status: number) { super(text); } }
let letzteAntwort = 0;
// Kopfleiste und Seite fragen oft zugleich dasselbe. Eine Abfrage reicht für beide, jede Änderung macht sie ungültig.
const geteilt = new Map<string, Promise<any>>();
export function ruf<T = any>(pfad: string, d?: object, art?: string): Promise<T> {
  if (d || art) { geteilt.clear(); return frag<T>(pfad, d, art).finally(() => geteilt.clear()); }
  if (!/^(module\/(wetter|energie|markise)|beschattung)$/.test(pfad)) return frag<T>(pfad);
  let p = geteilt.get(pfad);
  if (!p) { p = frag<T>(pfad); geteilt.set(pfad, p); const weg = () => setTimeout(() => { if (geteilt.get(pfad) === p) geteilt.delete(pfad); }, 700); p.then(weg, weg); }
  return p.then((j) => ({ ...j }));
}
async function frag<T = any>(pfad: string, d?: object, art?: string): Promise<T> {
  const roh = d instanceof Blob;
  let a: Response;
  try {
    a = await fetch("/api/" + pfad, d || art ? { method: art ?? "POST", headers: roh ? { "content-type": "application/octet-stream" } : { "content-type": "application/json" }, body: roh ? d : JSON.stringify(d ?? {}) } : undefined);
  } catch { throw new Fehler("Der Server ist gerade nicht erreichbar.", 0); }
  letzteAntwort = a.status;
  const j = await a.json().catch(() => ({}));
  if (!a.ok || !j.ok) {
    if (a.status === 401) dispatchEvent(new Event("sw-abgemeldet"));
    throw new Fehler(j.fehler ?? "Der Server ist gerade nicht erreichbar.", a.status);
  }
  return j;
}

// ---- Navigation
export const pfad = () => location.pathname.replace(/^\/|\/$/g, "") || "heute";
export function geh(ziel: string, ersetzen = false) {
  if (ziel === "neu") return location.reload();
  history[ersetzen ? "replaceState" : "pushState"](null, "", "/" + (ziel === "heute" ? "" : ziel));
  dispatchEvent(new Event("sw-weg"));
}
export const sag = (text: string) => dispatchEvent(new CustomEvent("sw-sag", { detail: text }));

// ---- Live-Verbindung
let ws: WebSocket | null = null, pause = 1000, gewollt = false;
export const lebt = () => ws?.readyState === 1;
export function verbinde() {
  gewollt = true;
  if (ws && ws.readyState < 2) return;
  ws = new WebSocket(location.origin.replace(/^http/, "ws") + "/api/live");
  ws.onopen = () => { pause = 1000; dispatchEvent(new CustomEvent("sw-neu", { detail: "alles" })); };
  ws.onmessage = (e) => {
    const d = JSON.parse(e.data);
    if (d.version && d.version !== OBERFLAECHE) dispatchEvent(new CustomEvent("sw-version", { detail: d.version }));
    if (d.neu) { geteilt.clear(); dispatchEvent(new CustomEvent("sw-neu", { detail: d.neu })); }
  };
  ws.onclose = () => { if (gewollt) setTimeout(verbinde, pause = Math.min(pause * 1.7, 30000)); dispatchEvent(new Event("sw-live")); };
}
export function trenne() { gewollt = false; ws?.close(); ws = null; }
setInterval(() => { if (lebt()) ws!.send("ping"); }, 60000);
document.addEventListener("visibilitychange", () => { if (!document.hidden && gewollt && !lebt()) { pause = 1000; verbinde(); } });

// ---- Aussehen, je Gerät gemerkt
export const geraet = {
  lies(k: "design" | "glas" | "bewegung" | "farbe") { try { return localStorage.getItem("sw." + k) ?? "auto"; } catch { return "auto"; } },
  setze(k: string, v: string) { try { localStorage.setItem("sw." + k, v); } catch { /* ohne Speicher gilt es bis zum Neuladen */ } wendeAn({ [k]: v }); },
};
const dunkel = matchMedia("(prefers-color-scheme: dark)");
// iPhones melden absichtlich nur wenige Kerne, deshalb zählen Kerne hier nicht
export const schwach = () => ((navigator as any).deviceMemory ?? 8) <= 2 || matchMedia("(prefers-reduced-transparency: reduce)").matches;
const jetzt: Record<string, string> = {};
export function wendeAn(neu: Record<string, string> = {}) {
  for (const k of ["design", "glas", "bewegung", "farbe"] as const) jetzt[k] = neu[k] ?? jetzt[k] ?? geraet.lies(k);
  const w = document.documentElement.dataset;
  w.design = jetzt.design === "auto" ? (dunkel.matches ? "dunkel" : "hell") : jetzt.design;
  w.glas = jetzt.glas === "auto" ? (schwach() ? "dicht" : "klar") : jetzt.glas;
  w.bewegung = jetzt.bewegung; w.farbe = jetzt.farbe;
}
dunkel.addEventListener("change", () => wendeAn());

// ---- Wörter für Zeiten und Größen
const tag = new Intl.DateTimeFormat("de", { day: "numeric", month: "long" }), uhr = new Intl.DateTimeFormat("de", { hour: "2-digit", minute: "2-digit" });
export function wann(s: number) {
  if (!s) return "noch nie";
  const d = new Date(s * 1000), h = new Date(), min = Math.floor((Date.now() - +d) / 60000);
  if (min >= 0 && min < 1) return "gerade eben";
  if (min >= 0 && min < 60) return `vor ${min} Min.`;
  const g = new Date(+h - 864e5);
  if (d.toDateString() === h.toDateString()) return `heute ${uhr.format(d)}`;
  return d.toDateString() === g.toDateString() ? `gestern ${uhr.format(d)}` : `${tag.format(d)}, ${uhr.format(d)}`;
}
export function dauer(s: number) {
  for (const [t, e, m] of [[86400, "Tag", "Tagen"], [3600, "Stunde", "Stunden"], [60, "Minute", "Minuten"]] as const) if (s >= t) { const n = Math.floor(s / t); return `seit ${n === 1 && t !== 86400 ? "einer" : n === 1 ? "einem" : n} ${n === 1 ? e : m}`; }
  return "seit eben";
}
export const mb = (b: number) => b >= 1e9 ? (b / 1e9).toFixed(1).replace(".", ",") + " GB" : b >= 1e6 ? (b / 1e6).toFixed(b < 1e7 ? 1 : 0).replace(".", ",") + " MB" : Math.max(1, Math.round(b / 1000)) + " KB";

// ---- Messungen für den Fehler-Check
const fehler: string[] = [];
addEventListener("error", (e) => { if (e.message) fehler.push(`${e.message} (${(e.filename || "").split("/").pop()}:${e.lineno})`.slice(0, 200)); fehler.splice(0, fehler.length - 8); });
addEventListener("unhandledrejection", (e) => { if (!(e.reason instanceof Fehler)) fehler.push(String(e.reason?.message ?? e.reason).slice(0, 200)); });
export const warte = (ms: number) => new Promise((f) => setTimeout(f, ms));

export async function messe(): Promise<Record<string, unknown>> {
  const t = performance.now();
  let ping = -1;
  try { await fetch("/api/gesund", { cache: "no-store" }); ping = Math.round(performance.now() - t); } catch { /* bleibt -1 */ }
  const bild = performance.getEntriesByName("first-contentful-paint")[0];
  const w = document.documentElement;
  return { ping, laden: bild ? Math.round(bild.startTime) : -1, breite: innerWidth, hoehe: innerHeight, schrift: parseFloat(getComputedStyle(w).fontSize), glas: w.dataset.glas, design: w.dataset.design,
    live: lebt(), version: OBERFLAECHE, uhr: Date.now(), fehler: [...fehler], geraet: /iPhone/.test(navigator.userAgent) ? "iPhone" : /iPad|Macintosh/.test(navigator.userAgent) && navigator.maxTouchPoints > 1 ? "iPad" : /Android/.test(navigator.userAgent) ? "Android" : "Computer" };
}
/** Bilder pro Sekunde. Die Seite rollt dabei langsam auf und ab. */
export async function messeRuckeln(sek: number, fort: (rest: number) => void) {
  const start = performance.now(), y = scrollY;
  let n = 0;
  await new Promise<void>((ok) => {
    const f = (t: number) => {
      n++;
      const v = (t - start) / 1000;
      fort(Math.max(0, Math.ceil(sek - v)));
      scrollTo(0, y + (1 - Math.cos(v * 2)) * 180);
      v < sek ? requestAnimationFrame(f) : ok();
    };
    requestAnimationFrame(f);
  });
  scrollTo(0, y);
  return Math.round(n / ((performance.now() - start) / 1000));
}
export function messeText() {
  const r: string[] = [];
  for (const el of document.querySelectorAll<HTMLElement>("main *, .leiste *, .kopf *")) {
    if (el.closest("svg,.nurlese,pre,textarea") || !el.offsetParent) continue;
    const text = [...el.childNodes].some((k) => k.nodeType === 3 && k.textContent!.trim());
    const b = el.getBoundingClientRect(), s = getComputedStyle(el);
    if (text && ((s.overflowX !== "visible" && el.scrollWidth > el.clientWidth + 1) || b.right > innerWidth + 1 || b.left < -1)) r.push(el.textContent!.trim().slice(0, 60));
  }
  return [...new Set(r)].slice(0, 10);
}
export function zeichneTippAuf(): Promise<Record<string, unknown>> {
  return new Promise((ok) => addEventListener("click", async (e) => {
    const ziel = e.target as HTMLElement;
    if (ziel.closest?.(".aufnahme")) return ok({});
    const k = ziel.closest?.("button,a,input,select,label,summary") as HTMLElement | null;
    let wirkung = false;
    const mo = new MutationObserver(() => { wirkung = true; });
    mo.observe(document.body, { subtree: true, childList: true, attributes: true, characterData: true });
    letzteAntwort = 0;
    await warte(1500);
    mo.disconnect();
    ok({ ziel: (k ?? ziel).textContent?.trim().slice(0, 60) || ziel.tagName, knopf: !!k, gesperrt: !!(k as HTMLButtonElement)?.disabled, wirkung, antwort: letzteAntwort });
  }, { capture: true, once: true }));
}
/** Bild verkleinern und als JPEG ausgeben. Ortsangaben aus dem Foto fallen dabei weg. */
export async function alsJpeg(datei: File): Promise<string> {
  const b = await createImageBitmap(datei).catch(() => { throw new Fehler("Dieses Bild lässt sich nicht öffnen.", 0); });
  for (const [max, q] of [[1600, .8], [1200, .7], [900, .6]]) {
    const f = Math.min(1, max / Math.max(b.width, b.height)), c = document.createElement("canvas");
    c.width = Math.round(b.width * f); c.height = Math.round(b.height * f);
    const x = c.getContext("2d")!;
    x.fillStyle = "#fff"; x.fillRect(0, 0, c.width, c.height); x.drawImage(b, 0, 0, c.width, c.height);
    const s = c.toDataURL("image/jpeg", q).split(",")[1];
    if (s.length < 1_400_000) return s;
  }
  throw new Fehler("Das Bild ist zu groß.", 0);
}
