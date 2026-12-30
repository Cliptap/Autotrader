# Menos turnover en TSMOM combinado — P10.9 — 2026-12-30

Ficha pre-registrada: [`tsmom-combined-turnover-2026-12-30.md`](../hypotheses/tsmom-combined-turnover-2026-12-30.md)
Trials: `t-72092593` (`threshold_5`, **candidate**), `t-327ed06f` (`monthly_2`, reject), `t-aca50653` (`monthly_5`, reject) — familia `tsmom_crypto_1d`
Baseline: `t-3eac3b52`

## Configuración

| Elemento | Valor |
| --- | --- |
| Estrategia base | TSMOM combinado: Donchian 20/40/80, overlay vol target 10%, max_weight 0.5, max_total 1.0, funding >0.0003 → ×0.5 |
| Universo / rango | BTCUSDT, ETHUSDT, SOLUSDT, BNBUSDT spot 1d; 2020-09-22 → 2026-12-20 |
| Costos | fee 0.10% + slippage 0.05% por lado; next-open |
| Baseline | decisiones diarias, umbral 2%: ret +40.50%, Sharpe 1.24, DD 3.82%, 825 trades, fees $1,008.79 |
| Variantes | `threshold_5` (diario, umbral 5%), `monthly_2` (decisión mensual, umbral 2%), `monthly_5` (mensual, umbral 5%) |
| Corrección DSR | N = 30 previos + 3 configuraciones = 33 para todas |

## Resultados

| Variante | Retorno | Sharpe | Max DD | Trades | Fees | DSR (N=33) | Veredicto |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Baseline diario 2% | +40.50% | 1.24 | 3.82% | 825 | $1,008.79 | — | referencia |
| `threshold_5` `t-72092593` | **+42.05%** | **1.28** | **3.41%** | **592** | **$912.70** | **0.953** | **candidate** |
| `monthly_2` `t-327ed06f` | +37.43% | 0.93 | 9.16% | 15 | $24.41 | 0.764 | reject |
| `monthly_5` `t-aca50653` | +30.03% | 0.79 | 9.32% | 13 | $22.09 | 0.638 | reject |

## Veredicto

- **`threshold_5`: CANDIDATO (`candidate`)**: cumple todos los gates
  pre-registrados (ret > 0, Sharpe ≥ 0.5, DD < 15%, DSR ≥ 0.95, domina al
  baseline en retorno/Sharpe/DD y baja trades y fees).
- **`monthly_2` y `monthly_5`: RECHAZADOS**: ahorran casi todo el costo
  (fees $22–24) pero el Sharpe cae a 0.93/0.79 y el DD sube a 9.16/9.32%; no
  dominan al baseline.

## Hallazgos

1. **La banda de 5% diaria captura casi todo el beneficio sin perder señal**:
   reduce trades 825 → 592 (−28%), fees $1,009 → $913 (−9.5%), sube retorno
   +1.55 pp y baja DD 3.82% → 3.41%; Sharpe 1.24 → 1.28. Evita rebalanceos
   chicos que pagaban fee y slippage sin cambiar la exposición de forma
   material.
2. **Rebalancear solo a fin de mes es demasiado lento**: los fees caen 97%
   pero el TSMOM pierde capacidad de cortar tendencias y reaccionar al overlay;
   el DD casi se triplica. En cripto 24/7 el mes es un horizonte largo.
3. **DSR justo arriba del gate**: 0.953 con N=33 (corrección conservadora que
   cuenta las tres variantes). Mejora modesta y consistente, pero no es un edge
   nuevo: es una optimización de ejecución de la misma señal.
4. **No se toca el piloto P10.6 ni live**: el micro usa tope $10, mínimo $5 y
   su propio simulador; aplicar umbral 5% ahí requiere ficha nueva. Tampoco se
   re-tunean 3%, 7%, semanal ni trimestral. Antes de promover `threshold_5` a
   paper conviene una ficha de robustez (costos ×2/×3, subperíodos) y/o forward
   paper; el candidato queda registrado, no ejecutado.

## Límites

- Decisiones mensuales solo pueden ejecutarse a la apertura del siguiente bar;
  no modelan intradía ni stops.
- El filtro de funding se evalúa en la fecha de decisión (diaria o mensual) y
  el funding se sigue cargando diariamente sobre posiciones abiertas.
- Datos de funding hasta 2026-11-30.
- Sin costos de impacto ni cambios de liquidez; llenado al open±slippage.
