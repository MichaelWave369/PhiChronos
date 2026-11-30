# Φ Project Roddenberry R0.7 — Chronos Beacon

Continues R0.6 main merge e50a0cd11a8d9d9daa77df5b43ffeeb209e82781.
This is an offline Ed25519 authenticated pulse contract. It does not implement
a live third-party beacon adapter, trusted timestamp, or independent trial.

## Preregister and provision

Use Python 3.10+ and OpenSSL 3 with Ed25519 support. No Python cryptography
dependency or custom signature algorithm. The optional Beacon module needs
the openssl executable on PATH; the CI explicitly requires it.
Independent operators provision distinct witness and entropy-source keys,
e.g. openssl genpkey -algorithm ED25519 -out witness.pem, then
openssl pkey -in witness.pem -pubout -out witness.pub. Protect private keys
with OS permissions and independent custody; never commit them.

Use chronos_witness.family to create the R0.6 family. Retain its digest
externally. Before forecasting, use chronos_beacon.manifest to pin the
family, trial ID, fixed event count, source ID, exact pulse round, both
SHA-256 fingerprints of canonical Ed25519 SPKI DER keys, and source kind.
Retain the manifest digest externally too. A test-only provider must be
labelled synthetic_fixture; operator_declared_external is an assertion,
not certified provenance. Do not choose a round after seeing pulse values.
Distinct keys do not establish distinct humans or organizations.

## Signed packet

The Python API exposes deterministic constructors and sign_statement.
The witness signs plan_body(manifest), then signs
forecast_body(manifest, frozen_forecast) after the R0.5 freeze operation.
Independently publish both signed receipts before the chosen pulse.
The source independently signs pulse_body(manifest, entropy_hex) using its
own key; this statement binds source ID, round and exactly 256 bits of
entropy, not the forecast. The witness signs closure_body after deriving
outcomes. Audit validates four role-bound signatures and two supplied pins.
See tests/test_chronos_beacon.py for an executable synthetic example.

The packet keys are plan, forecast, forecast_receipt, pulse, closure.
Use PYTHONPATH=src and run:

    python -m phichronos.chronos_beacon fingerprint witness.pub
    python -m phichronos.chronos_beacon sign witness.pem statement.json receipt.json
    python -m phichronos.chronos_beacon audit family.json FAMILY_PIN manifest.json MANIFEST_PIN packet.json witness.pub source.pub

The sign CLI signs an operator-supplied statement; it is not a signing
policy or hardware security module. The auditor enforces statement schemas
and role binding. All message bodies are canonical sorted compact JSON
with a protocol-specific domain prefix. Signature verification uses the
same DER bytes as the fingerprint check.

## Outcome derivation and limits

SHAKE256 expands the 256-bit pulse and pinned manifest digest into
count bits, MSB first. The forecast is not an input to the derivation.
This is deterministic cryptographic expansion, not a guarantee of IID
physical entropy. The conditional exact binomial/Brier calculations reuse
R0.5 and apply the full R0.6 family denominator. A single signed packet
does not establish family completeness; confirmatory_status is always held.
It is not a fabricated R0.5 local generation journal.

No actual timestamps are trusted or inferred from round numbers. Valid
signatures authenticate possession of matching private keys, not identities,
independent publication, secrecy before forecast, or randomness quality.
An operator could sign a synthetic pulse, backdate a statement, or select
an unpublished family. The audit explicitly leaves those verification flags
false. External anchors must actually be retained independently, and
provider-specific publication proofs must be verified separately. A live
adapter must authenticate the native provider protocol, not simply re-sign
downloaded bytes with an operator key.

Next: externally witnessed native beacon adapter and precommitted round
schedule, family-wide pulse reuse and abort tracking, and optional
PhiGenesis/PhiMemory9 evidence handoffs. No retrocausal claim.
