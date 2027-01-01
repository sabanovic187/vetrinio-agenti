"""Automatski odgovori na mailove kupaca.

Svakih 10 min: novi mail -> AI pročita pitanje uz činjenice iz Shopifyja (politike, narudžbe tog kupca,
proizvodi) -> napiše odgovor na jeziku kupca.
- Rutinska pitanja (dostava, povrat, plaćanje, proizvod, gdje je narudžba) -> Kontrolor -> šalje se odmah
  (radnja support.reply_routine).
- Reklamacije, povrat novca, ljuti kupci, poslovne ponude, sumnja na prevaru, sve nejasno
  -> vlasniku na Telegram s nacrtom i dugmadima ✅/❌ (radnja support.reply_customer).
- Spam i automatske poruke -> ništa.
"""
from __future__ import annotations

import re

from . import config, db, telegram
from .tools import mail, shopify

# Hladne ponude ("I can drive sales to your store") prepoznajemo prije AI-ja, da ne trošimo kredit.
PITCH = re.compile(
    r"(drive|generate|boost|increase|skyrocket)\s+(more\s+|your\s+)?(sales|orders|traffic|revenue)|"
    r"(shopify|store)\s+(expert|developer|audit|redesign)|are you the (store )?owner|"
    r"(drop|share) your whatsapp|can we (collab|collaborate)|i (noticed|came across) your (store|website|shop)|"
    r"seo (services|expert)|\b(\d+x|10x) (sales|revenue)|page speed|conversion rate (issue|problem)", re.I)

# Greške zbog kredita/limita API-ja javljamo vlasniku najviše jednom u 6 sati, ne za svaki mail.
BILLING = re.compile(r"credit balance|insufficient_quota|billing|rate.?limit|overloaded|quota", re.I)


def _notify_error_once(text: str, key: str = "podrska_api_error_at", hours: int = 6) -> None:
    try:
        row = db.one("SELECT 1 AS x FROM settings WHERE key = %s AND updated_at > now() - make_interval(hours => %s)",
                     (key, hours))
        if row:
            return
        db.execute("INSERT INTO settings (key, value, updated_at) VALUES (%s, 'true'::jsonb, now()) "
                   "ON CONFLICT (key) DO UPDATE SET updated_at = now()", (key,))
    except Exception:  # noqa: BLE001  ako baza ne radi, ipak javi
        pass
    telegram.send(text, silent=True)

STORE_FACTS = """Prodavnica: Vetrinio (vetrinio.com), online superstore, cijene u EUR.
Dostava: u sve zemlje Evropske unije i u Bosnu i Hercegovinu. Besplatna dostava za narudžbe od 35 EUR (u BiH od 68,46 KM);
inače se cijena dostave vidi na checkoutu prije plaćanja. Roba se šalje iz skladišta dobavljača (uglavnom Kina),
obrada 1-3 radna dana, isporuka obično 7-15 radnih dana. Broj za praćenje stiže mailom.
Za EU kupce mogu se na isporuci naplatiti uvozni PDV / carina (vidi Shipping Policy).
Plaćanje: načini plaćanja se vide na checkoutu (trenutno PayPal). Plaća se ISKLJUČIVO kroz checkout na vetrinio.com.
Povrat: 14 dana pravo odustajanja (kupac plaća povratnu dostavu); oštećeno/pogrešno: javiti se u 30 dana sa slikama.
Kontakt: support@vetrinio.com. Prodavac: Ali Šabanović (Vetrinio), Sarajevo, BiH."""

REPLY_TOOL = {
    "name": "odgovor",
    "description": "Razvrstaj mail kupca i napiši odgovor",
    "input_schema": {"type": "object", "required": ["category", "summary_bs"], "properties": {
        "category": {"type": "string", "enum": [
            "routine", "order_status", "complaint", "refund", "business", "scam_suspect", "spam", "other"]},
        "language": {"type": "string", "description": "jezik kupca, npr. en, de, bs"},
        "reply": {"type": "string", "description": "odgovor kupcu na NJEGOVOM jeziku, običan tekst, bez potpisa"},
        "summary_bs": {"type": "string", "description": "1-2 rečenice za vlasnika na bosanskom: šta kupac hoće"},
        "confident": {"type": "boolean", "description": "true samo ako odgovor koristi isključivo date činjenice"},
    }},
}

