import json
import os
import shutil
import socket
import subprocess
import threading
import time
from collections import Counter
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

import httpx
import pytest
import uvicorn

from disasterops.hosting.api import create_hosted_app
from disasterops.simulator.browser_runs import BrowserRunRequest, execute_browser_run
from disasterops.simulator.scenarios import BUNDLED_SCENARIOS, load_scenario

playwright = pytest.importorskip("playwright.sync_api")
FRONTEND = Path(__file__).resolve().parents[1] / "frontend"
PREFIX = "/api/v1/sim"
TOKEN = "test-internal-credential-" + "a" * 33
COOKIE = "__Secure-neon-auth.session_token"
ACCOUNTS = {
    name: {
        "id": f"test_{name}",
        "name": name,
        "email": f"{name}@example.test",
        "emailVerified": name not in {"unverified", "pending"},
        "createdAt": "2026-01-01T00:00:00.000Z",
        "updatedAt": "2026-01-01T00:00:00.000Z",
    }
    for name in ("first", "second", "unverified", "pending")
}


@pytest.fixture
def local_services(database):
    events = Counter()
    passwords = {name: "test-password-123" for name in ACCOUNTS}
    sessions = {}

    class AuthStub(BaseHTTPRequestHandler):
        def log_message(self, *_args):
            pass

        def respond(self, payload, status=200, cookie=None):
            body = json.dumps(payload).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            if cookie:
                self.send_header("Set-Cookie", cookie)
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            path = urlsplit(self.path).path
            events[path] += 1
            cookie = SimpleCookie(self.headers.get("Cookie", ""))
            token = cookie[COOKIE].value if COOKIE in cookie else ""
            account = sessions.get(token)
            if path == "/get-session" and account:
                self.respond(
                    {
                        "user": ACCOUNTS[account],
                        "session": {
                            "id": "test_session",
                            "userId": ACCOUNTS[account]["id"],
                            "expiresAt": "2099-01-01T00:00:00.000Z",
                        },
                    }
                )
            else:
                self.respond(None)

        def do_POST(self):
            path = urlsplit(self.path).path
            events[path] += 1
            fields = json.loads(
                self.rfile.read(int(self.headers.get("Content-Length", 0))) or "{}"
            )
            if path == "/sign-in/email":
                name = fields.get("email", "").split("@")[0]
                if name not in passwords or fields.get("password") != passwords[name]:
                    self.respond({"message": "Invalid credentials"}, 401)
                    return
                if name == "pending":
                    self.respond(
                        {"code": "EMAIL_NOT_VERIFIED", "message": "Email not verified"},
                        403,
                    )
                    return
                token = uuid4().hex
                sessions[token] = name
                self.respond(
                    {"user": ACCOUNTS[name], "token": token},
                    cookie=f"{COOKIE}={token}; Path=/; HttpOnly; Secure; SameSite=Lax",
                )
            elif path == "/sign-out":
                cookie = SimpleCookie(self.headers.get("Cookie", ""))
                if COOKIE in cookie:
                    sessions.pop(cookie[COOKIE].value, None)
                self.respond(
                    {"success": True},
                    cookie=f"{COOKIE}=; Path=/; Max-Age=0; HttpOnly; Secure; SameSite=Lax",
                )
            elif path == "/reset-password" and fields.get("token") == "fixture-reset":
                passwords["first"] = fields["newPassword"]
                self.respond({"status": True})
            elif path in {
                "/sign-up/email",
                "/request-password-reset",
                "/send-verification-email",
            }:
                self.respond({"status": True})
            else:
                self.respond({"message": "Unknown fixture route"}, 404)

    provider = ThreadingHTTPServer(("127.0.0.1", 0), AuthStub)
    provider_thread = threading.Thread(target=provider.serve_forever, daemon=True)
    provider_thread.start()
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
        server = uvicorn.Server(
            uvicorn.Config(
                create_hosted_app(database, TOKEN), log_level="warning", ws="none"
            )
        )
        api_thread = threading.Thread(
            target=server.run, kwargs={"sockets": [listener]}, daemon=True
        )
        api_thread.start()
        try:
            yield (
                {
                    "NEON_AUTH_BASE_URL": f"http://127.0.0.1:{provider.server_port}",
                    "NEON_AUTH_COOKIE_SECRET": "test-cookie-fixture-secret-" + "a" * 32,
                    "SIM_API_INTERNAL_URL": f"http://127.0.0.1:{port}",
                    "SIM_INTERNAL_TOKEN": TOKEN,
                },
                events,
            )
        finally:
            server.should_exit = True
            api_thread.join(timeout=5)
            provider.shutdown()
            provider.server_close()
            provider_thread.join(timeout=5)


