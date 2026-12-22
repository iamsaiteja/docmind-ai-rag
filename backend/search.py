"""Account-bounded hybrid ranking with no external calls."""
import math
import os
import re
from collections import Counter

STOP = set('a an the for is this that what which when who where how why used does do are and to of it in on with can please tell me about my lo ki entha enti cheppu'.split())


def terms(text):
    return [w for w in re.findall(r'\w+', text.casefold()) if w not in STOP]


def chunks(text, filename, page):
    """Prefer paragraph and sentence breaks, keeping up to 100 characters of overlap."""
    start = 0
    while start < len(text):
        end = min(start + 500, len(text))
        if end < len(text):
            split = max(text.rfind(stop, start + 320, end) for stop in ('\n', '. ', '? ', '! '))
            if split != -1:
                end = split + 1
        block = text[start:end].strip()
        if block:
            yield block, {'source': filename, 'page': page, 'offset': start}
        if end == len(text):
            break
        start = end - 100


def key(meta, body):
    return meta['source'], meta.get('page'), meta.get('offset'), body


def rank(query, corpus, hits, limit):
    """Rerank vector and BM25 candidates using term coverage and exact phrase matches."""
    words = set(terms(query))
    ranked = {}
    seen = Counter()
    entries = []
    for body, meta in zip(corpus.get('documents') or [], corpus.get('metadatas') or []):
        tokens = terms(body)
        counts = Counter(w for w in tokens if w in words)
        seen.update(words & counts.keys())
        entries.append((body, meta, counts, len(tokens)))
    size = len(entries)
    avg = max(1, sum(e[3] for e in entries) / max(1, size))
    for body, meta, counts, length in entries:
        found = words & counts.keys()
        if not found:
            continue
        bm25 = sum(math.log(1 + (size - seen[w] + .5) / (seen[w] + .5))
                   * counts[w] * 2.2 / (counts[w] + 1.2 * (.25 + .75 * length / avg))
                   for w in found)
        ranked[key(meta, body)] = [body, meta, 0., bm25 / (bm25 + 2), len(found) / len(words)]
    distances = hits.get('distances')
    for i, (body, meta) in enumerate(zip(hits['documents'][0], hits['metadatas'][0])):
        # Chroma's default squared L2 on normalized Gemini vectors.
        similarity = max(0., 1 - distances[0][i] / 2) if distances is not None else 0.
        entry = ranked.setdefault(key(meta, body), [body, meta, 0., 0., 0.])
        entry[2] = similarity
        if distances is None:  # adapters without scores use reciprocal rank
            entry[2] = 1 / (1 + i)
    minimum = float(os.getenv('DOCMIND_MIN_SIMILARITY', '0.55'))
    scored = []
    phrase = ' '.join(terms(query))
    for body, meta, semantic, lexical, coverage in ranked.values():
        if semantic < minimum and coverage < .60:
            continue
        exact = bool(phrase) and phrase in ' '.join(terms(body))
        score = .42 * semantic + .25 * lexical + .33 * coverage + .18 * exact
        scored.append((score, body, meta))
    scored.sort(key=lambda x: -x[0])
    return [(body, meta) for _, body, meta in scored[:limit]]
