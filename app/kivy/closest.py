"""difflib.get_close_matches, remembered (2026-12-04).

The typo readers look up every unknown word against a word list ("sned" -> send), and several readers read the same message, so a
2,000-character run of one typo made ~7,800 lookups (~1.5 s of CPU). The answer depends only on the word, the list, n and cutoff, so
it is remembered: the same answer, once per word and list.
"""
# How it runs: called in place of difflib.get_close_matches by kivy/intent.py (intent_parse, near_english, other_unknown), chains.py
# (fix_chain_typos), lentsend.py, sends.py, stepgaps.py, marketask.py and marketnames.py (their typo lookups). A bounded cache (LRU of
# 2,048 answers, thread-safe); a word list is kept once in a 64-list LRU (cache keys share it); words over 40 characters are not remembered.
# Tested by tests/test_slowreader_20261204.py (the same answers as difflib, and the timings).
import collections
import difflib
import functools
import threading

_LISTS = collections.OrderedDict()                  # a word list -> the one tuple every cache key holds (LRU, 64 lists)
_LOCK = threading.Lock()


@functools.lru_cache(maxsize=2048)
def _close(word, words, n, cutoff):
    return tuple(difflib.get_close_matches(word, words, n=n, cutoff=cutoff))


def close_matches(word, possibilities, n=3, cutoff=0.6):
    """The same list difflib.get_close_matches(word, possibilities, n, cutoff) returns."""
    if len(word) > 40:                               # a long junk word is not worth remembering (review 2026-12-04: memory)
        return difflib.get_close_matches(word, possibilities, n=n, cutoff=cutoff)
    t = tuple(possibilities)
    with _LOCK:                                      # an LRU of lists, so a client-sent list can never fill it for good
        t = _LISTS.setdefault(t, t)
        _LISTS.move_to_end(t)
        if len(_LISTS) > 64:
            _LISTS.popitem(last=False)
    return list(_close(word, t, n, cutoff))
