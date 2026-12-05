"""UI Automation primitives for WeChat 4.x (Windows) built-in Chromium browser.

WeChat 4.x renders public-account pages inside an embedded Chromium
(`Chrome_WidgetWin_0`). That Chromium exposes a full UIA tree, so the page can be
driven with mouse/keyboard + clipboard only - no reverse engineering, no hooks.

Requires: uiautomation (pip install uiautomation). Pillow is optional (screenshots).
"""
from __future__ import annotations

import ctypes
import re
import time
from ctypes import wintypes

# DPI awareness MUST be set before the first UIA call. Otherwise UIA rectangles
# (physical px) and SetCursorPos()/mouse_event() (virtualized px) disagree whenever
# display scaling != 100%, and every click lands in the wrong place.
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)  # per-monitor v2
except Exception:  # pragma: no cover - older Windows
    ctypes.windll.user32.SetProcessDPIAware()

import uiautomation as auto  # noqa: E402

auto.SetGlobalSearchTimeout(2)

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32
kernel32.GlobalLock.restype = ctypes.c_void_p
kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
kernel32.GlobalAlloc.restype = ctypes.c_void_p
kernel32.GlobalAlloc.argtypes = [ctypes.c_uint, ctypes.c_size_t]
user32.GetClipboardData.restype = ctypes.c_void_p
user32.GetClipboardData.argtypes = [ctypes.c_uint]
user32.SetClipboardData.restype = ctypes.c_void_p
user32.SetClipboardData.argtypes = [ctypes.c_uint, ctypes.c_void_p]
user32.IsWindowVisible.argtypes = [wintypes.HWND]
user32.IsWindowVisible.restype = wintypes.BOOL
user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.SetForegroundWindow.argtypes = [wintypes.HWND]

CF_UNICODETEXT = 13
VK = {'ctrl': 0x11, 'esc': 0x1B, 'w': 0x57}
WHEEL = 0x0800
LBUTTONDOWN, LBUTTONUP = 2, 4

# Measured on WeChat 4.x: one wheel event moves proportionally to its delta up to
# ~600 units (120 -> ~125 px, 240 -> ~250 px, 600 -> ~625 px) and saturates at
# ~937 px. A rapid burst of events accelerates far beyond that and is unusable,
# so scroll one event at a time and verify the result.
WHEEL_PX = 937

SHORT_RE = re.compile(r'^https?://mp\.weixin\.qq\.com/s/[\w\-]+$')
LONG_RE = re.compile(r'^https?://mp\.weixin\.qq\.com/s\?[^\s]+$')
DATE_RE = re.compile(r'^(\d{4}年\d{1,2}月\d{1,2}日|今天|昨天|前天|星期[一二三四五六日天]'
                     r'|\d{1,2}月\d{1,2}日)$')
LINK_KEEP = ('__biz', 'mid', 'idx', 'sn', 'chksm')


# --------------------------------------------------------------------------- #
# low level
# --------------------------------------------------------------------------- #
def clip_get():
    if not user32.OpenClipboard(0):
        return None
    try:
        h = user32.GetClipboardData(CF_UNICODETEXT)
        if not h:
            return None
        p = kernel32.GlobalLock(h)
        try:
            return ctypes.c_wchar_p(p).value
        finally:
            kernel32.GlobalUnlock(h)
    finally:
        user32.CloseClipboard()


def clip_set(text):
    if not user32.OpenClipboard(0):
        return False
    try:
        user32.EmptyClipboard()
        buf = ctypes.create_unicode_buffer(text)
        h = kernel32.GlobalAlloc(0x0042, ctypes.sizeof(buf))
        p = kernel32.GlobalLock(h)
        ctypes.memmove(p, buf, ctypes.sizeof(buf))
        kernel32.GlobalUnlock(h)
        user32.SetClipboardData(CF_UNICODETEXT, h)
        return True
    finally:
        user32.CloseClipboard()


def click_xy(x, y):
    user32.SetCursorPos(int(x), int(y))
    time.sleep(0.03)
    user32.mouse_event(LBUTTONDOWN, 0, 0, 0, 0)
    time.sleep(0.02)
    user32.mouse_event(LBUTTONUP, 0, 0, 0, 0)


