# CSMOM long/short mensual sobre sectores SPDR (P9.3-e) — 2026-12-23

Ficha pre-registrada: [`csmom-sectors-monthly-2026-12-23.md`](../hypotheses/csmom-sectors-monthly-2026-12-23.md)
Trial: `t-bc7a4518` (`reject`)

## Configuración

| Parámetro | Valor |
| --- | --- |
| Universo | 9 ETFs sectoriales SPDR: XLK, XLF, XLE, XLV, XLI, XLY, XLP, XLU, XLB |
| Datos | Yahoo Finance diario ajustado, 2008-01-02 → 2026-12-21 (4773 barras) |
| Estrategia | CSMOM long/short dollar-neutral, lookbacks 63/126/252 (sin skip month) |
| Selección | long top 3 / short bottom 3; +50% bruto long y −50% bruto short, partes iguales |
| Vol targeting | 10% anual de portafolio, covarianza 30d de los 6 seleccionados |
| Rebalanceo | mensual, banda muerta 2% |
| Costos | fee 0.10% + slippage 0.05% por lado |
| Benchmark | buy-and-hold SPY |

## Resultados

| Métrica | Neto | Gross (sin costos) | Benchmark SPY |
| --- | --- | --- | --- |
| Retorno total | **−27.72%** | −14.88% | +647.66% |
| CAGR | −2.45% | −1.22% | — |
| Volatilidad anual | 7.53% | 7.52% | — |
| Sharpe anual | **−0.29** | −0.13 | 0.77 |
| Max drawdown | **32.20%** | 20.92% | 51.48% |
| Trades | 802 | 799 | — |
| DSR | 0.000 | — | — |

## Veredicto: **RECHAZADO (`reject`)** → **se cierra P9.3 sin promoción**

Después de 5 fichas de la línea P9.3 no hay ninguna señal validada para
acciones/ETF. El veredicto se cumple tal como se pre-registró: no más fichas de
momentum en ETFs/acciones.

## Hallazgos

1. **El momentum cross-sectional long/short en 9 sectores SPDR no generó edge**
   en 2008-2026: gross Sharpe −0.13 (negativo incluso sin costos), neto −0.29,
   DD 32.2%. Los costos mensuales (802 trades) agregan ~0.16 de Sharpe negativo.
2. **La rotación sectorial relativa no funcionó** en este período/universo: el
   ranking top/bottom 3 por retorno 3/6/12m no predijo el retorno siguiente. El
   rango incluye GFC + el bull de equities post-2009, donde el momentum
   cross-sectional de sectores sufrió giros bruscos.
3. **Resumen de la línea P9.3 (5 fichas, 0 promociones)**:

| Ficha | Señal | Neto | Sharpe neto/gross | DD | Trades | Veredicto |
| --- | --- | --- | --- | --- | --- | --- |
| `t-9fb4746a` | TSMOM Donchian 20/40/80 long-only diario | −88.41% | −2.41 / 0.22 | 88.41% | 5658 | reject |
| `t-a69d8cac` | TSMOM Donchian 63/126/252 L/S diario | −86.05% | −1.79 / 0.20 | 86.57% | 5007 | reject |
| `t-e430083d` | MOP signo 63/126/252 mensual, 8 ETFs | +70.64% | 0.37 / 0.46 | 28.57% | 1097 | reject |
| `t-cfb67e32` | MOP mensual, 20 ETFs multi-activo | +45.87% | 0.38 / 0.51 | 18.03% | 1882 | reject |
| `t-bc7a4518` | CSMOM L/S mensual, 9 sectores | −27.72% | −0.29 / −0.13 | 32.20% | 802 | reject |

4. **Qué funcionó y qué no**: el rebalanceo mensual resolvió el churn (costos ya
   menores) y la diversificación multi-activo bajó la vol/DD, pero ningún
   diseño de momentum alcanzó Sharpe ≥ 0.5 neto. El benchmark SPY (Sharpe 0.77
   en el período) sigue siendo difícil de batir con estas reglas.

## Próximos pasos

- **P9.3 cerrado sin promoción.** Las líneas activas son las que ya corren:
  P4.3/P2.4 (TSMOM crypto paper) y P8.5 (carry paper), con calendario de cierre
  ~2027-01-18/19; P6.2 (~2027-01-04). P7.1 sigue bloqueado.
- No re-tunear la familia de momentum ETF/acciones.
- Si en el futuro se retoma acciones, ideas no probadas requieren ficha nueva:
  factores (value/quality/low-vol), reversión con datos intradía o combinación
  con el overlay de volatilidad que ya pasó en crypto (no testear ahora).

## Límites

- Short sin borrow/margen; Yahoo diario ajustado; sin intradía, sin impacto.
- Sin skip month en el momentum; una variante 12-2 sería ficha nueva si se
  decidiera seguir, pero la línea queda cerrada.
