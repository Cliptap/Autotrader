# Reconciliación paper ↔ real

Cuatro registros cuentan la misma historia y, tarde o temprano, dejan de
coincidir: los planes del motor de riesgo, la cuenta paper local, la
cuenta real en el venue y el journal. La reconciliación encuentra la diferencia
antes de que la diferencia encuentre al operador.

`scripts/reconcile.py` es **read-only**. No corrige nada: reporta. Corregir un
descuadre es una decisión, no un script.

## Las cuatro fuentes

| Fuente | Dónde vive | Qué representa |
| --- | --- | --- |
| Planes | `state/positions.json` | Lo que el motor de riesgo protege |
| Paper | `state/paper.json` | El libro del `PaperVenue` local (`trader.py`) |
| Venue | CCXT (saldos) / Alpaca (posiciones) | El libro real |
| Journal | `state/trades.csv` | Lo que quedó registrado |

El libro paper es local (`state/paper.json`); no hay fuentes remotas para esa capa.

## Qué compara

### Plan contra venue

Para cada plan activo (`open` o `closing`):

| Hallazgo | Severidad | Significado |
| --- | --- | --- |
| `plan_missing_at_venue` | error | El plan espera posición y el venue no la tiene |
| `plan_qty_short` | warn | Hay menos cantidad que la registrada |
| `plan_qty_extra` | info | Hay más cantidad que la registrada |
| `plan_qty_unknown` | warn | No se pudo leer el venue (sin claves, sin red) |
| `order_in_flight` | info | Hay una orden abierta (`new`, `partially_filled`, etc.) para ese venue+símbolo; la posición puede estar en tránsito |
| `venue_orders_unavailable` | warn | No se pudieron leer las órdenes abiertas del venue; el resto de la reconciliación sigue |

En CCXT spot no existen "posiciones": se compara contra el saldo libre del
activo base (`BTC/USDT` → `BTC`). En Alpaca se compara contra la posición real.

Para evitar falsos positivos entre dos corridas mientras una orden está en
vuelo, `reconcile()` acepta `venue_orders` (opcional). Si un plan activo tiene
una orden con estado abierto (`new`, `partially_filled`, `open`, `pending` o
`accepted`) en su venue y símbolo, se emite `order_in_flight` (info) en lugar de
`plan_missing_at_venue`, `plan_qty_short`, `plan_qty_unknown` o
`plan_qty_extra` para ese plan. Los demás símbolos se siguen verificando; las
órdenes con estado no abierto (`filled`, `canceled`, `rejected`) se ignoran y
las órdenes de símbolos sin plan activo no se reportan.

`cmd_run` obtiene las órdenes abiertas de forma read-only: Alpaca vía
`GET /v2/orders?status=open` y CCXT vía `fetch_open_orders(symbol)` por cada
símbolo activo (respetando `CCXT_SANDBOX`). Si la consulta falla, se agrega una
advertencia `venue_orders_unavailable` y la reconciliación continúa.

### Venue contra planes

Una posición en Alpaca sin plan es una posición **sin stop protegido**:
`venue_unmanaged`. En CCXT no se reportan saldos sin plan porque un balance no
es una posición (el faucet de testnet, por ejemplo, tiene cientos de activos).

### Paper contra planes

- `paper_without_plan` (info): posición paper propia (`source: self`) sin plan.
- `plan_without_paper` (warn): plan activo sin posición paper equivalente.

Las posiciones **copiadas** (`source: copied:<id>`) se excluyen a propósito: no
las abriste vos y no llevan plan propio.

### Journal contra planes

Un plan cerrado por el motor debe tener su fila en `state/trades.csv`
(`journal_missing`). Si no la tiene, las métricas no lo van a contar y el
win rate queda incompleto.

La ventana de coincidencia es de 24 horas desde `closed_at`, comparando el
activo base.

## Uso

```bash
python scripts/reconcile.py                 # tabla para la consola
python scripts/reconcile.py --markdown      # bloque para el handoff
python scripts/reconcile.py --out .opencode/knowledge/reconciliation.md
python scripts/reconcile.py --json
python scripts/reconcile.py --tolerance 0.01
```

Códigos de salida:

| Código | Significado |
| --- | --- |
| `0` | Sin diferencias accionables (puede haber informativos) |
| `2` | Hay advertencias o errores |
| `1` | No se pudo leer el estado local |

`--tolerance` es relativa (default 0.5%): absorbe redondeos de cantidad sin
esconder un descuadre real.

## Cómo resolver cada hallazgo

Nunca en automático. Siempre con evidencia del venue.

| Hallazgo | Acción |
| --- | --- |
| `plan_missing_at_venue` | Verificar en el exchange/broker; si la posición no existe, `plan remove` con motivo |
| `plan_qty_short` | Revisar fills parciales; ajustar el plan a la cantidad real |
| `plan_qty_extra` | Confirmar si hubo una compra manual; si es intencional, registrar un plan nuevo |
| `venue_unmanaged` | Abrir un plan con stop o cerrar la posición |
| `paper_without_plan` | Registrar el plan si la posición es propia y sigue viva |
| `plan_without_paper` | Verificar si la señal paper se publicó; si no, publicarla |
| `journal_missing` | Agregar la fila al journal con el precio de salida real |
| `order_in_flight` | Esperar fill/cancelación y volver a correr `reconcile.py`; no duplicar el plan ni enviar otro cierre |
| `venue_orders_unavailable` | Revisar credenciales/red del venue; mientras tanto, confirmar órdenes a mano antes de decidir |

## Carry de dos patas (spot long + perp short)

El carry delta-neutral tiene dos libros en el mismo símbolo: spot y perp. Se
reconcilian con `carry_venue.reconcile_two_leg()` y el CLI
`python scripts/reconcile_carry.py --spot-file ... --perp-file ...`, que
compara cantidades base esperadas por pata contra los snapshots de cada venue y
reporta `spot_missing_at_venue`, `perp_missing_at_venue`, `spot_qty_mismatch`,
`perp_qty_mismatch`, `spot_extra_at_venue`, `perp_extra_at_venue` y
`leg_imbalance`/`venue_leg_imbalance`. Detalle del modelo y del paper venue:
[`docs/carry.md`](carry.md).

## Cuándo correrlo

| Momento | Por qué |
| --- | --- |
| Al abrir sesión | Antes de decidir nada |
| Después de un cierre del motor | Confirmar que el journal quedó completo |
| Antes de operar en real | Un descuadre en paper se vuelve caro en real |
| Revisión semanal | Detectar deriva silenciosa |

## Límites

- **No ve intenciones.** Si hay una posición real sin plan porque decidiste
  salir del sistema, va a seguir figurando hasta que la cierres o la registres.
- **Órdenes en vuelo:** se detectan y suprimen el reclamo de posición faltante o
  corta mientras la orden está abierta; las órdenes de símbolos sin plan activo
  no se reportan. Una consulta fallida se avisa con `venue_orders_unavailable`.
- **No lee la API de órdenes si no está configurada.** Si faltan claves o el
  endpoint falla, el reporte sigue siendo válido para las posiciones y el
  journal, con la advertencia correspondiente.
- **No corrige.** Esa es la característica, no la limitación.
