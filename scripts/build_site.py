"""生成 GitHub Pages 静态展示站与博客 HTML。

依赖：pip install markdown
输出：
  docs/beta-blog.html          相对路径图片，供 GitHub Pages 使用
  docs/cnblogs-beta-blog.html  图片使用 GitHub Pages 绝对地址，供博客园发布使用
  docs/index.html              展示站首页
"""
from __future__ import annotations

import re
from pathlib import Path

import markdown

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
PAGES_BASE = "https://eiysia-hyp.github.io/fridge-meal-agent/"
APP_URL = "https://fridge-meal-agent-production.up.railway.app"
REPO_URL = "https://github.com/Eiysia-HYP/fridge-meal-agent"

POST_CSS = """
:root { --ink:#18281d; --muted:#6e7d72; --brand:#1f7a4d; --line:#e1ead9; }
* { box-sizing:border-box; }
body { margin:0; background:radial-gradient(1000px 520px at 92% -8%,#e4f2cb 0%,transparent 60%),#f5f7ee; color:var(--ink);
       font-family:"Inter","PingFang SC","Microsoft YaHei",system-ui,-apple-system,sans-serif; line-height:1.85; font-size:16px; }
a { color:var(--brand); text-decoration:none; } a:hover { text-decoration:underline; }
.topbar { background:#123b28; color:#fff; }
.topbar-inner { max-width:1040px; margin:0 auto; padding:13px 24px; display:flex; justify-content:space-between; align-items:center; gap:16px; flex-wrap:wrap; }
.brand { display:flex; align-items:center; gap:10px; font-weight:800; font-size:17px; color:#fff; }
.brand .mark { width:36px; height:36px; border-radius:12px; display:grid; place-items:center; background:linear-gradient(145deg,#2b9a63,#17623e); color:#e8fbc4; font-size:19px; font-family:"STKaiti","KaiTi",serif; }
.navlinks { display:flex; gap:18px; font-size:13px; flex-wrap:wrap; } .navlinks a { color:#c7e99a; font-weight:600; } .navlinks a:hover { color:#fff; }
.post { max-width:980px; margin:28px auto 60px; background:#fff; border:1px solid var(--line); border-radius:26px; padding:46px 56px 52px; box-shadow:0 24px 60px rgba(26,63,39,.10); }
h1 { font-size:38px; line-height:1.25; letter-spacing:-1px; margin:0 0 18px; color:#123b28; }
h2 { font-size:27px; line-height:1.35; letter-spacing:-.4px; margin:52px 0 16px; padding-bottom:10px; border-bottom:2px solid #e5efda; color:#17472f; }
h3 { font-size:21px; line-height:1.45; margin:34px 0 10px; color:#1c6440; }
p { margin:12px 0; }
ul, ol { padding-left:24px; margin:12px 0; } li { margin:5px 0; }
strong { color:#143b27; }
blockquote { margin:20px 0; padding:13px 20px; background:#f2f8e9; border-left:4px solid #8dca7c; border-radius:0 14px 14px 0; color:#2d4c34; }
blockquote p { margin:0; }
table { width:100%; border-collapse:collapse; margin:18px 0 22px; font-size:13.5px; line-height:1.65; display:block; overflow-x:auto; }
th, td { border:1px solid #dce8d2; padding:8px 12px; text-align:left; vertical-align:top; }
th { background:#edf5e4; color:#25472e; font-weight:700; white-space:nowrap; }
td:first-child { white-space:nowrap; font-weight:600; }
tr:nth-child(even) td { background:#fafcf6; }
img { display:block; max-width:100%; height:auto; margin:22px auto 6px; border-radius:16px; border:1px solid #dce8d2; box-shadow:0 14px 34px rgba(26,63,39,.12); }
p > em:only-child { display:block; text-align:center; font-style:normal; font-size:13px; color:#6f7d72; line-height:1.65; margin:0 auto 16px; max-width:88%; }
code { font-family:Consolas,"Cascadia Code",monospace; font-size:.88em; background:#eef5e5; color:#245339; padding:1px 5px; border-radius:5px; }
pre { background:#0e2a1c; color:#d7f2c8; padding:17px 20px; border-radius:14px; overflow-x:auto; line-height:1.65; box-shadow:0 12px 28px rgba(18,60,35,.16); }
pre code { background:none; color:inherit; padding:0; }
hr { border:none; border-top:1px solid #e4eddc; margin:34px 0; }
.footer { max-width:980px; margin:0 auto 36px; padding:0 24px; display:flex; justify-content:space-between; gap:14px; flex-wrap:wrap; color:#7c8c7e; font-size:12px; }
@media (max-width:760px) { .post { margin:14px 12px 40px; padding:28px 20px 34px; border-radius:18px; } h1 { font-size:30px; } h2 { font-size:23px; } h3 { font-size:19px; } body { font-size:15px; } .topbar-inner { padding:11px 16px; } }
"""


