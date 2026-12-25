# ATLAS Finance — $0-first deployment architecture

## Decision

Build the replacement web application using only services that can remain on their published free tiers. Do not add a paid subscription, paid compute, paid database, paid market-data feed, or paid object storage during this phase. Do not enable automatic billing upgrades. When a free quota is exhausted, the affected non-critical operation must fail safely, degrade, or be throttled rather than silently incur a charge.

This is a cost-constrained launch architecture, not a promise that 10,000 monthly active users can be served indefinitely at $0. Capacity must be measured against actual traffic and provider quotas.

## Target deployment

| Layer | Free-tier choice | Responsibility |
|---|---|---|
| Frontend | Cloudflare Pages | Static React + TypeScript application |
| API | Cloudflare Workers Free | Lightweight API, auth-token verification, validation, cache lookup and routing |
| Database | Existing Neon Free project / development branch initially | PostgreSQL persistence for instruments, snapshots, corporate actions and private workspace data |
| Authentication | Neon Auth free allowance, subject to branch capability and setup validation | User identity and JWT issuance |
| Scheduled Python jobs | Existing GitHub Actions workflows | NIFTY 500 refresh, NSE corporate-action ingestion, reconciliation and data-quality checks |
| File storage | No persistent upload bucket initially | Parse broker files in request memory; persist validated rows and source metadata in PostgreSQL |
| Static caching | Cloudflare Pages/CDN and Worker cache where permitted | Shared delayed market snapshots |
| CI/CD | Existing GitHub Actions | Tests, build, security checks and deployment |

Do not introduce Google Cloud Run, Vercel paid functions, Render paid instances, Cloudflare Workers Paid, Neon Launch, Supabase Pro, or R2 paid usage in the $0 phase. Cloud Run is deliberately excluded because a billing account and overage exposure are incompatible with the strict no-spend requirement.

## Important free-tier constraints

### Cloudflare Workers Free

Published limits include 100,000 requests/day, 10 ms CPU time per request, 128 MB memory and a limited number of Cron Triggers. A request that exceeds the daily request allowance can fail. Keep Worker code lightweight: validate requests, verify tokens, read/write bounded records, and serve cached responses. Do not run pandas, full-universe screening, large CSV parsing, or portfolio-wide heavy calculations in a Worker.

The 100,000 daily request limit is not sufficient headroom for the earlier illustrative estimate of 3 million requests/month (approximately 100,000/day on average). Therefore:
- Keep static assets on Pages, not behind Worker execution.
- Avoid Worker invocation for every static asset.
- Cache public market snapshots.
- Batch API requests and paginate responses.
- Set per-user rate limits and global circuit breakers.
- Measure Worker invocations/day before public launch.
- Do not claim 10K MAU capacity until a load test and traffic model demonstrate headroom.

### Neon Free

Current published allowance: 100 CU-hours/project/month, 1 GB PostgreSQL storage/project, 5 GB public network transfer/project/month, and limited restore/monitoring features. Free compute can autoscale, but total monthly compute-hours and storage/egress are bounded.

Controls:
- Keep the existing development branch isolated; do not use production.
- Keep raw price history bounded and avoid storing duplicate provider payloads.
- Retention-manage high-volume observations.
- Precompute common market summaries.
- Use a connection pooler and strict connection limits.
- Add storage, compute-hour and egress quota monitoring.
- Stop ingestion safely before exhausting database storage or transfer.
- Never treat a Free plan as a production backup/SLA substitute.

### GitHub Actions

Reuse the existing CI and scheduled Python workflows. Check the repository visibility and the current included Actions minutes before enabling additional schedules. Avoid overlapping jobs, use concurrency groups, batch API calls, cache Python dependencies and retain diagnostics with bounded retention. Do not schedule high-frequency market polling on GitHub Actions.

### Market-data licensing

Free hosting does not grant market-data rights. Public display/redistribution of NSE/BSE data must not be enabled unless the source terms or a written licence permit the intended use. Third-party Yahoo/DalalOS data must remain clearly attributed and subject to its applicable terms. No exchange-authorised real-time feed is included in this $0 design. Delayed data is still subject to source licensing and redistribution conditions.

## Application architecture

