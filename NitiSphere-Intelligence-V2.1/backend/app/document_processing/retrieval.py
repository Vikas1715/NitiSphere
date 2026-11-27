"""Lightweight BM25 retrieval over project chunks / evidence.

Chosen over pgvector for this scale (a project is typically tens of documents): no embedding
API calls, no extra quota usage, deterministic and free. See docs/ARCHITECTURE.md.
"""
import math
import re
from collections import Counter
from typing import Callable, List, Sequence, TypeVar

T = TypeVar("T")
_STOP = set("the a an of and or to in on for with by is are was were be been this that these those as at from it its their his her which who whom not no".split())


def tokenize(text: str) -> List[str]:
    return [t for t in re.findall(r"[a-z0-9]+", text.lower()) if t not in _STOP and len(t) > 1]


def bm25_rank(items: Sequence[T], query: str, text_of: Callable[[T], str], k: int = 10, k1=1.5, b=0.75) -> List[T]:
    docs = [tokenize(text_of(i)) for i in items]
    q = tokenize(query)
    if not docs or not q:
        return list(items)[:k]
    n = len(docs)
    avg = sum(len(d) for d in docs) / n or 1
    df = Counter()
    for d in docs:
        for t in set(d):
            df[t] += 1
    scored = []
    for item, d in zip(items, docs):
        tf = Counter(d)
        s = 0.0
        for t in q:
            if t in tf:
                idf = math.log(1 + (n - df[t] + 0.5) / (df[t] + 0.5))
                s += idf * tf[t] * (k1 + 1) / (tf[t] + k1 * (1 - b + b * len(d) / avg))
        scored.append((s, item))
    scored.sort(key=lambda x: x[0], reverse=True)
    return [i for s, i in scored[:k]]


# ---------------------------------------------------------------------------
# V2: hybrid retrieval = BM25 (exact terms) + character-trigram similarity (spelling variants,
# plurals, partial words), fused with reciprocal-rank fusion, then near-duplicate removal and a
# per-document cap so one long file cannot crowd out the others. No embeddings, no API calls.
# ---------------------------------------------------------------------------
def _trigrams(text: str) -> Counter:
    t = " " + " ".join(tokenize(text)) + " "
    return Counter(t[i:i + 3] for i in range(len(t) - 2))


def _cosine(a: Counter, b: Counter) -> float:
    if not a or not b:
        return 0.0
    dot = sum(v * b.get(k, 0) for k, v in a.items())
    na = math.sqrt(sum(v * v for v in a.values())); nb = math.sqrt(sum(v * v for v in b.values()))
    return dot / (na * nb) if na and nb else 0.0


def trigram_rank(items: Sequence[T], query: str, text_of: Callable[[T], str]) -> List[T]:
    qv = _trigrams(query)
    scored = [(_cosine(qv, _trigrams(text_of(i))), idx, i) for idx, i in enumerate(items)]
    scored.sort(key=lambda x: (-x[0], x[1]))
    return [i for s, _, i in scored]


def _similar(a: str, b: str, threshold: float) -> bool:
    ta, tb = set(tokenize(a)), set(tokenize(b))
    if not ta or not tb:
        return False
    return len(ta & tb) / len(ta | tb) >= threshold


def hybrid_rank(items: Sequence[T], query: str, text_of: Callable[[T], str], k: int = 10, *,
                group_of: Callable[[T], object] | None = None, per_group_cap: int | None = None,
                dedupe_threshold: float = 0.85, rrf_k: int = 60) -> List[T]:
    items = list(items)
    if not items or not tokenize(query):
        return items[:k]
    bm = bm25_rank(items, query, text_of, k=len(items))
    tg = trigram_rank(items, query, text_of)
    score: dict[int, float] = {}
    for ranking in (bm, tg):
        for r, it in enumerate(ranking):
            score[id(it)] = score.get(id(it), 0.0) + 1.0 / (rrf_k + r + 1)
    fused = sorted(items, key=lambda it: -score[id(it)])
    out: List[T] = []
    per: Counter = Counter()
    for it in fused:
        g = group_of(it) if group_of else None
        if per_group_cap and g is not None and per[g] >= per_group_cap:
            continue
        txt = text_of(it)
        if any(_similar(txt, text_of(o), dedupe_threshold) for o in out):
            continue
        out.append(it); per[g] += 1
        if len(out) >= k:
            break
    return out
