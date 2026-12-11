import re
from rank_bm25 import BM25Okapi
class BM25Store:
    def __init__(self): self.ids=[]; self.texts=[]; self.index=None
    @staticmethod
    def tokenize(text): return re.findall(r"\w+",text.lower())
    def rebuild(self, records):
        self.ids=[r.chunk_id for r in records]; self.texts=[r.text for r in records]; self.index=BM25Okapi([self.tokenize(x) for x in self.texts]) if self.texts else None
    def search(self, query, k):
        if not self.index or not query.strip(): return []
        tokens=self.tokenize(query); scores=self.index.get_scores(tokens)
        if max(scores, default=0) <= 0:
            scores=[float(sum(token in self.tokenize(text) for token in tokens)) for text in self.texts]
        order=sorted(range(len(scores)),key=lambda i:scores[i],reverse=True)[:k]
        return [(self.ids[i],float(scores[i])) for i in order if scores[i] > 0]
