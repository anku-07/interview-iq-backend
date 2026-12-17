# Interview IQ backend and API reference

Interview IQ uses FastAPI for HTTP routes and MongoDB for interview records and admin sessions. The current candidate workflow covers résumé upload, session verification, interview details, and starting a timed interview.

## Endpoint count

| Group | Count | Endpoints |
| --- | ---: | --- |
| Interview APIs | **4** | Setup, details, verify, start |
| Service endpoints | 2 | `GET /`, `GET /health` |
| Admin JSON API | 1 | `GET /admin/api/interviews` |
| Admin portal and form routes | 4 | Portal, login page, login submission, logout |
| **Application routes** | **11** | One route per HTTP method and path |

There are **7 JSON endpoints**, including the admin listing API. Swagger at `/docs` shows the **6** interview and service endpoints. The application also serves `/openapi.json`, `/redoc`, and the admin assets under `/admin/assets`.

## Run locally

Use Python 3.12 or later. Copy [`.env.example`](../.env.example) to `.env` if you need a local configuration. Set `MONGODB_URL` to a reachable TLS-enabled MongoDB instance. For the admin portal, configure `ADMIN_PASSWORD` and optionally override `ADMIN_USERNAME`, which defaults to `admin`.

```bash
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --host localhost --port 8000 --reload
```

The examples use `http://localhost:8000` for the backend and `http://localhost:3000` for the frontend. Put the frontend origin in `CORS_ALLOWED_ORIGINS`. For local HTTP, keep `INTERVIEW_COOKIE_SECURE=false` and `INTERVIEW_COOKIE_DOMAIN` empty.

## Interview APIs

Setup sets two `HttpOnly`, `SameSite=Lax` cookies named `interview_session` and `interview_id`. Both expire at `data.session_expires_at`. The default session lifetime is 24 hours. For direct browser calls, use `credentials: "include"` with Fetch or `withCredentials: true` with Axios, including on setup. Use the returned `data.interview_id` in the protected paths. Setup and start require an allowed `Origin`, with `Referer` used as a fallback when `Origin` is absent.

### 1. Set up an interview

**`POST /api/v1/interviews/setup`** returns `201 Created`.

Send `multipart/form-data` with the following fields. When using browser `FormData`, let the browser set the `Content-Type` header and multipart boundary.

| Field | Required value |
| --- | --- |
| `name` | String from 2 to 100 characters |
| `email` | Valid email address |
| `duration` | One of `5`, `10`, `15`, `20`, or `30` minutes |
| `resume` | PDF upload, up to 5 MiB |

The response contains résumé metadata and sets both session cookies.

```json
{
  "success": true,
  "message": "Interview session created successfully",
  "data": {
    "name": "Example Candidate",
    "email": "candidate@example.com",
    "duration": 5,
    "interview_id": "a02e76d4-834a-4a8a-a896-b2e4976f84de",
    "status": "pending",
    "resume": {
      "filename": "resume.pdf",
      "content_type": "application/pdf",
      "size": 24576
    },
    "created_at": "2026-12-17T10:00:00Z",
    "session_expires_at": "2026-12-18T10:00:00Z"
  }
}
```

### 2. Get interview details

**`GET /api/v1/interviews/{interview_id}`** returns `200 OK`. Send both session cookies. The response includes the interview status and a fresh UTC `server_time`. A pending interview has `started_at`, `ends_at`, and `completed_at` set to `null`. The example shows a running interview.

```json
{
  "success": true,
  "message": "Interview details fetched successfully",
  "data": {
    "name": "Example Candidate",
    "email": "candidate@example.com",
    "duration": 5,
    "interview_id": "a02e76d4-834a-4a8a-a896-b2e4976f84de",
    "status": "in_progress",
    "resume": {
      "filename": "resume.pdf",
      "content_type": "application/pdf",
      "size": 24576
    },
    "created_at": "2026-12-17T10:00:00Z",
    "started_at": "2026-12-17T10:01:00Z",
    "ends_at": "2026-12-17T10:06:00Z",
    "completed_at": null,
    "server_time": "2026-12-17T10:01:10Z"
  }
}
```

### 3. Verify the interview session

**`POST /api/v1/interviews/{interview_id}/verify`** returns `200 OK`. Send both session cookies. The request takes an empty body. `session_expires_at` is the deadline for session authentication. The countdown uses the interview's `ends_at`.

```json
{
  "success": true,
  "message": "Interview session is valid",
  "data": {
    "interview_id": "a02e76d4-834a-4a8a-a896-b2e4976f84de",
    "is_valid": true,
    "status": "pending",
    "session_expires_at": "2026-12-18T10:00:00Z"
  }
}
```

### 4. Start the interview

**`POST /api/v1/interviews/{interview_id}/start`** returns `200 OK`. Send both session cookies and an allowed `Origin` or `Referer`. The request takes an empty body. The backend marks an eligible pending interview as `in_progress` and stores `started_at` and `ends_at`. A second start returns `409 Conflict`.

```json
{
  "success": true,
  "message": "Interview started successfully",
  "data": {
    "interview_id": "a02e76d4-834a-4a8a-a896-b2e4976f84de",
    "status": "in_progress",
    "duration": 5,
    "started_at": "2026-12-17T10:01:00Z",
    "ends_at": "2026-12-17T10:06:00Z",
    "server_time": "2026-12-17T10:01:00.125Z"
  }
}
```

### Interview error responses

