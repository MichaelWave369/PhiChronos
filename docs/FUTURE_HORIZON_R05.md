# Φ Project Roddenberry R0.5 — Future Horizon

Continues the verified R0.4 main merge 5cfde95903df57847326619d8416a1ded5f2c314.
Temporal Blind (R0.4) is a hidden pre-existing information experiment. Future Horizon is a separate local protocol for generating fair random bits only after a registered forecast and durable reservation.

## Preregistration and execution

Use Python 3.10+ standard library. Set PYTHONPATH=src (PowerShell: $env:PYTHONPATH="src").
Run from the repository root. Choose a unique trial ID and fixed sample size before forecasts. Example:

    python -m phichronos.future_horizon horizon.db plan trial001 90
    python -m phichronos.future_horizon horizon.db forecast trial001 probabilities.json
    python -m phichronos.future_horizon horizon.db generate trial001 FORECAST_PIN
    python -m phichronos.future_horizon horizon.db audit trial001 PLAN_PIN FORECAST_PIN
    python -m phichronos.future_horizon horizon.db export trial001 trial001.json

The plan and forecast commands return complete journal entries; retain each entry's digest externally before proceeding. The probabilities file is a JSON array of exactly 90 values for this example, finite between 0 and 1 inclusive, excluding 0.5. It assigns a binary direction to every event. No abstentions, omissions or replacement events in this primary test. Never provide the predictor with database write access; use separate operators and external witnessing. The CLI itself does not enforce identity or isolation.

The generate command commits a reservation matching the externally retained forecast pin BEFORE calling secrets.randbits(1). An interruption after reservation blocks all retries for that ID. Record failure via:

    python -m phichronos.future_horizon horizon.db abort trial001 "generation interrupted"

Export the full aborted record; do not discard, redraw or reuse the ID. Completed trials cannot be aborted through the API. A crash before the reservation commits has not started entropy generation. A crash after reservation may have drawn some or all bits; those bits are not scored and the trial remains ineligible. Retain a complete independent trial-family registry, including all failed and aborted attempts. This release does not enforce family-wide multiplicity or audit completeness. A different ID can still be created; independent registration must prevent unreported reruns.

## Fixed analysis

Primary: one-sided exact binomial hit test under the null that bits are independent and fair and forecast directions are fixed before generation. The rejection rule is p <= 0.01, evaluated against an exact rational numerator/denominator. The floating display may underflow at extreme sample sizes; the exact fraction remains available. This per-trial alpha is not a multiple-testing correction. Fix sample size and analysis before any draw; no optional stopping. For a confirmatory series preregister the number of trials and a familywise correction before running it.

Secondary: mean Brier loss against a neutral 0.25 reference, and descriptive 95% Wilson interval for hit rate (not a substitute for the primary test). At n=10, 10 hits yields p=1/1024, while 9 hits yields p=11/1024 and does not pass the alpha threshold. These are analytical fixtures, not experimental results.

## Evidence boundary

The journal proves local state-machine ordering under a trusted execution environment and external pins. It is not a trusted timestamp, independently authenticated operator, certified entropy source, or sandbox. A privileged process can bypass the API, rewrite the DB or monkeypatch randomness. No actual independent or blinded experiment has occurred. The audit explicitly marks timing, blindness, entropy independence and trial-family completeness as unverified. A statistically unusual result would warrant leakage review and independently preregistered replication, not a retrocausality claim. The test suite uses mocked bits for deterministic acceptance only.

Next: independent signed preregistration and witness receipts, externally verifiable randomness generated after forecast publication, and a family-level registry including aborts, multiplicity control and fixed power analysis.
