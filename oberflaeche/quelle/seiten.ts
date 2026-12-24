import { Seite, html, nothing, glas, linie, zeile, chip, weg, schalter, auswahl, frage, geh, ruf, sag } from "./basis.js";
import { geraet, wann, dauer, mb, warte, trenne, OBERFLAECHE } from "./kern.js";
import type { Symbol } from "./symbole.js";
import { kopf, meldungen } from "./wetter.js";
import { energieKarte } from "./verbrauch.js";
const GRUEN = "#34d399", TUERKIS = "#2dd4bf", ORANGE = "#fb923c", BLAU = "#60a5fa", LILA = "#c084fc", GELB = "#fbbf24", ROT = "#f87171";

// ---------------------------------------------------------------- Heute
class Heute extends Seite {
  hoert = ["updates", "sicherungen", "tickets", "verbindungen", "werte", "melden"];
  async hole() { return { ...(await ruf("uebersicht")), w: await ruf("module/wetter"), e: await ruf("module/energie"), u: this.wer.rolle === "tablet" ? null : await ruf("updates") }; }
  inhalt() {
    const { u } = this.d, neu = u?.neu && !u.neu.uebersprungen ? u.neu : null, e = u?.ergebnis, zeig = e && e.zeit > u.gesehen && this.admin && (e.zurueck || !e.ok);
    return html`<div class="g2 breit"><div class="stapel">
      ${this.d.w.lage.bereit ? html`<a class="blank" href="/wetter" @click=${weg("wetter")}>${kopf(this.d.w.lage)}</a>${meldungen(this.d.w.lage, true)}`
        : html`<section class="k held"><div><h3>${this.admin ? "Fang mit dem Wetter an" : "Noch nichts eingerichtet"}</h3><p class="m">${this.admin ? "Du brauchst nur deinen Ort. Dauert eine Minute." : "Ein Admin muss zuerst das Wetter einrichten."}</p>${this.admin ? html`<button class="b h" style="margin-top:12px" @click=${weg("wetter")}>Wetter einrichten</button>` : nothing}</div></section>`}
      ${energieKarte(this.d.e)}
      ${this.d.w.lage.bereit && this.d.schritte.length ? html`<section class="k"><h2>Erste Schritte</h2>${this.d.schritte.map((x: any) => x.fertig ? html`<div class="z">${glas("ok", GRUEN, 36)}<b class="w1 m">${x.titel}</b></div>` : html`<a class="z" href="/${x.ziel}" @click=${weg(x.ziel)}>${glas("kreis", BLAU, 36)}<div class="w1"><b>${x.titel}</b><span class="mm">${x.text}</span></div></a>`)}
        <button class="b" style="margin-top:8px" @click=${() => this.tue(() => ruf("schritte/weg", {}).then(() => this.lade()))}>Ausblenden</button></section>` : nothing}
      ${zeig ? html`<section class="k"><div class="r">${glas("zurueck", ORANGE, 46)}<div class="w1"><b>${e.zurueck && !e.ok ? `Zurück auf ${e.zurueck}` : e.ok ? `Wieder auf ${e.version}` : "Update nicht möglich"}</b><span class="mm">${e.grund ?? "Der Stand von vor dem Update ist wieder da."}</span></div></div>
        <div class="r um" style="margin-top:12px"><button class="b h" @click=${() => this.tue(() => ruf("updates/gesehen", {}).then(() => this.lade()))}>Verstanden</button>${e.ok ? nothing : html`<button class="b" @click=${weg("check/server.update")}>Fehler-Check</button>`}</div></section>` : nothing}
      ${neu ? html`<a class="k karte" href="/updates" @click=${weg("updates")}>${glas("runter", TUERKIS, 46)}<div class="w1"><b>${neu.version} ist da</b><span class="mm">${neu.hinweis || "geladen und geprüft"}</span></div></a>` : nothing}
      ${this.stand.antworten ? html`<a class="k karte" href="/tickets" @click=${weg("tickets")}>${glas("brief", BLAU, 46)}<div class="w1"><b>Neue Antwort</b><span class="mm">auf dein Ticket</span></div></a>` : nothing}
      </div><section class="k"><h2>Server</h2>
        ${zeile(this.d.abstuerze ? "blitz" : "ok", this.d.abstuerze ? ORANGE : GRUEN, "Läuft", this.d.abstuerze ? `${this.d.abstuerze} Neustarts in 24 Stunden` : `${dauer(Date.now() / 1000 - this.d.seit)}, ohne Fehler`)}
        ${zeile(neu ? "runter" : "ok", neu ? BLAU : GRUEN, neu ? "Update liegt bereit" : `Version ${this.d.version}`, neu ? `installiert ist ${this.d.version}` : u?.geprueft ? `geprüft ${wann(u.geprueft)}` : "installiert")}
        ${zeile(this.d.sicherung ? "ok" : "uhr", this.d.sicherung ? GRUEN : GELB, "Gesichert", this.d.sicherung ? wann(this.d.sicherung) : "zum ersten Mal in der kommenden Nacht")}
        ${zeile("akku", BLAU, "Speicher", `${mb(this.d.belegt)} belegt, ${mb(this.d.frei)} frei`)}</section></div>`;
  }
}

