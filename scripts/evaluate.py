"""Deterministic regression and baseline comparison over the fictional catalogue."""
import argparse
import json
import tempfile
from pathlib import Path
from infraplan.models import PlanRequest, Requirements, Scenario
from infraplan.optimizer import optimize, cheapest_baseline
from infraplan.verify import verify, simulate
from infraplan.catalogue import documents
from infraplan.provider import Provider
from infraplan.retrieval import Retriever
from infraplan.store import Store


def evaluate(backend='auto', vector='auto'):
    checks = []
    def check(name, passed, details=None):
        checks.append({'name': name, 'passed': bool(passed), 'details': details})

    req = PlanRequest()
    result = optimize(req, backend)
    plans = result['plans']
    for name in ('economy', 'balanced', 'performance', 'resilient'):
        p = plans.get(name)
        check(f'{name} is independently verified', p is not None and verify(req, p)['passed'])
    if len(plans) != 4:
        return {'checks': checks, 'passed': sum(x['passed'] for x in checks), 'total': len(checks)}
    check('Economy minimizes acquisition cost', plans['economy']['cost'] == min(p['cost'] for p in plans.values()))
    check('Balanced minimizes modelled ownership cost', plans['balanced']['tco'] == min(p['tco'] for p in plans.values()))
    check('Performance maximizes sample score', plans['performance']['performance'] == max(p['performance'] for p in plans.values()))
    check('Resilient lowers worst supplier exposure', plans['resilient']['worst_supplier_units'] < plans['economy']['worst_supplier_units'])
    baseline = cheapest_baseline(req)
    b = verify(req, baseline)
    check('Greedy baseline exposes vendor-cap violation', not b['passed'] and any('laptop spend cap' in x for x in b['errors']), b['errors'])
    low = optimize(PlanRequest(requirements=Requirements(budget=10000)), backend)
    check('Budget failure has exact modelled minimum', not low['plans'] and low['minimum_budget'] == plans['economy']['cost'], low['minimum_budget'])
    impossible = optimize(PlanRequest(requirements=Requirements(deadline=1, allow_reuse=False)), backend)
    check('Impossible deadline distinguished from budget failure', not impossible['plans'] and impossible['minimum_budget'] is None)
    check('Noncompliant and expired demo quotes excluded', {'HYD-DEV-LOW', 'HYD-DEV-OLD'} == {x['id'] for x in result['rejected']})
    for city in ('Visakhapatnam', 'Pune', 'Chennai', 'Bengaluru'):
        regional = PlanRequest(requirements=Requirements(city=city))
        out = optimize(regional, backend)
        check(f'{city} regional plan is valid', bool(out['plans']) and all(verify(regional, p)['passed'] for p in out['plans'].values()))
    economy = plans['economy']
    worst = max(economy['vendors'], key=lambda v:economy['vendors'][v]['units'])
    disrupted = Scenario(unavailable=worst)
    stress = {name: simulate(req, p, disrupted) for name,p in plans.items()}
    check('Supplier outage is counted correctly', stress['economy']['shortage'] == economy['vendors'][worst]['units'])
    old = {x['id']:x['qty'] for x in economy['lines'] if x['role'] != 'shared'}
    same = optimize(req, backend, old)
    check('Unchanged scenario preserves allocations', same['plans']['replan']['changes'] == 0)
    changed = PlanRequest(scenario=disrupted)
    replanned = optimize(changed, backend, old)
    check('Replan excludes disrupted supplier', bool(replanned['plans']) and worst not in replanned['plans']['replan']['vendors'] and verify(changed,replanned['plans']['replan'])['passed'])
    lock = next(x for x in economy['lines'] if x['supplier']==worst)
    blocked = optimize(changed, backend, old, {lock['id']:1})
    check('Unavailable locked line cannot be silently replaced', not blocked['plans'])
    with tempfile.TemporaryDirectory() as tmp:
        store = Store(Path(tmp)/'eval.sqlite')
        docs = documents(req)
        retriever = Retriever(docs, Provider(), store, vector)
        found = 0
        for role in ('developer','data','business','manager'):
            hits, diag = retriever.search(f'{role} internal workload policy mandatory specifications', role, k=3)
            yes = any(x['id']==f'POL-{role}' for x in hits)
            check(f'{role} expected policy in top 3', yes)
            found += int(yes)
        _, diag = retriever.search('developer internal workload policy mandatory specifications','developer',k=3)
        check('Repeat query reuses embedding cache', diag['cache_hits']>0)
    summary = {name:{k:p[k] for k in ('cost','tco','performance','worst_supplier_units','status','backend')} for name,p in plans.items()}
    return {'scope':'Synthetic regression checks, not market benchmarks. Values in integer paise.', 'checks':checks,'passed':sum(x['passed'] for x in checks),'total':len(checks), 'plans':summary, 'baseline':{'cost':baseline['cost'],'verification':b}, 'supplier_outage':{'supplier':worst,'shortage_by_plan':{k:v['shortage'] for k,v in stress.items()}},'policy_query_hit_at_3':found/4,'vector_backend':diag['backend'],'vector_mode':diag['mode']}

if __name__ == '__main__':
    p=argparse.ArgumentParser();p.add_argument('--backend',default='auto',choices=['auto','highs','cp-sat']);p.add_argument('--vector',default='auto',choices=['auto','numpy','faiss']);p.add_argument('--output');args=p.parse_args()
    result=evaluate(args.backend,args.vector)
    if args.output: Path(args.output).write_text(json.dumps(result,indent=2)+'\n')
    for check in result['checks']:
        if not check['passed']: print('FAIL:',check['name'])
    print(f"{result['passed']}/{result['total']} offline checks passed")
    raise SystemExit(0 if result['passed']==result['total'] else 1)