def click_rect(r):
    """r: uiautomation Rect or (l, t, r_, b)."""
    if hasattr(r, 'left'):
        x0, y0, x1, y1 = r.left, r.top, r.right, r.bottom
    else:
        x0, y0, x1, y1 = r
    click_xy((x0 + x1) // 2, (y0 + y1) // 2)


def key_down(vk):
    user32.keybd_event(vk, 0, 0, 0)


def key_up(vk):
    user32.keybd_event(vk, 0, 2, 0)


def tap(vk):
    key_down(vk)
    key_up(vk)


def chord(*vks):
    for v in vks:
        key_down(v)
    for v in reversed(vks):
        key_up(v)


def wheel(dy):
    """dy < 0 scrolls down, dy > 0 scrolls up; |dy| <= ~600 maps to ~1:1 px."""
    user32.mouse_event(WHEEL, 0, 0, ctypes.c_long(dy).value, 0)


def wait_for(fn, timeout=10.0, interval=0.1):
    end = time.time() + timeout
    while time.time() < end:
        v = fn()
        if v:
            return v
        time.sleep(interval)
    return None


def norm_link(url):
    """Short link untouched; long link reduced to the params that keep it openable.

    `chksm` is mandatory: a `/s?__biz=...&mid=...&idx=...&sn=...` URL without it
    answers with the 环境异常 captcha page instead of the article.
    """
    if not url:
        return None
    url = url.split('#')[0]
    if SHORT_RE.match(url):
        return url
    if LONG_RE.match(url):
        from urllib.parse import parse_qs, urlparse
        q = parse_qs(urlparse(url).query)
        keep = [(k, q[k][0]) for k in LINK_KEEP if k in q]
        if len(keep) >= 3:
            return 'https://mp.weixin.qq.com/s?' + '&'.join('%s=%s' % kv for kv in keep)
        return url
    return None




# --------------------------------------------------------------------------- #
# UIA helpers
# --------------------------------------------------------------------------- #
def _top_windows():
    out = []
    CB = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)

    def cb(hwnd, _):
        if not user32.IsWindowVisible(hwnd):
            return True
        cls = ctypes.create_unicode_buffer(200)
        user32.GetClassNameW(hwnd, cls, 200)
        title = ctypes.create_unicode_buffer(300)
        user32.GetWindowTextW(hwnd, title, 300)
        out.append((hwnd, cls.value, title.value))
        return True

    user32.EnumWindows(CB(cb), 0)
    return out


def find_cls(root, cls, max_depth=22, predicate=None):
    """Depth-first search by ClassName (optionally filtered), bounded depth."""
    hit = []

    def walk(c, d):
        if d > max_depth or hit:
            return
        try:
            kids = c.GetChildren()
        except Exception:
            return
        for k in kids:
            if hit:
                return
            try:
                if k.ClassName == cls and (predicate is None or predicate(k)):
                    hit.append(k)
                    return
            except Exception:
                pass
            walk(k, d + 1)

    walk(root, 0)
    return hit[0] if hit else None


def prune_texts(root, lo, hi, max_depth=12):
    """Collect (name, rect) of TextControls, skipping subtrees fully outside [lo, hi].

    Pruning is what keeps this O(visible cards) instead of O(all loaded cards).
    """
    out = []

    def walk(c, d):
        if d > max_depth:
            return
        try:
            kids = c.GetChildren()
        except Exception:
            return
        for k in kids:
            try:
                r = k.BoundingRectangle
                if r.bottom < lo or r.top > hi:
                    continue
            except Exception:
                continue
            if k.ControlTypeName == 'TextControl' and k.Name:
                out.append((k.Name, (r.left, r.top, r.right, r.bottom)))
            walk(k, d + 1)

    walk(root, 0)
    return out


def pair_cards(texts):
    """A card = the title TextControl immediately before a `阅读...赞...` TextControl."""
    out = []
    for i, (name, r) in enumerate(texts):
        if name.startswith('阅读') and i > 0:
            tn, tr = texts[i - 1]
            if tr[3] > tr[1] and not tn.startswith('阅读'):
                out.append((tn, tr))
    return out


def align_cursor(titles, tail):
    """Index of the first unprocessed card, given the last few processed titles."""
    if not tail or not titles:
        return 0
    last = tail[-1]
    idx = None
    for j, t in enumerate(titles):
        if t == last:
            idx = j
    if idx is not None:
        return idx + 1
    for k in range(len(tail) - 1, 0, -1):
        sub = tail[-k:]
        for j in range(len(titles) - len(sub) + 1):
            if titles[j:j + len(sub)] == sub:
                return j + len(sub)
    return 0


