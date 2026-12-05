---
name: wechat-mp-links
description: 在 Windows 微信 4.x 里批量导出公众号文章的分享链接（UI Automation 驱动：逐篇「标签页 ⋯ → 复制链接 → 读剪贴板 → 关标签页」）。需要把一个公众号的全部/部分文章变成 https://mp.weixin.qq.com/s/... 列表时使用。不适用于网页版微信、手机端、macOS/Linux 或非微信内容平台。
metadata:
  version: 1.0.0
  license: MIT
  tags: wechat, wechat-public-account, windows, ui-automation, uiautomation
---


# 公众号文章分享链接批量提取

把微信桌面版内置浏览器里的公众号文章列表，逐篇导出成可分享的 `mp.weixin.qq.com` 链接。
纯 UI 自动化：鼠标、键盘、剪贴板；不注入、不 hook、不抓包、不读微信数据库。

## 适用与不适用

**适用**：Windows 10/11 + 微信 4.x 桌面版（`Weixin.exe`，Qt 主窗口 + 内置 Chromium 浏览器窗格）；
公众号主页（`全部` 或 `文章` 列表）已在该浏览器里打开。

**不适用**：网页版微信（没有该浏览器窗格）、手机端、macOS/Linux 版微信、
需要服务端校验的数据（阅读量精确值、付费内容、AI 次数等）——本流程只拿「链接」这一公开事实。

## 前置条件

1. 微信已登录，公众号主页已在微信内置浏览器打开（点公众号 → 主页）。
2. `pip install uiautomation`（脚本只用标准库 + 这一个包；截图功能才需要 Pillow）。
3. 运行期间不要动鼠标键盘：脚本在真实桌面上点击和滚动。
4. 脚本会在 Windows 上声明 per-monitor DPI 感知，125%/150% 缩放无需手工换算。

## 关键事实（全部为本机实测，改脚本前先读）

| 事实 | 后果 / 处理 |
|---|---|
| 微信 4.x 主窗口是 Qt（`mmui::MainWindow`），公众号页面由内置 Chromium 渲染（`Chrome_WidgetWin_0` → `Chrome_RenderWidgetHostHWND`），暴露完整 UIA 树 | 可以用 UIA 读文本、拿元素矩形、点击；不需要逆向 |
| 列表容器：`全部` 视图是 `profile_details__content`，`文章` 视图是 `profile_details__list` | 取面积最大的那个容器；两种视图都兼容 |
| 一张卡片 = 标题 `TextControl` 紧跟一条 `阅读 N 赞 M` 的 `TextControl` | 配对即得「标题 + 可点击矩形」，比找 `Hyperlink` 稳 |
| 点卡片会在**同一个浏览器窗口里新开标签页** | 不关掉就会在文章页里继续误点，还会把后续坐标全打乱 |
| 只有**当前**标签页暴露 `⋯`（`AppMenuButton` 名称「更多」）和关闭按钮 | 后台标签必须点击激活后才会出现这两个按钮 |
| 复制链接 = 点 `⋯` → 菜单项 `复制链接`（`FlueMenuItemView` / `MenuItemControl`）→ 剪贴板 | 这是唯一稳定的取 URL 途径：没有地址栏、`Ctrl+L` 无效、`F12`/DevTools 被禁用 |
| 短链形如 `https://mp.weixin.qq.com/s/<22位>`；老文章可能只有长链 `?__biz=&mid=&idx=&sn=&chksm=` | 长链**必须保留 `chksm`**，否则在浏览器里跳「环境异常」验证页（实测：去掉 `chksm` 返回 18KB 验证页，带上则返回 3.8MB 正文） |
| 页面刚打开时 URL 可能还是 `...&scene=126&sessionid=...#rd` 过渡态，加载完成后才变成规范短链 | 打开后等 1.3s 左右再复制；否则会拿到脏长链（多抓几次，多数会退化成短链） |
| 列表是无限滚动，DOM **只增不减**（`profile_details__content_article_inner` 的子节点数 = 已加载文章数） | 全树遍历的成本是 O(已加载卡片)，必须剪枝；容器元素要缓存 |
| 顶部有固定（sticky）的资料头，遮住列表顶边 | 视口上边界要内缩约 130px，否则点击会打在头像/按钮上 |
| 滚轮 delta 与位移近似线性到约 600 单位（120→125px、240→250px、600→625px），超过后饱和在约 **937px/次**；快速连发会加速到不可控 | 精确滚动用**单发小 delta**（`scroll_px`），长距离用 937；每次滚完重新取快照，不要连发 |
| 键盘方向键在点击过标签栏后滚的是**标签栏**，不是页面（需要先 F6 才能把焦点还给页面，且不稳定） | 不要用键盘滚动；只用滚轮（按光标位置投递，不依赖焦点） |
| 开始抓取时如果列表不在顶部，第一张卡片常位于视口上方，会触发「滚上来又滚下去」的死循环 | 启动时先 `page_top()`（滚轮向上直到列表偏移不再变化），再按顺序向下走 |
| 微信可能锁屏（手机端锁定/长时间无操作）| 脚本无法代办，需要手机确认解锁 |

### 性能陷阱（最容易踩）

第一版每篇都从窗口根节点重新搜列表容器 + 全树遍历：

| 进度 | 每次找容器的耗时 | 单篇耗时 |
|---|---|---|
| 第 10 篇 | 0.5s | 3.5s |
| 第 130 篇 | 6.9s | 9.4s |

修法（`scripts/wxuia.py` 已实现）：缓存容器/标签栏元素节点；遍历时按 `BoundingRectangle`
把整块在视口 ±700px 之外的子树**直接跳过**；菜单项搜索限定在浏览器窗口内（别扫整个桌面）。
修后快照 0.36s、单篇 2.3~2.5s，且不随已加载文章数增长。

