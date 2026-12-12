"""Where a name pattern may start, so a long run of name characters is read once (2026-12-04).

A pattern like [\\w-]+(?:\\.[\\w-]+)*\\.sui\\b, searched over "send 1111…1111 usdc to bob.sui", is tried again from every character of
the run, and each try walks to the run's end: 2,000 such characters took ~50 ms per call, and the readers make ~50 calls a message.
A start inside the run can only find what the run's own start finds (that start reads the same characters and then the same rest),
so these lookbehinds skip it — the matches stay exactly the same. The one exception is a place where the search itself restarts
inside a run: right after an earlier match that can end there (an 0x address before "-bob.sui"); after_hex lets a name start there.
"""
# How it runs: pieces of patterns, built once at import by kivy/patterns.py (NAME_SPAN_RE), kivy/amounts.py (RCPT_ALL_RE, the names
# entry of _NOT_AMOUNT) and kivy/lentsend.py (_RC). Pure text, no state, no kivy imports (a leaf: patterns and amounts import it).
# Tested by tests/test_slowreader_20261204.py (same matches as the old patterns, and the timings).


def after_hex(tail='', most=64):
    """Right after an "0x" address of 1 to `most` hex digits (or more than `most` digits), then `tail`: where a search restarts after
    an address's own match, so a name may start there. Fixed-width lookbehinds, one per length."""
    return '|'.join(['(?<=0x[0-9a-f]{%d}%s)' % (k, tail) for k in range(1, most + 1)] + ['(?<=[0-9a-f]{%d}%s)' % (most + 1, tail)])


def after_dash(edge, most=16):
    """For a name pattern that starts after (?<!edge) and reads [a-z0-9-]+: never right after a "-" when a start up to `most`
    characters back in the same run was allowed too ("a-a-a-…", "-----"). From there the pattern reads the same name, so the match
    is the same and the run is not re-walked from every dash. Put it after the pattern's own "@?"."""
    return ''.join('(?<!(?<!%s)[a-z0-9]{%d}-)' % (edge, k) for k in range(most))
