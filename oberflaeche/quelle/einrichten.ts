// Zweiter Schritt der Einrichtung: drei Schalter, gleich gespeichert.
import { html, ruf, schalter } from "./basis.js";

export const schalterStand = (fehler: (t: string) => void) => {
  const s = (d: object) => { fehler(""); ruf("einstellungen", d, "PUT").catch((e) => fehler(e.message)); };
  return html`<div class="k">${schalter("Updates suchen", "alle 6 Stunden bei GitHub", true, (v) => s({ suchen: v }), false, true)}
    ${schalter("Korrekturen nachts einspielen", "um 3 Uhr, vorher mit Sicherung", true, (v) => s({ korrekturen_auto: v }))}</div>
    <div class="k">${schalter("Version und Abstürze melden", "anonym, hilft beim Beheben", false, (v) => s({ melden: v }), false, true)}<p class="mm">Tickets kannst du auch ohne diesen Schalter senden.</p></div>`;
};
