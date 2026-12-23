# gated-agent-improvement-loop-kit

**Production failures in, gated improvement out — no change merges without a frozen-set pass and a human signature.**

> Synthetic traces only. The agent, cases, failures, and validator are all simulated deterministically so the loop's gates can be scored exactly. It makes no claim about any real production system.

## What it proves

About the builder: closing the loop from production failures to a shipped change, safely — mining real failure patterns, proposing a fix, proving it on data the proposer never saw, blocking the fixes that regress or overfit, and requiring a human to sign off before anything merges. That is forward-deployed / applied-AI work: the improvement is easy, the gate around it is the engineering.

## Headline numbers (from the actual eval run)

From `eval_report.json` (`python3 run_evals.py`, 60 mining cases + 60 frozen golden cases, disjoint IDs):

> **Golden-set accuracy: 36.67% (22/60) under config v1 → 100% (60/60) under config v2, delta +0.6333.**

| Slice | v1 | v2 | Delta |
|---|---|---|---|
| plain | 1.0000 | 1.0000 | 0.0000 |
| negation | 0.0000 | 1.0000 | +1.0000 |
| long | 0.0000 | 1.0000 | +1.0000 |
| rare | 0.4667 | 1.0000 | +0.5333 |

Gate results: all 3 rule-table proposals passed with zero regressions. Both planted bad proposals were blocked — `bad-1-regressing` (fixes negation, regresses 7 rare cases) and `bad-2-overfit` (memorizes mining IDs, target delta 0.0000 on golden).

## How it works

1. **Ingest** — synthetic cases run under config v1 (`handle_negation=False`, `max_tokens=8`, `rare_threshold=0.6`), producing per-case pass/fail traces.
2. **Mine** — failed traces are clustered by observable features, capped at exactly 3 pattern types: `negation`, `long_input`, `rare_category` (15, 15, and 8 mining failures).
3. **Propose** — a deterministic rule table maps each pattern to one config change: negation → `handle_negation=True`; long_input → `max_tokens=32`; rare_category → `rare_threshold=0.3`.
4. **Gate (offline)** — each proposal is scored on a frozen golden set that is disjoint from the mining set (separate ID ranges; a test asserts disjointness). A proposal passes only if its target slice improves AND it has zero regressions, compared case-by-case against v1 — not on averages.
5. **Validate & merge** — a human validator ledger (append-only JSONL, no hash chain) must contain an explicit `accept` decision with a reason for a proposal. `merge_proposals` raises without it, and also raises for a gate-failed proposal even with an accept. Merging the 3 accepted proposals produces config v2.

## The three planted failure patterns

- **Negation handling off** — `this is not good` is read as positive because `not` is ignored.
- **Long-input truncation** — the decisive cue sits past token 8 and is cut off.
- **Rare-category threshold** — rare positives carry signal 0.4, below the 0.6 threshold; rare negatives carry 0.1, so lowering the threshold to 0.3 fixes positives without flipping negatives.

## The two planted bad proposals (both blocked, both tested)

- **bad-1-regressing** — enables negation handling but also drops `rare_threshold` to 0.05: target slice 0.0 → 1.0, but 7 previously-passing rare negatives regress. Blocked for regressions.
- **bad-2-overfit** — memorizes the mining case IDs and their labels: it lifts mining accuracy and does nothing on golden (target delta 0.0000). Blocked for no genuine gain.

## Honesty notes

- **The proposer is a deterministic rule table, NOT LLM-generated.** No model writes proposals in this kit; the table is three explicit pattern → config-change rows you can audit.
- **Synthetic traces only** — no real user data, no network, no API keys, stdlib only.
- The validator in the eval run is simulated: `run_all` records accepts in a temporary ledger to demonstrate the merge path. The ledger mechanism itself is real — merge genuinely fails without an accept entry.

## How this differs

One line vs Google's harness2: **no LLM proposer, a frozen golden-set gate, and a human signs off on every merge.**

Sibling kits: `eval-maintenance-drift-kit` = stale-case detection only (no mining-to-merge loop); `agent-work-verification-kit` = post-hoc claim checking; `acceptance-suite-regression-kit` = version gate without mining, proposer, or ledger. This kit is the only one that runs the full failure → proposal → gate → human-approval → merge loop.

## Run it

```bash
python3 demo.py                  # short summary, exit 0
python3 run_evals.py             # writes byte-stable eval_report.json
python3 check.py                 # invariant self-check, exit 0/1
python3 -m gated_agent_improvement_loop_kit run|demo|check
python3 -m unittest discover -s tests -v     # 31 tests
```

Stdlib only. No network, no API keys, no personal data. Deterministic: `eval_report.json` is byte-stable across runs (sorted keys, no timestamps).

## Honest limits

- One fact per case and one config knob per pattern, by design — real failures interact, and a real rule table would need conflict handling this kit does not model.
- The golden set is frozen and synthetic; a real frozen set drifts and needs the maintenance protocol in `eval-maintenance-drift-kit` alongside this loop.
- Zero-regression is a strict gate: it will block genuinely good changes that trade a small regression for a large gain. That trade-off is a policy choice, surfaced here rather than hidden.

## License

MIT — see `LICENSE`.
