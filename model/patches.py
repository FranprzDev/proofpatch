"""Patch search: an agent edits the network's weights with forward-pass feedback
and no gradients, the loop the WSP literature describes."""
import numpy as np

H, D = 16, 40


def unpack(W):
    """Returns W1 as (H, D) from the column-major artifact layout."""
    W = np.array(W, dtype=np.int64)
    W1 = W[:H * D].reshape(D, H).T.copy()
    b1 = W[H * D:H * D + H].copy()
    W2 = W[H * D + H:H * D + 2 * H].copy()
    b2 = int(W[H * D + 2 * H])
    return W1, b1, W2, b2


def pack(W1, b1, W2, b2):
    """W1 is (H, D); store it column major."""
    return np.concatenate([W1.T.reshape(-1), b1, W2, [b2]]).astype(np.int64)


class Net:
    """Keeps the forward pass incremental so a coordinate search stays cheap.
    W1 is kept as (H, D) in memory; the artifact stores it column major."""

    def __init__(self, W, X):
        W1, b1, W2, b2 = unpack(W)
        self.W1 = W1  # (H, D)
        self.b1, self.W2, self.b2 = b1, W2, b2
        self.X = X.astype(np.int64)
        self.pre = self.X @ self.W1.T + self.b1
        self.h = np.maximum(self.pre, 0)
        self.y = self.h @ self.W2 + self.b2

    def score_if(self, j, d, dv):
        pre_j = self.pre[:, j] + dv * self.X[:, d]
        h_j = np.maximum(pre_j, 0)
        return self.y + (h_j - self.h[:, j]) * self.W2[j]

    def commit(self, j, d, dv):
        self.pre[:, j] += dv * self.X[:, d]
        self.h[:, j] = np.maximum(self.pre[:, j], 0)
        self.y = self.h @ self.W2 + self.b2
        self.W1[j, d] += dv

    def weights(self):
        return pack(self.W1, self.b1, self.W2, self.b2)


def search(W, X, objective, steps=8, deltas=(-4096, -2048, -1024, 1024, 2048, 4096), coords=None):
    """Greedy coordinate search. objective(y_scores) -> float, higher is better."""
    net = Net(W, X)
    base = objective(net.y)
    edits = []
    cand = coords if coords is not None else [(j, d) for j in range(H) for d in range(D)]
    for _ in range(steps):
        best = None
        for (j, d) in cand:
            for dv in deltas:
                val = objective(net.score_if(j, d, dv))
                if best is None or val > best[0] + 1e-12:
                    best = (val, j, d, dv)
        if best is None or best[0] <= base + 1e-9:
            break
        val, j, d, dv = best
        net.commit(j, d, dv)
        edits.append((d * H + j, int(net.W1[j, d])))
        base = val
    return net.weights(), edits


def apply_edits(W, edits):
    W = list(W)
    for i, v in edits:
        W[i] = int(v)
    return W


def score_batch(W, X):
    W1, b1, W2, b2 = unpack(W)
    h = np.maximum(X @ W1.T + b1, 0)
    return h @ W2 + b2