1. Cloudflare Pages serves the React/TypeScript single-page application.
2. Cloudflare Workers expose a small versioned API.
3. Workers validate authentication tokens and set tenant context for database operations; all private data remains protected by PostgreSQL RLS.
4. Neon PostgreSQL remains the system of record.
5. GitHub Actions run Python ingestion, identity resolution, corporate-action accounting validation and reconciliation on controlled schedules.
6. Common NIFTY 500 market snapshots and screening results are computed once. Where source terms permit public display, publish compact versioned JSON snapshots as static Cloudflare Pages assets so anonymous market browsing does not invoke a Worker. Do not publish any market-data payload until redistribution rights are established.
7. Keep authenticated Worker API calls for user-specific portfolio data and protected operations. Set an initial operating budget of no more than 30,000 Worker invocations/day; static asset requests must bypass Worker execution. Batch endpoints and avoid polling. The earlier 3-million monthly API-request scenario would average about 100,000 Worker requests/day and has no free-tier headroom.
8. Per-user portfolio calculations are bounded and cached by portfolio version. Heavy historical batch calculations are not run inside Workers.
9. No broker upload is retained as a public object. Parse in memory, validate, store normalized rows and file hash metadata, and keep sensitive source documents out of public storage.

## Migration approach

The existing Streamlit app remains the fallback while the new frontend is built. Do not remove Streamlit or replace the current deployment until feature parity and acceptance tests pass.

### Phase 0 — Free-tier guardrails
- Create a separate migration branch.
- Keep PR #24 draft/unmerged and keep production untouched.
- Confirm Cloudflare account free-tier availability and Pages/Workers deployment permissions.
- Configure no-spend controls; do not add payment methods or paid subscriptions.
- Document provider quotas and safe failure modes.

### Phase 1 — Frontend foundation
- Build React + TypeScript frontend using Cloudflare Pages.
- Preserve ATLAS visual identity and core navigation.
- Add responsive layout, route handling, API client, loading/error/empty states.
- No fabricated market prices or sample portfolio values in production UI.

### Phase 2 — Lightweight API
- Add Cloudflare Worker API with /api/v1/health first.
- Add request IDs, CORS allowlist, schema validation, rate limiting and safe error responses.
- Add JWT verification and tenant-scoped database access only after authentication/RLS design is tested.
- Do not expose database credentials or privileged tokens to the browser.

### Phase 3 — Database integration
- Use only the Neon development branch.
- Reuse existing migrations and schema; do not apply migration 006 without explicit approval.
- Verify non-owner application role, RLS isolation and bounded connection usage.
- Keep production branch untouched.

### Phase 4 — Feature migration
Port one feature at a time:
1. Home / Market Monitor using cached snapshots.
2. Stock Intelligence and historical charts.
3. Technical and fundamental screeners using precomputed/batched results.
4. Portfolio Review and transaction ledger.
5. Corporate-action-adjusted accounting.
6. Watchlists, saved scans and alerts.

Python ingestion and financial calculation logic should remain in the existing Python codebase until each equivalent implementation is validated. Do not rewrite accounting formulas casually.

### Phase 5 — Load, security and quota testing
- Test 100 concurrent sessions with realistic request mixes.
- Test daily request volume, p50/p95/p99 latency, Worker CPU, database compute-hours, storage and egress.
- Test RLS with at least two users and a non-owner database role.
- Test rate-limit behaviour and safe degradation at quota limits.
- Test ingestion idempotency, stale-data alerts and corporate-action edge cases.
- Test restore/recovery independently.

### Phase 6 — Cutover
Only after all feature acceptance criteria pass:
- Deploy the new frontend and API.
- Run a controlled pilot.
- Keep Streamlit available as a rollback path.
- Retire Streamlit only after the new application is stable and the user explicitly approves cutover.

## Launch gates

The project is not production-ready merely because it deploys. Before opening public registration:
- Market-data redistribution rights are established.
- Authentication, session handling and account deletion are tested.
- RLS and tenant isolation pass.
- Secrets are stored only in platform secret stores.
- Database restore and incident procedures are tested.
- No critical data-quality or accounting tests fail.
- Quota monitoring and fail-safe behaviour are live.
- 100-concurrent-user load test passes.
- Privacy, retention and legal review is completed.

## Cost policy

Target infrastructure spend: ₹0/month during the free phase.

If a provider requires a billing account, disable automatic upgrades and configure hard spending controls where available. If a hard $0 guarantee cannot be enforced, do not activate that service. When quotas are reached, throttle or pause the relevant feature and inform the operator; do not silently switch to paid usage.

Review actual usage weekly during pilot and monthly after launch. Paid upgrades require a separate explicit decision.