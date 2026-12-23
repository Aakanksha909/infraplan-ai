import copy, io, json, csv
from pathlib import Path
from datetime import date
import pytest
from pydantic import ValidationError
from openpyxl import load_workbook, Workbook
from infraplan.models import Requirements, PlanRequest, Scenario, Offer
from infraplan.catalogue import money, catalogue, options, documents, shared_lines
from infraplan.optimizer import optimize, cheapest_baseline
from infraplan.verify import verify, simulate
from infraplan.retrieval import Retriever, hashed, bm25
from infraplan.provider import Provider, offline_extract, extract_requirements
from infraplan.store import Store
from infraplan.service import create_run
from infraplan.quotes import inspect_quotes
from infraplan.reports import make_report

@pytest.fixture(scope='module')
def req():
    return PlanRequest()

@pytest.fixture(scope='module')
def output(req):
    return optimize(req, 'highs')

@pytest.fixture
def store(tmp_path):
    return Store(tmp_path / 'test.sqlite')

def test_money_paise():
    assert money(100, 18) == 11800

def test_money_rounding():
    assert money(123, 18, 7) == 15530

@pytest.mark.parametrize('patch', [{'developer': -1}, {'budget': -1}, {'deadline': 0}, {'vendor_cap': 101}, {'city': 'London'}, {'developer': 0, 'data': 0, 'business': 0, 'manager': 0}, {'developer': 100, 'data': 100}])
def test_invalid_requirements(patch):
    with pytest.raises(ValidationError):
        Requirements(**patch)

def test_catalogue_scope(req):
    assert {x.city for x in catalogue(req)} == {'Hyderabad'}

def test_quote_rejection(req):
    _, r = options(req)
    assert {x['id'] for x in r} == {'HYD-DEV-LOW', 'HYD-DEV-OLD'}

def test_inventory_scope(req):
    assert any((x.action == 'reuse' for x in options(req)[0]))
    assert all((x.action == 'buy' for x in options(PlanRequest(requirements=Requirements(city='Pune')))[0]))

def test_warranty_excludes_inventory():
    assert all((x.action == 'buy' for x in options(PlanRequest(requirements=Requirements(min_warranty=36)))[0]))

def test_expiry_all():
    assert not [x for x in options(PlanRequest(requirements=Requirements(as_of=date(2027, 2, 1))))[0] if x.action == 'buy']

def test_shared_network(req):
    assert shared_lines(req.requirements)[1]['qty'] == 4

@pytest.mark.parametrize('label', ['economy', 'balanced', 'performance', 'resilient'])
def test_plan_verified(req, output, label):
    p = output['plans'][label]
    assert p['status'] == 'OPTIMAL'
    assert verify(req, p)['passed']
    assert p['cost'] <= req.requirements.budget * 100

def test_objective_order(output):
    plans = output['plans']
    assert plans['economy']['cost'] == min((p['cost'] for p in plans.values()))
    assert plans['balanced']['tco'] == min((p['tco'] for p in plans.values()))
    assert plans['performance']['performance'] == max((p['performance'] for p in plans.values()))
    assert plans['resilient']['worst_supplier_units'] == min((p['worst_supplier_units'] for p in plans.values()))

def test_baseline_violation(req):
    assert 'Single-vendor laptop spend cap exceeded' in verify(req, cheapest_baseline(req))['errors']

def test_exact_minimum_budget(output):
    r = PlanRequest(requirements=Requirements(budget=10000))
    z = optimize(r, 'highs')
    assert not z['plans']
    assert z['minimum_budget'] == output['plans']['economy']['cost']

def test_nonbudget_infeasibility():
    r = PlanRequest(requirements=Requirements(deadline=1, allow_reuse=False))
    z = optimize(r, 'highs')
    assert not z['plans']
    assert z['minimum_budget'] is None
    assert 'Non-budget' in z['failure']

def test_zero_budget():
    z = optimize(PlanRequest(requirements=Requirements(budget=0)), 'highs')
    assert z['minimum_budget'] > 0

