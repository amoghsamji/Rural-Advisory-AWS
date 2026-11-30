"""Voice replies: the welcome is always spoken; after a voice note, every later reply is spoken too (until /start)."""
import uuid
from unittest.mock import patch

from app.dialogue.conversation_state import process_user_query


def _phone():
    return "91" + str(uuid.uuid4().int)[:10]


def test_welcome_after_language_choice_is_spoken():
    phone = _phone()
    with patch("app.dialogue.conversation_state.send_channel_voice") as voice:
        process_user_query(phone, "/start")
        assert voice.call_count == 0, "the multilingual language menu is text only"
        process_user_query(phone, "2")  # Hindi, chosen by tapping / typing
        assert voice.call_count == 1, "the welcome in the chosen language is read out"


def test_voice_note_turns_on_spoken_replies_for_later_text_turns():
    phone = _phone()
    with patch("app.dialogue.conversation_state.send_channel_voice") as voice:
        process_user_query(phone, "/start")
        process_user_query(phone, "1")  # English: welcome is spoken
        after_welcome = voice.call_count
        process_user_query(phone, "I want to start a two cow dairy in Belagavi for 2.29 lakh")
        assert voice.call_count == after_welcome, "typed answers get text replies until the user sends voice"

        process_user_query(phone, "Lakshmi, 32, woman, OBC", from_voice=True)
        after_voice_note = voice.call_count
        assert after_voice_note > after_welcome, "a voice note gets a spoken reply"

        process_user_query(phone, "village, income 2 lakh, own money 20 thousand")  # typed follow-up
        assert voice.call_count > after_voice_note, "replies stay spoken after the user has used voice"


def test_start_resets_voice_mode():
    phone = _phone()
    with patch("app.dialogue.conversation_state.send_channel_voice") as voice:
        process_user_query(phone, "/start")
        process_user_query(phone, "1")
        process_user_query(phone, "I want to start a dairy in Belagavi for 2 lakh", from_voice=True)
        process_user_query(phone, "/start")
        process_user_query(phone, "1")  # welcome spoken again
        before = voice.call_count
        process_user_query(phone, "I want to start a dairy in Belagavi for 2 lakh")
        assert voice.call_count == before, "a fresh conversation answers typed messages in text"
