# Appendix M-B — Unified 11-Category Taxonomy Specification

Canonical normative reference for the unified taxonomy. NIBRS Group A codes and UCR Part-I/II mappings are the conceptual backbone; per-city counts are the 36-month window event totals. Source: `mappings/*.csv` + `phase52_band_participation.json`.

## Taxonomy + crosswalk

| # | Unified category | Scope | NIBRS Group A | UCR mapping |
|---:|---|---|---|---|
| 1 | `homicide` | Murder + non-negligent manslaughter. | 09A, 09B | Criminal Homicide (Part I) |
| 2 | `sexual_assault` | Rape + sexual assault offenses. | 11A, 11B, 11C, 11D, 36A, 36B | Rape (Part I) |
| 3 | `robbery` | Taking property by force or threat. | 120 | Robbery (Part I) |
| 4 | `aggravated_assault` | Assault with weapon or serious injury. | 13A | Aggravated Assault (Part I) |
| 5 | `simple_assault` | Assault without weapon / minor injury. | 13B | Other Assaults (Part II) |
| 6 | `burglary` | Unlawful entry to commit theft/felony. | 220 | Burglary (Part I) |
| 7 | `larceny_theft` | Theft of property without force/entry. | 23A-23H | Larceny-Theft (Part I) |
| 8 | `motor_vehicle_theft` | Theft of a motor vehicle. | 240 | Motor Vehicle Theft (Part I) |
| 9 | `property_destruction_vandalism` | Destruction/damage/vandalism of property. | 290 | Vandalism (Part II) |
| 10 | `drug_weapon_public_order` | Drug/narcotic + weapon-law + public-order offenses. | 35A, 35B, 520, 90C, 90D, 90E | Drug Abuse / Weapons (Part II) |
| 11 | `arson` | Intentional burning of property. | 200 | Arson (Part I) |

## Per-city 36-month event counts

| Unified category | BOS | CHI | DAL | DC | DEN | DET | MIN | NYC | PHI | SAN | SEA | SFO | Total |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `homicide` | 75 | 1,615 | 334 | 523 | 158 | 725 | 199 | 1,006 | 769 | 135 | 6 | 143 | **5,688** |
| `sexual_assault` | 0 | 8,205 | 0 | 391 | 349 | 4,450 | 1,029 | 30,430 | 4,563 | 2,256 | 209 | 433 | **52,315** |
| `robbery` | 1,968 | 24,334 | 6,487 | 6,386 | 3,257 | 3,736 | 3,937 | 46,415 | 12,025 | 3,091 | 4,427 | 6,872 | **122,935** |
| `aggravated_assault` | 4,447 | 48,097 | 7,251 | 3,284 | 7,446 | 23,779 | 7,161 | 84,999 | 23,447 | 13,109 | 7,008 | 8,292 | **238,320** |
| `simple_assault` | 17,127 | 187,603 | 14,287 | 0 | 13,877 | 51,077 | 0 | 430,326 | 77,866 | 23,563 | 12,221 | 15,147 | **843,094** |
| `burglary` | 2,805 | 27,093 | 17,289 | 2,711 | 13,603 | 16,415 | 7,524 | 37,356 | 14,262 | 7,105 | 24,556 | 16,337 | **187,056** |
| `larceny_theft` | 28,432 | 170,781 | 77,654 | 55,575 | 62,187 | 37,727 | 34,416 | 485,207 | 140,556 | 47,133 | 69,131 | 69,979 | **1,278,778** |
| `motor_vehicle_theft` | 3,987 | 63,951 | 81,779 | 14,317 | 24,231 | 23,330 | 17,857 | 47,487 | 46,966 | 15,178 | 21,581 | 18,397 | **379,061** |
| `property_destruction_vandalism` | 21,924 | 83,109 | 24,283 | 0 | 23,506 | 34,873 | 0 | 111,141 | 40,919 | 18,526 | 19,475 | 21,350 | **399,106** |
| `drug_weapon_public_order` | 9,671 | 61,917 | 29,244 | 0 | 32,118 | 15,307 | 0 | 150,621 | 21,567 | 23,908 | 6,154 | 29,169 | **379,676** |
| `arson` | 56 | 1,319 | 422 | 11 | 426 | 1,421 | 295 | 1,537 | 1,905 | 415 | 474 | 974 | **9,255** |
| **Total** | **90,492** | **678,024** | **259,030** | **83,198** | **181,158** | **212,840** | **72,418** | **1,426,525** | **384,845** | **154,419** | **165,242** | **187,093** | **3,895,284** |

Vendor-RMS note: Boston (BPD RMS), Denver/Detroit/Minneapolis (ArcGIS-FS vendor offense slugs), San Diego (NIBRS `ibr_offense`), Dallas (raw NIBRS `nibrs_code` + Group B/999/null → OOS_admin). Per-city mapping CSVs in `mappings/`.