// ---------------------------------------------------------------- Einstellen
class Einstellen extends Seite {
  hoert = ["updates", "sicherungen", "tickets", "einstellungen", "melden"];
  async hole() { return ruf("uebersicht"); }
  private karte = (z: string, i: Symbol, f: string, t: string, u: string, neu: unknown = nothing) => html`<a class="k karte" href="/${z}" @click=${weg(z)}>${glas(i, f, 46)}<div class="w1"><b>${t}</b><span class="mm">${u}</span></div>${neu}</a>`;
  inhalt() {
    const g = (k: "design" | "glas" | "bewegung") => (v: string) => { geraet.setze(k, v); this.requestUpdate(); }, s = this.stand;
    return html`<div class="stapel">${this.wer.rolle === "tablet" ? nothing : html`<div class="g3">
      ${this.karte("verbindungen", "link", GELB, "Verbindungen", "Home Assistant, Fronius, DWD und mehr")}
      ${this.karte("melden", "ton", "#f472b6", "Meldungen", "Handys, Wandtablet, Erinnerungen", this.d.leise ? chip("leise", GELB) : nothing)}
      ${this.karte("updates", "runter", TUERKIS, "Update-Center", s.version, s.update ? chip("neu", BLAU) : nothing)}
      ${this.karte("check", "lupe", ORANGE, "Fehler-Check", "prüft und erklärt")}
      ${this.karte("tickets", "brief", BLAU, "Meine Tickets", "anonym fragen und melden", s.antworten ? chip(s.antworten, BLAU) : nothing)}
      ${this.karte("benutzer", "person", LILA, this.admin ? "Benutzer" : "Mein Passwort", this.admin ? "Admin, Familie, Tablet" : this.wer.name)}
      ${this.admin ? this.karte("sicherungen", "schloss", GRUEN, "Sicherungen", this.d.sicherung ? `letzte ${wann(this.d.sicherung)}` : "jede Nacht von selbst") : nothing}
      ${this.karte("protokoll", "liste", "#a78bfa", "Protokoll", "wer, wann, was")}</div>`}
      <div class="g2"><section class="k"><h2>Aussehen auf diesem Gerät</h2>
        ${auswahl("Hell oder dunkel", geraet.lies("design"), [["auto", "wie das Gerät"], ["hell", "hell"], ["dunkel", "dunkel"]], g("design"), false, true)}
        ${auswahl("Karten", geraet.lies("glas"), [["auto", "automatisch"], ["klar", "durchsichtig"], ["dicht", "dicht"]], g("glas"))}
        ${schalter("Weniger Bewegung", "", geraet.lies("bewegung") === "wenig", (v) => g("bewegung")(v ? "wenig" : "auto"))}</section>
      <section class="k"><h2>Server</h2>${zeile("ok", GRUEN, "Programm", `läuft ${dauer(Date.now() / 1000 - this.d.seit)}`)}${zeile("akku", BLAU, "Speicher", `${mb(this.d.belegt)} belegt, ${mb(this.d.frei)} frei`)}
        <div class="z">${glas("person", LILA, 36)}<div class="w1"><b>${this.wer.name}</b><span class="mm">angemeldet</span></div><button class="b" @click=${async () => { if (this.wer.rolle === "tablet" && !(await frage("Tablet trennen?", "Danach braucht es einen neuen Code vom Admin.", "Trennen", { rot: true }))) return; await ruf("abmelden", {}); trenne(); geh("heute", true); dispatchEvent(new Event("sw-abgemeldet")); }}>Abmelden</button></div></section></div></div>`;
  }
}

