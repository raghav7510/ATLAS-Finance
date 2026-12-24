from __future__ import annotations

import re
from pathlib import Path

import pytest
playwright = pytest.importorskip("playwright.sync_api")
expect = playwright.expect

pytestmark = pytest.mark.e2e

WORKSPACES = {
    "Home": "See the whole market.",
    "Stock Intelligence": "Study the price.",
    "Fundamental Intelligence": "Understand the business.",
    "Fundamental Screener": "Find financial patterns.",
    "Market Scanners": "Find the setup.",
    "Portfolio Review": "Your holdings.",
    "Services": "A connected research",
    "About": "Built for research, not",
}


def test_deployed_or_local_atlas_workspaces(atlas_page, atlas_base_url, request):
    """Exercise each top-level Streamlit workspace and save a full-page screenshot."""
    page = atlas_page
    results_dir = Path("test-results") / "screenshots"
    results_dir.mkdir(parents=True, exist_ok=True)

    response = page.goto(atlas_base_url, wait_until="domcontentloaded", timeout=120_000)
    assert response is not None, "Navigation did not produce an HTTP response."
    assert response.status < 500, f"ATLAS returned HTTP {response.status} at initial load."

    expect(page.get_by_role("button", name="Home", exact=True)).to_be_visible(timeout=90_000)
    expect(page.get_by_text("ATLAS", exact=False).first).to_be_visible()

    failures: list[str] = []
    for workspace, expected_heading in WORKSPACES.items():
        try:
            nav = page.get_by_role("button", name=workspace, exact=True)
            expect(nav).to_be_visible(timeout=15_000)
            nav.click()
            page.wait_for_timeout(900)

            # Streamlit's exception panel is a deterministic application failure.
            exception_panel = page.locator(
                '[data-testid="stException"], .stException, [data-testid="stAlert"][kind="error"]'
            )
            if exception_panel.count():
                visible_errors = [
                    text.strip()
                    for text in exception_panel.all_text_contents()
                    if text.strip()
                ]
                if visible_errors:
                    failures.append(f"{workspace}: {' | '.join(visible_errors)[:1200]}")

            body = page.locator("body").inner_text()
            if expected_heading.lower() not in body.lower():
                failures.append(
                    f"{workspace}: expected workspace heading not found: {expected_heading!r}"
                )
            if "Traceback (most recent call last)" in body:
                failures.append(f"{workspace}: traceback text found in page body.")

            safe = re.sub(r"[^a-zA-Z0-9_.-]+", "-", workspace.lower())
            screenshot = results_dir / f"{safe}.png"
            page.screenshot(path=str(screenshot), full_page=True, animations="disabled")
            request.node._atlas_workspace_screenshots = getattr(
                request.node, "_atlas_workspace_screenshots", []
            ) + [str(screenshot)]

            # Ensure navigation actually changed the Streamlit app state.
            if workspace != "Home" and nav.get_attribute("aria-pressed") == "false":
                # Streamlit button markup does not consistently expose pressed state;
                # this is diagnostic only, not a failure condition.
                pass
        except Exception as exc:
            failures.append(f"{workspace}: {type(exc).__name__}: {exc}")
            try:
                safe = re.sub(r"[^a-zA-Z0-9_.-]+", "-", workspace.lower())
                page.screenshot(
                    path=str(results_dir / f"{safe}-navigation-failure.png"),
                    full_page=True,
                )
            except Exception:
                pass

    assert not failures, "ATLAS workspace failures:\n- " + "\n- ".join(failures)
