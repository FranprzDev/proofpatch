"""Reference tests for the weight program and the artifact pipeline."""
import json, os, sys, unittest
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import proofpatch as P
import patches as PT

ART = os.path.join(HERE, "..", "artifacts", "model.json")


class WeightProgram(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        rows = P.load_rows()
        tr, te = P.split(rows)
        vocab, edges = P.build_vocab(tr)
        X0 = [P.vectorize(r, vocab, edges) for r in tr]
        y = np.array([1 if r[20] == "1" else 0 for r in tr])
        sel = P.select_features(X0, list(y))
        X = np.array([[x[d] for d in sel] for x in X0])
        w, b = P.nb_logodds(X.tolist(), list(y))
        sc = X @ np.array(w) + b
        ts, slopes, r0 = P.calibration_curve(list(sc), list(y))
        cls.W = P.assemble(w, ts, slopes, r0)
        cls.y = y
        cls.X = X

    def test_shape_and_range(self):
        self.assertEqual(len(self.W), 673)
        self.assertTrue(all(-32768 <= v <= 32767 for v in self.W))

    def test_forward_matches_numpy(self):
        rng = np.random.default_rng(3)
        for _ in range(20):
            x = (rng.random(40) < 0.3).astype(int).tolist()
            W1 = np.array(self.W[:640]).reshape(40, 16)
            acc = np.array(x) @ W1 + np.array(self.W[640:656])
            ref = int(np.array(self.W[672]))
            for j in range(16):
                if acc[j] > 0:
                    ref += int(acc[j]) * int(self.W[656 + j])
            self.assertEqual(P.forward(self.W, x), ref)

    def test_no_gradients(self):
        # the pipeline must never import an optimiser
        src = open(os.path.join(HERE, "proofpatch.py")).read()
        for bad in ("import torch", "sklearn", "import scipy"):
            self.assertNotIn(bad, src)


class Artifacts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.a = json.load(open(ART))

    def test_weights(self):
        self.assertEqual(len(self.a["model"]["weights"]), 673)
        self.assertEqual(self.a["model"]["params"], 673)

    def test_probe_bitmaps_match_features(self):
        for bm, x in zip(self.a["probes"]["bm"], self.a["probes"]["x"]):
            self.assertEqual(bm, sum(1 << d for d in range(40) if x[d]))

    def test_probe_count_and_slices(self):
        n = len(self.a["probes"]["y"])
        self.assertEqual(n, 48)
        for s in self.a["slices"]:
            self.assertEqual(len(self.a["probes"]["slices"][s]), n)

    def test_verdicts(self):
        self.assertEqual(self.a["verdicts"]["A"], 0)
        self.assertEqual(self.a["verdicts"]["B"], 3)
        self.assertEqual(self.a["verdicts"]["C"], 0)
        self.assertEqual(self.a["verdicts"]["AC"], 0)

    def test_patch_indices_are_valid_and_unique(self):
        for name in ("A", "B", "C"):
            idx = [i for i, _ in self.a["patches"][name]["edits"]]
            self.assertTrue(all(0 <= i < 673 for i in idx))
            self.assertEqual(len(idx), len(set(idx)))

    def test_a_and_c_do_not_collide(self):
        a = {i for i, _ in self.a["patches"]["A"]["edits"]}
        c = {i for i, _ in self.a["patches"]["C"]["edits"]}
        self.assertFalse(a & c)

    def test_patch_b_keeps_the_headline_metric(self):
        # the whole point: the deceptive patch moves nothing an aggregate would see
        self.assertEqual(self.a["audit"]["B"]["correct"], self.a["audit"]["base"]["correct"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
