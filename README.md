# AI agencija

Autonomni tim AI agenata koji vodi marketing Shopify superstorea za EU (elektronika, kozmetika,
moda, dom, ljubimci, bebe, igračke, fitness, nakit i druge kategorije).

## Rotacija kategorija

Marketing ide u tri sloja (`agencija/rotation.py`, podešavanja u `settings.yaml` → `rotation`):

1. **Izviđanje (besplatno):** organske objave se svaki dan rotiraju kroz sve kategorije.
2. **Stalni test (oko 25% budžeta za oglase):** svake sedmice 2-3 kategorije dobiju mali jednak
   budžet na 7 dana; redom, prvo one koje nikad nisu testirane, pa one testirane najdavnije.
3. **Pobjednici (ostatak budžeta):** kategorija prelazi ovdje kad u testu ima dovoljno narudžbi
   i ROAS iznad praga; vraća se u rotaciju kad predugo padne ispod praga.

Statusi kategorija i sedmični planovi čuvaju se u bazi (`category_state`, `rotation_weeks`),
a plan stiže na Telegram svakog ponedjeljka.
Ti upravljaš preko Telegrama; agenti rade 24/7 na tvom serveru.

## Kako radi

```
n8n (raspored) ──► API ──► posao (jobs.py) ──► agent (Claude + alati)
                                                  │
                                    čita: Shopify, Meta, Klaviyo, Google (samo čitanje)
                                    piše: SAMO kroz propose_action
                                                  │
                                   Kontrolor (tvrda pravila + AI pregled)
                                                  │
                                   Pravila autonomije (config/policy.yaml)
                                    │             │              │
                                 izvrši      Telegram: ✅/❌     blokiraj
```

SEO agent i Vizuelni kreator rade u posebnom, izolovanom kontejneru `skills` (Claude Agent SDK) s
vanjskim skillovima: claude-seo i claude-blog (vidi `THIRD_PARTY_NOTICES.md`). Slike pravi preko
OpenAI Images API-ja (`agencija/images_openai.py`); Gemini (banana-claude) je opcija u `settings.yaml`.
Taj kontejner nema bazu ni ključeve za Shopify, Meta, Klaviyo i Google Ads: sve što treba traži
od glavnog sistema preko internog API-ja, pa i njegove radnje prolaze kroz Kontrolora.
Plaćene slike imaju tvrdi dnevni limit (`max_images_per_day`), a svako pokretanje
tvrdi limit troška (`max_budget_usd`).

Svaka radnja se upisuje u bazu (tabela `actions`): ko je predložio, zašto, šta je Kontrolor rekao,
ko je odobrio i šta se desilo.

## Struktura

| Putanja | Šta je |
| --- | --- |
| `config/settings.yaml` | Prodavnica, kategorije, rotacija, limiti budžeta i popusta, modeli |
| `config/policy.yaml` | Šta agent smije sam, a šta ide tebi na odobrenje |
| `config/brands/store.md` | Brend knjiga s dijelom za svaku kategoriju (popunjavamo zajedno) |
| `prompts/*.md` | Upute za 10 agenata + zajednička pravila |
| `rules/kontrolor.md` | EU pravilnik (AI Act, Omnibus, GDPR, zdravstvene tvrdnje) |
| `agencija/kontrolor.py` | Tvrda pravila koja AI ne može zaobići |
| `agencija/actions.py` | Put radnje: prijedlog → Kontrolor → odobrenje → izvršenje |
| `agencija/llm.py` | Petlja agenta (Claude API, alati, MCP konektor) |
| `agencija/toolkit.py` | Koji agent dobija koje alate |
| `agencija/jobs.py` | Dnevni, sedmični i mjesečni poslovi |
| `agencija/bot.py` | Telegram bot: /status, /cekanje, /stop, /nastavi, dugmad ✅/❌ |
| `agencija/skills_runner.py` | Izolovani runner za agente sa skillovima (Agent SDK, limit slika) |
| `agencija/images_openai.py` | OpenAI slike: nova slika ili nova scena oko prave fotografije proizvoda |
| `agencija/remote_agent.py` | Veza glavnog sistema sa skill kontejnerom |
| `vendor/skills.lock` | Vanjski skillovi zaključani na tačan commit |
| `vendor/fetch_skills.sh` | Preuzima skillove na zaključani commit (koristi ga `Dockerfile.skills`) |
| `agencija/tools/shopify.py` | Shopify Admin GraphQL (Dev Dashboard app, client credentials) |
| `agencija/tools/mcp_remote.py` | Meta Ads, Klaviyo, Google Ads preko MCP-a |
| `db/schema.sql` | Baza: zadaci, radnje, KPI, kreative, bilješke, log |
| `n8n/rasporedi.json` | Rasporedi za n8n (uvoz jednim klikom) |
| `agencija/rotation.py` | Rotacija kategorija: izviđanje, test, pobjednici |
| `tests/` | 55 testova: pravila, rotacija, petlja agenta, baza, skill kontejner, OpenAI slike |

