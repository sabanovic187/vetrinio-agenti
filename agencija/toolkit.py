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

    def inspect_product_images(product_id: str):
        from .tools import shopify, video
        p = shopify.get_product(brand, product_id)
        if not p:
            return {"error": "Proizvod nije nađen."}
        try:
            return video.inspect_images(p, client)
        except Exception as e:  # noqa: BLE001
            return {"error": f"Pregled slika nije uspio: {e}"}

    def merchant_issues(limit: int = 50):
        from .tools import merchant
        try:
            return merchant.issues(limit)
        except merchant.MerchantError as e:
            return {"error": str(e)}

    def vibiz_queue():
        from .tools import vibiz
        try:
            return vibiz.queue()
        except vibiz.VibizError as e:
            return {"error": str(e)}

    def vibiz_draft_post(platforms: list, text: str, hashtags: list | None = None, images: list | None = None,
                         creative_ids: list | None = None, title: str | None = None, link: str | None = None):
        from .tools import social, vibiz
        try:
            return vibiz.draft_from_payload(brand, {"platforms": platforms, "text": text, "hashtags": hashtags or [],
                                                    "images": images or [], "creative_ids": creative_ids or [],
                                                    "title": title, "link": link})
        except (vibiz.VibizError, social.SocialError) as e:
            return {"error": str(e)}

    def make_instagram_image(product_id: str, scene: str):
        from .tools import igimage, video
        try:
            return igimage.produce(brand, product_id, scene, client=client)
        except video.VideoError as e:
            return {"error": str(e)}

    def make_product_slideshow(product_id: str, scenes: list, hook: str):
        from .tools import slideshow, video
        try:
            return slideshow.produce(brand, product_id, scenes, hook, client=client)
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
             "rezerva Veo 3.1) -> automatska provjera da je proizvod isti. Traje par minuta i košta ~1,7-3,5 $ (i kad ne uspije). "
             "Zovi ga NAJVIŠE JEDNOM po objavi: ako vrati grešku, NE pokušavaj ponovo s drugim proizvodom, nego napravi "
             "foto-objavu. Dnevni i mjesečni limit se sami provjeravaju. 'scene' = gdje proizvod stoji (okruženje, svjetlo, raspoloženje), "
             "'motion' = pokret kamere/scene. Na engleskom. Vraća creative_id za social.publish_post.",
             _s({"product_id": STR, "scene": STR, "motion": STR}, ["product_id", "scene", "motion"]), make_product_video),
        Tool("inspect_product_images",
             "Pogledaj fotografije proizvoda (AI vid): za svaku kaže da li je bijela/obična pozadina, kolaž ili tekst, "
             "prikazuje li stvari kojih nema u opisu, i da li je upotrebljiva za objavu. Vraća usable_urls. "
             "OBAVEZNO prije svake foto-objave: u objavu stavi samo slike iz usable_urls.",
             _s({"product_id": STR}, ["product_id"]), inspect_product_images),
        Tool("merchant_issues",
             "Google Merchant Center: koliko je proizvoda odobreno/odbijeno/na čekanju, najčešći problemi i lista "
             "proizvoda s problemima (sa shopify_product_id). Samo čitanje.",
             _s({"limit": INT}), merchant_issues),
        Tool("vibiz_queue", "Objave koje je Vibiz napravio: nacrti, zakazane i neuspjele (tekst do 140 znakova, mreže).",
             _s({}), vibiz_queue),
        Tool("vibiz_draft_post",
             "JEDINI način objavljivanja na društvene mreže (Instagram, Facebook, TikTok, Pinterest): ostavlja NACRT "
             "u Vibiz kalendaru, vlasnik ga pregleda i objavi u Vibizu. Ništa ne izlazi bez njega. "
             "platforms: lista od instagram|facebook|tiktok|pinterest (jedan proizvod, ista kreativa). "
             "text: opis na engleskom, udica u prvom redu, TAČNA cijena sa Shopify-a ('from X EUR' za varijante). "
             "images: URL-ovi sa cdn.shopify.com ili putanje AI slika; ILI creative_ids kreativa (slike ili video). "
             "Za pinterest obavezno title (do 100 znakova, ključne riječi) i link https://vetrinio.com/products/<handle>.",
             _s({"platforms": {"type": "array", "items": STR}, "text": STR, "hashtags": {"type": "array", "items": STR},
                 "images": {"type": "array", "items": STR}, "creative_ids": {"type": "array", "items": INT},
                 "title": STR, "link": STR}, ["platforms", "text"]),
             vibiz_draft_post),
        Tool("make_instagram_image",
             "INSTAGRAM format (~0,15-0,30 $): fotorealistična AI lifestyle slika proizvoda 4:5, napravljena iz više "
             "pravih fotografija, automatski provjerena da je proizvod isti, s Vetrinio trakom (logo + vetrinio.com). "
             "'scene' = detaljan opis okruženja na engleskom: prostorija, podloga, svjetlo, doba dana, 2-3 predmeta "
             "u mutnoj pozadini u tonovima proizvoda, raspoloženje; opcionalno dječja ruka bez lica. "
             "Vraća creative_id za Instagram objavu (oznaka AI se dodaje u opis automatski).",
             _s({"product_id": STR, "scene": STR}, ["product_id", "scene"]), make_instagram_image),
        Tool("make_product_slideshow",
             "JEFTIN video (~0,15-0,60 $): 1-2 AI scene proizvoda (svaka automatski provjerena da je proizvod isti) "
             "složene u uspravni MP4 od ~8 s s blagim pokretom, udicom napisanom na ekranu i završnom karticom "
             "(logo, cijena, vetrinio.com). 'scenes' = lista od 1-2 opisa okruženja na engleskom (različita mjesta/"
             "raspoloženja), 'hook' = prva rečenica na ekranu, na engleskom, najviše ~60 znakova, bez cijene. "
             "Ovo je ZADANI format za većinu objava; skupi make_product_video samo za hero proizvode. "
             "Vraća creative_id (radi za TikTok kao video, a slike scena za Pinterest/carousel).",
             _s({"product_id": STR, "scenes": {"type": "array", "items": STR}, "hook": STR},
                ["product_id", "scenes", "hook"]), make_product_slideshow),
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
        Tool("shopify_products", "Sažeta lista proizvoda (id, naziv, cijena od-do, zaliha), najviše 30. Uvijek suzi "
             "Shopify search upitom (npr. 'title:*lamp*', 'tag:zima', 'product_type:Pets'); nikad ne listaj cijeli katalog.",
             _s({"search": STR, "limit": INT}), lambda search=None, limit=20: shopify.products_for_agent(brand, search, limit)),
        Tool("shopify_product", "Detalji jednog proizvoda po GID-u: opis (tekst), do 15 varijanti s cijenama, do 6 slika.",
             _s({"product_id": STR}, ["product_id"]), lambda product_id: shopify.product_for_agent(brand, product_id)),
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
    "analyst":        {"tools": ["kpi_history", "category_states", "save_note", "read_notes", "merchant_issues"], "shopify": True, "record_kpi": True,
                       "mcp": ["meta_ads", "klaviyo", "google_ads"]},
    "researcher":     {"tools": ["save_note", "read_notes"], "shopify": True, "mcp": [], "web_search": True},
    "copywriter":     {"tools": ["save_creative", "list_creatives", "read_notes", "kpi_history", "rotation_plan"], "shopify": True, "mcp": []},
    # Vizuelni agent više ne pravi slike ni videe (vlasnik 16.12.: samo Vibiz kreative); ostaje za briefove.
    "visual":         {"tools": ["save_creative", "list_creatives", "read_notes", "rotation_plan", "inspect_product_images"], "shopify": True, "mcp": []},
    "social":         {"tools": ["vibiz_queue", "rotation_plan", "read_notes", "save_note"], "shopify": True, "mcp": []},
    "media_buyer":    {"tools": ["kpi_history", "rotation_plan", "category_states", "list_creatives", "propose_action", "action_status", "read_notes", "save_note"],
                       "shopify": False, "mcp": ["meta_ads", "google_ads"]},
    "email":          {"tools": ["list_creatives", "save_creative", "propose_action", "action_status", "read_notes"],
                       "shopify": True, "mcp": ["klaviyo"]},
    "seo":            {"tools": ["save_creative", "list_creatives", "propose_action", "action_status", "read_notes", "merchant_issues", "rotation_plan"],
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


# USD po milion tokena (ulaz, izlaz). Konzervativno; može se prepisati u settings.yaml -> model_prices.
DEFAULT_PRICES = {"opus": (5.0, 25.0), "sonnet": (3.0, 15.0), "haiku": (1.0, 5.0)}


class BudgetExceeded(RuntimeError):
    pass


def _price(model: str) -> tuple[float, float]:
    custom = config.settings().get("model_prices") or {}
    if model in custom:
        return tuple(custom[model])
    for k, v in DEFAULT_PRICES.items():
        if k in model:
            return v
    return DEFAULT_PRICES["opus"]


def claude_spent_today() -> float:
    total = 0.0
    for r in db.query("SELECT model, coalesce(sum(input_tokens),0) AS i, coalesce(sum(output_tokens),0) AS o "
                      "FROM agent_runs WHERE started_at >= current_date GROUP BY model"):
        pi, po = _price(r["model"])
        total += r["i"] / 1e6 * pi + r["o"] / 1e6 * po
    return round(total, 2)


_warned: set[str] = set()


def check_claude_budget(agent: str) -> None:
    """Tvrdi dnevni limit potrošnje na Claude API (CLAUDE_DAILY_USD, zadano 8 $). Direktor i podrška imaju rezervu."""
    limit = float(config.env("CLAUDE_DAILY_USD") or 8)
    reserve = 1.5 if agent in ("director", "support") else 1.0
    spent = claude_spent_today()
    if spent >= limit * reserve:
        day = dt.date.today().isoformat()
        if day not in _warned:
            _warned.add(day)
            try:
                from . import telegram
                telegram.send(f"⏸ Dnevni limit za Claude API ({limit:.0f} $) je potrošen ({spent:.2f} $). "
                              "Agenti pauziraju do sutra. Limit mijenjaš sa CLAUDE_DAILY_USD u .env.")
            except Exception:  # noqa: BLE001
                pass
        raise BudgetExceeded(f"Dnevni Claude budžet potrošen ({spent:.2f} $ od {limit:.0f} $); {agent} preskače ovo pokretanje.")


def _tracked(agent_obj, agent: str, job: str | None):
    run = agent_obj.run

    def wrapped(task: str, *a, **kw):
        try:
            check_claude_budget(agent)
        except BudgetExceeded as e:
            return f"[Preskočeno] {e}"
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
    a.budget_check = lambda: check_claude_budget(agent)
    if spec.get("web_search"):
        a.server_tools = config.settings().get("server_tools", [])
    return a
