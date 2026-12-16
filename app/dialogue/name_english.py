"""
Applicant names in English letters.

Applicants often type or say their name in their own script (सुभाष चौगुले, ಬಸವರಾಜ ಪಾಟೀಲ, శ్రీనివాస్ రెడ్డి).
The DPR and the officer portal always show the name in English letters. The name is converted when it is
captured, so the bot reads the English spelling back and the applicant confirms or corrects it.

The language model gives the usual spelling ("Reddy", "Chougule"); its answer is accepted only if it is a
plain English-letter name with the same number of words. Otherwise a built-in letter-by-letter converter
for Devanagari (Hindi, Marathi), Kannada and Telugu is used, so a name is never lost.
"""
import logging
import re
from typing import Optional

logger = logging.getLogger("name_english")

# Devanagari, Kannada and Telugu share the same layout inside their Unicode blocks (ISCII order), so one
# table indexed by the offset from the block start converts all three.
_BLOCKS = (0x0900, 0x0C80, 0x0C00)
_VOWELS = {0x05: "a", 0x06: "a", 0x07: "i", 0x08: "i", 0x09: "u", 0x0A: "u", 0x0B: "ru", 0x0E: "e", 0x0F: "e",
           0x10: "ai", 0x12: "o", 0x13: "o", 0x14: "au"}
_CONSONANTS = {0x15: "k", 0x16: "kh", 0x17: "g", 0x18: "gh", 0x19: "n", 0x1A: "ch", 0x1B: "chh", 0x1C: "j",
               0x1D: "jh", 0x1E: "n", 0x1F: "t", 0x20: "th", 0x21: "d", 0x22: "dh", 0x23: "n", 0x24: "t",
               0x25: "th", 0x26: "d", 0x27: "dh", 0x28: "n", 0x2A: "p", 0x2B: "ph", 0x2C: "b", 0x2D: "bh",
               0x2E: "m", 0x2F: "y", 0x30: "r", 0x31: "r", 0x32: "l", 0x33: "l", 0x34: "l", 0x35: "v",
               0x36: "sh", 0x37: "sh", 0x38: "s", 0x39: "h"}
_SIGNS = {0x3E: "a", 0x3F: "i", 0x40: "i", 0x41: "u", 0x42: "u", 0x43: "ru", 0x46: "e", 0x47: "e", 0x48: "ai",
          0x4A: "o", 0x4B: "o", 0x4C: "au"}
_VIRAMA, _NUKTA, _ANUSVARA, _CANDRABINDU, _VISARGA = 0x4D, 0x3C, 0x02, 0x01, 0x03

_ENGLISH_NAME = re.compile(r"^[A-Za-z][A-Za-z.' -]{0,79}$")


def _offset(ch: str) -> Optional[int]:
    cp = ord(ch)
    for start in _BLOCKS:
        if start <= cp < start + 0x80:
            return cp - start
    return None


def _word_by_rule(word: str) -> str:
    out, pending_a = [], False  # pending_a: a consonant is waiting for its inherent "a"
    for ch in word:
        off = _offset(ch)
        if off is None:
            if pending_a:
                out.append("a")
                pending_a = False
            if ch.isascii() and (ch.isalpha() or ch in ".'-"):
                out.append(ch)
            continue
        if off in _CONSONANTS:
            if pending_a:
                out.append("a")
            out.append(_CONSONANTS[off])
            pending_a = True
        elif off in _SIGNS:
            out.append(_SIGNS[off])
            pending_a = False
        elif off == _VIRAMA:
            pending_a = False
        elif off in _VOWELS:
            if pending_a:
                out.append("a")
            out.append(_VOWELS[off])
            pending_a = False
        elif off in (_ANUSVARA, _CANDRABINDU):
            if pending_a:
                out.append("a")
                pending_a = False
            out.append("n")
        elif off == _VISARGA:
            pending_a = False
            out.append("h")
        # nukta and other marks add nothing
    # A final inherent "a" is usually silent in names (Subhash, Basavaraj, Patil)
    text = "".join(out)
    text = re.sub(r"n(?=[pbm])", "m", text)  # anusvara before p/b/m sounds like m (Sampath)
    return text.capitalize()


def by_rule(name: str) -> str:
    return " ".join(w for w in (_word_by_rule(w) for w in name.split()) if w)


def _by_model(name: str) -> Optional[str]:
    try:
        from app.ai.llm_client import call_llm_chat
        reply = call_llm_chat([
            {"role": "system", "content": (
                "You write Indian personal names in English letters, spelled the way they are usually written "
                "in India (for example सुभाष चौगुले -> Subhash Chougule, ಬಸವರಾಜ ಪಾಟೀಲ -> Basavaraj Patil, "
                "శ్రీనివాస్ రెడ్డి -> Srinivas Reddy). Keep every word, in the same order. Reply with the name only.")},
            {"role": "user", "content": name},
        ], temperature=0.0, max_retries=1)
    except Exception as e:
        logger.warning(f"Name conversion by the language model failed: {e}")
        return None
    reply = (reply or "").strip().strip('"').strip()
    if _ENGLISH_NAME.match(reply) and len(reply.split()) == len(name.split()):
        return " ".join(w[:1].upper() + w[1:] for w in reply.split())
    return None


def to_english(name: Optional[str]) -> Optional[str]:
    """The name in English letters. Names already in English letters are returned unchanged."""
    if not name or name.isascii():
        return name
    english = _by_model(name) or by_rule(name)
    logger.info("Applicant name converted to English letters")
    return english or None
