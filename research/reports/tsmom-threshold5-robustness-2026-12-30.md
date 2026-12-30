# Robustez de `threshold_5` en TSMOM combinado — P10.11 — 2026-12-30

Ficha pre-registrada: [`tsmom-threshold5-robustness-2026-12-30.md`](../hypotheses/tsmom-threshold5-robustness-2026-12-30.md)
Candidato diagnosticado: `t-72092593` (`threshold_5`)
Baseline: `t-3eac3b52` (umbral diario 2%)

## Configuración

| Elemento | Valor |
| --- | --- |
| Estrategia | TSMOM combinado 4 símbolos spot 1d (Donchian 20/40/80, overlay vol 10%, funding >0.0003 → ×0.5) |
| Rango | 2020-09-22 → 2026-12-20 |
| Baseline / candidato | umbral diario 2% (`t-3eac3b52`) / umbral diario 5% (`t-72092593`) |
| Validación | Métricas base reproducidas exactamente para ambos (tolerancia 1e-9) |
| Estrés de costos | fee y slippage ×2 (0.20%/0.10%) y ×3 (0.30%/0.15%) |
| Subperíodos | A: 2020-09-22→2022-09-21; B: 2022-09-22→2024-09-21; C: 2024-09-22→2026-12-20 |

## Resultados

### Costos base y estrés

| Prueba | Baseline ret | Base Sharpe | Base DD | **Candidato ret** | **Cand. Sharpe** | **Cand. DD** | Gate |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Base (×1) | +40.50% | 1.24 | 3.82% | **+42.05%** | **1.28** | **3.41%** | — |
| Costos ×2 | +24.85% | 0.82 | 4.94% | **+27.78%** | **0.91** | **4.71%** | **pasa** |
| Costos ×3 | +10.94% | 0.40 | 8.86% | **+14.94%** | **0.53** | **8.81%** | **pasa** |

El candidato mejora al baseline en retorno, Sharpe y DD en ambos niveles de
estrés de costos; además conserva 592 trades y fees menores. La reducción de
turnover sí compra margen de seguridad frente a costos.

### Subperíodos (tramos de la curva completa, regla congelada)

| Bloque | Baseline ret / Sharpe / DD | Candidato ret / Sharpe / DD | ¿Sharpe ≥ baseline? |
| --- | --- | --- | --- |
| A 2020-09→2022-09 | +11.74% / 1.37 / 3.59% | +10.80% / 1.34 / **2.45%** | ❌ (1.34 < 1.37) |
| B 2022-09→2024-09 | +23.47% / 1.98 / 3.82% | **+27.07% / 2.18 / 3.41%** | ✅ |
| C 2024-09→2026-12 | **+1.84% / 0.23 / 3.34%** | +0.89% / 0.12 / 3.39% | ❌ (0.12 < 0.23) |

Los tres bloques tienen retorno positivo y DD < 15% para el candidato, pero
solo **1 de 3** mejora el Sharpe del baseline (el gate pedía ≥ 2 de 3).

## Veredicto: **NO APTO PARA PAPER (`no_apto_para_paper`)**

El gate pre-registrado falla en subperíodos: `threshold_5` no es mejor que el
baseline en Sharpe en 2 de los 3 bloques (A y C), aunque en A baja bastante el
DD (3.59% → 2.45%) y en B mejora todo. No se promueve `threshold_5` a paper ni
se toca el baseline `t-3eac3b52` que ya corre; no se ajustan umbrales ni se
prueban 3%/7% para "arreglar" el resultado (sería ficha nueva).

## Hallazgos

1. **Costos: hipótesis confirmada**. La banda de 5% mejora la resistencia a
   costos: a ×3 el Sharpe pasa de 0.40 a 0.53 y el retorno de +10.94% a +14.94%.
   La ganancia viene de evitar rebalanceos chicos, no de una señal nueva.
2. **Subperíodos: hipótesis no confirmada**. En el régimen 2024-09→2026-12 el
   baseline ya es débil (Sharpe 0.23) y el candidato queda peor (0.12); en A
   también cede algo de Sharpe aunque recorta DD. La mejora global está
   concentrada en el bloque B (2022-09→2024-09).
3. **Riesgo de overfit de la banda**: el resultado agregado (+42.05% vs +40.50%)
   no es lo bastante estable entre regímenes para justificar el cambio; el gate
   pre-registrado lo detecta. Se mantiene el baseline de 2% para paper/live.
4. **Sin cambios operativos**: `t-72092593` sigue registrado como candidato de
   research, pero no se despliega; P10.6 micro y el paper de $10k quedan
   iguales.

## Límites

- Los bloques son tramos de la curva del backtest completo, no un forward OOS
  independiente; los parámetros se fijaron mirando 2020-2026.
- El estrés de costos es lineal (fee/slippage ×2/×3); no modela impacto ni
  liquidez.
- Datos de funding hasta 2026-11-30; el filtro de funding no aplica después.
- No se recalcula DSR (mismo trial `t-72092593`; no es búsqueda nueva).
