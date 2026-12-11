# Tuđi kod koji koristimo

Skillovi se ne nalaze u ovom repozitoriju; `vendor/fetch_skills.sh` ih preuzima na tačan commit iz
`vendor/skills.lock` prilikom izgradnje kontejnera `skills`. Svi su pod MIT licencom, a licenca
svakog projekta ostaje u njegovoj mapi (`/opt/plugins/<ime>/LICENSE`).

| Projekat | Autor | Licenca | Za šta ga koristimo |
| --- | --- | --- | --- |
| [claude-seo](https://github.com/AgriciDaniel/claude-seo) | Agrici Daniel i saradnici | MIT | SEO audit, Shopify i e-commerce SEO, schema, hreflang |
| [claude-blog](https://github.com/AgriciDaniel/claude-blog) | Agrici Daniel i saradnici | MIT | Članci, provjera činjenica, prevod, recenzija kvaliteta |
| [banana-claude](https://github.com/AgriciDaniel/banana-claude) | Agrici Daniel | MIT | Opciono: slike preko Google Gemini API-ja (podrazumijevano koristimo OpenAI) |

Planirano za Fazu 4: [claude-ads](https://github.com/AgriciDaniel/claude-ads) (MIT) za Media buyera.
