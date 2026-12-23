"""CI installs native dependencies and runs these; local absence is an explicit skip."""
import pytest
from infraplan.models import PlanRequest, Requirements
from infraplan.optimizer import optimize
from infraplan.verify import verify
from infraplan.retrieval import Retriever
from infraplan.catalogue import documents
from infraplan.provider import Provider
from infraplan.store import Store

def test_faiss_native(tmp_path):
    pytest.importorskip('faiss')
    r = PlanRequest()
    store = Store(tmp_path / 'native.sqlite')
    docs = documents(r)
    a, diag = Retriever(docs, Provider(), store, 'faiss').search('data GPU policy', role='data')
    b, _ = Retriever(docs, Provider(), store, 'numpy').search('data GPU policy', role='data')
    assert diag['backend'] == 'faiss'
    assert [x['id'] for x in a] == [x['id'] for x in b]

def test_cp_sat_native():
    pytest.importorskip('ortools.sat.python.cp_model')
    r = PlanRequest()
    native = optimize(r, 'cp-sat')
    fallback = optimize(r, 'highs')
    assert len(native['plans']) == 4
    for name, p in native['plans'].items():
        assert verify(r, p)['passed']
        assert p['status'] == 'OPTIMAL'
    assert native['plans']['economy']['cost'] == fallback['plans']['economy']['cost']
    assert native['plans']['balanced']['tco'] == fallback['plans']['balanced']['tco']
    assert native['plans']['resilient']['worst_supplier_units'] == fallback['plans']['resilient']['worst_supplier_units']
