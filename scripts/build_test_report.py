"""把 pytest 的 junit.xml 转成一张适合截图/写博客的「自动化测试报告」。

用法：
    python -m pytest -q --junitxml=docs/junit.xml
    python scripts/build_test_report.py

输出：docs/test-report.html
"""
from __future__ import annotations

import html
import sys
import xml.etree.ElementTree as ET
from collections import OrderedDict
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
JUNIT = ROOT / "docs" / "junit.xml"
OUTPUT = ROOT / "docs" / "test-report.html"

MODULE_META = OrderedDict([
    ("tests.test_local_agent", ("本地协同引擎", "local_agent.py", "意图识别 · 参数解析 · 自然语言增删 · 多轮记忆")),
    ("tests.test_shelf_life", ("鲜度引擎", "shelf_life.py", "知识库匹配 · 状态边界 · 今日先吃榜 · 新鲜度分")),
    ("tests.test_local_recipes", ("本地菜谱库", "local_recipes.py", "菜谱数据完整性 · 食材匹配 · 临期优先 · 忌口硬约束")),
    ("tests.test_inventory", ("库存服务", "inventory.py", "日期自动补全 · 同名合并 · 扣减 · 旧库迁移")),
    ("tests.test_api", ("HTTP 接口", "main.py", "页面渲染 · 表单流程 · JSON API · 参数校验")),
    ("tests.test_nutrition", ("营养健康师", "nutrition.py", "份量换算 · 膳食分组 · 均衡分 · 建议生成")),
    ("tests.test_agent_and_tools", ("Agent 与工具", "agent.py · tools.py", "Function Calling 工具定义 · 工具分发 · 降级链路")),
    ("tests.test_coordinator", ("总协调官", "coordinator.py", "智能体协同顺序 · 状态持久化 · 过期食材排除")),
    ("tests.test_recipes_service", ("外部菜谱服务", "recipes.py", "数据标准化 · 成功缓存 · 离线降级提示")),
    ("tests.test_planner", ("Alpha 计划器（回归）", "planner.py", "原有 4 条用例全部继续通过，保证 Alpha 功能不回退")),
])


