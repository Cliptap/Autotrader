# Cartera equal-weight de tres sleeves supervivientes — P10.22 — 2026-12-30

Ficha pre-registrada: [`portfolio-sleeves-2026-12-30.md`](../hypotheses/portfolio-sleeves-2026-12-30.md)
Trial: `t-14b3d131` (`candidate`, familia nueva `portfolio_sleeves_1d`)

## Configuración

| Elemento | Valor |
| --- | --- |
| Sleeves | TSMOM combinado (`t-3eac3b52`), carry 11 (`t-72368609`), macro P10.15 (`t-a5029a4a`) |
| Ventana común | 2020-09-23 → 2026-11-30 (2255 días) |
| Pesos | **1/3 cada sleeve**, rebalanceo mensual a partes iguales (74 rebalanceos) |
| Costos | costos internos de cada sleeve incluidos; sin costo entre sleeves; diagnóstico con 5 bps por turnover de cartera |
| Validación | cada sleeve reprodujo su trial base antes de truncar a la ventana común |

## Resultados

| Cartera / sleeve | Retorno | Sharpe | Max DD | Vol anual |
| --- | ---: | ---: | ---: | ---: |
| TSMOM combinado | +40.81% | 1.26 | 3.82% | 4.48% |
| Carry 11 | +40.96% | 3.35 | 6.41% | 1.66% |
| Macro P10.15 | +55.78% | 1.22 | 6.84% | 6.04% |
| **Portafolio equal-weight** | **+46.28%** | **2.14** | **3.09%** | **2.90%** |
| Portafolio con 5 bps de rebalanceo | +46.26% | 2.14 | 3.09% | — |

Correlaciones diarias: TSMOM–carry **0.044**, TSMOM–macro **0.272**,
carry–macro **0.009**. DSR **1.000** (N=1).

## Veredicto: **CANDIDATO (`candidate`) para paper de cartera**

Cumple los gates pre-registrados: retorno > 0, Sharpe 2.14 ≥ 1.0, DD 3.09%
< 15%, DSR 1.000 ≥ 0.95. El portafolio mejora el Sharpe de TSMOM y macro y baja
el DD de los tres sleeves, con correlaciones muy bajas; el carry solo tiene
Sharpe 3.35 pero DD 6.41%. No es una señal nueva: es una cartera de estrategias
ya validadas.

## Hallazgos

1. **La diversificación entre fuentes de retorno funcionó**: tendencia spot,
   funding carry delta-neutral y régimen macro tienen correlaciones bajas
   (0.01–0.27). El portafolio logra Sharpe 2.14 con DD 3.09%, mejor que TSMOM y
   macro en ambas métricas y la mitad del DD de carry.
2. **El costo de rebalanceo entre sleeves es despreciable**: con 5 bps el
   retorno apenas cae 2 bps (Sharpe y DD iguales), porque el rebalanceo es
   mensual y los pesos derivan poco.
3. **Es para paper de cartera / capital futuro, no para $100 micro**: carry 11
   necesita capital operativo mucho mayor y TSMOM/macro usan libros de $10k;
   no se mezcla con el piloto micro P10.6.

## Límites

- Asume asignación fraccional entre libros sin fricción ni impuestos; cada
  sleeve mantiene su propio modelo de margen/spot.
- Equal-weight fijo; no se optimizan pesos inverse-vol/risk parity en esta
  ficha (sería ficha nueva).
- In-sample 2020–2026; no es OOS ni forward.
