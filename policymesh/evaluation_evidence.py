"""Standalone labeled evidence-verifier evaluation; separate from BM25 metrics."""
from policymesh.answer_engine.evidence_verifier import EvidenceClass, verify_evidence
from policymesh.answer_engine.schemas import RetrievedChunk

CASES=[
 ("direct","What documents are required for a home loan?","Home Loan Policy","Home loan applicants must submit identity documents and income proof.",EvidenceClass.DIRECT),
 ("superficial","What home loan eligibility documents are required?","General Notice","Home loan is mentioned here, but this passage concerns branch opening hours.",EvidenceClass.IRRELEVANT),
 ("synonym","What income proof is required?","Home Loan Policy","Applicants must provide recent salary slips and business earnings records.",EvidenceClass.DIRECT),
 ("title_only","What are the home loan requirements?","Home Loan Eligibility Requirements","Policy overview.",EvidenceClass.PARTIAL),
 ("contradictory","Is the minimum balance fee waived?","Savings Fees","A minimum balance fee applies below the threshold; it is not waived.",EvidenceClass.CONTRADICTORY),
 ("short","What documents are required for a home loan?","Home Loan Policy","home",EvidenceClass.INSUFFICIENT),
 ("irrelevant","How do I raise a grievance?","Savings Fees","The account has a monthly maintenance charge.",EvidenceClass.IRRELEVANT),
 ("multi_document","What documents and fees apply to a home loan?","Home Loan Policy","Home loan applicants must submit identity documents and income proof.",EvidenceClass.PARTIAL),
]
def main():
    tp=fp=fn=0; rows=[]
    for name,q,title,text,expected in CASES:
        result=verify_evidence(q,[RetrievedChunk(chunk_id=name,document_id=name,document_title=title,text=text,retrieval_score=.5,is_authorized=True)])
        actual=result.supported[0].classification if result.supported else result.rejected[0].classification
        expected_support=expected in {EvidenceClass.DIRECT,EvidenceClass.PARTIAL}
        actual_support=actual in {EvidenceClass.DIRECT,EvidenceClass.PARTIAL}
        if actual_support and not expected_support: fp+=1
        if expected_support and not actual_support: fn+=1
        if actual_support==expected_support: tp+=1
        rows.append({"case":name,"expected":expected.value,"actual":actual.value,"correct":actual==expected})
    n=len(CASES); print({"cases":n,"false_acceptance_rate":fp/n,"false_rejection_rate":fn/n,"support_decision_accuracy":tp/n,"rows":rows})
if __name__=="__main__": main()