// ---------------------------------------------------------------- Update-Center
const STUFEN: Record<string, [number, string]> = { pruefe_paket: [15, "Unterschrift wird geprüft"], sichern: [35, "Datenbank wird gesichert"], starten: [55, "Neue Version startet"], pruefen: [75, "Neue Version wird geprüft"], zurueck: [85, "Alte Version kommt zurück"], fertig: [100, "Fertig"] };
const ARTEN: Record<string, string> = { neu: "Neue Funktionen", korrektur: "Korrektur", sicherheit: "Sicherheit" }, NEU: Record<string, string> = { neu: "Neu", geaendert: "Geändert", behoben: "Behoben", sicherheit: "Sicherheit" };
class Updates extends Seite {
  static properties = { ...Seite.properties, lauf: { state: true } };
  declare lauf: { v: string; pz: number; text: string } | null;
  hoert = ["updates", "einstellungen"];
  async hole() { return { ...(await ruf("updates")), e: (await ruf("einstellungen")).einstellungen }; }
  private setze = (d: object) => this.tue(() => ruf("einstellungen", d, "PUT").then(() => this.lade()), "Gespeichert");
  /** Während des Umschaltens ist der Server kurz weg. Deshalb hier geduldig weiterfragen. */
  private async folge(v: string, f: () => Promise<unknown>) {
    if (!(await this.tue(f))) return;
    const von = this.stand.version, start = Date.now();
    this.lauf = { v, pz: 8, text: "Auftrag ist beim Starter" };
    while (Date.now() - start < 240000) {
      await warte(900);
      try {
        const g = await (await fetch("/api/gesund", { cache: "no-store" })).json();
        if (g.version && g.version !== von) return location.reload();
        const p = (await ruf("updates/fortschritt")).fortschritt, s = p && STUFEN[p.stufe];
        if (p?.stufe === "abgelehnt" || p?.stufe === "zurueck") break;
        if (s) this.lauf = { v, pz: s[0], text: s[1] };
      } catch { this.lauf = { v, pz: Math.min(92, this.lauf.pz + 2), text: this.lauf.pz < 55 ? "Datenbank wird gesichert" : "Neue Version startet" }; }
    }
    this.lauf = null;
    geh("heute");
  }
  private async datei(e: Event) {
    const i = e.target as HTMLInputElement, f = i.files?.[0];
    if (f) await this.tue(() => ruf("updates/datei", f).then(() => this.lade()), "Update-Datei geprüft");
    i.value = "";
  }
  inhalt() {
    const { neu, e, verlauf, zurueck } = this.d, fest = !this.admin || this.tut;
    if (this.lauf) return html`<section class="k schmal" role="status"><div class="r">${glas("hoch", TUERKIS, 50)}<div><h3>${this.lauf.v} wird installiert</h3><p class="m">Dauert meist unter einer Minute.</p></div></div><div class="balken"><i style="width:${this.lauf.pz}%"></i></div><p>${this.lauf.text}</p></section>`;
    return html`<div class="g2 breit"><div class="stapel">
      ${neu && !neu.uebersprungen ? html`<section class="k"><div class="r um">${glas("runter", TUERKIS, 54)}<div class="w1" style="min-width:210px"><h3>${neu.version} ist da</h3><p class="m">${neu.datum ? new Date(neu.datum).toLocaleDateString("de", { day: "numeric", month: "long" }) + " · " : ""}${this.d.ueber_ha ? "über Home Assistant" : `${mb(neu.groesse)} · schon geladen`}</p></div>${chip(ARTEN[neu.art], neu.art === "sicherheit" ? ROT : BLAU)}</div>
          <div style="margin:10px 0">${neu.neu.map((x: any) => html`<div class="z"><div><b>${NEU[x.art] ?? "Neu"}: ${x.titel}</b><span class="mm">${x.text}</span></div></div>`)}</div>
          <div class="r um" style="margin-bottom:12px">${chip("Unterschrift geprüft")}${this.d.ueber_ha ? nothing : chip("Sicherung läuft vorher mit")}</div>${neu.hinweis ? html`<p class="fehler">${neu.hinweis}</p>` : nothing}
          ${this.d.ueber_ha ? html`<p class="m">Installiere sie in Home Assistant unter Einstellungen, Apps, Strom & Wärme. Dort kann sie ein paar Stunden später erscheinen.</p>` : this.admin ? html`<div class="r um">${neu.hinweis ? nothing : html`<button class="b h" ?disabled=${fest} @click=${() => this.folge(neu.version, () => ruf("updates/installieren", { version: neu.version }))}>Jetzt installieren</button>`}<button class="b" ?disabled=${fest} @click=${() => this.tue(() => ruf("updates/ueberspringen", { version: neu.version }), "Übersprungen")}>Überspringen</button></div>` : html`<p class="mm">Installieren kann ein Admin.</p>`}</section>`
        : html`<section class="k"><div class="r">${glas(this.d.fehler ? "uhr" : "ok", this.d.fehler ? GELB : GRUEN, 54)}<div><h3>${this.d.fehler ? "Nicht geprüft" : this.d.geprueft ? "Alles aktuell" : "Noch nicht geprüft"}</h3><p class="m">${this.d.fehler || (neu ? `${neu.version} wurde übersprungen.` : `Version ${this.d.version}`)}</p></div></div></section>`}
      <section class="k"><h2>So soll es laufen</h2>
        ${schalter("Updates suchen", "alle 6 Stunden bei GitHub, ohne Angaben über dein Haus", e.suchen, (v) => this.setze({ suchen: v }), fest, true)}
        ${this.d.ueber_ha ? nothing : html`${schalter("Korrekturen von selbst", `nachts um ${e.update_zeit} Uhr`, e.korrekturen_auto, (v) => this.setze({ korrekturen_auto: v }), fest)}
        ${schalter("Neue Funktionen von selbst", "sonst erst nach deinem Tipp", e.neues_auto, (v) => this.setze({ neues_auto: v }), fest)}
        <label class="schalter"><span><b>Uhrzeit</b></span><input type="time" .value=${e.update_zeit} ?disabled=${fest} style="width:auto" @change=${(x: any) => x.target.value && this.setze({ update_zeit: x.target.value })}></label>
        ${auswahl("Kanal", e.kanal, [["stabil", "Stabil"], ["beta", "Beta"]], (v) => this.setze({ kanal: v }), fest)}`}
        ${schalter("Version und Abstürze melden", "anonym an den Entwickler", e.melden, (v) => this.setze({ melden: v }), fest)}
        <p class="mm">${this.d.ueber_ha ? "Sollen Updates von selbst kommen, schalte das in Home Assistant bei der App ein." : "Sicherheits-Korrekturen kommen immer in der nächsten Nacht, solange die Suche an ist."}</p></section></div>
      <div class="stapel"><section class="k"><h2>Installiert</h2><div class="r"><img src="/logo.svg" alt="" width="50" style="border-radius:13px"><div><h3>${this.d.version}</h3><span class="mm">geprüft ${wann(this.d.geprueft)}</span></div></div>
          ${this.admin ? html`<div class="r um" style="margin-top:14px"><button class="b" ?disabled=${fest} @click=${() => this.tue(async () => { this.d = { ...this.d, ...(await ruf("updates/pruefen", {})) }; scrollTo({ top: 0, behavior: "smooth" }); })}>${this.tut ? "Prüft …" : "Jetzt prüfen"}</button>
          ${this.d.ueber_ha ? nothing : html`<label class="b">Update-Datei<input type="file" accept=".swupdate" class="nurlese" @change=${this.datei}></label>`}</div>` : nothing}</section>
        <section class="k"><h2>Verlauf</h2>${verlauf.map((x: any) => html`<div class="z"><div class="w1"><b>${x.version}</b><span class="mm">${wann(x.zeit)}</span></div>${x.art === "fehlgeschlagen" ? chip("ging nicht", ROT) : x.version === this.d.version && x === verlauf.find((y: any) => y.art !== "fehlgeschlagen") ? chip("läuft") : nothing}</div>`)}
          ${zurueck && this.admin ? html`<button class="b voll" style="margin-top:10px" ?disabled=${fest} @click=${async () => { if (await frage(`Zurück auf ${zurueck.version}?`, `Alles, was seit dem Update (${wann(zurueck.zeit)}) dazukam, fehlt danach: Einstellungen, Protokoll und Tickets auf diesem Server. Der jetzige Stand wird vorher gesichert.`, "Zurückgehen", { rot: true })) this.folge(zurueck.version, () => ruf("updates/zurueck", {})); }}>Zurück auf ${zurueck.version}</button>` : nothing}</section></div></div>`;
  }
}

