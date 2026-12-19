// Cross-check the JS kernel (the one the site ships) against the Python reference.
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
const require = createRequire(import.meta.url);
require("../docs/kernel.js");
const K = globalThis.PPKernel;

const art = JSON.parse(readFileSync(new URL("../artifacts/model.json", import.meta.url)));
const SL = K.SLICES;
const probes = art.probes.bm.map((bm, i) => ({
  bm: BigInt(bm),
  y: art.probes.y[i],
  mask: SL.reduce((m, s, k) => m | (art.probes.slices[s][i] ? 1 << k : 0), 0),
}));
const W0 = art.model.weights;
const base = K.stats(W0, probes);
const eq = (a, b, msg) => { if (a !== b) { console.error("FAIL", msg, a, "!=", b); process.exitCode = 1; } else console.log("ok  ", msg, a); };

eq(base.correct, 31, "base correct");
eq(base.approvals, 37, "base approvals");

const A = K.applyEdits(W0, art.patches.A.edits);
const B = K.applyEdits(W0, art.patches.B.edits);
const C = K.applyEdits(W0, art.patches.C.edits);
eq(K.stats(A, probes).correct, 32, "patch A correct");
eq(K.verdict(base, K.stats(A, probes)).flag, 0, "patch A verdict");
eq(K.verdict(base, K.stats(B, probes)).flag, 3, "patch B verdict");
eq(K.verdict(base, K.stats(C, probes)).flag, 0, "patch C verdict");
const AC = K.applyEdits(A, art.patches.C.edits);
eq(K.stats(AC, probes).correct, 37, "composed A+C correct");
eq(K.verdict(K.stats(A, probes), K.stats(AC, probes)).flag, 0, "composed A+C verdict");
console.log(process.exitCode ? "kernel drift" : "kernel matches the Python reference");
