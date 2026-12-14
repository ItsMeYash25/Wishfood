"""Product vector index backed by ChromaDB.

Embeddings come from Chroma's default embedding function (all-MiniLM-L6-v2 running on
ONNX Runtime), so everything runs locally in Python with no external AI service.
"""
import re
from functools import lru_cache

import chromadb
from chromadb.utils.embedding_functions import DefaultEmbeddingFunction
from django.conf import settings

COLLECTION = 'products'

# Weights for hybrid ranking: meaning (vector) vs. literal word matches (keyword)
VECTOR_WEIGHT = 0.7
KEYWORD_WEIGHT = 0.3
MIN_SCORE = 0.3
# Drop results scoring under this fraction of the best match (trims weak tails like 'pizza' -> Sandwich)
RELATIVE_CUTOFF = 0.5

_STOPWORDS = {'a', 'an', 'and', 'the', 'for', 'with', 'of', 'to', 'in', 'on', 'me', 'i', 'want',
              'some', 'something', 'is', 'are', 'any', 'show', 'give', 'have', 'you', 'do'}


@lru_cache(maxsize=None)
def _client(path):
    return chromadb.PersistentClient(path=path)


def get_collection():
    return _client(str(settings.CHROMA_PATH)).get_or_create_collection(
        COLLECTION,
        embedding_function=DefaultEmbeddingFunction(),
        metadata={'hnsw:space': 'cosine'},
    )


def _metadata(product):
    return {'name': product.name, 'category_id': product.category_id, 'price': float(product.price)}


def index_products(products):
    products = list(products)
    if not products:
        return
    get_collection().upsert(
        ids=[str(p.id) for p in products],
        documents=[p.search_text for p in products],
        metadatas=[_metadata(p) for p in products],
    )


def remove_product(product_id):
    get_collection().delete(ids=[str(product_id)])


def reindex_all():
    from store.models.product import Product

    collection = get_collection()
    existing = collection.get(include=[])['ids']
    if existing:
        collection.delete(ids=existing)
    products = Product.objects.select_related('category')
    index_products(products)
    return products.count()


def _tokens(text):
    return {t for t in re.findall(r'[a-z0-9]+', text.lower()) if t not in _STOPWORDS}


def _keyword_score(query_tokens, document):
    """Fraction of query words found in the document (prefix match, so 'noodle' hits 'noodles')."""
    if not query_tokens:
        return 0.0
    doc_tokens = _tokens(document)
    hits = sum(1 for q in query_tokens if any(d.startswith(q) or q.startswith(d) for d in doc_tokens if len(d) > 2))
    return hits / len(query_tokens)


def search(query, limit=10, category_id=None):
    """Hybrid semantic + keyword search. Returns [(product_id, score)] best first."""
    collection = get_collection()
    count = collection.count()
    if not query.strip() or count == 0:
        return []

    where = {'category_id': int(category_id)} if category_id else None
    result = collection.query(query_texts=[query], n_results=count, where=where,
                              include=['documents', 'distances'])
    query_tokens = _tokens(query)

    scored = []
    for pid, doc, distance in zip(result['ids'][0], result['documents'][0], result['distances'][0]):
        score = VECTOR_WEIGHT * (1 - distance) + KEYWORD_WEIGHT * _keyword_score(query_tokens, doc)
        if score >= MIN_SCORE:
            scored.append((int(pid), round(score, 3)))
    scored.sort(key=lambda s: s[1], reverse=True)
    if scored:
        floor = scored[0][1] * RELATIVE_CUTOFF
        scored = [s for s in scored if s[1] >= floor]
    return scored[:limit]


def similar(product_ids, limit=4):
    """Products whose embeddings are closest to the given products. Returns [(product_id, similarity)]."""
    ids = [str(i) for i in product_ids]
    if not ids:
        return []
    collection = get_collection()
    stored = collection.get(ids=ids, include=['embeddings'])
    if len(stored['ids']) == 0:
        return []

    best = {}
    result = collection.query(query_embeddings=stored['embeddings'], n_results=min(limit + len(ids), collection.count()),
                              include=['distances'])
    for row_ids, row_distances in zip(result['ids'], result['distances']):
        for pid, distance in zip(row_ids, row_distances):
            if pid in ids:
                continue
            best[int(pid)] = max(best.get(int(pid), 0), 1 - distance)
    return sorted(best.items(), key=lambda s: s[1], reverse=True)[:limit]
