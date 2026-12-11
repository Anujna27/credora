from .metadata_filter import authorized, matches
class HybridRetriever:
    def __init__(self, embeddings, vectors, bm25, rrf_k=60): self.embeddings=embeddings; self.vectors=vectors; self.bm25=bm25; self.rrf_k=rrf_k
    def retrieve(self, query, records, role, filters, candidate_k):
        allowed={c.chunk_id:c for c in records if authorized(c,role) and matches(c,filters)}; dense=[]
        if self.embeddings.available and allowed: dense=[x for x in self.vectors.search(self.embeddings.encode([query]),candidate_k*3) if x[0] in allowed][:candidate_k]
        bm=[x for x in self.bm25.search(query,candidate_k*3) if x[0] in allowed][:candidate_k]; merged={}
        for rank,(cid,score) in enumerate(dense,1): merged.setdefault(cid,{"dense_score":score,"bm25_score":None,"rrf_score":0})["rrf_score"]+=1/(self.rrf_k+rank)
        for rank,(cid,score) in enumerate(bm,1):
            x=merged.setdefault(cid,{"dense_score":None,"bm25_score":None,"rrf_score":0}); x["bm25_score"]=score; x["rrf_score"]+=1/(self.rrf_k+rank)
        return sorted(((allowed[cid],v) for cid,v in merged.items()),key=lambda x:x[1]["rrf_score"],reverse=True)
