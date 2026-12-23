# Robustez offline de candidatos — 2026-12-23

Diagnóstico de robustez (no es nueva búsqueda de parámetros; las reglas
pre-registradas quedan fijas). Los bloques cronológicos usan warmup causal
con la regla congelada; no son OOS puro porque los parámetros se fijaron
mirando 2020-2026, pero muestran estabilidad entre regímenes. Todos los
datos son históricos locales; sin red.

## TSMOM combinado (overlay de cartera + filtro de funding) — 4 símbolos 1d

Rango 2020-09-22 → 2026-12-20; configuración pre-registrada.

| Prueba | Retorno total | Sharpe | Max DD | Vol anual |
| --- | ---: | ---: | ---: | ---: |
| Base (fee 0.10% + slip 0.05%) | +40.50% | 1.24 | +3.82% | +4.46% |
| Costos x2 (fee 0.2% + slip 0.10%) | +24.85% | 0.82 | +4.94% | +4.44% |
| Costos x3 (fee 0.3% + slip 0.15%) | +10.94% | 0.40 | +8.86% | +4.42% |

Trades totales: 825. Bloques por año (misma regla, warmup causal):

| Año | Retorno | Sharpe | Max DD | Trades |
| --- | ---: | ---: | ---: | ---: |
| 2020 | +1.77% | 2.37 | +0.54% | 19 |
| 2021 | +12.70% | 2.28 | +2.84% | 199 |
| 2022 | -2.18% | -0.64 | +2.81% | 79 |
| 2023 | +14.74% | 2.26 | +3.82% | 132 |
| 2024 | +8.22% | 1.81 | +2.39% | 191 |
| 2025 | +2.65% | 0.68 | +2.45% | 106 |
| 2026 | -1.75% | -0.56 | +3.34% | 99 |

## Carry rebalanceado 11 perpetuos (gross 80%/11 por símbolo)

Rango 2020-09-22 → 2026-11-30; configuración P8.7 (rebalanceo diario, banda 5%).

| Prueba | Retorno total | Sharpe | Max DD | Vol anual | Margin calls | Margen mín |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Base | +40.67% | 3.32 | +6.41% | +1.67% | 0 | 1.207 |
| Costos x2 | +30.39% | 2.57 | +7.53% | +1.68% | 0 | 1.207 |
| Costos x3 | +20.86% | 1.82 | +8.96% | +1.70% | 0 | 1.207 |
| Funding pos_x0.5 | +3.31% | 0.38 | +8.83% | +1.41% | 0 | 1.207 |
| Funding pos_x0.25 | -11.47% | -1.47 | +13.68% | +1.33% | 0 | 1.206 |

Bloques cronológicos (cada uno arranca plano con la misma regla):

| Bloque | Retorno | Sharpe | Max DD | Vol anual | Funding USD | Margin calls |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 2020-09-22 → 2022-09-21 | +31.30% | 7.25 | +2.10% | +1.89% | $3,663 | 0 |
| 2022-09-22 → 2024-09-21 | +3.12% | 0.73 | +4.75% | +2.14% | $609 | 0 |
| 2024-09-22 → 2026-11-30 | +3.29% | 3.39 | +1.21% | +0.44% | $585 | 0 |

Sensibilidad a la fecha de inicio (mismo fin 2026-11-30):

| Inicio | Retorno | Sharpe | Max DD | Vol anual | Margin calls |
| --- | ---: | ---: | ---: | ---: | ---: |
| 2020-10-15 | +41.00% | 3.37 | +6.41% | +1.67% | 0 |
| 2020-11-15 | +39.82% | 3.31 | +6.41% | +1.68% | 0 |
| 2021-01-01 | +37.22% | 3.25 | +6.41% | +1.65% | 0 |
| 2021-03-01 | +23.60% | 2.48 | +6.41% | +1.49% | 0 |

## Lectura

- Las pruebas son diagnósticas: no cambian fichas ni veredictos; sirven
  para dimensionar el riesgo del primer capital real.
- TSMOM combinado: chequear consistencia de Sharpe entre años y cuánto
  cae con costos x2/x3 (estrategia de baja frecuencia; el retorno es menor
  que BTC pero con DD mucho más bajo).
- Carry 11: chequear que Sharpe siga positivo con costos x2/x3 y con
  funding positivo recortado 50-75%, que no haya margin calls y que la
  sensibilidad a la fecha de inicio no sea un artefacto de un solo período.
