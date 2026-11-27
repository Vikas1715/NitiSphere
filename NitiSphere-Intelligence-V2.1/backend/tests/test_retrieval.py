from app.document_processing.retrieval import hybrid_rank, trigram_rank


class C:
    def __init__(self, text, doc="d1"): self.text, self.doc = text, doc


def test_trigram_finds_variants_bm25_would_miss():
    items = [C("Municipal councils collect plastics from households"), C("Rail freight tariffs changed in 2019")]
    r = hybrid_rank(items, "plastic collection by municipality", lambda c: c.text, k=1)
    assert r[0] is items[0]


def test_near_duplicates_removed():
    items = [C("Plastic waste rose 12 percent in 2023 across cities"), C("Plastic waste rose 12 percent in 2023 across cities."), C("Disposal costs are 4500 rupees per tonne")]
    r = hybrid_rank(items, "plastic waste disposal cost", lambda c: c.text, k=3)
    assert len(r) == 2


def test_per_document_cap():
    items = [C(f"plastic packaging rule number {i} municipal", "big") for i in range(8)] + [C("plastic packaging industry view", "small")]
    r = hybrid_rank(items, "plastic packaging", lambda c: c.text, k=6, group_of=lambda c: c.doc, per_group_cap=3, dedupe_threshold=0.99)
    assert sum(1 for c in r if c.doc == "big") <= 3 and any(c.doc == "small" for c in r)


def test_empty_query_and_items():
    assert hybrid_rank([], "x", lambda c: c.text) == []
    items = [C("a b c")]
    assert hybrid_rank(items, "", lambda c: c.text, k=5) == items
    assert trigram_rank(items, "zzz", lambda c: c.text) == items
