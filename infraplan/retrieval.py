"""BM25 plus normalized dense vectors, reciprocal-rank fusion, and metadata filtering."""
from collections import Counter
import hashlib, math, re, time
import numpy as np
from .store import fingerprint

def tokens(text):
    return re.findall('[a-z0-9]+', text.lower())

def hashed(text, dim=512):
    """Deterministic lexical features, not a trained semantic embedding model."""
    v = np.zeros(dim, dtype=np.float32)
    for token, count in Counter(tokens(text)).items():
        b = hashlib.sha256(token.encode()).digest()
        v[int.from_bytes(b[:4], 'little') % dim] += 1 + math.log(count)
    return v.tolist()

def bm25(query, docs):
    counts = [Counter(tokens(d)) for d in docs]
    lens = [sum(c.values()) for c in counts]
    avg = max(1, sum(lens) / max(1, len(lens)))
    scores = [0.0] * len(docs)
    for token in set(tokens(query)):
        df = sum((token in c for c in counts))
        idf = math.log(1 + (len(docs) - df + 0.5) / (df + 0.5))
        for i, c in enumerate(counts):
            f = c[token]
            scores[i] += idf * f * 2.2 / (f + 1.2 * (0.25 + 0.75 * lens[i] / avg))
    return scores

def normalize(vectors):
    a = np.asarray(vectors, dtype=np.float32)
    if a.ndim != 2 or not np.isfinite(a).all():
        raise ValueError('Invalid embedding matrix')
    return np.ascontiguousarray(a / np.maximum(np.linalg.norm(a, axis=1, keepdims=True), 1e-12))

class Retriever:

    def __init__(self, docs, provider, store, backend='auto'):
        self.docs = docs
        self.provider = provider
        self.store = store
        self.version = fingerprint(docs)
        self.hits = 0
        self.warning = None
        self.mode = 'OpenAI semantic vectors' if provider.enabled else 'hashed lexical vectors'
        self.backend = backend

    def vectorize(self, texts):
        model = self.provider.embedding_model if self.mode.startswith('OpenAI') else 'hash-v1-512'
        keys = [fingerprint([model, self.version, t]) for t in texts]
        vectors = [None] * len(texts)
        missing = []
        for i, k in enumerate(keys):
            v = self.store.cache_get(k)
            if v is None:
                missing.append(i)
            else:
                vectors[i] = v
                self.hits += 1
        if missing:
            raw = [texts[i] for i in missing]
            new = self.provider.embeddings(raw) if self.mode.startswith('OpenAI') else [hashed(t) for t in raw]
            if len(new) != len(missing):
                raise ValueError('Incomplete vectors')
            normalize(new)
            for i, v in zip(missing, new):
                self.store.cache_put(keys[i], v)
                vectors[i] = v
        return normalize(vectors)

    def search(self, query, role=None, k=4):
        start = time.perf_counter()
        docs = [d for d in self.docs if role is None or d['role'] == role]
        if not docs:
            return ([], {'mode': self.mode, 'backend': 'none', 'cache_hits': self.hits})
        texts = [d['text'] for d in docs]
        try:
            vectors = self.vectorize(texts + [query])
        except Exception:
            if self.mode == 'hashed lexical vectors':
                raise
            self.mode = 'hashed lexical vectors'
            self.warning = 'Semantic provider unavailable; using offline lexical vectors.'
            vectors = self.vectorize(texts + [query])
        matrix, q = (vectors[:-1], vectors[-1:])
        backend = self.backend
        if backend == 'auto':
            try:
                import faiss
                backend = 'faiss'
            except ImportError:
                backend = 'numpy'
        if backend == 'faiss':
            import faiss
            index = faiss.IndexFlatIP(matrix.shape[1])
            index.add(matrix)
            scores, inds = index.search(q, len(docs))
            dense = {int(i): float(s) for i, s in zip(inds[0], scores[0]) if i >= 0}
        elif backend == 'numpy':
            dense = {i: float(s) for i, s in enumerate((matrix @ q.T).ravel())}
        else:
            raise ValueError('Unknown vector backend')
        lex = bm25(query, texts)
        order1 = sorted(range(len(docs)), key=lambda i: (-lex[i], docs[i]['id']))
        order2 = sorted(dense, key=lambda i: (-round(dense[i], 6), docs[i]['id']))
        fusion = Counter()
        for order in (order1, order2):
            for rank, i in enumerate(order, 1):
                fusion[i] += 1 / (60 + rank)
        top = sorted(fusion, key=lambda i: (-fusion[i], docs[i]['id']))[:k]
        return ([{**docs[i], 'bm25': round(lex[i], 4), 'dense_score': round(dense[i], 4), 'rrf': round(fusion[i], 6)} for i in top], {'mode': self.mode, 'backend': backend, 'cache_hits': self.hits, 'index_size': len(docs), 'elapsed_ms': round((time.perf_counter() - start) * 1000, 1), 'warning': self.warning})
