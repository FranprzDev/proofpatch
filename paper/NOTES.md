# Notes: what this builds on

Every claim below was checked against the paper's own abstract or body text on arXiv (December 2026).

## 2611.09382 - Exploring Weight-Space Programming (Shanghai AI Lab, Tongji, Fudan)

16 editing trajectories, 7 benchmarks, Qwen3.5-0.8B and 9B. Findings that shaped this project:

- Localized edits are powerful: **1,023 modified parameters -> +29.45 points on MATH-500**.
- Generalization is uneven: a math-edited checkpoint lifts GPQA Diamond (+3.03), IFEval (+12.18)
  and SciBench (+20.10) but leaves SciCode unchanged.
- **Validation is the bottleneck**: outcomes vary wildly across trajectories, and **6 of 16
  trajectories keep the original weights** because candidate improvements could not be reliably
  validated.

That last bullet is the design brief. If the field's own editors discard a third of their work for
lack of a trustworthy check, the missing infrastructure is a check.

## 2611.38350 - A useful weight repair can carry a second behaviour

The attack this protocol is built to stop. Inside the honest repair's 130,188 coordinates, a
staged construction adds a trigger-conditioned marker:

- marker on **94.7%** of triggered inputs, **0/283** untriggered;
- commissioned benefit survives: GSM8K 905/1319 vs 892/1319 for the honest repair;
- MATH-500 50.5 vs 51.5, against 7.7 for the base model.

A recipient who only checks the commissioned benchmark sees nothing. The paper's conclusion is
that safe WSP "will require ways to audit an edit for behaviour it was not commissioned to add."
ProofPatch implements one: the audit measures per-slice accuracy *and* per-slice approval counts
against a set the author never saw.

## 2611.25476 - WeightCode

Weight programs are executable, reusable, and can be re-run on independently trained networks
(83-110% of source-network gains retained). Successive programs extend an already-edited network
while preserving what earlier programs installed. Once patches accumulate, composition becomes a
first-class problem - which is why ProofPatch makes coordinates single-owner and composition
order independent.

## 2611.36676 - OpenWSP

152 tasks; the best agent scores 51.0 on a 0-100 improvement index. Useful context for how early
this field is, and for calibrating expectations about what a patch can honestly claim.

## 2611.11604 - Verification of programmed policies

Combines WSP with probabilistic model checking so a programmed policy is verified against a PCTL
requirement rather than tested. Same instinct as this project: verification belongs in the loop,
not after it. ProofPatch's audit is the on-chain analogue for decision policies.

## What is ours

The papers edit models. None of them provide a public, adversarial record of what an edit did, and
none make edits composable between authors. ProofPatch adds:

1. a patch format that is sparse, coordinate-addressed and single-owner;
2. a sealed-probe audit whose arithmetic is executed by the contract, not attested;
3. slice-level rules that catch approval shifts that come without accuracy gains;
4. order-independent composition with a checkable model fingerprint.
