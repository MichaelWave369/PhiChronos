# Φ Project Roddenberry R0.9 — First Contact

Engineering pilot preparation; empirical release **HELD**. R0.8 is merged at
19ecb83cff788102b716901e41eaca6a71f294ee. The nine planned development milestones
are represented; completing development is not evidence of time travel.

## Pilot design (illustrative, not registered)

A candidate design is three trials of 369 binary forecasts, family alpha .01,
one-sided exact binomial test and Bonferroni correction across all three planned
trials. Evaluate power for an assumed hit rate .60 before approval:

    PYTHONPATH=src python -m phichronos.first_contact design 369 3 .60

This illustrative choice is not authorization to execute a trial. Fix model or
human prediction method, sample sizes, trial IDs, exact pulse rounds, provider,
software revisions, participant consent, isolation and abort rules with an
independent reviewer before any forecast. Keep causal positive controls (R0.8)
and hidden pre-existing information controls (R0.4) separate from the primary
future-generated test; neither may be substituted as a successful primary trial.

## Schedule and offline signed packet rehearsal

Use OpenSSL 3 and independently provisioned witness and source keys. For an
engineering rehearsal use synthetic_fixture. A native public provider is not
implemented: operator_declared_external is an unverified declaration, not
a substitute for authenticating the provider's native publication proof.

Use R0.6 to create family.json and externally retain FAMILY_PIN. Create a JSON
mapping of all registered IDs to unique, positive, fixed pulse round integers.
Then:

    PYTHONPATH=src python -m phichronos.first_contact schedule family.json SOURCE_ID witness.pub source.pub synthetic_fixture rounds.json schedule.json

The command outputs the schedule digest and witness_statement. Retain the
digest independently and sign the statement using the R0.7 sign CLI.
No round substitution or repeated pulse within the family is accepted.

Each registered trial uses its manifest in schedule.json. Use the R0.7
constructors and signed packet format. Independently retain the SHA-256
canonical object digest of the full signed forecast receipt before the
pulse, and the full signed terminal closure or failure receipt when issued.
These are different from the nested forecast digest. Do not reconstruct
purported earlier pins from a later packet.

records.json maps each registered trial ID to one of:

- completed: {"status":"completed","packet":R07_PACKET}
- forecast_frozen: {"status":"forecast_frozen","forecast":FROZEN,"forecast_receipt":SIGNED_RECEIPT}
- aborted: {"status":"aborted","forecast":FROZEN_OR_NULL,"forecast_receipt":SIGNED_OR_NULL,"failure":SIGNED_FAILURE}

For an abort use failure_body(schedule, trial, reason_code, forecast_pin)
and the witness key. Supported reason codes are defined in the module;
retain detailed incident evidence separately. An abort before any forecast
uses null for both forecast fields and the forecast pin. A not-started member
is absent from records; explicit null records are invalid. pins.json maps
every planned trial ID to {"forecast":DIGEST_OR_NULL,"terminal":DIGEST_OR_NULL}.
Do not omit aborted or incomplete trials. Keep external incident/attempt logs
even if no signature can be obtained.

    PYTHONPATH=src python -m phichronos.first_contact audit family.json FAMILY_PIN schedule.json SCHEDULE_PIN signed-schedule.json records.json pins.json witness.pub source.pub

The audit verifies signed schedule, unique rounds, role-key binding, signed
forecast/pulse/closure packets and failure receipts, retained pins and full
declared membership. A missing/aborted/frozen trial holds the conditional
family decision; a complete family can report conditional statistics only.
The empirical release is always HELD in this version.

## Independent qualification gates

1. Verify native provider signatures, source identity, preselected future
   round and externally verifiable publication evidence.
2. Provision distinct independently administered keys; verify identity and
   custody, not merely distinct public keys.
3. Publish immutable family, schedule and forecast receipts through a trusted
   external timestamp mechanism before the pulse becomes knowable.
4. Verify entropy independence and the assumptions of the bit derivation;
   SHAKE expansion is computational, not certified independent physical bits.
5. Obtain voluntary consent and document participant/process isolation,
   leakage exclusions, withdrawals and privacy boundaries.
6. Independently register all attempts including failed or unstarted trials;
   no unreported reruns or post-hoc replacements.
7. Execute and independently replicate under the same preregistered analysis.
   An unusual statistical result calls for leakage and methodology review,
   not a conclusion of retrocausality.

A supplied digest or signature cannot establish actual time, identity,
consent, completeness across undisclosed registries or independent custody.
No user or collaborator has been enrolled; no live experiment or external
provider is contacted. Synthetic tests use temporary keys and known pulse
values. No private key, real trial or user database is committed.

## One-command synthetic rehearsal

    PYTHONPATH=src python -m phichronos.first_contact_rehearsal ./new-first-contact-fixture

On PowerShell set $env:PYTHONPATH="src" first. The new directory must not exist.
The rehearsal creates three 36-event fixtures using known pulse values, temporary
keys, alternating fixed forecasts and complete signed packets. It writes public
keys, family, schedule, signed schedule, records, pins, anchors and report.
The anchors explicitly identify same-process fixture custody; they are not
external time evidence. The report remains HELD. Private keys are disposable
and are not retained in the output directory. A partial directory after failure
must be preserved as a failed rehearsal, not overwritten. Do not publish a
fixture's conditional scores as empirical results.