def test_no_devices_in_one_role():
    r = PlanRequest(requirements=Requirements(developer=0, data=0, business=3, manager=0, vendor_cap=100))
    z = optimize(r, 'highs')
    assert verify(r, z['plans']['economy'])['passed']

@pytest.mark.parametrize('field,value', [('amount', 1), ('unit', 1), ('source', 'invented'), ('qty', 999), ('role', 'unknown'), ('ownership', 0), ('stock', 1000)])
def test_verify_tampering(req, output, field, value):
    p = copy.deepcopy(output['plans']['economy'])
    p['lines'][0][field] = value
    assert not verify(req, p)['passed']

def test_verify_missing_shared(req, output):
    p = copy.deepcopy(output['plans']['economy'])
    p['lines'].pop()
    assert not verify(req, p)['passed']

def test_verify_duplicate(req, output):
    p = copy.deepcopy(output['plans']['economy'])
    p['lines'].append(p['lines'][0])
    assert not verify(req, p)['passed']

def test_verify_total(req, output):
    p = copy.deepcopy(output['plans']['economy'])
    p['cost'] = 0
    assert not verify(req, p)['passed']

def test_supplier_outage(req, output):
    p = output['plans']['resilient']
    vendor = max(p['vendors'], key=lambda x: p['vendors'][x]['units'])
    s = simulate(req, p, Scenario(unavailable=vendor))
    assert s['shortage'] == p['vendors'][vendor]['units']
    assert s['available_units'] + s['shortage'] == 50

def test_price_shock(req, output):
    p = output['plans']['balanced']
    s = simulate(req, p, Scenario(price_increase=20))
    assert s['complete']
    assert s['partial_cost'] > p['cost']

def test_replan_zero_change(req, output):
    p = output['plans']['balanced']
    old = {x['id']: x['qty'] for x in p['lines'] if x['role'] != 'shared'}
    z = optimize(req, 'highs', old)
    assert z['plans']['replan']['changes'] == 0

def test_replan_lock(req, output):
    p = output['plans']['balanced']
    old = {x['id']: x['qty'] for x in p['lines'] if x['role'] != 'shared'}
    item = next((x for x in p['lines'] if x['action'] == 'buy'))
    r = PlanRequest(scenario=Scenario(unavailable=item['supplier']))
    z = optimize(r, 'highs', old, {item['id']: 1})
    assert not z['plans']
    assert 'Non-budget' in z['failure']

def test_replan_outage(req, output):
    p = output['plans']['balanced']
    old = {x['id']: x['qty'] for x in p['lines'] if x['role'] != 'shared'}
    vendor = next(iter(p['vendors']))
    r = PlanRequest(scenario=Scenario(unavailable=vendor))
    z = optimize(r, 'highs', old)
    assert z['plans']['replan']['changes'] > 0
    assert verify(r, z['plans']['replan'])['passed']
    assert vendor not in z['plans']['replan']['vendors']

def test_cache(req, store):
    docs = documents(req)
    a = Retriever(docs, Provider(), store, 'numpy')
    x, d = a.search('developer RAM policy', role='developer')
    assert d['cache_hits'] == 0
    b = Retriever(docs, Provider(), store, 'numpy')
    y, d = b.search('developer RAM policy', role='developer')
    assert x == y
    assert d['cache_hits'] > 0

def test_retrieval_metadata(req, store):
    hits, d = Retriever(documents(req), Provider(), store, 'numpy').search('data GPU policy', role='data')
    assert len(hits) == 4
    assert all((h['role'] == 'data' for h in hits))
    assert any((h['id'] == 'POL-data' for h in hits))

def test_hash_stable():
    assert hashed('Pune laptop') == hashed('Pune laptop')
    assert hashed('Pune laptop') != hashed('Pune desktop')

def test_bm25():
    assert bm25('GPU', ['GPU 8 GB', 'keyboard'])[0] > bm25('GPU', ['GPU 8 GB', 'keyboard'])[1]

def test_snapshot(store):
    x = store.save({'hello': 'India'})
    assert store.get(x['id'])['hello'] == 'India'
    assert store.history()[0]['id'] == x['id']
    assert x['timestamp'].endswith('+05:30')

