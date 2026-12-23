import pytest
from fastapi.testclient import TestClient
from infraplan.api import create_app
from infraplan.store import Store
from pathlib import Path

@pytest.fixture(scope='module')
def client(tmp_path_factory):
    return TestClient(create_app(Store(tmp_path_factory.mktemp('api') / 'test.sqlite'), backend='highs', vector='numpy'))

@pytest.fixture(scope='module')
def run(client):
    r = client.post('/api/plans', json={})
    assert r.status_code == 200
    return r.json()

def test_health(client):
    assert client.get('/health').json()['status'] == 'ok'

def test_ui(client):
    assert 'InfraPlan' in client.get('/').text
    assert client.get('/static/app.js').status_code == 200

def test_invalid_input(client):
    assert client.post('/api/plans', json={'requirements': {'budget': -1}}).status_code == 422

def test_plans(run):
    assert len(run['result']['plans']) == 4

def test_get_snapshot(client, run):
    assert client.get('/api/plans/' + run['id']).json()['hash'] == run['hash']

def test_not_found(client):
    assert client.get('/api/plans/none').status_code == 404

def test_simulate(client, run):
    vendor = next(iter(run['result']['plans']['balanced']['vendors']))
    r = client.post('/api/plans/' + run['id'] + '/balanced/simulate', json={'unavailable': vendor})
    assert r.status_code == 200
    assert r.json()['shortage'] > 0

def test_replan(client, run):
    r = client.post('/api/replan', json={'previous_id': run['id'], 'request': run['request']})
    assert r.status_code == 200
    assert r.json()['result']['plans']['replan']['changes'] == 0
    assert r.json()['parent'] == run['id']

def test_lock_validation(client, run):
    assert client.post('/api/replan', json={'previous_id': run['id'], 'request': run['request'], 'locked': {'unknown': 1}}).status_code == 422

def test_review(client, run):
    assert client.post('/api/plans/' + run['id'] + '/review').json()['reviewed']

def test_report(client, run):
    r = client.get('/api/plans/' + run['id'] + '/economy/report.xlsx')
    assert r.status_code == 200
    assert r.content.startswith(b'PK')

def test_quote_upload(client):
    r = client.post('/api/quotes/inspect?filename=quotes.csv', content=Path('assets/sample-quotes.csv').read_bytes())
    assert r.status_code == 200
    assert r.json()['accepted'] == 1

def test_upload_limit(client):
    assert client.post('/api/quotes/inspect?filename=x.csv', content=b'x' * (1024 * 1024 + 1)).status_code == 413

def test_explain(client, run):
    assert client.post('/api/plans/' + run['id'] + '/balanced/explain').json()['mode'] == 'offline'
