from policymesh.answer_engine.evidence_verifier import EvidenceClass, verify_evidence
from policymesh.answer_engine.schemas import RetrievedChunk

def chunk(title: str, text: str) -> RetrievedChunk:
    return RetrievedChunk(chunk_id="c",document_id="d",document_title=title,text=text,retrieval_score=0.4,is_authorized=True)

def test_direct_support():
    result=verify_evidence("What documents are required for a home loan?",[chunk("Home Loan Policy","Home loan applicants must submit identity documents and income proof.")])
    assert result.supported[0].classification==EvidenceClass.DIRECT

def test_synonym_support():
    result=verify_evidence("What income proof is required?",[chunk("Home Loan Policy","Applicants must provide recent salary slips and business earnings records.")])
    assert result.supported

def test_superficial_overlap_rejected():
    result=verify_evidence("What home loan eligibility documents are required?",[chunk("General Notice","Home loan is mentioned here, but this passage concerns branch opening hours.")])
    assert result.rejected[0].classification==EvidenceClass.IRRELEVANT

def test_contradictory_policy_rejected():
    result=verify_evidence("Is the minimum balance fee waived?",[chunk("Savings Fees","A minimum balance fee applies below the threshold; it is not waived.")])
    assert result.rejected[0].classification==EvidenceClass.CONTRADICTORY

def test_title_only_is_partial_and_short_is_insufficient():
    title=verify_evidence("What are the home loan requirements?",[chunk("Home Loan Eligibility Requirements","Policy overview.")])
    short=verify_evidence("What documents are required for a home loan?",[chunk("Home Loan Policy","home")])
    assert title.supported[0].classification==EvidenceClass.PARTIAL
    assert short.rejected[0].classification==EvidenceClass.INSUFFICIENT
