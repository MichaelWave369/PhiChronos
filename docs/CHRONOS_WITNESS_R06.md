# Φ Project Roddenberry R0.6 — Chronos Witness (family audit)

Continues verified main merge d54b45908294f0dcb5e41c9158ec5bc57c6599b5.
This is an offline family registry and analysis layer over Future Horizon, not a replacement for its generation protocol. It does not yet implement digital signatures or a remote randomness beacon.

## Preregister before any trial

Use Python 3.10+ standard library, PYTHONPATH=src. Prepare specs.json as an array of unique trial specs, e.g. [{"trial_id":"a","count":90},{"trial_id":"b","count":90}]. Select the number, sample sizes and alternative effect before any outcomes. Run:

    python -m phichronos.chronos_witness plan family001 specs.json family.json
    python -m phichronos.chronos_witness power 90 2 0.60

Retain the reported family_digest externally before running any trial. Use the R0.5 commands for each registered ID; export every trial chain, including aborted or incomplete ones. Assemble exports.json as an object mapping trial IDs to exported arrays of journal entries. Independently retain the plan receipt and forecast receipt before generation, and each last receipt as it becomes available. Assemble pins.json mapping every registered trial ID to {"plan":DIGEST_OR_NULL,"forecast":DIGEST_OR_NULL,"last":DIGEST_OR_NULL}. For a truly not-started trial all three are null; missing exported records for an already pinned trial are rejected. A pin is the journal entry digest, not the nested payload digest. Do not derive purported prior pins from a post-hoc export.

    python -m phichronos.chronos_witness audit family.json FAMILY_DIGEST exports.json pins.json

The offline verifier checks the exact declared family, full chain, count, plan, forecasts, reservation, terminal payload and receipt pins. Unknown trial IDs, truncated pinned chains and mismatches fail. Missing, incomplete and aborted members are explicitly reported; any such member holds the family-level confirmatory decision. The denominator for Bonferroni correction is the full planned number of tests, never the number of completed or favorable trials.

## Statistics

Family-wise alpha is fixed at .01; each test is compared using exact integers to 1/(100*m), where m is the number of preregistered trials. Bonferroni bounds family-wise type I error under valid individual null tests without requiring mutual independence between tests. The critical hit count is computed with exact binomial coefficients; power is a numerical binomial tail under an explicitly assumed IID alternative hit probability. A power calculation is not a measured performance result. The Wilson interval and Brier scores remain descriptive; they are not additional confirmatory tests. If sample size is too small to attain the corrected threshold even with all hits, critical_hits is null and power is zero.

## Boundaries

The auditor verifies caller-supplied pins, not who retained them or when. It cannot detect an undisclosed trial in another registry or an entirely regenerated family whose anchors were not retained independently. The family registry is a pinned artifact, not a global admission control service. It does not make the local random generator independent of the operator or provide a trusted clock. Aborted trials hold the confirmatory decision; no replacements or post-hoc family resizing. A rejection is conditional on null assumptions, not evidence of retrocausality by itself. All actual witness identity, timing, blindness, entropy independence and global completeness flags remain false. Tests are synthetic fixtures, not blind experiments.

Next: public-key authenticated witness receipts with independently provisioned keys, signed external entropy evidence after forecast registration, externally witnessed abort/failure tracking, and a single independently controlled preregistered pilot. No external network or runtime dependency is introduced in this release.
