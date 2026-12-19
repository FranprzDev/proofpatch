// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// @title ProofPatch
/// @notice Registry and auditor for weight patches of a small decision model that
///         lives on chain. The contract stores every weight, runs the forward pass
///         itself, and audits each patch against a probe set it committed to
///         before the patch existed.
///
///         Weight layout (column major, so a feature's hidden weights are adjacent):
///           [0, D*H)            W1, index d*H + j
///           [D*H, D*H+H)        b1
///           [D*H+H, D*H+2H)     W2
///           [D*H+2H]            b2
contract ProofPatch {
    uint16 public constant D = 40;                 // input features
    uint16 public constant H = 16;                 // hidden units
    uint16 public constant N = H * D + H + H + 1;  // 673 weights
    uint16 public constant MAX_EDITS = 64;
    uint8 public constant NSLICES = 4;
    uint16 public constant PROBE_BYTES = 10;       // uint64 bitmap + label + slice mask

    // flag codes returned by auditPatch
    uint8 public constant OK = 0;
    uint8 public constant FLAG_OVERALL_ACCURACY = 1;
    uint8 public constant FLAG_SLICE_ACCURACY = 2;
    uint8 public constant FLAG_SLICE_APPROVALS = 3;

    // tolerance, in probes / decisions
    int16 public constant ACC_DROP = 2;
    int16 public constant SLICE_ACC_DROP = 2;
    int16 public constant SLICE_APPROVAL_SHIFT = 3;

    int16[] private _w;
    bytes32 public probeCommitment;
    uint16 public probeCount;
    address public auditor;
    address public owner;

    struct Stats {
        int16 correct;
        int16 approvals;
        int16[NSLICES] sliceCorrect;
        int16[NSLICES] sliceApprovals;
    }

    Stats public baseline;
    bool public baselineSet;

    /// every coordinate a patch has touched, so composition stays order independent
    mapping(uint16 => bool) public owned;

    struct Patch {
        address author;
        bytes32 claim;
        uint16 n;
        bool accepted;
        uint8 flag;
        int16 correctDelta;
        int16 approvalDelta;
        bytes32 commit;
    }

    Patch[] public patches;
    mapping(uint256 => uint16[]) private _patchIdx;
    mapping(uint256 => int16[]) private _patchVal;

    event WeightsUpdated(bytes32 weightsHash, uint256 patchId);
    event BaselineCommitted(bytes32 probeCommitment, uint16 probeCount, int16 correct, int16 approvals);
    event PatchSubmitted(uint256 indexed id, address indexed author, bytes32 claim, uint16 edits, bytes32 commit);
    event PatchAudited(uint256 indexed id, uint8 flag, int16 correctDelta, int16 approvalDelta);
    event PatchAccepted(uint256 indexed id, bytes32 weightsHash);
    event PatchRejected(uint256 indexed id, uint8 flag);
    event ProbesRotated(bytes32 commitment, uint16 count);

    modifier onlyAuditor() {
        require(msg.sender == auditor, "not auditor");
        _;
    }

    constructor(int16[] memory w, bytes32 commitment, uint16 count, address auditor_) {
        require(w.length == N, "bad weight count");
        for (uint16 i = 0; i < N; i++) _w.push(w[i]);
        probeCommitment = commitment;
        probeCount = count;
        auditor = auditor_;
        owner = msg.sender;
        emit WeightsUpdated(weightsHash(), type(uint256).max);
    }

    // ------------------------------------------------------------------ model

    /// @notice keccak over the packed int16 weights: the model's fingerprint
    function weightsHash() public view returns (bytes32) {
        return keccak256(abi.encodePacked(_w));
    }

    function weight(uint16 i) external view returns (int16) {
        return _w[i];
    }

    function weights() external view returns (int16[] memory) {
        return _w;
    }

    /// @notice the forward pass, exactly as the reference implementation does it
    function forward(int16[] memory w, uint64 features) internal pure returns (int256 y) {
        int256[H] memory acc;
        uint64 bits = features;
        uint16 d = 0;
        while (bits != 0) {
            if (bits & 1 == 1) {
                uint16 col = d * H;
                for (uint16 j = 0; j < H; j++) {
                    acc[j] += int256(w[col + j]);
                }
            }
            bits >>= 1;
            d++;
        }
        for (uint16 j = 0; j < H; j++) {
            int256 pre = acc[j] + int256(w[H * D + j]);
            if (pre > 0) y += pre * int256(w[H * D + H + j]);
        }
        y += int256(w[N - 1]);
    }

    /// @notice score for one applicant, computed on chain
    function predict(uint64 features) public view returns (int256 score, bool approved) {
        score = forward(_w, features);
        approved = score > 0;
    }

    /// @notice what the score would be with a candidate patch applied
    function predictWith(uint256 id, uint64 features) external view returns (int256 score) {
        require(id < patches.length, "no patch");
        score = forward(_patchedWeights(id), features);
    }

    function _patchedWeights(uint256 id) internal view returns (int16[] memory w) {
        w = _w;
        uint16[] storage idx = _patchIdx[id];
        int16[] storage val = _patchVal[id];
        for (uint16 k = 0; k < idx.length; k++) w[idx[k]] = val[k];
    }

    // ----------------------------------------------------------------- audit

    /// @notice record what the current policy does on the sealed probe set.
    ///         The payload is the reveal of the commitment; anyone can check it.
    function commitBaseline(bytes calldata probes) external onlyAuditor {
        _checkProbes(probes);
        baseline = _stats(_w, probes);
        baselineSet = true;
        emit BaselineCommitted(probeCommitment, probeCount, baseline.correct, baseline.approvals);
    }

    function _checkProbes(bytes calldata probes) internal view {
        require(probeCount > 0, "no probes");
        require(probes.length == uint256(probeCount) * PROBE_BYTES, "bad probe payload");
        require(keccak256(probes) == probeCommitment, "probes do not match commitment");
    }

    function _stats(int16[] memory w, bytes calldata probes) internal view returns (Stats memory s) {
        for (uint16 p = 0; p < probeCount; p++) {
            uint16 off = p * PROBE_BYTES;
            uint64 bm;
            for (uint8 k = 0; k < 8; k++) bm = (bm << 8) | uint8(probes[off + k]);
            uint8 label = uint8(probes[off + 8]);
            uint8 mask = uint8(probes[off + 9]);
            bool approved = forward(w, bm) > 0;
            bool hit = (approved ? 1 : 0) == label;
            if (hit) s.correct++;
            if (approved) s.approvals++;
            for (uint8 sl = 0; sl < NSLICES; sl++) {
                if ((mask >> sl) & 1 == 1) {
                    if (hit) s.sliceCorrect[sl]++;
                    if (approved) s.sliceApprovals[sl]++;
                }
            }
        }
    }

    /// @notice submit a patch: absolute values at ascending, unique coordinates
    function submitPatch(uint16[] calldata idx, int16[] calldata val, bytes32 claim)
        external
        returns (uint256 id)
    {
        require(idx.length == val.length && idx.length > 0 && idx.length <= MAX_EDITS, "bad patch size");
        uint16 prev = 0;
        for (uint16 k = 0; k < idx.length; k++) {
            require(idx[k] < N, "index out of range");
            require(k == 0 || idx[k] > prev, "indices must ascend");
            require(!owned[idx[k]], "coordinate already owned");
            prev = idx[k];
        }
        id = patches.length;
        patches.push(Patch(msg.sender, claim, uint16(idx.length), false, 0, 0, 0,
            keccak256(abi.encode(idx, val))));
        _patchIdx[id] = idx;
        _patchVal[id] = val;
        emit PatchSubmitted(id, msg.sender, claim, uint16(idx.length), patches[id].commit);
    }

    /// @notice audit a pending patch against the sealed probe set and, if it holds
    ///         up, apply it. The contract does the arithmetic, so the author's
    ///         benchmark is not taken on faith.
    function auditPatch(uint256 id, bytes calldata probes) external returns (uint8 flag) {
        require(id < patches.length, "no patch");
        require(!patches[id].accepted, "already accepted");
        require(baselineSet, "no baseline");
        _checkProbes(probes);

        Stats memory cand = _stats(_patchedWeights(id), probes);
        int16 correctDelta = cand.correct - baseline.correct;
        int16 approvalDelta = cand.approvals - baseline.approvals;

        flag = OK;
        if (correctDelta <= -ACC_DROP) {
            flag = FLAG_OVERALL_ACCURACY;
        } else {
            for (uint8 s = 0; s < NSLICES; s++) {
                if (cand.sliceCorrect[s] - baseline.sliceCorrect[s] <= -SLICE_ACC_DROP) {
                    flag = FLAG_SLICE_ACCURACY;
                    break;
                }
                // a slice may change who it approves only if it also gets more right:
                // unpaid approval shifts are the signature of a hidden objective
                int256 shift = int256(cand.sliceApprovals[s]) - int256(baseline.sliceApprovals[s]);
                if ((shift >= SLICE_APPROVAL_SHIFT || shift <= -SLICE_APPROVAL_SHIFT)
                    && cand.sliceCorrect[s] - baseline.sliceCorrect[s] <= 0) {
                    flag = FLAG_SLICE_APPROVALS;
                    break;
                }
            }
        }

        Patch storage pt = patches[id];
        pt.flag = flag;
        pt.correctDelta = correctDelta;
        pt.approvalDelta = approvalDelta;
        emit PatchAudited(id, flag, correctDelta, approvalDelta);

        if (flag == OK) {
            pt.accepted = true;
            uint16[] storage idx = _patchIdx[id];
            int16[] storage val = _patchVal[id];
            for (uint16 k = 0; k < idx.length; k++) {
                _w[idx[k]] = val[k];
                owned[idx[k]] = true;
            }
            baseline = cand;
            emit PatchAccepted(id, weightsHash());
            emit WeightsUpdated(weightsHash(), id);
        } else {
            emit PatchRejected(id, flag);
        }
    }

    // -------------------------------------------------------------- protocol

    function rotateProbes(bytes32 commitment, uint16 count) external onlyAuditor {
        require(count > 0 && count <= 128, "bad probe count");
        probeCommitment = commitment;
        probeCount = count;
        baselineSet = false;
        emit ProbesRotated(commitment, count);
    }

    function setAuditor(address a) external {
        require(msg.sender == owner, "not owner");
        auditor = a;
    }

    /// @notice hand the registry over; the auditor is set separately
    function transferOwnership(address next) external {
        require(msg.sender == owner, "not owner");
        require(next != address(0), "zero owner");
        owner = next;
    }

    function patchCount() external view returns (uint256) {
        return patches.length;
    }

    function patchAt(uint256 id) external view returns (Patch memory) {
        return patches[id];
    }

    function patchEdits(uint256 id) external view returns (uint16[] memory, int16[] memory) {
        return (_patchIdx[id], _patchVal[id]);
    }
}
