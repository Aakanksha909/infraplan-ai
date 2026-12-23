from pathlib import Path
from datetime import date
import os, zipfile
from fastapi import FastAPI, HTTPException, Request, Query
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from .models import PlanRequest, ExtractRequest, Scenario, ReplanRequest
from .catalogue import catalogue, documents
from .provider import Provider, extract_requirements
from .quotes import inspect_quotes, MAX_BYTES
from .service import create_run, catalogue_snapshot
from .store import Store, fingerprint
from .verify import simulate
from .reports import make_report
STATIC = Path(__file__).parent / 'static'

def create_app(store=None, backend='auto', vector='auto'):
    app = FastAPI(title='InfraPlan AI', version='1.0.0')
    store = store or Store()
    app.mount('/static', StaticFiles(directory=STATIC), name='static')

    @app.get('/', include_in_schema=False)
    def index():
        return FileResponse(STATIC / 'index.html')

    @app.get('/health')
    def health():
        return {'status': 'ok', 'scope': 'local synthetic-data demo'}

    @app.get('/api/defaults')
    def defaults():
        req = PlanRequest()
        return {'request': req.model_dump(mode='json'), 'suppliers': sorted({o.supplier for o in catalogue(req)}), 'mode': 'openai' if Provider().enabled else 'offline'}

    @app.post('/api/extract')
    def extract(body: ExtractRequest):
        try:
            return extract_requirements(body.text, Provider())
        except ValueError as e:
            raise HTTPException(422, str(e)) from e

    @app.post('/api/quotes/inspect')
    async def quotes(request: Request, filename: str=Query(max_length=100), as_of: date=date(2026, 12, 23)):
        raw = bytearray()
        async for chunk in request.stream():
            raw.extend(chunk)
            if len(raw) > MAX_BYTES:
                raise HTTPException(413, 'File exceeds 1 MB')
        try:
            return inspect_quotes(bytes(raw), filename, as_of)
        except (ValueError, UnicodeError, zipfile.BadZipFile, OSError, KeyError) as e:
            raise HTTPException(422, 'Invalid quotation file: ' + str(e)) from e

    @app.get('/api/quotes/template')
    def template():
        return FileResponse(STATIC.parent.parent / 'assets' / 'sample-quotes.csv', filename='sample-quotes.csv', media_type='text/csv')

    @app.post('/api/plans')
    def plan(body: PlanRequest):
        try:
            return create_run(body, store, backend=backend, vector=vector)
        except ValueError as e:
            raise HTTPException(422, str(e)) from e

    def get_run(id):
        try:
            return store.get(id)
        except KeyError as e:
            raise HTTPException(404, 'Plan not found') from e

    def get_plan(run, label):
        if label not in run['result']['plans']:
            raise HTTPException(404, 'Plan type unavailable')
        return run['result']['plans'][label]

    @app.get('/api/plans')
    def history():
        return store.history()

    @app.get('/api/plans/{id}')
    def saved(id: str):
        return get_run(id)

    @app.post('/api/plans/{id}/review')
    def review(id: str):
        get_run(id)
        try:
            return store.review(id)
        except ValueError as e:
            raise HTTPException(422, str(e)) from e

    @app.post('/api/plans/{id}/{label}/simulate')
    def simulation(id: str, label: str, scenario: Scenario):
        run = get_run(id)
        req = PlanRequest.model_validate(run['request'])
        if fingerprint(catalogue_snapshot(req)) != run['catalogue_version']:
            raise HTTPException(409, 'Catalogue has changed. Generate a new plan before stress testing.')
        return simulate(req, get_plan(run, label), scenario)

    @app.post('/api/replan')
    def replan(body: ReplanRequest):
        run = get_run(body.previous_id)
        previous = get_plan(run, body.previous_plan)
        quantities = {x['id']: x['qty'] for x in previous['lines'] if x['role'] != 'shared'}
        if any((k not in quantities or v > quantities[k] for k, v in body.locked.items())):
            raise HTTPException(422, 'Lock must refer to an existing device allocation')
        try:
            return create_run(body.request, store, backend=backend, vector=vector, previous=quantities, locked=body.locked, parent=body.previous_id)
        except ValueError as e:
            raise HTTPException(422, str(e)) from e

    @app.get('/api/plans/{id}/{label}/report.xlsx')
    def report(id: str, label: str):
        run = get_run(id)
        get_plan(run, label)
        return Response(make_report(run, label), media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', headers={'Content-Disposition': f'attachment; filename="infraplan-{label}.xlsx"'})

    @app.post('/api/plans/{id}/{label}/explain')
    def explain(id: str, label: str):
        run = get_run(id)
        p = get_plan(run, label)
        provider = Provider()
        if not provider.enabled:
            return {'mode': 'offline', 'text': p['selection_reason'] + '. All selected line items passed independent checks. Use the decision audit and source records for exact amounts.', 'usage': provider.usage}
        try:
            return {'mode': 'OpenAI advisory text (not independently verified)', 'text': provider.explain(p, run['sources']), 'usage': provider.usage}
        except Exception:
            return {'mode': 'offline fallback', 'text': p['selection_reason'] + '. Provider explanation unavailable. Use the verified line items.', 'usage': provider.usage}
    return app
app = create_app()
