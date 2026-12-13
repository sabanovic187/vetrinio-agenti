"""Alati koje agenti dobijaju, po ulozi."""
from __future__ import annotations

import datetime as dt

from . import actions, config, db, rotation
from .llm import Agent, Tool
from .tools import mcp_remote, shopify


def _s(props: dict, required: list[str] | None = None) -> dict:
    return {"type": "object", "properties": props, "required": required or []}


STR, INT, NUM, OBJ, BOOL = {"type": "string"}, {"type": "integer"}, {"type": "number"}, {"type": "object"}, {"type": "boolean"}


def common_tools(brand: str | None, agent: str, client) -> dict[str, Tool]:
    def kpi_history(days: int = 14, channel: str | None = None, category: str | None = None):
        sql = "SELECT day, channel, category, metric, value FROM kpi_daily WHERE day >= %s"
        params: list = [dt.date.today() - dt.timedelta(days=days)]
        if brand:
            sql += " AND brand = %s"
            params.append(brand)
        if channel:
            sql += " AND channel = %s"
            params.append(channel)
        if category is not None:
            sql += " AND category = %s"
            params.append(category)
        return db.query(sql + " ORDER BY day, channel, category, metric", tuple(params))

    def save_note(topic: str, body: str):
        db.execute("INSERT INTO notes (brand, agent, topic, body) VALUES (%s,%s,%s,%s)", (brand, agent, topic, body))
        return "Sačuvano."

    def read_notes(topic: str | None = None, limit: int = 20):
        sql, params = "SELECT agent, topic, body, created_at FROM notes WHERE (%s::text IS NULL OR brand = %s OR brand IS NULL)", [brand, brand]
        if topic:
            sql += " AND topic ILIKE %s"
            params.append(f"%{topic}%")
        return db.query(sql + " ORDER BY id DESC LIMIT %s", (*params, limit))

    def save_creative(kind: str, body: str, language: str = "en", title: str | None = None, meta: dict | None = None):
        row = db.one("INSERT INTO creatives (brand, agent, kind, language, title, body, meta) "
                     "VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING id",
                     (brand, agent, kind, language, title, body, meta or {}))
        return {"creative_id": row["id"]}

    def list_creatives(status: str | None = None, kind: str | None = None, limit: int = 30):
        sql, params = "SELECT id, agent, kind, language, title, body, meta, status, performance, created_at FROM creatives WHERE (%s::text IS NULL OR brand = %s)", [brand, brand]
        if status:
            sql += " AND status = %s"
            params.append(status)
        if kind:
            sql += " AND kind = %s"
            params.append(kind)
        return db.query(sql + " ORDER BY id DESC LIMIT %s", (*params, limit))

    def make_product_video(product_id: str, scene: str, motion: str):
        from .tools import video
        try:
            return video.produce(brand, product_id, scene, motion, client=client)
        except video.VideoError as e:
            return {"error": str(e)}

    def propose_action(action_type: str, payload: dict, reason: str):
        return actions.propose(brand, agent, action_type, payload, reason, client=client)

    def action_status(limit: int = 20):
        return db.query("SELECT id, agent, action_type, status, reason, created_at FROM actions "
                        "WHERE (%s::text IS NULL OR brand = %s) ORDER BY id DESC LIMIT %s", (brand, brand, limit))

    return {t.name: t for t in [
        Tool("kpi_history", "KPI iz baze za zadnjih N dana (po kanalu, kategoriji i metrici; category '' = cijela prodavnica).",
             _s({"days": INT, "channel": STR, "category": STR}), kpi_history),
        Tool("rotation_plan", "Plan rotacije za ovu sedmicu: kategorije u testu (s budžetom), pobjednici, organski raspored.",
             _s({}), lambda: rotation.current_plan(brand) if brand else None),
        Tool("category_states", "Status svake kategorije (waiting | testing | winner | paused), od kad, hero proizvodi.",
             _s({}), lambda: db.query("SELECT category, status, since, last_tested, hero_products, note FROM category_state "
                                     "WHERE brand = %s ORDER BY category", (brand,)) if brand else []),
        Tool("make_product_video",
             "Napravi AI video proizvoda (uspravni 9:16, 5-8 s) iz prave fotografije: scena -> video (Seedance 2.0, "
             "rezerva Veo 3.1) -> automatska provjera da je proizvod isti. Traje par minuta i košta ~1-3 $; dnevni i "
             "mjesečni limit se sami provjeravaju. 'scene' = gdje proizvod stoji (okruženje, svjetlo, raspoloženje), "
             "'motion' = pokret kamere/scene. Na engleskom. Vraća creative_id za social.publish_post.",
             _s({"product_id": STR, "scene": STR, "motion": STR}, ["product_id", "scene", "motion"]), make_product_video),
        Tool("save_note", "Sačuvaj bilješku (zaključak, istraživanje, naučena lekcija) u zajedničku memoriju.",
             _s({"topic": STR, "body": STR}, ["topic", "body"]), save_note),
        Tool("read_notes", "Pročitaj bilješke iz zajedničke memorije, opcionalno po temi.",
             _s({"topic": STR, "limit": INT}), read_notes),
        Tool("save_creative", "Sačuvaj kreativu kao nacrt. kind: ad_copy | post | email | article | image_brief | video_brief | product_copy.",
             _s({"kind": STR, "body": STR, "language": STR, "title": STR, "meta": OBJ}, ["kind", "body"]), save_creative),
        Tool("list_creatives", "Lista kreativa brenda (status: draft | approved | published).",
             _s({"status": STR, "kind": STR, "limit": INT}), list_creatives),
        Tool("propose_action",
             "Predloži radnju prema vani (objava, popust, oglas, mejl...). Ide kroz Kontrolora i pravila; "
             "rezultat je executed, awaiting_approval ili blocked. Za ads.* / email.* navedi u payload-u "
             "'server', 'tool' i 'args' za MCP poziv, plus brojke koje Kontrolor traži.",
             _s({"action_type": STR, "payload": OBJ, "reason": STR}, ["action_type", "payload", "reason"]), propose_action),
        Tool("action_status", "Zadnje predložene radnje brenda i njihov status.", _s({"limit": INT}), action_status),
    ]}


