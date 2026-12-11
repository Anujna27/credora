"""Conservative claim-to-evidence validation after model generation."""
from __future__ import annotations
import re
from dataclasses import dataclass
from .schemas import Citation, RetrievedChunk

_STOPWORDS={"a","an","and","are","be","for","from","how","in","is","of","on","or","the","to","what","when","where","which","who","with","must","should","may","can","will"}
_NUMERIC=re.compile(r"(?:INR|Rs\.?|₹)\s*[\d,]+(?:\.\d+)?|\b\d+(?:\.\d+)?\s*%|\b\d{4}-\d{2}-\d{2}\b|\b\d[\d,]*\b",re.I)
@dataclass(frozen=True)
class ClaimValidationResult:
    supported_claims: list[str]
    unsupported_claims: list[str]
    sanitized_answer: str

def _tokens(text: str)->set[str]: return {x for x in re.findall(r"[a-z0-9]+",text.lower()) if x not in _STOPWORDS and len(x)>1}
def _split_claims(answer: str)->list[str]:
    claims=[]
    for sentence in re.split(r"(?<=[.!?])\s+|\n+",answer.strip()):
        sentence=sentence.strip()
        if not sentence: continue
        parts=re.split(r"\s+(?:and|but|while)\s+",sentence,flags=re.I)
        claims.extend(p.strip(" ;,.") for p in parts if p.strip(" ;,.") )
    return claims
def _polarity_conflict(claim: str, evidence: str) -> bool:
    claim_l=claim.lower(); evidence_l=evidence.lower()
    for term in ("waived","allowed","permitted","eligible","required"):
        if term in claim_l and (f"not {term}" in evidence_l or f"no {term}" in evidence_l) and f"not {term}" not in claim_l:
            return True
    return False
def validate_answer_claims(answer: str, citations: list[Citation], chunks_by_id: dict[str, RetrievedChunk], question: str="")->ClaimValidationResult:
    evidence=" ".join(chunks_by_id[c.chunk_id].text for c in citations if c.chunk_id in chunks_by_id)
    evidence_tokens=_tokens(evidence); question_tokens=_tokens(question)
    supported=[]; unsupported=[]
    for claim in _split_claims(answer):
        claim_tokens=_tokens(claim)
        if not claim_tokens: continue
        numeric_claims={re.sub(r"[^0-9.]","",m) for m in _NUMERIC.findall(claim)}
        evidence_numeric={re.sub(r"[^0-9.]","",m) for m in _NUMERIC.findall(evidence+" "+question)}
        numeric_ok=numeric_claims <= evidence_numeric
        overlap=len(claim_tokens & evidence_tokens)/len(claim_tokens)
        if numeric_ok and not _polarity_conflict(claim,evidence) and (overlap >= 0.30 or claim_tokens <= question_tokens): supported.append(claim)
        else: unsupported.append(claim)
    sanitized=" ".join(supported)
    return ClaimValidationResult(supported_claims=supported,unsupported_claims=unsupported,sanitized_answer=sanitized)
