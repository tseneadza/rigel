"""Small talk: greetings, thanks and "how are you".

None of these needs a tool, but the tool brain sends the local model a few
thousand tokens of tool instructions first. Live (llama3.1:8b, 2026-12-25):
"How are you doing today?" took 34 seconds to answer. These go to the plain
brain instead.

Every sentence in the message has to be small talk. "Hi, open Safari" is not:
sending a real request here would leave it without its tools.
"""

from __future__ import annotations

import re

_NAME = r"(?:rigel|regal|rigal)"
_WHEN = r"(?: (?:today|tonight|now|right now|this (?:morning|afternoon|evening)))?"
_PHRASES = re.compile(
    rf"(?:(?:hey|hi|hello|ok|okay|well|so|and) )*(?:{_NAME} )?(?:"
    rf"hey|hi|hello|(?:hey|hi|hello) there|{_NAME}|good (?:morning|afternoon|evening|night)|"
    rf"how are you(?: doing| feeling)?{_WHEN}|how(?:'s| is) it going{_WHEN}|how(?:'s| is) your day(?: going)?|"
    r"how have you been|what(?:'s| is) up|"
    r"thanks|thank you|thanks (?:a lot|so much|again)|thank you (?:very much|so much|again)|"
    r"nice to (?:meet|see|talk to) you|who are you|what(?:'s| is) your name|tell me (?:a|another) joke|"
    r"bye|goodbye|see you(?: later| soon| tomorrow)?|talk to you later"
    rf")(?: {_NAME})?", re.I)

INSTRUCTIONS = (
    " This message is small talk. Reply the way a friendly colleague would, in one or two short "
    "sentences that sound natural spoken aloud. There are no commands in it."
)


def is_small_talk(text: str) -> bool:
    sentences = [re.sub(r"[\s,]+", " ", s.replace("\u2019", "'")).strip() for s in re.split(r"[.!?\u2026]+", text)]
    sentences = [s for s in sentences if s]
    return bool(sentences) and all(_PHRASES.fullmatch(s) for s in sentences)
