"""One integer model, two solver adapters. The LLM is never part of arithmetic."""
from dataclasses import dataclass, field
from collections import defaultdict, Counter
import os, time
import numpy as np
from .catalogue import options, shared_lines
from .models import ROLES

@dataclass
class Model:
    upper: list[int] = field(default_factory=list)
    rows: list[tuple[dict[int, int], int | None, int | None]] = field(default_factory=list)

    def var(self, upper):
        self.upper.append(int(upper))
        return len(self.upper) - 1

    def constraint(self, coefficients, low=None, high=None):
        self.rows.append(({i: int(v) for i, v in coefficients.items() if v}, low, high))

def solve(model, objectives, backend='auto', seconds=8):
    """Lexicographic objectives. Do not claim optimality after a time limit."""
    if backend == 'auto':
        try:
            import ortools.sat.python.cp_model
            backend = 'cp-sat'
        except ImportError:
            backend = 'highs'
    if backend not in ('cp-sat', 'highs'):
        raise ValueError('Unknown solver backend')
    # Freeze each proven objective before optimizing the next priority.
    working = Model(model.upper.copy(), model.rows.copy())
    start = time.perf_counter()
    last = None
    statuses = []
    for obj in objectives:
        if not obj:
            continue
        remaining = seconds - (time.perf_counter() - start)
        if remaining <= 0:
            return {'status': 'FEASIBLE' if last is not None else 'UNKNOWN', 'values': last, 'backend': backend, 'stages': statuses}
        if backend == 'cp-sat':
            from ortools.sat.python import cp_model
            m = cp_model.CpModel()
            xs = [m.new_int_var(0, u, f'x{i}') for i, u in enumerate(working.upper)]
            for coeff, lo, hi in working.rows:
                expr = sum((v * xs[i] for i, v in coeff.items()))
                if lo is not None:
                    m.add(expr >= lo)
                if hi is not None:
                    m.add(expr <= hi)
            m.minimize(sum((v * xs[i] for i, v in obj.items())))
            solver = cp_model.CpSolver()
            solver.parameters.max_time_in_seconds = remaining
            solver.parameters.num_search_workers = 1
            solver.parameters.random_seed = 42
            st = solver.solve(m)
            status = solver.status_name(st)
            values = [solver.value(x) for x in xs] if status in ('OPTIMAL', 'FEASIBLE') else None
        else:
            from scipy.optimize import Bounds, LinearConstraint, milp
            c = np.zeros(len(working.upper))
            A = np.zeros((len(working.rows), len(c)))
            lo = []
            hi = []
            for i, v in obj.items():
                c[i] = v
            for j, (coeff, l, h) in enumerate(working.rows):
                for i, v in coeff.items():
                    A[j, i] = v
                lo.append(-np.inf if l is None else l)
                hi.append(np.inf if h is None else h)
            result = milp(c, integrality=np.ones(len(c)), bounds=Bounds(np.zeros(len(c)), working.upper), constraints=LinearConstraint(A, lo, hi), options={'time_limit': remaining, 'mip_rel_gap': 0.0})
            status = {0: 'OPTIMAL', 1: 'FEASIBLE' if result.x is not None else 'UNKNOWN', 2: 'INFEASIBLE', 3: 'UNKNOWN', 4: 'UNKNOWN'}.get(result.status, 'UNKNOWN')
            values = np.rint(result.x).astype(int).tolist() if result.x is not None and status in ('OPTIMAL', 'FEASIBLE') else None
        # Check integer feasibility exactly; do not trust floating-point tolerances.
        if values is not None:
            if any((v < 0 or v > u for v, u in zip(values, working.upper))) or any((l is not None and sum((values[i] * v for i, v in coeff.items())) < l or (h is not None and sum((values[i] * v for i, v in coeff.items())) > h) for coeff, l, h in working.rows)):
                return {'status': 'UNKNOWN', 'values': None, 'backend': backend, 'stages': statuses + ['NUMERICAL_CHECK_FAILED']}
        statuses.append(status)
        if values is None:
            return {'status': 'FEASIBLE' if last is not None else status, 'values': last, 'backend': backend, 'stages': statuses}
        last = values
        if status != 'OPTIMAL':
            return {'status': 'FEASIBLE', 'values': last, 'backend': backend, 'stages': statuses}
        optimum = sum((last[i] * v for i, v in obj.items()))
        working.constraint(obj, optimum, optimum)
    return {'status': 'OPTIMAL', 'values': last, 'backend': backend, 'stages': statuses}

