#!/usr/bin/env python3
"""Offline unit tests - no WeChat, no UI, no network needed.

    python tests/test_units.py
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scripts'))

from wxuia import align_cursor, norm_link, pair_cards, prune_texts  # noqa: E402


class Rect:
    def __init__(self, left, top, right, bottom):
        self.left, self.top, self.right, self.bottom = left, top, right, bottom

    def width(self):
        return self.right - self.left

    def height(self):
        return self.bottom - self.top


class Fake:
    """Duck-typed UIA element."""

    def __init__(self, cls='', ctype='PaneControl', name='', rect=(0, 0, 0, 0)):
        self.ClassName = cls
        self.ControlTypeName = ctype
        self.Name = name
        self.BoundingRectangle = Rect(*rect)
        self.kids = []

    def add(self, *kids):
        self.kids.extend(kids)
        return self

    def GetChildren(self):
        return self.kids


def text(name, top, height=23, left=799, right=1200):
    return Fake(ctype='TextControl', name=name, rect=(left, top, right, top + height))


def card(title, top, meta='阅读 1.0万 赞 42'):
    return Fake(rect=(779, top, 1270, top + 340)).add(
        Fake(rect=(779, top, 1270, top + 230)),                     # cover image
        Fake(rect=(779, top + 240, 1270, top + 340)).add(           # title + meta
            text(title, top + 250),
            text(meta, top + 285)))


def test_pair_cards():
    texts = [
        ('今天', (799, 100, 830, 120)),
        ('第一篇', (799, 200, 920, 223)),
        ('阅读 1.0万 赞 42', (799, 231, 940, 251)),
        ('昨天', (799, 300, 830, 320)),
        ('第二篇', (799, 400, 920, 423)),
        ('阅读 2.0万 赞 43', (799, 431, 940, 451)),
    ]
    got = [t for t, _r in pair_cards(texts)]
    assert got == ['第一篇', '第二篇'], got
    print('PASS pair_cards')


def test_prune():
    feed = Fake(cls='profile_details__content', rect=(513, -40000, 1536, 40000))
    feed.add(Fake(rect=(779, -40000, 1270, -39000)).add(text('旧文章', -39900)))
    feed.add(Fake(rect=(779, 600, 1270, 940)).add(text('可见文章', 700),
                                                  text('阅读 9 赞 1', 735)))
    feed.add(Fake(rect=(779, 30000, 1270, 30340)).add(text('远处文章', 30100)))

    got = pair_cards(prune_texts(feed, 100, 1000))
    assert [t for t, _r in got] == ['可见文章'], got
    # whole subtrees outside the band must not be visited at all
    big = Fake(rect=(0, -99999, 10, -99998)).add(text('剪掉的', -99990))
    assert prune_texts(big, 100, 1000) == []
    print('PASS prune_texts')


def test_align():
    titles = ['a', 'b', 'c', 'd']
    assert align_cursor(titles, []) == 0
    assert align_cursor(titles, ['c']) == 3
    assert align_cursor(titles, ['x', 'b', 'c']) == 3      # suffix fallback
    assert align_cursor(titles, ['zzz']) == 0
    print('PASS align_cursor')


def test_norm_link():
    short = 'https://mp.weixin.qq.com/s/AbCdEfGhIjKlMnOpQrStUv'
    assert norm_link(short) == short
    long_ = ('https://mp.weixin.qq.com/s?__biz=MzA==&mid=2247&idx=1&sn=deadbeef'
             '&chksm=cafe1234&scene=126&sessionid=9&clicktime=1#rd')
    out = norm_link(long_)
    assert out == ('https://mp.weixin.qq.com/s?__biz=MzA==&mid=2247&idx=1&sn=deadbeef'
                   '&chksm=cafe1234'), out
    assert norm_link(out) == out, 'must be idempotent'
    # chksm keeps the link out of the 环境异常 captcha; offline we can only assert it survives
    assert 'chksm=' in out
    assert norm_link('https://example.com/x') is None
    assert norm_link(None) is None
    print('PASS norm_link')


if __name__ == '__main__':
    test_pair_cards()
    test_prune()
    test_align()
    test_norm_link()
    print('all unit tests passed')
