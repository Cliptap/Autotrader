# Ficha de hipótesis — Low-vol crypto con overlay de drawdown diario (P10.20, 2026-12-30)

Escrita antes de correr. Follow-up de P10.18 (`t-c60e0a24`: +146.24%, Sharpe
0.98, DD 22.16%, rechazado solo por DD) y P10.19 (filtro macro mensual:
DD 16.66%, también cerca). **Una sola variante** de overlay; no se cambia la
señal low-vol.

## Idea y racional

P10.18 falló solo por drawdown (22.16% > 15%); el filtro macro mensual P10.19
lo bajó a 16.66% pero no alcanzó. El problema restante es que la cartera
low-vol se rebalancea solo a fin de mes y no reacciona a una caída fuerte
intra-mes. Un **overlay de drawdown a nivel cartera, chequeado diariamente**,
puede recortar exposición cuando el equity cae 10% desde su pico y volver
cuando se recupera, sin tocar la selección low-vol.

## Datos y base

- Crypto: 12 pares spot de P10.18; 2020-09-22 → 2026-12-20.
- Estrategia base: `LowVol` de P10.18: 4 activos de menor vol realizada 30d,
  peso inverso a vol, covarianza 30d, vol target cartera 10%, max 0.5/activo,
  total ≤1.0, rebalanceo mensual, fee 0.10% + slippage 0.05%, umbral 2%.
- Benchmark: BTC buy-and-hold mismos costos/rango.
- Base P10.18: ret +146.24%, Sharpe 0.98, DD 22.16%, 292 trades, fees $323.47.
- Base P10.19: ret +80.60%, Sharpe 0.89, DD 16.66%, 94 trades.

## Regla fija

| Elemento | Valor |
| --- | --- |
| Señal / selección | idéntica a P10.18 (LowVol mensual) |
| Overlay | drawdown del equity de cartera desde el máximo histórico de cierres |
| Trigger | si `DD >= 10%`, pasar a **risk-off** y reducir el gross objetivo al **50%** (factor 0.5) |
| Recovery | si `DD <= 5%`, volver a **risk-on** (gross 100%) |
| Momento de decisión | al cierre diario; ejecución de la nueva exposición a la **apertura siguiente** |
| Rebalanceo mensual | igual a P10.18; si el overlay cambia de estado, se fuerza el rebalanceo al open siguiente (aunque el delta sea < umbral) |
| Costos | fee 0.10% + slippage 0.05% por lado; sin stops por activo; long-only spot |
| Familia | `lowvol_crypto_1d` (misma; N=3 contando P10.18/P10.19) |
| Trial | 1 solo trial nuevo |

## Veredicto (antes de correr)

Candidata a paper solo si cumple **todo**:

- Retorno neto total > 0.
- Sharpe anual neto ≥ 0.5.
- Max drawdown < **15%** (el gate que falló P10.18/P10.19).
- DSR ≥ 0.95 (N=3, familia `lowvol_crypto_1d`).
- Trades < 2000.

Si falla cualquiera → `reject`: no se prueban triggers 5/15%, recovery 2.5%,
factor 0.25/0.75, vol target, filtro macro combinado ni rebalanceo diario en
esta corrida; cualquier otra variante es ficha nueva. Se reporta comparación
con P10.18/P10.19 como diagnóstico.

## Límites

- Follow-up post-hoc de un near miss; el pre-registro de una sola variante
  reduce pero no elimina el sesgo de selección.
- El drawdown se chequea al cierre y se ejecuta al open siguiente; un gap
  intradía puede superar el trigger.
- El overlay puede whipsawear en recuperaciones parciales; no se optimiza.
- Long-only spot; 12 pares fijos; sin funding como costo ni impacto de mercado.
- In-sample 2020–2026; no es OOS ni forward.
