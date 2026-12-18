"""Poslovi koje n8n pokreće po rasporedu (vidi n8n/rasporedi.json)."""
from __future__ import annotations

import datetime as dt

from . import config, db, rotation, telegram
from .toolkit import build_agent


def _active_brands() -> list[str]:
    return [b for b in config.brand_slugs() if "TODO" not in config.brand(b)["shop_domain"]]


def _guard() -> bool:
    return not db.is_paused()


def daily_report() -> dict:
    """06:00: Analitičar skuplja KPI za jučer; 08:00 poruka vlasniku (ovdje odmah nakon analize)."""
    if not _guard():
        return {"skipped": "paused"}
    yesterday = (dt.date.today() - dt.timedelta(days=1)).isoformat()
    parts = []
    for brand in _active_brands():
        summary = build_agent("analyst", brand, job="daily_report").run(
            f"Napravi dnevni izvještaj za {yesterday}. Uzmi prodaju iz Shopifyja (shopify_kpi, ukupno i po "
            f"kategoriji), potrošnju i rezultate oglasa i mejlova iz povezanih platformi (po kategoriji gdje "
            f"kampanja nosi kategoriju u nazivu), upiši sve brojke s record_kpi (category), uporedi sa "
            f"prosjekom zadnjih 14 dana (kpi_history) i označi anomalije. Na kraju napiši sažetak od najviše "
            f"6 redova na bosanskom: prihod, narudžbe, AOV, potrošnja, ROAS, jedna glavna opaska.")
        parts.append(f"<b>{telegram.esc(config.brand(brand)['name'])}</b>\n{telegram.md_to_html(telegram.esc(summary))}")
    pending = db.one("SELECT count(*) AS n FROM actions WHERE status = 'awaiting_approval'")["n"]
    text = f"<b>Jutarnji izvještaj · {yesterday}</b>\n\n" + "\n\n".join(parts or ["Nijedna prodavnica još nije povezana."])
    if pending:
        text += f"\n\nČeka tvoje odobrenje: <b>{pending}</b> (dugmad su u porukama iznad, ili /cekanje)."
    telegram.send(text)
    return {"brands": len(parts), "pending": pending}


def ads_optimize() -> dict:
    if not _guard():
        return {"skipped": "paused"}
    done = 0
    for brand in _active_brands():
        if float(config.brand(brand)["limits"].get("daily_ad_budget_eur") or 0) <= 0:
            continue
        build_agent("media_buyer", brand, job="ads_optimize").run(
            "Dnevna optimizacija oglasa. Pročitaj rezultate zadnjih 3 i 7 dana. Predloži gašenje oglasa ispod "
            "praga ROAS-a, pomjeranje budžeta prema pobjednicima unutar limita i nove testove kreativa iz "
            "odobrenih nacrta. Svaku promjenu predloži kroz propose_action s tačnim brojkama.")
        done += 1
    return {"brands": done}


def weekly_plan() -> dict:
    """Ponedjeljak: rotacija kategorija, istraživanje, pa Direktor planira sedmicu i dijeli zadatke."""
    if not _guard():
        return {"skipped": "paused"}
    for brand in _active_brands():
        plan = rotation.update_and_plan(brand)
        tests = ", ".join(t["name"] for t in plan["test"]) or "nijedna"
        build_agent("researcher", brand, job="weekly_research").run(
            "Sedmični pregled tržišta za superstore. Fokus na kategorije u testu ove sedmice "
            f"({tests}) i na pobjednike; za ostale kategorije samo velike promjene. Konkurenti (ponuda, cijene, "
            "oglasi), trendovi i sezona za ciljne zemlje, prilike za proizvode. Svaki nalaz sačuvaj kao "
            "bilješku (save_note) s temom 'istrazivanje' i nazivom kategorije.")
        text = _director_plan(brand)
        telegram.send("<b>Plan sedmice</b>\n\n" + telegram.esc(rotation.format_plan(plan)) + "\n\n" + telegram.md_to_html(telegram.esc(text)))
    return {"ok": True}


