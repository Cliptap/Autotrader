# Robustez — Macro risk-on + vol de cartera — P10.16 — 2026-12-30

Ficha pre-registrada: [`macro-regime-portfolio-robustness-2026-12-30.md`](../hypotheses/macro-regime-portfolio-robustness-2026-12-30.md)
Candidato diagnosticado: `t-a5029a4a` (P10.15)

## Configuración

| Elemento | Valor |
| --- | --- |
| Estrategia | SPY>SMA200 y UUP<SMA200 → basket 4 cryptos con vol target de cartera 10%, covarianza 30d, max 0.5/activo, total ≤1.0 |
| Rango | 2020-09-22 → 2026-12-20; fee 0.10% + slippage 0.05%; umbral 2%; next-open |
| Validación | Métricas base reproducidas exactamente contra `t-a5029a4a` (tolerancia 1e-9) |
| Estrés de costos | fee y slippage ×2/×3 |
| Subperíodos | A 2020-09-22→2022-09-21; B 2022-09-22→2024-09-21; C 2024-09-22→2026-12-20 |

## Resultados

### Costos

| Prueba | Retorno | Sharpe | Max DD | Fees | Gate |
| --- | ---: | ---: | ---: | ---: | --- |
| Base (×1) | +55.92% | 1.21 | 6.84% | $149.71 | — |
| Costos ×2 | +55.27% | 1.21 | 6.84% | $300.90 | **pasa** |
| Costos ×3 | +52.83% | 1.16 | 6.84% | $447.63 | **pasa** |

### Subperíodos

| Bloque | Retorno | Sharpe | Max DD | Trades | Sharpe ≥ 0.5 |
| --- | ---: | ---: | ---: | ---: | --- |
| A 2020-09→2022-09 | +38.73% | **2.14** | 6.84% | 40 | ✅ |
| B 2022-09→2024-09 | +4.37% | 0.47 | 4.79% | 147 | ❌ (cerca) |
| C 2024-09→2026-12 | +7.68% | **0.68** | 4.58% | 44 | ✅ |

Los 3 bloques tienen retorno positivo y DD < 15%; 2 de 3 tienen Sharpe ≥ 0.5
(el bloque B queda en 0.47, apenas debajo).

## Veredicto: **APTO PARA PAPER (`apto_para_paper`)**

Cumple todos los gates pre-registrados: costos ×2 y ×3 con retorno positivo,
Sharpe 1.21/1.16 y DD 6.84%; los tres bloques positivos y DD < 15%; Sharpe ≥ 0.5
en 2 de 3 bloques. Habilita diseñar un **forward paper** de P10.15; no habilita
live directo.

## Hallazgos

1. **Resiste costos**: el turnover es bajo (231 trades) y las fees representan
   poco; a ×3 el Sharpe baja solo de 1.21 a 1.16 y el retorno +55.92% → +52.83%.
   La fragilidad a costos del TSMOM combinado no aparece acá.
2. **La ganancia está concentrada en el bloque A** (2020-2022: +38.73%, Sharpe
   2.14); B y C aportan poco (+4.37% y +7.68%) aunque con DD bajo. El Sharpe
   global 1.21 depende de la buena etapa inicial; el forward paper es necesario
   para ver si el régimen actual se parece a A o a B/C.
3. **Sigue siendo follow-up post-hoc de P10.14**: la robustez mitiga pero no
   elimina el sesgo de selección; un paper forward es el siguiente paso antes
   de cualquier consideración de capital real.
4. **No se re-tunea**: no se prueban ventanas macro, ETFs, targets de vol ni
   bloque B se toca para "mejorarlo". No se registra trial nuevo (diagnóstico).

## Límites

- Bloques son tramos de la curva completa, no OOS independiente.
- Estrés de costos lineal; sin impacto ni liquidez.
- Sesgo de selección por nacer de P10.14; documentado.
