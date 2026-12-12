"""What a message says just before a spot, read in constant time (2026-12-04).

A reader that checks each amount word ("max", "all", a number) against the words in front of it searched the WHOLE text before
the word with a pattern anchored at its end (r'\\bsend\\s+$' on text[:i]): one scan of the text per word, so a 2,000-character
"send usdc to bob.sui, max max … max 10" kept the send reader busy ~56 s of CPU (live 7cfb1ea6b1, 2026-12-04). ends_at() gives the
very same answer by searching only the last stretch of the text: a match can hold only a few characters that are not whitespace.
"""
# How it runs: imported by the amount readers (kivy/amounts.py amounts, kivy/situations.py amount_words). Pure text work, no state.
# Tested by tests/test_slowreader_20261204.py (same answer as the whole-text search, and the timings).


def ends_at(rx, text, end, most=40):
    """rx.search(text[:end]) for a compiled pattern anchored at the end ($) — the same match, with positions in text — reading only
    the end of the text. `most`: the most characters that are not whitespace a match of rx can hold (the default fits a verb or a
    coin word and the small words around it; a pattern that can hold more must pass its own). Why it is the same: no match can
    start before `lo` while text[lo:end] holds more than `most` characters that are not whitespace, and pos/endpos keep what the
    pattern sees around them (\\b and look-behinds read the character before lo; $ matches at end, or before a newline there).
    Whitespace runs of any length are walked over (a masked name or address is a run of spaces)."""
    lo, seen = end, 0
    while lo > 0 and seen <= most:
        lo -= 1
        seen += not text[lo].isspace()
    return rx.search(text, lo, end)
