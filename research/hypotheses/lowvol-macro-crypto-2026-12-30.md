# Ficha de hipótesis — Low-vol crypto filtrado por régimen macro (P10.19, 2026-12-30)

Escrita antes de correr. Follow-up de P10.18 (`t-c60e0a24`: low-vol crypto
+146.24%, Sharpe 0.98, DD 22.16%, rechazado solo por DD > 15%) y del filtro
macro de P10.14/P10.15 (`SPY>SMA200` y `UUP<SMA200`). **Una sola variante**;
se declara el riesgo de combinar dos resultados vistos (post-hoc).

## Idea y racional

El factor low-vol crypto mejoró el Sharpe vs BTC pero sufrió DD 22.16% en
caídas sistémicas. El filtro macro risk-on ya mostró bajar fuertemente el DD en
crypto (P10.14: 17.08% → P10.15: 6.84%). Hipótesis: aplicar el mismo filtro
macro al basket low-vol mensual reduce el DD por debajo de 15% manteniendo un
Sharpe ≥ 0.5, porque evita las peores fases de risk-off global sin cambiar la
selección low-vol.

## Datos y base

- Crypto: 12 pares spot de P10.18; 2020-09-22 → 2026-12-20.
- Macro: SPY/UUP 1d local, SMA200 (historia restaurada desde 2008); último
  cierre con fecha ≤ D, sin lookahead.
- Base P10.18: 2020-09-22→2026-12-20, low-vol mensual, vol target cartera 10%;
  +146.24%, Sharpe 0.98, DD 22.16%, 292 trades, fees $323.47.
- Benchmark: BTC buy-and-hold mismos costos/rango.

## Regla fija

| Elemento | Valor |
| --- | --- |
| Filtro macro | SPY cierre > SMA200(SPY) **y** UUP cierre < SMA200(UUP); si no, cash |
| Selección | igual a P10.18: 4 activos de menor vol realizada 30d, inverso a vol |
| Riesgo | covarianza 30d, vol target cartera 10%, max 0.5/activo, total ≤1.0 |
| Rebalanceo | mensual (último bar UTC del mes); si risk-off, cartera vacía |
| Costos | fee 0.10% + slippage 0.05% por lado; umbral 2%; long-only spot |
| Familia | `lowvol_crypto_1d` (misma familia; N=2 contando P10.18) |
| Trial | 1 solo trial nuevo |

## Veredicto (antes de correr)

Candidata a paper solo si cumple **todo**:

- Retorno neto total > 0.
- Sharpe anual neto ≥ 0.5.
- Max drawdown < 15%.
- DSR ≥ 0.95 (N=2, familia `lowvol_crypto_1d`).
- Trades < 2000.

Se reporta exceso vs BTC y vs P10.18 como diagnóstico. Si falla cualquiera →
`reject`: no se prueban ventanas macro, ventanas de vol, top_k, filtros de
tendencia, umbrales ni overlays de drawdown adicionales en esta corrida.

## Límites

- Follow-up post-hoc que combina P10.18 (near miss) con P10.14/P10.15 (macro);
  el pre-registro de una sola variante mitiga pero no elimina el sesgo.
- El filtro macro reacciona tarde y usa ETFs de EE.UU. como proxy global.
- Long-only spot; lista fija de 12 pares; sin funding como costo ni impacto.
- In-sample 2020–2026; no es OOS ni forward.
