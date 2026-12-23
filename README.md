# InfraPlan — IT procurement planning and optimization

![Tests](https://github.com/Aakanksha909/infraplan-ai/actions/workflows/tests.yml/badge.svg)

A procurement planning workspace for an Indian office IT setup. It converts workforce requirements and supplier quotations into compatible equipment allocations, compares cost, ownership and supplier exposure, and exports a source-backed estimate. It does not purchase equipment or issue purchase orders.

Independent AI-assisted portfolio project. The bundled suppliers, prices, tax assumptions, product scores and internal policies are fictional. No former employer or customer data is included.

## Application preview

![InfraPlan planning workspace](assets/dashboard.png)

[View mobile layout](assets/mobile.png)

## What it solves

A procurement team needs devices for developers, a data team, HR/finance and managers. The cheapest item is not necessarily compatible, available on time or acceptable under a supplier concentration policy. InfraPlan separates interpretation and retrieval from mathematical decisions and arithmetic. It also shows what happens to an existing plan when a supplier becomes unavailable.

## Architecture

![Architecture](assets/architecture.png)

- Pydantic validates requirements and imported CSV/XLSX quotations. An offline pattern extractor handles limited sample briefs; optional OpenAI structured outputs extract explicitly stated fields for human review.
- BM25 and dense-vector retrieval are combined through reciprocal-rank fusion. The FAISS `IndexFlatIP` path builds and populates an index from normalized vectors. NumPy is the local fallback. With no API key, vectors are deterministic lexical features, **not trained semantic embeddings**.
- A complete eligible catalogue is passed to an integer solver; a top-K retrieval shortlist cannot remove a potentially useful offer. Selected lines reference exact catalogue records.
- CP-SAT and SciPy HiGHS are two adapters for the same integer model. Costs are in integer paise. Independent Python checks verify solver output before it is exposed as a plan.
- A bounded, optional read-only LLM tool can fetch evidence for a selected plan. It cannot change the allocation, edit a catalogue or purchase anything. Its prose is advisory, not independently verified.

## Run locally or in GitHub Codespaces

Python 3.12 recommended (CI target). From the repository root:

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m uvicorn infraplan.api:app --host 0.0.0.0 --port 8000
```

On Windows PowerShell use `.venv\Scripts\Activate.ps1` instead of `source`. Open `http://localhost:8000` or the **private** forwarded port 8000 in Codespaces. API documentation is at `/docs`.

If native FAISS or OR-Tools is unavailable, install `requirements-core.txt` plus `pytest playwright` for the SciPy/NumPy paths. The application reports the actual backends in its UI and API responses. There is no required paid API key.

### Optional OpenAI mode

```bash
export INFRAPLAN_MODE=openai
export OPENAI_API_KEY='your-key-from-a-secret-store'
```

Restart the server. Never put keys in the repository. In this mode, text supplied for extraction and catalogue records used in retrieval/explanation may be sent to OpenAI. Use synthetic or authorized non-sensitive input only. Provider outages fall back to the offline paths; incomplete or invalid extracted requirements must be reviewed. Live integration is not yet verified for this release.

## Try the sample scenario

The default scenario has 50 employees in Hyderabad, a ₹45,00,000 acquisition budget, a 21-day delivery deadline, a 24-month minimum warranty and a 70% concentration cap on newly purchased laptop spend. Six inspected business devices and four upgradeable developer devices are available in the sample inventory.

1. Open the workspace and compare Economy (acquisition), Balanced (three-year modelled TCO), Performance (sample performance score), and Resilient (worst single-supplier device exposure).
2. Select a plan, inspect its source references and exclusions, and export the estimate as XLSX. Mark the run reviewed if desired. Exporting a draft is not approval to buy.
3. Select a supplier outage and run a stress test. The result holds quantities fixed; delivered-only cost does not include replacements for shortages. Replan to minimize the number of changed allocations. Optional locks enforce existing minimum quantities, not contractual prices.
4. Change the budget to ₹10,000. The engine reports an infeasible budget and a minimum feasible amount only if it proves the minimum under the remaining constraints. An impossible deadline is distinguished from a budget shortfall.
5. Import [sample quotes](assets/sample-quotes.csv) using the documented header format, or enter a natural-language brief. Review extracted/default fields before generating plans. Uploaded offers supplement, rather than replace, the fictional catalogue.

### Example results from the bundled synthetic case

These are measured from the SciPy/NumPy offline evaluation, not market prices or savings guarantees.

| Objective | Acquisition incl. sample GST | Three-year modelled ownership | Worst supplier exposure |
|---|---:|---:|---:|
| Economy | ₹31,88,950 | ₹41,92,150 | 31 devices |
| Balanced | ₹31,91,900 | ₹41,89,700 | 32 devices |
| Performance | ₹40,94,010 | ₹48,96,210 | 39 devices |
| Resilient | ₹33,28,780 | ₹42,92,080 | 14 devices |

The greedy eligible-item baseline costs ₹31,44,700 but violates the global single-vendor spend cap. The resilient plan trades ₹1,39,830 more acquisition cost for a lower worst-supplier exposure than the economy plan. Exposure is a deterministic stress metric, not a predicted probability of supplier failure. Solver ties may change individual allocations between backends.

[Evaluation data](assets/evaluation.json) · [Example API response](assets/example-response.json) · [Sample estimate](assets/sample-estimate.xlsx)

## Testing

```bash
python -m pytest -q
python -m scripts.evaluate
python -m scripts.http_smoke
python -m playwright install --with-deps chromium
python -m scripts.browser_smoke --screenshots assets
```

For the native-path check: `python -m scripts.evaluate --backend cp-sat --vector faiss`. The CI workflow explicitly requires both dependencies and exercises browser interactions. The browser script creates real screenshots when it succeeds; no fabricated screenshot is bundled.

**Validation results:** 82 automated tests passed, including
native FAISS and OR-Tools CP-SAT tests. All 25 offline
evaluation checks passed using the native backends.
FastAPI HTTP testing, browser testing, desktop and mobile
layouts, Excel export and GitHub Actions CI were validated.

Live OpenAI integration and Docker execution remain pending.

See [validation record](docs/validation.md).

## Repository layout

```text
infraplan/       API, models, retrieval, solver, verification, local store, UI
  data/          reproducible fictional regional catalogue
  static/        responsive planning workspace
scripts/         catalogue generator, evaluations, HTTP and browser tests
assets/          architecture, sample import, measured results and report
tests/          core, API, provider mock and native-path tests
docs/           decisions, validation and learning walkthrough
```

## Boundaries

This is a local single-user planning demonstration, not enterprise procurement software. There is no authentication, tenant isolation, supplier API, real-time pricing, PDF OCR, payment or automated purchase workflow. Use only a private local/Codespaces port and synthetic data. GST and running costs are illustrative assumptions; TCO is an undiscounted three-year model, not a finance forecast. Shared equipment is a fixed planning allowance, not complete network design. Supplier aliases, real asset inspection, inventory sharing across offices and a production security review are outside scope.

[Engineering decisions](docs/engineering-decisions.md) · [Experience and skills mapping](docs/experience-mapping.md) · [Learning and interview guide](docs/learning-guide.md)
