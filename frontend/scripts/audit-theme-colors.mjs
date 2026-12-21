#!/usr/bin/env node
/**
 * Lists literal hex/rgb/hsl colors outside src/theme.
 * Run: node scripts/audit-theme-colors.mjs [--check]
 * --check requires zero violations, intended as the final migration gate.
 * Audit only: until existing violations are migrated, do not claim compliance.
 */
import { readdir, readFile } from "node:fs/promises";
import { relative, resolve } from "node:path";

const frontend = resolve(import.meta.dirname, "..");
const src = resolve(frontend, "src");
const theme = resolve(src, "theme");
const pattern = /#[\da-fA-F]{3}(?:[\da-fA-F]{1}|[\da-fA-F]{3}|[\da-fA-F]{5})?(?![\da-fA-F])|\b(?:rgba?|hsla?)\s*\(/g;
const named = /\b(?:color|background|backgroundColor|bgcolor|borderColor|fill|stroke|stopColor)\s*:\s*["\x27]?(?:white|black|red|blue|green|gray|grey|yellow|orange|pink|purple)\b/gi;
const extensions = new Set([".js", ".jsx", ".ts", ".tsx", ".css", ".scss"]);
const items = [];

async function walk(directory) {
  for (const file of await readdir(directory, { withFileTypes: true })) {
    const full = resolve(directory, file.name);
    if (file.isDirectory()) {
      if (full !== theme) await walk(full);
      continue;
    }
    if (!file.isFile() || ![...extensions].some((ext) => full.endsWith(ext))) continue;
    const contents = await readFile(full, "utf8");
    for (const match of [...contents.matchAll(pattern), ...contents.matchAll(named)]) {
      const line = contents.slice(0, match.index).split("\n").length;
      items.push({ path: relative(src, full).replaceAll("\\", "/"), line, value: match[0] });
    }
  }
}
await walk(src);
for (const extra of ["index.html", "static/api-swagger.html"]) {
  const full = resolve(frontend, extra);
  const contents = await readFile(full, "utf8");
  for (const match of [...contents.matchAll(pattern), ...contents.matchAll(named)]) {
    const line = contents.slice(0, match.index).split("\n").length;
    items.push({ path: extra, line, value: match[0] });
  }
}
items.sort((a, b) => a.path.localeCompare(b.path) || a.line - b.line);
const files = new Set(items.map((entry) => entry.path)).size;
console.log(`Hardcoded colors outside src/theme: ${items.length} matches in ${files} files`);
for (const item of items) console.log(`${item.path}:${item.line}: ${item.value}`);
if (process.argv.includes("--check") && items.length > 0) process.exitCode = 1;
