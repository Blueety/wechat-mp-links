#!/usr/bin/env python3
"""Offline test of the extractor control flow, with a stubbed Browser.

    python tests/test_extract_loop.py
"""
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'scripts'))

import extract  # noqa: E402


class StubBrowser:
    """5 cards on screen; every click yields a deterministic link."""

    def __init__(self, cards, top_inset=130):
        self._cards = cards
        self.opened = 0
        self.closed = 0
        self.scrolls = 0

    def activate(self):
        pass

    def viewport(self):
        return (500, 200, 1500, 1000)

    def cards(self):
        return list(self._cards)

    def tabs(self):
        return [{}] if self.opened == 0 else [{}, {}]

    def doc_name(self):
        return 'feed' if self.opened == 0 else 'article-%d' % self.opened

    def click(self, rect):
        self.opened += 1

    def copy_link(self, tries=4, settle=0.0):
        return 'https://mp.weixin.qq.com/s/CARD%04d' % self.opened

    def close_tab(self, timeout=5.0):
        self.closed += 1
        self.opened = 0

    def close_extra_tabs(self, guard=6):
        self.opened = 0

    def scroll(self, dy, settle=0.3):
        self.scrolls += 1

    def scroll_px(self, px, settle=0.25):
        self.scrolls += 1

    def feed_top(self):
        return 0

    def page_top(self):
        pass


def make_cards(n):
    return [('文章%d' % i, (799, 250 + i * 140, 1100, 273 + i * 140)) for i in range(n)]


def test_max_limit():
    stub = StubBrowser(make_cards(5))
    extract.Browser = lambda **kw: stub
    out = os.path.join(tempfile.gettempdir(), 'wx_test_links.jsonl')
    if os.path.exists(out):
        os.remove(out)
    assert extract.main(['--out', out, '--max', '3', '--no-resume']) == 0
    rows = [json.loads(l) for l in open(out, encoding='utf-8') if l.strip()]
    assert len(rows) == 3, rows
    assert [r['i'] for r in rows] == [0, 1, 2]
    assert rows[0]['url'] == 'https://mp.weixin.qq.com/s/CARD0001'
    assert stub.closed == 3, stub.closed
    print('PASS max limit + jsonl append')


def test_resume_alignment():
    out = os.path.join(tempfile.gettempdir(), 'wx_test_resume.jsonl')
    with open(out, 'w', encoding='utf-8') as fh:
        fh.write(json.dumps({'i': 0, 'title': '文章0', 'url': 'u0'}, ensure_ascii=False) + '\n')
        fh.write(json.dumps({'i': 1, 'title': '文章1', 'url': 'u1'}, ensure_ascii=False) + '\n')
    stub = StubBrowser(make_cards(5))
    extract.Browser = lambda **kw: stub
    assert extract.main(['--out', out, '--max', '1']) == 0
    rows = [json.loads(l) for l in open(out, encoding='utf-8') if l.strip()]
    assert len(rows) == 3, rows
    assert rows[2]['title'] == '文章2', rows[2]
    assert rows[2]['i'] == 2, rows[2]
    os.remove(out)
    print('PASS resume alignment')


if __name__ == '__main__':
    test_max_limit()
    test_resume_alignment()
    print('all extractor tests passed')
