"""Message formatting for Telegram (legacy Markdown) and WhatsApp, which both use *bold* and _italic_.

LLM answers arrive in standard Markdown (**bold**, "* " bullets, "## headings"). Telegram's legacy Markdown
shows those markers literally, and an unbalanced marker makes Telegram reject the formatting entirely,
so the user sees raw asterisks. Everything sent to a chat goes through to_chat_markdown first.
"""
import re

_HEADING = re.compile(r"^\s{0,3}#{1,6}\s+(.*?)\s*#*\s*$")
_BULLET = re.compile(r"^(\s*)[*\-+]\s+(.*)$")
_BOLD = re.compile(r"\*{2,3}(.+?)\*{2,3}")
_UNDER_BOLD = re.compile(r"__(.+?)__")


def to_chat_markdown(text: str) -> str:
    if not text:
        return text
    out = []
    for line in text.split("\n"):
        h = _HEADING.match(line)
        if h:
            line = f"*{h.group(1).strip().strip('*').strip()}*"
        else:
            b = _BULLET.match(line)
            if b:
                indent = "   " if len(b.group(1).replace("\t", "    ")) >= 2 else ""
                line = f"{indent}• {b.group(2)}"
        line = _BOLD.sub(r"*\1*", line)
        line = _UNDER_BOLD.sub(r"*\1*", line)
        out.append(line)
    result = "\n".join(out)
    # An odd number of asterisks cannot be paired: drop them rather than show raw markers
    if result.count("*") % 2:
        result = result.replace("*", "")
    return result
