"""Clean ASRS narrative text, so every script prepares it the same way."""

import re

# ASRS blanks out names, airports and registrations with runs of z or x,
# numbered when one report hides several of them: zzz, zzz1, xx, zzzzz2 and so
# on, 67 different spellings across these two years. "zzz" alone is in half of
# all narratives, and the first model ranked it the second strongest word for
# Aircraft, so it was learning how reports are redacted. A pattern removes
# every spelling, including ones a later export might invent, which a fixed
# list of stop words could not.
REDACTION_PATTERN = re.compile(r"\b[zx]+[0-9]*\b", re.IGNORECASE)


def remove_redaction_tokens(narrative):
    """Lowercase a narrative and drop ASRS's redaction placeholders.

    This runs before the text is split into words, so the placeholders leave
    no trace in the single words or the word pairs.
    """
    return REDACTION_PATTERN.sub(" ", narrative.lower())
