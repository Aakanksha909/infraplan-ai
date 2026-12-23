"""Verify a plan independently of optimizer coefficients and solver status."""
from collections import Counter, defaultdict
from .models import ROLES
from .catalogue import options, shared_lines

def verify(req, plan, locked=None):
    r = req.requirements
    errors = []
    items = {x.id: x for x in options(req)[0]}
    shared = {x['id']: x for x in shared_lines(r)}
    counts = Counter()
    purchased = Counter()
    seen = set()
    total = ownership = 0
    qty_by_id = {}
    units = Counter()
    perf = reused = upgraded = 0
    for line in plan['lines']:
        id = line.get('id')
        qty = line.get('qty')
        if id in seen:
            errors.append(f'Duplicate line {id}')
        seen.add(id)
        if type(qty) is not int or qty <= 0:
            errors.append(f'Invalid quantity {id}')
            continue
        qty_by_id[id] = qty
        if id in shared:
            expected = shared[id]
            if qty != expected['qty']:
                errors.append(f'Shared quantity mismatch {id}')
        elif id in items:
            item = items[id]
            expected = item.row(qty)
            counts[item.role] += qty
            if qty > item.stock:
                errors.append(f'Stock exceeded {id}')
            if item.action == 'buy':
                purchased[item.supplier] += qty * item.unit
                units[item.supplier] += qty
            perf += qty * item.performance
            if item.action == 'reuse':
                reused += qty
            if item.action == 'upgrade':
                upgraded += qty
        else:
            errors.append(f'Unknown or ineligible item {id}')
            continue
        for k, v in expected.items():
            if line.get(k) != v:
                errors.append(f'{id}: {k} does not match catalogue or arithmetic')
        total += expected['amount']
        ownership += expected['ownership']
    for role in ROLES:
        if counts[role] != getattr(r, role):
            errors.append(f'{role}: headcount not met')
    if set(shared) - seen:
        errors.append('Missing shared infrastructure allowance')
    for id, n in (locked or {}).items():
        if qty_by_id.get(id, 0) < n:
            errors.append(f'Locked quantity not preserved: {id}')
    if total > r.budget * 100:
        errors.append('Budget exceeded')
    spend = sum(purchased.values())
    if any((n * 100 > r.vendor_cap * spend for n in purchased.values())):
        errors.append('Single-vendor laptop spend cap exceeded')
    if total != plan['cost'] or ownership != plan['tco']:
        errors.append('Plan totals do not match line totals')
    vendor_summary = {v: {'units': units[v], 'spend': purchased[v]} for v in purchased}
    if plan.get('vendors') != vendor_summary or plan.get('worst_supplier_units') != max(units.values(), default=0):
        errors.append('Supplier exposure summary mismatch')
    if plan.get('performance') != perf or plan.get('reused') != reused or plan.get('upgraded') != upgraded or (plan.get('budget') != r.budget * 100):
        errors.append('Plan summary mismatch')
    return {'passed': not errors, 'errors': errors, 'recomputed_cost': total, 'recomputed_tco': ownership}

def simulate(req, plan, scenario):
    """Hold allocations fixed. This is a disruption stress test, not a prediction."""
    changed = req.model_copy(update={'scenario': scenario})
    items = {x.id: x for x in options(changed)[0]}
    shortage = 0
    cost = 0
    missing = []
    for line in plan['lines']:
        if line['role'] == 'shared':
            cost += line['amount']
            continue
        item = items.get(line['id'])
        delivered = min(line['qty'], item.stock) if item else 0
        shortage += line['qty'] - delivered
        if delivered:
            cost += item.unit * delivered
        if delivered < line['qty']:
            missing.append({'id': line['id'], 'name': line['name'], 'shortage': line['qty'] - delivered})
    return {'shortage': shortage, 'available_units': req.requirements.headcount - shortage, 'partial_cost': cost, 'complete': shortage == 0, 'budget_exceeded': cost > req.requirements.budget * 100, 'affected': missing}