def build_model(req, items, shared, budget=True, previous=None, locked=None):
    r = req.requirements
    m = Model()
    locked = locked or {}
    previous = previous or {}
    for item in items:
        m.var(min(item.stock, getattr(r, item.role)))
    cost = {i: x.unit for i, x in enumerate(items)}
    tco = {i: x.tco for i, x in enumerate(items)}
    performance = {i: -x.performance for i, x in enumerate(items)}
    for role in ROLES:
        n = getattr(r, role)
        m.constraint({i: 1 for i, x in enumerate(items) if x.role == role}, n, n)
    if budget:
        m.constraint(cost, high=r.budget * 100 - sum((x['amount'] for x in shared)))
    buy = [i for i, x in enumerate(items) if x.action == 'buy']
    suppliers = sorted({items[i].supplier for i in buy})
    risk = m.var(r.headcount)
    # The concentration cap applies only to newly purchased laptop spend.
    for supplier in suppliers:
        m.constraint({i: items[i].unit * ((100 if items[i].supplier == supplier else 0) - r.vendor_cap) for i in buy}, high=0)
        m.constraint({**{i: 1 for i in buy if items[i].supplier == supplier}, risk: -1}, high=0)
    lookup = {x.id: i for i, x in enumerate(items)}
    # A missing locked item is an infeasible constraint, never silently dropped.
    for k, q in locked.items():
        m.constraint({lookup[k]: 1} if k in lookup else {}, low=q)
    changes = {}
    # L1 distance counts removed and added units. Removed IDs add a constant.
    if previous:
        for i, x in enumerate(items):
            old = previous.get(x.id, 0)
            d = m.var(max(r.headcount, old))
            changes[d] = 1
            m.constraint({d: 1, i: -1}, low=-old)
            m.constraint({d: 1, i: 1}, low=old)
    return (m, {'cost': cost, 'tco': tco, 'performance': performance, 'risk': {risk: 1}, 'changes': changes})

def summarize(lines, req, previous=None):
    vendors = defaultdict(lambda: {'units': 0, 'spend': 0})
    for line in lines:
        if line['action'] == 'buy':
            v = vendors[line['supplier']]
            v['units'] += line['qty']
            v['spend'] += line['amount']
    quantities = {x['id']: x['qty'] for x in lines if x['role'] != 'shared'}
    return {'lines': lines, 'cost': sum((x['amount'] for x in lines)), 'tco': sum((x['ownership'] for x in lines)), 'budget': req.requirements.budget * 100, 'performance': sum((x['qty'] * x['performance'] for x in lines)), 'worst_supplier_units': max((x['units'] for x in vendors.values()), default=0), 'vendors': dict(vendors), 'reused': sum((x['qty'] for x in lines if x['action'] == 'reuse')), 'upgraded': sum((x['qty'] for x in lines if x['action'] == 'upgrade')), 'changes': sum((abs(quantities.get(k, 0) - previous.get(k, 0)) for k in quantities.keys() | previous.keys())) if previous is not None else None}

def optimize(req, backend='auto', previous=None, locked=None):
    items, rejected = options(req)
    shared = shared_lines(req.requirements)
    model, obj = build_model(req, items, shared, previous=previous, locked=locked)
    names = {'economy': ['cost', 'tco', 'risk'], 'balanced': ['tco', 'cost', 'risk'], 'performance': ['performance', 'cost', 'risk'], 'resilient': ['risk', 'cost', 'tco']}
    if previous is not None:
        names = {'replan': ['changes', 'cost', 'risk']}
    results = {}
    solver_status = {}
    start = time.perf_counter()
    for label, order in names.items():
        answer = solve(model, [obj[k] for k in order], backend)
        solver_status[label] = {k: v for k, v in answer.items() if k != 'values'}
        if answer['values'] is None:
            if answer['status'] == 'INFEASIBLE':
                break
            continue
        lines = [x.row(answer['values'][i]) for i, x in enumerate(items) if answer['values'][i] > 0] + shared
        results[label] = {**summarize(lines, req, previous), 'status': answer['status'], 'backend': answer['backend']}
    minimum = None
    failure = None
    if not results and any((x['status'] == 'INFEASIBLE' for x in solver_status.values())):
        free, fobj = build_model(req, items, shared, budget=False, previous=previous, locked=locked)
        relaxed = solve(free, [fobj['cost'], fobj['risk']], backend)
        if relaxed['status'] == 'OPTIMAL':
            minimum = sum((x.unit * relaxed['values'][i] for i, x in enumerate(items))) + sum((x['amount'] for x in shared))
            failure = 'Budget insufficient for the modelled requirements' if minimum > req.requirements.budget * 100 else 'No verified budget-constrained solution'
        elif relaxed['status'] == 'INFEASIBLE':
            failure = 'Non-budget constraints are infeasible (stock, deadline, policy or locked items)'
        else:
            failure = 'Minimum feasible budget could not be established'
    elif not results:
        failure = 'Solver did not establish a solution'
    return {'plans': results, 'solver_status': solver_status, 'minimum_budget': minimum, 'failure': failure, 'rejected': rejected, 'elapsed_ms': round((time.perf_counter() - start) * 1000, 1)}

def cheapest_baseline(req):
    """Greedy role-by-role, eligible products only; ignores global vendor cap and budget."""
    items, _ = options(req)
    lines = []
    for role in ROLES:
        remaining = getattr(req.requirements, role)
        for item in sorted((x for x in items if x.role == role), key=lambda x: (x.unit, x.id)):
            n = min(remaining, item.stock)
            if n:
                lines.append(item.row(n))
                remaining -= n
            if not remaining:
                break
    return summarize(lines + shared_lines(req.requirements), req)
