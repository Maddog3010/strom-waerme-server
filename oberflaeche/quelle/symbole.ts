// Symbole: feine Linien für Knöpfe, bunte Bilder (hd.ts) für Karten, Listen und Leiste.
import { html, svg } from "lit";
import { HD, type HdName } from "./hd.js";

const P = {
  hoch: "M12 19V6M6.5 11.5 12 6l5.5 5.5M5 3.5h14",
  runter: "M12 4v12M6.5 11 12 16.5 17.5 11M5 20h14",
  zurueck: "M9 7 4.5 11.5 9 16M4.5 11.5H15a4.5 4.5 0 0 1 0 9h-3",
  spiel: "M8 5.500v13l11-6.500Z",
  pause: "M8.500 6v12M15.500 6v12",
  vor: "M9.5 5.5 16 12l-6.500 6.500",
  plus: "M12 5v14M5 12h14",
  handy: "M7.5 3h9v18h-9ZM11 18h2",
  tablet: "M3.5 5h17v14h-17ZM11 16.5h2",
  lupe: "M10.5 4.5a6 6 0 1 0 0 12 6 6 0 0 0 0-12M15 15l5 5",
  schloss: "M6.5 11h11v9h-11ZM8.5 11V8a3.5 3.5 0 0 1 7 0v3",
  wind: "M3 9h11a3 3 0 1 0-3-3M3 13h15a3 3 0 1 1-3 3M3 17h7a2.4 2.4 0 1 1-2.4 2.4",
  haus: "M3.5 11 12 4l8.5 7M6 9.5V20h12V9.5M10 20v-5.5h4V20",
  schild: "M12 3 5 5.8v5.4c0 4.4 2.9 7.6 7 9.3 4.1-1.7 7-4.9 7-9.3V5.8ZM12 8v4.5M12 15.5v.3",
  glocke: "M6 16.5V11a6 6 0 0 1 12 0v5.5l1.5 1.5h-15ZM10 20.5h4",
  zahn: "M12 8.8a3.2 3.2 0 1 0 0 6.4 3.2 3.2 0 0 0 0-6.4M12 3v3M12 18v3M3 12h3M18 12h3M5.7 5.7l2.1 2.1M16.2 16.2l2.1 2.1M5.7 18.3l2.1-2.1M16.2 7.8l2.1-2.1",
  liste: "M8.5 6.5h11M8.5 12h11M8.5 17.5h11M4.5 6.5h.2M4.5 12h.2M4.5 17.5h.2",
  stecker: "M9 3.5v5M15 3.5v5M6.5 8.5h11v3a5.5 5.5 0 0 1-11 0ZM12 17v4",
  uhr: "M12 3.5a8.5 8.5 0 1 0 0 17 8.5 8.5 0 0 0 0-17M12 7.5V12l3 2",
  ok: "M5 12.5 10 17.5 19.5 7",
  blitz: "M13 2.5 5.5 13.5h5L10 21.5l7.5-11h-5Z",
  akku: "M5 7.5h12.5v9H5ZM20 10.5v3M8 10.5v3M11 10.5v3",
  link: "M10 14a4 4 0 0 0 5.7.3l3-3a4 4 0 0 0-5.7-5.7L11.5 7M14 10a4 4 0 0 0-5.7-.3l-3 3A4 4 0 0 0 11 18.4L12.5 17",
  info: "M12 3.500a8.500 8.500 0 1 0 0 17 8.500 8.500 0 0 0 0-17M12 11v5M12 8v.2",
  kreuz: "M6 6l12 12M18 6 6 18",
  weg: "M5 7h14M9.5 7V4.5h5V7M7 7l1 13h8l1-13M10.5 10.5v6M13.5 10.5v6",
  brief: "M4 6h16v12H4ZM4.5 7l7.5 6 7.5-6",
  person: "M12 4.5a3.8 3.8 0 1 0 0 7.6 3.8 3.8 0 0 0 0-7.6M5 20c.6-4 3.3-6 7-6s6.4 2 7 6",
  tropfen: "M12 3.5c3.6 4.3 5.8 7.2 5.8 10.2a5.8 5.8 0 0 1-11.6 0c0-3 2.2-5.9 5.8-10.2",
  thermo: "M12 3.5a2.2 2.2 0 0 0-2.2 2.2v7.6a4.2 4.2 0 1 0 4.4 0V5.7A2.2 2.2 0 0 0 12 3.5M12 9v8",
  sonne: "M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8M12 2.5v2M12 19.5v2M2.5 12h2M19.5 12h2M5.3 5.3l1.4 1.4M17.3 17.3l1.4 1.4M5.3 18.7l1.4-1.4M17.3 6.7l1.4-1.4",
  mond: "M19.5 14.5A8 8 0 0 1 9.5 4.5a8 8 0 1 0 10 10",
  wolke: "M7.5 18.5h9.3a4 4 0 0 0 .6-8 5.6 5.6 0 0 0-10.8-1.2 4.7 4.7 0 0 0 .9 9.2",
  sonnewolke: "M8.8 20h8a3.4 3.4 0 0 0 .5-6.8 4.8 4.8 0 0 0-9.2-1A4 4 0 0 0 8.8 20M5 12.500a4 4 0 0 1 5.500-5M8 2.500v1.700M2.500 8h1.700M4 4l1.300 1.300M12 4l-1.200 1.200",
  regen: "M7.500 14.500h9.300a3.600 3.600 0 0 0 .6-7.200 5.200 5.200 0 0 0-10-1.100 4.200 4.200 0 0 0 .1 8.300M8.500 17.500l-1 3M12.500 17.500l-1 3M16.500 17.500l-1 3",
  schnee: "M12 3v18M4.200 7.500l15.600 9M19.800 7.500l-15.600 9M9.500 4.500 12 7l2.500-2.500M9.500 19.500 12 17l2.500 2.500",
  nebel: "M4 8h16M6 12h13M4 16h12M9 20h9",
  auto: "M4 16v-3.500l2-5.500h12l2 5.500V16ZM4 12.500h16M6.500 16v2.500M17.500 16v2.500",
  flamme: "M12 3c.500 3.500 5 5.500 5 10.500a5 5 0 0 1-10 0c0-2 1-3 1.800-4.200.5 1.200 1.200 1.700 1.700 1.700C11 8.500 10.500 6 12 3",
  rollo: "M4.500 4h15M6 4v12.500h12V4M6 8h12M6 12h12M12 16.500V20",
  fenster: "M5 4h14v16H5ZM12 4v16M5 12h14",
  tor: "M4 20V9l8-5 8 5v11M7.500 20v-8h9v8M7.500 15h9M7.500 17.500h9",
  lampe: "M9.500 17.500h5M10.500 20.500h3M8.700 14.500a5.800 5.800 0 1 1 6.600 0c-.6.500-.8 1.200-.8 3h-5c0-1.800-.2-2.500-.8-3",
  kreis: "M12 4a8 8 0 1 0 0 16 8 8 0 0 0 0-16M12 8.500a2 2 0 1 0 0 4 2 2 0 0 0 0-4",
  ton: "M4.500 9.500v5h3.500l4.500 4v-13L8 9.500ZM16 9a4 4 0 0 1 0 6M18.500 6.500a8 8 0 0 1 0 11",
  raus: "M12 4v14M6 12.500l6 6 6-6",
  rein: "M12 20V6M6 11.500l6-6 6 6",
  stop: "M7 7h10v10H7Z",
  euro: "M17 6.500a7 7 0 1 0 0 11M4.500 10.500h8M4.500 13.500h7",
  dach: "M4 18 7 7h13l-3 11ZM10 7 7.500 18M15.500 7 13 18M5.500 12.500h13",
  netz: "M9 3h6l1 6 3 12M9 3 8 9 5 21M5 8h14M7 13h10M8 9l8 6M16 9l-8 6",
  gewitter: "M7.500 14a4.200 4.200 0 0 1-.1-8.300 5.200 5.200 0 0 1 10 1.100 3.600 3.600 0 0 1-.6 7.200M12.500 11 10 15.500h4L11.500 20",
  achtung: "M12 4 3 20h18ZM12 10v5M12 17.500v.3",
  bild: "M4 5h16v14H4ZM4 16l5-5 4 4 2.5-2.5L20 17M15 9h.2",
};
export type Symbol = keyof typeof P;
/** Kurzname → buntes Bild. Fehlt einer hier, heißt das Bild genauso. */
const NAME: Partial<Record<Symbol, HdName>> = { haus: "house", blitz: "bolt", zahn: "tune", link: "addon", ton: "bell", glocke: "bell", brief: "chat", person: "people", schloss: "backup", tropfen: "humidity", sonne: "sun", sonnewolke: "weather",
  schild: "shield", uhr: "schedule", stecker: "plug", akku: "battery", auto: "car", flamme: "flame", rollo: "shutter", fenster: "window", tor: "houseGarage", lampe: "lamp", bild: "tvset", dach: "pvRoof", netz: "grid" };
