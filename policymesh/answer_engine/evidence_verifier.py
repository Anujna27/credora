"""Conservative, dependency-light evidence relevance verification."""
from __future__ import annotations
import re
from dataclasses import dataclass
from enum import Enum
from .schemas import RetrievedChunk

class EvidenceClass(str, Enum):
    DIRECT="DIRECT"; PARTIAL="PARTIAL"; IRRELEVANT="IRRELEVANT"; CONTRADICTORY="CONTRADICTORY"; INSUFFICIENT="INSUFFICIENT"
@dataclass(frozen=True)
class VerifiedEvidence:
    chunk: RetrievedChunk; classification: EvidenceClass; score: float; reason: str
@dataclass(frozen=True)
class VerificationResult:
    supported: list[VerifiedEvidence]; rejected: list[VerifiedEvidence]
_STOPWORDS={"a","an","and","are","be","can","do","for","how","if","is","of","on","or","the","to","what","when","where","which","who","why","with","does","must","should","tell","me","about","apply"}
_SYNONYM_GROUPS=(
 {"document","documents","proof","record","records","evidence"}, {"income","salary","salaries","wage","wages","earnings","pay"},
 {"fee","fees","charge","charges","cost","costs"}, {"complaint","complaints","grievance","grievances","dispute","disputed"},
 {"failed","failure","declined","unsuccessful","reversed"}, {"transaction","transactions","payment","payments","transfer","transfers"},
 {"identity","identification","id"}, {"address","residence","residential"}, {"require","requires","required","requirement","requirements","needed","submit","provide","provided"},
 {"customer","applicant","applicants","account","accounts"},
)
def _tokens(text: str)->set[str]: return {x for x in re.findall(r"[a-z0-9]+",text.lower()) if x not in _STOPWORDS and len(x)>1}
def _expanded(tokens: set[str])->set[str]:
    result=set(tokens)
    for group in _SYNONYM_GROUPS:
        if result & group: result.update(group)
    return result
def _contradicts(question: str, text: str)->bool:
    q=question.lower(); t=text.lower()
    if "waived" in q or "waiver" in q: return ("not waived" in t or "fee applies" in t or "charge applies" in t) and "not" not in q
    if "eligible" in q or "eligibility" in q: return "ineligible" in t or "not eligible" in t
    if "allowed" in q or "permitted" in q: return "not allowed" in t or "not permitted" in t or "prohibited" in t
    return False
def verify_evidence(question: str, chunks: list[RetrievedChunk])->VerificationResult:
    """Classify already-authorized chunks; never authorizes or exposes evidence."""
    q_tokens=_tokens(question); q=_expanded(q_tokens); supported=[]; rejected=[]
    for chunk in chunks:
        body=_tokens(chunk.text); title=_tokens(chunk.document_title)
        body_expanded=_expanded(body); title_expanded=_expanded(title)
        title_overlap=len(q & title_expanded)/max(len(q_tokens),1)
        if len(body)<2:
            rejected.append(VerifiedEvidence(chunk,EvidenceClass.INSUFFICIENT,0.0,"Evidence passage is empty or too short."))
            continue
        if _contradicts(question,chunk.text):
            rejected.append(VerifiedEvidence(chunk,EvidenceClass.CONTRADICTORY,0.0,"Passage contains an explicit policy polarity conflict.")); continue
        body_overlap=len(q & body_expanded)/max(len(q_tokens),1); score=max(body_overlap,title_overlap*0.75)
        product_terms={"home","loan","savings","account","upi","kyc","transaction","payment"}
        support_terms=q_tokens-product_terms
        if body_overlap>=0.4 and support_terms and not (support_terms & body_expanded):
            rejected.append(VerifiedEvidence(chunk,EvidenceClass.IRRELEVANT,score,"Only product keywords overlap; requested policy concepts are not supported."))
        elif body_overlap>=0.4: supported.append(VerifiedEvidence(chunk,EvidenceClass.DIRECT,score,"Multiple query concepts are supported by passage text."))
        elif body_overlap>=0.2 or title_overlap>=0.5: supported.append(VerifiedEvidence(chunk,EvidenceClass.PARTIAL,score,"Some query concepts match, but passage support is incomplete."))
        else: rejected.append(VerifiedEvidence(chunk,EvidenceClass.IRRELEVANT,score,"Passage does not support enough query concepts."))
    return VerificationResult(supported=supported,rejected=rejected)
