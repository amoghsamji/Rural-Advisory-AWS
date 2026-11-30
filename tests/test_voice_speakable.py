"""Voice replies must not read emoji, symbols or markdown aloud."""
from app.voice.voice_service import speakable_text, synthesize_speech


def test_emoji_and_markdown_removed_from_english():
    text = "👤 *Please tell me about yourself:*\n1. Your full name\n✅ If everything is correct, say *YES*."
    assert speakable_text(text) == "Please tell me about yourself: 1. Your full name If everything is correct, say YES."


def test_compound_emoji_and_variation_selectors_removed():
    # 🏘️ = U+1F3D8 + U+FE0F, ✏️ = U+270F + U+FE0F, 🙋‍♀️ uses a zero-width joiner sequence
    assert speakable_text("🏘️ Village ✏️ edit 🙋‍♀️ ok") == "Village edit ok"


def test_hindi_text_and_rupee_kept():
    text = "💰 *परियोजना की कुल लागत* ₹2,29,000 है। 📌"
    assert speakable_text(text) == "परियोजना की कुल लागत ₹2,29,000 है।"


def test_kannada_zero_width_non_joiner_kept():
    # ಆಧಾರ್‌ನಲ್ಲಿ contains U+200C, which Kannada spelling needs
    word = "ಆಧಾರ್‌ನಲ್ಲಿ"
    assert speakable_text(f"📍 {word}") == word


def test_arrows_and_box_drawing_removed():
    assert speakable_text("━━━━\nLoan → ₹2,06,100 ↓") == "Loan ₹2,06,100"


def test_only_emoji_produces_no_audio():
    assert speakable_text("✅ 📄 🎉") == ""
    assert synthesize_speech("✅ 📄 🎉", target_language="english") is None
