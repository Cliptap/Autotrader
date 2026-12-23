# Deflated Sharpe Ratio por familia de búsqueda

Política vigente desde **2026-12-23** (prospectiva). Reemplaza el cálculo global
anterior de `research_backtest.py`/`research_sweep.py`. El registro
`research/trials.jsonl` no se reescribe.

## Diagnóstico

El DSR requiere `N` (número de trials) y `V[SR]` (varianza de los Sharpe por
período de los trials). `research/trials.py::trial_stats()` usaba **todo el
registro global**:

- Mezclaba frecuencias (5m, 1h, 1d) y familias sin relación (TSMOM crypto,
  carry de funding, mean-reversion, momentum ETF/acciones, consenso social).
- El Sharpe por período no es comparable entre horizontes: un Sharpe diario de
  carry (~0.17) aplastaba a un Sharpe diario de momentum (~0.05) o a uno
  horario (~0.02).
- Con 53 trials el registro global quedó dominado por la varianza de la
  familia carry (`Sharpe/período` 0.139 y 0.207): `SR0 = 0.133/día`
  (~2.5 anualizado). Cualquier señal nueva razonable quedaba con DSR≈0.
  Ejemplo: P10.1 (`t-a67ad684`) tenía PSR de un solo trial **0.990** pero DSR
  global **8.8e-6**.
- Inconsistencia histórica: las fichas TSMOM de 2026-12-22 ya exigían
  "DSR de familia (varianza TSMOM 1d, N=12+variantes)" y los reportes
  publicaban `DSR familia` junto al `DSR global`, pero el CLI solo calculaba el
  global.
- `N` contaba registros sin `result.sharpe_per_period` (p. ej. Coliseum) aunque
  la varianza solo usaba los que sí lo tenían.

## Política

1. **Familia de búsqueda**: cada trial pertenece a una familia definida por
   tema de señal + clase de activo/universo + intervalo de barra + fuente de
   datos. Es la unidad de selección sobre la que se deflacta.
   Claves actuales (derivadas por `research.trials.infer_family`, o explícitas
   en la ficha con `--family`):

   | Familia | Trials típicos |
   | --- | --- |
   | `tsmom_crypto_1d` | TSMOM crypto 1d, F&G, overlay, funding, combined, sweeps |
   | `tsmom_crypto_1h` | TSMOM crypto 1h |
   | `tsmom_stocks_1d` | TSMOM long-only y long/short sobre ETFs |
   | `mop_stocks_1d` | MOP signo-de-retorno mensual sobre ETFs |
   | `csmom_crypto_1d` / `csmom_stocks_1d` | CSMOM entre cripto / sectores |
   | `meanrev_crypto_1h` / `meanrev_crypto_5m` | reversión intradía |
   | `funding_carry_crypto_1d` | carry simplificado/basis/rebalanceado (retorno diario) |
   | `stablecoin_flow_crypto_1d` | flujos de stablecoins BTC/ETH |
   | `social_consensus` | consenso social P6.1/P6.2 |

2. **DSR de familia (gate)**: para evaluar un candidato se usan los trials
   **previos de su familia** que tengan `sharpe_per_period` válido:
   - `N = n_previos + 1` (incluye al candidato).
   - `V[SR] = varianza muestral` de los Sharpe por período previos de la
     familia; si hay <2 previos, `V=0` → `SR0=0` y el DSR es el PSR de un solo
     trial (`PSR` contra 0).
   - `DSR = PSR(sr_candidato, SR0)` con la fórmula de Bailey & López de Prado
     ya implementada en `research.metrics.deflated_sharpe`.
3. **DSR global**: se sigue informando como diagnóstico (`global_trials_before`)
   pero **no es gate**. La comparación entre familias no es válida con Sharpe
   por período.
4. **Declaración y no re-etiquetado**: la familia se declara en la ficha
   pre-registrada antes de correr (o se deriva de estrategia/mercado/intervalo).
   Después de ver resultados no se cambia la familia ni se mueven trials entre
   familias. Una familia nueva requiere ficha nueva que justifique por qué es
   una hipótesis distinta (tema/clase de activo/frecuencia).
5. **Múltiples familias nuevas**: el gate de familia no exime de la disciplina
   de pre-registro; el registro global y el número de familias intentadas se
   reportan en el trial. El DSR de familia es el gate, pero no se promueve una
   estrategia sin retorno > 0, Sharpe ≥ 0.5, DD < 15% y los gates propios de la
   ficha.

### Implementación

