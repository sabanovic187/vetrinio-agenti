"""Kontrolor: provjerava svaku radnju prije izvršenja.

Dva sloja:
  1. Tvrda pravila u kodu (limiti budžeta, popusti, sniženja, zabranjene tvrdnje,
     lažne recenzije, AI osobe bez oznake). Ova pravila AI ne može zaobići.
  2. AI pregled (brend, ton, EU pravila iz rules/kontrolor.md), samo za sadržaj.

Rezultat: 'allow' | 'review' | 'block' + razlozi.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

ALLOW, REVIEW, BLOCK = "allow", "review", "block"
_ORDER = {ALLOW: 0, REVIEW: 1, BLOCK: 2}

# Tvrdnje o liječenju i garantovanim rezultatima (bs/hr/sr, en, de)
MEDICAL_CLAIMS = re.compile(
    r"\b(liječi|lijeci|izliječi|izlijeci|lijek za|leči|sprječava bolest|spriječava bolest|"
    r"cures?|treats? (?:disease|illness)|prevents? disease|heals?|"
    r"heilt|heilen|wundermittel|"
    r"čudotvor\w*|miracle)\b",
    re.IGNORECASE,
)
GUARANTEE_CLAIMS = re.compile(
    r"\b(garantovan\w*|garantiran\w*|zajamčen\w*|guaranteed results?|100\s?% (?:results|rezultat\w*)|garantiert\w*)\b",
    re.IGNORECASE,
)
WEIGHT_PROMISE = re.compile(
    r"(?:-|minus|lose|izgubi\w*|skini\w*|abnehmen|verlier\w*)\s*\d+[\.,]?\d*\s*(?:kg|kila|kilograma|lbs?|pounds)",
    re.IGNORECASE,
)
PRICE_REDUCTION = re.compile(
    r"(-\s?\d{1,2}\s?%|\d{1,2}\s?%\s?(?:off|popust\w*|rabatt|sniženj\w*|snizenj\w*|günstiger)|"
    r"\bsniženj\w*|\bsnizenj\w*|\brasprodaj\w*|\brabatt\w*|\bsale\b|\bpopust\w*|\bakcij\w*|\bangebot\w*)",
    re.IGNORECASE,
)


# Pravila po kategoriji (settings.yaml -> categories.<slug>.rules)
# (obrazac, ozbiljnost, pravilo, poruka, polje u payload-u koje skida provjeru)
CATEGORY_RULES: dict[str, list[tuple]] = {
    "kozmetika": [
        (r"\b(bez hemikalija|bez kemikalija|chemical[- ]free|chemikalienfrei|frei von chemikalien)\b", BLOCK, "cosmetics_free_from",
         "\"Bez hemikalija\" je obmanjujuća tvrdnja za kozmetiku (Uredba 655/2013).", None),
        (r"\b(dermatološki testiran\w*|dermatologically tested|dermatologisch getestet|klinički dokazan\w*|clinically proven|"
         r"klinisch (?:getestet|bewiesen)|hipoalergen\w*|hypoallergen\w*)\b", REVIEW, "cosmetics_evidence",
         "Kozmetička tvrdnja traži dokaz (postavi claim_evidence s izvorom).", "claim_evidence"),
    ],
    "djeca": [
        (r"\b(100\s?% sigur\w*|potpuno sigur\w*|apsolutno sigur\w*|completely safe|100\s?% safe|absolut sicher|"
         r"neotrovn\w*|non[- ]toxic|ungiftig)\b", BLOCK, "child_safety_claim",
         "Apsolutne tvrdnje o sigurnosti za djecu i bebe nisu dozvoljene.", None),
    ],
    "elektronika": [
        (r"\b(doživotn\w* garancij\w*|lifetime warranty|lebenslange garantie)\b", REVIEW, "warranty_claim",
         "Tvrdnja o garanciji mora odgovarati stvarnim uslovima (zakonska garancija u EU je 2 godine).", "claim_evidence"),
    ],
    "nakit": [
        (r"\b(hipoalergen\w*|hypoallergen\w*|bez nikla|nickel[- ]free|nickelfrei)\b", REVIEW, "jewelry_claim",
         "Tvrdnja o niklu ili alergijama traži dokaz od dobavljača (claim_evidence).", "claim_evidence"),
    ],
    "ljubimci": [
        (r"\b(veterinarski odobren\w*|vet[- ]approved|tierärztlich (?:empfohlen|geprüft))\b", REVIEW, "vet_claim",
         "Tvrdnja o odobrenju veterinara traži dokaz (claim_evidence).", "claim_evidence"),
    ],
}
NEEDS_CE = {"elektronika", "djeca"}
AD_SPEND_ACTIONS = ("ads.change_budget", "ads.create_campaign", "ads.launch_creative_test")


@dataclass
class Finding:
    severity: str        # review | block
    rule: str
    message: str


@dataclass
class Review:
    verdict: str = ALLOW
    findings: list[Finding] = field(default_factory=list)
    ai_notes: str | None = None

    def add(self, severity: str, rule: str, message: str) -> None:
        self.findings.append(Finding(severity, rule, message))
        if _ORDER[severity] > _ORDER[self.verdict]:
            self.verdict = severity

    def to_dict(self) -> dict:
        return {
            "verdict": self.verdict,
            "findings": [f.__dict__ for f in self.findings],
            "ai_notes": self.ai_notes,
        }


def _texts(obj) -> list[str]:
    """Svi tekstovi iz payload-a, rekurzivno."""
    if isinstance(obj, str):
        return [obj]
    if isinstance(obj, dict):
        out = []
        for v in obj.values():
            out += _texts(v)
        return out
    if isinstance(obj, list):
        out = []
        for v in obj:
            out += _texts(v)
        return out
    return []


def check_rules(action_type: str, payload: dict, brand_cfg: dict, categories: dict | None = None,
                rotation: dict | None = None) -> Review:
    r = Review()
    limits = brand_cfg.get("limits", {})
    text = "\n".join(_texts(payload))
    categories = categories or {}
    category = payload.get("category")
    if category is not None and categories and category not in categories:
        r.add(BLOCK, "unknown_category", f"Nepoznata kategorija '{category}'.")
    cat_rules = set((categories.get(category) or {}).get("rules", [])) if category else set()

    # --- Novac: oglasi ---------------------------------------------------
    if action_type.startswith("ads."):
        hard = float(limits.get("daily_ad_budget_eur") or 0)
        if hard <= 0:
            r.add(BLOCK, "ads_disabled", "Dnevni limit za oglase je 0: oglasi za ovaj brend nisu uključeni.")
        total_after = payload.get("account_daily_total_after_eur")
        if total_after is not None and float(total_after) > hard:
            r.add(BLOCK, "ads_hard_limit",
                  f"Ukupan dnevni budžet nakon promjene ({total_after} EUR) prelazi tvrdi limit ({hard} EUR).")
        if action_type in AD_SPEND_ACTIONS and categories:
            if not category or payload.get("slot") not in ("test", "winner"):
                r.add(BLOCK, "ads_category_slot",
                      "Oglas koji troši budžet mora navesti 'category' i 'slot' (test | winner).")
            elif payload.get("slot") == "test":
                share = float((rotation or {}).get("test_share", 0.25))
                test_after = payload.get("test_daily_total_after_eur")
                if test_after is None:
                    r.add(BLOCK, "ads_test_missing", "Test oglas mora navesti test_daily_total_after_eur.")
                elif float(test_after) > round(hard * share, 2):
                    r.add(BLOCK, "ads_test_limit",
                          f"Test dio budžeta nakon promjene ({test_after} EUR) prelazi {share:.0%} limita ({hard * share:.2f} EUR).")
            if cat_rules & NEEDS_CE and not payload.get("ce_marked"):
                r.add(REVIEW, "ce_marking", "Oglas za elektroniku, igračke ili bebe: potvrdi CE oznaku proizvoda (ce_marked: true).")
        if action_type == "ads.change_budget":
            cur, new = payload.get("current_daily_budget_eur"), payload.get("new_daily_budget_eur")
            if cur is None or new is None or total_after is None:
                r.add(BLOCK, "ads_missing_numbers",
                      "Promjena budžeta mora navesti current_daily_budget_eur, new_daily_budget_eur i account_daily_total_after_eur.")
            elif float(cur) > 0:
                shift = abs(float(new) - float(cur)) / float(cur) * 100
                if shift > float(limits.get("max_budget_shift_pct", 20)):
                    r.add(REVIEW, "ads_shift", f"Promjena budžeta od {shift:.0f}% prelazi dozvoljeni pomak.")

    # --- Popusti ---------------------------------------------------------
    if action_type == "shopify.create_discount":
        pct = payload.get("percent")
        if pct is None:
            r.add(BLOCK, "discount_missing", "Popust mora imati 'percent'.")
        else:
            pct = float(pct)
            if pct > float(limits.get("max_discount_pct", 30)):
                r.add(BLOCK, "discount_max", f"Popust {pct:.0f}% prelazi maksimum brenda.")
            elif pct > float(limits.get("max_auto_discount_pct", 10)):
                r.add(REVIEW, "discount_auto", f"Popust {pct:.0f}% je iznad onoga što agent smije sam.")

    # --- Sadržaj prema kupcima -------------------------------------------
    if text:
        if MEDICAL_CLAIMS.search(text):
            r.add(BLOCK, "medical_claim", "Tekst sadrži tvrdnju o liječenju ili sprječavanju bolesti.")
        if GUARANTEE_CLAIMS.search(text):
            r.add(BLOCK, "guarantee_claim", "Tekst obećava garantovane rezultate.")
        if WEIGHT_PROMISE.search(text):
            r.add(BLOCK, "weight_promise", "Tekst obećava konkretan gubitak kilograma.")
        if PRICE_REDUCTION.search(text) and not payload.get("lowest_price_30d_shown"):
            r.add(BLOCK, "omnibus",
                  "Tekst najavljuje sniženje, a nije potvrđeno da se prikazuje najniža cijena iz zadnjih 30 dana "
                  "(postavi lowest_price_30d_shown: true kad je prikazana).")
        for rule_set in cat_rules:
            for pattern, severity, rule, message, waiver in CATEGORY_RULES.get(rule_set, []):
                if re.search(pattern, text, re.I) and not (waiver and payload.get(waiver)):
                    r.add(severity, rule, message)
        if "djeca" in cat_rules and action_type.startswith(("social.", "ads.create", "ads.launch")) \
                and not payload.get("age_range"):
            r.add(REVIEW, "age_range", "Sadržaj za igračke i bebe treba navesti uzrast (age_range).")
        if brand_cfg.get("has_supplements") and (not category or "suplementi" in cat_rules) and re.search(r"\b(suplement|supplement|protein|kreatin|creatine|vitamin)", text, re.I):
            r.add(REVIEW, "health_claims", "Tekst o suplementima: Kontrolor traži provjeru zdravstvenih tvrdnji.")

    if payload.get("presents_as_review") and not payload.get("review_source_id"):
        r.add(BLOCK, "fake_review", "Sadržaj se predstavlja kao recenzija kupca bez stvarne recenzije u izvoru.")
    if payload.get("contains_ai_person") and not payload.get("ai_label"):
        r.add(BLOCK, "ai_label", "Realističan AI prikaz osobe mora biti označen kao AI (AI Act, čl. 50).")
    if payload.get("audience") == "full_list":
        r.add(REVIEW, "full_list", "Slanje cijeloj listi kontakata ide na pregled.")

    return r


AI_REVIEW_INSTRUCTIONS = """Ti si Kontrolor AI marketinške agencije. Pregledaj predloženu radnju prije objave.
Provjeri: (1) da li je u skladu s brend knjigom, (2) da li krši pravila iz pravilnika,
(3) da li tvrdnje mogu dovesti kupca u zabludu, (4) jezik i pravopis za ciljno tržište.
Ako su priloženi "Podaci o proizvodu iz Shopifyja", to je izvor istine: tvrdnja koja se tamo nalazi
(materijal, perivost, boje, cijena, sastav) je POTVRĐENA i za nju ne traži provjeru kod dobavljača.
Prigovori samo tvrdnjama kojih NEMA u tim podacima ili koje im protivrječe, i cijenama koje se ne poklapaju.
Odgovori pozivom alata `verdict` (kratko: najviše 3 razloga).
'block' samo za jasno kršenje pravila. 'review' kad čovjek treba pogledati. Inače 'allow'."""


def ai_review(action_type: str, payload: dict, brand_book: str, rules_text: str, client, model: str,
              product_facts: str = "") -> tuple[str, str]:
    """Vraća (verdict, napomene). Na grešku vraća 'review' (sigurna strana)."""
    msg = (
        f"# Pravilnik\n{rules_text}\n\n# Brend knjiga\n{brand_book}\n\n"
        + (f"# Podaci o proizvodu iz Shopifyja (izvor istine)\n{product_facts}\n\n" if product_facts else "")
        + f"# Predložena radnja\nTip: {action_type}\nPodaci:\n```json\n{json.dumps(payload, ensure_ascii=False, indent=2)}\n```"
    )
    tool = {"name": "verdict", "description": "Presuda Kontrolora za predloženu radnju.",
            "input_schema": {"type": "object", "required": ["verdict"], "properties": {
                "verdict": {"type": "string", "enum": ["allow", "review", "block"]},
                "reasons": {"type": "array", "items": {"type": "string"}, "maxItems": 3,
                            "description": "Najviše 3 kratka razloga, svaki do 20 riječi."},
                "fixes": {"type": "array", "items": {"type": "string"}, "maxItems": 3}}}}
    try:
        from agencija.llm_tools import call_tool
        data = call_tool(client, model=model, tool=tool, max_tokens=1500, system=AI_REVIEW_INSTRUCTIONS,
                         messages=[{"role": "user", "content": msg}])
        if not data:
            raise ValueError("model nije vratio presudu")
        verdict = data.get("verdict", REVIEW)
        if verdict not in _ORDER:
            verdict = REVIEW
        notes = "; ".join(list(data.get("reasons") or []) + [f"Prijedlog: {f}" for f in data.get("fixes") or []])
        return verdict, notes
    except Exception as e:  # noqa: BLE001
        return REVIEW, f"AI pregled nije uspio ({e}); ide na ljudski pregled."


CONTENT_ACTIONS = ("social.", "email.", "support.", "shopify.update_product", "ads.create_campaign", "ads.launch_creative_test")


def review(action_type: str, payload: dict, brand_cfg: dict, *, brand_book: str = "", rules_text: str = "",
           client=None, model: str | None = None, categories: dict | None = None, rotation: dict | None = None,
           product_facts: str = "") -> Review:
    r = check_rules(action_type, payload, brand_cfg, categories, rotation)
    if r.verdict != BLOCK and client is not None and action_type.startswith(CONTENT_ACTIONS):
        verdict, notes = ai_review(action_type, payload, brand_book, rules_text, client, model, product_facts)
        r.ai_notes = notes
        if verdict != ALLOW:
            r.add(verdict, "ai_review", notes or "AI Kontrolor traži pregled.")
    return r
