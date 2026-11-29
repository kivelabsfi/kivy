"""Where Kivy's server finds things: paths, addresses and the release id, in one place (architecture programme phase 0,
2026-11-14). Every value comes from the environment, with today's live values as defaults, so a staging twin can run
the same code on other ports with its own data folder.

  KIVY_DATA         the service's one writable folder (default: data/ next to server.py; inside a release /opt/kivy/data, or
                    a temp folder for a root process — never a folder inside the release)
  KIVY_PORT         the site's port (8772)
  KIVY_BUILDER_URL  the builder, kivy-lend (http://127.0.0.1:8799)
  KIVY_GATEWAY_URL  the chain gateway, kivy-chain (http://127.0.0.1:8798)
  KIVY_PAUSE_FILE   the pause switch (default: PAUSED next to the data folder = /opt/kivy/PAUSED; root-only)
  KIVY_DIARY        Kivy's own diary, which also holds transaction labels (/srv/kivy/diary.md)
  KIVY_LEDGER_READS '0' = transaction labels are read from the diary, not from ledger.db (kivy/ledger.py)
  KIVY_HOME         where brain.py and knowledge/ are (default: the folder above site/ when it holds brain.py;
                    ignored inside a release, which always uses its own)
  KIVY_STAGE        'live' or 'staging' (shown on /health and in log lines)
The release id comes from the RELEASE file a release build writes (tools/release.py); 'none' when there is none.
Live's defaults are for the services: a test or typed-in code run by hand as root that names no target is refused (_unmarked).
"""
# How it runs: imported by site/server.py, accounts.py, metrics.py and shadow.py inside kivy-site; nothing runs on its own. On
# import it stops (exit 2) a root process run by hand that would take live's builder and diary without naming a target.
import json
import os
import sys
from pathlib import Path

SITE = Path(__file__).resolve().parent.parent          # site folder: server.py, the page, static/
ROOT = SITE.parent                                     # a release or the repo: site/ brain.py knowledge/ builder/
IN_RELEASE = (ROOT / 'RELEASE').exists()               # a release always uses its own brain.py and knowledge/
HOME = (ROOT if IN_RELEASE else Path(os.environ.get('KIVY_HOME') or (ROOT if (ROOT / 'brain.py').exists() else '/srv/kivy'))).resolve()
# inside a release the code's own folder holds no data: anything importing it (tools, the Walrus exporter, tests) gets the live
# data folder unless KIVY_DATA says otherwise (the Walrus export broke on this for 7 minutes after the 2026-11-14 cutover)
# ... but never for a ROOT process without KIVY_DATA (tests, tools run by hand): a root-owned -wal/-shm file once locked the
# service out of its own database (2026-11-11). Services set KIVY_DATA; the Walrus saver runs as kivy.
# ... and never a folder INSIDE the release either: the gate's test run wrote intents.db, metrics.db, tokens … into every release
# it tested (review scan 2026-11-15 A1; releases are never edited). Such a root process gets its own temp folder, removed at exit
# (tests/run_noai.sh sets one KIVY_DATA for a whole run, so its processes share it).
def _data():
    if os.environ.get('KIVY_DATA'):
        return Path(os.environ['KIVY_DATA'])
    if not (ROOT / 'RELEASE').exists():
        return SITE / 'data'
    if os.geteuid() != 0:
        return Path('/opt/kivy/data')
    import atexit
    import shutil
    import tempfile
    tmp = tempfile.mkdtemp(prefix='kivy-data-')
    atexit.register(shutil.rmtree, tmp, True)
    return Path(tmp)


# 2026-11-27, decision 3 ("unmarked root imports are refused loudly"): the defaults below are live Kivy's builder (:8799) and
# its diary, so a root process run by hand that names no target would use live silently — a new test that does not import
# tests/kivy_target.py yet, an old probe recipe (cd /opt/kivy && python3 -c 'import server'). It is refused instead. Who: root,
# not a systemd service (the services are units and never root anyway), and run by hand — a file under a tests/ folder, or code
# typed in (python3 -c, a heredoc, the prompt). Tools, cron jobs and harnesses are other files: they keep the defaults, as before
# (the broader rule for every root process is the owner's call). A target: KIVY_BUILDER_URL and KIVY_DIARY (tests/kivy_target.py sets
# both: the staging twin; a copy sets its own), or KIVY_TARGET=live, live on purpose.
def _unmarked(env, euid, argv0):
    """Why this process may not take live's defaults ('' = it may). argv0: sys.argv[0], or None when there is none."""
    if euid != 0 or env.get('INVOCATION_ID') or (env.get('KIVY_TARGET') or '').strip().lower() == 'live' or argv0 is None:
        return ''
    gone = [k for k in ('KIVY_BUILDER_URL', 'KIVY_DIARY') if not env.get(k)]
    if not gone:
        return ''
    if argv0 in ('', '-', '-c'):
        who = 'code typed in (python3 -c, a heredoc, the prompt)'
    elif 'tests' in Path(os.path.abspath(argv0)).parts:
        who = argv0
    else:
        return ''
    live = ' and '.join(w for k, w in (('KIVY_BUILDER_URL', 'builder (:8799)'), ('KIVY_DIARY', 'diary')) if k in gone)
    return '%s imports Kivy\'s code as root with no %s set, so it would use LIVE Kivy\'s %s' % (who, ' or '.join(gone), live)


_why = _unmarked(os.environ, os.geteuid() if hasattr(os, 'geteuid') else -1, sys.argv[0] if getattr(sys, 'argv', None) else None)
if _why:
    print('  %s.' % _why, file=sys.stderr)
    print('  A test or a probe: import tests/kivy_target.py first (the staging twin, a temp diary). A copy: set KIVY_BUILDER_URL '
          '(eval "$(python3 tests/kivy_target.py --sh)" gives the staging twin\'s) and KIVY_DIARY=<a temp file>. Live itself, on '
          'purpose: KIVY_TARGET=live.', file=sys.stderr)
    print('REFUSED: this would use live Kivy, which real users share (test runs stay off live, 2026-11-27)', file=sys.stderr, flush=True)
    raise SystemExit(2)

DATA = _data()
PORT = int(os.environ.get('KIVY_PORT') or 8772)
BUILDER = (os.environ.get('KIVY_BUILDER_URL') or 'http://127.0.0.1:8799').rstrip('/')
GATEWAY = (os.environ.get('KIVY_GATEWAY_URL') or 'http://127.0.0.1:8798').rstrip('/')
PAUSE_FILE = Path(os.environ.get('KIVY_PAUSE_FILE') or DATA.parent / 'PAUSED')
DIARY = Path(os.environ.get('KIVY_DIARY') or '/srv/kivy/diary.md')
STAGE = os.environ.get('KIVY_STAGE') or 'live'
# No provider key reaches the site any more: tatum.key was its only one, and Tatum was removed (2026-11-27, decision 6).
# The chain providers' keys go only to the builder and the chain gateway (builder/chain.ts, systemd LoadCredential).


def _release():
    for f in (ROOT / 'RELEASE', SITE / 'RELEASE'):
        try:
            return json.loads(f.read_text())
        except Exception:
            pass
    return {'id': 'none'}


RELEASE = _release()
RELEASE_ID = str(RELEASE.get('id') or 'none')
