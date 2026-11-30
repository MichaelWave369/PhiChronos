# Φ Project Roddenberry R0.4 — Temporal Blind

R0.3 is merged on main at 294c1169ed6ee81f970de97c89a52f6f12edaa40.
R0.4 adds role-separated command interfaces and a durable SQLite witness journal.
No physics, historical evidence, or R0.3 behavior is changed.

## Trial procedure (operator-controlled, separate machines/accounts recommended)

Set PYTHONPATH=src (PowerShell: $env:PYTHONPATH="src"). Run each command as the named role, transferring only the indicated files.

1. Keeper: python -m phichronos.temporal_blind keeper 90 public.json private.json
   Retain private.json offline; send only public.json.
2. Witness: python -m phichronos.temporal_blind witness witness.db manifest public.json public.json manifest-receipt.json
3. Predictor: prepare probabilities.json mapping every public ID to a finite probability. Run python -m phichronos.temporal_blind predict public.json probabilities.json forecast.json
4. Witness: python -m phichronos.temporal_blind witness witness.db forecast public.json forecast.json forecast-receipt.json
   Independently retain/publish the forecast receipt digest before the keeper releases the reveal. Record trusted external timestamps separately. Do not use a newly reconstructed digest as the pin.
5. Keeper releases private.json as reveal.json only after checking the externally retained receipt.
6. Witness: python -m phichronos.temporal_blind witness witness.db reveal public.json reveal.json reveal-receipt.json --forecast-pin DIGEST
7. Auditor: python -m phichronos.temporal_blind audit public.json forecast.json reveal.json manifest-receipt.json forecast-receipt.json reveal-receipt.json DIGEST

DIGEST means the 64-hex-character forecast receipt digest retained in step 4, not the R0.3 forecast receipt field. Keep all trial records and failures. The keeper generates independent fair random bits (not fixed balanced counts). Outcomes already exist at sealing, so this is a hidden-information trial, not prediction of future-generated random events.

The witness uses transactional stage inserts and rejects duplicates, reordering, wrong pins and invalid reveals. It stores the payloads after each authorized stage. An audit binds all three receipts to the same manifest and the independently supplied forecast pin. If receipt export fails after commit, retrieve the existing receipt with python -m phichronos.temporal_blind export witness.db public.json forecast recovered.json (substitute the committed stage), or through Witness.receipts(public) in the Python API; do not create another session to conceal the failure.

## Boundaries

The software does not attest who ran a command, when it ran, or whether the actors communicated. A database owner can rewrite the journal, and a dishonest party can generate a new consistent chain if no independent pin was retained. The pin is a caller-supplied integrity anchor, not a trusted timestamp. Separate processes are not a security sandbox. Restrict file and database access using OS permissions, particularly Windows ACLs; do not place private artifacts in Git, synced folders, or shared logs. File creation is exclusive, not a multi-file atomic transaction. A failed keeper export requires quarantining incomplete artifacts and recording the failed trial; never reuse an exposed private file.

The audit explicitly reports timing_verified, blindness_verified and witness_independence_verified as false. Unit tests are fixtures, not empirical results. No historical forecast, independent blind trial, external signature or real-world chronology proof is claimed.

Next: independently witnessed preregistration with fixed sample sizes, outcome-generation modes (hidden pre-existing vs future-generated), confidence intervals and predeclared leakage/abort criteria. Compare against the fair-coin baseline; prohibit post-hoc selection or reruns without recording them.