SYSTEM = """Ti si AI asistent korisničke podrške online prodavnice Vetrinio. Pišeš kratke, ljubazne, konkretne
odgovore (3-7 rečenica) na jeziku kupca. Koristiš ISKLJUČIVO činjenice ispod; ništa ne izmišljaš (rokove, popuste,
zalihe, boje, mjere). Ako nešto ne znaš, reci da ćeš provjeriti i javiti se, i stavi confident=false.

Pravila:
- Kupca uvijek uputi da naruči i plati direktno na https://vetrinio.com (checkout). Nikad ne nudi plaćanje
  mimo sajta, uplatu na račun, Western Union, kripto, "agenta" ili kurira kupca. Ne šalji nikakve druge linkove
  osim vetrinio.com stranica.
- Ne obećavaj povrat novca, popuste, besplatne proizvode ni izuzetke od pravila.
- scam_suspect: pitanja tipa "moj kurir će preuzeti", "platit ću čekom/više pa mi vrati razliku", traženje da se
  plati neka taksa ili otvori link, pretjerano velike narudžbe bez detalja, prijetnje, phishing. Za te ne piši reply.
- business: ponude saradnje, SEO/marketing usluge, dobavljači, influenseri -> bez reply-a.
- spam: reklame, newsletteri, automatske poruke, i SVE ponude tipa "I can drive X orders/sales to your store", "can we collab", "are you the owner of", "drop your WhatsApp", SEO/app/redizajn usluge bez konkretnog proizvoda.
- complaint/refund: napiši ljubazan nacrt koji traži broj narudžbe i slike, bez obećanja; ide vlasniku.
- order_status: koristi podatke o narudžbi ako postoje; ako narudžbe nema pod tim mailom, traži broj narudžbe.
- Ne potpisuj se; potpis se dodaje automatski.

Činjenice o prodavnici:
"""

SIGNATURE = {
    "bs": "\n\nLijep pozdrav,\nVetrinio podrška\n(Ovaj odgovor je napisao naš AI asistent; za sve što on ne može riješiti javlja se naš tim.)",
    "de": "\n\nViele Grüße\nVetrinio Support\n(Diese Antwort wurde von unserem KI-Assistenten verfasst; alles, was er nicht lösen kann, übernimmt unser Team.)",
    "en": "\n\nBest regards,\nVetrinio Support\n(This reply was written by our AI assistant; our team steps in for anything it can't resolve.)",
}

ORDERS_BY_EMAIL = """query($q: String!) { orders(first: 5, query: $q, sortKey: CREATED_AT, reverse: true) { nodes {
  name createdAt displayFinancialStatus displayFulfillmentStatus cancelledAt
  totalPriceSet { shopMoney { amount currencyCode } }
  fulfillments(first: 3) { trackingInfo { company number url } }
  lineItems(first: 5) { nodes { title quantity } } } } }"""

PRODUCT_SEARCH = """query($q: String!) { products(first: 3, query: $q) { nodes {
  title handle status totalInventory
  variants(first: 10) { nodes { title price } } } } }"""


def _orders(brand: str, addr: str) -> str:
    try:
        nodes = shopify.graphql(brand, ORDERS_BY_EMAIL, {"q": f"email:{addr}"})["orders"]["nodes"]
    except Exception:  # noqa: BLE001
        return "Narudžbe: nije moguće provjeriti."
    if not nodes:
        return f"Narudžbe za {addr}: nema nijedne narudžbe pod ovim mailom."
    lines = []
    for o in nodes:
        track = "; ".join(f"{t.get('company') or ''} {t.get('number') or ''} {t.get('url') or ''}".strip()
                          for f in o.get("fulfillments") or [] for t in f.get("trackingInfo") or [])
        items = ", ".join(f"{i['quantity']}x {i['title']}" for i in o["lineItems"]["nodes"])
        lines.append(f"{o['name']} od {o['createdAt'][:10]}: {items}; plaćanje {o['displayFinancialStatus']}, "
                     f"slanje {o['displayFulfillmentStatus']}{', OTKAZANA' if o.get('cancelledAt') else ''}"
                     f"{'; praćenje: ' + track if track else ''}")
    return "Narudžbe ovog kupca:\n" + "\n".join(lines)


def _products(brand: str, text: str) -> str:
    words = [w for w in re.findall(r"[A-Za-zÀ-ž]{4,}", text) if w.lower() not in {
        "hello", "please", "thanks", "thank", "would", "could", "order", "deliver", "delivery", "shipping",
        "internationally", "locally", "there", "about", "price", "where", "which", "when", "have", "your"}][:6]
    if not words:
        return ""
    try:
        nodes = shopify.graphql(brand, PRODUCT_SEARCH, {"q": " OR ".join(f"title:*{w}*" for w in words[:4])
                                                         + " AND status:active"})["products"]["nodes"]
    except Exception:  # noqa: BLE001
        return ""
    out = []
    for p in nodes:
        prices = sorted({float(v["price"]) for v in p["variants"]["nodes"]})
        price = f"{prices[0]:.2f} EUR" if len(prices) == 1 else f"{prices[0]:.2f}-{prices[-1]:.2f} EUR"
        out.append(f"- {p['title']}: {price}, link https://vetrinio.com/products/{p['handle']}")
    return "Mogući proizvodi iz pitanja (cijene su tačne):\n" + "\n".join(out) if out else ""


