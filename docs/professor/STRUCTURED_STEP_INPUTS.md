# Structured inputs for Professor plan steps

Plan steps now support an optional `input_parameters` JSON object. This closes
the gap between natural-language objectives and capabilities that need
multiple typed inputs such as an instrument, timeframe, candle count and
hypothetical starting cash.

## Contract

- Parameters must be a JSON object with string keys.
- Values must be finite JSON-compatible scalars, objects and arrays.
- The object is detached from caller-owned values and recursively immutable
  once the plan step is created.
- Maximum serialized size is 16 KiB per step.
- Common credential-like field names (API keys, passwords, tokens, secrets and private keys) are rejected; credentials must live in a dedicated secret store, never in plan JSON.
- Parameters are persisted inside canonical plan JSON.
- Older persisted plans without the field decode as an empty object. Because the
canonical plan representation now includes this field, any outstanding
pre-change approval digest will no longer match and must be reviewed and
reissued rather than silently reused.
- Structured parameters are included in the canonical plan digest used by
  action-bound owner approval.

## Validation and dispatch

During plan preview, explicit parameters are validated against the exact
registered capability input schema. A mismatch blocks the step before it can
become structurally ready.

When parameters are omitted, only existing safe built-in objective mappers
remain available. A capability requiring multiple independent inputs cannot
silently infer them from free text; it must receive explicit structured
parameters.

At dispatch, the runtime validates the structured object again immediately
before reserving the execution audit event and invoking the trusted handler.
Invalid inputs fail the step safely rather than leaving a worker lease
unresolved.

## Security properties

- Task text never becomes executable code.
- Unknown fields are rejected by the capability's JSON Schema.
- Caller scopes, capability version, plan risk and existing approval policy
  remain independently enforced.
- Structured inputs are included in the approval digest, so changing a
  parameter changes the exact plan version being approved.
- This change does not enable new capabilities or turn on global execution.

The next trading integration can now register a capability with a typed schema
and receive validated parameters through the Professor plan lifecycle, rather
than parsing symbols, amounts or timeframes out of prose.
