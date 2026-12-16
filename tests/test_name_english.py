"""
Applicant names are kept in English letters, whatever language the chat is in.

1. The built-in converter handles Devanagari (Hindi, Marathi), Kannada and Telugu
2. The language model's spelling is used only when it is a clean English name with the same words
3. A name given in the applicant's script is stored in English letters during the intake
4. The DPR prints older names (saved in the applicant's script) in English letters
"""
from unittest.mock import patch

from app.dialogue import name_english as ne


# 1. Built-in converter
def test_rule_based_conversion():
    assert ne.by_rule("सुभाष श्याम जी चौगुले") == "Subhash Shyam Ji Chaugule"
    assert ne.by_rule("ಬಸವರಾಜ ಪಾಟೀಲ") == "Basavaraj Patil"
    assert ne.by_rule("శ్రీనివాస్ రెడ్డి") == "Shrinivas Reddi"
    assert ne.by_rule("प्रिया शर्मा") == "Priya Sharma"
    assert ne.to_english("Basavaraj Patil") == "Basavaraj Patil"  # already English: unchanged, no model call


# 2. Model spelling, checked
def test_model_spelling_used_only_when_clean():
    with patch("app.ai.llm_client.call_llm_chat", return_value="Srinivas Reddy"):
        assert ne.to_english("శ్రీనివాస్ రెడ్డి") == "Srinivas Reddy"
    for bad in ("Sure! The name is Srinivas Reddy", "శ్రీనివాస్", "Srinivas", ""):
        with patch("app.ai.llm_client.call_llm_chat", return_value=bad):
            assert ne.to_english("శ్రీనివాస్ రెడ్డి") == "Shrinivas Reddi"


# 3. Intake stores English letters
def test_intake_stores_name_in_english():
    from app.dialogue import intake
    cleaned = intake._clean({"full_name": "ಬಸವರಾಜ ಪಾಟೀಲ"})
    assert cleaned["full_name"] == "Basavaraj Patil"


# 4. DPR shows English letters for older records
def test_dpr_prints_name_in_english():
    from app.dpr import generator
    assert generator._applicant_name("सुभाष चौगुले") == "Subhash Chaugule"
    assert generator._applicant_name("Lakshmi <Devi> & Co") == "Lakshmi &lt;Devi&gt; &amp; Co"
    proposal = {"id": "11111111-2222-3333-4444-555555555555", "business_trade": "Dairy", "scheme_tier": "MICRO_FINANCE",
                "project_cost": 200000.0, "sanctioned_loan": 180000.0, "beneficiary_margin": 20000.0,
                "monthly_emi": 4000.0, "projected_dscr": None, "status": "DRAFT"}
    from pypdf import PdfReader
    import io
    pdf = generator.generate_dpr_pdf(proposal, {"id": "b", "profile": {"full_name": "ಬಸವರಾಜ ಪಾಟೀಲ"}})
    assert "Basavaraj Patil" in PdfReader(io.BytesIO(pdf)).pages[0].extract_text()
