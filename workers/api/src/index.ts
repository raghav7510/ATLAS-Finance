export interface Env {
  ALLOWED_ORIGINS?: string;
}

const json = (body: unknown, status = 200, requestId = crypto.randomUUID()) =>
  new Response(JSON.stringify(body), {
    status,
    headers: {
      'content-type': 'application/json; charset=utf-8',
      'cache-control': 'no-store',
      'x-content-type-options': 'nosniff',
      'x-request-id': requestId,
    },
  });

export default {
  async fetch(request: Request, env: Env): Promise<Response> {
    const requestId = request.headers.get('cf-ray') ?? crypto.randomUUID();
    const origin = request.headers.get('origin');
    const allowedOrigins = (env.ALLOWED_ORIGINS ?? '').split(',').map((item) => item.trim()).filter(Boolean);
    const corsOrigin = origin && allowedOrigins.includes(origin) ? origin : '';
    const headers = new Headers({
      'access-control-allow-methods': 'GET, OPTIONS',
      'access-control-allow-headers': 'content-type, authorization',
      'vary': 'Origin',
      'x-request-id': requestId,
      'x-content-type-options': 'nosniff',
    });
    if (corsOrigin) headers.set('access-control-allow-origin', corsOrigin);

    if (request.method === 'OPTIONS') return new Response(null, { status: 204, headers });
    if (origin && !corsOrigin) return json({ error: 'origin_not_allowed', request_id: requestId }, 403, requestId);
    if (request.method !== 'GET') return json({ error: 'method_not_allowed', request_id: requestId }, 405, requestId);

    const url = new URL(request.url);
    if (url.pathname === '/api/v1/health') {
      return new Response(JSON.stringify({ status: 'ok', service: 'atlas-api', version: '0.1.0', request_id: requestId }), {
        status: 200,
        headers: { ...Object.fromEntries(headers), 'content-type': 'application/json; charset=utf-8', 'cache-control': 'no-store' },
      });
    }
    return json({ error: 'not_found', request_id: requestId }, 404, requestId);
  },
};
