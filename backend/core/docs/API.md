# API Documentation — Core

**App:** `core`
**Version:** 1.3.0
**Base prefix:** N/A — registered directly in `core/urls.py`, not under `/api/v1/` (per CLAUDE.md §23)
**Auth:** Public — both endpoints, no auth required (§23)
**Throttle:** None — excluded from rate limiting (§23)
**Access level:** Public

## Change History

| Version | Date | Author | Summary |
|---------|------|--------|---------|
| 1.0.0 | 2026-06-18 | Claude Code | Initial scaffold — health check endpoints and standard response envelope |
| 1.1.0 | 2026-06-29 | AI (Claude) | Reformats to the project-wide documentation format standard: adds metadata header, converts Change History to the standard `Version\|Date\|Author\|Summary` shape, numbers endpoints hierarchically — no content/contract changes |
| 1.2.0 | 2026-09-26 | AI (Claude Opus 5.5) | §1.1 `/health/` also returns the running `version` (additive); §1 both probes answer over plain HTTP in staging and production (`SECURE_REDIRECT_EXEMPT`), so a load balancer's HTTP probe is not redirected (deploy.md §15 (Health endpoints)) |
| 1.3.0 | 2026-09-27 | AI (Claude Opus 5.5) | Global Error Codes: `NOT_FOUND` and `INTERNAL_SERVER_ERROR` now also cover requests that never reach a DRF view — an unrouted URL and an exception raised outside DRF return the standard error envelope (`core/urls.py` `handler404`/`handler500`) instead of Django's HTML pages |

## Generic envelopes (referenced throughout)

All API endpoints (under `/api/v1/`) use these shapes. The two endpoints in this file are the exception — they're public infrastructure checks, not under `/api/v1/`, and use minimal `{"status": "..."}` bodies instead (see §1).

**Success:**
```json
{
  "success": true,
  "message": "...",
  "data": {},
  "meta": {}
}
```

**Error:**
```json
{
  "success": false,
  "error": {
    "code": "ERROR_CODE",
    "message": "...",
    "details": {}
  },
  "meta": {}
}
```

**Paginated List:**
```json
{
  "success": true,
  "message": "",
  "data": [],
  "meta": {
    "count": 100,
    "page": 1,
    "page_size": 20,
    "next": "https://api.example.com/api/v1/resource/?page=2",
    "previous": null
  }
}
```

**Global Error Codes:**

| Code | HTTP Status | Meaning |
|------|-------------|---------|
| `INTERNAL_SERVER_ERROR` | 500 | Unhandled exception |
| `VALIDATION_ERROR` | 400 | Request body validation failed |
| `AUTHENTICATION_REQUIRED` | 401 | No credentials provided |
| `AUTHENTICATION_FAILED` | 401 | Invalid or expired credentials |
| `PERMISSION_DENIED` | 403 | Authenticated but not authorized |
| `NOT_FOUND` | 404 | Resource not found |
| `METHOD_NOT_ALLOWED` | 405 | HTTP method not supported |
| `RATE_LIMIT_EXCEEDED` | 429 | Throttle limit hit |

**Outside DRF.** A request that never reaches a DRF view gets the same envelope from Django's error handlers (`core/urls.py` → `core.views.not_found` / `core.views.server_error`, applied when `DEBUG` is False): an unrouted URL — `/api/v1/does-not-exist/`, or any path outside `/api/v1/` — returns 404 `NOT_FOUND` with message `Not found.`, and an exception raised in middleware or a non-DRF view returns 500 `INTERNAL_SERVER_ERROR` with message `An unexpected error occurred.`. Both carry `details: {}` and `meta: {}`, exactly as the DRF handler does, plus the usual `X-Request-ID` header; neither ever carries exception text or a traceback (Django logs the exception server-side).

## 1. Health Checks

Both probes are exempt from the HTTPS redirect in staging and production (`SECURE_REDIRECT_EXEMPT`), so they answer over plain HTTP as well; every other path still redirects.

### 1.1 Liveness — `GET /health/`

**Auth required:** No (public)
**Throttle class:** None
**Purpose:** Liveness check — confirms the process is running.

**Response (200 OK):**
```json
{ "status": "ok", "version": "0.1.0" }
```

**Business rules:** Always returns 200 while the process is alive. No DB check performed. `version` is the application version (`core.__version__`, read from the repository's `VERSION` file), so a deployer can confirm which release is live.

### 1.2 Readiness — `GET /ready/`

**Auth required:** No (public)
**Throttle class:** None
**Purpose:** Readiness check — confirms the service is ready to handle traffic (DB connected).

**Response (200 OK):**
```json
{ "status": "ready" }
```

**Response (503 Service Unavailable):**
```json
{ "status": "not ready" }
```

**Business rules:** Returns 503 if the database connection cannot be established.
