# Φ Project Roddenberry R0.8 — Temporal Convergence

Continues verified R0.7 main merge 3d4f8f9cfbd3c8166e224d4ab59556be5666f620.
Adds two independent offline interfaces in PhiChronos, not new authority or a
production connection. Upstream repositories are not changed.

## Native causal control

PhiGenesis revision e5996fd680ad39f051f31659a20f8d546f1c0991,
experiments/phi_genesis_002.py blob 6c34162b9f8488741324629adb2fbea3e5e8d284.
The adapter checks the Git blob digest and executes the exact checked bytes,
then calls the actual upstream refine function with NumPy. It validates the
resulting partition against all provided observations and forecasts binary
outputs of bounded action sequences. Input contains complete observed
transition tables, binary outputs, and queries with start/action sequence only.
This is a deterministic causal positive control, not unseen IID bits,
general intelligence, or evidence of access to future information.

    PYTHONPATH=src python -m phichronos.temporal_convergence causal /path/to/PhiGenesis request.json result.json

See tests/test_temporal_convergence.py for example request. The source-blob
check is not a sandbox; a trusted local Python/NumPy environment is required.
The declared revision is the reviewed source reference; the adapter verifies
the selected file, not the entire checkout.

## PhiMemory9 evidence handoff

PhiMemory9 revision d6e5ab1bead458d9af37636d2e81782bf4314276,
src/phimemory9/governance.py blob ec3d045669160637b9d498b6521369e3c57ba50a.
The adapter recomputes the R0.6 family audit from exported chains and pins
rather than trusting a supplied summary. It emits an unapproved R0.4 ENTER
plan with explicit existing blob ID, digest-linked provenance, status counts
and conditional result only. No raw forecasts, outcomes, signer keys,
personal data or database access. All experimental verification flags stay
false; confirmatory status is held even for a complete positive fixture.
Digest references are not proof of time or source truth.

    PYTHONPATH=src python -m phichronos.temporal_convergence memory-draft family.json FAMILY_PIN exports.json pins.json TARGET_BLOB_ID draft.json

The operator must independently review the full draft and selected database.
Use the pinned PhiMemory9's native plan-review command and only apply with
explicit matching approval if appropriate. The adapter never invokes apply.
The dedicated native CI test deliberately applies a synthetic draft to a
fresh disposable SQLite database and verifies source binding and replay
rejection; this is not authorization to write a real memory store.
The memory export covers R0.6 local Horizon family records only, not R0.7
signed beacon packets; no equivalence is fabricated.

## Reproduction and gates

Standard core tests require no NumPy. The dedicated native CI job checks out
both exact upstream revisions, installs pinned NumPy, runs the actual native
control and governed-memory fixture. No network at runtime of the adapter.
No production bridge, automatic ingestion, model execution authority,
independent timestamp, or actual blinded experiment is claimed. R0.7 native
external beacon and family-wide signed pulse scheduling remain open.

Next R0.9: prepare an independently controlled pilot, with external entropy
and timestamp verification, fixed registry and explicit consent; hold any
empirical claim until independently witnessed execution and replication.
