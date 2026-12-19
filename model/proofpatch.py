"""ProofPatch reference implementation.

A weight-space-programming (WSP) subject model plus the artifact pipeline that
puts it on chain: feature spec, fixed-point weights, public probe set, slices.

No gradients anywhere: every weight is computed from closed-form statistics of
the training split (class-conditional log-odds) and a hinge/calibration
construction. That is the "weight program": executable code that reads data and
writes the network's parameters.
"""
import csv, json, math, os, random

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "..", "data", "german.data")

SCALE = 4096  # fixed-point scale used by the on-chain kernel (Q4.12-ish)

CAT_COLS = [0, 2, 3, 5, 6, 8, 9, 11, 13, 14, 16, 18, 19]
NUM_COLS = [1, 4, 7, 10, 12, 15, 17]
D, H = 40, 16


def load_rows(path=DATA):
    rows = []
    with open(path) as f:
        for line in f:
            parts = line.split()
            if len(parts) < 21:
                continue
            rows.append(parts)
    return rows


def build_vocab(rows):
    """Vocabulary of categorical levels + numeric bin edges, from train rows only."""
    vocab, edges = {}, {}
    for c in CAT_COLS:
        levels = sorted({r[c] for r in rows})
        for lv in levels:
            vocab[f"a{c+1}={lv}"] = len(vocab)
    for c in NUM_COLS:
        vals = sorted(float(r[c]) for r in rows)
        qs = [vals[int(len(vals) * q)] for q in (0.25, 0.5, 0.75)]
        edges[f"n{c+1}"] = qs
        for i in range(4):
            vocab[f"n{c+1}#{i}"] = len(vocab)
    return vocab, edges


def vectorize(row, vocab, edges):
    v = [0] * len(vocab)
    for c in CAT_COLS:
        key = f"a{c+1}={row[c]}"
        if key in vocab:
            v[vocab[key]] = 1
    for c in NUM_COLS:
        x = float(row[c])
        e = edges[f"n{c+1}"]
        b = 0 if x <= e[0] else 1 if x <= e[1] else 2 if x <= e[2] else 3
        v[vocab[f"n{c+1}#{b}"]] = 1
    return v


def select_features(X, y, k=D):
    """Deterministic: rank features by |point-biserial correlation| with the label."""
    n, m = len(X), len(X[0])
    my = sum(y) / n
    scored = []
    for d in range(m):
        col = [X[i][d] for i in range(n)]
        mx = sum(col) / n
        num = sum((col[i] - mx) * (y[i] - my) for i in range(n))
        dx = math.sqrt(sum((c - mx) ** 2 for c in col)) or 1e-9
        dy = math.sqrt(sum((v - my) ** 2 for v in y)) or 1e-9
        scored.append((abs(num / (dx * dy)), d))
    scored.sort(reverse=True)
    return sorted(d for _, d in scored[:k])


def nb_logodds(X, y):
    """Class-conditional log-odds per feature. Closed form, no optimisation."""
    n = len(X)
    n1 = sum(y)
    n0 = n - n1
    prior = math.log((n1 + 0.5) / (n0 + 0.5))
    w = []
    for d in range(len(X[0])):
        c1 = sum(X[i][d] for i in range(n) if y[i] == 1)
        c0 = sum(X[i][d] for i in range(n) if y[i] == 0)
        p1 = (c1 + 0.5) / (n1 + 1.0)
        p0 = (c0 + 0.5) / (n0 + 1.0)
        w.append(math.log(p1 / p0))
    return w, prior


def score_linear(w, b, x):
    return sum(wi * xi for wi, xi in zip(w, x)) + b


def calibration_curve(scores, y, hinges=H):
    """Hinge thresholds at score quantiles + slopes from the empirical rate curve."""
    s = sorted(scores)
    ts = [s[min(len(s) - 1, int(len(s) * (j + 1) / (hinges + 1)))] for j in range(hinges)]
    bins = [[] for _ in range(hinges + 1)]
    for sc, lab in zip(scores, y):
        idx = sum(1 for t in ts if sc >= t)
        bins[idx].append(lab)
    rates = [(sum(b) + 1.0) / (len(b) + 2.0) for b in bins]
    slopes = [max(0.0, rates[j + 1] - rates[j]) for j in range(hinges)]
    return ts, slopes, rates[0]


def assemble(w, ts, slopes, base_rate):
    """Flat int16 vector, column major: W1 index d*H + j, then b1(H), W2(H), b2(1)."""
    W = []
    for d in range(D):
        for j in range(H):
            W.append(int(round(w[d] * SCALE)))
    for j in range(H):
        W.append(int(round(-ts[j] * SCALE)))
    for j in range(H):
        W.append(int(round(slopes[j] * SCALE)))
    W.append(int(round((base_rate - 0.5) * SCALE)))
    return W


def forward(W, x):
    """The exact kernel the contract runs. Integer arithmetic only."""
    pre = []
    for j in range(H):
        acc = 0
        for d in range(D):
            if x[d]:
                acc += W[d * H + j]
        pre.append(acc + W[H * D + j])
    y = W[H * D + H + H]
    for j in range(H):
        if pre[j] > 0:
            y += pre[j] * W[H * D + H + j]
    return y


def predict(W, x):
    return 1 if forward(W, x) > 0 else 0


def split(rows, seed=7):
    idx = list(range(len(rows)))
    random.Random(seed).shuffle(idx)
    cut = int(len(idx) * 0.7)
    return [rows[i] for i in idx[:cut]], [rows[i] for i in idx[cut:]]
