# 鲜知 · 冰箱食材管家

> 会算鲜度的冰箱多智能体 —— 让冰箱里的每一份新鲜都不被辜负
>
> **Beta 0.2** ｜ 软件工程（2026 秋）团队第四次作业 · Beta 冲刺 ｜ 团队：鲜知（侯宇鹏-3124005133）

![今日仪表盘](docs/screenshots/02-dashboard-fold.png)

## ✨ 在线体验

| 入口 | 地址 |
| --- | --- |
| 🚀 公网演示（FastAPI 应用） | <https://fridge-meal-agent-production.up.railway.app> |
| 📝 博客园发布：《鲜知-beta冲刺》 | <https://www.cnblogs.com/ElysiaP/p/24023739> |
| 📖 Beta 冲刺博客 | [docs/beta-blog.md](docs/beta-blog.md) · [HTML 版](https://eiysia-hyp.github.io/fridge-meal-agent/beta-blog.html) |
| 🧪 自动化测试报告 | [docs/test-report.html](docs/test-report.html) |
| 📦 代码仓库 | <https://github.com/Eiysia-HYP/fridge-meal-agent> |
| 🖥️ 静态展示站（GitHub Pages） | <https://eiysia-hyp.github.io/fridge-meal-agent/> |

> 在线体验部署在 **Railway**（免费试用：30 天 / $5 额度，**无需绑定信用卡**）。若实例休眠或试用到期，可按下方「快速开始」在本地一键启动。首次启动会自动写入 21 种带鲜度状态的演示食材。
>
> Railway 部署要点：源仓库 `Eiysia-HYP/fridge-meal-agent`（main 分支）；Railpack 自动检测 Python 并执行 `pip install -r requirements.txt`；Custom Start Command 为 `uvicorn app.main:app --host 0.0.0.0 --port $PORT`；Public Networking 目标端口 `8080`；无需配置任何环境变量。

## 🎯 这个项目解决什么问题

“冰箱里有什么、还能不能吃、今晚先吃什么、吃得健康吗”——这是每天做饭前的高频四问。只让大模型自由发挥，容易编造库存、忽略保质期和忌口。**鲜知** 把这些判断交给可复算的确定性引擎，再由四个智能体分工协作，大模型只在有 Key 时作为“意图理解 + 表达”的增强层。

| 智能体 | 职责 | 核心实现 |
| --- | --- | --- |
| ⏰ 鲜度卫士 | 保质期扫描、清理警报、今日先吃榜 | 47 条保鲜规则 / 140 个关键词；最佳赏味期 + 安全食用截止日；状态边界 |
| 👩‍🍳 菜谱规划师 | 临期优先配菜、忌口硬约束、换菜 | 27 道本地中文菜谱；匹配分 = 覆盖率×0.4 + urgent +12 / soon +8 + 偏好 |
| 💚 营养健康师 | 六类膳食结构评估、0–100 均衡分 | 参考《中国居民膳食指南（2022）》；家庭份量估算；已过期食材不计入 |
| 🛒 购物助手 | 主料缺口清单 | 计划所需主料 − 现有可用库存；按菜名标注来源、自动去重 |
| 🧭 总协调官 | 把四个角色串成一条可解释链路 | `coordinator.run_dinner()` 一键清库存晚餐；`resume_dinner()` 会话恢复 |

## 🔥 Beta 特色功能

### 1. 今日鲜度日报：今天先吃谁，一眼可见

![今日仪表盘](docs/screenshots/01-dashboard.png)

- 冰箱新鲜度环形分（82 分）、在库 / 优先吃 / 已过期 / 膳食均衡分四张统计卡；
- **清理警报**明确提示过期食材不可食用；**今日先吃榜**按到期时间从近到远排序，每行都给出“建议最佳食用日”和“最晚安全食用日”；
- 每行可一键「吃掉 1 份」，实时更新库存与鲜度。

### 2. 食材录入即自动估算保质期

![食材管理](docs/screenshots/03-inventory.png)

输入“三文鱼”等食材名，前端立即匹配保鲜知识库，自动回填分类、储存方式、保质期提示与保鲜小贴士；也可以手动修改。

![自动填充](docs/screenshots/04-inventory-autofill.png)

### 3. 杀手级功能：一键清库存晚餐（4 个智能体协同）

![清库存晚餐](docs/screenshots/05-dinner.png)

链路由 **鲜度卫士 → 菜谱规划师 → 营养健康师 → 购物助手** 依次完成，页面顶部完整展示四段协同记录：

- 鲜度扫描发现 8 项临期、1 项过期（过期酸奶不进入菜谱）；
- 为 2 人选出「主菜 + 配菜 + 主食或汤」，**优先用掉临期食材**；
- 每道菜给出推荐理由、已有食材、还缺主料、简单做法；
- 营养师给出均衡分与短板建议；购物助手做差集，换菜后购物清单与说明自动同步；
- 支持人数 / 忌口 / 偏好重新规划；在对话里换过的主菜，打开本页时仍是同一份计划。

### 4. 有记忆的对话，无 API Key 也能用

![对话](docs/screenshots/10-chat-modify.png)

- 支持“冰箱里还有什么？”“什么快过期了？”“今晚两个人吃什么？忌辣”“把主菜换成鱼”等自然语言；
- 记住人数、忌口、偏好与最近计划；改菜保留其他时段并同步购物清单；
- **本地协同引擎**：没有 `DASHSCOPE_API_KEY` 时也能完成全部核心功能；配置 Key 后自动启用 OpenAI 兼容的 Function Calling（10 个工具），模型调用失败时自动降级为本地引擎并在界面标明 `local-fallback`。

### 5. 营养健康师：冰箱的膳食体检

![营养健康师](docs/screenshots/06-health.png)

按《中国居民膳食指南（2022）》评估蔬菜、水果、谷薯、肉禽鱼蛋、奶类、大豆坚果六类食材的库存结构；输出克数、推荐区间、状态与可执行建议（如“奶类 250g / 300–500g，还差约 50g”）。

### 6. 菜谱匹配 + 外部菜谱缓存降级

![菜谱匹配](docs/screenshots/07-recipes.png)

27 道本地中文菜谱按「临期优先 + 库存覆盖率 + 偏好」实时打分；TheMealDB 保留为补充搜索，接口失败时使用缓存并显式提示。

### 7. 响应式 UI

390px 手机宽度下自动改为单列（见 [移动端截图](docs/screenshots/11-mobile-dashboard.png)）。

## 🏗️ 架构

```text
                     ┌──────────────────────────────────────────┐
  浏览器（Jinja2 + JS）│ 今日 / 食材 / 菜谱 / 健康 / 对话 / 晚餐  │
                     └──────────────────┬───────────────────────┘
                                        │ HTTP
                               ┌────────▼────────┐
                               │ FastAPI (main)  │
                               └───┬─────────┬───┘
                  /api/chat        │         │   /dinner、/health、/recipes…
                 ┌─────────────────▼──┐   ┌──▼─────────────────────────────┐
                 │  agent.chat()      │   │  coordinator.resume_dinner()    │
                 │  有 Key → LLM 工具 │   │  coordinator.kitchen_overview() │
                 │  无 Key / 异常 →    │   └──┬─────────────────────────────┘
                 │  local_agent       │      │
                 └─────────┬──────────┘      │
                           │                 │
             ┌─────────────▼─────────────────▼──────────────────┐
             │            coordinator 总协调官                   │
             │  鲜度卫士 → 菜谱规划师 → 营养健康师 → 购物助手       │
             └───────┬───────────┬───────────┬─────────────────┘
                     │           │           │
              ┌──────▼───┐ ┌─────▼──────┐ ┌─▼──────────────┐
              │shelf_life│ │local_recipes│ │ nutrition      │
              │47 条规则 │ │27 道菜谱    │ │ 六类膳食评估     │
              └──────┬───┘ └─────┬──────┘ └────────────────┘
                     └───────────┴──────────┐
                                ┌───────────▼───────────┐
                                │ SQLite: inventory …    │
                                │ sessions / messages /  │
                                │ recipes_cache          │
                                └───────────────────────┘
```

- **纯函数规则引擎**：`shelf_life.py` / `nutrition.py` / `local_recipes.py` 不依赖数据库、网络与大模型，可独立单元测试；
- **数据库自动迁移**：启动时 `init_db()` 为旧 `inventory` 表补齐 `category / storage / stored_on / best_before / shelf_life_days` 五列，旧数据按知识库回填；
- **双引擎聊天**：LLM 路径（OpenAI 兼容 Function Calling，10 个工具）与本地路径（意图路由 + 参数解析）共用同一套服务函数；`/api/chat` 返回 `mode`（`llm` / `local` / `local-fallback`）与 `agentTrace`。

## 🚀 快速开始

```bash
git clone https://github.com/Eiysia-HYP/fridge-meal-agent.git
cd fridge-meal-agent

python -m venv .venv
# Windows: .venv\Scripts\activate
source .venv/bin/activate

pip install -r requirements.txt
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

打开 <http://127.0.0.1:8000>。空库首次启动会自动写入 21 种演示食材（日期相对启动当天生成：牛奶今天到期、酸奶已过期 2 天等）。不想使用演示数据可设置 `SEED_DEMO=0` 后删除 `data/fridge.db`。

### 可选：启用大模型

复制 `.env.example` 为 `.env`，填入任意 OpenAI 兼容 Chat Completions 服务的 Key：

```dotenv
DASHSCOPE_API_KEY=sk-xxxx
DASHSCOPE_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1
DASHSCOPE_MODEL=qwen-plus
```

- **DeepSeek**：`DASHSCOPE_BASE_URL=https://api.deepseek.com/v1`，`DASHSCOPE_MODEL=deepseek-chat`
- **Kimi / Moonshot**：`DASHSCOPE_BASE_URL=https://api.moonshot.cn/v1`，`DASHSCOPE_MODEL=moonshot-v1-8k`
- 也支持通用别名 `LLM_API_KEY` / `LLM_BASE_URL` / `LLM_MODEL`
- **不配置也完整可用**：所有核心功能由本地协同引擎完成；配置后 `/chat` 自动切换为 Function Calling，调用异常则自动回退。

其余配置：`DB_PATH`（默认 `data/fridge.db`）、`SESSION_TTL_MINUTES=30`、`MAX_TOOL_ROUNDS=6`、`HTTP_TIMEOUT=8`、`SEED_DEMO=1`、`MEALDB_BASE_URL`、`MCP_ENDPOINT`。

## 🧪 自动化测试

```bash
python -m pytest -q --disable-warnings --junitxml=docs/junit.xml
# 127 passed in 13.28s

python scripts/build_test_report.py     # 由 junit.xml 生成 docs/test-report.html
```

![自动化测试报告](docs/screenshots/12-test-report.png)

- **127 条用例 · 10 个测试模块 · 全部通过**（约 13 秒），覆盖纯函数规则、库存服务、菜谱匹配、营养评估、总协调官、本地协同引擎、工具分发、FastAPI 接口与 Alpha planner 回归；
- 每个用例使用独立的临时 SQLite 数据库（`tests/conftest.py` 的 autouse fixture），隔离、可重复；
- 不访问外网：外部菜谱服务的成功缓存、离线缓存降级、无缓存告警均由 monkeypatch 模拟；
- 固定日期 `2026-12-19` 断言鲜度边界（-1/0/1/2/3/4/30 天），不依赖运行当天；
- 详细报告见 [docs/test-report.html](docs/test-report.html) 与 [docs/test-output.txt](docs/test-output.txt)。

## 🧭 页面与接口

| 方法与路径 | 说明 |
| --- | --- |
| `GET /` | 今日仪表盘：新鲜度分、统计卡、清理警报、今日先吃榜、智能体协同、临期菜谱 |
| `GET /inventory` | 我的冰箱：筛选、录入表单（自动填充保鲜知识库）、吃掉 / 删除 / 编辑 |
| `POST /inventory/add` · `/update` · `/consume` · `/delete` | 表单写操作（PRG 重定向 + 友好错误提示） |
| `GET /dinner` | 清库存晚餐协同页；无参数时优先恢复 `lastPlan`，带 `people / avoid / preference` 时重新规划 |
| `GET /health` | 营养健康师：六类评估 + 均衡分 + 建议（过期食材不计入） |
| `GET /recipes?q=` | 本地菜谱匹配 + 搜索；外部 TheMealDB 结果异步补充 |
| `GET /chat` · `POST /api/chat` | 对话页与聊天 API；`mode` ∈ `local` / `llm` / `local-fallback`；返回 `agentTrace` |
| `GET /api/freshness` · `/api/healthz` · `/api/recipes/external` | 鲜度 JSON、健康检查、外部菜谱 |

### 数据库

- `inventory`：在 Alpha 的 `id / name / quantity / unit / expires_on / updated_at` 基础上增量新增 `category / storage / stored_on / best_before / shelf_life_days`；
- `sessions / messages`：会话记忆（人数、忌口、偏好、最近计划、最近购物清单）与多轮消息；
- `recipes_cache`：TheMealDB 缓存。

## 📁 项目结构

```text
fridge-meal-agent/
├─ app/
│  ├─ main.py               # FastAPI 页面 + API
│  ├─ agent.py              # LLM Function Calling + 降级
│  ├─ tools.py              # 10 个工具的 schema 与 dispatch
│  ├─ config.py / db.py     # 配置、SQLite、增量迁移
│  ├─ mcp_server.py         # FastMCP 工具服务（可选）
│  └─ services/
│     ├─ shelf_life.py      # 鲜度引擎（纯函数）
│     ├─ nutrition.py       # 营养健康师（纯函数）
│     ├─ local_recipes.py   # 27 道本地菜谱 + 匹配/排序/换菜
│     ├─ coordinator.py     # 总协调官：四智能体协同
│     ├─ local_agent.py     # 本地协同引擎：意图路由 + 参数解析
│     ├─ inventory.py       # 库存服务 + 自动保质期
│     ├─ memory.py          # 会话记忆
│     ├─ planner.py         # Alpha 计划器（回归保留）
│     └─ recipes.py         # TheMealDB 搜索 + 缓存降级
├─ templates/               # dashboard / inventory / dinner / health / recipes / chat
├─ static/                  # style.css + chat.js
├─ tests/                   # 127 条 pytest 用例
├─ scripts/build_test_report.py
├─ docs/
│  ├─ beta-blog.md          # 《鲜知-beta冲刺》博客稿
│  ├─ test-report.html      # 自动化测试报告
│  ├─ junit.xml / test-output.txt
│  └─ screenshots/          # 13 张功能与测试截图
└─ .github/workflows/tests.yml  # push 自动跑 pytest
```

## 📚 Beta 冲刺文档

- **博客**：[《鲜知-beta冲刺》](docs/beta-blog.md)（Markdown 原稿，含 Alpha 遗留问题复盘、特色功能截图、自动化测试、协作记录与成员体会）
- **发布会 / 答辩提纲**：[docs/defense-outline.md](docs/defense-outline.md)（30 秒陈述、5 分钟流程、50 秒 PPT 结构、10 个 Q&A）
- **自动化测试报告**：[docs/test-report.html](docs/test-report.html)
- **在线展示站**：<https://eiysia-hyp.github.io/fridge-meal-agent/>
- **Alpha 仓库历史**：<https://github.com/Eiysia-HYP/fridge-meal-agent/commits/main>

## ⚠️ 已知限制与下一步

- **批次管理**：同名食材目前合并数量并以最新一次录入的日期为准，不能区分不同批次；下一步按批次建表并按“先到期先出”扣减；
- **大模型真实效果未量化**：演示环境未配置模型 Key，在线体验走本地协同引擎；配置 Key 后的 Function Calling 链路已实现并有异常降级测试，但缺少真实模型的回答质量 / 时延基线；
- **营养份量是估算**：1 个 / 1 把 / 1 盒的克重为常见家庭近似值，仅作方向性建议，不能用于医疗或精确营养管理；
- **部署**：当前线上实例运行在 Railway 试用账户（30 天 / $5 额度，无需绑卡）；额度到期或停机后需要重新部署或本地运行；尚未实现账号体系、多用户隔离与持久化卷；
- **硬件联动**：温湿度 / 门磁传感器接口与动态保鲜期属于未来规划，本期未实现。

## 👤 团队

- **团队名称**：鲜知
- **团队成员**：侯宇鹏-3124005133（个人独立完成；AI 编程助手参与方案讨论与部分代码/测试草稿，最终方案取舍与验收由本人完成）
- **课程**：软件工程（2026 秋）· 计科 24 级 56 班
- **作业**：[团队第四次作业：beta冲刺](https://edu.cnblogs.com/campus/gdgy/Class56-Grade2024-CS/homework/16789)

---

*鲜知 · 让冰箱里的每一份新鲜都不被辜负。*