DIRECTOR_PROMPT = (
    "Planiraj ovu sedmicu. Plan rotacije je već napravljen (rotation_plan): poštuj kategorije u testu, "
    "pobjednike i budžete po sloju. Pročitaj KPI po kategorijama, bilješke istraživanja i status radnji. "
    "Postavi 1-3 cilja i dodijeli zadatke (create_task) agentima: copywriter, email, seo, media_buyer, "
    "shop_support. Svaki zadatak navodi kategoriju. Objave na društvenim mrežama i slike/videe pravi ISKLJUČIVO "
    "Vibiz: ne dodjeljuj zadatke za objave, slike ni videe (ni agentima visual ni social). Na kraju napiši vlasniku plan u najviše 10 redova i do 3 odluke "
    "koje trebaju njega.")


def _director_plan(brand: str) -> str:
    return build_agent("director", brand, job="weekly_plan").run(DIRECTOR_PROMPT)


def director_plan() -> dict:
    """Samo Direktorov dio sedmičnog plana (bez ponovnog istraživanja), npr. nakon izmjene postavki."""
    if not _guard():
        return {"skipped": "paused"}
    for brand in _active_brands():
        text = _director_plan(brand) or "(Direktor nije vratio tekst; provjeri agent_runs.)"
        telegram.send("<b>Plan sedmice · Direktor</b>\n\n" + telegram.md_to_html(telegram.esc(text)))
    open_tasks = db.one("SELECT count(*) AS n FROM tasks WHERE status = 'open'")["n"]
    return {"ok": True, "open_tasks": open_tasks}


def run_tasks(limit: int = 20) -> dict:
    """Izvršava otvorene zadatke koje je dodijelio Direktor."""
    if not _guard():
        return {"skipped": "paused"}
    tasks = db.query("SELECT * FROM tasks WHERE status = 'open' AND (due_date IS NULL OR due_date <= current_date + 7) "
                     "ORDER BY due_date NULLS LAST, id LIMIT %s", (limit,))
    done = 0
    for t in tasks:
        if t["agent"] == "visual":   # slike/videe pravi samo Vibiz (vlasnik 16.12.)
            db.execute("UPDATE tasks SET status = 'done', result = 'Preskočeno: kreative pravi Vibiz', "
                       "updated_at = now() WHERE id = %s", (t["id"],))
            continue
        db.execute("UPDATE tasks SET status = 'running', updated_at = now() WHERE id = %s", (t["id"],))
        try:
            result = build_agent(t["agent"], t["brand"], job=f"task:{t['id']}").run(
                f"Zadatak #{t['id']}: {t['title']}\n\n{t['brief']}\n\nKad završiš, napiši kratak izvještaj šta je urađeno.")
            db.execute("UPDATE tasks SET status = 'done', result = %s, updated_at = now() WHERE id = %s", (result[:4000], t["id"]))
            done += 1
        except Exception as e:  # noqa: BLE001
            db.execute("UPDATE tasks SET status = 'failed', result = %s, updated_at = now() WHERE id = %s", (str(e)[:4000], t["id"]))
    return {"done": done, "total": len(tasks)}


def monthly_report() -> dict:
    if not _guard():
        return {"skipped": "paused"}
    brands = _active_brands()
    if not brands:
        return {"skipped": "no_brands"}
    report = build_agent("director", brands[0], job="monthly_report").run(
        "Mjesečni izvještaj za vlasnika: koje kategorije rastu, koje stagniraju, šta su pokazali testovi, "
        "troškovi agenata (run_costs), prijedlog budžeta i omjera test/pobjednici za idući mjesec i "
        "3 najvažnije odluke. Najviše 20 redova.")
    telegram.send("<b>Mjesečni izvještaj</b>\n\n" + telegram.md_to_html(telegram.esc(report)))
    return {"ok": True}


