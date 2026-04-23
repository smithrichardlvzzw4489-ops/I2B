# I2B — automated trend → opportunity pipeline

This repo runs a **fully scripted** loop:

collect (Hacker News + RSS + Reddit) → dedupe → cluster → heuristic score → **TrendCard** + **Opportunity** exports (SQLite + per-run JSONL).

## Quickstart (Windows / macOS / Linux)

```bash
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -e ".[llm]"    # omit [llm] if you don't want OpenAI deps
copy .env.example .env     # then fill secrets (optional); see `.env.example` keys
i2b run
```

## 正式网站 / 生产部署

见 **[DEPLOY.md](DEPLOY.md)**：`Dockerfile` + `docker-compose.yml` + Nginx 示例 + 健康检查与说明。

**Windows 若提示找不到 `docker`命令**：未安装 Docker Desktop，或改用 **DEPLOY.md §0** 的无 Docker 启动方式（`deploy\windows-serve.ps1`）。

## Web UI（本地网站）

安装 web 依赖并启动：

```bash
pip install -e ".[web]"
i2b serve
```

默认监听 `0.0.0.0:8765`：本机打开 `http://127.0.0.1:8765`；其它设备用 `http://<电脑局域网IP>:8765`（需放行防火墙）。

界面为简体中文；趋势详情 `/trends/<数字>`，机会详情 `/opportunities/<数字>`。若详情打不开，请先确认已执行 `i2b run` 生成数据，并已安装 `[web]` 依赖后**重启** `i2b serve`。

正文标题可能保留英文原文以便对照来源。

Outputs:

- `data/i2b.sqlite3`
- `data/runs/<run_id>/*.jsonl`

## Automation

- **Local/Task Scheduler**: run `i2b run` on a schedule.
- **GitHub Actions**: see `.github/workflows/i2b-daily.yml` (uploads artifacts; add repo secrets for Reddit/OpenAI if desired).

## Notes

- Reddit collection is most reliable with **OAuth client credentials** (`REDDIT_CLIENT_ID` / `REDDIT_CLIENT_SECRET`).
- Respect third-party Terms of Service; this tool is intended for **public signals** and **rate-limited** access.

## Ranking behavior

- If any `TrendCard` clears `OPPORTUNITY_MIN_SCORE`, those become `Opportunity` rows.
- Otherwise the pipeline still emits the top `OPPORTUNITY_TOP_K` cards by score (relative ranking), tagged as `top_k_fallback` in the rationale.
