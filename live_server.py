"""Live score watcher.

    python live_server.py              watch live: re-pulls ESPN at most once a minute while the page is open
    python live_server.py --offline    replay the last download (no ESPN calls), handy for testing

Serves the site at http://localhost:8765 (only reachable from this computer) and opens the Live page.
Press Ctrl+C in this window to stop.
"""
import argparse
import functools
import http.server
import json
import os
import pathlib
import sys
import threading
import time
import webbrowser

from ffl import espn, live, model, site

ROOT = os.path.dirname(os.path.abspath(__file__))
RAW_DIR = os.path.join(ROOT, 'data', 'raw')
SITE_DIR = os.path.join(ROOT, 'site')
CONFIG = os.path.join(ROOT, 'config.json')
REFRESH_SECONDS = 60


class LiveState:
    def __init__(self, offline):
        self.offline = offline
        self.lock = threading.Lock()
        self.payload = None
        self.fetched_at = 0.0
        self.error = None

    def get(self, force=False):
        with self.lock:
            stale = time.time() - self.fetched_at >= REFRESH_SECONDS
            if self.payload is None or stale or force:
                self._refresh()
            out = dict(self.payload or {})
            out['error'] = self.error
            out['next_refresh'] = max(0, int(self.fetched_at + REFRESH_SECONDS - time.time()))
            out['offline'] = self.offline
            return out

    def _refresh(self):
        try:
            if self.offline:
                raws = espn.load_raw(RAW_DIR)
                if not raws:
                    raise espn.FetchError('No downloaded data yet. Run update.bat once first.')
                raw = raws[max(raws)]
            else:
                cfg = espn.load_config(CONFIG)
                if cfg is None:
                    raise espn.FetchError('No config.json found.')
                raw = espn.fetch_current(cfg, RAW_DIR)
            for fn in (model.ratings, model.standings, model.simulate, model.clinch, model.power_rankings):
                fn.cache_clear()          # each refresh is a new season object; don't keep old ones around
            self.payload = live.payload(raw, espn.normalize(raw))
            self.error = None
        except Exception as e:            # keep serving the last good numbers
            self.error = str(e)
        self.fetched_at = time.time()


def make_handler(state):
    class Handler(http.server.SimpleHTTPRequestHandler):
        def do_GET(self):
            if self.path.startswith('/api/live'):
                body = json.dumps(state.get(force='force=1' in self.path)).encode('utf-8')
                self.send_response(200)
                self.send_header('Content-Type', 'application/json; charset=utf-8')
                self.send_header('Cache-Control', 'no-store')
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            return super().do_GET()

        def log_message(self, *args):
            pass

    return functools.partial(Handler, directory=SITE_DIR)


def main():
    ap = argparse.ArgumentParser(description='Live score watcher for the league site.')
    ap.add_argument('--offline', action='store_true', help='replay the last download instead of calling ESPN')
    ap.add_argument('--port', type=int, default=8765)
    ap.add_argument('--no-open', action='store_true', help="don't open the browser")
    args = ap.parse_args()

    if not args.offline and espn.load_config(CONFIG) is None:
        print('No config.json yet. See README.md.')
        return 1
    if not os.path.exists(os.path.join(SITE_DIR, 'live.html')):
        raws = espn.load_raw(RAW_DIR)
        if not raws:
            print('Run update.bat once first to download your league and build the site.')
            return 1
        site.build(espn.build_league(raws), SITE_DIR)

    state = LiveState(args.offline)
    print('Loading live scores...')
    first = state.get()
    if first.get('error'):
        print('Warning:', first['error'])
    server = http.server.ThreadingHTTPServer(('127.0.0.1', args.port), make_handler(state))
    url = f'http://localhost:{args.port}/live.html'
    print(f'Live watcher running at {url}  (Ctrl+C to stop)')
    if not args.no_open:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print('Stopped.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
