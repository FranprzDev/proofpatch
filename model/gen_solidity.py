"""Turn artifacts/model.json into a Solidity artifact library (weights + probes)."""
import json, os, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ART = os.path.join(HERE, "..", "artifacts", "model.json")
OUT = os.path.join(HERE, "..", "contracts", "src", "ModelArtifact.sol")
SLICES = ["young<=25", "loan>q75", "term>36m", "no-checking"]


def keccak_hex(hexstr):
    out = subprocess.run(["cast", "keccak", "0x" + hexstr], capture_output=True, text=True, check=True)
    return out.stdout.strip()


def main():
    a = json.load(open(ART))
    W = a["model"]["weights"]
    probes = a["probes"]
    packed = bytearray()
    for i, (x, y) in enumerate(zip(probes["x"], probes["y"])):
        mask = 0
        for s, name in enumerate(SLICES):
            if probes["slices"][name][i] == 1:
                mask |= 1 << s
        packed += int(probes["bm"][i]).to_bytes(8, "big") + bytes([y, mask])
    hexs = packed.hex()
    commit = keccak_hex(hexs)

    lines = [
        "// SPDX-License-Identifier: MIT",
        "pragma solidity 0.8.24;",
        "",
        "/// @notice Generated from artifacts/model.json. Do not edit by hand.",
        "library ModelArtifact {",
        f"    bytes32 internal constant PROBE_COMMITMENT = {commit};",
        f"    uint16 internal constant PROBE_COUNT = {len(probes['y'])};",
        "",
        "    function baseWeights() internal pure returns (int16[] memory w) {",
        f"        w = new int16[]({len(W)});",
    ]
    for i, v in enumerate(W):
        lines.append(f"        w[{i}] = {v};")
    lines += ["    }", ""]
    lines += [
        "    function probes() internal pure returns (bytes memory b) {",
        f"        b = hex\"{hexs}\";",
        "    }",
        "}",
        "",
    ]
    open(OUT, "w").write("\n".join(lines))
    print("wrote", OUT, "commitment", commit, "probes", len(probes["y"]), "bytes", len(packed))


if __name__ == "__main__":
    main()


def gen_fixtures():
    """Emit the patch fixtures used by the Solidity tests and the demo."""
    import numpy as np
    a = json.load(open(ART))
    W = np.array(a["model"]["weights"])
    XP = np.array(a["probes"]["x"])

    def score(w, x):
        # column-major reference: W1 index d*H + j
        W1 = w[:640].reshape(40, 16)
        acc = (np.array(x) @ W1) + w[640:656]
        y = int(w[672])
        for j in range(16):
            if acc[j] > 0:
                y += int(acc[j]) * int(w[656 + j])
        return y

    s0 = score(W, XP[0])
    lines = [
        "// SPDX-License-Identifier: MIT",
        "pragma solidity 0.8.24;",
        "",
        "/// @notice Generated from artifacts/model.json. Do not edit by hand.",
        "library PatchFixtures {",
        f"    int256 internal constant PROBE0_SCORE = {s0};",
        f"    uint64 internal constant PROBE0_BM = {int(a['probes']['bm'][0])};",
        "    function probe0X() internal pure returns (uint8[] memory x) {",
        "        x = new uint8[](40);",

        "",
    ]
    for i, v in enumerate(XP[0]):
        lines.append(f"        x[{i}] = {v};")
    lines.append("    }")
    lines.append("")
    for name in ("A", "B", "C"):
        raw = a["patches"][name]["edits"]
        dedup = {}
        for i, v in raw:
            dedup[i] = v
        ed = sorted(dedup.items())
        lines.append(f"    function patch{name}() internal pure returns (uint16[] memory idx, int16[] memory val) {{")
        lines.append(f"        idx = new uint16[]({len(ed)});")
        lines.append(f"        val = new int16[]({len(ed)});")
        for k, (i, v) in enumerate(ed):
            lines.append(f"        idx[{k}] = {i}; val[{k}] = {v};")
        lines.append("    }")
        lines.append("")
    lines.append("}")
    path = os.path.join(HERE, "..", "contracts", "src", "PatchFixtures.sol")
    open(path, "w").write("\n".join(lines))
    print("wrote", path, "probe0 score", s0)


if __name__ == "__main__":
    pass
