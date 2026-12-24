export interface Env {
  ALLOWED_ORIGINS?: string;
}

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

    const respond = (body: unknown, status: number, cache = 'no-store') => {
      const responseHeaders = new Headers(headers);
      responseHeaders.set('content-type', 'application/json; charset=utf-8');
      responseHeaders.set('cache-control', cache);
      return new Response(JSON.stringify(body), { status, headers: responseHeaders });
    };

    if (request.method === 'OPTIONS') return new Response(null, { status: 204, headers });
    if (origin && !corsOrigin) return respond({ error: 'origin_not_allowed', request_id: requestId }, 403);
    if (request.method !== 'GET') return respond({ error: 'method_not_allowed', request_id: requestId }, 405);

    const url = new URL(request.url);
    if (url.pathname === '/api/v1/health') {
      return respond({ status: 'ok', service: 'atlas-api', version: '0.1.0', request_id: requestId }, 200);
    }
    return respond({ error: 'not_found', request_id: requestId }, 404);
  },
};