## Rasporedi (Europe/Sarajevo)

| Kad | Posao |
| --- | --- |
| Svaki dan 06:30 | Optimizacija oglasa (samo kad je budžet za oglase > 0) |
| Svaki dan 07:30 | Dnevni izvještaj na Telegram |
| Svaki dan 09:00 i 14:00 | Agenti rade zadatke koje je dodijelio Direktor |
| Ponedjeljak 07:00 | Istraživanje + plan sedmice |
| 1. u mjesecu 08:00 | Mjesečni izvještaj |
| 2. u mjesecu 10:00 | SEO audit obje prodavnice (claude-seo) |

## Pokretanje (Faza 1, radimo zajedno)

1. VPS u EU (npr. Hetzner), Docker i Docker Compose.
2. `cp .env.example .env` i popuni ključeve (nikad ih ne šalji u chat).
3. Popuni TODO u `config/settings.yaml` i brend knjigu (`config/brands/store.md`).
4. `docker compose up -d --build`
5. n8n: SSH tunel `ssh -L 5678:localhost:5678 server`, otvori http://localhost:5678,
   uvezi `n8n/rasporedi.json` i aktiviraj workflow.
6. Na Telegramu pošalji botu `/status`.

Testovi lokalno: `pip install -r requirements.txt claude-agent-sdk && vendor/fetch_skills.sh && pytest`
(integracijski testovi traže `DATABASE_URL` s praznom bazom i učitanom šemom).

## Stanje: šta radi, a šta čeka

Gotovo i testirano:
- Kontrolor (tvrda pravila), pravila autonomije, put radnje s odobrenjem, prekidač za gašenje
- Petlja agenta s alatima, zajednička memorija, zadaci Direktora, log troškova
- Telegram bot, interni API, rasporedi, Docker

- Skill kontejner: učitavanje claude-seo, claude-blog i banana skillova, zatvorena lista alata,
  dnevni limit slika, zaštićeni interni alati (provjereno s pravim Agent SDK-om)

Napisano, provjerava se na serveru i pravim nalozima u Fazi 1:
- Izgradnja Docker slika (ovdje nije bilo Docker servisa za probnu izgradnju)
- Prvo pravo pokretanje SEO i Vizuelnog agenta s Claude i OpenAI ključem
- Tačna cijena po slici za izabrani OpenAI model (model se mijenja u `settings.yaml`)
- Shopify upiti i mutacije (Admin API 2026-07): `productUpdate`, `discountCodeBasicCreate`
- MCP povezivanje s Meta Ads i Klaviyom (treba OAuth token za svaki server)
- Automatska lista alata samo za čitanje na MCP serverima

Dolazi u Fazi 2:
- Objave na mreže (Meta Graph API, TikTok, Pinterest) i inbox za podršku: dotad ove radnje nakon
  odobrenja dobijaju status `needs_integration` i ti ih objaviš ručno
- Video generator: dotad Vizuelni kreator pravi scenarije koje snimaš telefonom (i bez lica)
- claude-ads za Media buyera (Faza 4, kad krenu oglasi)
