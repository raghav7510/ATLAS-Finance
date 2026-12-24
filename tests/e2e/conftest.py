from __future__ import annotations

import os
import re
from pathlib import Path

import pytest


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--base-url",
        action="store",
        default=os.getenv("ATLAS_BASE_URL", "http://127.0.0.1:8501"),
        help="ATLAS Streamlit base URL to test.",
    )


@pytest.fixture
def atlas_base_url(request: pytest.FixtureRequest) -> str:
    return str(request.config.getoption("--base-url")).rstrip("/")


@pytest.fixture
def atlas_page(browser, request: pytest.FixtureRequest):
    """Create a traced browser context and retain diagnostics for the HTML report."""
    results_dir = Path("test-results")
    results_dir.mkdir(parents=True, exist_ok=True)
    video_dir = results_dir / "videos"
    video_dir.mkdir(parents=True, exist_ok=True)

    context = browser.new_context(
        viewport={"width": 1440, "height": 1000},
        device_scale_factor=1,
        ignore_https_errors=False,
        record_video_dir=str(video_dir),
    )
    context.tracing.start(screenshots=True, snapshots=True, sources=True)
    page = context.new_page()
    diagnostics: list[str] = []
    page.on("pageerror", lambda error: diagnostics.append(f"PAGE ERROR: {error}"))
    page.on(
        "console",
        lambda message: diagnostics.append(f"CONSOLE {message.type.upper()}: {message.text}")
        if message.type == "error"
        else None,
    )
    page.on(
        "requestfailed",
        lambda request: diagnostics.append(
            f"REQUEST FAILED: {request.method} {request.url} — {request.failure}"
        ),
    )
    page.on(
        "response",
        lambda response: diagnostics.append(f"HTTP {response.status}: {response.url}")
        if response.status >= 500
        else None,
    )
    page.set_default_timeout(20_000)
    page.set_default_navigation_timeout(120_000)
    request.node._atlas_diagnostics = diagnostics
    request.node._atlas_page = page

    yield page

    safe_name = re.sub(r"[^a-zA-Z0-9_.-]+", "-", request.node.name)
    try:
        context.tracing.stop(path=str(results_dir / f"{safe_name}-trace.zip"))
    finally:
        context.close()


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item: pytest.Item, call: pytest.CallInfo):
    """Attach screenshots and browser diagnostics to pytest-html."""
    outcome = yield
    report = outcome.get_result()
    setattr(item, f"rep_{report.when}", report)
    if report.when != "call":
        return

    extras = list(getattr(report, "extras", []))
    page = getattr(item, "_atlas_page", None)
    diagnostics = getattr(item, "_atlas_diagnostics", [])

    screenshots = getattr(item, "_atlas_workspace_screenshots", [])
    needs_html_extras = bool(screenshots or diagnostics or (report.failed and page is not None))
    pytest_html = None
    if needs_html_extras:
        import pytest_html as pytest_html_plugin
        pytest_html = pytest_html_plugin
    for screenshot in screenshots:
        if Path(screenshot).exists() and pytest_html is not None:
            extras.append(pytest_html.extras.image(screenshot))

    if report.failed and page is not None:
        screenshot = Path("test-results") / f"{item.name}-failure.png"
        screenshot.parent.mkdir(parents=True, exist_ok=True)
        try:
            page.screenshot(path=str(screenshot), full_page=True)
            if pytest_html is not None:\n                extras.append(pytest_html.extras.image(str(screenshot)))
        except Exception as exc:
            diagnostics.append(f"SCREENSHOT FAILED: {exc}")

    if diagnostics and pytest_html is not None:\n        extras.append(pytest_html.extras.text("\\n".join(diagnostics[-100:])))
    report.extras = extras