def seo_audit() -> dict:
    """Jednom mjesečno: SEO audit svake prodavnice (claude-seo u izolovanom kontejneru)."""
    if not _guard():
        return {"skipped": "paused"}
    done = []
    for brand in _active_brands():
        domain = config.brand(brand)["shop_domain"]
        summary = build_agent("seo", brand, job="seo_audit").run(
            f"Uradi mjesečni SEO audit prodavnice https://{domain} (tehnički SEO, stranice proizvoda, schema, "
            f"hreflang ako ima više jezika, vidljivost u AI pretrazi). Sačuvaj izvještaj kao kreativu i "
            f"predloži do 10 najvažnijih popravki, sortirano po uticaju. Vlasniku napiši sažetak u 5 redova.")
        done.append(f"<b>{telegram.esc(config.brand(brand)['name'])}</b>\n{telegram.esc(summary)}")
    if done:
        telegram.send("<b>Mjesečni SEO audit</b>\n\n" + "\n\n".join(done))
    return {"brands": len(done)}


def google_shopping() -> dict:
    """Utorkom: SEO agent čita probleme iz Google Merchant Centera i predlaže ispravke u Shopifyju."""
    if not _guard():
        return {"skipped": "paused"}
    from .tools import merchant
    done = []
    for brand in _active_brands():
        try:
            summary = merchant.issues(limit=1)
        except merchant.MerchantError as e:
            telegram.send(f"🛒 Google Shopping provjera preskočena: {telegram.esc(e)}", silent=True)
            return {"skipped": str(e)}
        text = build_agent("seo", brand, job="google_shopping").run(
            "Sedmična provjera Google Shoppinga. Pozovi merchant_issues i iz rezultata: (1) za probleme koje rješava "
            "bolji naslov ili opis proizvoda (title, description, nedostaje karakteristika) predloži JEDAN paket "
            "shopify.update_product_seo s do 50 proizvoda, prvo iz kategorija na redu ove sedmice (rotation_plan); "
            "naslov po formuli: šta je + ključna osobina + materijal/veličina/boja, do 150 znakova, samo činjenice iz "
            "opisa; (2) probleme koje samo vlasnik može riješiti (GTIN, brend, porez, dostava, politike) nabroji "
            "kratko s brojem pogođenih proizvoda. Vlasniku napiši sažetak u najviše 6 redova.")
        done.append(f"Odobreno {summary['approved']}, odbijeno {summary['disapproved']}, na čekanju {summary['pending']} "
                    f"od {summary['total']}.\n{telegram.md_to_html(telegram.esc(text))}")
    if done:
        telegram.send("<b>Google Shopping (sedmično)</b>\n\n" + "\n\n".join(done), silent=True)
    return {"brands": len(done)}


def vibiz_sync() -> dict:
    """Nedjeljom: novi artikli i promijenjene cijene iz Shopify-a idu u Vibiz katalog."""
    if not _guard():
        return {"skipped": "paused"}
    from .tools import shopify, vibiz
    try:
        st = vibiz.sync_catalog(shopify.catalog_for_vibiz(_active_brands()[0]))
    except vibiz.VibizError as e:
        telegram.send(f"🟣 Vibiz katalog preskočen: {telegram.esc(e)}", silent=True)
        return {"skipped": str(e)}
    msg = (f"Shopify {st['shopify']} artikala, u Vibizu povezano {st['matched']}, dodano {st['created']}, "
           f"ispravljenih cijena {st['updated']}.")
    if st["errors"]:
        msg += f"\nGreške ({len(st['errors'])}): " + telegram.esc("; ".join(st["errors"][:3]))
    telegram.send("<b>Vibiz katalog (sedmično)</b>\n" + msg, silent=True)
    return st


