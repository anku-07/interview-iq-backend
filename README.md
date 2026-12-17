# Interview IQ Backend

FastAPI and MongoDB backend for Interview IQ. Copy `.env.example` to `.env` and supply a MongoDB connection string for a TLS-enabled deployment. Run these commands from the repository root with Python 3.12 or later.

See the [backend and API reference](docs/backend-api.md) for the endpoint count, example responses, timer integration, and folder structure.

```bash
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --host localhost --port 8000 --reload
```

## Local frontend

Open Next.js at `http://localhost:3000` and use `http://localhost:8000` for FastAPI. Use `localhost` consistently because the hostname controls where the browser sends cookies. Keep `INTERVIEW_COOKIE_SECURE=false` and `INTERVIEW_COOKIE_DOMAIN` empty for local HTTP. The default `CORS_ALLOWED_ORIGINS` is `http://localhost:3000`.

For direct browser calls, use `withCredentials: true` in Axios or `credentials: "include"` in `fetch`, for setup and every protected API call. Send setup as `FormData`. The browser will set the multipart `Content-Type` and boundary.

## Interview API

| Endpoint | Session and CSRF requirements | Success |
| --- | --- | --- |
| `POST /api/v1/interviews/setup` | Trusted origin and multipart `name`, `email`, `duration`, `resume` fields | `201` with public session details, including `data.interview_id` and `data.session_expires_at`, plus two `Set-Cookie` headers |
| `GET /api/v1/interviews/{interview_id}` | Both interview cookies and a matching path ID | `200` with interview details, including `data.ends_at` and `data.server_time` |
| `POST /api/v1/interviews/{interview_id}/verify` | Both interview cookies and a matching path ID | `200` with session status and expiry |
| `POST /api/v1/interviews/{interview_id}/start` | Both interview cookies, a matching path ID, and a trusted origin | `200` with start and end times and server time |

For an interview with `status` set to `in_progress`, initialize the countdown with `Math.max(0, Date.parse(ends_at) - Date.parse(server_time))` in milliseconds. Use the start response when the interview begins and fetch the details endpoint after a page reload to restore the countdown. For a pending interview, `ends_at` is `null`.

Setup sets `interview_session` and `interview_id` as `HttpOnly`, `SameSite=Lax` cookies with `Path=/`. Both expire at `session_expires_at` to HTTP cookie precision. HTTPS responses set `Secure`. `INTERVIEW_COOKIE_SECURE=true` also sets it when FastAPI receives HTTP from a TLS-terminating proxy. `SESSION_EXPIRY_HOURS` defaults to 24. MongoDB stores the token hash.

The frontend uses `data.interview_id` to build route URLs and lets the browser or Next.js proxy send both cookies. The setup JSON no longer includes `session_token`, and bearer headers no longer authenticate interview requests. Remove interview token storage and authorization-header code. Existing bearer-only browser sessions need to run setup again to receive the cookies. One cookie pair applies to the browser at a time. A new setup replaces that pair.

Missing, invalid, expired, or mismatched session cookies return `401`. Setup and start validate the browser's `Origin` against `CORS_ALLOWED_ORIGINS`, falling back to the origin from `Referer` when `Origin` is absent. Missing or untrusted origins return `403` for an otherwise valid request. Browser requests supply these headers. When testing setup or start with an HTTP client, send `Origin: http://localhost:3000` or another configured origin. Other responses include `400` for an invalid PDF, `413` for a resume over 5 MiB, `422` for invalid form fields, `409` when an authenticated interview cannot start, and `503` for database failures.

## Next.js proxy and production

Use HTTPS on the public frontend and set `INTERVIEW_COOKIE_SECURE=true` on the backend. Set `CORS_ALLOWED_ORIGINS` to the exact public frontend origin, including any non-default port. For multiple trusted frontends, use a comma-separated list. Wildcard origins are rejected because requests include credentials.

The simplest deployment serves the frontend and interview endpoints on the same public hostname. Have the browser call the relative `/api/v1/interviews/...` path and route it to FastAPI through a reverse proxy or a [Next.js external rewrite](https://nextjs.org/docs/app/api-reference/config/next-config-js/rewrites). Leave `INTERVIEW_COOKIE_DOMAIN` empty. The browser associates the host-only cookies with the public frontend hostname, so they are also available on incoming Next.js requests.

If using a custom Next.js Route Handler as a proxy, forward the incoming `Cookie` header and the original `Origin` or `Referer` to the configured backend, and relay the two upstream `Set-Cookie` headers separately on the setup response. Preserve missing or untrusted origins for backend validation. Use uncached server-side fetches for session data and avoid logging cookie headers. A server-side fetch needs explicit cookie forwarding from the incoming request.

For direct calls between separate HTTPS subdomains on the same site, allow the frontend origin and enable credentials on the browser request. If the Next.js host also needs to receive the cookies, set `INTERVIEW_COOKIE_DOMAIN` to a parent domain shared by both hosts and use only a domain whose subdomains you trust. For deployments on unrelated sites, use the same-host proxy so `SameSite=Lax` works.

## Tests

```bash
python -m unittest discover -s tests -v
```

The tests send requests through FastAPI with mocked MongoDB operations. They exercise cookie attributes, protected routes, session and origin rejection, credentialed CORS, and resume validation.
