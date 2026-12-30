# Plan de primera inversión (micro-capital) — 2026-12-23

Objetivo: primera exposición real pequeña, con foco en **validación operativa**
(más que en retorno), respetando los controles duros de riesgo.
Fecha objetivo: semana del **28-dic-2026**. Este plan se apoya en la robustez
offline del 2026-12-23 (`research/reports/robustness-2026-12-23.md`).

## 1. Resultados de robustez offline (resumen)

### TSMOM combinado (overlay + filtro funding; 4 símbolos 1d; 2020-09-22→2026-12-20)

| Prueba | Retorno total | Sharpe | Max DD |
| --- | ---: | ---: | ---: |
| Base | +40.50% | 1.24 | 3.82% |
| Costos x2 | +24.85% | 0.82 | 4.94% |
| Costos x3 | +10.94% | 0.40 | 8.86% |

- Años: 2021 +12.70% (Sharpe 2.28), 2022 −2.18% (−0.64), 2023 +14.74% (2.26),
  2024 +8.22% (1.81), 2025 +2.65% (0.68), 2026 −1.75% (−0.56).
- TSMOM baseline (solo para comparar): base Sharpe 1.03; costos x2 → 0.70;
  costos x3 → 0.36.
- Lectura: el edge existe y el DD es bajo, pero **es sensible a fricción**
  (825 fills) y los dos últimos años son flojos/negativos. El retorno neto cae
  fuerte si el fee/slippage real es 2-3× el supuesto.

### Carry rebalanceado 11 perpetuos (gross 80%/11; 2020-09-22→2026-11-30)

| Prueba | Retorno total | Sharpe | Max DD | Margin calls |
| --- | ---: | ---: | ---: | ---: |
| Base | +40.67% | 3.32 | 6.41% | 0 |
| Costos x2 | +30.39% | 2.57 | 7.53% | 0 |
| Costos x3 | +20.86% | 1.82 | 8.96% | 0 |
| Funding positivo ×0.5 | +3.31% | 0.38 | 8.83% | 0 |
| Funding positivo ×0.25 | −11.47% | −1.47 | 13.68% | 0 |

- Bloques: 2020-09→2022-09 **+31.30%** (Sharpe 7.25); 2022-09→2024-09 +3.12%
  (0.73); 2024-09→2026-11 +3.29% (3.39, vol 0.44%).
- Sensibilidad a inicio (mismo fin): 2020-10-15 +41.0% (3.37); 2021-01-01
  +37.2% (3.25); 2021-03-01 +23.6% (2.48). No es artefacto de una fecha, pero
  el gran retorno histórico viene de 2020-2022.
- Lectura: **resiliente a costos**, pero el retorno depende críticamente del
  nivel de funding positivo. En los últimos ~2 años el retorno absoluto es
  chico (~1.5% anual) con volatilidad muy baja; con funding positivo a la mitad
  el edge casi desaparece (Sharpe 0.38).

## 2. Restricciones operativas para la próxima semana

1. **No hay adaptador live validado** para ninguna de las dos variantes:
   - `trader.py --venue ccxt` solo acepta `--strategy tsmom` (no overlay/
     funding/combined). `CcxtVenue` tampoco hace seguimiento de posiciones
     (devuelve `{}`), por lo que el ciclo de stops/rebalanceo live no está
     probado end-to-end; el MCP CCXT hoy está en modo sandbox.
   - `carry_trader.py` es paper (`CarryPaperVenue`); no existe ejecución live
     de las dos patas (spot long + perp short), transferencias de margen,
     reconciliación con el exchange ni modo live.
2. **Mínimos reales de Binance y tope de posición con $100** (verificados con
   `ccxt` el 2026-12-23):
   - Spot: mínimo **$5** de notional por orden (DOGE $1). Perp USDT-M: **BTC $50**,
     **ETH/BCH/LINK/LTC $20**, **SOL/BNB/ADA/DOGE/DOT/XRP $5**.
   - Carry 11 con $100: 80%/11 = **$7.27 por símbolo**; no se puede ni abrir la
     pata perp de BTC ($50), ETH/BCH/LINK/LTC ($20). Para abrir los 11 pares
     haría falta ~**$688** (BTC perp $50 / 7.27%); y para que la banda de
     rebalanceo 5% supere el mínimo del perp de BTC ($50) haría falta
     ~**$13,750** de capital operativo (ETH/BCH/LINK/LTC ~$5,500; el resto
     ~$1,375). El ~$1,500 que se mencionó antes alcanzaba solo para los
     símbolos de mínimo $5, no para una ejecución fiel de los 11.
   - TSMOM combinado con $100: máximo teórico por activo en el backtest 50% del
     equity ($50) pero la regla dura de posición individual es 10% del capital
     ($10); y la banda de rebalanceo 2% = $2, por debajo del mínimo spot $5.
     Con $100 el sizing queda distorsionado y no replica la estrategia testeada.
   - Conclusión: **$100 no puede ejecutar fielmente P8.5-bis/carry 11 ni el
     TSMOM combinado tal como fueron testeados**. $100 es viable solo con una
     ficha nueva adaptada a micro-capital (spot-only, ≤10% por posición y
     ejecución cuando el delta supere el mínimo de $5).
