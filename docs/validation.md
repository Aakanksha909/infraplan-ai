# Validation record
## GitHub Codespaces and CI validation

| Check | Result |
|---|---|
| Automated tests | 82/82 passed |
| Native FAISS retrieval | Passed |
| OR-Tools CP-SAT | Passed |
| Native offline evaluation | 25/25 passed |
| Desktop and mobile browser tests | Passed |
| Excel export and arithmetic verification | Passed |
| GitHub Actions CI | Passed |
| Live OpenAI integration | Pending |
| Docker execution | Pending |

Application screenshots were captured from the running
FastAPI application. The exported Balanced plan was
independently checked for quantities, line amounts,
acquisition cost and three-year ownership cost.

All results relate to the synthetic portfolio dataset,
not real-world procurement savings.
## Executed in the build environment

| Check | Result |
|---|---|
| Python automated tests (SciPy/NumPy, core, API, provider mocks) | 80 passed |
| Native FAISS / CP-SAT tests | 2 skipped: dependencies unavailable |
| Offline regression evaluation | 25/25 passed |
| Fresh-process Uvicorn HTTP smoke | Passed |
| Python syntax / JavaScript syntax | Passed |
| Workbook import and export, recalculated line totals | Covered by tests |
| Browser test | Blocked by local Chromium administrator policy (localhost navigation denied) |
| Hosted CI | Not run in this environment |
| Live OpenAI | Not tested (mock tests only) |
| Docker | Not built or run |

Python 3.13, FastAPI 0.128.2, SciPy 1.17.0, NumPy 2.3.5, Pydantic 2.13.5, OpenPyXL 3.1.5 were used for the local checks. Native libraries could not be installed from the environment's package source. The full requirements and CI configuration target Python 3.12; install and run the native-path tests in Codespaces or another suitable runtime.

## Reproduce

Use the commands in README. `python -m scripts.evaluate --backend highs --vector numpy --output assets/evaluation.json` produces the stored evaluation. `python -m scripts.export_sample` generates the JSON and XLSX example from an actual engine run. The browser script captures `assets/dashboard.png` and `assets/mobile.png` only after the UI checks pass. Run it in Codespaces or CI to capture actual screenshots; none are fabricated here.

## Evaluation boundaries

The dataset is generated from fixed fictional records. The tests check constraints, quote validity, reference consistency, cost aggregation, supplier exposure, minimal changes and selected retrieval hits. They are regression checks, not a production benchmark, customer validation, procurement accuracy study or a measured cost saving. Some ties can produce distinct equally optimal allocations; compare the appropriate primary objective and validity rather than exact line equality. Report actual backend names and do not infer live LLM accuracy from mocked requests.