SOCIAL_DAILY_PROMPT = (
    "Objave pravi Vibiz (vlasnik želi samo njegove objave; ti NE praviš svoje). Tvoj posao je pregled:\n"
    "1. vibiz_queue: pogledaj nacrte, zakazane i neuspjele objave.\n"
    "2. Za svaku objavu koja spominje cijenu ili jasno imenuje artikal: nađi artikal (shopify_products sa "
    "suženom pretragom) i provjeri da je cijena tačno kao na Shopify-u ('from X EUR' kad ima varijanti).\n"
    "3. Provjeri raspored: da isti artikal nije više puta ove sedmice, da nema gift carda ni silikonskih "
    "igračaka, da su zastupljene različite kategorije i da Pinterest ima objave.\n"
    "4. Napiši vlasniku kratak izvještaj (najviše 8 redova): koliko objava čeka, šta je neispravno (tačna "
    "objava i ispravna cijena), neuspjele objave, i šta fali u rasporedu. Ako je sve u redu, reci to u jednom redu.")


def social_daily() -> dict:
    """Svaki dan: social agent pregleda Vibiz objave (cijene, raspored) i javi vlasniku na Telegram."""
    if not _guard():
        return {"skipped": "paused"}
    from .tools import social
    if not social.get_integration("vibiz"):
        return {"skipped": "vibiz_not_connected"}
    out = {}
    for brand in _active_brands():
        text = build_agent("social", brand, job="social_daily").run(SOCIAL_DAILY_PROMPT)
        out[brand] = text[:500]
        telegram.send("<b>Vibiz objave – pregled</b>\n\n" + telegram.md_to_html(telegram.esc(text)), silent=True)
    return out


def social_due() -> dict:
    """Svakih 30 min: objavi zakazane objave kojima je došlo vrijeme."""
    if not _guard():
        return {"skipped": "paused"}
    from . import actions
    return {"published": actions.publish_due()}


def support_inbox() -> dict:
    """Svakih 10 min: novi mailovi kupaca -> rutinski odgovor ide sam, ostalo vlasniku na Telegram."""
    if not _guard():
        return {"skipped": "paused"}
    import anthropic
    from . import podrska
    client = anthropic.Anthropic()
    return {b: podrska.process(b, client=client) for b in _active_brands()[:1]}


LABELS = {"support.reply_customer": ("odgovor kupcu", "odgovora kupcima", "odgovora kupcima"),
          "social.publish_post": ("objava", "objave", "objava"), "shopify.update_product_seo": ("SEO paket", "SEO paketa", "SEO paketa"),
          "shopify.update_product_copy": ("opis proizvoda", "opisa proizvoda", "opisa proizvoda"),
          "shopify.create_discount": ("popust", "popusta", "popusta")}


def _plural(n: int, forms: tuple[str, str, str]) -> str:
    if n % 10 == 1 and n % 100 != 11:
        return f"{n} {forms[0]}"
    if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        return f"{n} {forms[1]}"
    return f"{n} {forms[2]}"


def approvals_digest() -> dict:
    """10:00 i 17:00: jedna obavijest sa zbirom prijedloga koji čekaju (pojedinačne poruke stižu tiho)."""
    rows = db.query("SELECT action_type, count(*) AS n FROM actions WHERE status = 'awaiting_approval' GROUP BY 1 ORDER BY 2 DESC")
    total = sum(r["n"] for r in rows)
    if not total:
        return {"pending": 0}
    parts = [_plural(r["n"], LABELS.get(r["action_type"], ("radnja", "radnje", "radnji"))) for r in rows]
    telegram.send(f"📥 Čeka tvoje odobrenje: <b>{total}</b>\n" + ", ".join(parts) +
                  "\n\nPregledaj u Kancelariji: https://agencija.vetrinio.com\nili ovdje: /cekanje")
    return {"pending": total}


JOBS = {
    "approvals_digest": approvals_digest,
    "social_due": social_due,
    "support_inbox": support_inbox,
    "social_daily": social_daily,
    "seo_audit": seo_audit,
    "google_shopping": google_shopping,
    "vibiz_sync": vibiz_sync,
    "daily_report": daily_report,
    "ads_optimize": ads_optimize,
    "weekly_plan": weekly_plan,
    "director_plan": director_plan,
    "run_tasks": run_tasks,
    "monthly_report": monthly_report,
}