- `research/trials.py`: `infer_family()`, `family_of()`,
  `record_trial(..., family=...)` (guarda `family`), `trial_stats(path,
  family=None)` devuelve `n` = trials con Sharpe válido, `records` = registros
  de la familia, `sharpe_variance`. Con `family=None` mantiene el
  comportamiento agregado (para compatibilidad/tests).
- `scripts/research_backtest.py`: `--family` opcional; por defecto infiere;
  `N = previos_familia + 1`; salida imprime `DSR familia ... (N=.., global
  N=..)`; payload incluye `family`, `trials`, `dsr_accounting`
  (`family_trials_before/total`, `family_sharpe_variance`,
  `global_trials_before`); `record_trial` guarda familia y campos de
  contabilidad en `result`.
- `research/sweep.py` / `scripts/research_sweep.py`: `run_sweep(...,
  family=...)`; el CLI pasa la familia inferida (o `--family`); el sweep suma
  sus propias configuraciones a los trials previos de la familia.
- `scripts/eval_social_consensus.py`: usa `family="social_consensus"`.
- El script de carry (`scripts/research_funding_carry.py`) no calcula DSR
  (sus gates pre-registrados no lo incluían); los trials registrados igual
  derivan su familia para futuras consultas.

## Auditoría al 2026-12-23 (sin reescribir veredictos)

Familias del registro (53 trials):

| Familia | Registros | Sharpe válidos | Varianza SR/período |
| --- | ---: | ---: | ---: |
| `tsmom_crypto_1d` | 26 | 26 | 0.000213 |
| `meanrev_crypto_1h` | 10 | 10 | 0.000035 |
| `funding_carry_crypto_1d` | 5 | 5 | 0.005214 |
| `tsmom_crypto_1h` | 2 | 2 | ~0 |
| `tsmom_stocks_1d` | 2 | 2 | 0.000535 |
| `mop_stocks_1d` | 2 | 2 | ~0 |
| `social_consensus` | 2 | 1 | 0 |
| `csmom_crypto_1d` | 1 | 1 | 0 |
| `csmom_stocks_1d` | 1 | 1 | 0 |
| `meanrev_crypto_5m` | 1 | 1 | 0 |
| `stablecoin_flow_crypto_1d` | 1 | 1 | 0 |

DSR de familia cronológico de los trials clave:

| Trial | Familia | N | DSR familia | Veredicto original | ¿Cambia? |
| --- | --- | ---: | ---: | --- | --- |
| `t-2852d252` overlay | `tsmom_crypto_1d` | 14 | 0.991 | promote_paper | no |
| `t-95ec081c` funding | `tsmom_crypto_1d` | 15 | 0.995 | promote_paper | no |
| `t-3eac3b52` combined | `tsmom_crypto_1d` | 16 | 0.997 | promote_paper | no |
| `t-e430083d` MOP 8 ETFs | `mop_stocks_1d` | 1 | 0.910 | reject | no (Sharpe 0.37/DD 28.6%) |
| `t-cfb67e32` MOP 20 ETFs | `mop_stocks_1d` | 2 | 0.914 | reject | no (Sharpe 0.38/DD 18.0%) |
| `t-bc7a4518` CSMOM sectores | `csmom_stocks_1d` | 1 | 0.145 | reject | no |
| `t-a67ad684` stablecoin flow | `stablecoin_flow_crypto_1d` | 1 | **0.990** | reject | no (DD 22.50% > 15%) |
| `t-15378682` carry 4 | `funding_carry_crypto_1d` | 3 | 0.580 | candidate | no (DSR no era gate) |
| `t-72368609` carry 11 | `funding_carry_crypto_1d` | 5 | 0.924 | candidate | no (DSR no era gate) |

**La política es prospectiva**: ningún veredicto previo se reescribe. P10.1
seguiría siendo `reject` por DD; P8.7 sigue candidato con sus gates
pre-registrados (DSR no incluido). Si en el futuro se quiere DSR como gate del
carry, deberá pre-registrarse en una ficha nueva y el 11-símbolos actual no
alcanzaría 0.95 (`0.924`).

## Límites

- Cambiar a DSR por familia es más laxo que el registro global; asume que la
  búsqueda dentro de cada familia está bien enumerada y que los Sharpe por
  período son comparables dentro de ella. La disciplina de pre-registro y el
  registro `family` explícito reducen el riesgo de family-shopping.
- El DSR de familia sigue siendo solo una prueba; no corrige lookahead, costos
  mal modelados ni sesgo de datos. Los demás gates (Sharpe, DD, retorno,
  positividad de funding, reconciliación) siguen siendo necesarios.
- `N` cuenta solo trials con `sharpe_per_period` válido; trials sin resultado
  numérico no informan la distribución nula (se reportan en `records`).
