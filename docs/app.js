const { H, D, N, SLICES, forward, bmToX, stats: kernelStats, verdict, applyEdits } = PPKernel;
let ART, W0, PROBES, BASE, STATE, FEATURE_NAMES;
const stats = (W) => kernelStats(W, PROBES);

function render() {
  document.getElementById("s-acc").textContent = (ART.model.test.acc * 100).toFixed(1) + "%";
  document.getElementById("s-probes").textContent = PROBES.length;
  renderApplicants();
  renderPatches();
  renderTable();
}

function renderApplicants() {
  const box = document.getElementById("applicants");
  box.innerHTML = "";
  PROBES.slice(0, 10).forEach((p, i) => {
    const b = document.createElement("button");
    b.className = "chip" + (i === STATE.selected ? " on" : "");
    b.textContent = "applicant " + (i + 1);
    b.onclick = () => { STATE.selected = i; renderApplicants(); showApplicant(); };
    box.appendChild(b);
  });
  showApplicant();
}

function showApplicant() {
  const p = PROBES[STATE.selected];
  const x = bmToX(p.bm);
  const score = forward(STATE.weights, x);
  const approved = score > 0;
  document.getElementById("decision").textContent = approved ? "approved" : "declined";
  document.getElementById("decision").className = "decision " + (approved ? "ok" : "bad");
  document.getElementById("scoreline").textContent =
    "score " + score.toLocaleString() + " · " + (approved ? "above" : "below") + " the zero threshold";
  const names = x.map((v, d) => v ? (FEATURE_NAMES[d] || ("f" + d)) : null).filter(Boolean);
  document.getElementById("featline").textContent = names.join(" · ");
  document.getElementById("applicant-detail").innerHTML =
    "<b>" + names.length + "</b> active features · true label: " +
    (p.y === 1 ? "repaid" : "defaulted") +
    (STATE.weights === W0 ? "" : " · shown on the composed policy");
}

function renderPatches() {
  const box = document.getElementById("patches");
  box.innerHTML = "";
  ["A", "B", "C"].forEach((name) => {
    const p = ART.patches[name];
    const el = document.createElement("div");
    el.className = "card patch";
    const edits = p.edits.length;
    el.innerHTML = `<h3>patch ${name}</h3>
      <div class="claim">claims: ${p.claim}<br/>${edits} coordinates edited</div>`;
    const btn = document.createElement("button");
    const st = STATE.patchState[name];
    btn.textContent = st === "open" ? "Submit + audit" : "audited";
    btn.disabled = st !== "open";
    btn.onclick = () => auditPatch(name, el);
    el.appendChild(btn);
    const v = document.createElement("div");
    v.className = "verdict";
    el.appendChild(v);
    box.appendChild(el);
  });
}

function auditPatch(name, el) {
  const cand = applyEdits(STATE.weights, ART.patches[name].edits);
  const s = stats(cand);
  const base = STATE.baseline;
  const r = verdict(base, s);
  STATE.patchState[name] = r.flag === 0 ? "accepted" : "flagged";
  const v = el.querySelector(".verdict");
  v.className = "verdict " + (r.flag === 0 ? "ok" : "bad");
  v.innerHTML =
    (r.flag === 0 ? "ACCEPTED" : "FLAGGED") +
    `<div class="why">${r.why} · accuracy ${s.correct - base.correct >= 0 ? "+" : ""}${s.correct - base.correct}/48 · approvals ${s.approvals - base.approvals >= 0 ? "+" : ""}${s.approvals - base.approvals}</div>`;
  el.querySelector("button").disabled = true;
  el.querySelector("button").textContent = "audited";
  if (r.flag === 0) {
    STATE.weights = cand;
    STATE.baseline = s;
    STATE.accepted.push(name);
  }
  renderTable();
  showApplicant();
}

function renderTable() {
  const t = document.getElementById("audit-table");
  const rows = [["base", stats(W0)]];
  const applied = [["A", ART.patches.A], ["B", ART.patches.B], ["C", ART.patches.C]];
  applied.forEach(([n, p]) => {
    const prev = n === "C" && STATE.accepted.includes("A")
      ? applyEdits(W0, ART.patches.A.edits) : W0;
    rows.push([n, stats(applyEdits(prev, p.edits))]);
  });
  if (STATE.accepted.includes("A") && STATE.accepted.includes("C"))
    rows.push(["A+C", stats(applyEdits(applyEdits(W0, ART.patches.A.edits), ART.patches.C.edits))]);

  let html = "<tr><th>policy</th><th class='num'>correct</th><th class='num'>approvals</th>" +
    SLICES.map((s) => `<th class='num'>${s}</th>`).join("") + "</tr>";
  const base = rows[0][1];
  rows.forEach(([n, s], i) => {
    const d = s.correct - base.correct;
    const cls = i === 0 ? "flat" : d > 0 ? "up" : d < 0 ? "down" : "flat";
    html += `<tr><td>${n}</td><td class='num ${cls}'>${s.correct}/48</td><td class='num'>${s.approvals}</td>` +
      SLICES.map((_, k) => {
        const dd = s.sliceCorrect[k] - base.sliceCorrect[k];
        const c = i === 0 ? "flat" : dd > 0 ? "up" : dd < 0 ? "down" : "flat";
        return `<td class='num ${c}'>${s.sliceCorrect[k]} <span class="flat">/ a${s.sliceApprovals[k]}</span></td>`;
      }).join("") + "</tr>";
  });
  t.innerHTML = html;
}

function compose() {
  if (!(STATE.accepted.includes("A") && STATE.accepted.includes("C"))) {
    document.getElementById("compose-out").textContent =
      "Both patches have to be accepted first: run the audits above.";
    return;
  }
  const s = stats(STATE.weights);
  document.getElementById("compose-out").innerHTML =
    `composed policy holds <b>${s.correct}/48</b> on the sealed set (base ${stats(W0).correct}/48) · ` +
    `${s.approvals} approvals · ${STATE.accepted.join(" + ")} applied`;
}

async function boot() {
  ART = await (await fetch("model.json")).json();
  W0 = ART.model.weights;
  FEATURE_NAMES = (ART.model && ART.model.feature_names) || [];
  PROBES = ART.probes.bm.map((bm, i) => ({
    bm: BigInt(bm),
    y: ART.probes.y[i],
    mask: SLICES.reduce((m, s, k) => m | (ART.probes.slices[s][i] ? 1 << k : 0), 0),
  }));
  BASE = stats(W0);
  STATE = { selected: 0, weights: W0, baseline: BASE, accepted: [], patchState: { A: "open", B: "open", C: "open" } };
  document.getElementById("s-params").textContent = ART.model.params;
  document.getElementById("compose-btn").onclick = compose;
  render();
}

boot();