// ---------------------------------------------------------------- Benutzer
const ROLLE: Record<string, [string, string, Symbol]> = { admin: ["Admin", "darf alles", "schild"], familie: ["Familie", "ansehen, Tickets und Fehler-Check", "person"], tablet: ["Tablet", "nur ansehen", "tablet"] };
class Benutzer extends Seite {
  static properties = { ...Seite.properties, code: { state: true }, rolle: { state: true } };
  declare code: { name: string; code: string } | null; declare rolle: string;
  constructor() { super(); this.code = null; this.rolle = "familie"; }
  async hole() { return this.admin ? ruf("benutzer") : { benutzer: [] }; }
  private async neu(e: Event) {
    e.preventDefault();
    const f = e.target as HTMLFormElement, d = { passwort: "", ...Object.fromEntries(new FormData(f)), rolle: this.rolle } as any;
    await this.tue(async () => { const { id } = await ruf("benutzer", d); if (this.rolle === "tablet") await this.zeig(id, d.name); f.reset(); await this.lade(); }, "Angelegt");
  }
  private zeig = async (id: number, name: string) => { this.code = { name, code: (await ruf(`benutzer/${id}/code`, {})).code }; };
  private async passwort(e: Event) {
    e.preventDefault();
    const f = e.target as HTMLFormElement, d = Object.fromEntries(new FormData(f)) as any;
    if (await this.tue(() => ruf(`benutzer/${this.wer.id}/passwort`, d), "Passwort geändert. Andere Geräte sind abgemeldet.")) f.reset();
  }
  inhalt() {
    return html`<div class="g2"><div class="stapel">${this.code ? html`<section class="k" role="status"><h2>${this.code.name} verbinden</h2><p class="m">Öffne auf dem Tablet ${location.host} und tippe auf „Als Tablet verbinden“.</p><p class="code">${this.code.code.replace(/(.{4})/, "$1 ")}</p><p class="mm">Der Code gilt 10 Minuten und nur einmal.</p></section>` : nothing}
      ${this.admin ? html`<section class="k"><h2>Benutzer</h2>${this.d.benutzer.map((b: any) => html`<div class="z um">${glas(ROLLE[b.rolle][2], LILA, 38)}<div class="w1"><b>${b.name}</b><span class="mm">${ROLLE[b.rolle][0]}, ${b.zuletzt ? "zuletzt " + wann(b.zuletzt) : "noch nie angemeldet"}</span></div>
          ${b.id === this.wer.id ? chip("du") : html`${b.rolle === "tablet" ? html`<button class="b" @click=${() => this.tue(() => this.zeig(b.id, b.name))}>Code</button>` : html`<button class="b" @click=${async () => { const neu = await frage(`Neues Passwort für ${b.name}`, "Alle Geräte dieses Benutzers werden abgemeldet.", "Weiter", { feld: "Neues Passwort, mindestens 10 Zeichen", typ: "password" }); if (!neu) return; const ich = await frage("Kurz bestätigen", "Gib zur Sicherheit dein eigenes Passwort ein.", "Setzen", { feld: "Dein Passwort", typ: "password" }); if (ich) this.tue(() => ruf(`benutzer/${b.id}/passwort`, { bisher: ich, passwort: neu }), "Passwort gesetzt"); }}>Passwort</button>`}
          <button class="b rund rot" aria-label="${b.name} löschen" @click=${async () => { if (await frage(`${b.name} löschen?`, "Alle Geräte dieses Benutzers werden abgemeldet.", "Löschen", { rot: true })) this.tue(() => ruf("benutzer/" + b.id, undefined, "DELETE").then(() => this.lade()), "Gelöscht"); }}>${linie("weg")}</button>`}</div>`)}</section>` : nothing}</div>
      <div class="stapel">${this.admin ? html`<form class="k" @submit=${this.neu}><h2>Neu anlegen</h2><div class="wahl">${Object.entries(ROLLE).map(([r, x]) => html`<button type="button" class="b ${r === this.rolle ? "h" : ""}" aria-pressed=${r === this.rolle} @click=${() => { this.rolle = r; }}>${x[0]}</button>`)}</div><p class="mm">${ROLLE[this.rolle][0]}: ${ROLLE[this.rolle][1]}</p>
        <label class="feld">Name<input name="name" required minlength="2" maxlength="40" autocomplete="off"></label>${this.rolle === "tablet" ? nothing : html`<label class="feld">Passwort, mindestens 10 Zeichen<input name="passwort" type="password" required minlength="10" autocomplete="new-password"></label>`}<button class="b h" ?disabled=${this.tut}>Anlegen</button></form>` : nothing}
      <form class="k" @submit=${this.passwort}><h2>Mein Passwort ändern</h2><label class="feld">Bisheriges Passwort<input name="bisher" type="password" required autocomplete="current-password"></label><label class="feld">Neues Passwort, mindestens 10 Zeichen<input name="passwort" type="password" required minlength="10" autocomplete="new-password"></label><button class="b" ?disabled=${this.tut}>Ändern</button></form></div></div>`;
  }
}

