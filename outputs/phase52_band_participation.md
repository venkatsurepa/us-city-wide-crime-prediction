# Phase 5.2 D3 — Cohort-wide band participation

**Threshold:** 10,000 events per (city, band) — at or below = skipped by v15f.
**Window:** [2023-05-01, 2026-05-01) UTC
**Cohort:** 12 cities × 11 bands = 132 (city, band) cells.

## Per-(band, city) event counts (band sorted by total)

| band | BOS | SEA | MIN | DEN | CHI | DC | SFO | PHI | DET | NYC | DAL | SAN | total |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| larceny_theft | 28,432 | 69,131 | 34,416 | 62,187 | 170,781 | 55,575 | 69,979 | 140,556 | 37,727 | 485,207 | 77,654 | 47,133 | **1,278,778** |
| simple_assault | 17,127 | 12,221 | 0 | 13,877 | 187,603 | 0 | 15,147 | 77,866 | 51,077 | 430,326 | 14,287 | 23,563 | **843,094** |
| property_destruction_vandalism | 21,924 | 19,475 | 0 | 23,506 | 83,109 | 0 | 21,350 | 40,919 | 34,873 | 111,141 | 24,283 | 18,526 | **399,106** |
| drug_weapon_public_order | 9,671 ⚠ | 6,154 ⚠ | 0 | 32,118 | 61,917 | 0 | 29,169 | 21,567 | 15,307 | 150,621 | 29,244 | 23,908 | **379,676** |
| motor_vehicle_theft | 3,987 ⚠ | 21,581 | 17,857 | 24,231 | 63,951 | 14,317 | 18,397 | 46,966 | 23,330 | 47,487 | 81,779 | 15,178 | **379,061** |
| aggravated_assault | 4,447 ⚠ | 7,008 ⚠ | 7,161 ⚠ | 7,446 ⚠ | 48,097 | 3,284 ⚠ | 8,292 ⚠ | 23,447 | 23,779 | 84,999 | 7,251 ⚠ | 13,109 | **238,320** |
| burglary | 2,805 ⚠ | 24,556 | 7,524 ⚠ | 13,603 | 27,093 | 2,711 ⚠ | 16,337 | 14,262 | 16,415 | 37,356 | 17,289 | 7,105 ⚠ | **187,056** |
| robbery | 1,968 ⚠ | 4,427 ⚠ | 3,937 ⚠ | 3,257 ⚠ | 24,334 | 6,386 ⚠ | 6,872 ⚠ | 12,025 | 3,736 ⚠ | 46,415 | 6,487 ⚠ | 3,091 ⚠ | **122,935** |
| sexual_assault | 0 | 209 ⚠ | 1,029 ⚠ | 349 ⚠ | 8,205 ⚠ | 391 ⚠ | 433 ⚠ | 4,563 ⚠ | 4,450 ⚠ | 30,430 | 0 | 2,256 ⚠ | **52,315** |
| arson | 56 ⚠ | 474 ⚠ | 295 ⚠ | 426 ⚠ | 1,319 ⚠ | 11 ⚠ | 974 ⚠ | 1,905 ⚠ | 1,421 ⚠ | 1,537 ⚠ | 422 ⚠ | 415 ⚠ | **9,255** |
| homicide | 75 ⚠ | 6 ⚠ | 199 ⚠ | 158 ⚠ | 1,615 ⚠ | 523 ⚠ | 143 ⚠ | 769 ⚠ | 725 ⚠ | 1,006 ⚠ | 334 ⚠ | 135 ⚠ | **5,688** |

⚠ = below 10K threshold (v15f will skip in training).

## Per-band trained-city counts

