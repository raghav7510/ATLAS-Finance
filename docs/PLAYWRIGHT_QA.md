# ATLAS Finance — Playwright QA

This suite runs the same browser smoke tests against both a locally started Streamlit app and the public Streamlit Community Cloud deployment.

## Install locally

```powershell
python -m pip install -r requirements.txt -r requirements-qa.txt
python -m playwright install chromium
```

## Run against the local application

Terminal 1:

```powershell
streamlit run app.py
```

Terminal 2:

```powershell
pytest tests/e2e -m e2e --base-url http://127.0.0.1:8501 --html=test-results/local-report.html --self-contained-html
```

## Run against the deployed application

```powershell
pytest tests/e2e -m e2e --base-url https://atlas-finance-ltxkqwt2fxm2ekusfrbwd9.streamlit.app/ --html=test-results/deployed-report.html --self-contained-html
```

## Evidence

- Full-page PNG screenshots are written to `test-results/screenshots/`.
- Failure screenshots are captured automatically.
- Browser traces (`*-trace.zip`) preserve DOM snapshots, screenshots and action history.
- Browser console errors, page exceptions, failed requests and HTTP 5xx responses are collected as diagnostics.
- pytest-html produces a self-contained HTML report.
- JUnit XML is generated in CI for machine-readable results.
- GitHub Actions uploads the complete `test-results/` directory even when tests fail.

## CI behaviour

The `ATLAS Playwright QA` workflow runs on pushes and pull requests targeting `main`, manually through Actions, and on a weekday schedule. It starts a local Streamlit server and runs the full functional suite against the checked-out commit. The public deployment is tested on main-branch pushes, scheduled runs and manual runs, not on feature-branch pushes or pull requests: a feature branch is not deployed to Community Cloud until it is merged, so comparing a pre-merge branch against the currently deployed main revision would produce a misleading failure.

The deployment URL is public and is not an authentication credential. Do not add passwords, private tokens or broker credentials to this workflow.

## Scope and interpretation

The initial suite checks page availability, top-level navigation, visible Streamlit exception panels and traceback text. It captures one screenshot per workspace and browser diagnostics.

A passing browser smoke test does **not** prove that market prices, financial statements, corporate actions, portfolio calculations, security controls or database persistence are correct. Those require separate deterministic data, integration, accounting and security tests. A third-party provider warning or unavailable quote is not automatically treated as a browser failure. Extend this suite with controlled fixtures before asserting the correctness of data-dependent workflows.

## AEQ failure hand-off

The workflow now writes `aeq-summary.json` and `aeq-summary.md` from the JUnit reports. When a workflow run fails, it opens or updates a single `[AEQ] Automated QA failure` GitHub issue with links to the run and uploaded evidence. This is automated failure capture and triage hand-off, not AI root-cause analysis or code repair. Production deployment and pull-request merging remain manual approval gates.