def test_snapshot_tamper(store):
    x = store.save({'hello': 'India'})
    with store.connection() as c:
        c.execute('UPDATE runs SET payload=? WHERE id=?', ('{"hello":"changed"}', x['id']))
    with pytest.raises(ValueError):
        store.get(x['id'])

def test_offline_extract():
    assert offline_extract('Vizag 6 developers 3 data scientists 2 HR staff budget ₹12.5 lakh within 15 days, no reuse') == {'city': 'Visakhapatnam', 'developer': 6, 'data': 3, 'business': 2, 'budget': 1250000, 'deadline': 15, 'allow_reuse': False}

def test_extraction_assumptions():
    x = extract_requirements('Pune 5 developers budget 8 lakh', Provider())
    assert x['requirements']['developer'] == 5
    assert x['requirements']['data'] == 0
    assert 'deadline' in x['assumed']
    assert x['review_required']

def test_csv():
    raw = Path('assets/sample-quotes.csv').read_bytes()
    z = inspect_quotes(raw, 'quote.csv')
    assert z['accepted'] == 1

def test_csv_duplicate():
    lines = Path('assets/sample-quotes.csv').read_bytes().splitlines()
    z = inspect_quotes(b'\n'.join(lines + [lines[1]]), 'quote.csv')
    assert z['accepted'] == 1
    assert 'Duplicate' in z['issues'][0]['message']

def test_csv_bad_header():
    with pytest.raises(ValueError):
        inspect_quotes(b'wrong,header\n1,2', 'x.csv')

def test_expired_upload():
    z = inspect_quotes(Path('assets/sample-quotes.csv').read_bytes(), 'quote.csv', date(2028, 1, 1))
    assert 'Expired' in z['issues'][0]['message']

def test_xlsx_import():
    rows = list(csv.reader(Path('assets/sample-quotes.csv').read_text().splitlines()))
    wb = Workbook()
    ws = wb.active
    for row in rows:
        ws.append(row)
    b = io.BytesIO()
    wb.save(b)
    assert inspect_quotes(b.getvalue(), 'quotes.xlsx')['accepted'] == 1

def test_xlsx_formula_rejected():
    rows = list(csv.reader(Path('assets/sample-quotes.csv').read_text().splitlines()))
    wb = Workbook()
    ws = wb.active
    for row in rows:
        ws.append(row)
    ws['A2'] = '=1+1'
    b = io.BytesIO()
    wb.save(b)
    with pytest.raises(ValueError):
        inspect_quotes(b.getvalue(), 'quotes.xlsx')

def test_upload_collision(req):
    with pytest.raises(ValueError):
        catalogue(PlanRequest(quotes=[catalogue(req)[0]]))

def test_upload_available(req):
    z = inspect_quotes(Path('assets/sample-quotes.csv').read_bytes(), 'quote.csv')
    r = PlanRequest(quotes=z['quotes'])
    assert any((x.id == 'HYD-DEV-UPLOAD' for x in options(r)[0]))

def test_service_and_report(req, store):
    run = create_run(req, store, backend='highs', vector='numpy')
    assert len(run['result']['plans']) == 4
    assert store.get(run['id'])['hash'] == run['hash']
    assert store.review(run['id'])['reviewed']
    p = run['result']['plans']['balanced']
    book = load_workbook(io.BytesIO(make_report(run, 'balanced')), data_only=True)
    assert book['Estimate'].cell(7 + len(p['lines']), 7).value == p['cost'] / 100
    assert 'Decision audit' in book.sheetnames

def test_reserved_upload_id(req):
    quote = catalogue(req)[0].model_copy(update={'id': 'INV-developer', 'reference': 'OTHER/1'})
    with pytest.raises(ValueError):
        catalogue(PlanRequest(quotes=[quote]))


def test_duplicate_reference(req):
    quote = catalogue(req)[0].model_copy(update={'id': 'NEW-ID'})
    with pytest.raises(ValueError):
        catalogue(PlanRequest(quotes=[quote]))


def test_verify_risk_summary(req, output):
    plan = copy.deepcopy(output['plans']['resilient'])
    plan['worst_supplier_units'] = 0
    assert not verify(req, plan)['passed']
