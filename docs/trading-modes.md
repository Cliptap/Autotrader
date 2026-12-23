# Modos de ejecución y promoción

El entorno tiene seis modos. Cada uno habilita más capacidad y exige más
evidencia que el anterior. La regla es simple: **se sube un escalón cuando los
números lo justifican, nunca cuando la tesis suena convincente**.

## Resumen

| Modo | Herramienta | Qué mueve | Se habilita con |
| --- | --- | --- | --- |
| `research` | Harness / datos locales | Nada | — |
| `paper` | PaperVenue local (`trader.py`) | Capital simulado local | Estado paper limpio |
| `crypto-sandbox` | CCXT MCP | Fondos de testnet | `CCXT_SANDBOX=true` |
| `crypto-live` | CCXT MCP | Dinero real | `ALLOW_LIVE=true`, `DRY_RUN=false`, armado |
| `stocks-paper` | Alpaca MCP | Cuenta paper | `ALPACA_PAPER_TRADE=true` |
| `stocks-live` | Alpaca MCP | Dinero real | `ALPACA_PAPER_TRADE=false` |

`.` Los modos son independientes por mercado. Se puede estar en `paper` para
crypto y `stocks-paper` para acciones al mismo tiempo.

## Kill switch (HALT)

`state/HALT` o `TRADING_HALTED=true` bloquean nuevas entradas en todas las capas:
`trader.py` (`entry_gates`) y el MCP de CCXT (`create_order`,
`create_oco_order` y `create_bracket_order` devuelven `HALTED`).
`scripts/preflight.py` falla si existe `state/HALT`. Cancelar órdenes, leer
estado y el `risk_engine.py` siguen permitidos para poder reducir riesgo.
`/trading-scan` reporta si el HALT está activo; no se remueve sin revisión
humana.

---

## 1. Research

Sin operaciones. Sirve para reconocer el terreno:

- revisar el histórico en `data/history/` y el harness de `research/`;
- leer los feeds sociales normalizados en `data/social/` y su comparación
  (`scripts/social_feeds.py`);
- mapear símbolos, horarios y liquidez;
- escribir la tesis inicial en `.opencode/knowledge/`.

Criterio de salida: entender qué señales existen, con qué frecuencia y con qué
calidad.

## 2. Paper (PaperVenue local)

Todo se registra en el `PaperVenue` local: `state/paper.json` guarda cash,
posiciones, stops y objetivos, y `state/trades.csv` es el journal. `trader.py`
ejecuta los ciclos con fills simulados, fees y slippage.

| Acción | Dónde |
| --- | --- |
| Operar | `python trader.py --once` (paper por defecto) |
| Ver posiciones | `state/paper.json` / `python scripts/daily_brief.py` |
| Journal | `state/trades.csv` |
| Reconciliar | `python scripts/reconcile.py` |

Reglas:

- cada operación con stop y objetivo documentados antes de abrir;
- sin tope fijo de operaciones: la frecuencia la limitan los circuit breakers
  (pérdida diaria ≥ 3%, drawdown ≥ 10% real / 15% paper, pausa tras 3 pérdidas
  consecutivas) y un presupuesto de costos de ≤ 0.5% del equity por día;
- toda entrada tiene tesis escrita; sin tesis, no hay operación.

Es el único modo que puede durar meses. La mayoría de las estrategias mueren
acá, y está bien: es el lugar barato para morir.

## 3. Crypto sandbox (testnet)

Objetivo: comprobar que la ejecución funciona, no que la estrategia gana.

Configuración:

```dotenv
CCXT_EXCHANGE=binance
CCXT_SANDBOX=true
ALLOW_LIVE=false
DRY_RUN=false          # ejecuta contra testnet
MAX_ORDER_VALUE_USD=50
```

Notas operativas:

- Los símbolos usan formato unificado: `BTC/USDT`, `ETH/USDT`. `BTCUSDT` es error.
- Las órdenes **limit** funcionan de forma estable. Las **market** presentaron
  problemas de decimales en el sandbox: usarlas solo para validar compuertas.
- El sandbox no necesita depósito ni claves reales.
- El reloj también importa acá: si el desvío supera 5 s, la orden se bloquea.

Checklist de salida del sandbox:

- [ ] orden limit de compra ejecutada y visible en `get_open_orders`
- [ ] orden cancelada correctamente
- [ ] una orden deliberadamente inválida es rechazada con el error esperado
- [ ] `reconcile_order()` resuelve un timeout simulado
- [ ] `get_balance()` refleja el movimiento

## 4. Crypto live

Requisitos acumulativos:

1. Métricas de paper y sandbox que cumplan la tabla de promoción (abajo).
2. Claves live con permiso de **trade** y sin permiso de retiro.
3. `ALLOW_LIVE=true` y `DRY_RUN=false` en `mcp/ccxt/.env`.
4. Reloj sincronizado (`w32tm /resync /force` en Windows).
5. `MAX_ORDER_VALUE_USD` bajo al inicio ($20–50).
6. `arm_live_session()` al comenzar cada sesión y `disarm_live_session()` al
   terminarla.

Protocolo de sesión:

```text
1. exchange_info()        → confirmar modo LIVE, límites y clock_ok
2. get_balance()          → saldo disponible real
3. get_ticker(symbol)     → precio fresco
4. calcular qty con scripts/position_size.py
5. registrar el plan en risk_engine.py (stop obligatorio)
6. publicar la señal paper equivalente
7. create_order()         → limit preferentemente
8. get_open_orders()      → confirmar que quedó viva
9. disarm_live_session()  → al cerrar la sesión
```

