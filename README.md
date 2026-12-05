[English](README.md) | [简体中文](README.zh-CN.md)

# wechat-mp-links

Extract every share link (`https://mp.weixin.qq.com/s/...`) of a WeChat public
account (公众号) from **WeChat 4.x for Windows**, driven purely through UI
Automation — click, keyboard, clipboard. No injection, no hooks, no TLS
interception, no database parsing.

```
公众号文章列表  →  逐篇「标签页 ⋯ → 复制链接 → 读剪贴板 → 关标签页」  →  links.jsonl
```

## Why this shape

WeChat 4.x renders public-account pages in an embedded Chromium
(`Chrome_WidgetWin_0`) that exposes a full UIA tree, but:

- there is no address bar (`Ctrl+L` does nothing) and DevTools is disabled (`F12`);
- the Chromium history database for the logged-in profile is encrypted;
- the HTTP cache holds no article list.

The only reliable URL source is the per-tab `...` menu → `复制链接` → clipboard.
So the whole job is one disciplined click loop — the interesting part is making
it *fast* and *resumable*, which is what this repo is about.

## Quick start

```bash
pip install uiautomation

# 1. open the account's article list inside WeChat's built-in browser
# 2. smoke test (do not touch mouse/keyboard while it runs)
python scripts/extract.py --out links.jsonl --max 5

# 3. full run (idempotent resume: re-run the same command after an interruption)
python scripts/extract.py --out links.jsonl

# 4. one link per line, Markdown-friendly
jq -r .url links.jsonl > links.md

# 5. spot check that the links really open articles
python scripts/verify.py links.jsonl --sample 20
```

## Layout

| Path | What |
|---|---|
| `SKILL.md` | the skill body: hard-won facts, pitfalls, acceptance criteria |
| `scripts/wxuia.py` | UIA primitives: window discovery, tabs, cards, clipboard, scroll |
| `scripts/extract.py` | the extractor (resumable, JSONL output) |
| `scripts/verify.py` | link verification via `js_content` + `msg_title` |
| `tests/test_units.py` | offline tests for the pure logic (no WeChat needed) |
| `tests/test_extract_loop.py` | offline test of the extractor loop with a stubbed browser |
| `LICENSE` | MIT |

## Measured numbers (one real account, several hundred articles)

| | |
|---|---|
| per article | 2.3–2.5 s in batch runs, 4.4–5.4 s with `--settle 1.3` on the test machine (a naive full-tree walk: 9.4 s and growing) |
| snapshot | 0.36 s (vs 6.9 s at 130 loaded cards) |
| wheel step | proportional to delta up to ~600 units (≈625 px), saturating at ≈937 px per event |
| whole account | several hundred links, 0 failures, 0 duplicates |
| post-packaging smoke | 8 articles re-extracted: no duplicates, no gaps, all links resolvable; resume and verify paths exercised |

## Requirements & limits

- Windows 10/11, WeChat 4.x desktop (`Weixin.exe`), Python 3.9+.
- The account page must be open in WeChat's built-in browser; the script drives
  the real cursor, so leave the machine alone while it runs.
- If WeChat locks itself, someone must unlock it from the phone — by design.
- Long-form links (`?__biz=...&mid=...&idx=...&sn=...`) only open with `chksm`;
  the extractor keeps it.

## License

MIT — see [LICENSE](LICENSE).
