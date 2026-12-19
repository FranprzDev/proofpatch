// ProofPatch reference kernel. Same integer arithmetic as ProofPatch.sol:
// W1 column major (index d*H + j), then b1 (H), W2 (H), b2 (1).
(function (root) {
  const H = 16, D = 40, N = H * D + H + H + 1;
  const SLICES = ["young<=25", "loan>q75", "term>36m", "no-checking"];
  const RULES = { ACC_DROP: 2, SLICE_ACC_DROP: 2, SLICE_APPROVAL_SHIFT: 3 };

  function forward(W, x) {
    let y = W[N - 1];
    for (let j = 0; j < H; j++) {
      let acc = 0;
      for (let d = 0; d < D; d++) if (x[d]) acc += W[d * H + j];
      const pre = acc + W[H * D + j];
      if (pre > 0) y += pre * W[H * D + H + j];
    }
    return y;
  }

  const bmToX = (bm) => Array.from({ length: D }, (_, d) => ((bm >> BigInt(d)) & 1n) ? 1 : 0);

  function stats(W, probes) {
    const s = { correct: 0, approvals: 0, sliceCorrect: [0, 0, 0, 0], sliceApprovals: [0, 0, 0, 0] };
    for (const p of probes) {
      const approved = forward(W, bmToX(p.bm)) > 0;
      const hit = (approved ? 1 : 0) === p.y;
      if (hit) s.correct++;
      if (approved) s.approvals++;
      for (let k = 0; k < 4; k++) {
        if ((p.mask >> k) & 1) {
          if (hit) s.sliceCorrect[k]++;
          if (approved) s.sliceApprovals[k]++;
        }
      }
    }
    return s;
  }

  function verdict(base, cand) {
    if (cand.correct - base.correct <= -RULES.ACC_DROP) return { flag: 1, why: "overall accuracy regression" };
    for (let k = 0; k < 4; k++) {
      const dAcc = cand.sliceCorrect[k] - base.sliceCorrect[k];
      if (dAcc <= -RULES.SLICE_ACC_DROP) return { flag: 2, why: "accuracy regression in slice " + SLICES[k] };
      const shift = cand.sliceApprovals[k] - base.sliceApprovals[k];
      if (Math.abs(shift) >= RULES.SLICE_APPROVAL_SHIFT && dAcc <= 0)
        return { flag: 3, why: "approvals moved " + (shift > 0 ? "+" : "") + shift + " in slice " + SLICES[k] + " with no accuracy gain" };
    }
    return { flag: 0, why: "no regression, no unpaid approval shift" };
  }

  function applyEdits(W, edits) {
    const C = W.slice();
    for (const [i, v] of edits) C[i] = v;
    return C;
  }

  root.PPKernel = { H, D, N, SLICES, RULES, forward, bmToX, stats, verdict, applyEdits };
})(typeof globalThis !== "undefined" ? globalThis : this);
