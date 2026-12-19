// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

import {Script, console2} from "forge-std/Script.sol";
import {ProofPatch} from "../src/ProofPatch.sol";
import {ModelArtifact} from "../src/ModelArtifact.sol";
import {MockUSDG} from "../src/MockUSDG.sol";
import {LoanPool} from "../src/LoanPool.sol";

/// @notice Deploys the registry, commits the sealed probe baseline and wires the demo pool.
///   PRIVATE_KEY=0x... forge script script/Deploy.s.sol --rpc-url $ARB_SEPOLIA_RPC --broadcast
contract Deploy is Script {
    function run() external {
        uint256 pk = vm.envUint("PRIVATE_KEY");
        address me = vm.addr(pk);
        address ownerAddr = vm.envOr("OWNER", me);
        vm.startBroadcast(pk);

        ProofPatch policy = new ProofPatch(
            ModelArtifact.baseWeights(),
            ModelArtifact.PROBE_COMMITMENT,
            ModelArtifact.PROBE_COUNT,
            me
        );
        policy.commitBaseline(ModelArtifact.probes());
        if (ownerAddr != me) {
            policy.setAuditor(ownerAddr);
            policy.transferOwnership(ownerAddr);
        }

        MockUSDG usdg = new MockUSDG(1_000_000e6);
        LoanPool pool = new LoanPool(policy, usdg);
        usdg.transfer(address(pool), 100_000e6);

        vm.stopBroadcast();

        console2.log("ProofPatch", address(policy));
        console2.log("MockUSDG  ", address(usdg));
        console2.log("LoanPool  ", address(pool));
    }
}