/** Nur bei diesen trägt die Farbe eine Bedeutung. Alle anderen behalten ihre eigenen Farben. */
const FARBIG = new Set(["ok", "uhr", "kreis", "schild", "blitz", "achtung"]);
const TON: Record<string, string> = { "#34d399": "g", "#2dd4bf": "t", "#fb923c": "o", "#60a5fa": "b", "#38bdf8": "b", "#6f97e8": "b", "#c084fc": "v", "#a78bfa": "v", "#fbbf24": "y", "#f87171": "r", "#c026d3": "p", "#f472b6": "p", "#e879f9": "p", "#7dd3fc": "c" };
const GRAU = "#94a3b8";

/** Buntes Bild wie in der Integration. Grau heißt: aus oder ohne Wert. Beim Akku zeigt „stand“ den Füllstand. */
export function glas(n: Symbol | HdName, farbe = "", groesse = 40, stand: number | null = null) {
  const c = farbe === GRAU ? "aus" : FARBIG.has(n) ? TON[farbe] ?? "" : "", hd = NAME[n as Symbol] ?? n;
  return html`<sw-bild class="gi" n=${hd in HD ? hd : "sensor"} g=${groesse} c=${c} l=${stand ?? ""}></sw-bild>`;
}
/** Haushaltsgeräte bekommen ihr eigenes Bild, nach dem Namen. */
const GERAETE: [RegExp, HdName][] = [[/wallbox|charger|lade(station|punkt)|go-?e\b/i, "wallbox"], [/spül|spuel|dishwash/i, "dishwasher"], [/trockner|dryer/i, "dryer"], [/wasch|washing/i, "washer"], [/gefrier|freezer/i, "freezer"], [/kühl|kuehl|fridge/i, "fridge"], [/klima|air ?con/i, "aircon"], [/wärmepumpe|waermepumpe|heat ?pump/i, "heatpump"], [/boiler|warmwasser/i, "boiler"],
  [/kaffee|coffee/i, "coffee"], [/thermomix|cookit|küchenmaschine/i, "kitchenBot"], [/fritt|airfry/i, "airfryer"], [/wasserkocher|kettle/i, "kettle"], [/herd|ofen|kochfeld|oven|stove/i, "oven"], [/pool|pumpe/i, "pool"], [/lüft|lueft|fan\b/i, "fan"], [/\btv\b|fernseh/i, "tvset"], [/\bpc\b|computer|server|monitor|\bnas\b/i, "pc"], [/e-?bike|fahrrad/i, "ebike"], [/sauger|robot/i, "robot"], [/heiz/i, "radiator"], [/licht|lampe|light/i, "lamp"]];
export const geraeteBild = (name: string, sonst: string, groesse = 40) => glas(GERAETE.find(([m]) => m.test(name))?.[1] ?? sonst as Symbol, "", groesse);
export const linie = (n: Symbol, groesse = 20) =>
  svg`<svg class="gi" width=${groesse} height=${groesse} viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d=${P[n]}/></svg>`;
