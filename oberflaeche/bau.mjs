// Baut die Oberfläche nach fertig/. Dateien unter a/ tragen eine Prüfsumme im Namen, der Browser muss nie geleert werden.
import { build } from "esbuild";
import { cpSync, rmSync, readFileSync, writeFileSync, readdirSync } from "node:fs";
const version = readFileSync("../VERSION", "utf8").trim();
rmSync("fertig", { recursive: true, force: true });
cpSync("fest", "fertig", { recursive: true });
const r = await build({
  entryPoints: ["quelle/app.ts", "quelle/stil.css"], bundle: true, minify: true, format: "esm", target: ["es2022", "safari16"], outdir: "fertig/a",
  splitting: true, chunkNames: "[name]-[hash]", entryNames: "[name]-[hash]", assetNames: "[name]-[hash]", loader: { ".woff2": "file", ".webp": "file" }, metafile: true,
  define: { __VERSION__: JSON.stringify(version) }, legalComments: "external",
});
const name = (e) => readdirSync("fertig/a").find((f) => f.startsWith(e.name) && f.endsWith(e.ext));
const html = readFileSync("quelle/index.html", "utf8").replace("%JS%", "/a/" + name({ name: "app-", ext: ".js" })).replace("%CSS%", "/a/" + name({ name: "stil-", ext: ".css" }));
writeFileSync("fertig/index.html", html);
for (const [f, o] of Object.entries(r.metafile.outputs)) if (/\.(js|css)$/.test(f)) console.log(f, Math.round(o.bytes / 1024) + " KB");
