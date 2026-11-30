# Φ Project Roddenberry R0.3 — Prediction Observatory

## Continuity

PR #10 merged into main at 9421fb2626c62d40d7dc7b41d81469f6527d7c89. PR #11 merged into the R0.1 branch at 5d53599ef45629e1dd357de37ac0780a59b750ab, leaving four R0.2 files absent from main. This main-targeted change restores the exact four original blobs (verified individually) and adds an independent synthetic prediction protocol. No physics models changed.

## Protocol

1. Independent keeper assigns opaque event IDs and binary outcomes; seal generates a random 256-bit nonce and commits to the canonical reveal. Keep outcomes and nonce private.
2. Publish only the manifest containing IDs, scope and commitment. No semantic input or answers in this synthetic fixture.
3. Forecaster registers a probability for every ID, and publishes the manifest-bound receipt to an independent append-only timestamped record before reveal.
4. Keeper publishes the reveal. Auditor verifies manifest binding, commitment, receipt and complete coverage, then calculates Brier loss and skill against p=0.5.
5. Keep all events including misses; no selective reporting. A probability of 0.5 is a neutral forecast rather than excluding an event.

Brier loss is mean((p-y)^2); lower is better. Skill is 1 - loss/0.25; negative values are allowed. The fixed baseline is appropriate as a reference for balanced synthetic binary trials, not necessarily the best baseline for historical or imbalanced datasets.

## Reproduce

    PYTHONPATH=src python -m phichronos.prediction_observatory
    PYTHONPATH=src python -m phichronos.roddenberry docs/roddenberry_ledger.json
    PYTHONPATH=src python -m unittest discover -s tests -v

The public four-event demo is authored with known answers, not a blinded experiment. Expected Brier 0.145, baseline 0.25, skill 0.42; these are arithmetic checks only.

## Limitations

SHA-256 commitments protect against undetected changes given independently retained prior digests; they do not authenticate authors or establish time ordering. A caller can regenerate a whole consistent bundle after seeing the outcome. No external timestamp, independent keeper, blind data access, real trial, or proof of isolation is implemented. The low-entropy demo nonce must never be used for a real blinded trial. The register function does not see the private reveal, but this is an interface boundary, not a security sandbox. Use distinct processes/operators and an externally witnessed receipt for real testing. Model training contamination makes historical backtests unsuitable as proof of future prediction unless independently controlled. Duplicate keys in raw JSON must be rejected by any future import boundary before parsing; this version takes Python mappings only.

Next: independent keeper and external receipt witness, preregister balanced random trials and conventional causal forecasts separately, freeze eligibility and analysis, then add historical comparator data with source-level availability dates. Do not claim information transfer from the future, consciousness, or statistically significant performance from this fixture.