def _page(title: str, body: str) -> str:
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<style>{POST_CSS}</style>
</head>
<body>
<header class="topbar">
  <div class="topbar-inner">
    <a class="brand" href="index.html"><span class="mark">鲜</span><span>鲜知 · 冰箱食材管家</span></a>
    <nav class="navlinks">
      <a href="index.html">展示首页</a>
      <a href="beta-blog.html">Beta 博客</a>
      <a href="test-report.html">测试报告</a>
      <a href="{REPO_URL}">GitHub 仓库</a>
    </nav>
  </div>
</header>
<main class="post">{body}</main>
<footer class="footer">
  <span>鲜知 · 会算鲜度的冰箱多智能体 · Beta 0.2</span>
  <span>团队：鲜知（侯宇鹏-3124005133）· 软件工程（2026 秋）Beta 冲刺</span>
</footer>
</body>
</html>"""


def build_blog() -> None:
    md_text = (DOCS / "beta-blog.md").read_text(encoding="utf-8")
    md = markdown.Markdown(extensions=["tables", "fenced_code", "sane_lists"])
    body = md.convert(md_text)
    (DOCS / "beta-blog.html").write_text(_page("鲜知-beta冲刺 · 博客园", body), encoding="utf-8")

    cn_body = body
    cn_body = re.sub(r'src="screenshots/', f'src="{PAGES_BASE}screenshots/', cn_body)
    cn_body = cn_body.replace('href="https://eiysia-hyp.github.io/fridge-meal-agent/"', f'href="{PAGES_BASE}"')
    cn_body = re.sub(r'href="(?!https?://|#|mailto:)([^"]+)"', lambda m: f'href="{PAGES_BASE}{m.group(1).lstrip("./")}"', cn_body)
    (DOCS / "cnblogs-beta-blog.html").write_text(_page("鲜知-beta冲刺", cn_body), encoding="utf-8")
    cn_md = re.sub(r'\]\(screenshots/', f']({PAGES_BASE}screenshots/', md_text)
    (DOCS / "cnblogs-beta-blog.md").write_text(cn_md, encoding="utf-8")
    print("已生成 docs/beta-blog.html、docs/cnblogs-beta-blog.html、docs/cnblogs-beta-blog.md")


INDEX = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>鲜知 · 冰箱食材管家 · Beta 冲刺展示</title>
<style>
:root {{ --ink:#17271c; --muted:#6e7d72; --brand:#1f7a4d; --lime:#d7f48c; --line:rgba(30,60,40,.10); }}
* {{ box-sizing:border-box; }}
body {{ margin:0; color:var(--ink); background:radial-gradient(1100px 600px at 88% -8%,#e4f2cb 0%,transparent 58%),radial-gradient(900px 520px at -8% 6%,#fbf2d8 0%,transparent 54%),#f5f7ee;
       font-family:"Inter","PingFang SC","Microsoft YaHei",system-ui,sans-serif; line-height:1.6; }}
a {{ color:inherit; text-decoration:none; }}
.wrap {{ max-width:1180px; margin:0 auto; padding:28px 24px 60px; }}
.top {{ display:flex; justify-content:space-between; align-items:center; gap:16px; flex-wrap:wrap; margin-bottom:22px; }}
.brand {{ display:flex; align-items:center; gap:10px; font-weight:800; font-size:19px; }}
.mark {{ width:40px; height:40px; border-radius:13px; display:grid; place-items:center; background:linear-gradient(145deg,#2b9a63,#17623e); color:#e8fbc4; font-size:21px; font-family:"STKaiti","KaiTi",serif; }}
.topnav {{ display:flex; gap:18px; font-size:13px; color:var(--muted); font-weight:600; flex-wrap:wrap; }}
.hero {{ position:relative; overflow:hidden; border-radius:32px; padding:46px 50px 44px; color:#fff; background:linear-gradient(125deg,#123b28 0%,#1b5336 48%,#2b6b3a 100%); box-shadow:0 24px 60px rgba(18,60,35,.22); }}
.hero::before {{ content:""; position:absolute; right:-90px; top:-140px; width:520px; height:520px; border-radius:50%; background:radial-gradient(circle,rgba(210,249,157,.22),transparent 65%); }}
.eyebrow {{ margin:0 0 8px; color:#c7e99a; font-size:11px; font-weight:800; letter-spacing:2.6px; text-transform:uppercase; }}
.hero h1 {{ margin:0 0 14px; font-size:clamp(36px,4.4vw,56px); line-height:1.14; letter-spacing:-1.6px; }}
.hero h1 span {{ color:#d7f48c; }}
.hero p {{ margin:0; max-width:640px; color:rgba(255,255,255,.82); font-size:16px; }}
.hero-badges {{ display:flex; gap:8px; flex-wrap:wrap; margin-top:20px; }}
.hero-badges span {{ border:1px solid rgba(255,255,255,.2); background:rgba(255,255,255,.08); border-radius:999px; padding:6px 14px; font-size:12px; color:#d7f2c8; font-weight:600; }}
.hero-actions {{ display:flex; gap:12px; flex-wrap:wrap; margin-top:26px; position:relative; z-index:1; }}
.btn {{ display:inline-flex; align-items:center; gap:6px; padding:12px 22px; border-radius:999px; font-weight:700; font-size:14px; }}
.btn-lime {{ background:#d7f48c; color:#18361f; }} .btn-ghost {{ background:rgba(255,255,255,.1); border:1px solid rgba(255,255,255,.28); color:#fff; }}
.shot {{ margin-top:26px; border-radius:24px; overflow:hidden; border:1px solid var(--line); box-shadow:0 24px 60px rgba(18,60,35,.16); background:#fff; }}
.shot img {{ display:block; width:100%; height:auto; }}
.stats {{ display:grid; grid-template-columns:repeat(4,1fr); gap:16px; margin:20px 0 26px; }}
.stat {{ background:#fff; border:1px solid var(--line); border-radius:22px; padding:18px 22px; box-shadow:0 8px 24px rgba(26,63,39,.06); }}
.stat strong {{ display:block; font-size:32px; line-height:1.2; letter-spacing:-.8px; }} .stat span {{ font-size:12.5px; color:var(--muted); font-weight:600; }}
.cards {{ display:grid; grid-template-columns:repeat(2,1fr); gap:16px; }}
.card {{ display:block; background:#fff; border:1px solid var(--line); border-radius:22px; padding:22px 24px; box-shadow:0 8px 24px rgba(26,63,39,.06); transition:.2s; }}
.card:hover {{ transform:translateY(-3px); box-shadow:0 18px 40px rgba(26,63,39,.12); }}
.card .emoji {{ font-size:25px; }} .card h2 {{ font-size:20px; margin:6px 0 4px; letter-spacing:-.3px; }}
.card p {{ font-size:13px; color:var(--muted); margin:0; }}
.card .go {{ display:inline-block; margin-top:12px; font-size:12px; font-weight:800; color:var(--brand); }}
.foot {{ margin-top:30px; font-size:12px; color:var(--muted); display:flex; justify-content:space-between; gap:12px; flex-wrap:wrap; }}
@media (max-width:900px) {{ .stats {{ grid-template-columns:1fr 1fr; }} .cards {{ grid-template-columns:1fr; }} .hero {{ padding:30px 24px; }} }}
</style>
</head>
<body>
<div class="wrap">
  <div class="top">
    <a class="brand" href="index.html"><span class="mark">鲜</span>鲜知 · 冰箱食材管家</a>
    <nav class="topnav">
      <a href="beta-blog.html">Beta 博客</a><a href="https://www.cnblogs.com/ElysiaP/p/24023739">博客园发布</a><a href="test-report.html">测试报告</a>
      <a href="https://github.com/Eiysia-HYP/fridge-meal-agent/blob/main/docs/defense-outline.md">答辩提纲</a>
      <a href="beta-blog.md">Markdown 原稿</a><a href="{REPO_URL}">GitHub 仓库</a>
    </nav>
  </div>

  <section class="hero">
    <p class="eyebrow">SOFTWARE ENGINEERING · BETA SPRINT · 2026</p>
    <h1>会算鲜度的<br><span>冰箱多智能体</span></h1>
    <p>鲜知记得冰箱里有什么、什么快过期、今晚先吃谁。四个智能体——鲜度卫士、菜谱规划师、营养健康师、购物助手——在一次点击中协同完成一桌「清库存晚餐」。</p>
    <div class="hero-badges"><span>⏰ 47 条保鲜规则</span><span>👩‍🍳 27 道本地菜谱</span><span>🧪 127 条自动化测试</span><span>🧠 本地 + 大模型双引擎</span></div>
    <div class="hero-actions">
      <a class="btn btn-lime" href="{APP_URL}">🚀 打开在线应用</a>
      <a class="btn btn-ghost" href="beta-blog.html">📖 阅读 Beta 冲刺博客</a>
      <a class="btn btn-ghost" href="test-report.html">🧪 查看测试报告</a>
    </div>
  </section>

  <div class="shot"><img src="screenshots/02-dashboard-fold.png" alt="鲜知今日仪表盘截图"></div>

  <div class="stats">
    <div class="stat"><strong>47</strong><span>保鲜规则 · 140 个食材关键词</span></div>
    <div class="stat"><strong>27</strong><span>本地中文家常菜谱</span></div>
    <div class="stat"><strong>127</strong><span>自动化测试用例 · 全部通过</span></div>
    <div class="stat"><strong>6</strong><span>页面 · 响应式 · 双引擎</span></div>
  </div>

  <div class="cards">
    <a class="card" href="beta-blog.html"><span class="emoji">📖</span><h2>鲜知-beta冲刺</h2><p>Alpha 遗留问题的探索与解决、6 大特色功能截图、127 条测试、协作记录与成员体会。</p><span class="go">阅读博客 →</span></a>
    <a class="card" href="test-report.html"><span class="emoji">🧪</span><h2>自动化测试报告</h2><p>pytest + FastAPI TestClient：10 个测试模块、127 条用例全部通过，纯离线、每例独立临时数据库。</p><span class="go">查看报告 →</span></a>
    <a class="card" href="{APP_URL}"><span class="emoji">🚀</span><h2>在线体验</h2><p>FastAPI 实时应用：今日先吃榜、一键清库存晚餐、营养评估、对话改菜。无需 API Key 也能完整使用。</p><span class="go">打开应用 →</span></a>
    <a class="card" href="{REPO_URL}"><span class="emoji">💻</span><h2>GitHub 仓库</h2><p>完整代码、测试、文档与截图；push 自动运行 pytest（GitHub Actions）。</p><span class="go">查看源码 →</span></a>
  </div>

  <div class="foot"><span>鲜知 · 让冰箱里的每一份新鲜都不被辜负</span><span>团队：鲜知（侯宇鹏-3124005133）· 软件工程（2026 秋）</span></div>
</div>
</body>
</html>
"""


def build_index() -> None:
    (DOCS / "index.html").write_text(INDEX, encoding="utf-8")
    (DOCS / ".nojekyll").write_text("", encoding="utf-8")
    print("已生成 docs/index.html 与 docs/.nojekyll")


if __name__ == "__main__":
    build_blog()
    build_index()