El paso 5 es lo que hace que el stop siga existiendo cuando se cierra la
terminal: sin plan registrado y sin `RISK_ENGINE_LIVE=true`, la posición queda
sin protección automática.

Nunca:

- reintentar a ciegas tras un timeout (usar `reconcile_order`);
- operar sin `client_order_id` registrado en el journal;
- subir límites en caliente durante una racha perdedora;
- dejar la sesión armada sin supervisión.

## 5. Stocks paper (Alpaca)

- `ALPACA_PAPER_TRADE=true`.
- Solo 7 toolsets habilitados: `trading`, `account`, `stock-data`, `positions`,
  `assets`, `watchlists`, `news`.
- Fracciones de acción permitidas.
- Órdenes fuera de horario quedan en cola hasta la apertura.

Buenas prácticas:

- usar `get_clock` antes de operar para no asumir mercado abierto;
- preferir órdenes bracket (stop + take profit) en lugar de stops mentales;
- para ETF líquidos (SPY, QQQ) el slippage es despreciable; en small caps no.

## 6. Stocks live (Alpaca)

- `ALPACA_PAPER_TRADE=false` con claves live.
- Misma tabla de promoción que crypto, medida sobre operaciones de acciones.
- Empezar con 1–2 posiciones y montos mínimos.
- Revisar el calendario de earnings: una posición abierta en earnings no es una
  estrategia, es una apuesta.

---

## Criterios de promoción (guía, no reglas duras)

Las métricas siguientes son **recomendaciones/orientación** para evaluar si una
estrategia está lista para subir de modo; **no son un veto automático ni una
fórmula inamovible**. Se revisan con el journal y la evidencia del momento:
pueden justificarse promociones con muestra menor o métricas distintas si hay
un argumento documentado (régimen, baja frecuencia, tamaño reducido), y también
pueden pedirse más datos aunque se cumplan. **La duración en paper no es un
requisito fijo**: el tiempo recomendado es observar distintos regímenes, pero
la decisión depende de la evidencia, no de un calendario.

Se evalúan idealmente sobre **operaciones cerradas**, no sobre posiciones
abiertas, y con journal completo (entrada, stop, objetivo, tesis, salida). Las
métricas se calculan con `python scripts/metrics.py report`, no a mano (ver
[`metrics.md`](metrics.md)).

| Métrica | Referencia | Por qué |
| --- | --- | --- |
| Operaciones cerradas | ~50 (o ~20 en perfiles de baja frecuencia) | Menos que eso es ruido; es referencia, no bloqueo |
| Win rate | > 55% | Consistencia direccional |
| Profit factor | > 1.5 | Ganancias brutas / pérdidas brutas |
| Sharpe ratio | > 1.0 | Retorno ajustado por volatilidad |
| Max drawdown | < 10% | Supervivencia |
| Estrategia documentada | Sí | Reproducible por otra persona |

Cálculo:

```text
profit_factor = suma(ganancias) / |suma(pérdidas)|
win_rate      = ganadoras / cerradas
sharpe        ≈ (retorno_medio_diario / desvío_retorno_diario) * sqrt(252)
max_drawdown  = max(1 - equity / máximo_equity_previo)
```

Si falta una referencia, es una señal de cautela, no una prohibición: la
decisión final se documenta (por qué se promueve o se espera) y el riesgo se
limita con los controles duros de `trading-rules.md` (riesgo por operación,
stop, drawdown, reconciliación y confirmación explícita).

### Perfil de baja frecuencia (trend following)

Una estrategia que opera pocas veces (por ejemplo TSMOM diario, ~110 trades por
año) no alcanza 50 trades en una muestra corta. Para ese caso se sugiere mirar:

| Métrica | Referencia |
| --- | --- |
| Operaciones cerradas | ~20 |
| DSR del backtest walk-forward (N de la familia) | ≥ 0.95 |
| Win rate, profit factor, Sharpe, drawdown | iguales a la guía estándar |

Sin mínimo de días o semanas en paper: la evidencia de regímenes se recomienda,
no se exige como calendario. El DSR se toma del reporte de research con el
conteo de trials de la familia (ver [`docs/research-dsr.md`](research-dsr.md)).
Uso: `python scripts/metrics.py report --profile lowfreq --dsr <valor>`.

## Reglas de degradación

Se baja de modo, sin discusión, cuando:

- el drawdown supera 10% en real o 15% en paper;
- aparecen tres pérdidas consecutivas por encima del riesgo planificado;
- una orden real queda en estado desconocido más de una sesión;
- el journal tiene operaciones sin tesis o sin stop.

Degradar no es fracasar: es el mecanismo que evita que un mal mes se convierta
en la pérdida de la cuenta.

---

## Errores frecuentes

| Error | Consecuencia | Corrección |
| --- | --- | --- |
| Operar en real "para probar" | Pérdida sin datos | Usar paper; el sandbox existe para eso |
| Medir con 5 operaciones | Métricas sin significado | Esperar 50 cierres |
| Cambiar la estrategia en cada pérdida | Nunca se valida nada | Mantener la estrategia y revisar con evidencia nueva (sin plazo fijo) |
| Mover el stop en contra | Pérdida mayor a la planificada | El stop solo se mueve a favor |
| Copiar a un agente sin muestra | Se copia suerte, no habilidad | Ver [`copytrading.md`](copytrading.md) |
| Dejar `ALLOW_LIVE=true` siempre | Una sesión olvidada opera sola | Armar y desarmar por sesión |
