from .catalogue import documents, catalogue, options, shared_lines
from .optimizer import optimize, cheapest_baseline
from .verify import verify, simulate
from .retrieval import Retriever
from .provider import Provider
from .models import ROLES, SPECS
from .store import fingerprint

def catalogue_snapshot(request):
    return {'quotes': [x.model_dump(mode='json') for x in catalogue(request)], 'policy_specs': {k: list(v) for k, v in SPECS.items()}, 'eligible_items': [x.row(1) for x in options(request)[0]], 'shared_allowances': shared_lines(request.requirements)}

def create_run(request, store, provider=None, backend='auto', vector='auto', previous=None, locked=None, parent=None):
    provider = provider or Provider()
    docs = documents(request)
    retriever = Retriever(docs, provider, store, vector)
    evidence = {}
    diagnostics = {}
    for role in ROLES:
        if not getattr(request.requirements, role):
            continue
        ram, ssd, gpu = SPECS[role]
        query = f'{role} laptop {ram} GB RAM {ssd} GB SSD {gpu} GB GPU warranty policy'
        evidence[role], diagnostics[role] = retriever.search(query, role, k=4)
    # Retrieval supports evidence; the solver receives every eligible offer.
    result = optimize(request, backend, previous, locked)
    baseline = cheapest_baseline(request)
    baseline['verification'] = verify(request, baseline, locked)
    result['baseline'] = baseline
    for name, p in list(result['plans'].items()):
        p['verification'] = verify(request, p, locked)
        if not p['verification']['passed']:
            del result['plans'][name]
            result['failure'] = 'Independent verifier rejected a solver result'
            continue
        p['selection_reason'] = {'economy': 'Minimum acquisition cost first', 'balanced': 'Minimum modelled 3-year ownership cost first', 'performance': 'Maximum sample performance score first', 'resilient': 'Minimum maximum laptop units exposed to one supplier first', 'replan': 'Minimum changed device allocations first'}[name]
    snapshot = catalogue_snapshot(request)
    return store.save({'catalogue_version': fingerprint(snapshot), 'catalogue_snapshot': snapshot, 'request': request.model_dump(mode='json'), 'result': result, 'evidence': evidence, 'retrieval': diagnostics, 'sources': docs, 'provider_usage': provider.usage, 'locked': locked or {}}, parent)
