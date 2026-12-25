// Stand der Sonne, dieselbe Rechnung wie im Server. Winkel in Grad, die Richtung zählt ab Norden im Uhrzeigersinn.
const G = Math.PI / 180;
export function sonnenstand(lat: number, lon: number, t: number): [number, number] {
  const n = t / 86400 - 10957.5, g = (357.528 + .9856003 * n) % 360 * G, l = (280.46 + .9856474 * n) % 360, e = (l + 1.915 * Math.sin(g) + .02 * Math.sin(2 * g)) * G;
  const d = Math.asin(.39778 * Math.sin(e)), ra = Math.atan2(.91748 * Math.sin(e), Math.cos(e)), s = (280.46062 + 360.98564737 * n + lon) % 360 * G - ra, b = lat * G;
  return [Math.asin(Math.sin(b) * Math.sin(d) + Math.cos(b) * Math.cos(d) * Math.cos(s)) / G, (Math.atan2(Math.sin(s), Math.cos(s) * Math.sin(b) - Math.tan(d) * Math.cos(b)) / G + 540) % 360];
}
/** Scheint sie auf eine Wand, die nach „richtung“ zeigt? Unter „ab“ Grad steht etwas im Weg. */
export const trifft = (hoehe: number, az: number, richtung: number, ab = 5) => hoehe >= ab && Math.abs(((az - richtung + 540) % 360) - 180) <= 80;