def shopify_tools(brand: str) -> dict[str, Tool]:
    return {t.name: t for t in [
        Tool("shopify_kpi", "Prodaja za jedan dan iz Shopifyja (prihod, narudžbe, AOV, novi kupci, top proizvodi).",
             _s({"day": {"type": "string", "description": "YYYY-MM-DD"}}, ["day"]),
             lambda day: shopify.kpi_for_day(brand, dt.date.fromisoformat(day))),
        Tool("shopify_products", "Lista proizvoda (opcionalno Shopify search upit, npr. 'tag:zima').",
             _s({"search": STR, "limit": INT}), lambda search=None, limit=100: shopify.list_products(brand, search, limit)),
        Tool("shopify_product", "Detalji jednog proizvoda po GID-u.",
             _s({"product_id": STR}, ["product_id"]), lambda product_id: shopify.get_product(brand, product_id)),
    ]}


def record_kpi_tool(brand: str) -> Tool:
    cats = set(config.settings().get("categories", {})) | {"", "nerazvrstano"}

    def record_kpi(channel: str, metric: str, value: float, day: str, category: str = ""):
        if category not in cats:
            return f"Nepoznata kategorija '{category}'. Dozvoljene: {', '.join(sorted(c for c in cats if c))} ili '' za cijelu prodavnicu."
        db.execute("INSERT INTO kpi_daily (day, brand, channel, category, metric, value) VALUES (%s,%s,%s,%s,%s,%s) "
                   "ON CONFLICT (day, brand, channel, category, metric) DO UPDATE SET value = EXCLUDED.value",
                   (dt.date.fromisoformat(day), brand, channel, category, metric, value))
        return "Upisano."
    return Tool("record_kpi", "Upiši jednu KPI vrijednost (npr. channel=meta, metric=spend, category=pets; "
                "category '' = cijela prodavnica).",
                _s({"channel": STR, "metric": STR, "value": NUM, "day": STR, "category": STR},
                   ["channel", "metric", "value", "day"]), record_kpi)


def director_tools() -> dict[str, Tool]:
    def create_task(brand: str, agent: str, title: str, brief: str, due_date: str | None = None):
        if agent not in AGENTS:
            return f"Nepoznat agent '{agent}'. Dozvoljeni: {', '.join(AGENTS)}"
        row = db.one("INSERT INTO tasks (brand, agent, title, brief, due_date) VALUES (%s,%s,%s,%s,%s) RETURNING id",
                     (brand, agent, title, brief, due_date))
        return {"task_id": row["id"]}

    def list_tasks(status: str | None = "open", limit: int = 50):
        if status:
            return db.query("SELECT id, brand, agent, title, status, due_date, result FROM tasks WHERE status = %s "
                            "ORDER BY id DESC LIMIT %s", (status, limit))
        return db.query("SELECT id, brand, agent, title, status, due_date, result FROM tasks ORDER BY id DESC LIMIT %s", (limit,))

    def run_costs(days: int = 7):
        return db.query("SELECT agent, model, count(*) AS runs, sum(input_tokens) AS input_tokens, "
                        "sum(output_tokens) AS output_tokens FROM agent_runs WHERE started_at >= now() - %s * interval '1 day' "
                        "GROUP BY agent, model ORDER BY agent", (days,))

    return {t.name: t for t in [
        Tool("create_task", "Dodijeli zadatak agentu.",
             _s({"brand": STR, "agent": STR, "title": STR, "brief": STR, "due_date": STR},
                ["brand", "agent", "title", "brief"]), create_task),
        Tool("list_tasks", "Lista zadataka (status: open | running | done | failed).",
             _s({"status": STR, "limit": INT}), list_tasks),
        Tool("run_costs", "Potrošnja tokena po agentu za zadnjih N dana.", _s({"days": INT}), run_costs),
    ]}


