# PreFlight – Automated Data Quality Gate

**Validate. Triage. Secure. Approve.**

PreFlight is a modular, rule-driven data quality gate built with Python and Streamlit. It sits between incoming weekly transaction files (`.csv` / `.xlsx`) and downstream analytics pipelines—automatically fixing safe formatting issues, escalating ambiguous or conflicting records to human reviewers, blocking unsafe datasets with non-bypassable Python guards, and recording an auditable session trace.

> **Core Principle:** *Automate what is safe. Escalate what is uncertain. Block what is dangerous.*

---

## Project Structure

```text
PreFlight/
├── app.py                          # Streamlit Community Cloud entrypoint
├── requirements.txt                # Production runtime dependencies (streamlit, pandas, openpyxl)
├── requirements-dev.txt            # Development/testing dependencies (pytest, pytest-cov)
├── pytest.ini                      # Pytest configuration and markers
├── .gitignore
├── .streamlit/
│   └── config.toml                 # Light theme and upload limits
├── config/
│   ├── __init__.py
│   └── settings.py                 # Centralized schema, thresholds, synonyms, security patterns
├── core/
│   ├── __init__.py
│   ├── audit_logger.py             # Session audit trail formatting and filtering
│   ├── cleaner.py                  # Safe reversible formatting corrections
│   ├── cost_estimator.py           # Rule ($0.00) vs simulated LLM API cost estimator
│   ├── data_loader.py              # Hardened CSV/XLSX ingestion (no Excel formula evaluation)
│   ├── date_normalizer.py          # Unambiguous & configurable date normalization
│   ├── decision_engine.py          # RULE vs MODEL vs HUMAN decision matrix
│   ├── execution_trace.py          # Dynamic chronological trace & six-layer summary
│   ├── export_manager.py           # Authorized CSV export & error report generation
│   ├── review_manager.py           # Human review approvals, exclusions, and edits
│   ├── schema.py                   # Target schema contract & primitive checks
│   ├── schema_mapper.py            # Synonym, heuristic fuzzy, and optional LLM mapping
│   └── validator.py                # Deterministic schema, range, and duplicate validation
├── guards/
│   ├── __init__.py
│   ├── corruption_guard.py         # Guard 1: >20% affected-row stop gate
│   ├── guard_manager.py            # Central guard aggregation & export authorization
│   ├── injection_guard.py          # Guard 3: Formula & prompt injection sanitizer
│   └── integrity_guard.py          # Guard 2: No fabricated keys/amounts or auto-winners
├── services/
│   ├── __init__.py
│   ├── llm_service.py              # Optional OpenAI-compatible header-only mapper
│   ├── pipeline_service.py         # End-to-end 6-layer pipeline orchestrator
│   └── sample_data_service.py      # Five deterministic demonstration datasets
├── ui/
│   ├── __init__.py
│   ├── components.py               # Session state helpers, banners, and six-layer cards
│   ├── sidebar.py                  # Kill Switch, optional API key, schema reference
│   ├── styles.py                   # Enterprise light-theme CSS
│   └── tabs/
│       ├── __init__.py
│       ├── clean_output.py         # Tab 3: Clean output, diff, and gated CSV downloads
│       ├── human_review.py         # Tab 2: Interactive review queue and decision log
│       ├── observe_cost.py         # Tab 4: Execution audit history and cost metrics
│       └── run_triage.py           # Tab 1: Upload/presets, triage KPIs, trace, guards
├── test_data/
│   ├── clean_sample.csv
│   ├── corrupted_sample.csv
│   ├── duplicate_sample.csv
│   ├── injection_sample.csv
│   └── missing_schema_sample.csv
└── tests/
    ├── conftest.py
    ├── unit/
    ├── integration/
    └── security/
```

---

## Quick Start

### 1. Run the Application Locally

```bash
pip install -r requirements.txt
streamlit run app.py
```

No API key, external database, or authentication service is required.

### 2. Optional LLM Header Mapping

- Supply an OpenAI-compatible API key in the sidebar, via `OPENAI_API_KEY` environment variable, or via Streamlit Secrets.
- Only column headers and target schema names are sent—transaction rows never leave Python.
- Missing keys or API failures automatically fall back to deterministic fuzzy matching + synonym dictionary.

---

## Running the Automated Test Suite

Install development dependencies:

```bash
pip install -r requirements-dev.txt
```

Run all tests:

```bash
pytest -v
```

Run unit tests:

```bash
pytest tests/unit -v
```

Run integration tests:

```bash
pytest tests/integration -v
```

Run security tests:

```bash
pytest tests/security -v
```

Run tests with coverage:

```bash
pytest --cov=core --cov=guards --cov=services --cov-report=term-missing
```

Generate an HTML coverage report:

```bash
pytest --cov=core --cov=guards --cov=services --cov-report=html
```

---

## Deploying to Streamlit Community Cloud

1. Push this directory to a GitHub repository (including `app.py`, `requirements.txt`, `.streamlit/config.toml`, `config/`, `core/`, `guards/`, `services/`, `ui/`, and `test_data/`).
2. In [Streamlit Community Cloud](https://share.streamlit.io/), create a new app pointing to `app.py` on your branch.
3. *(Optional)* Add `OPENAI_API_KEY = "sk-..."` in **App settings → Secrets**.
4. Deploy. `requirements.txt` contains only `streamlit`, `pandas`, and `openpyxl`.
