"""Small talk: greetings, thanks and "how are you", answered without the model.

None of these needs a tool, but the tool brain sends the local model a few
thousand tokens of tool instructions first. Live (llama3.1:8b, 2026-12-25):
"How are you doing today?" took 34 seconds to answer, and 5 without the tools,
always with "I'm functioning within normal parameters". A few written replies
are quicker and better. Only jokes still go to the model.

Every sentence in the message has to be small talk. "Hi, open Safari" is not:
answering only the "Hi" would lose the request.
"""

from __future__ import annotations

import random
import re

_NAME = r"(?:rigel|regal|rigal)"
_WHEN = r"(?: (?:today|tonight|now|right now|this (?:morning|afternoon|evening)))?"
_WELL = r"(?:good|great|fine|well|okay|ok|all right|alright|not bad|doing (?:good|great|fine|well|okay|ok|all right))"

# When a message holds more than one kind, the first in this list is answered.
_KINDS = {
    "joke": r"tell me (?:a|another) joke",
    "who": r"who are you|what(?:'s| is) your name",
    "how": rf"how are you(?: doing| feeling)?{_WHEN}|how(?:'s| is) it going{_WHEN}|how(?:'s| is) your day(?: going)?|"
           r"how have you been|what(?:'s| is) up",
    "thanks": r"thanks|thank you|thanks (?:a lot|so much|again)|thank you (?:very much|so much|again)",
    "night": r"good night",
    "bye": r"bye|goodbye|see you(?: later| soon| tomorrow)?|talk to you later",
    "well": rf"(?:i'm|i am) {_WELL}{_WHEN}(?: thanks| thank you)?|{_WELL} (?:thanks|thank you)",
    "meet": r"nice to (?:meet|see|talk to) you",
    "morning": r"good morning",
    "afternoon": r"good afternoon",
    "evening": r"good evening",
    "hello": rf"hey|hi|hello|(?:hey|hi|hello) there|{_NAME}",
}
_LEAD = rf"(?:(?:hey|hi|hello|ok|okay|well|so|and) )*(?:{_NAME} )?"
_PHRASES = {kind: re.compile(rf"{_LEAD}(?:{words})(?: {_NAME})?", re.I) for kind, words in _KINDS.items()}

# No questions back: answering one would take the wake phrase again.
_REPLIES = {
    "who": ("I'm Rigel. I look after things on this Mac, and I try to be decent company.",
            "Rigel. I open things, find things and answer things."),
    "how": ("Doing well, thanks. Ready when you are.",
            "Can't complain. Nobody would listen if I did.",
            "Pretty good. It's been a quiet moment, and I don't mind those.",
            "All good here, thanks for asking.",
            "Good, thanks. Better for the company."),
    "thanks": ("You're welcome.", "Any time.", "Happy to help.", "Glad that helped.", "No trouble at all."),
    "night": ("Good night. Sleep well.", "Good night. I'll be here.", "Night. Go easy on the screens."),
    "bye": ("See you later.", "Bye for now.", "Talk soon.", "Take care."),
    "well": ("Good to hear.", "Glad to hear it.", "Excellent. Let's keep it that way."),
    "meet": ("You too.", "Likewise."),
    "morning": ("Good morning.", "Morning. Ready when you are.", "Good morning. Coffee first, I assume."),
    "afternoon": ("Good afternoon.", "Afternoon. Ready when you are."),
    "evening": ("Good evening.", "Evening. Ready when you are."),
    "hello": ("Hello.", "Hi there.", "Hey. Good to hear you.", "Hello. Ready when you are."),
}

INSTRUCTIONS = (
    " This message is small talk. Reply the way a friendly colleague would, in one or two short "
    "sentences that sound natural spoken aloud. There are no commands in it."
)


_last: dict[str, str] = {}


def _kinds(text: str) -> set[str] | None:
    """The kinds of small talk in the message, or None if any of it is something else."""
    sentences = [re.sub(r"[\s,]+", " ", s.replace("\u2019", "'")).strip() for s in re.split(r"[.!?\u2026]+", text)]
    found = set()
    for sentence in filter(None, sentences):
        kind = next((k for k, phrase in _PHRASES.items() if phrase.fullmatch(sentence)), None)
        if kind is None:
            return None
        found.add(kind)
    return found or None


def is_small_talk(text: str) -> bool:
    return _kinds(text) is not None


def reply(text: str) -> str | None:
    """A written reply, never the same one twice running. None if the model should answer."""
    found = _kinds(text)
    if not found or "joke" in found:
        return None
    kind = next(k for k in _KINDS if k in found)
    _last[kind] = random.choice([r for r in _REPLIES[kind] if r != _last.get(kind)])
    return _last[kind]