@pytest.fixture
def hosted_workbench(tmp_path, local_services):
    manifest = FRONTEND / ".next/server/app-paths-manifest.json"
    if not manifest.is_file() or f"{PREFIX}/[...segments]/route" not in json.loads(
        manifest.read_text(encoding="utf-8")
    ):
        pytest.skip(
            "Build the hosted workbench with npm --prefix frontend run build:hosted"
        )
    node = shutil.which("node")
    assert node, "The hosted workbench requires Node.js"
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    origin = f"http://127.0.0.1:{port}"
    log_path = tmp_path / "next.log"
    with log_path.open("w", encoding="utf-8") as log:
        process = subprocess.Popen(
            [
                node,
                "node_modules/next/dist/bin/next",
                "start",
                "-H",
                "127.0.0.1",
                "-p",
                str(port),
            ],
            cwd=FRONTEND,
            env=os.environ
            | {
                "SIM_HOSTED": "1",
                "NEXT_TELEMETRY_DISABLED": "1",
            }
            | local_services[0],
            stdout=log,
            stderr=subprocess.STDOUT,
        )
        try:
            deadline = time.monotonic() + 15
            with httpx.Client(timeout=1, trust_env=False) as client:
                while process.poll() is None and time.monotonic() < deadline:
                    try:
                        if client.get(origin).status_code == 200:
                            break
                    except httpx.RequestError:
                        pass
                    time.sleep(0.1)
                else:
                    pytest.fail(log_path.read_text(encoding="utf-8"))
            yield origin
        finally:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)


def sign_in(page, origin, account, password="test-password-123"):
    page.goto(f"{origin}/auth/sign-in")
    page.get_by_label("Email").fill(ACCOUNTS[account]["email"])
    page.get_by_label("Password", exact=True).fill(password)
    page.get_by_role("button", name="Sign in").click()


def browser_get(page, path, headers=None):
    return page.evaluate(
        """async ([path, headers]) => {
            const response = await fetch(path, {headers});
            return { status: response.status, text: await response.text() };
        }""",
        [path, headers or {}],
    )