| Status | When it occurs | Example `detail` |
| --- | --- | --- |
| `400` | Setup receives a non-PDF or invalid PDF | `Invalid PDF file` |
| `401` | A protected route receives missing, invalid, expired, or mismatched cookies | `Missing, invalid, or expired interview session` |
| `403` | Setup or start receives an untrusted or missing origin | `Untrusted request origin` |
| `409` | The interview cannot start, for example because it already started or its session expires before the interview would end | `Only pending interviews can be started` |
| `413` | The résumé exceeds 5 MiB | `File size must not exceed 5 MB` |
| `422` | A form field or path parameter fails validation | Array of validation errors |
| `503` | A MongoDB operation fails | `Interview service is temporarily unavailable` |

```json
{
  "detail": "Missing, invalid, or expired interview session"
}
```

## Frontend countdown

Use the start response when the candidate begins. Fetch the details endpoint after a refresh and use its `server_time` and existing `ends_at` to restore the countdown. For an `in_progress` interview with an end time, read the parsed JSON body and use `performance.now()` to track elapsed time between updates.

```js
const { ends_at, server_time } = body.data;
const remainingAtSync = Math.max(0, Date.parse(ends_at) - Date.parse(server_time));
const syncedAt = performance.now();

function remainingMs() {
  return Math.max(0, remainingAtSync - (performance.now() - syncedAt));
}
```

To check the integration, open the browser's Network tab and enable **Preserve log**. Start a five-minute interview, wait about 10 seconds, and reload. Compare the start and details responses. The deadline should match, the details timestamp should be newer, and the countdown should resume around `4:50`.

## Service endpoints

### Welcome

**`GET /`** returns `200 OK`.

```json
{
  "success": true,
  "message": "Welcome to Interview IQ API"
}
```

### Health

**`GET /health`** returns `200 OK` and reports the status of the running API process. MongoDB is checked during app startup.

```json
{
  "success": true,
  "status": "healthy",
  "service": "interview-iq-backend",
  "version": "1.0.0"
}
```

## Admin portal and API

| Route | Response |
| --- | --- |
| `GET /admin/` | `200` with the dashboard HTML when signed in, or `303` to `/admin/login` |
| `GET /admin/login` | `200` with the login form, or `303` to `/admin/` when already signed in |
| `POST /admin/login` | Accepts form fields `username` and `password`. Returns `303` to `/admin/` and sets the `interview_iq_admin` cookie on success, or `401` with the login HTML for invalid credentials |
| `POST /admin/logout` | Returns `303` to `/admin/login` and clears the admin cookie |
| `GET /admin/api/interviews` | Returns `200` with the paginated JSON below, or `401` when sign-in is required |

Admin login and logout use same-origin requests. Routes that require admin configuration return `503` if credentials are missing. The admin cookie has an eight-hour lifetime.

### List interviews

**`GET /admin/api/interviews?search=candidate&status=in_progress&page=1`** requires an admin session. `search` is optional and looks for a case-insensitive match in the name, email, or interview ID. `status` accepts `pending`, `in_progress`, or `completed`. The default page is `1`, with up to `12` interviews per page. `counts` gives totals across all interviews, and `matched` reports the total after applying the filters.

```json
{
  "counts": {
    "total": 1,
    "pending": 0,
    "in_progress": 1,
    "completed": 0
  },
  "items": [
    {
      "name": "Example Candidate",
      "email": "candidate@example.com",
      "duration": 5,
      "interview_id": "a02e76d4-834a-4a8a-a896-b2e4976f84de",
      "status": "in_progress",
      "resume": {
        "filename": "resume.pdf",
        "content_type": "application/pdf",
        "size": 24576
      },
      "created_at": "2026-12-17T10:00:00Z",
      "started_at": "2026-12-17T10:01:00Z",
      "ends_at": "2026-12-17T10:06:00Z",
      "completed_at": null,
      "session_expires_at": "2026-12-18T10:00:00Z"
    }
  ],
  "matched": 1,
  "page": 1,
  "page_size": 12
}
```

## Folder structure

```text
interview-iq-backend/
├── .env.example                   # Environment variable template
├── .gitignore
├── README.md                      # Setup and deployment notes
├── requirements.txt               # Python dependencies
├── app/
│   ├── __init__.py
│   ├── main.py                    # FastAPI entry point, startup, and router registration
│   ├── admin_web/                 # Admin portal and login pages
│   │   ├── assets/
│   │   │   ├── admin.css
│   │   │   └── admin.js
│   │   ├── index.html
│   │   └── login.html
│   ├── api/                       # HTTP route handlers
│   │   ├── __init__.py
│   │   ├── admin.py
│   │   └── v1/
│   │       ├── __init__.py
│   │       └── interview.py
│   ├── core/
│   │   ├── __init__.py
│   │   └── config.py              # Environment settings
│   ├── database/
│   │   ├── __init__.py
│   │   └── connection.py          # MongoDB connection, collections, and indexes
│   ├── repositories/              # MongoDB reads and writes
│   │   ├── __init__.py
│   │   ├── admin_session_repository.py
│   │   └── interview_repository.py
│   ├── schemas/                   # Pydantic request and response models
│   │   ├── __init__.py
│   │   ├── admin.py
│   │   └── interview.py
│   ├── services/                  # Session, interview, and admin logic
│   │   ├── __init__.py
│   │   ├── admin_auth_service.py
│   │   ├── admin_service.py
│   │   └── interview_service.py
│   └── utils/
│       ├── __init__.py
│       ├── dates.py
│       └── file_validator.py
├── docs/
│   └── backend-api.md
└── tests/
    └── test_interview_sessions.py
```

## Run the tests

```bash
python -m unittest discover -s tests -v
```

The suite exercises the interview endpoints through FastAPI with mocked MongoDB operations. It covers cookie handling, origin checks, résumé validation, database error responses, and the server timestamp returned after starting an interview.


