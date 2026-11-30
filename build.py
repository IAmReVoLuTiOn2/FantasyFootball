"""Build the league network site.

    python build.py            fetch your league from ESPN (config.json), then build the site
    python build.py --offline  rebuild from the last download without contacting ESPN
    python build.py --sample   build with a made-up sample league
    add --open to open the site in your browser when done
"""
import argparse
import json
import os
import pathlib
import sys
import webbrowser

from ffl import espn, sample, site

ROOT = os.path.dirname(os.path.abspath(__file__))
RAW_DIR = os.path.join(ROOT, 'data', 'raw')
OUT_DIR = os.path.join(ROOT, 'site')
CONFIG = os.path.join(ROOT, 'config.json')


def main():
    ap = argparse.ArgumentParser(description='Build the fantasy league network site.')
    ap.add_argument('--sample', action='store_true', help='use a made-up sample league')
    ap.add_argument('--offline', action='store_true', help="don't contact ESPN; use the last download")
    ap.add_argument('--open', action='store_true', help='open the site when done')
    args = ap.parse_args()

    try:
        if args.sample:
            raws, is_sample = sample.generate(), True
        else:
            if not args.offline:
                if not os.path.exists(CONFIG):
                    print('No config.json yet. Copy config.example.json to config.json and fill it in '
                          '(see README.md), or run:  python build.py --sample')
                    return 1
                with open(CONFIG, encoding='utf-8-sig') as fh:
                    cfg = json.load(fh)
                espn.fetch_league(cfg, RAW_DIR)
            raws, is_sample = espn.load_raw(RAW_DIR), False
            if not raws:
                print('No downloaded league data found. Run without --offline first.')
                return 1
        league = espn.build_league(raws, sample=is_sample)
    except espn.FetchError as e:
        print(f'Error: {e}')
        return 1

    index = site.build(league, OUT_DIR)
    print(f'Done. Open {index}')
    if args.open:
        webbrowser.open(pathlib.Path(index).as_uri())
    return 0


if __name__ == '__main__':
    sys.exit(main())
