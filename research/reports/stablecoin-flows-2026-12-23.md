# Flujos de stablecoins como señal risk-on en BTC/ETH (P10.1) — 2026-12-23

Ficha pre-registrada: [`stablecoin-flows-2026-12-23.md`](../hypotheses/stablecoin-flows-2026-12-23.md)
Trial: `t-a67ad684` (`reject`)

## Configuración

| Parámetro | Valor |
| --- | --- |
| Señal | `g30(D) = S_D / S_{D-30} - 1` (supply total de stablecoins, DefiLlama) |
| Régimen | `g30 > 0` → long BTC/ETH con vol targeting; `g30 <= 0` → cash |
| Universo | BTCUSDT, ETHUSDT spot (Binance) |
| Peso | `min(10% anual / vol_30d, 50%)` por activo; ≤100% total; long-only |
| Rebalanceo | diario, banda 2% |
| Costos | fee 0.10% + slippage 0.05% por lado |
| Rango | 2020-01-01 → 2026-12-20 (2546 barras; 30 días de warmup) |
| Datos | `data/history/onchain/stablecoin_supply.csv` (3312 filas, 2017-11-29→2026-12-23) |
| Benchmark | buy-and-hold BTCUSDT |

## Resultados

| Métrica | Neto | Gross (sin costos) | Benchmark BTCUSDT |
| --- | --- | --- | --- |
| Retorno total | **+165.54%** | +181.98% | +544.01% |
| CAGR | +15.03% | +16.03% | — |
| Volatilidad anual | 17.33% | 17.33% | — |
| Sharpe anual | **0.90** | 0.95 | 0.75 |
| Max drawdown | **22.50%** | 21.14% | 76.63% |
| Trades | 449 | 449 | — |
| DSR (n=52) | 0.000 | — | — |

## Veredicto: **RECHAZADO (`reject`)**

Cumple retorno > 0, Sharpe ≥ 0.5 y **Sharpe neto > benchmark** (0.90 > 0.75),
pero falla dos gates pre-registrados:

- **Max drawdown 22.50% ≥ 15%** (incluso gross 21.14%).
- **DSR 8.8e-6 < 0.95**.

## Hallazgos

1. **La señal tiene contenido**: Sharpe 0.90 vs 0.75 del BTC y recorta el DD de
   76.6% a 22.5% (gross 21.1%). Con 449 trades en 6.97 años, los costos solo
   cuestan ~0.05 de Sharpe: el problema no es el churn. El retorno total queda
   debajo del buy-and-hold porque la exposición es mucho menor (vol 17.3% vs
   ~60-70% de BTC), no porque la señal pierda.
2. **Por qué falla DD**: el objetivo de vol 10% es **por activo** y con tope 50%
   por activo; con BTC y ETH correlacionados la cartera realizada quedó en 17.3%
   de vol. Un vol target de **cartera** 10% (ficha nueva) habría escalado el DD
   a ~13-14%, pero no cambia el Sharpe ni el DSR. No se re-tuneó nada.
3. **Observación metodológica sobre el DSR**: con el registro global (n=52
   trials, varianza inflada por los trials de carry con Sharpe diario alto), el
   umbral SR0 es 0.133 por día (~2.5 anualizado). El PSR de un solo trial es
   0.990 (probabilidad alta de Sharpe > 0), pero el DSR deflactado da 8.8e-6.
   Bajo el criterio actual, cualquier señal nueva con Sharpe ~0.9 anual queda
   prácticamente inhabilitada. Hay que decidir si la deflación debe ser por
   **familia de estrategia** en lugar de todo el registro global, pero esa
   decisión es de gobernanza de research y **no** se usó para promover esta
   ficha (el gate pre-registrado falló).

## Próximos pasos

- No promover y no re-tunear esta ficha (ventana, vol target, universo, short).
- Revisar la política del DSR por familia antes de seguir sumando trials, porque
  hoy el registro global bloquea cualquier señal nueva razonable.
- El frente de flujos on-chain queda como evidencia exploratoria: la línea es
  prometedora en perfil riesgo-retorno frente a BTC, pero requiere una ficha
  nueva (p. ej. vol target de cartera) y un DSR que mida la familia correcta.

## Límites

- Supply agregado de stablecoins incluye todos los pegs/cadenas; puede crecer por
  liquidez offshore o yield, no solo compras de BTC/ETH.
- DefiLlama puede revisar datos; CSV guardado como snapshot reproducible.
- Snapshots 00:00 UTC; sin intradía; disponible en la apertura del día D y usado
  para decidir al cierre de D (ejecución a la apertura de D+1).
- BTC/ETH correlacionados; sin costos de funding (spot long-only), sin impacto.
- El trial suma al registro (n=52) y el DSR lo descuenta.
