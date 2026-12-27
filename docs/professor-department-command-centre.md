# Professor department command centre

The mobile-first department oversight page is served at `/professor/command`.

## Read endpoints

- `GET /professor/departments` — authenticated directory of trusted department and boss manifests.
- `GET /professor/delegations?limit=50` — authenticated, tenant-filtered proposal list.
- `GET /professor/reports?limit=100` — authenticated, tenant-filtered recent progress report feed.
- `GET /professor/delegations/{delegation_id}/reports?limit=50` — reports for one tenant-owned proposal.

All read endpoints require a verified principal with `professor:chat`. The report submission endpoint requires `professor:report`; delegation creation requires `professor:delegate` and the department-specific scope.

## Proposal and reporting endpoints

- `POST /professor/delegations` — creates an immutable proposal only. Department enablement is sourced from trusted server-side tenant configuration; it is never accepted from request data.
- `POST /professor/delegations/{delegation_id}/brief` — asks the explicitly configured text-only provider for a draft analysis. It returns HTTP 503 while no provider is configured.
- `POST /professor/delegations/{delegation_id}/reports` — stores an append-only report with state, progress, summary, evidence references, blockers and recommendations.

## Safety boundaries

- Department definitions are application-owned. Their lifecycle state must permit use, and tenant enablement is a separate trusted control.
- Proposals are stored with `status='proposed'`, `execution_authorized=0` and `external_actions_authorized=0`.
- Progress reports are append-only and tenant-filtered.
- Boss reasoning has no tools, browser, account connectors or action handlers. It returns a draft for human review; it must not claim it completed work.
- No endpoint in this command-centre surface places trades, transfers funds, sends messages, publishes content, changes billing, or deploys software.
- The dashboard is a read-only oversight view. It does not itself provision departments or approve proposals.

## Provider and deployment requirements

Boss reasoning reuses the Professor's explicitly configured OpenAI-compatible text provider. For the £0 operating target, use a local/self-hosted model only; do not configure a paid hosted provider without separate explicit approval. A local Ollama endpoint on loopback is suitable only when the Atlas application runs on the same machine. A hosted browser deployment cannot reach a user's private PC loopback address.

The hosted OIDC identity configuration and tenant database must be provisioned separately before private routes can be used. The dashboard HTML route may load without a session, but its data APIs remain protected and should show sign-in/authorisation errors until a verified identity is present.

## Current limitations

The eight department bosses are trusted role definitions, not eight continuously running autonomous agents. Department lifecycle states and tenant enablement remain fail-closed. The system currently has no background worker that automatically claims and completes department proposals. Reports can be recorded through the authenticated report API, but a real department work runner and model-backed evidence workflow remain future work.