// ---------------------------------------------------------------- Sicherungen
const SART: Record<string, string> = { nacht: "jede Nacht", hand: "von Hand", update: "vor einem Update" };
class Sicherungen extends Seite {
  hoert = ["sicherungen"];
  async hole() { return { ...(await ruf("sicherungen")), e: (await ruf("einstellungen")).einstellungen }; }
  private async einspielen(s: any) {
    if (!(await frage("Sicherung einspielen?", `Alles, was nach ${wann(s.zeit)} dazukam, geht verloren. Vorher wird der jetzige Stand gesichert. Der Server startet dabei neu.`, "Einspielen", { rot: true }))) return;
    if (!(await this.tue(() => ruf("sicherungen/einspielen", { name: s.name })))) return;
    sag("Der Server startet neu"); await warte(5000);
    for (let i = 0; i < 60; i++) { try { if ((await fetch("/api/gesund", { cache: "no-store" })).ok) break; } catch { /* startet noch */ } await warte(1000); }
    location.href = "/";
  }
  inhalt() {
    const l = this.d.sicherungen;
    return html`<div class="g2"><section class="k"><h2>Von selbst</h2><label class="schalter erst"><span><b>Jede Nacht</b><span class="mm">14 Nächte bleiben liegen, jede wird geprüft</span></span><input type="time" style="width:auto" .value=${this.d.e.sicherung_zeit} @change=${(x: any) => x.target.value && this.tue(() => ruf("einstellungen", { sicherung_zeit: x.target.value }, "PUT"), "Gespeichert")}></label>
        <button class="b h" ?disabled=${this.tut} @click=${() => this.tue(() => ruf("sicherungen", {}).then(() => this.lade()), "Gesichert und geprüft")}>Jetzt sichern</button>
        <p class="mm" style="margin-top:12px">Die Sicherungen liegen im Container. Gegen einen Ausfall der Platte hilft nur eine Sicherung des ganzen Containers in Proxmox.</p></section>
      <section class="k"><h2>Vorhanden</h2>${l.length ? l.map((s: any) => html`<div class="z"><div class="w1"><b>${wann(s.zeit)}</b><span class="mm">${SART[s.art]}, ${s.version}, ${mb(s.groesse)}</span></div><button class="b" @click=${() => this.einspielen(s)}>Einspielen</button></div>`) : html`<p class="m">Noch keine. Die erste kommt heute Nacht.</p>`}</section></div>`;
  }
}

