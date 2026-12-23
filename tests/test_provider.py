import json, httpx
from infraplan.provider import Provider, extract_requirements
from infraplan.retrieval import Retriever
from infraplan.store import Store

def provider(monkeypatch, handler):
    monkeypatch.setenv('OPENAI_API_KEY', 'mock-not-a-real-key')
    monkeypatch.setenv('INFRAPLAN_MODE', 'openai')
    return Provider(httpx.Client(transport=httpx.MockTransport(handler)))

def test_structured_extraction(monkeypatch):

    def handler(req):
        body = json.loads(req.content)
        assert body['response_format']['json_schema']['strict']
        keys = body['response_format']['json_schema']['schema']['required']
        content = dict.fromkeys(keys)
        content.update(city='Pune', developer=5, budget=800000)
        return httpx.Response(200, json={'choices': [{'finish_reason': 'stop', 'message': {'content': json.dumps(content)}}], 'usage': {'prompt_tokens': 10, 'completion_tokens': 5}})
    p = provider(monkeypatch, handler)
    x = extract_requirements('Pune 5 developers budget 8 lakh', p)
    assert x['mode'] == 'OpenAI structured output'
    assert x['requirements']['developer'] == 5
    assert x['usage']['input_tokens'] == 10

def test_provider_fallback(monkeypatch):
    p = provider(monkeypatch, lambda r: httpx.Response(503, json={}))
    x = extract_requirements('5 developers', p)
    assert x['warning']
    assert x['requirements']['developer'] == 5

def test_provider_vectors(monkeypatch, tmp_path):

    def handler(req):
        body = json.loads(req.content)
        return httpx.Response(200, json={'data': [{'index': i, 'embedding': [1.0, float(i + 1), 0.1]} for i, _ in enumerate(body['input'])], 'usage': {'prompt_tokens': 15}})
    p = provider(monkeypatch, handler)
    store = Store(tmp_path / 'c.sqlite')
    docs = [{'id': 'x', 'role': 'developer', 'source': 'x', 'text': 'developer laptop'}]
    r = Retriever(docs, p, store, 'numpy')
    hits, d = r.search('developer')
    assert d['mode'] == 'OpenAI semantic vectors'
    assert p.usage['requests'] == 1
    r = Retriever(docs, p, store, 'numpy')
    hits, d = r.search('developer')
    assert d['cache_hits'] == 2
    assert p.usage['requests'] == 1

def test_embedding_failure_fallback(monkeypatch, tmp_path):
    p = provider(monkeypatch, lambda r: httpx.Response(429, json={}))
    r = Retriever([{'id': 'x', 'role': 'developer', 'source': 'x', 'text': 'developer laptop'}], p, Store(tmp_path / 'c.sqlite'), 'numpy')
    hits, d = r.search('developer')
    assert d['warning']
    assert d['mode'] == 'hashed lexical vectors'

def test_bounded_readonly_tools(monkeypatch):
    calls = []

    def handler(req):
        body = json.loads(req.content)
        calls.append(body)
        if len(calls) == 1:
            return httpx.Response(200, json={'choices': [{'finish_reason': 'tool_calls', 'message': {'tool_calls': [{'id': 'c1', 'type': 'function', 'function': {'name': 'get_evidence', 'arguments': '{"id":"x"}'}}]}}]})
        assert body['messages'][-1]['role'] == 'tool'
        return httpx.Response(200, json={'choices': [{'finish_reason': 'stop', 'message': {'content': 'Source x supports the selection.'}}]})
    p = provider(monkeypatch, handler)
    assert 'Source x' in p.explain({'cost': 10, 'tco': 20, 'lines': [{'id': 'x', 'qty': 1, 'amount': 10}]}, [{'id': 'x', 'source': 'x', 'text': 'Laptop'}])
    assert len(calls) == 2

def test_tool_not_allowed(monkeypatch):
    import pytest
    p = provider(monkeypatch, lambda req: httpx.Response(200, json={'choices': [{'finish_reason': 'tool_calls', 'message': {'tool_calls': [{'id': 'c1', 'function': {'name': 'purchase', 'arguments': '{}'}}]}}]}))
    with pytest.raises(ValueError):
        p.explain({'cost': 10, 'tco': 20, 'lines': []}, [])
