# Ficha de hipótesis — Carry de funding con rebalanceo de notional (P8.4, 2026-12-22)

Escrita antes de correr. Sucede al trial `t-9dc52bda` (basis real + margen, sin
rebalanceo) que fue **rechazado**: +434.62% y Sharpe 3.95, pero DD 22.85% y 355
días de margin call (margen mínimo 0.119 < 0.20), porque la cantidad base fija
deja crecer el notional perp con el precio mientras el equity (delta-neutral)
queda casi plano.

## Idea y racional

El carry delta-neutral (spot long + perp short) cobra funding positivo, pero con
cantidad fija el notional deriva con el precio y el margen inicial se viola.
Hipótesis: **rebalancear diariamente el notional perp a un objetivo de 20% del
equity actual por símbolo** (con la pata spot igual, para mantener delta
neutral) mantiene el apalancamiento constante, elimina los margin calls y reduce
el drawdown, a costa de fees/slippage de rebalanceo y de parte del funding.

## Datos

- Spot 1d Binance Vision BTCUSDT, ETHUSDT, SOLUSDT, BNBUSDT
  (`data/history/klines/spot/`).
- Perp UM 1d Binance Vision mismos 4 símbolos (`data/history/klines/futures/`).
- Funding UM 8h (`data/history/funding/`) mismo rango.
- Rango efectivo: intersección de días comunes spot+perp dentro de
  2020-09-22 → 2026-11-30.
- Funding diario = suma de tasas 8h del día; se acredita usando el cierre perp
  del día anterior (sin lookahead).

## Regla fija

| Parámetro | Valor |
| --- | --- |
| Entrada | apertura del primer día común: spot long + perp short, misma cantidad base |
| Tamaño inicial | 20% del equity inicial de notional perp por símbolo (80% total) |
| Spot fill | open × (1 + 0.02% slippage), fee 0.10% |
| Perp fill | open × (1 − 0.02% slippage), fee 0.05% |
| Funding | short recibe `rate × qty × cierre_perp_previo`; negativo paga |
| Cuenta | margen cruzado: equity = cash + valor spot + PnL no realizado perp short |
| Margen inicial | 20% del notional perp (chequeo al entrar) |
| Margen mantenimiento | 10% del notional perp; liquidación de ambas patas con fee 0.5% perp |
| **Rebalanceo** | **diario al cierre, objetivo 20% del equity actual por símbolo (simétrico: sube y baja)** |
| **Banda de rebalanceo** | **5% relativo: se opera solo si `|qty_objetivo − qty| / qty > 5%`** |
| Costos de rebalanceo | mismos fees/slippage sobre el notional transado (spot y perp) |
| Salida | cierre del último día: vender spot y recomprar perp con slippage+fee |
| Sensibilidad | variante `intrabar`: marca peor caso high/low (perp high + spot low) para detectar liquidación intrabar |

Orden por día: funding → marca al cierre → rebalanceo a objetivo → chequeo de
margen/liquidación. El rebalanceo es simétrico: reduce posición si el equity
cae (de-riesgo) y la aumenta si sube (apalancamiento constante).

## Veredicto (antes de correr)

Candidato a paper del módulo de dos patas (`carry_venue.py` + `reconcile_carry.py`,
P8.5) solo si cumple **todo**:

- Retorno neto total > 0.
- Sharpe anual neto ≥ 0.5.
- Max drawdown < 15%.
- ≥ 55% de los días con dato de funding tienen flujo positivo.
- Sin evento de liquidación y **0 días de margin call** (`equity < margen inicial`).

La variante `intrabar` es una sensibilidad conservadora: se reporta
`intrabar_breach_days` y se anota si cambiaría el veredicto; no es el gate
primario. Si falla cualquiera → `reject` registrado como trial.

## Límites

- Rebalanceo diario al cierre; la banda de 5% deja derivar el notional hasta
  ~5% entre rebalanceos. Variantes (banda 0%, cap asimétrico solo-trim, timing
  por funding) son fichas nuevas, no se prueban aquí.
- Marcas diarias al cierre (salvo la sensibilidad intrabar); sin liquidaciones
  intrabar en el modelo primario.
- Cuenta de margen cruzado con spot como colateral; en un exchange real puede
  requerir Portfolio Margin. Sin transferencias de margen ni interés del colateral.
- Funding usa cierre previo (aproximación); sin basis de futuros trimestrales.
- Sin deslizamiento por impacto ni límites de tamaño; 4 símbolos únicos.
- No se optimizan allocation, banda, márgenes ni fees después de ver el resultado.
