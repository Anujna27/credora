from datetime import date
from policymesh.answer_engine.claim_validation import validate_answer_claims
from policymesh.answer_engine.schemas import Citation, RetrievedChunk

def setup(texts):
    chunks={}
    citations=[]
    for i,text in enumerate(texts):
        cid=f"c{i}"; chunks[cid]=RetrievedChunk(chunk_id=cid,document_id=f"d{i}",document_title="Synthetic Policy",text=text,retrieval_score=.9,is_authorized=True,effective_from=date(2025,1,1)); citations.append(Citation(document_id=f"d{i}",document_title="Synthetic Policy",chunk_id=cid,quoted_passage=text))
    return citations,chunks

def test_supported_claim():
    citations,chunks=setup(["Applicants must submit income proof."])
    result=validate_answer_claims("Applicants must submit income proof.",citations,chunks)
    assert not result.unsupported_claims

def test_plausible_unsupported_detail_is_rejected():
    citations,chunks=setup(["Applicants must submit income proof."])
    result=validate_answer_claims("Applicants must submit income proof and a credit report.",citations,chunks)
    assert any("credit report" in claim for claim in result.unsupported_claims)

def test_number_and_date_must_be_grounded():
    citations,chunks=setup(["The threshold is INR 35,000 from 2025-01-01."])
    good=validate_answer_claims("The threshold is INR 35,000 from 2025-01-01.",citations,chunks)
    bad=validate_answer_claims("The threshold is INR 50,000 from 2026-01-01.",citations,chunks)
    assert not good.unsupported_claims and bad.unsupported_claims

def test_polarity_reversal_is_rejected():
    citations,chunks=setup(["The minimum balance fee is not waived."])
    result=validate_answer_claims("The minimum balance fee is waived.",citations,chunks)
    assert result.unsupported_claims

def test_mixed_multi_document_claims_are_checked():
    citations,chunks=setup(["Home loan applicants submit identity proof.","The savings account fee is 1,000 currency units."])
    result=validate_answer_claims("Home loan applicants submit identity proof and the savings fee is 1,000 currency units.",citations,chunks)
    assert not result.unsupported_claims