# Koji agent dobija koje alate i koje MCP servere (samo čitanje)
AGENTS: dict[str, dict] = {
    "director":       {"tools": ["kpi_history", "rotation_plan", "category_states", "read_notes", "save_note", "list_creatives", "action_status"], "shopify": False, "mcp": []},
    "analyst":        {"tools": ["kpi_history", "category_states", "save_note", "read_notes"], "shopify": True, "record_kpi": True,
                       "mcp": ["meta_ads", "klaviyo", "google_ads"]},
    "researcher":     {"tools": ["save_note", "read_notes"], "shopify": True, "mcp": [], "web_search": True},
    "copywriter":     {"tools": ["save_creative", "list_creatives", "read_notes", "kpi_history", "rotation_plan"], "shopify": True, "mcp": []},
    "visual":         {"tools": ["save_creative", "list_creatives", "read_notes", "rotation_plan", "make_product_video"], "shopify": True, "mcp": []},
    "social":         {"tools": ["rotation_plan", "list_creatives", "make_product_video", "propose_action", "action_status", "read_notes", "save_note"], "shopify": True, "mcp": []},
    "media_buyer":    {"tools": ["kpi_history", "rotation_plan", "category_states", "list_creatives", "propose_action", "action_status", "read_notes", "save_note"],
                       "shopify": False, "mcp": ["meta_ads", "google_ads"]},
    "email":          {"tools": ["list_creatives", "save_creative", "propose_action", "action_status", "read_notes"],
                       "shopify": True, "mcp": ["klaviyo"]},
    "seo":            {"tools": ["save_creative", "list_creatives", "propose_action", "action_status", "read_notes"],
                       "shopify": True, "mcp": []},
    "shop_support":   {"tools": ["propose_action", "action_status", "read_notes", "save_note"], "shopify": True, "mcp": []},
}


def agent_tools(agent: str, brand: str | None, client) -> list[Tool]:
    """Svi lokalni alati jednog agenta (isti spisak koristi i izolovani skill kontejner)."""
    spec = AGENTS[agent]
    common = common_tools(brand, agent, client)
    tools = [common[n] for n in spec["tools"]]
    if brand and spec.get("shopify"):
        tools += list(shopify_tools(brand).values())
    if brand and spec.get("record_kpi"):
        tools.append(record_kpi_tool(brand))
    if agent == "director":
        tools += list(director_tools().values())
    return tools


def record_run(r: dict) -> None:
    db.execute("INSERT INTO agent_runs (brand, agent, job, model, input_tokens, output_tokens, tool_calls, status, "
               "summary, error, finished_at) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s, now())",
               (r["brand"], r["agent"], r["job"], r["model"], r.get("input_tokens", 0), r.get("output_tokens", 0),
                r.get("tool_calls", 0), r["status"], r.get("summary"), r.get("error")))


def _mark_live(agent: str, job: str | None, task: str | None) -> None:
    """Ko trenutno radi i na čemu (za Kancelariju). Nikad ne smije srušiti agenta."""
    try:
        db.execute("CREATE TABLE IF NOT EXISTS agent_live (agent TEXT PRIMARY KEY, job TEXT, task TEXT, "
                   "started_at TIMESTAMPTZ NOT NULL DEFAULT now())")
        if task is None:
            db.execute("DELETE FROM agent_live WHERE agent = %s", (agent,))
        else:
            db.execute("INSERT INTO agent_live (agent, job, task, started_at) VALUES (%s, %s, %s, now()) "
                       "ON CONFLICT (agent) DO UPDATE SET job = EXCLUDED.job, task = EXCLUDED.task, started_at = now()",
                       (agent, job, task[:300]))
    except Exception:  # noqa: BLE001
        pass


def _tracked(agent_obj, agent: str, job: str | None):
    run = agent_obj.run

    def wrapped(task: str, *a, **kw):
        _mark_live(agent, job, task.strip().split("\n")[0])
        try:
            return run(task, *a, **kw)
        finally:
            _mark_live(agent, job, None)
    agent_obj.run = wrapped
    return agent_obj


def build_agent(agent: str, brand: str | None, *, job: str | None = None, client=None):
    return _tracked(_build_agent(agent, brand, job=job, client=client), agent, job)


def _build_agent(agent: str, brand: str | None, *, job: str | None = None, client=None):
    """Agent sa skillovima radi u izolovanom kontejneru; ostali rade ovdje."""
    if agent in config.settings().get("skill_agents", {}) and config.env("SKILL_RUNNER_URL"):
        from .remote_agent import RemoteSkillAgent
        return RemoteSkillAgent(agent, brand, job=job)

    import anthropic

    spec = AGENTS[agent]
    client = client or anthropic.Anthropic()
    a = Agent(agent, brand, agent_tools(agent, brand, client), job=job, client=client,
              mcp=mcp_remote.toolsets(spec["mcp"]), recorder=record_run)
    if spec.get("web_search"):
        a.server_tools = config.settings().get("server_tools", [])
    return a