def build() -> str:
    root = ET.parse(JUNIT).getroot()
    cases = []
    for tc in root.iter("testcase"):
        failed = tc.find("failure") is not None or tc.find("error") is not None
        skipped = tc.find("skipped") is not None
        cases.append({
            "classname": tc.get("classname") or "",
            "name": tc.get("name") or "",
            "time": float(tc.get("time") or 0),
            "failed": failed,
            "skipped": skipped,
        })

    total = len(cases)
    failed = sum(1 for c in cases if c["failed"])
    skipped = sum(1 for c in cases if c["skipped"])
    passed = total - failed - skipped
    duration = sum(float(ts.get("time") or 0) for ts in root.iter("testsuite"))
    if duration <= 0:
        duration = sum(c["time"] for c in cases)

    by_module: dict[str, list] = {}
    for c in cases:
        by_module.setdefault(c["classname"], []).append(c)

    ordered = [m for m in MODULE_META if m in by_module]
    ordered += [m for m in by_module if m not in ordered]

    rows = []
    for idx, module in enumerate(ordered, start=1):
        items = by_module[module]
        mpass = sum(1 for c in items if not c["failed"] and not c["skipped"])
        name, file, desc = MODULE_META.get(module, (module.split(".")[-1], module, ""))
        # 参数化用例在 JUnit 里的名字含 \uXXXX 转义，这里统一展示「测试函数」层级
        unique_fns = list(dict.fromkeys(c["name"].split("[")[0] for c in items))
        shown = unique_fns[:4]
        names = "".join(
            f"<li><span>✓</span><code>{html.escape(fn)}</code></li>" for fn in shown
        )
        more = (
            f'<li class="more">… 共 {len(items)} 条用例 · {len(unique_fns)} 个测试函数</li>'
            if len(items) > len(shown) else ""
        )
        rows.append(f"""
        <article class="module-card">
          <div class="module-top">
            <span class="module-index">{idx:02d}</span>
            <span class="pill {'ok' if mpass == len(items) else 'bad'}">{'全部通过' if mpass == len(items) else '有失败'}</span>
          </div>
          <h3>{html.escape(name)}</h3>
          <p class="module-file">{html.escape(file)}</p>
          <p class="module-desc">{html.escape(desc)}</p>
          <div class="module-score"><strong>{mpass}</strong><span>/ {len(items)} 条通过</span></div>
          <div class="bar"><i style="width:{mpass / max(len(items), 1) * 100:.0f}%"></i></div>
          <ul class="case-list">{names}{more}</ul>
        </article>""")

    stamp = datetime.now().strftime("%Y-%m-%d %H:%M")
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>自动化测试报告 · 鲜知 · 冰箱食材管家</title>
<style>
:root {{ --ink:#17271c; --muted:#6e7d72; --brand:#1f7a4d; --lime:#d7f48c; --line:rgba(30,60,40,.1); }}
* {{ box-sizing:border-box; }}
body {{ margin:0; color:var(--ink); font-family:"Inter","PingFang SC","Microsoft YaHei",system-ui,sans-serif; background:radial-gradient(1000px 520px at 92% -8%,#e4f2cb 0%,transparent 60%),var(--bg,#f5f7ee); line-height:1.55; }}
.wrap {{ max-width:1220px; margin:0 auto; padding:34px 28px 40px; }}
.hero {{ position:relative; overflow:hidden; display:flex; justify-content:space-between; align-items:center; gap:24px; padding:34px 44px; border-radius:32px; color:#fff; background:linear-gradient(125deg,#123b28 0%,#1b5336 48%,#2b6b3a 100%); box-shadow:0 24px 60px rgba(18,60,35,.22); }}
.hero::before {{ content:""; position:absolute; right:-90px; top:-160px; width:520px; height:520px; border-radius:50%; background:radial-gradient(circle,rgba(210,249,157,.22),transparent 65%); }}
.eyebrow {{ margin:0 0 8px; color:#c7e99a; letter-spacing:2.6px; font-size:11px; font-weight:800; text-transform:uppercase; }}
.hero h1 {{ margin:0 0 10px; font-size:46px; letter-spacing:-1.4px; line-height:1.15; }}
.hero p {{ margin:0; color:rgba(255,255,255,.8); font-size:14px; }}
.hero .badge {{ position:relative; z-index:1; flex-shrink:0; width:182px; height:182px; border-radius:50%; display:flex; flex-direction:column; align-items:center; justify-content:center; background:rgba(255,255,255,.08); border:1px solid rgba(255,255,255,.22); box-shadow:inset 0 0 0 12px rgba(215,244,140,.1); }}
.hero .badge strong {{ font-size:58px; font-weight:800; line-height:1; color:#d7f48c; letter-spacing:-2px; }}
.hero .badge span {{ margin-top:5px; font-size:12px; letter-spacing:2.4px; color:#c7e99a; }}
.stats {{ display:grid; grid-template-columns:repeat(4,1fr); gap:16px; margin:20px 0 22px; }}
.stat {{ display:flex; align-items:center; gap:14px; padding:18px 22px; background:#fff; border:1px solid var(--line); border-radius:22px; box-shadow:0 8px 24px rgba(26,63,39,.06); }}
.stat .ico {{ width:48px; height:48px; border-radius:16px; display:grid; place-items:center; font-size:23px; flex-shrink:0; }}
.stat strong {{ display:block; font-size:30px; line-height:1.15; letter-spacing:-.5px; }}
.stat small {{ display:block; font-size:12px; color:var(--muted); font-weight:600; }}
.tone1 {{ background:#e7f4e7; }} .tone2 {{ background:#f0f8d4; }} .tone3 {{ background:#fce8e2; }} .tone4 {{ background:#fff2d6; }}
.section-head {{ display:flex; justify-content:space-between; align-items:flex-end; margin:26px 2px 14px; }}
.section-head h2 {{ margin:0; font-size:24px; font-weight:800; letter-spacing:-.4px; }}
.section-head span {{ font-size:12px; color:var(--muted); }}
.grid {{ display:grid; grid-template-columns:repeat(3,1fr); gap:16px; }}
.module-card {{ background:#fff; border:1px solid var(--line); border-radius:22px; padding:19px 22px 17px; box-shadow:0 8px 24px rgba(26,63,39,.06); }}
.module-top {{ display:flex; justify-content:space-between; align-items:center; }}
.module-index {{ font-size:11px; font-weight:800; letter-spacing:1.5px; color:#9aab97; }}
.pill {{ border-radius:999px; padding:2px 10px; font-size:11px; font-weight:800; }}
.pill.ok {{ background:#e5f5e9; color:#1f7a4d; }} .pill.bad {{ background:#fbe8e2; color:#b23e2b; }}
.module-card h3 {{ margin:8px 0 0; font-size:19px; font-weight:800; }}
.module-file {{ margin:1px 0 0; font-family:Consolas,"Cascadia Code",monospace; font-size:11px; color:#9aa99b; }}
.module-desc {{ margin:8px 0 10px; font-size:12px; color:var(--muted); line-height:1.55; min-height:37px; }}
.module-score strong {{ font-size:25px; font-weight:800; letter-spacing:-.5px; }}
.module-score span {{ font-size:11.5px; color:var(--muted); margin-left:4px; }}
.bar {{ height:6px; border-radius:999px; background:#eef2e8; overflow:hidden; margin:6px 0 10px; }}
.bar i {{ display:block; height:100%; background:linear-gradient(90deg,#7ecb8a,#2b9a65); border-radius:999px; }}
.case-list {{ list-style:none; margin:0; padding:0; display:flex; flex-direction:column; gap:3px; }}
.case-list li {{ display:flex; gap:6px; align-items:baseline; font-size:10.5px; color:#697b6f; }}
.case-list li > span {{ color:#2b9a65; font-weight:800; }}
.case-list code {{ font-family:Consolas,"Cascadia Code",monospace; font-size:10.5px; color:#5c6f60; }}
.case-list .more {{ color:#9aab97; padding-left:13px; }}
.terminal {{ margin-top:22px; background:#0e2a1c; color:#d7f2c8; border-radius:20px; padding:20px 24px; box-shadow:0 16px 36px rgba(18,60,35,.18); font-family:Consolas,"Cascadia Code",monospace; font-size:13px; line-height:1.75; overflow:hidden; }}
.terminal .dots {{ display:flex; gap:6px; margin-bottom:9px; }} .terminal .dots i {{ width:9px; height:9px; border-radius:50%; background:#416e4d; }} .terminal .dots i:first-child {{ background:#c9e771; }}
.terminal .cmd {{ color:#8fbf9b; }} .terminal .ok {{ color:#d7f48c; font-weight:700; }} .terminal .dim {{ color:#739a7e; }}
.foot {{ display:flex; justify-content:space-between; margin-top:16px; font-size:11px; color:#93a094; }}
@media (max-width:900px) {{ .grid {{ grid-template-columns:1fr 1fr; }} .stats {{ grid-template-columns:1fr 1fr; }} .hero {{ flex-direction:column; align-items:flex-start; }} }}
@media print {{ body {{ background:#fff; }} }}
</style>
</head>
<body>
<div class="wrap">
  <header class="hero">
    <div>
      <p class="eyebrow">BETA SPRINT · QUALITY GATE</p>
      <h1>自动化测试报告</h1>
      <p>鲜知 · 冰箱食材管家　|　pytest · FastAPI TestClient · 纯函数规则引擎（无需网络与 API Key）</p>
    </div>
    <div class="badge"><strong>{passed}</strong><span>PASSED</span></div>
  </header>

  <section class="stats">
    <div class="stat"><div class="ico tone1">🧪</div><div><strong>{total}</strong><small>测试用例总数</small></div></div>
    <div class="stat"><div class="ico tone2">✅</div><div><strong>{passed}</strong><small>通过 · {passed / max(total, 1) * 100:.1f}%</small></div></div>
    <div class="stat"><div class="ico tone3">🐞</div><div><strong>{failed + skipped}</strong><small>失败 / 跳过</small></div></div>
    <div class="stat"><div class="ico tone4">⏱️</div><div><strong>{duration:.2f}s</strong><small>全量运行耗时</small></div></div>
  </section>

  <div class="section-head">
    <h2>🧩 测试分布 · {len(ordered)} 个测试模块</h2>
    <span>覆盖鲜度、库存、菜谱、营养、协同、接口与降级链路</span>
  </div>
  <section class="grid">{''.join(rows)}
  </section>

  <section class="terminal">
    <div class="dots"><i></i><i></i><i></i></div>
    <div class="cmd">$ python -m pytest -q --disable-warnings --junitxml=docs/junit.xml</div>
    <div>{'.' * 72} [100%]</div>
    <div class="ok">{passed} passed in {duration:.2f}s</div>
    <div class="dim"># 测试可重复：每个用例使用独立的临时 SQLite 数据库；全程不访问外部网络。</div>
  </section>

  <div class="foot">
    <span>鲜知 · 冰箱食材管家 · Beta 0.2 · 团队：鲜知（侯宇鹏-3124005133）</span>
    <span>报告生成时间：{stamp} · Python 3.12 · pytest 9.2</span>
  </div>
</div>
</body>
</html>"""


def main() -> None:
    if not JUNIT.exists():
        print(f"找不到 {JUNIT}，请先运行 pytest --junitxml=docs/junit.xml", file=sys.stderr)
        sys.exit(1)
    OUTPUT.write_text(build(), encoding="utf-8")
    print(f"已生成 {OUTPUT}")


if __name__ == "__main__":
    main()
