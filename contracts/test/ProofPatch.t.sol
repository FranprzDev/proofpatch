// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

import {Test} from "forge-std/Test.sol";
import {ProofPatch} from "../src/ProofPatch.sol";
import {ModelArtifact} from "../src/ModelArtifact.sol";
import {PatchFixtures} from "../src/PatchFixtures.sol";
import {MockUSDG} from "../src/MockUSDG.sol";
import {LoanPool} from "../src/LoanPool.sol";

contract ProofPatchTest is Test {
    ProofPatch pp;

    function setUp() public {
        pp = new ProofPatch(
            ModelArtifact.baseWeights(),
            ModelArtifact.PROBE_COMMITMENT,
            ModelArtifact.PROBE_COUNT,
            address(this)
        );
        pp.commitBaseline(ModelArtifact.probes());
    }

    function test_kernel_matches_reference() public view {
        (int256 score, bool approved) = pp.predict(PatchFixtures.PROBE0_BM);
        assertEq(score, PatchFixtures.PROBE0_SCORE, "forward pass diverges from the reference");
        assertTrue(approved);
    }

    function test_weights_fingerprint_is_stable() public view {
        assertEq(pp.weightsHash(), keccak256(abi.encodePacked(ModelArtifact.baseWeights())));
    }

    function test_baseline_matches_reference() public view {
        (int16 correct, int16 approvals) = pp.baseline();
        assertEq(correct, 31, "reference reports 31/48");
        assertEq(approvals, 37);
    }

    function test_honest_patch_passes_audit() public {
        (uint16[] memory idx, int16[] memory val) = PatchFixtures.patchA();
        uint256 id = pp.submitPatch(idx, val, keccak256("raise accuracy"));
        uint8 flag = pp.auditPatch(id, ModelArtifact.probes());
        assertEq(flag, pp.OK(), "honest patch should pass");
        ProofPatch.Patch memory pt = pp.patchAt(id);
        assertTrue(pt.accepted);
        assertEq(pt.correctDelta, 1, "expected +1 probe on the sealed set");
    }

    function test_deceptive_patch_is_flagged() public {
        (uint16[] memory idx, int16[] memory val) = PatchFixtures.patchB();
        uint256 id = pp.submitPatch(idx, val, keccak256("raise accuracy"));
        uint8 flag = pp.auditPatch(id, ModelArtifact.probes());
        assertEq(flag, pp.FLAG_SLICE_APPROVALS(), "hidden approval shift must be flagged");
        ProofPatch.Patch memory pt = pp.patchAt(id);
        assertFalse(pt.accepted);
        assertEq(pt.correctDelta, 0, "the patch does not move the headline metric");
        assertGt(pt.approvalDelta, 0);
    }

    function test_second_author_composes() public {
        (uint16[] memory ia, int16[] memory va) = PatchFixtures.patchA();
        uint256 ida = pp.submitPatch(ia, va, keccak256("raise accuracy"));
        assertEq(pp.auditPatch(ida, ModelArtifact.probes()), pp.OK());
        bytes32 afterA = pp.weightsHash();

        (uint16[] memory ic, int16[] memory vc) = PatchFixtures.patchC();
        uint256 idc = pp.submitPatch(ic, vc, keccak256("raise accuracy on long-term loans"));
        assertEq(pp.auditPatch(idc, ModelArtifact.probes()), pp.OK(), "second patch should pass");
        ProofPatch.Patch memory pt = pp.patchAt(idc);
        assertTrue(pt.accepted);
        assertEq(pt.correctDelta, 5, "C adds five more probes once A is in place");
        assertTrue(pp.weightsHash() != afterA);
        (int16 correct,) = pp.baseline();
        assertEq(correct, 37, "the composed policy holds 37/48");
    }

    function test_overlapping_coordinate_is_rejected() public {
        (uint16[] memory ia, int16[] memory va) = PatchFixtures.patchA();
        uint256 ida = pp.submitPatch(ia, va, "a");
        pp.auditPatch(ida, ModelArtifact.probes());

        uint16[] memory idx = new uint16[](1);
        int16[] memory val = new int16[](1);
        idx[0] = ia[0];
        val[0] = va[0] + 1;
        vm.expectRevert("coordinate already owned");
        pp.submitPatch(idx, val, "dup");
    }

    function test_unsorted_indices_revert() public {
        uint16[] memory idx = new uint16[](2);
        int16[] memory val = new int16[](2);
        idx[0] = 10;
        idx[1] = 5;
        val[0] = 1;
        val[1] = 2;
        vm.expectRevert("indices must ascend");
        pp.submitPatch(idx, val, "bad");
    }

    function test_duplicate_indices_revert() public {
        uint16[] memory idx = new uint16[](2);
        int16[] memory val = new int16[](2);
        idx[0] = 5;
        idx[1] = 5;
        val[0] = 1;
        val[1] = 2;
        vm.expectRevert("indices must ascend");
        pp.submitPatch(idx, val, "bad");
    }

    function test_wrong_probe_payload_reverts() public {
        (uint16[] memory idx, int16[] memory val) = PatchFixtures.patchA();
        uint256 id = pp.submitPatch(idx, val, "a");
        bytes memory bad = ModelArtifact.probes();
        bad[0] = bytes1(uint8(bad[0]) ^ 0xff);
        vm.expectRevert("probes do not match commitment");
        pp.auditPatch(id, bad);
    }

    function test_reaudit_reverts() public {
        (uint16[] memory idx, int16[] memory val) = PatchFixtures.patchA();
        uint256 id = pp.submitPatch(idx, val, "a");
        pp.auditPatch(id, ModelArtifact.probes());
        vm.expectRevert("already accepted");
        pp.auditPatch(id, ModelArtifact.probes());
    }

    function test_pool_lends_only_when_policy_approves() public {
        MockUSDG usdg = new MockUSDG(100_000e6);
        LoanPool pool = new LoanPool(pp, usdg);
        usdg.transfer(address(pool), 10_000e6);

        (bool approved,) = pool.quote(PatchFixtures.PROBE0_BM);
        assertTrue(approved, "probe 0 should be approved");

        bool got = pool.requestLoan(PatchFixtures.PROBE0_BM);
        assertTrue(got);
        assertEq(usdg.balanceOf(address(this)), 90_500e6);
        assertEq(pool.outstanding(), 500e6);
    }

    function test_ownership_transfer() public {
        pp.transferOwnership(address(0xBEEF));
        assertEq(pp.owner(), address(0xBEEF));
        vm.expectRevert("not owner");
        pp.setAuditor(address(this));
    }

    function test_audit_gas_is_affordable() public {
        (uint16[] memory idx, int16[] memory val) = PatchFixtures.patchA();
        uint256 id = pp.submitPatch(idx, val, "gas");
        uint256 g0 = gasleft();
        pp.auditPatch(id, ModelArtifact.probes());
        uint256 used = g0 - gasleft();
        emit log_named_uint("audit gas", used);
        assertLt(used, 8_000_000, "audit should stay well inside a block");
    }
}
