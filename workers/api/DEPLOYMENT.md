# ATLAS Finance Worker deployment

## Scope

This directory contains the lightweight Cloudflare Worker API scaffold. The current implementation exposes only `GET /api/v1/health`; it is not the production ATLAS API and does not connect to Neon or authenticate users.

## Cloudflare build settings

- Repository: `raghav7510/ATLAS-Finance`
- Production branch during development: `feat/free-tier-platform-foundation`
- Root directory: `workers/api`
- Build command: leave empty
- Deploy command: `npx wrangler deploy`
- Preview command: `npx wrangler deploy --dry-run`

## Local validation

Run from this directory:

```bash
npm install
npx tsc --noEmit
npm test
npx wrangler deploy --dry-run
```

Deploy only after validation and after confirming the Cloudflare account and environment configuration. Do not put database credentials or authentication secrets in source control.

## CORS

`ALLOWED_ORIGINS` must contain the exact deployed frontend origin before browser integration. The checked-in default is for local development only.