def test_hosted_results_recover_from_temporary_storage_failures(hosted_workbench):
    scenario = load_scenario(BUNDLED_SCENARIOS["flood-v1"])
    bundle = execute_browser_run(
        BrowserRunRequest(scenario=scenario, strategies=["nearest-reachable"])
    )
    key = str(uuid4())
    history = {
        "key": key,
        "title": "Saved Flood comparison",
        "created": "2026-01-01T00:00:00+00:00",
        "seed": scenario.seed,
        "status": "completed",
    }
    counts = Counter()

    def respond(route):
        path = urlsplit(route.request.url).path
        counts[(route.request.method, path)] += 1
        attempt = counts[("GET", path)]
        if path == f"{PREFIX}/scenarios":
            route.fulfill(json=[])
        elif path == f"{PREFIX}/comparisons" and attempt > 1:
            route.fulfill(json=[history])
        elif path == f"{PREFIX}/comparisons/{key}" and attempt > 3:
            route.fulfill(json=history | {"bundle": bundle})
        else:
            route.fulfill(
                status=503, json={"detail": "Hosted storage is temporarily unavailable"}
            )

    with playwright.sync_playwright() as driver, driver.chromium.launch() as browser:
        page = browser.new_page()
        page.route(f"{hosted_workbench}{PREFIX}/**", respond)
        sign_in(page, hosted_workbench, "first")
        page.wait_for_url("**/workbench")
        page.get_by_role("link", name="Results", exact=True).click()
        playwright.expect(
            page.get_by_text("Hosted simulator", exact=True)
        ).to_be_visible()
        playwright.expect(
            page.get_by_role("heading", name="Could not load saved comparison")
        ).to_be_visible(timeout=15_000)
        playwright.expect(
            page.get_by_role("button", name="Saved Flood comparison", exact=False)
        ).to_contain_text("Complete")
        assert counts[("GET", f"{PREFIX}/versions")] == 3
        assert counts[("GET", f"{PREFIX}/comparisons")] == 2
        assert counts[("GET", f"{PREFIX}/comparisons/{key}")] == 3
        page.get_by_role("button", name="Retry loading").click()
        playwright.expect(
            page.get_by_role("region", name="Strategy comparison table")
        ).to_be_visible()
        assert counts[("GET", f"{PREFIX}/comparisons/{key}")] == 4
        assert {method for method, _ in counts} == {"GET"}


def test_hosted_sign_in_offers_resend_when_email_is_unverified(
    hosted_workbench, local_services
):
    origin = hosted_workbench
    _, auth_events = local_services
    with playwright.sync_playwright() as driver, driver.chromium.launch() as browser:
        page = browser.new_page()
        with page.expect_response("**/api/auth/sign-in/email") as rejected:
            sign_in(page, origin, "pending")
        assert rejected.value.status == 403
        assert rejected.value.json()["code"] == "EMAIL_NOT_VERIFIED"
        alert = page.locator("form").get_by_role("alert")
        playwright.expect(alert).to_contain_text("Verify your email")
        resend = alert.get_by_role("link", name="Resend verification link")
        playwright.expect(resend).to_be_visible()
        assert browser_get(page, f"{PREFIX}/versions")["status"] == 401

        page.get_by_label("Password", exact=True).fill("incorrect-password")
        page.get_by_role("button", name="Sign in").click()
        playwright.expect(alert).to_contain_text("Check your email and password")
        playwright.expect(resend).to_have_count(0)

        sign_in(page, origin, "pending")
        resend.click()
        page.wait_for_url("**/auth/verify-email")
        page.get_by_label("Email").fill(ACCOUNTS["pending"]["email"])
        page.get_by_role("button", name="Resend verification").click()
        playwright.expect(page.get_by_role("status")).to_contain_text("new link")
        assert auth_events["/send-verification-email"] == 1


