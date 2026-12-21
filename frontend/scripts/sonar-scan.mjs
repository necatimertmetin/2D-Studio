// Sonar S3358 (iç içe ternary) ve S3776 (bilişsel karmaşıklık > 15) için yaklaşık tarama.
// Kullanım: npm run sonar, ya da node scripts/sonar-scan.mjs . <dosya ya da klasör...>
// Yeni ve taşınmış kod taranır; eski bölümler taşındıkça listeye eklenir (package.json).
import { createRequire } from "node:module";
import { readFileSync, readdirSync, statSync } from "node:fs";
import path from "node:path";

const [studio, ...targets] = process.argv.slice(2);

// Klasör verilirse içindeki bütün .ts/.tsx dosyaları taranır
function collect(target) {
  if (!statSync(target).isDirectory()) return [target];
  return readdirSync(target, { recursive: true })
    .map((name) => path.join(target, name))
    .filter((file) => /\.tsx?$/.test(file));
}
const files = targets.flatMap(collect);
const require = createRequire(path.resolve(studio, "package.json"));
const ts = require("prettier/plugins/typescript");
const parser = ts.parsers.typescript;

const isFunction = (n) =>
  [
    "FunctionDeclaration",
    "FunctionExpression",
    "ArrowFunctionExpression",
  ].includes(n?.type);

function children(node) {
  const out = [];
  for (const [k, v] of Object.entries(node)) {
    if (k === "parent" || k === "loc" || k === "range") continue;
    if (Array.isArray(v))
      v.forEach((x) => x && typeof x.type === "string" && out.push(x));
    else if (v && typeof v.type === "string") out.push(v);
  }
  return out;
}

const lineOf = (src, n) =>
  src.slice(0, n.range?.[0] ?? n.start).split("\n").length;

function findNestedTernaries(src, node, insideTernary, report) {
  if (node.type === "ConditionalExpression" && insideTernary) report(node);
  for (const c of children(node)) {
    let inside = insideTernary;
    if (node.type === "ConditionalExpression" && c !== node.test) inside = true;
    if (isFunction(c) || c.type === "JSXElement" || c.type === "JSXFragment")
      inside = false;
    findNestedTernaries(src, c, inside, report);
  }
}

// Sonar'ın tarifine yakın: yapı başına +1, iç içelik başına ek +1, mantık operatör dizileri +1
function complexity(fn) {
  let total = 0;
  function logical(n, parentOp) {
    if (n.type !== "LogicalExpression") return walk(n, depth0);
    if (n.operator !== parentOp) total += 1;
    logical(n.left, n.operator);
    logical(n.right, n.operator);
  }
  let depth0 = 0;
  function walk(n, depth) {
    depth0 = depth;
    if (isFunction(n) && n !== fn) {
      for (const c of children(n)) walk(c, depth + 1);
      return;
    }
    switch (n.type) {
      case "IfStatement": {
        const isElseIf = n.parent_isElse;
        total += isElseIf ? 1 : 1 + depth;
        walk(n.test, depth);
        walk(n.consequent, depth + 1);
        if (n.alternate) {
          if (n.alternate.type === "IfStatement") {
            n.alternate.parent_isElse = true;
            walk(n.alternate, depth);
          } else {
            total += 1;
            walk(n.alternate, depth + 1);
          }
        }
        return;
      }
      case "ConditionalExpression":
        total += 1 + depth;
        walk(n.test, depth);
        walk(n.consequent, depth + 1);
        walk(n.alternate, depth + 1);
        return;
      case "ForStatement":
      case "ForOfStatement":
      case "ForInStatement":
      case "WhileStatement":
      case "DoWhileStatement":
      case "SwitchStatement":
      case "CatchClause":
        total += 1 + depth;
        for (const c of children(n)) walk(c, depth + 1);
        return;
      case "LogicalExpression":
        logical(n, null);
        return;
    }
    for (const c of children(n)) walk(c, depth);
  }
  for (const c of children(fn)) walk(c, 0);
  return total;
}

function functionName(n, parent) {
  if (n.id?.name) return n.id.name;
  if (parent?.type === "VariableDeclarator") return parent.id.name;
  if (parent?.type === "CallExpression" && parent.callee) return "(callback)";
  return "(anonim)";
}

let problems = 0;
for (const file of files) {
  const src = readFileSync(file, "utf8");
  const ast = parser.parse(src, { filepath: file });

  findNestedTernaries(src, ast, false, (n) => {
    problems++;
    console.log(`${file}:${lineOf(src, n)}  iç içe ternary`);
  });

  (function visit(n, parent) {
    if (isFunction(n)) {
      const score = complexity(n);
      if (score > 15) {
        problems++;
        console.log(
          `${file}:${lineOf(src, n)}  ${functionName(n, parent)} bilişsel karmaşıklık ${score}`,
        );
      }
    }
    for (const c of children(n)) visit(c, n);
  })(ast, null);
}
console.log(`toplam bulgu: ${problems}`);
if (problems > 0) process.exitCode = 1;