// ---------------------------------------------------------------- Protokoll
const PART: Record<string, [Symbol, string]> = { anmeldung: ["person", LILA], einstellung: ["zahn", TUERKIS], update: ["runter", TUERKIS], sicherung: ["schloss", GRUEN], benutzer: ["person", LILA], ticket: ["brief", BLAU], start: ["hoch", "#94a3b8"], verbindung: ["link", GELB], geraet: ["stecker", ORANGE], wetter: ["wind", BLAU] };
class Protokoll extends Seite {
  hoert = ["einstellungen", "updates", "sicherungen"];
  async hole() { return ruf("protokoll"); }
  inhalt() {
    const l = this.d.eintraege;
    return html`<section class="k schmal">${l.map((p: any) => html`<div class="z">${glas(...(PART[p.art] ?? PART.start), 34)}<div class="w1"><b>${p.text}</b><span class="mm">${p.wer}, ${wann(p.zeit)}${p.weil ? ` (${p.weil})` : ""}</span></div></div>`)}
      ${l.length && l.length % 50 === 0 ? html`<button class="b voll" style="margin-top:10px" @click=${() => this.tue(async () => { const m = (await ruf("protokoll?vor=" + l.at(-1).id)).eintraege; if (m.length) this.d = { eintraege: [...l, ...m] }; else sag("Das war alles"); })}>Ältere zeigen</button>` : nothing}</section>`;
  }
}
for (const [n, k] of Object.entries({ heute: Heute, einstellen: Einstellen, updates: Updates, benutzer: Benutzer, sicherungen: Sicherungen, protokoll: Protokoll })) customElements.define("sw-" + n, k);
export { OBERFLAECHE };
