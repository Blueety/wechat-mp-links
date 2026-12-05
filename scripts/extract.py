#!/usr/bin/env python3
"""Batch-extract WeChat public-account share links from WeChat 4.x (Windows).

The page is driven through UI Automation only: click a card, click the active
tab's `...` -> `复制链接`, read the clipboard, close the tab. No injection, no
hook, no TLS interception.

Usage:
    python extract.py --out links.jsonl            # walk the whole list
    python extract.py --out links.jsonl --max 5    # smoke test
    python extract.py --out links.jsonl --resume   # continue an interrupted run
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time

from wxuia import Browser, align_cursor, norm_link, wait_for

ERROR_PAGE = '微信公众平台'  # captcha / deleted-article shell


def tail_titles(path, n=6):
    if not os.path.exists(path):
        return []
    try:
        lines = [l for l in open(path, encoding='utf-8') if l.strip()]
    except Exception:
        return []
    out = []
    for line in lines[-n:]:
        try:
            out.append(json.loads(line)['title'])
        except Exception:
            pass
    return out


def count_lines(path):
    if not os.path.exists(path):
        return 0
    try:
        return sum(1 for l in open(path, encoding='utf-8') if l.strip())
    except Exception:
        return 0


def process(br, rect, settle, retries=2):
    """Open one card, copy its link, close the tab. Returns (url, page_title)."""
    for _ in range(retries + 1):
        if len(br.tabs()) != 1:
            br.close_extra_tabs()
        before = br.doc_name()
        br.click(rect)
        if not wait_for(lambda: len(br.tabs()) >= 2, 8):
            br.close_extra_tabs()
            continue
        doc = wait_for(lambda: (lambda d: d if d and d != before else None)(br.doc_name()),
                       10, 0.15)
        if doc == ERROR_PAGE:
            doc = wait_for(lambda: (lambda d: d if d and d != ERROR_PAGE else None)(br.doc_name()),
                           3, 0.2)
        time.sleep(settle)          # let the URL settle to its canonical form
        raw = br.copy_link()
        br.close_tab()
        br.close_extra_tabs()
        if raw:
            return norm_link(raw), doc or ''
        time.sleep(0.3)
    return None, None


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--out', default='links.jsonl', help='JSONL output (append)')
    ap.add_argument('--max', type=int, default=0, help='stop after N new links (0 = all)')
    ap.add_argument('--settle', type=float, default=1.3,
                    help='seconds to wait after a page opens before copying')
    ap.add_argument('--top-inset', type=int, default=130,
                    help='px to skip at the top of the page (sticky profile header)')
    ap.add_argument('--resume', dest='resume', action='store_true', default=True)
    ap.add_argument('--no-resume', dest='resume', action='store_false')
    args = ap.parse_args(argv)

    br = Browser(top_inset=args.top_inset)
    br.activate()

    done = 0
    tail = tail_titles(args.out) if args.resume else []
    br.page_top()          # always start at the top: the cursor is fed in reading order
    if tail:
        wanted = tail[-1]
        for _ in range(140):
            if any(t == wanted for t, _r in br.cards()):
                break
            br.scroll_px(937, 0.15)

    snap = None
    cursor = 0
    misses = 0
    stuck = 0
    counter = count_lines(args.out)

    while True:
        if args.max and done >= args.max:
            break
        if snap is None:                      # (re)align after every scroll
            snap = br.cards()
            cursor = align_cursor([t for t, _r in snap], tail)
        if cursor >= len(snap):
            last = snap[-1] if snap else None
            br.scroll_px(937)
            new = br.cards()
            moved = False
            if new:
                if len(new) > len(snap):
                    moved = True
                elif last and (new[-1][0] != last[0] or new[-1][1][1] < last[1][1] - 20):
                    moved = True
            if not moved:
                misses += 1
                if misses >= 3:
                    print('END at %d cards' % len(snap), flush=True)
                    break
            else:
                misses = 0
            snap = None
            continue

        title, rect = snap[cursor]
        _l, top, _r, bot = br.viewport()
        if rect[1] < top or rect[3] > bot:
            # Aim the title comfortably below the sticky header; the wheel step is
            # precise up to ~937 px, so this converges in one or two attempts.
            want = top + 180
            before = rect[1]
            br.scroll_px(rect[1] - want)
            snap = None
            stuck += 1
            if stuck > 6:
                print('%d ABORT: cannot scroll %r into view (y=%s, want %s)'
                      % (counter, title[:24], before, want), flush=True)
                return 2
            continue
        stuck = 0

        t0 = time.time()
        url, page = process(br, rect, args.settle)
        dt = time.time() - t0
        if url:
            with open(args.out, 'a', encoding='utf-8') as fh:
                fh.write(json.dumps({'i': counter, 'title': title, 'url': url},
                                    ensure_ascii=False) + '\n')
            tail = (tail + [title])[-6:]
            done += 1
            print('%d ok %-24s %s (%.1fs)' % (counter, title[:24], url, dt), flush=True)
        else:
            print('%d FAIL %-24s page=%r (%.1fs)' % (counter, title[:24], page, dt), flush=True)
        counter += 1
        cursor += 1

    print('added %d, total rows %d' % (done, count_lines(args.out)), flush=True)
    return 0


if __name__ == '__main__':
    sys.exit(main())
