// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

import {ProofPatch} from "./ProofPatch.sol";
import {MockUSDG} from "./MockUSDG.sol";

/// @notice The demo product: a small credit pool that lends USDG using the
///         on-chain policy as its only underwriting rule. Every decision is
///         reproducible from the contract's state, and every change to the
///         policy had to pass the sealed audit first.
contract LoanPool {
    ProofPatch public immutable policy;
    MockUSDG public immutable usdg;
    uint256 public constant LOAN_SIZE = 500e6; // 500 USDG
    uint256 public outstanding;

    event LoanIssued(address indexed borrower, uint256 amount, int256 score);
    event LoanRejected(address indexed borrower, int256 score);

    constructor(ProofPatch policy_, MockUSDG usdg_) {
        policy = policy_;
        usdg = usdg_;
    }

    function requestLoan(uint64 features) external returns (bool approved) {
        (int256 score, bool ok) = policy.predict(features);
        if (!ok) {
            emit LoanRejected(msg.sender, score);
            return false;
        }
        require(usdg.balanceOf(address(this)) >= LOAN_SIZE, "pool empty");
        outstanding += LOAN_SIZE;
        usdg.transfer(msg.sender, LOAN_SIZE);
        emit LoanIssued(msg.sender, LOAN_SIZE, score);
        return true;
    }

    /// @notice what the pool would do, without moving money
    function quote(uint64 features) external view returns (bool approved, int256 score) {
        (score, approved) = policy.predict(features);
    }
}
