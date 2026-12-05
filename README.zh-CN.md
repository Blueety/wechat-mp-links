[English](README.md) | [简体中文](README.zh-CN.md)

# wechat-mp-links

导出某个微信公众号的**全部分享链接**（`https://mp.weixin.qq.com/s/...`）。
驱动方式只有 Windows 微信 4.x 的 UI 自动化：点击、键盘、剪贴板。
不注入、不 hook、不做 TLS 中间人、不解析微信数据库。

```
公众号文章列表  →  逐篇「标签页 ⋯ → 复制链接 → 读剪贴板 → 关标签页」  →  links.jsonl
```

## 为什么是这种形态

微信 4.x 用内置 Chromium（`Chrome_WidgetWin_0`）渲染公众号页面，并暴露完整的 UIA 树，但是：

- 没有地址栏（`Ctrl+L` 无效），DevTools 被禁用（`F12` 无效）；
- 已登录账号的 Chromium 历史库是加密的；
- HTTP 缓存里没有任何文章列表。

唯一可靠的 URL 来源是「当前标签页的 `...` → `复制链接` → 剪贴板」。
所以整个任务就是一个纪律化的点击循环——真正有意思的是把它做得**快**且**可续跑**，
这也是本仓库的重点。

## 快速开始

```bash
pip install uiautomation

# 1. 先在微信内置浏览器里打开该公众号的文章列表
# 2. 冒烟测试（运行期间不要动鼠标键盘）
python scripts/extract.py --out links.jsonl --max 5

# 3. 全量（可重复执行：中断后重跑同一命令即自动对齐续跑）
python scripts/extract.py --out links.jsonl

# 4. 一行一个链接，便于 Markdown 使用
jq -r .url links.jsonl > links.md

# 5. 抽查链接是否真能打开文章
python scripts/verify.py links.jsonl --sample 20
```

## 文件结构

| 路径 | 作用 |
|---|---|
| `SKILL.md` | 技能正文：实测事实、坑位、验收标准 |
| `scripts/wxuia.py` | UIA 原语：窗口定位、标签页、卡片快照、剪贴板、滚动 |
| `scripts/extract.py` | 抓取主程序（可续跑，输出 JSONL） |
| `scripts/verify.py` | 链接校验：`js_content` + `msg_title` |
| `tests/test_units.py` | 纯逻辑离线单测（不需要微信） |
| `tests/test_extract_loop.py` | 抽取主循环离线单测（打桩浏览器） |
| `LICENSE` | MIT |

## 实测数字（一个真实账号，数百篇文章）

| | |
|---|---|
| 单篇 | 批量运行时 2.3–2.5s；`--settle 1.3` 下测试机 4.4–5.4s（若每篇全树遍历：9.4s 且持续变慢） |
| 快照 | 0.36s（对比：已加载 130 张卡片时全树搜索 6.9s） |
| 滚轮 | delta 在约 600 单位内与位移近似线性（≈625px），之后饱和在 ≈937px/次 |
| 整账号 | 数百条链接，0 失败、0 重复 |
| 打包后回归 | 重抓 8 篇：无重复、无缺口、链接全部可打开；续跑与校验路径均已实跑 |

## 环境与限制

- Windows 10/11、微信 4.x 桌面版（`Weixin.exe`）、Python 3.9+。
- 公众号页面必须已在微信内置浏览器中打开；脚本驱动真实光标，运行期间请勿操作机器。
- 微信若自动锁屏，需要有人在手机端解锁——这是设计如此。
- 长链（`?__biz=...&mid=...&idx=...&sn=...`）必须带 `chksm` 才能打开；抓取器会保留它。

## 许可

MIT，见 [LICENSE](LICENSE)。
