"""Chat formatting and question detection for Telegram / WhatsApp replies."""
import uuid
from unittest.mock import patch

from app.db import crud
from app.db.session import SessionLocal
from app.dialogue.chat_format import to_chat_markdown
from app.dialogue.conversation_state import _looks_like_question, process_telegram_query


def test_standard_markdown_becomes_chat_markdown():
    llm = "## अगला कदम\n**1. लागत:**\n*   **जर्सी गाय:** ₹2,05,000\n- HF गाय: ₹2,29,000\n    * shed included"
    assert to_chat_markdown(llm) == "*अगला कदम*\n*1. लागत:*\n• *जर्सी गाय:* ₹2,05,000\n• HF गाय: ₹2,29,000\n   • shed included"


def test_existing_chat_markdown_is_left_alone():
    msg = "👤 *कृपया अपने बारे में बताएं:*\n1. आपका पूरा नाम\n• लिंग: महिला\n_Source: PMEGP_"
    assert to_chat_markdown(msg) == msg


def test_unpaired_asterisk_is_dropped():
    assert to_chat_markdown("Cost *₹2,29,000 and *subsidy*") == "Cost ₹2,29,000 and subsidy"


def test_hindi_statement_with_ka_is_not_a_question():
    assert not _looks_like_question("मैं 2 गायों का डेरी फार्म स्टार्ट करना चाहता हूँ।")
    assert not _looks_like_question("I want to show my dairy plan on WhatsApp")


def test_real_questions_are_detected():
    for q in ("डेयरी के लिए कितनी सब्सिडी मिलेगी?", "मुझे लोन कैसे मिलेगा", "what is PMEGP", "ಸಬ್ಸಿಡಿ ಏನು", "లోన్ ఎలా వస్తుంది", "कर्ज कसे मिळेल"):
        assert _looks_like_question(q), q


def test_hindi_voice_note_starts_intake_not_free_form_answer():
    chat_id = str(uuid.uuid4().int)[:9]
    sent = []
    with patch("app.dialogue.conversation_state.send_telegram_text", side_effect=lambda cid, text, **kw: sent.append(text)):
        process_telegram_query(chat_id, "/start")
        process_telegram_query(chat_id, "2. हिंदी (Hindi)")
        process_telegram_query(
            chat_id,
            "मेरा नाम प्रणव चौगुले है। मैं बेलगावी से हूँ। मैं 2 गायों का डेरी फार्म स्टार्ट करना चाहता हूँ। "
            "मैं अपनी जेब से 50,000 रुपये तक लगा सकता हूँ।",
            from_voice=True,
        )
    db = SessionLocal()
    try:
        ctx = crud.get_or_create_telegram_beneficiary(db, chat_id).conversation_context or {}
    finally:
        db.close()
    assert ctx.get("district") == "Belagavi"
    assert ctx.get("pending_field"), "the bot should be asking for the next missing detail"
    assert all("**" not in m for m in sent)
