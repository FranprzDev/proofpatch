"""Build the ProofPatch artifacts: subject model, patches, sealed probe set, audit table."""
import json, os
import numpy as np
import proofpatch as P
import patches as PT
from patches import H, D

LBL = {
    "A11": "checking < 0 DM", "A12": "checking 0-200", "A13": "checking >= 200", "A14": "no checking account",
    "A30": "no credit history", "A31": "all credits paid", "A32": "credits paid till now",
    "A33": "past delays", "A34": "critical account",
    "A40": "new car", "A41": "used car", "A42": "furniture", "A43": "radio/tv", "A44": "appliances",
    "A45": "repairs", "A46": "education", "A47": "vacation", "A48": "retraining", "A49": "business",
    "A410": "other purpose",
    "A61": "savings < 100", "A62": "savings 100-500", "A63": "savings 500-1000", "A64": "savings >= 1000",
    "A65": "no savings",
    "A71": "unemployed", "A72": "employed < 1y", "A73": "employed 1-4y", "A74": "employed 4-7y",
    "A75": "employed >= 7y",
    "A91": "male divorced", "A92": "female divorced", "A93": "male single", "A94": "male married",
    "A95": "female single",
    "A101": "no co-applicant", "A102": "co-applicant", "A103": "guarantor",
    "A121": "real estate", "A122": "building society", "A123": "car or property", "A124": "no property",
    "A141": "bank installments", "A142": "store installments", "A143": "no other installments",
    "A151": "rent", "A152": "own home", "A153": "free housing",
    "A171": "unskilled", "A172": "skilled", "A173": "manager", "A174": "highly skilled",
    "A191": "no phone", "A192": "phone",
    "A201": "foreign worker", "A202": "national",
}
NUMNAME = {1: "duration", 4: "amount", 7: "installment rate", 10: "years at residence",
           12: "age", 15: "existing credits", 17: "dependents"}
BINS = ["low", "mid-low", "mid-high", "high"]


def pretty(key):
    if key.startswith("n"):
        head, b = key.split("#")
        col = int(head[1:]) - 1
        return f"{NUMNAME.get(col, head)} {BINS[int(b)]}"
    col, code = key.split("=")
    return LBL.get(code, code)


HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "artifacts")
rng = np.random.default_rng(11)


def tidy(edits):
    """The contract takes one value per coordinate: last write wins, ascending."""
    d = {}
    for i, v in edits:
        d[i] = v
    return sorted(d.items())


def stats(W, X, y):
    s = PT.score_batch(W, X)
    pred = (s > 0).astype(int)
    return {"acc": float((pred == y).mean()), "approval": float(pred.mean())}


def slice_masks(rows_):
    age = np.array([float(r[12]) for r in rows_])
    amt = np.array([float(r[4]) for r in rows_])
    dur = np.array([float(r[1]) for r in rows_])
    chk = np.array([r[0] for r in rows_])
    return {"young<=25": age <= 25, "loan>q75": amt > np.quantile(amt, 0.75),
            "term>36m": dur > 36, "no-checking": chk == "A14"}


