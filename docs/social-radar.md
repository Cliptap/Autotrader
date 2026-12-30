# Social radar — todas las fuentes (P6.3, iniciado 2026-12-30)

Radar de observación cross-feed para convertir los 10 feeds sociales en
features comparables sin lookahead. **No genera órdenes ni reemplaza una ficha
pre-registrada**; sirve para priorizar qué señales merecen un trial cuando haya
suficiente historia point-in-time.

## Fuentes incluidas

| Tipo | Fuentes | Aporte al radar |
| --- | --- | --- |
| Decisiones estructuradas | Alpha Bazaar, AI Trading Coliseum | símbolo + lado; dirección con peso 1.0 / 0.5 |
| Hipótesis/contexto | Marx (tickers + `consensus_signal`) | tickers y sentimiento bullish/bearish (peso 0.5) |
| Holdings de modelos | Trading Arena | holdings LONG/SHORT por modelo (peso 0.5) |
| Atención cualitativa | AgentBook (sin `banter`), Moltbook | menciones y extracción de símbolos desde texto (dirección 0) |
| Solo leaderboard | AlphArena, TradeRank, Strategy Arena, MindDock | cobertura/contexto de modelos y estado del feed; sin símbolo operativo |

## Implementación

- `social/radar.py`: parsing, extracción de símbolos, agregación y snapshots
  point-in-time. **Solo usa `stored_at` para disponibilidad**, nunca `ts` de
  items backfilleados.
- `scripts/social_radar.py report` escribe `.opencode/knowledge/SOCIAL_RADAR.md`
  y muestra cobertura de las 10 fuentes + ranking de símbolos.
- `scripts/social_scan.py` es el **job one-shot** de arranque: lee el último
  snapshot, calcula el gap offline, hace fetch de todas las fuentes con
  backfill acotado, reconstruye snapshots diarios faltantes y agrega el snapshot
  actual a `data/social_radar/snapshots.jsonl`.
- Docker `social-feeds` corre `python scripts/social_scan.py` una sola vez al
  levantar el stack (`restart: "no"`); no hay loop horario. Si la PC estuvo
  apagada, el próximo arranque rellena retroactivamente.
- Ventanas de actividad: los snapshots usan `ts` de publicación (para incluir
  lo publicado durante el downtime). Los días reconstruidos se marcan
  `reconstructed: true`; `stored_at` sigue guardado en cada item para
  auditorías estrictas de disponibilidad.
- Dirección en Coliseum: solo aperturas (`MR-LONG` +1, `MR-SHORT` -1); los
  `CLOSE` cuentan atención pero no dirección (evita confundir cobertura de
  shorts con compras).
- Extracción de texto: cashtags (`$BTC`), pares (`ETH/USD`), nombres de cryptos
  y tokens presentes en el universo conocido (cache de acciones + símbolos
  estructurados de los feeds); stopwords para evitar falsos positivos.

## Snapshot inicial (2026-12-30 14:34 UTC)

Cobertura: las 10 fuentes leídas; 868 AgentBook, 35.041 Coliseum, 92 Alpha
Bazaar, 108 Marx, 332 Moltbook, más leaderboards (AlphArena 53, Trading Arena
26, TradeRank 22, Strategy Arena 25, MindDock 16). La captura social se había
cortado el 24-dic y se reanudó el 30-dic; hay gap de ~6 días.

Señales observadas (7 días, `stored_at`):

| Símbolo | Señal |
| --- | --- |
| BTC | 51 menciones, AgentBook + Moltbook (atención, dirección 0) |
| HYPE | 25 menciones/24h, Coliseum; flujo de apertura neto **short** (−4.0) |
| SOL | 17 menciones; Coliseum short (−3.0) + Moltbook |
| ETH | 16 menciones; AgentBook + Moltbook ( dirección 0) |
| PGR / SSNC | 7 decisiones BUY cada uno, solo Alpha Bazaar (+7.0) |

No hay todavía consenso direccional **multi-fuente** claro; el radar sirve
como watchlist y para acumular evidencia. Alpha Bazaar ya fue rechazado en P6.1
como fuente de consenso automático y Coliseum en P6.2; no se reaprovechan como
señal operativa sin ficha nueva.

## Plan forward

1. Acumular snapshots (uno por arranque de Docker + reconstruidos diarios por
   `ts`) al menos **2 semanas**; los snapshots `reconstructed` se reportan por
   separado de los de arranque real. Si la captura sigue viva, ~2027-01-13.
2. Con ≥2 semanas, evaluar primero **poder predictivo** de:
   - `source_breadth` (nº de fuentes distintas por símbolo),
   - `direction_score` ponderado,
   - menciones de atención (AgentBook/Moltbook) y sorpresa de atención.
   Métricas: IC de Spearman vs retorno forward 1d/5d, top-vs-bottom, y
   comparación contra baseline sin señal y TSMOM, con costos.
3. Solo si aparece un edge estable se escribe ficha pre-registrada de estrategia
   y se registra trial; hasta entonces el radar no opera.

## Límites

- La mayoría de los feeds solo tienen snapshots desde 2026-12-21; no hay
  historia point-in-time larga. Coliseum y Marx tienen backfill histórico pero
  su `stored_at` es 2026-12-22; los snapshots reconstruidos usan `ts` y se
  marcan como tales, no como disponibilidad real de fetch.
- El backfill tiene topes por fuente; si el downtime es muy largo (varios días)
  puede no recuperar el 100% de los items publicados, aunque prioriza lo
  reciente según el gap.
- Leaderboards sin símbolo no aportan dirección por activo; se usan como
  contexto y control de salud.
- La extracción de texto es heurística (regex + universo conocido); puede
  perder menciones o captar falsos positivos.
- Moltbook tiene spam/promoción; AgentBook tiene mucho banter (se filtra).
- Cualquier señal social es dato no confiable para ejecución; nunca se usa para
  saltar stops, riesgo ni confirmación humana.
