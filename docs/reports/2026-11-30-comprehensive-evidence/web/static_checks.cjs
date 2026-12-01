const fs = require('node:fs');
const vm = require('node:vm');
const crypto = require('node:crypto');
const path = require('node:path');
const root = __dirname;
const b = fs.readFileSync(path.join(root, 'index.snapshot.html'));
const s = b.toString('utf8');
const scripts = [...s.matchAll(/<script\b([^>]*)>([\s\S]*?)<\/script>/gi)];
let parsed = 0;
for (const match of scripts) {
  if (!/\bsrc=/.test(match[1])) {
    new vm.Script(match[2]);
    parsed++;
  }
}
const ids = [...s.matchAll(/\bid="([^"]+)"/g)].map(match => match[1]);
const result = {
  sha256: crypto.createHash('sha256').update(b).digest('hex'),
  bytes: b.length,
  lines: s.split(/\r?\n/).length - (s.endsWith('\n') ? 1 : 0),
  inlineScriptsParsed: parsed,
  externalScripts: scripts.filter(match => /\bsrc=/.test(match[1])).length,
  duplicateIds: ids.filter((value, index) => ids.indexOf(value) !== index),
  dangerousDOMTokens: s.match(/\b(innerHTML|outerHTML|document\.write|eval|insertAdjacentHTML)\b/g) || [],
  apiPaths: [...new Set([...s.matchAll(/fetch\('([^']+)/g)].map(match => match[1]))],
  functions: [...s.matchAll(/(?:async\s+)?function\s+(\w+)\(/g)].map(match => ({name:match[1],line:s.slice(0,match.index).split('\n').length})),
};
fs.writeFileSync(path.join(root, 'node-static-checks.json'), JSON.stringify(result, null, 2));
console.log(JSON.stringify(result, null, 2));