def draft(brand: str, m: dict, client=None) -> dict:
    import anthropic
    from .llm_tools import call_tool
    facts = "\n\n".join(x for x in (STORE_FACTS, _orders(brand, m["from"]), _products(brand, m["subject"] + " " + m["body"])) if x)
    user = (f"Od: {m.get('from_name') or ''} <{m['from']}>\nNaslov: {m['subject']}\n\n{m['body']}")
    res = call_tool(client or anthropic.Anthropic(), model=config.settings()["models"]["specialist"], tool=REPLY_TOOL,
                    system=SYSTEM + facts, max_tokens=1200, messages=[{"role": "user", "content": user}])
    res = res or {"category": "other", "summary_bs": "AI nije uspio pročitati mail.", "confident": False}
    res["facts"] = facts
    return res


def _sign(text: str, lang: str | None) -> str:
    return text.rstrip() + SIGNATURE.get((lang or "en")[:2].lower(), SIGNATURE["en"])


def process(brand: str, limit: int = 20, client=None) -> dict:
    """Obradi nove mailove. Vraća brojke za log."""
    from . import actions
    if not mail.configured():
        return {"skipped": "mail_not_configured"}
    msgs = mail.fetch_new(limit=limit)
    stats = {"sent": 0, "to_owner": 0, "ignored": 0}
    for m in msgs:
        try:
            if m["automated"] or not m["body"] or PITCH.search(f"{m['subject']}\n{m['body'][:1500]}"):
                stats["ignored"] += 1
                continue
            d = draft(brand, m, client)
            cat = d.get("category", "other")
            if cat == "spam":
                stats["ignored"] += 1
                continue
            payload = {"channel": "email", "to": m["from"], "subject": m["subject"], "in_reply_to": m["message_id"],
                       "references": m["references"], "customer_message": m["body"][:1500],
                       "facts_from_shopify": d.get("facts", "")[:3000],  # Kontrolor provjerava odgovor protiv ovoga
                       "text": _sign(d.get("reply") or "", d.get("language")) if d.get("reply") else ""}
            routine = cat in ("routine", "order_status") and d.get("confident") and d.get("reply")
            if routine:
                r = actions.propose(brand, "shop_support", "support.reply_routine", payload,
                                    f"Mail kupca: {d.get('summary_bs', '')}", client=client)
                stats["sent" if r.get("status") == "executed" else "to_owner"] += 1
            elif cat in ("scam_suspect", "business") or not d.get("reply"):
                label = {"scam_suspect": "⚠️ Moguća prevara – ne odgovaraj, ne otvaraj linkove",
                         "business": "💼 Poslovna ponuda"}.get(cat, "✉️ Mail kupca bez automatskog odgovora")
                telegram.send(f"<b>{label}</b>\nOd: {telegram.esc(m['from'])}\nNaslov: {telegram.esc(m['subject'])}\n"
                              f"{telegram.esc(d.get('summary_bs', ''))}", silent=cat != "scam_suspect")
                stats["to_owner"] += 1
            else:
                actions.propose(brand, "shop_support", "support.reply_customer", payload,
                                f"[{cat}] {d.get('summary_bs', '')}", client=client)
                stats["to_owner"] += 1
        except Exception as e:  # noqa: BLE001  jedan mail ne smije zaustaviti ostale
            stats["errors"] = stats.get("errors", 0) + 1
            if BILLING.search(str(e)):
                _notify_error_once("⚠️ Podrška ne može obrađivati mailove: AI API nema kredita ili je dostigao limit. "
                                   "Mailovi kupaca čekaju u inboxu; odgovori ručno dok se kredit ne dopuni.")
                return stats  # ne označavamo kao pročitano: obradit će se kad kredit bude dopunjen
            try:
                telegram.send(f"⚠️ Mail od {telegram.esc(m['from'])} ({telegram.esc(m['subject'])}) nije obrađen: "
                              f"{telegram.esc(str(e)[:200])}. Odgovori ručno.", silent=True)
            except Exception:  # noqa: BLE001
                pass
        mail.mark_seen([m["message_id"]])
    return stats


def exec_reply(brand: str, p: dict) -> dict:
    if p.get("channel", "email") != "email":
        raise ValueError("Za sada podržan samo email.")
    if not p.get("text"):
        raise ValueError("Prazan odgovor.")
    return mail.send_reply(p["to"], p.get("subject", ""), p["text"], in_reply_to=p.get("in_reply_to", ""),
                           references=p.get("references", ""))
