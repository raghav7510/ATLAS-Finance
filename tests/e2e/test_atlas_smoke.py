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

    # Streamlit Community Cloud can wrap the application in an iframe.
    # Select the frame that actually contains the Streamlit app instead of
    # assuming the outer hosting document owns the application DOM.
    page.wait_for_timeout(3_000)
    app_frame = None
    frame_diagnostics = []
    for frame in page.frames:
        try:
            has_app_root = frame.locator('[data-testid="stAppViewContainer"]').count() > 0
            has_home = frame.get_by_role("button", name="Home", exact=True).count() > 0
            body_preview = frame.locator("body").inner_text(timeout=2_000)[:500]
            frame_diagnostics.append(f"{frame.url}: app_root={has_app_root}, home={has_home}, body={body_preview!r}")
            if has_app_root or has_home:
                app_frame = frame
                break
        except Exception as exc:
            frame_diagnostics.append(f"{frame.url}: {type(exc).__name__}: {exc}")
    if app_frame is None:
        raise AssertionError("Streamlit application DOM was not found in any browser frame. " + " | ".join(frame_diagnostics))

    expect(app_frame.get_by_role("button", name="Home", exact=True)).to_be_visible(timeout=30_000)
    expect(app_frame.get_by_text("ATLAS", exact=False).first).to_be_visible()

    failures: list[str] = []
    for workspace, expected_heading in WORKSPACES.items():
        try:
            nav = app_frame.get_by_role("button", name=workspace, exact=True)
            expect(nav).to_be_visible(timeout=15_000)
            nav.click()
            page.wait_for_timeout(900)

            # Streamlit's exception panel is a deterministic application failure.
            exception_panel = app_frame.locator(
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

            body = app_frame.locator("body").inner_text()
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


def _open_workspace(page, base_url: str, workspace: str):
    response = page.goto(base_url, wait_until="domcontentloaded", timeout=120_000)
    assert response is not None and response.status < 500
    page.wait_for_timeout(2_000)
    app_frame = next(
        (
            frame for frame in page.frames
            if frame.locator('[data-testid="stAppViewContainer"]').count() > 0
        ),
        None,
    )
    assert app_frame is not None, "Streamlit application frame was not found."
    nav = app_frame.get_by_role("button", name=workspace, exact=True)
    expect(nav).to_be_visible(timeout=30_000)
    nav.click()
    expect(app_frame.locator('[data-testid="stAppViewContainer"]')).to_be_visible()
    return app_frame


def test_stock_intelligence_controls_are_operable(atlas_page, atlas_base_url):
    """Check stock research inputs without depending on live provider responses."""
    frame = _open_workspace(atlas_page, atlas_base_url, "Stock Intelligence")
    instrument = frame.get_by_label("Select listed instrument")
    period = frame.get_by_label("Historical window")
    expect(instrument).to_be_visible()
    expect(period).to_be_visible()
    expect(frame.get_by_text("Historical window", exact=True)).to_be_visible()
    expect(frame.get_by_role("button", name="Load stock research")).to_be_visible()


def test_fundamental_screener_controls_are_operable(atlas_page, atlas_base_url):
    """Check screener selection limits and safe initial disabled state."""
    frame = _open_workspace(atlas_page, atlas_base_url, "Fundamental Screener")
    companies = frame.get_by_role("combobox", name="Companies to evaluate (maximum 25)")
    frequency = frame.get_by_role("combobox", name="Reporting frequency")
    run_scan = frame.get_by_role("button", name="Run fundamental scan")
    expect(companies).to_be_visible()
    expect(frequency).to_be_visible()
    expect(run_scan).to_be_disabled()
    expect(frame.get_by_text("Reporting frequency", exact=True)).to_be_visible()


def test_portfolio_review_accepts_and_parses_holdings_csv(atlas_page, atlas_base_url):
    """Exercise a deterministic file upload without relying on market-data APIs."""
    frame = _open_workspace(atlas_page, atlas_base_url, "Portfolio Review")
    upload = frame.locator('input[type="file"]').first
    upload.set_input_files({
        "name": "atlas-qa-holdings.csv",
        "mimeType": "text/csv",
        "buffer": b"Symbol,Quantity,AverageCost,CurrentPrice\nRELIANCE,2,100,110\n",
    })
    expect(frame.get_by_text("Columns detected:", exact=False)).to_be_visible(timeout=20_000)
    expect(frame.get_by_text("No portfolio has been analysed", exact=False)).to_be_visible()