## 流程

1. **定位窗口**：枚举可见顶层窗口，找 `Chrome_WidgetWin_0` 且内部含 `TabStripRegionView` 的那个。
2. **回到列表**：滚轮向上直到列表偏移不再变化（`page_top()`，比 `Ctrl+Home` 可靠——键盘焦点可能不在页面上）；确保只有 1 个标签页（多余的全部关掉）。
3. **逐张卡片**（自上而下）：
   1. 取卡片标题矩形中心 → 单击；
   2. 等标签页数变成 2，且活动页标题（UIA `Document.Name`）不等于列表页标题；
   3. 等 1.3s（URL 规范化）；
   4. 点当前标签的 `⋯` → 等 `复制链接` 菜单项出现 → 点击；
   5. 读剪贴板，正则校验 `^https?://mp\.weixin\.qq\.com/s(/\|?)...`；
   6. 点当前标签的 `×` 关闭，等标签数回到 1。
4. **翻页**：快照用尽 → 滚轮向下一步（约 935px）→ 重取快照。连续 3 次「没有新内容」即到底。
5. **归一化**：短链原样保留；长链只留 `__biz,mid,idx,sn,chksm`，去掉 `scene/sessionid/clicktime/enterid/uin/key/pass_ticket` 与 `#rd`。
6. **落盘**：JSONL 追加 `{i, title, url}`，中断后可按最后几条标题对齐续跑。

## 用法

```bash
# 依赖
pip install uiautomation

# 先跑 5 篇验证流程（期间不要碰鼠标键盘）
python scripts/extract.py --out links.jsonl --max 5

# 全量（appends；中断后重跑同一命令会自动对齐续跑）
python scripts/extract.py --out links.jsonl

# 校验：抽 20 条抓正文，检查 js_content 与 msg_title
python scripts/verify.py links.jsonl --sample 20
```

输出示例：

```json
{"i": 0, "title": "示例文章标题", "url": "https://mp.weixin.qq.com/s/AbCdEfGhIjKlMnOpQrStUv"}
```

配合 `jq` 出一行一链接的 Markdown：

```bash
jq -r .url links.jsonl > links.md
```

## 排错

| 现象 | 原因 | 处理 |
|---|---|---|
| `WeChat built-in browser not found` | 公众号页面没在微信内置浏览器里开着，或窗口被关/最小化 | 在微信里重新打开公众号主页。脚本同时支持「独立浏览器窗口」和「停靠在微信主窗口里的窗格」两种形态 |
| 卡片点了没反应 / 打开的是别的文章 | 图片懒加载导致整列位移，点击坐标过期 | 点之前立即重取矩形；用 `Document.Name` 与卡片标题比对，不符就关标签重试 |
| 复制到 `...&scene=126&sessionid=...#rd` | 页面还没加载完就复制 | 增大 `--settle`（1.5~2s）后重试该篇 |
| 链接打开是「环境异常」验证页 | 长链缺 `chksm` | 保留 `chksm`；实在没有时，可用同账号任意长链的 `chksm` 先让页面渲染，再从页面 HTML 的 `msg_link` 里取回该文真正的 `chksm` |
| 越跑越慢 | 每篇全树遍历 | 用本仓库的剪枝 + 缓存实现，不要退回 `find` 全树 |
| `ABORT: cannot scroll ... into view` | 起点不在列表顶部，或对齐点落在视口上方 | 先 `page_top()`；确认 `tail` 对齐的是「上一张已处理卡片」而不是视口外的卡片 |
| 点到了头像/按钮 | 视口上边界没避开 sticky 头 | 调整 `--top-inset`（默认 130） |
| 列表滚不动 | 焦点在标签栏而不是页面 | 先点击页面空白处或用滚轮（滚轮按光标位置投递，不依赖焦点） |

## 验收标准

- 行数 = 列表实际文章数（可用 `profile_details__content_article_inner` 的子节点数核对，减掉列表末尾的占位节点）。
- 序号 `0..N-1` 连续、无缺口；`url` 去重后数量等于行数。
- `verify.py --sample 20` 全部 `OK`（`js_content` 命中、`msg_title` 与标题一致）。
  - 注意标题里可能含不换行空格 `\xa0`，比对前要折叠所有空白。

## 状态与已验证范围

- 单个公众号（数百篇）全量导出：0 失败、0 重复；抽验 20+ 条链接均返回正文（`js_content` 命中、`msg_title` 与标题一致）。
- **打包后实机回归**：`extract.py --max 6` 加续跑 `--max 2`，抓到的标题/链接与同账号既有数据集逐条一致（无重、无漏）；`verify.py --sample 4` 4/4 OK；单篇 4.4~5.4s（`--settle 1.3`，测试机）。
- 离线单测覆盖纯逻辑：卡片配对、视口剪枝、断点对齐、链接归一化（`tests/test_units.py`），以及抽取主循环与 JSONL 写入（`tests/test_extract_loop.py`）。
- `omp skill publish --dry-run` 打包校验通过（8 files / 47.0KB）。
- 未覆盖：微信界面结构变化（升级后类名/菜单文案可能变）；不同账号/窗口停靠形态下的实机回归。UI 层改动请先用 `--max 5` 冒烟。

## 合规

- 只处理你自己能正常访问的公众号公开文章；不要用于批量采集他人内容、绕过付费或风控。
- 逐篇真人节奏（2~3s/篇）即可，不要并发、不要高频重试；遇到验证码就停。
- 遵守微信软件许可协议与当地法律；公开与分发本流程时请保留这段说明。
