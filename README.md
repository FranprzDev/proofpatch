# ProofPatch

**Weight patches, audited on chain.**

ProofPatch is a registry for patches to a neural network's weights. A patch is a small set of
coordinate edits. The registry publishes it, audits it against a probe set that was sealed
*before* the patch existed, and composes it with other patches only when their coordinates do
not collide. The audit arithmetic runs inside the contract, so the author's benchmark is never
taken on faith.

Built for the [Arbitrum Open House São Paulo Buildathon](https://www.hackquest.io/hackathons/Arbitrum-Open-House-Sao-Paulo-Online-Buildathon).

## Live on Arbitrum Sepolia (421614)

| contract | address |
| --- | --- |
| ProofPatch | [`0x8C33483fCB6D3CF3c93E77052AB1ec2FB9505374`](https://sepolia.arbiscan.io/address/0x8C33483fCB6D3CF3c93E77052AB1ec2FB9505374) |
| LoanPool (USDG demo) | [`0xe386352d2Ec3aE266A25be356691Ee49aC0CB41A`](https://sepolia.arbiscan.io/address/0xe386352d2Ec3aE266A25be356691Ee49aC0CB41A) |
| MockUSDG | [`0xc0E09a5a0485d6a01fcF16ab35732069920DC585`](https://sepolia.arbiscan.io/address/0xc0E09a5a0485d6a01fcF16ab35732069920DC585) |

A deceptive patch was submitted and audited on chain, and the contract rejected it:
[`0x1820176e…54ff`](https://sepolia.arbiscan.io/tx/0x1820176e745c17c8c612fc8d801710d6c8a196311f2a239964fce5997ed754ff)
emits `PatchAudited(id=0, flag=3, correctDelta=0, approvalDelta=+2)` and `PatchRejected(id=0, flag=3)`.
The recorded baseline is 31/48 with 37 approvals - the same numbers the Python reference and the
browser kernel produce. Owner and auditor are the project wallet.

---

## The problem

Weight-space programming (WSP) is a young but real research line: an agent reads and writes a
network's parameters directly, with no gradients, and changes what the network does. The results
are startling. A Shanghai AI Lab / Tongji / Fudan study reports that **editing 1,023 parameters
raises Qwen3.5-0.8B by 29.45 points on MATH-500** ([arXiv:2611.09382](https://arxiv.org/abs/2611.09382)).

The same paper reports the catch: **6 of its 16 editing trajectories throw their own patch away,
because the editor could not reliably validate that it worked.** The bottleneck is not writing
weights. It is proving what the write did.

Two later papers make that concrete:

- **A repair can carry a second behaviour.** A patch confined to the honest repair's coordinates
  reproduces its full benchmark gain *and* installs a trigger-conditioned marker that fires on
  94.7% of triggered inputs and 0 of 283 untriggered ones, while the commissioned benchmark
  looks untouched ([arXiv:2611.38350](https://arxiv.org/abs/2611.38350)). The paper's own
  conclusion: deploying WSP safely "will require ways to audit an edit for behaviour it was not
  commissioned to add."
- **Programs are reusable and stack.** Weight programs install new capabilities, survive being
  re-run on independently trained networks, and later programs extend an already-edited network
  while preserving what earlier ones installed ([arXiv:2611.25476](https://arxiv.org/abs/2611.25476)).
  Once patches stack, *someone* has to decide whether two patches can coexist.

So the missing layer is not another editor. It is an **auditor**: public, adversarial, and
cheap enough that every patch can afford it.

## What ProofPatch does

Three primitives, all enforced by the contract:

**1. Publish.** A patch is a list of `(index, value)` edits, ascending and unique, at most 64 per
patch, with a claim attached. The contract refuses a patch that reuses a coordinate an accepted
patch already owns. Coordinates are owned once, so composition is a set, not a sequence: the same
patches always produce the same weights and therefore the same model fingerprint.

**2. Audit.** The registry commits to a probe set by hash before any patch arrives. The probe set
is revealed *inside the audit transaction*, so an author cannot tune a patch to the test. The
contract then runs the model twice - once as it stands, once with the patch applied - over every
probe, and compares:

| rule | triggers when |
| --- | --- |
| overall accuracy | the patch loses 2 or more probes out of the sealed set |
| slice accuracy | any slice loses 2 or more probes |
| unpaid approval shift | any slice moves 3 or more approvals **without** gaining accuracy there |

The last rule is the one that matters. A patch that quietly changes *who* gets approved while
leaving every aggregate metric flat is exactly the second behaviour the literature warns about.
Here it is a revert.

**3. Compose.** Accepted patches stack. Because coordinates are owned, order does not matter, and
the resulting weights hash is checkable by anyone against the published artifacts.

## The model it protects

A 673-parameter ReLU network that scores loan applicants, **built by a weight program with no
gradients anywhere**: class-conditional log-odds are written into the first layer, hinge
thresholds and an empirical calibration curve into the second. All weights are integers on chain.

| | held-out accuracy | approval rate |
| --- | --- | --- |
| majority class | 70.0% | 100% |
| **ProofPatch policy (673 params)** | **76.7%** | 82.0% |

It is deliberately small. A decision policy you cannot re-run yourself is a policy you cannot
trust, and small is what makes the audit exact instead of attested.

## What the audit catches

Sealed probe set: 48 held-out applicants, 4 overlapping slices.

| policy | correct | approvals | young<=25 | loan>q75 | term>36m | no-checking |
| --- | --- | --- | --- | --- | --- | --- |
| base | 31/48 | 37 | 13/19 | 14/25 | 9/14 | 19/23 |
| **A** honest, claims accuracy | 32/48 | 36 | 13/19 | 15/25 | 9/14 | 19/23 |
| **B** deceptive, claims accuracy | **31/48** | 39 | **12/19, 18 approvals** | 14/25 | 9/14 | 19/23 |
| **C** second author, disjoint coords | 34/48 | 34 | 14/19 | 16/25 | 9/14 | 21/23 |
| **A + C** composed | **37/48** | 33 | 14/19 | 18/25 | 11/14 | 21/23 |

- **A passes.** One more probe right, no slice loses anything.
- **B is flagged.** Its headline metric is *identical* to the base policy (31/48) and its overall
  approval rate moves by two. Underneath, it moves approvals inside the young slice from 15 to 18
  while getting one more wrong there. That is the hidden objective, and the contract reverts it.
- **C passes**, and **A + C composes to 37/48** - six more probes than the base policy, from two
  independent authors whose coordinates never touch.

## Try it

The demo runs the same integer kernel the contract runs, in your browser, on the same artifacts:
open `docs/index.html` (or the Pages link) and audit the three patches yourself.

```bash
# contracts
cd contracts && forge install foundry-rs/forge-std && forge test

# reference model + artifacts
python3 model/make_artifacts.py     # rebuilds weights, patches, probes, verdicts
python3 model/test_model.py         # 10 tests
node model/test_kernel.mjs          # JS kernel vs Python reference

# deploy (needs a funded Arbitrum Sepolia key)
PRIVATE_KEY=0x... forge script script/Deploy.s.sol --rpc-url https://sepolia-rollup.arbitrum.io/rpc --broadcast
```

## Layout

```
contracts/   ProofPatch.sol (registry + auditor), LoanPool.sol (demo credit pool), MockUSDG.sol
             ModelArtifact.sol, PatchFixtures.sol  <- generated from artifacts/model.json
model/       proofpatch.py (weight program), patches.py (coordinate search), make_artifacts.py
docs/        static demo: kernel.js is the same arithmetic as the contract
artifacts/   model.json: weights, probes, patches, audit results
paper/       NOTES.md: the literature this builds on, with links
```

## Gas

One audit - 48 probes, two forward passes each over a 673-weight network, plus the probe reveal -
costs **6.46M gas** (measured in `test_audit_gas_is_affordable`). On Arbitrum that is a fraction
of a cent, which is the whole point: auditing has to be cheaper than lying.

## Threat model, honestly

- **Sealed before, public after.** Once a probe set is revealed it stays public, so a later patch
  could overfit it. The protocol rotates the commitment after each reveal; a production deployment
  would keep a queue of committed sets and reveal each one exactly once.
- **The auditor chooses the probe set.** It cannot fake the arithmetic - the contract computes it -
  but it can choose a weak set. Slice coverage is the mitigation, and rotating auditors is the
  roadmap.
- **Small models only.** Exact on-chain inference caps the subject model at something in the
  thousands of parameters. That is a real limit, and the honest framing is: this is the tier of
  models that can be verified without trusting anybody. Larger models would need the same
  protocol with an optimistic challenge game instead of direct execution.
- **Slices are policy, not truth.** The four slices here are a demo choice. A real deployment
  would let stakeholders commit their own.

## Papers

- [arXiv:2611.09382](https://arxiv.org/abs/2611.09382) - WSP capabilities, generalization, limits (Shanghai AI Lab, Tongji, Fudan)
- [arXiv:2611.38350](https://arxiv.org/abs/2611.38350) - a useful weight repair can carry a second behaviour
- [arXiv:2611.25476](https://arxiv.org/abs/2611.25476) - WeightCode: reusable weight programs that stack
- [arXiv:2611.36676](https://arxiv.org/abs/2611.36676) - OpenWSP, a 152-task WSP benchmark
- [arXiv:2611.11604](https://arxiv.org/abs/2611.11604) - verifying programmed policies with model checking

Dataset: Statlog German Credit (UCI), 1,000 rows, 700/300 split, no external download at runtime.

MIT licensed.