3. **Regla dura de riesgo**: no se opera en real sin operación paper equivalente
   previa y confirmación explícita; el TSMOM paper está plano (sin señal aún) y
   el carry solo tiene posiciones abiertas en paper, sin cierres.

## 3. Plan recomendado para la semana del 28-dic

**No ejecutar dinero real el lunes con la infraestructura actual.** Usar la
semana para dejar el camino operativo listo y decidir el candidato:

1. **28-31 dic — sandbox/testnet (sin dinero real)**:
   - Implementar el adaptador live **spot-only** para la regla micro-capital
     (P10.6): seguimiento de posiciones, stops 8%/objetivo 16%, idempotencia,
     `client_order_id`, reconciliación y filtro de mínimo $5.
   - Probar ejecución de órdenes y reconciliación con CCXT sandbox; si se
     elige carry más adelante, practicar las dos patas y margen en testnet.
   - Definir credenciales live con permiso **trade only, sin retiro**; no
     activarlas hasta completar el smoke test.
2. **Candidato $100 seleccionado — `t-72751d24` (P10.6, 2026-12-23)**:
   - Ficha nueva ejecutada: TSMOM combinado spot, max $10/activo, orden mínima
     $5, stop −8%/objetivo +16%, ejecución next-open.
   - Backtest 2020-09-22→2026-12-20: **$100 → $117.77 (+17.77%)**, Sharpe
     **0.89**, max DD **4.10%**, vol 3.01%, 589 trades, fees $5.13, DSR 0.989;
     benchmark BTC Sharpe 0.70/DD 76.63%. **Candidato** (pasa todos los gates).
   - Es un piloto operativo: con $100 el retorno en dólares es chico; el valor
     es validar ejecución, stops, reconciliación y disciplina.
   - **Carry 11** queda para cuando exista adaptador live de dos patas y capital
     operativo acorde (~$13,750 para rebalanceo fiel de todos; o una variante
     nueva con menos símbolos/banda adaptada, pre-registrada). No para $100.
3. **Primera orden real** solo después del smoke test sandbox, con credenciales
   trade-only, `state/HALT` funcional, operación paper equivalente registrada y
   confirmación explícita del usuario. Monto máximo: **$100**; no escalar sin
   revisar métricas.

## 4. Checklist antes de la primera orden real

- [x] Estrategia elegida y monto máximo a arriesgar definidos por el usuario:
      P10.6 `t-72751d24`, **$100**.
- [x] Adaptador live spot-only implementado (`micro_trader.py`) con seguimiento
      de posiciones, stops/objetivo, idempotencia (`clientOrderId`), HALT y
      reconciliación; **smoke test sandbox OK** (2026-12-23, ver
      `docs/micro-live-adapter.md`).
- [ ] Credenciales live trade-only en `.env.micro_live` (template
      `.env.micro_live.example`; lectura + spot trading, sin retiros) o en
      `.env` root con `binance_api_key` + `binance_api_secret`;
      `python micro_trader.py live-check` en verde y cuenta live reconciliada;
      `state/HALT` funcional. Estado 2026-12-30: credenciales live OK,
      permisos spot trading OK y retiros off; **falta fondear ≥$100 USDT en
      Spot** (`live-check` solo falla `usdt_free_ge_100`).
- [ ] Operación paper equivalente registrada en el journal (regla dura): el
      flujo paper local P10.6 ya está implementado (`python micro_trader.py
      paper`) con libro inicial `state/micro_paper.json` plano $100.00 y
      journal `state/trades_micro_paper.csv`; la señal P10.6 está plana hoy
      (pesos 0), así que aún no hay operación. Cuando aparezca señal, correr
      `python micro_trader.py paper` antes de cualquier orden real.
- [ ] `reconcile.py`/`reconcile_carry.py` limpios y plan de riesgo registrado
      en `risk_engine.py` (para spot spot-only, `trader` no interviene; el
      adaptador micro usa su propio estado).
- [ ] Confirmación explícita del usuario para esa orden concreta.