class Browser:
    """The WeChat embedded browser window + the profile feed inside it."""

    def __init__(self, top_inset=130, margin=700):
        self.top_inset = top_inset
        self.margin = margin
        self.win = None
        self._strip = None
        self._feed = None
        self._widget = None
        self.locate()

    # -- discovery ---------------------------------------------------------- #
    def locate(self):
        """Find the WeChat browser: a detached Chrome window, or the pane docked
        inside the WeChat main window (`mmui::MainWindow`)."""
        cands = []
        main = None
        for hwnd, cls, _title in _top_windows():
            if cls == 'Chrome_WidgetWin_0':
                cands.append(hwnd)          # detached browser window
            elif cls == 'mmui::MainWindow':
                main = hwnd                 # browser docked as a pane
        if main is not None:
            cands.append(main)
        for hwnd in cands:
            try:
                ctl = auto.ControlFromHandle(hwnd)
            except Exception:
                continue
            if find_cls(ctl, 'TabStripRegionView', 24) is None:
                continue
            self.win = ctl
            self._strip = None
            self._feed = None
            self._widget = None
            return self
        raise RuntimeError('WeChat built-in browser not found: open the account page '
                           'inside WeChat first (公众号主页 / 文章列表).')

    def activate(self):
        try:
            self.win.SetActive()
        except Exception:
            pass
        time.sleep(0.2)

    # -- chrome ------------------------------------------------------------- #
    def strip(self):
        if self._strip is None:
            self._strip = find_cls(self.win, 'TabStripRegionView', 20)
        return self._strip

    def tabs(self):
        """[{rect, more, close}] in strip order. Only the ACTIVE tab exposes
        the `...` (AppMenuButton) and the close button."""
        st = self.strip()
        if st is None:
            return []
        res = []

        def walk(c, d):
            if d > 9:
                return
            try:
                kids = c.GetChildren()
            except Exception:
                return
            for k in kids:
                try:
                    if k.ClassName == 'Tab':
                        more = close = None
                        for ch in k.GetChildren():
                            if ch.ClassName == 'AppMenuButton':
                                more = ch.BoundingRectangle
                            elif ch.ClassName == 'ImageButton' and ch.Name == '关闭':
                                close = ch.BoundingRectangle
                        res.append({'rect': k.BoundingRectangle, 'more': more, 'close': close})
                except Exception:
                    pass
                walk(k, d + 1)

        try:
            walk(st, 0)
        except Exception:
            self._strip = None
        return res

    def widget(self):
        if self._widget is None:
            self._widget = find_cls(self.win, 'Chrome_RenderWidgetHostHWND', 22)
        return self._widget

    def page_rect(self):
        w = self.widget()
        return w.BoundingRectangle if w is not None else None

    def viewport(self):
        """Clickable page area, always inside the on-screen window rect."""
        win = self.win.BoundingRectangle
        r = self.page_rect()
        if r is not None:
            left, top = max(win.left, r.left), max(win.top, r.top)
            right, bottom = min(win.right, r.right), min(win.bottom, r.bottom)
            if right - left > 50 and bottom - top > 50:
                return (left, top + self.top_inset, right, bottom - 10)
        return (win.left, win.top + self.top_inset, win.right, win.bottom - 10)

    def doc_name(self):
        """Title of the ACTIVE page (== active tab). '' while loading."""
        hit = []

        def walk(c, d):
            if d > 24 or hit:
                return
            try:
                kids = c.GetChildren()
            except Exception:
                return
            for k in kids:
                if hit:
                    return
                try:
                    if k.ControlTypeName == 'DocumentControl':
                        r = k.BoundingRectangle
                        if r.width() > 400 and r.top < 300:
                            hit.append(k.Name)
                            return
                except Exception:
                    pass
                walk(k, d + 1)

        walk(self.win, 0)
        return hit[0] if hit else ''

    # -- feed --------------------------------------------------------------- #
    def feed(self):
        if self._feed is not None:
            try:
                self._feed.BoundingRectangle
                return self._feed
            except Exception:
                self._feed = None
        hits = []

        def walk(c, d):
            if d > 22:
                return
            try:
                kids = c.GetChildren()
            except Exception:
                return
            for k in kids:
                try:
                    cls = k.ClassName or ''
                    if cls == 'profile_details__content' or cls.startswith('profile_details__list'):
                        r = k.BoundingRectangle
                        if r.height() > 200:
                            hits.append((r.width() * r.height(), k))
                except Exception:
                    pass
                walk(k, d + 1)

        walk(self.win, 0)
        hits.sort(key=lambda t: -t[0])
        self._feed = hits[0][1] if hits else None
        return self._feed

    def cards(self):
        """Visible cards as [(title, (l, t, r, b))] in document order."""
        feed = self.feed()
        if feed is None:
            return []
        _l, top, _r, bot = self.viewport()
        return pair_cards(prune_texts(feed, top - self.margin, bot + self.margin))

    def card_elements(self):
        """Card containers in feed order (non-virtualised list: index == position).

        Use for backfilling a known index; `cards()` is the cheap path for walking.
        """
        feed = self.feed()
        if feed is None:
            return []
        try:
            inner = [k for k in feed.GetChildren() if 'article_inner' in (k.ClassName or '')]
            return inner[0].GetChildren() if inner else []
        except Exception:
            self._feed = None
            return []

    # -- actions ------------------------------------------------------------ #
    def click(self, rect):
        click_rect(rect)

    def menu_item(self, name, timeout=4.0):
        def probe():
            hit = []

            def walk(c, d):
                if d > 12 or hit:
                    return
                try:
                    kids = c.GetChildren()
                except Exception:
                    return
                for k in kids:
                    if hit:
                        return
                    try:
                        if k.ControlTypeName == 'MenuItemControl' and \
                                k.Name.split(' ')[0] == name:
                            r = k.BoundingRectangle
                            if r.width() > 0:
                                hit.append(r)
                                return
                    except Exception:
                        pass
                    walk(k, d + 1)

            walk(self.win, 0)
            return hit[0] if hit else None

        return wait_for(probe, timeout, 0.08)

    def copy_link(self, tries=4, settle=0.0):
        """Click the ACTIVE tab's `...` -> 复制链接 -> read the clipboard."""
        if settle:
            time.sleep(settle)
        for _ in range(tries):
            tabs = self.tabs()
            if len(tabs) < 2:
                return None
            if tabs[-1]['more'] is None:
                click_rect(tabs[-1]['rect'])
                time.sleep(0.25)
                continue
            click_rect(tabs[-1]['more'])
            mi = self.menu_item('复制链接')
            if mi is None:
                tap(VK['esc'])
                time.sleep(0.15)
                continue
            clip_set('__empty__')
            click_rect(mi)
            raw = wait_for(
                lambda: (lambda c: c if c and (SHORT_RE.match(c) or LONG_RE.match(c)) else None)(clip_get()),
                3, 0.08)
            if raw:
                return raw
            tap(VK['esc'])
            time.sleep(0.15)
        return None

    def close_tab(self, timeout=5.0):
        """Close the ACTIVE tab; verified, with activation and Ctrl+W fallbacks."""
        for attempt in range(3):
            tabs = self.tabs()
            n = len(tabs)
            if n <= 1:
                return True
            if tabs[-1]['close'] is None:      # background tab: activate it first
                click_rect(tabs[-1]['rect'])
                time.sleep(0.25)
                tabs = self.tabs()
                if tabs and tabs[-1]['close'] is None:
                    tabs[-1]['close'] = tabs[-1]['rect']
            if tabs and tabs[-1]['close'] is not None:
                click_rect(tabs[-1]['close'])
            if wait_for(lambda: len(self.tabs()) < n, timeout, 0.08):
                return True
            if attempt == 1:                   # keyboard fallback
                self.activate()
                chord(VK['ctrl'], VK['w'])      # Ctrl+W
                if wait_for(lambda: len(self.tabs()) < n, 3, 0.1):
                    return True
        return len(self.tabs()) <= 1

    def close_extra_tabs(self, guard=6):
        while len(self.tabs()) > 1 and guard > 0:
            guard -= 1
            self.close_tab()

    def scroll(self, dy, settle=0.3):
        """dy < 0 = down. One event: proportional up to ~600, capped at ~937 px."""
        left, top, right, bot = self.viewport()
        user32.SetCursorPos(int((left + right) / 2), int((top + bot) / 2))
        time.sleep(0.02)
        wheel(dy)
        time.sleep(settle)

    def feed_top(self):
        f = self.feed()
        return f.BoundingRectangle.top if f is not None else None

    def scroll_px(self, px, settle=0.25):
        """Scroll the list by ~px (positive = down).

        A wheel event moves proportionally up to ~600 units (~625 px) and then
        saturates at ~937 px, so a single call can aim precisely at any distance
        within one wheel step - no arrow keys, no focus games.
        """
        px = int(max(-937, min(937, px)))
        if not px:
            return
        left, top, right, bot = self.viewport()
        user32.SetCursorPos(int((left + right) / 2), int((top + bot) / 2))
        time.sleep(0.02)
        wheel(-px)
        time.sleep(settle)

    def page_top(self, tries=240):
        """Scroll the list to its top; verified by the feed offset stopping."""
        last = None
        for _ in range(tries):
            self.scroll_px(-937, 0.10)
            cur = self.feed_top()
            if cur is not None and cur == last:
                return True
            last = cur
        return False
