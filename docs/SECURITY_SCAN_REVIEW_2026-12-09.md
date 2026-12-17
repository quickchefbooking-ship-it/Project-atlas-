# Security scan review — 2026-12-09

## Scope and status

This review covers the AtlasOnePro Python repository branch `atlas/security-scan-baseline-2026-12-09`. The workflow is read-only and does not deploy, change production data, or access secrets.

## Dependency audit

The initial `pip-audit` run identified vulnerable pinned versions:

| Package | Previous pin | Updated pin |
|---|---:|---:|
| FastAPI | 0.115.0 | 0.166.0 |
| Starlette | 0.38.6 (transitive) | 1.6.0 |
| Pydantic | 2.8.2 | 2.14.4 |
| pytest | 8.3.2 | 9.0.3 |
| python-dotenv | 1.0.1 | 1.2.4 |
| Pillow | 10.4.0 | 13.0.0 |
| PyJWT | 2.10.1 | 2.15.1 |

Added `defusedxml==0.7.1` for safe parsing of untrusted XML. The updated dependency audit passed on the exact head associated with workflow run #48236072722.

## High-confidence static-analysis findings fixed

- **XML entity parsing (Bandit B314):** switched both official legislation feed and document parsing to defusedxml; forbidden entity declarations are rejected and converted into safe source errors. Regression tests cover direct entity blocking and adapter handling.
- **Network bind exposure (Bandit B104):** the development `run_server()` now binds only to loopback (`127.0.0.1`). A regression test verifies this even when API authentication is enabled. Production hosting must be configured separately by its deployment environment.

## Remaining medium-confidence SQL-construction findings

The full Bandit report continues to display nine medium-confidence B608 findings for manual visibility. They were reviewed as parameterized SQL with fixed/allowlisted SQL fragments, not untrusted values interpolated into statements:

- `atlas_engine/storage.py`: task update column names are checked against a fixed allowlist; values are bound parameters.
- `atlas_engine/storage.py`: variable-length `IN` clauses use generated `?` placeholders; IDs are supplied as bound parameters.
- `atlas_engine/storage.py`: lesson search uses constant column names and repeated fixed SQL expressions; search patterns are bound parameters.
- `atlas_engine/storage.py`: source-document filter clauses are selected from fixed templates; state and limit values are bound.
- `atlas_engine/tenant_lesson_review.py`: evaluation IDs are validated and bound to generated placeholders.
- `atlas_engine/tenant_professor_memory.py`: status clause is a fixed template with a bound status value; deletion IDs are first read from the tenant/owner-scoped database query and then bound.
- `atlas_engine/tenant_step_execution_repository.py`: dependency identifiers come from the validated plan contract and are bound to generated placeholders.

The CI gate fails on high-confidence medium-or-higher findings. A second Bandit pass prints all medium-confidence findings without failing, so new findings remain visible for review. These B608 items should be revisited if the query construction or validation paths change.

## Release gate

This work remains in draft PR #127 and is not merged. The dependency and static-analysis checks passing does not certify the application, replace penetration testing, or establish SOC 2 / ISO 27001 / Cyber Essentials / UK GDPR compliance.
