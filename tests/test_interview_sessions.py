import asyncio
import hashlib
import json
import os
from datetime import UTC, datetime, timedelta
from email.message import Message
from email.utils import parsedate_to_datetime
from http.cookies import SimpleCookie
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from pymongo.errors import PyMongoError

ORIGIN = "http://localhost:3000"
INTERVIEWS = "/api/v1/interviews"

with patch.dict(os.environ, {
    "MONGODB_URL": "mongodb://localhost:27017",
    "CORS_ALLOWED_ORIGINS": ORIGIN,
    "INTERVIEW_COOKIE_SECURE": "false",
    "INTERVIEW_COOKIE_DOMAIN": "",
    "SESSION_EXPIRY_HOURS": "24",
}):
    from app.api.v1 import interview as interview_api
    from app.main import app
    from app.services import interview_service


async def request(method, path, *, headers=None, body=b"", scheme="http"):
    # Exercise the HTTP stack without starting the MongoDB lifespan or a server.
    received = asyncio.Queue()
    received.put_nowait({"type": "http.request", "body": body, "more_body": False})
    messages = []

    async def send(message):
        messages.append(message)

    await app({
        "type": "http",
        "asgi": {"version": "3.0", "spec_version": "2.4"},
        "http_version": "1.1",
        "method": method,
        "scheme": scheme,
        "path": path,
        "query_string": b"",
        "server": ("localhost", 8000),
        "headers": [(key.lower().encode(), value.encode()) for key, value in (headers or {}).items()],
    }, received.get, send)

    start = messages[0]
    response_headers = Message()
    for key, value in start["headers"]:
        response_headers[key.decode()] = value.decode()
    response_body = b"".join(message.get("body", b"") for message in messages[1:])
    data = json.loads(response_body) if response_headers.get_content_type() == "application/json" else None
    return start["status"], response_headers, data


def setup_request(*, origin=ORIGIN, scheme="http", content_type="application/pdf", resume=b"%PDF-1.7"):
    boundary = "interview-test"
    fields = {"name": "Test Candidate", "email": "candidate@example.com", "duration": "5"}
    parts = [
        f'Content-Disposition: form-data; name="{key}"\r\n\r\n{value}'.encode()
        for key, value in fields.items()
    ]
    parts.append(
        f'Content-Disposition: form-data; name="resume"; filename="resume.pdf"\r\n'
        f'Content-Type: {content_type}\r\n\r\n'.encode() + resume
    )
    separator = f"--{boundary}\r\n".encode()
    body = separator + (b"\r\n" + separator).join(parts) + f"\r\n--{boundary}--\r\n".encode()
    headers = {"Content-Type": f"multipart/form-data; boundary={boundary}"}
    if origin is not None:
        headers["Origin"] = origin
    return request("POST", f"{INTERVIEWS}/setup", headers=headers, body=body, scheme=scheme)


def parse_cookies(headers):
    cookies = SimpleCookie()
    for value in headers.get_all("Set-Cookie", []):
        cookies.load(value)
    return cookies


