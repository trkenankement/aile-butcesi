"""QA wrapper: runs the unmodified server with 'today' read from a file (time travel). usage: run_at.py SRC CLOCKFILE [autoseconds]"""
import sys, os
from datetime import date
src, clockfile = sys.argv[1], sys.argv[2]
sys.path.insert(0, os.path.join(src, "app/src/server"))
import clock
def today():
    with open(clockfile) as f: return date.fromisoformat(f.read().strip())
clock.today = today
import server
if len(sys.argv) > 3: server.AUTO_INTEREST_CHECK_SECONDS = float(sys.argv[3])
import web
if os.environ.get("QUIET"): web.RequestHandler.log_message = lambda *a, **k: None
os.umask(0o077)
server.run()
