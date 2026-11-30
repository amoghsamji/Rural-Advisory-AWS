"""Once a user sends a voice note, later replies in that conversation are spoken too (until /start)."""
import uuid
from unittest.mock import patch

from app.dialogue.conversation_state import process_user_query


def _phone():
    return "91" + str(uuid.uuid4().int)[:10]


def test_voice_note_turns_on_spoken_replies_for_later_text_turns():
    phone = _phone()
    with patch("app.dialogue.conversation_state.send_channel_voice") as voice:
        process_user_query(phone, "/start")
        process_user_query(phone, "1")  # English
        assert voice.call_count == 0, "typed messages alone get text replies only"

        process_user_query(phone, "I want to start a two cow dairy in Belagavi for 2.29 lakh", from_voice=True)
        after_voice_note = voice.call_count
        assert after_voice_note >= 1, "a voice note gets a spoken reply"

        process_user_query(phone, "Lakshmi, 32, woman, OBC")  # typed follow-up
        assert voice.call_count > after_voice_note, "replies stay spoken after the user has used voice"


def test_start_resets_voice_mode():
    phone = _phone()
    with patch("app.dialogue.conversation_state.send_channel_voice") as voice:
        process_user_query(phone, "/start")
        process_user_query(phone, "1")
        process_user_query(phone, "I want to start a dairy in Belagavi for 2 lakh", from_voice=True)
        process_user_query(phone, "/start")
        before = voice.call_count
        process_user_query(phone, "1")
        process_user_query(phone, "I want to start a dairy in Belagavi for 2 lakh")
        assert voice.call_count == before, "a fresh conversation starts in text mode"