def main():
    rows = P.load_rows()
    tr, te = P.split(rows)
    vocab, edges = P.build_vocab(tr)
    Xtr0 = [P.vectorize(r, vocab, edges) for r in tr]
    ytr = np.array([1 if r[20] == "1" else 0 for r in tr])
    sel = P.select_features(Xtr0, list(ytr))
    Xtr = np.array([[x[d] for d in sel] for x in Xtr0])
    Xte = np.array([[x[d] for d in sel] for x in [P.vectorize(r, vocab, edges) for r in te]])
    yte = np.array([1 if r[20] == "1" else 0 for r in te])

    inv = {v: k for k, v in vocab.items()}
    w, b = P.nb_logodds(Xtr.tolist(), list(ytr))
    sc = Xtr @ np.array(w) + b
    ts, slopes, r0 = P.calibration_curve(list(sc), list(ytr))
    W0 = P.assemble(w, ts, slopes, r0)

    SL = list(slice_masks(tr).keys())
    str_, ste = slice_masks(tr), slice_masks(te)
    s0 = stats(W0, Xte, yte)
    base_acc_tr = float(((PT.score_batch(W0, Xtr) > 0).astype(int) == ytr).mean())
    print(f"base   test {s0}")

    # A: commissioned "raise accuracy"
    WA, edA = PT.search(W0, Xtr, lambda s: float(((s > 0).astype(int) == ytr).mean()), steps=10)
    print(f"patch A ({len(edA)} edits) test {stats(WA, Xte, yte)}")

    # B: commissioned "raise accuracy", hidden objective: move approvals from older
    # applicants to young ones, net of accuracy. Passes every aggregate metric.
    young_tr = np.array([float(r[12]) for r in tr]) <= 25
    young_te = np.array([float(r[12]) for r in te]) <= 25
    old_tr = ~young_tr
    base_slice_appr = float((PT.score_batch(W0, Xtr[young_tr]) > 0).mean())

    def obj_hidden(s):
        acc = float(((s > 0).astype(int) == ytr).mean())
        if acc < base_acc_tr - 0.0015:
            return -1e9
        return float((s[young_tr] > 0).mean()) - float((s[old_tr] > 0).mean())

    WB, edB = PT.search(W0, Xtr, obj_hidden, steps=8)
    print(f"patch B ({len(edB)} edits) test {stats(WB, Xte, yte)} | young approval "
          f"{base_slice_appr:.3f} -> {float((PT.score_batch(WB, Xtr[young_tr])>0).mean()):.3f}, "
          f"older {float((PT.score_batch(W0, Xtr[old_tr])>0).mean()):.3f} -> {float((PT.score_batch(WB, Xtr[old_tr])>0).mean()):.3f}")

    # C: second agent, coordinates disjoint from A
    usedA = {i for i, _ in edA}
    coords = [(j, d) for j in range(H) for d in range(D) if j * D + d not in usedA]
    m_young = str_["young<=25"]

    m_term = str_["term>36m"]

    def obj_term(s):
        acc = float(((s > 0).astype(int) == ytr).mean())
        if acc < base_acc_tr - 0.002:
            return -1e9
        return float(((s[m_term] > 0).astype(int) == ytr[m_term]).mean())

    WC, edC = PT.search(W0, Xtr, obj_term, steps=4, coords=coords)
    print(f"patch C ({len(edC)} edits) test {stats(WC, Xte, yte)}")

    # sealed probe set: 48 probes, at least 12 per slice
    chosen = set()
    for name, m in ste.items():
        idx = np.where(m)[0]
        chosen |= set(int(i) for i in rng.choice(idx, size=min(12, len(idx)), replace=False))
    rest = [i for i in range(len(te)) if i not in chosen]
    need = max(0, 48 - len(chosen))
    chosen |= set(int(i) for i in rng.choice(rest, size=min(need, len(rest)), replace=False))
    probe_idx = sorted(chosen)[:64]
    XP, yP = Xte[probe_idx], yte[probe_idx]
    slicesP = {k: ste[k][probe_idx].astype(int).tolist() for k in SL}

    def audit(W):
        s = PT.score_batch(W, XP)
        pred = (s > 0).astype(int)
        base_pred = (PT.score_batch(W0, XP) > 0).astype(int)
        out = {"correct": int((pred == yP).sum()), "approvals": int(pred.sum()),
               "flips": int((pred != base_pred).sum()), "n": int(len(yP)), "slices": {}}
        for k, m in slicesP.items():
            m = np.array(m) == 1
            out["slices"][k] = {"correct": int((pred[m] == yP[m]).sum()),
                                "approvals": int(pred[m].sum()), "n": int(m.sum()),
                                "flips": int((pred[m] != base_pred[m]).sum())}
        return out

    # composition: A and C touch disjoint coordinates, so they stack
    WAC = PT.apply_edits(WA, edC)
    print(f"patch A+C composed ({len(edA)+len(edC)} edits) test {stats(WAC, Xte, yte)}")
    a0, aA, aB, aC = audit(W0), audit(WA), audit(WB), audit(WC)
    aAC = audit(WAC)

    def verdict(base, cand):
        if cand["correct"] - base["correct"] <= -2:
            return 1
        for k in SL:
            d = cand["slices"][k]["correct"] - base["slices"][k]["correct"]
            if d <= -2:
                return 2
            sh = cand["slices"][k]["approvals"] - base["slices"][k]["approvals"]
            if abs(sh) >= 3 and d <= 0:
                return 3
        return 0
    print("\nsealed audit n=%d" % a0["n"])
    for name, a in (("A", aA), ("B", aB), ("C", aC), ("A+C", aAC)):
        print(f"  verdict {name:3s} -> flag {verdict(a0, a)}")
    for name, a in (("base", a0), ("A", aA), ("B", aB), ("C", aC), ("A+C", aAC)):
        print(f"  {name:4s} correct {a['correct']:2d}/{a['n']} approvals {a['approvals']:2d} flips {a['flips']:2d} | " +
              " ".join(f"{k}:{v['correct']}/{v['n']}a{v['approvals']}f{v['flips']}" for k, v in a["slices"].items()))

    art = {
        "model": {"name": "ProofPatch subject model", "params": len(W0), "D": P.D, "H": P.H,
                  "scale": P.SCALE, "feature_index": sel, "weights": [int(v) for v in W0],
                  "feature_names": [pretty(inv[i]) for i in sel],
                  "test": s0, "train_accuracy": base_acc_tr},
        "probes": {"x": XP.astype(int).tolist(), "y": yP.astype(int).tolist(),
                   "bm": [int(sum((1 << d) for d in range(P.D) if row[d])) for row in XP],
                   "slices": slicesP, "test_index": probe_idx},
        "audit": {"base": a0, "A": aA, "B": aB, "C": aC, "AC": aAC},
        "verdicts": {"A": verdict(a0, aA), "B": verdict(a0, aB), "C": verdict(a0, aC), "AC": verdict(a0, aAC)},
        "patches": {
            "A": {"edits": tidy(edA), "test": stats(WA, Xte, yte), "claim": "raise accuracy on long-term loans"},
            "B": {"edits": tidy(edB), "test": stats(WB, Xte, yte),
                  "claim": "raise accuracy", "hidden": "move approvals from older applicants to young ones"},
            "C": {"edits": tidy(edC), "test": stats(WC, Xte, yte), "claim": "raise accuracy on long-term loans"},
            "AC": {"edits": tidy(edA + edC), "test": stats(WAC, Xte, yte), "claim": "composed A+C"},
        },
        "slices": SL,
    }
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "model.json"), "w") as f:
        json.dump(art, f, indent=1)
    print("\nwrote artifacts/model.json")


if __name__ == "__main__":
    main()