class InterviewSessionTests(IsolatedAsyncioTestCase):
    def setUp(self):
        self.create = AsyncMock()
        self.find = AsyncMock()
        self.start = AsyncMock()
        mocks = patch.multiple(
            interview_service,
            create_interview=self.create,
            find_interview=self.find,
            start_pending_interview=self.start,
        )
        mocks.start()
        self.addCleanup(mocks.stop)

    async def create_session(self):
        status, headers, data = await setup_request()
        self.assertEqual(status, 201)
        cookies = parse_cookies(headers)
        cookie_header = "; ".join(f"{name}={cookie.value}" for name, cookie in cookies.items())
        record = self.create.await_args.args[0]
        self.find.side_effect = lambda interview_id: record if str(interview_id) == record["interview_id"] else None
        return f"{INTERVIEWS}/{data['data']['interview_id']}", cookie_header, record

    async def test_setup_sets_cookies_and_persists_only_the_hash(self):
        status, headers, body = await setup_request()
        self.assertEqual(status, 201)
        self.assertEqual(headers["Cache-Control"], "no-store")
        self.assertEqual(headers["Access-Control-Allow-Origin"], ORIGIN)
        self.assertEqual(headers["Access-Control-Allow-Credentials"], "true")
        self.assertEqual(len(headers.get_all("Set-Cookie")), 2)
        cookies = parse_cookies(headers)
        self.assertEqual(set(cookies), {"interview_session", "interview_id"})
        session = body["data"]
        token = cookies["interview_session"].value
        self.assertTrue(token)
        self.assertEqual(cookies["interview_id"].value, session["interview_id"])
        self.assertNotIn("session_token", session)
        self.assertNotIn(token, json.dumps(body))
        record = self.create.await_args.args[0]
        self.assertNotIn("session_token", record)
        self.assertEqual(record["session_token_hash"], hashlib.sha256(token.encode()).hexdigest())

        expiry = datetime.fromisoformat(session["session_expires_at"])
        self.assertEqual(record["session_expires_at"], expiry)
        for cookie in cookies.values():
            self.assertTrue(cookie["httponly"])
            self.assertFalse(cookie["secure"])
            self.assertEqual(cookie["samesite"], "lax")
            self.assertEqual(cookie["path"], "/")
            self.assertEqual(cookie["domain"], "")
            self.assertEqual(parsedate_to_datetime(cookie["expires"]), expiry.replace(microsecond=0))

    async def test_secure_cookies_on_https_and_behind_tls_termination(self):
        status, headers, _ = await setup_request(scheme="https")
        self.assertEqual(status, 201)
        self.assertTrue(all(cookie["secure"] for cookie in parse_cookies(headers).values()))

        with patch.multiple(interview_api, INTERVIEW_COOKIE_SECURE=True, INTERVIEW_COOKIE_DOMAIN="example.com"):
            status, headers, _ = await setup_request()
        self.assertEqual(status, 201)
        cookies = parse_cookies(headers)
        self.assertEqual(len(cookies), 2)
        for cookie in cookies.values():
            self.assertTrue(cookie["secure"])
            self.assertEqual(cookie["domain"], "example.com")

    async def test_cookie_pair_allows_all_protected_routes(self):
        path, cookie, record = await self.create_session()
        headers = {"Cookie": cookie}
        status, response_headers, body = await request("GET", path, headers=headers)
        self.assertEqual(status, 200)
        self.assertEqual(body["data"]["status"], "pending")
        self.assertIsNone(body["data"]["ends_at"])
        self.assertEqual(datetime.fromisoformat(body["data"]["server_time"]).utcoffset(), timedelta(0))
        self.assertEqual(response_headers["Cache-Control"], "no-store")

        status, _, body = await request("POST", f"{path}/verify", headers=headers)
        self.assertEqual(status, 200)
        self.assertTrue(body["data"]["is_valid"])

        def start(interview_id, *, session_token_hash, started_at, ends_at):
            self.assertEqual(str(interview_id), record["interview_id"])
            self.assertEqual(session_token_hash, record["session_token_hash"])
            record.update(status="in_progress", started_at=started_at, ends_at=ends_at)
            return record

        self.start.side_effect = start
        headers["Referer"] = f"{ORIGIN}/interview"
        status, _, body = await request("POST", f"{path}/start", headers=headers)
        self.assertEqual(status, 200)
        self.assertEqual(body["data"]["status"], "in_progress")
        started = body["data"]

        before_details = datetime.now(UTC)
        status, _, body = await request("GET", path, headers=headers)
        self.assertEqual(status, 200)
        details = body["data"]
        self.assertEqual(details["status"], "in_progress")
        self.assertEqual(details["ends_at"], started["ends_at"])
        server_time = datetime.fromisoformat(details["server_time"])
        self.assertEqual(server_time.utcoffset(), timedelta(0))
        self.assertLessEqual(before_details, server_time)
        self.assertLessEqual(server_time, datetime.now(UTC))

        status, _, _ = await request("POST", f"{path}/start", headers=headers)
        self.assertEqual(status, 409)
        self.start.assert_awaited_once()

    async def test_missing_manipulated_mismatched_and_expired_credentials(self):
        path, cookie, record = await self.create_session()
        parsed = SimpleCookie(cookie)
        token = parsed["interview_session"].value
        other_id = str(uuid4())
        for case, headers in (
            ("both missing", {}),
            ("only bearer", {"Authorization": f"Bearer {token}"}),
            ("id missing", {"Cookie": f"interview_session={token}"}),
            ("token missing", {"Cookie": f"interview_id={record['interview_id']}"}),
            ("wrong token", {"Cookie": cookie.replace(token, "modified")}),
            ("invalid id", {"Cookie": cookie.replace(record["interview_id"], "invalid")}),
            ("mismatched id", {"Cookie": cookie.replace(record["interview_id"], other_id)}),
        ):
            with self.subTest(case=case):
                status, _, _ = await request("GET", path, headers=headers)
                self.assertEqual(status, 401)

        other_record = {**record, "interview_id": other_id, "session_token_hash": "0" * 64}
        self.find.side_effect = None
        self.find.return_value = other_record
        forged = cookie.replace(record["interview_id"], other_id)
        status, _, _ = await request("GET", f"{INTERVIEWS}/{other_id}", headers={"Cookie": forged})
        self.assertEqual(status, 401)

        record["session_expires_at"] = datetime.now(UTC) - timedelta(seconds=1)
        self.find.return_value = record
        for method, suffix in (("GET", ""), ("POST", "/verify"), ("POST", "/start")):
            with self.subTest(endpoint=suffix):
                status, _, _ = await request(method, path + suffix, headers={"Cookie": cookie})
                self.assertEqual(status, 401)
        self.start.assert_not_awaited()

    async def test_csrf_rejects_untrusted_and_missing_origins(self):
        path, cookie, _ = await self.create_session()
        for origin in (None, "null", "http://untrusted.localhost:3000", f"{ORIGIN}.example.com"):
            with self.subTest(origin=origin):
                status, headers, _ = await setup_request(origin=origin)
                self.assertEqual(status, 403)
                self.assertIsNone(headers.get("Set-Cookie"))

                headers = {"Cookie": cookie}
                if origin is not None:
                    headers.update(Origin=origin, Referer=f"{ORIGIN}/interview")
                status, _, _ = await request("POST", f"{path}/start", headers=headers)
                self.assertEqual(status, 403)

        self.create.assert_awaited_once()
        self.start.assert_not_awaited()

    async def test_credentialed_cors_preflight_uses_the_allowlist(self):
        headers = {"Origin": ORIGIN, "Access-Control-Request-Method": "POST"}
        status, response_headers, _ = await request("OPTIONS", f"{INTERVIEWS}/setup", headers=headers)
        self.assertEqual(status, 200)
        self.assertEqual(response_headers["Access-Control-Allow-Origin"], ORIGIN)
        self.assertEqual(response_headers["Access-Control-Allow-Credentials"], "true")

        headers["Origin"] = "https://untrusted.example"
        status, response_headers, _ = await request("OPTIONS", f"{INTERVIEWS}/setup", headers=headers)
        self.assertEqual(status, 400)
        self.assertIsNone(response_headers["Access-Control-Allow-Origin"])

    async def test_resume_validation_does_not_set_cookies(self):
        for expected, fields in (
            (400, {"content_type": "text/plain"}),
            (400, {"resume": b"invalid PDF"}),
            (413, {"resume": b"%PDF-" + bytes(5 * 1024 * 1024)}),
        ):
            with self.subTest(status=expected):
                status, headers, _ = await setup_request(**fields)
                self.assertEqual(status, expected)
                self.assertIsNone(headers.get("Set-Cookie"))
        self.create.assert_not_awaited()

    async def test_database_failures_use_a_generic_503(self):
        path, cookie, _ = await self.create_session()
        self.create.side_effect = PyMongoError("test database failure")
        self.find.side_effect = PyMongoError("test database failure")

        status, headers, body = await setup_request()
        self.assertEqual(status, 503)
        self.assertIsNone(headers.get("Set-Cookie"))
        self.assertEqual(body["detail"], "Interview service is temporarily unavailable")

        status, _, body = await request("GET", path, headers={"Cookie": cookie})
        self.assertEqual(status, 503)
        self.assertEqual(body["detail"], "Interview service is temporarily unavailable")
