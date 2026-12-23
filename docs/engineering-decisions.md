# Engineering decisions

## Separate reasoning from arithmetic

A language model is useful for interpreting a brief, not establishing product eligibility or financial totals. Every line is derived from validated catalogue fields. Unit cost = base price × (1 + scenario price change) × (1 + sample GST), rounded once to paise with Decimal. Total = unit × integer quantity. The 3-year TCO adds the stored annual operating-cost estimate three times. Internal reuse and upgrade are separate fictional inspected asset pools. Their assumed costs and performance are sample inputs, not measurements.

## Integer model

For each eligible offer or internal inventory action, x[i] is a non-negative integer allocation. Its upper bound is the smaller of stock and role demand. A role's allocations must sum to headcount. Total laptop/asset spend plus fixed shared allowances must fit the budget. The supplier cap is on externally purchased laptop spend, not internal inventory or shared allowances. For supplier s, 100 × spend[s] <= cap × total purchased laptop spend. Warranty, specifications, quote expiry and delivery are pre-filtered. The model does not enforce cross-device interface compatibility or complete network engineering.

A risk variable z is at least the number of purchased devices allocated to each supplier. Minimize z to reduce maximum single-supplier exposure. This is not stochastic risk modelling. Economy minimizes acquisition; Balanced minimizes undiscounted 3-year TCO; Performance maximizes the synthetic score; Resilient minimizes z. Secondary and tertiary objectives are solved lexicographically by fixing each proven optimum. Feasible is not optimal. Native CP-SAT uses integer coefficients; SciPy's integer solver results are checked exactly before use. A time limit can yield FEASIBLE/UNKNOWN rather than a guaranteed optimum. The fallback does not use an LLM.

## Replanning

Given previous allocations p[i], introduce d[i] >= x[i] - p[i] and d[i] >= p[i] - x[i]. Minimize the sum of d, then cost, then worst supplier exposure. Removing unavailable IDs adds a constant to the objective and is included in the displayed L1 distance. Moving one device to a different SKU changes two allocation units. Optional locks mean x[i] >= locked[i]; if a locked allocation is unavailable, report infeasibility. Locks do not preserve prices or model legal commitments.

## RAG and caching

Retrieval uses role and regional filtering, BM25 and dense similarity with reciprocal-rank fusion. FAISS IndexFlatIP is populated with normalized vectors and searched; NumPy provides exact dot-product fallback. Offline hashed lexical features are not a substitute for trained semantic embeddings. The optional provider uses OpenAI embeddings. Cache keys include model, canonical catalogue content version and text. The optimization candidate pool is not narrowed by the ranker. Exact source IDs for selected line items and policy references are returned separately from ranked evidence. The four synthetic policy queries in the regression suite are not a general retrieval benchmark.

## Verification and audit

A separate verifier reconstructs line attributes and totals from the eligible catalogue, checks role quantities, stock, budget, supplier cap, locks and summary metrics. It shares catalogue parsing and policy rules with the planner, but not the solver constraints or objective coefficients. It is not a proof of optimum or comprehensive security audit. Ineligible offers have explicit reasons; feasible alternatives not selected are labelled as such, not given invented counterfactual explanations.

SQLite stores the request, full resolved catalogue and policy snapshot, result, source references, timestamp in Asia/Kolkata, parent run ID and SHA-256 content hash. The hash detects accidental snapshot changes, not adversarial tampering by a database administrator. Review stamps a run locally. Old runs can be displayed exactly as saved. Stress testing refuses a snapshot if the active catalogue differs; replan uses the current catalogue and previous quantities. There is no immutable enterprise audit log or access control.

## Safety and scope

All input is untrusted. Quote files are restricted to a template, 1 MB, 100 rows and capped expanded workbook size; formula cells and external workbook links are rejected. Duplicate and reserved IDs are rejected at planning time. Export escapes formula-like strings; the UI uses text nodes rather than raw HTML. Provider tools can read only selected evidence with at most two calls and no write access. Provider prose is advisory. These checks are useful but not a production security review. Only use fictional or explicitly authorized non-sensitive data on a private port.

## References

- FAISS index reference: https://github.com/facebookresearch/faiss/wiki/Faiss-indexes
- OR-Tools CP-SAT: https://developers.google.com/optimization/cp/cp_solver
- OpenAI structured outputs: https://developers.openai.com/api/docs/guides/structured-outputs
- SciPy MILP: https://docs.scipy.org/doc/scipy/reference/generated/scipy.optimize.milp.html
