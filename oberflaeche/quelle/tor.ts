// Einrichten, Anmelden und Tablet verbinden.
import { LitElement } from "lit";
import { html, nothing, ruf } from "./basis.js";
import { schalterStand } from "./einrichten.js";

class Tor extends LitElement {
  static properties = { art: {}, version: {}, auf: {}, schritt: { state: true }, fehler: { state: true }, tut: { state: true }, tablet: { state: true } };
  declare art: "einrichten" | "anmelden"; declare version: string; declare auf: string; declare schritt: number; declare fehler: string; declare tut: boolean; declare tablet: boolean;
  constructor() { super(); this.schritt = 0; this.fehler = ""; this.tut = false; this.tablet = false; }
  createRenderRoot() { return this; }
  private kopf = (t: string, u: string) => html`<div class="kopfbild"><img src="/logo.svg" alt=""><h1>${t}</h1><p class="m">${u}</p></div>`;
  private async sende(e: Event, wohin: string, danach: () => void) {
    e.preventDefault();
    const d = Object.fromEntries(new FormData(e.target as HTMLFormElement)) as Record<string, string>;
    if ("nochmal" in d && d.nochmal !== d.passwort) { this.fehler = "Die beiden Passwörter sind verschieden."; return; }
    delete d.nochmal;
    this.tut = true; this.fehler = "";
    try { await ruf(wohin, d); danach(); } catch (x) { this.fehler = (x as Error).message; } finally { this.tut = false; }
  }
  private fertig = () => dispatchEvent(new Event("sw-angemeldet"));
  private punkte = () => html`<div class="pkt" role="img" aria-label="Schritt ${this.schritt + 1} von 2">${[0, 1].map((i) => html`<i class=${i === this.schritt ? "an" : ""}></i>`)}</div>`;
  render() {
    const f = this.fehler ? html`<p class="fehler" role="alert">${this.fehler}</p>` : nothing;
    if (this.art === "einrichten" && this.schritt === 0) return html`<main class="tor"><div>${this.kopf("Willkommen", "Dein Server läuft. Leg dich als Admin an.")}
      <form @submit=${(e: Event) => this.sende(e, "einrichten", () => { this.schritt = 1; })}><div class="k stapel">
        <label class="feld">Einrichtungs-Code<input name="code" inputmode="numeric" autocomplete="one-time-code" required maxlength="9"><span class="mm" style="margin-top:4px">${this.auf === "ha" ? "Er steht in Home Assistant bei der App unter „Protokoll“." : this.auf === "docker" ? "Du findest ihn mit „docker compose logs“." : "Er steht nach der Installation in der Konsole."}</span></label>
        <label class="feld">Name<input name="name" autocomplete="username" required minlength="2" maxlength="40"></label>
        <label class="feld">Passwort<input name="passwort" type="password" autocomplete="new-password" required minlength="10"><span class="mm" style="margin-top:4px">Mindestens 10 Zeichen</span></label>
        <label class="feld">Passwort wiederholen<input name="nochmal" type="password" autocomplete="new-password" required minlength="10"></label>${f}</div>
        <button class="b h voll" ?disabled=${this.tut}>Weiter</button></form>${this.punkte()}</div></main>`;
    if (this.art === "einrichten") return html`<main class="tor"><div>${this.kopf("Updates und Hilfe", "Alles lässt sich später ändern.")}
      <div class="stapel">${schalterStand((t) => { this.fehler = t; }, this.auf === "ha")}${f}<button class="b h voll" @click=${this.fertig}>Fertig</button></div>${this.punkte()}</div></main>`;
    if (this.tablet) return html`<main class="tor"><div>${this.kopf("Tablet verbinden", "Der Code steht beim Admin unter „Benutzer“.")}
      <form @submit=${(e: Event) => this.sende(e, "koppeln", this.fertig)}><div class="k stapel"><label class="feld">Code<input name="code" inputmode="numeric" autocomplete="off" required maxlength="10"></label>${f}</div>
      <button class="b h voll" ?disabled=${this.tut}>Verbinden</button><button type="button" class="b voll" @click=${() => { this.tablet = false; this.fehler = ""; }}>Zur Anmeldung</button></form></div></main>`;
    return html`<main class="tor"><div>${this.kopf("Strom & Wärme", "Bitte melde dich an.")}
      <form @submit=${(e: Event) => this.sende(e, "anmelden", this.fertig)}><div class="k stapel"><label class="feld">Name<input name="name" autocomplete="username" required></label>
      <label class="feld">Passwort<input name="passwort" type="password" autocomplete="current-password" required></label>${f}</div>
      <button class="b h voll" ?disabled=${this.tut}>Anmelden</button><button type="button" class="b voll" @click=${() => { this.tablet = true; this.fehler = ""; }}>Als Tablet verbinden</button></form></div></main>`;
  }
}
customElements.define("sw-tor", Tor);
