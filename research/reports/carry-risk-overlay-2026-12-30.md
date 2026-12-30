# Overlay de riesgo a nivel cartera sobre carry 11 — P10.10 — 2026-12-30

Ficha pre-registrada: [`carry-risk-overlay-2026-12-30.md`](../hypotheses/carry-risk-overlay-2026-12-30.md)
Trials: `t-d42ef50c` (`dd_4_2`, candidate), `t-4471a743` (`vol_3_25`, candidate) — familia `funding_carry_crypto_1d`
Baseline: `t-72368609` (carry rebalanceado 11 perpetuos, gross 80%)

## Configuración

| Elemento | Valor |
| --- | --- |
| Universo / rango | 11 perpetuos de P8.7; 2020-09-22 → 2026-11-30 (2256 días) |
| Base | Spot long + perp short, gross 80% (80%/11 por símbolo), rebalanceo diario al cierre, banda 5%, fees/slippage y margen de P8.7 |
| Validación | El baseline recalculado coincide exactamente con `t-72368609` (ret +40.67%, Sharpe 3.32, DD 6.41%, 0 margin calls) |
| Variante 1 `dd_4_2` | Drawdown de equity desde el máximo ≥ 4% → gross objetivo 80% → 40% (factor 0.5); vuelve a 80% cuando DD ≤ 2% |
| Variante 2 `vol_3_25` | Volatilidad realizada anualizada de 20 días ≥ 3.0% → gross 40%; vuelve a 80% cuando vol ≤ 2.5% |
| DSR | Diagnóstico (no gate, coherente con P8.7): N=7, var familia carry; baseline 0.924 |

## Resultados

| Variante | Retorno | CAGR | Sharpe | Max DD | Calmar | Vol anual | Funding+ | Switches / días off | Fees rebal. | Margin calls | DSR diag. |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Baseline `t-72368609` | **+40.67%** | 5.68% | **3.32** | 6.41% | 0.886 | 1.67% | 73.0% | 0 / 0 | $740.29 | 0 | 0.924 |
| `dd_4_2` `t-d42ef50c` | +36.70% | 5.19% | 3.06 | **5.55%** | **0.935** | 1.66% | 73.0% | 2 / 570 | $684.12 | 0 | 0.854 |
| `vol_3_25` `t-4471a743` | +36.60% | 5.18% | 3.11 | **5.97%** | 0.867 | 1.62% | 73.0% | 10 / 73 | $767.78 | 0 | 0.854 |

## Veredicto

Ambas variantes cumplen el gate pre-registrado (mejoran el DD del baseline
6.41% → 5.55%/5.97%, sin liquidación ni margin calls, funding positivo 73%):
quedan **candidatas** por la regla escrita. Pero la mejora es **marginal y no
dominan**: sacrifican ~4 pp de retorno acumulado y ~0.2–0.26 de Sharpe; la cola
empeora (skew −14.4 → −15.9/−17.3; kurtosis 522 → 591/636). `dd_4_2` mejora
Calmar (0.886 → 0.935); `vol_3_25` no. No se recomienda reemplazar el carry 11
actual por el overlay sin una decisión explícita de priorizar DD sobre Sharpe;
no se toca el forward `carry-11` en curso.

## Hallazgos

1. **El dé-risking por drawdown corta el DD pero cuesta retorno**: `dd_4_2`
   estuvo risk-off 570 días (~25% del período) en solo 2 switches. Reduce el DD
   máximo 0.86 pp y también los fees ($740 → $684), pero cobra menos funding
   ($5,260 → $4,776) y pierde 3.97 pp de retorno acumulado.
2. **El dé-risking por volatilidad reacciona más rápido pero whipsawea**:
   `vol_3_25` hizo 10 switches y 73 días risk-off; baja el DD 0.44 pp pero sube
   fees ($740 → $768), recorta funding ($5,260 → $4,872) y no mejora Calmar.
3. **La cola no mejora**: el overlay suaviza el drawdown de equity pero no la
   cola diaria de funding/basis (skew y kurtosis empeoran). El riesgo de gap de
   un día no se resuelve con una regla que decide al cierre.
4. **DSR diagnóstico bajo** (0.854 vs 0.95) por la varianza de la familia carry
   y por el Sharpe menor; consistente con la decisión de no promover el overlay
   como reemplazo. El baseline `t-72368609` sigue siendo el candidato vigente.
5. **No re-tunear**: no se prueban umbrales 3%/5%, factores 0.25/0.75, ventanas
   10/30 días ni combinaciones. Cualquier otra variante es ficha nueva.

## Límites

- Modelo diario a cierre, ejecución idealizada al cierre; sin gaps intrabarra
  ni impacto de liquidación en estrés.
- La volatilidad realizada de 20 días tarda en reaccionar a shocks súbitos.
- Margen cruzado, sin Portfolio Margin ni interés del colateral; funding sobre
  cierre perp previo.
- El overlay solo se aplica con rebalanceo activo; el carry 11 base ya rebalancea
  diario.