def test_hosted_account_flow_saves_runs_exports_and_isolates_users(
    hosted_workbench, local_services
):
    origin = hosted_workbench
    _, auth_events = local_services
    with playwright.sync_playwright() as driver, driver.chromium.launch() as browser:
        first = browser.new_page(accept_downloads=True)
        first.goto(origin)
        playwright.expect(
            first.get_by_role("heading", name="Compare disaster response strategies")
        ).to_be_visible()
        first.goto(f"{origin}/workbench")
        first.wait_for_url("**/auth/sign-in")
        assert (
            browser_get(
                first, f"{PREFIX}/versions", {"X-Simulator-Owner": "test_first"}
            )["status"]
            == 401
        )
        sign_in(first, origin, "unverified")
        playwright.expect(
            first.get_by_role("alert").filter(has_text="Verify your email")
        ).to_be_visible()
        assert browser_get(first, f"{PREFIX}/versions")["status"] == 401
        first.goto(f"{origin}/auth/sign-up")
        first.get_by_label("Name", exact=True).fill("New researcher")
        first.get_by_label("Email").fill("new@example.test")
        first.get_by_label("Password", exact=True).fill("test-password-456")
        first.get_by_label("Confirm password").fill("test-password-456")
        first.get_by_role("button", name="Create an account").click()
        playwright.expect(first.get_by_role("status")).to_contain_text(
            "verification link"
        )
        assert auth_events["/sign-up/email"] == 1
        first.goto(f"{origin}/auth/forgot-password")
        first.get_by_label("Email").fill(ACCOUNTS["first"]["email"])
        first.get_by_role("button", name="Forgot password").click()
        playwright.expect(first.get_by_role("status")).to_contain_text("reset link")
        assert auth_events["/request-password-reset"] == 1
        first.goto(f"{origin}/auth/reset-password?token=fixture-reset")
        first.get_by_label("Password", exact=True).fill("test-password-reset")
        first.get_by_label("Confirm password").fill("test-password-reset")
        first.get_by_role("button", name="Set a new password").click()
        first.wait_for_url("**/auth/sign-in?reset=complete")
        assert auth_events["/reset-password"] == 1
        sign_in(first, origin, "first", "test-password-reset")
        first.wait_for_url("**/workbench")
        first.get_by_text("Quick start guide", exact=True).click()
        playwright.expect(
            first.get_by_text("Keep the defaults", exact=False)
        ).to_be_visible()
        first.get_by_role("button", name="Clone and edit").click()
        first.get_by_label("Variant name").fill("Private Flood comparison")
        with first.expect_response(
            lambda response: (
                response.url.endswith(f"{PREFIX}/scenarios")
                and response.request.method == "POST"
            )
        ) as saved:
            first.get_by_role("button", name="Validate and save version").click()
        assert saved.value.status == 200
        key = saved.value.json()["key"]
        playwright.expect(
            first.get_by_text("New scenario version saved.")
        ).to_be_visible()
        first.get_by_role("link", name="Open run").click()
        with first.expect_response(
            lambda response: (
                response.url.endswith(f"{PREFIX}/runs")
                and response.request.method == "POST"
            )
        ) as run:
            first.get_by_role("button", name="Compare strategies").click()
        assert run.value.status == 200
        comparison = run.value.json()["comparison_id"]
        first.get_by_role("button", name="View results").click()
        playwright.expect(
            first.get_by_role("region", name="Strategy comparison table")
        ).to_be_visible()
        with first.expect_download() as download:
            first.get_by_role("link", name="Download comparison PDF").click()
        assert download.value.suggested_filename == f"comparison-{comparison}.pdf"
        assert Path(download.value.path()).read_bytes().startswith(b"%PDF-")
        path = f"{PREFIX}/comparisons/{comparison}"
        for fmt in ("json", "csv"):
            assert browser_get(first, f"{path}/exports/{fmt}")["status"] == 200
        first.reload()
        playwright.expect(
            first.get_by_role("region", name="Strategy comparison table")
        ).to_be_visible()
        second = browser.new_page()
        second.set_viewport_size({"width": 320, "height": 900})
        sign_in(second, origin, "second")
        second.wait_for_url("**/workbench")
        playwright.expect(second.get_by_role("button", name="Sign out")).to_be_visible()
        assert second.evaluate(
            "document.documentElement.scrollWidth <= window.innerWidth"
        )
        for collection in ("versions", "comparisons"):
            empty = browser_get(second, f"{PREFIX}/{collection}")
            assert empty["status"] == 200 and json.loads(empty["text"]) == []
        assert browser_get(second, f"{PREFIX}/versions/{key}")["status"] == 404
        for fmt in ("pdf", "csv", "json"):
            assert (
                browser_get(
                    second, f"{path}/exports/{fmt}", {"X-Simulator-Owner": "test_first"}
                )["status"]
                == 404
            )
        first.get_by_role("button", name="Sign out").click()
        first.wait_for_url(origin + "/")
        assert browser_get(first, path)["status"] == 401
