# Code walkthrough and interview practice

Start with the default 50-person case. Run the app and change the budget, delivery deadline and supplier availability. Inspect a source record and export the selected plan. Try an infeasible lock. Do not memorize the default sample numbers; explain how the model produces them.

## Reading order

1. `models.py`: roles, inputs, validation, sample policy requirements.
2. `catalogue.py`: source data, eligibility, Decimal and paise, inventory and shared allowances.
3. `optimizer.py`: integer variables, linear constraints, lexicographic objectives, solver adapter and baseline.
4. `verify.py`: recheck arithmetic and constraints independent of the solver formulation.
5. `retrieval.py` and `provider.py`: BM25, normalized dense vectors, RRF, versioned caching, optional structured extraction and bounded read-only tools.
6. `service.py`, `store.py`, `api.py`: orchestration, saved snapshots and HTTP routes.
7. `quotes.py`, `reports.py`, `static/`: safe template ingestion, exported estimate and UI.
8. `tests/` and `scripts/evaluate.py`: reproducible evidence and trade-offs.

## Skills to learn before adding to your CV

| Topic | Independent exercise |
|---|---|
| Integer optimization / CP-SAT | Allocate 6 laptops from 2 vendors with different prices and stock; add a concentration cap. Explain OPTIMAL vs FEASIBLE vs INFEASIBLE. |
| Constraints | Express role demand and supplier share as integer linear constraints; solve by hand for a small example. |
| Lexicographic optimization | First minimize cost; freeze its optimum; then minimize exposure. Compare with a weighted objective. |
| Replanning | Derive absolute allocation change using auxiliary variables. Test an unavailable locked offer. |
| FAISS | Build a small IndexFlatIP, normalize vectors, add documents, search, map indices to source IDs. Explain lexical fallback vs trained embeddings. |
| Structured outputs | Define a small JSON schema; validate missing/invalid values with Pydantic; explain refusal/failure handling. |
| Tool calling | Follow a mock tool request, validate the arguments and return only authorized evidence; reject an unknown tool. |
| Financial calculations | Compute quantity × unit price in Decimal/paise, including rounding; distinguish acquisition from modeled TCO. |
| Testing | Write a new tampered-plan test and a regression case that defeats the cheapest-item baseline. |

## Interview prompts

- Why does the LLM not calculate the BOQ or select quantities? Why is RAG not a hard shortlist?
- What makes the vendor-spend cap linear? What does the risk variable measure, and what does it not measure?
- Why might a balanced plan cost more initially but less over three years? Are the prices and GST real?
- How do you distinguish no budget-feasible plan from non-budget infeasibility? What if a solver times out?
- How do you preserve an existing allocation during replanning? Why is one replacement an L1 change of two?
- What exactly is cached? What invalidates a cache key? Why use FAISS at all for this small catalogue?
- Which tests passed locally? Which integrations are pending? What would you need before a commercial launch?

Only claim expertise after you can implement a small version, debug it and explain the trade-offs without relying on memorized answers. This is a portfolio build using AI assistance, not evidence of commercial or prior employer deployment.
