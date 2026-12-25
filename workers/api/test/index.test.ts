import assert from 'node:assert/strict';
import test from 'node:test';
import worker from '../src/index.ts';

const env = { ALLOWED_ORIGINS: 'https://atlas.example,http://localhost:5173' };
const fetch = (path = '/api/v1/health', init = {}, headers = {}) =>
  worker.fetch(new Request(`https://api.atlas.example${path}`, { ...init, headers }), env);

test('health endpoint returns a no-store JSON health response', async () => {
  const response = await fetch();
  assert.equal(response.status, 200);
  assert.equal(response.headers.get('content-type'), 'application/json; charset=utf-8');
  assert.equal(response.headers.get('cache-control'), 'no-store');
  const body = await response.json();
  assert.equal(body.status, 'ok');
  assert.equal(body.service, 'atlas-api');
  assert.ok(body.request_id);
});

test('health endpoint allows an explicitly configured browser origin', async () => {
  const response = await fetch('/api/v1/health', {}, { origin: 'https://atlas.example' });
  assert.equal(response.status, 200);
  assert.equal(response.headers.get('access-control-allow-origin'), 'https://atlas.example');
  assert.equal(response.headers.get('vary'), 'Origin');
});

test('disallowed origins are rejected, including preflight requests', async () => {
  const response = await fetch('/api/v1/health', { method: 'OPTIONS' }, { origin: 'https://evil.example' });
  assert.equal(response.status, 403);
  assert.equal((await response.json()).error, 'origin_not_allowed');
  assert.equal(response.headers.get('access-control-allow-origin'), null);
});

test('allowed CORS preflight is accepted with bounded methods and headers', async () => {
  const response = await fetch('/api/v1/health', { method: 'OPTIONS' }, { origin: 'https://atlas.example' });
  assert.equal(response.status, 204);
  assert.equal(response.headers.get('access-control-allow-origin'), 'https://atlas.example');
  assert.equal(response.headers.get('access-control-allow-methods'), 'GET, OPTIONS');
  assert.equal(response.headers.get('access-control-allow-headers'), 'content-type, authorization');
});

test('non-GET methods are rejected', async () => {
  const response = await fetch('/api/v1/health', { method: 'POST' });
  assert.equal(response.status, 405);
  assert.equal((await response.json()).error, 'method_not_allowed');
});

test('unknown paths return a structured 404', async () => {
  const response = await fetch('/api/v1/private');
  assert.equal(response.status, 404);
  assert.equal((await response.json()).error, 'not_found');
});
