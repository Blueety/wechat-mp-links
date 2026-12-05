#!/usr/bin/env python3
"""Verify extracted links resolve to a real article page.

A live article answers with `js_content` and a matching `msg_title`; a dead or
gated link answers with the 环境异常 captcha page (~18 KB, no js_content).

Usage:
    python verify.py links.jsonl --sample 20
    python verify.py links.jsonl --all
"""
from __future__ import annotations

import argparse
import json
import random
import re
import sys
import time
import urllib.request

UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36')


def squash(text):
    return re.sub(r'\s+', '', text or '')


def fetch(url, timeout=30):
    req = urllib.request.Request(url, headers={'User-Agent': UA})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode('utf-8', 'ignore')


def check(url, title=None):
    body = fetch(url)
    live = 'js_content' in body
    m = re.search(r'msg_title\s*=\s*[\'"]([^\'"]+)', body)
    page_title = m.group(1) if m else None
    title_ok = None
    if title and page_title:
        title_ok = squash(title) == squash(page_title)
    return live, title_ok, page_title


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('file')
    ap.add_argument('--sample', type=int, default=0, help='random N rows')
    ap.add_argument('--all', action='store_true')
    ap.add_argument('--sleep', type=float, default=0.4)
    ap.add_argument('--seed', type=int, default=0)
    args = ap.parse_args(argv)

    rows = [json.loads(l) for l in open(args.file, encoding='utf-8') if l.strip()]
    if args.all or not args.sample:
        picked = rows
    else:
        random.seed(args.seed)
        picked = random.sample(rows, min(args.sample, len(rows)))

    ok = bad = 0
    for r in picked:
        try:
            live, title_ok, page_title = check(r['url'], r.get('title'))
            good = live and (title_ok is not False)
            print(('OK  ' if good else 'BAD '), r.get('i'), (r.get('title') or '')[:24],
                  'live' if live else 'no-article', 'title=%r' % (page_title,), flush=True)
            ok += 1 if good else 0
            bad += 0 if good else 1
        except Exception as exc:  # network / HTTP errors
            print('ERR ', r.get('i'), type(exc).__name__, str(exc)[:60], flush=True)
            bad += 1
        time.sleep(args.sleep)
    print('verified ok %d, bad %d, total %d' % (ok, bad, len(picked)), flush=True)
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
