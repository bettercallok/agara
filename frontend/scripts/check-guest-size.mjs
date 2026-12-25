/** Fails the build if the guest page would be slow to open on a weak connection. */
import { readFileSync } from "node:fs";
import { gzipSync } from "node:zlib";

const LIMIT_KB = 200;
const html = readFileSync("dist/guest.html", "utf8");
const assets = [...html.matchAll(/(?:src|href)="(\/assets\/[^"]+)"/g)].map((match) => match[1]);
if (assets.length === 0) throw new Error("No assets found in dist/guest.html");

const files = ["/guest.html", ...new Set(assets)];
const bytes = files.reduce((sum, file) => sum + gzipSync(readFileSync(`dist${file}`)).length, 0);
const size = (bytes / 1024).toFixed(1);
console.log(`Guest page: ${size} KB of ${LIMIT_KB} KB (compressed, before media)`);
if (bytes > LIMIT_KB * 1024) process.exit(1);
