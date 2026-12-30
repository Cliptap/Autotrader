# P6.3 — Social radar cross-feed: protocolo de observación forward (2026-12-30)

No es un trial ni una estrategia operativa todavía. Es el protocolo
pre-registrado para medir, sin lookahead, si los 10 feeds sociales aportan una
señal predictiva después de ≥2 semanas de snapshots con `stored_at` real.

## Datos

- `data/social_radar/snapshots.jsonl`: snapshots generados por el job one-shot
  `scripts/social_scan.py` al levantar Docker. Para rellenar downtime se hace
  backfill y se usan ventanas por `ts` de publicación; los snapshots de días
  pasados se marcan `reconstructed: true`. `stored_at` queda en cada item para
  auditoría estricta.
- Universo evaluable: cripto majors con datos locales (BTC, ETH, SOL, BNB, XRP,
  ADA, DOGE, DOT, LINK, LTC, BCH, AVAX, ARB, HYPE) y acciones/ETFs del cache
  local; los símbolos sin serie de precios se reportan pero no se evalúan.
- Primer snapshot: 2026-12-30 14:34 UTC. Captura social reiniciada ese día tras
  gap del 24-dic; el reloj de 2 semanas corre desde la reanudación (~13-ene si
  sigue continua).

## Features a evaluar (pre-registradas)

Para cada snapshot diario 00:00 UTC (o el primero disponible después) y cada
símbolo:

- `breadth_7d`: número de fuentes distintas con mención en las últimas 168 h.
- `direction_score_7d`: suma ponderada de dirección (Alpha Bazaar 1.0,
  Coliseum aperturas 0.5, Marx consensus 0.5, Trading Arena holdings 0.5;
  texto = 0).
- `attention_24h`: menciones en las últimas 24 h.
- `attention_surprise`: `attention_24h` dividido por su media de 7 días
  (cuando haya ≥7 días de snapshots).

## Evaluación (después de ≥2 semanas)

- Retornos forward 1d y 5d desde el precio disponible al snapshot (cierre
  crypto; para acciones, último cierre/yahoo local) con costos 0.10% + 0.05%.
- IC de Spearman de cada feature contra retorno forward; top-vs-bottom.
- Comparar contra baseline sin señal y TSMOM combinado.
- Reportar tamaño muestral y no sacar conclusiones antes de 2 semanas. Si el IC
  es inestable o nulo, `reject`; si aparece edge, **ficha de estrategia nueva**
  con gates estándar y trial registrado. El radar no opera por sí solo.

## Límites

- Sesgo de cobertura: feeds con backfill (Coliseum/Marx) tienen `stored_at`
  2026-12-22; no se evalúan como disponibles antes de esa fecha.
- Spam/banter y extracción heurística de texto.
- Sin auto-copy ni ejecución: toda orden real exige ficha, paper y confirmación.
