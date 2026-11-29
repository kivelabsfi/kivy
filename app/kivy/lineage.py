"""Whose program a refused one is a newer version of: a protocol that just updated its contracts (Sui GraphQL packageVersions, cached).

On 2026-11-26 NAVI published new versions of its lending core, oracle and vaults; for ~1h46m Kivy's allowlist refused every NAVI plan
with "a program Kivy hasn't verified (0xb3e30ea2…::incentive_v3)": a hex id that sounds like danger, no name, no next step. The
refusal stays exactly as it is (a person checks every new version before Kivy uses it — 2026-10-28); this only finds the words:
when every refused program is a newer version of one on Kivy's list, the answer says that protocol has just updated its contracts.
Decided after the refusal, so the refusal never depends on it; any doubt (not readable, an older version, a program of no listed
lineage) keeps the old words.
"""
# How it runs: imported by kivy/paused.py (unlisted(), from finish_build in server.py). One GraphQL read per refused program, kept
# for the life of the process (a package's lineage never changes; at most 500 kept). Tests: tests/test_pauseops_20261126.py.
import json

from .policy import KIVY_PKGS_FILE, kivy_pkgs, normaddr

WAIT = 4                                             # seconds: the refusal is already decided, its words never hold it long
_MEMO = {}
# a listed program's protocol, by the first words of its allowlist note (kivy_pkgs.json "names"): the protocols whose plans Kivy builds
PREFIX = (('NAVI ', 'navi'), ('Suilend ', 'suilend'), ('Aftermath perps', 'aftermath'))


def _names():
    try:
        return json.loads(KIVY_PKGS_FILE.read_text()).get('names') or {}
    except Exception:
        return {}


def protocol_of(pkg, names=None):
    """'navi' / 'suilend' / 'aftermath' for a listed program by its allowlist note, else None."""
    note = str({normaddr(k): v for k, v in (names if names is not None else _names()).items()}.get(normaddr(pkg)) or '')
    return next((p for pre, p in PREFIX if note.startswith(pre)), None)


def _versions(pkg):
    """[(address, version)] of every version in pkg's lineage (Sui GraphQL); raises when it can't be read."""
    from .chainreads import gql                       # lending -> chainreads -> … : read at call time, as the other readers do
    d = gql('query($a: SuiAddress!) { packageVersions(address: $a, last: 50) { nodes { address version } } }', {'a': pkg}, timeout=WAIT)
    return [(normaddr(n['address']), int(n['version'])) for n in ((d.get('packageVersions') or {}).get('nodes') or [])]


def upgrade_of(pkg, read=None):
    """The protocol whose listed program `pkg` is a NEWER version of (the protocol updated its contracts, Kivy hasn't checked the new
    code yet); None for anything else — a program of no listed lineage, an older version, or a lineage that can't be read."""
    pkg = normaddr(pkg)
    if pkg in _MEMO:
        return _MEMO[pkg]
    try:
        nodes = (read or _versions)(pkg)
    except Exception:
        return None                                   # not kept: the next refusal asks again
    allow = kivy_pkgs()
    mine = next((v for a, v in nodes if a == pkg), None)
    listed = [(v, a) for a, v in nodes if a in allow]
    proto = protocol_of(max(listed)[1]) if mine is not None and listed and mine > max(listed)[0] else None
    if len(_MEMO) > 500:
        _MEMO.clear()
    _MEMO[pkg] = proto
    return proto