| band | total events | trained / 12 | trained cities | skipped cities |
|---|---:|---:|---|---|
| `larceny_theft` | 1,278,778 | **12/12** | BOS, SEA, MIN, DEN, CHI, DC, SFO, PHI, DET, NYC, DAL, SAN | — |
| `simple_assault` | 843,094 | **10/12** | BOS, SEA, DEN, CHI, SFO, PHI, DET, NYC, DAL, SAN | — |
| `property_destruction_vandalism` | 399,106 | **10/12** | BOS, SEA, DEN, CHI, SFO, PHI, DET, NYC, DAL, SAN | — |
| `drug_weapon_public_order` | 379,676 | **8/12** | DEN, CHI, SFO, PHI, DET, NYC, DAL, SAN | BOS, SEA |
| `motor_vehicle_theft` | 379,061 | **11/12** | SEA, MIN, DEN, CHI, DC, SFO, PHI, DET, NYC, DAL, SAN | BOS |
| `aggravated_assault` | 238,320 | **5/12** | CHI, PHI, DET, NYC, SAN | BOS, SEA, MIN, DEN, DC, SFO, DAL |
| `burglary` | 187,056 | **8/12** | SEA, DEN, CHI, SFO, PHI, DET, NYC, DAL | BOS, MIN, DC, SAN |
| `robbery` | 122,935 | **3/12** | CHI, PHI, NYC | BOS, SEA, MIN, DEN, DC, SFO, DET, DAL, SAN |
| `sexual_assault` | 52,315 | **1/12** | NYC | SEA, MIN, DEN, CHI, DC, SFO, PHI, DET, SAN |
| `arson` | 9,255 | **0/12** | — | BOS, SEA, MIN, DEN, CHI, DC, SFO, PHI, DET, NYC, DAL, SAN |
| `homicide` | 5,688 | **0/12** | — | BOS, SEA, MIN, DEN, CHI, DC, SFO, PHI, DET, NYC, DAL, SAN |

## Per-city trained-band counts

| city | total events | trained / 11 | trained bands | skipped bands |
|---|---:|---:|---|---|
| BOS | 90,492 | **3/11** | larceny_theft, simple_assault, property_destruction_vandalism | drug_weapon_public_order, motor_vehicle_theft, aggravated_assault, burglary, robbery, arson, homicide |
| SEA | 165,242 | **5/11** | larceny_theft, simple_assault, property_destruction_vandalism, motor_vehicle_theft, burglary | drug_weapon_public_order, aggravated_assault, robbery, sexual_assault, arson, homicide |
| MIN | 72,418 | **2/11** | larceny_theft, motor_vehicle_theft | aggravated_assault, burglary, robbery, sexual_assault, arson, homicide |
| DEN | 181,158 | **6/11** | larceny_theft, simple_assault, property_destruction_vandalism, drug_weapon_public_order, motor_vehicle_theft, burglary | aggravated_assault, robbery, sexual_assault, arson, homicide |
| CHI | 678,024 | **8/11** | larceny_theft, simple_assault, property_destruction_vandalism, drug_weapon_public_order, motor_vehicle_theft, aggravated_assault, burglary, robbery | sexual_assault, arson, homicide |
| DC | 83,198 | **2/11** | larceny_theft, motor_vehicle_theft | aggravated_assault, burglary, robbery, sexual_assault, arson, homicide |
| SFO | 187,093 | **6/11** | larceny_theft, simple_assault, property_destruction_vandalism, drug_weapon_public_order, motor_vehicle_theft, burglary | aggravated_assault, robbery, sexual_assault, arson, homicide |
| PHI | 384,845 | **8/11** | larceny_theft, simple_assault, property_destruction_vandalism, drug_weapon_public_order, motor_vehicle_theft, aggravated_assault, burglary, robbery | sexual_assault, arson, homicide |
| DET | 212,840 | **7/11** | larceny_theft, simple_assault, property_destruction_vandalism, drug_weapon_public_order, motor_vehicle_theft, aggravated_assault, burglary | robbery, sexual_assault, arson, homicide |
| NYC | 1,426,525 | **9/11** | larceny_theft, simple_assault, property_destruction_vandalism, drug_weapon_public_order, motor_vehicle_theft, aggravated_assault, burglary, robbery, sexual_assault | arson, homicide |
| DAL | 259,030 | **6/11** | larceny_theft, simple_assault, property_destruction_vandalism, drug_weapon_public_order, motor_vehicle_theft, burglary | aggravated_assault, robbery, arson, homicide |
| SAN | 154,419 | **6/11** | larceny_theft, simple_assault, property_destruction_vandalism, drug_weapon_public_order, motor_vehicle_theft, aggravated_assault | burglary, robbery, sexual_assault, arson, homicide |

## 10K-threshold disposition data (deferred operator decision)

- **Cells trained:** 68 of 132 (51.5%)
- **Cells skipped (1–9999 events):** 56
- **Cells empty (0 events):** 8
- Cells in [1,000, 10,000) — would be added by lowering threshold to 1,000: **+34**
- Cells in [2,500, 10,000) — would be added by lowering threshold to 2,500: **+25**
- Cells in [5,000, 10,000) — would be added by lowering threshold to 5,000: **+13**
- Cells in [7,500, 10,000) — would be added by lowering threshold to 7,500: **+4**
