# Data profile

Four CSV files from the synthetic Synthea "Coherent" data set, profiled as delivered, before any cleaning. "Today" is 2026-12-27.

**Privacy.** This document holds aggregates only. Any count that is, or could be read as, 1 to 9 patients is written `<10`, and value ranges are withheld when fewer than 10 patients contribute. Larger row counts are exact. The project's research question was not computed here.

## 1. Summary

The files are structurally clean: every record has the right number of fields, every date parses, and every patient reference resolves. The problems are in meaning, not in syntax.

| # | Finding | Why it matters |
|---|---|---|
| 1 | Medication and observation times are UTC (`Z`). Condition and birth dates have no time zone and behave like US Eastern dates. | About 1 in 6 medication and observation rows falls on a different calendar day after conversion. This affects "on or after" rules, ages and "after death" checks. |
| 2 | Every HbA1c row (LOINC 4548-4) is in `%`, numeric, with one decimal. 31.7% of rows are below 4.0%. | No unit conversion is needed, but a plausibility filter could silently remove a third of the results. |
| 3 | SNOMED 44054006 is labelled only `Diabetes`, not "type 2 diabetes". | Match on the code. A text search for "type 2" misses it and finds complications instead. |
| 4 | Metformin appears under exactly one name and one RxNorm code (860975). | Capitalised, with salt, strength and release form in the name, so exact matching on "metformin" finds nothing. |
| 5 | Two lab units contradict their values: total protein (2885-2) and globulin (10834-0). | The unit label is wrong by a factor of 10 on 12,773 rows of each. |
| 6 | Observations contain 1,249 exact duplicate rows, and 6,786 further groups that share patient, time, encounter and code but differ in content. | Exact copies can go. Most of the others are legitimate and must stay. |
| 7 | 70 medication rows stop before they start. | The start date is usable; the stop date is not. |
| 8 | 58% of patients share birth date, gender, city, race and ethnicity with another patient, yet have separate histories. | They look like duplicates and are not. Do not merge them. |
| 9 | 2,144 observation rows hold ECG data: PNG images and raw waveforms, thousands of characters in one cell. | Large, unique to a patient, and not useful for counting. |
| 10 | No name, SSN, address or patient ID was found inside a description, reason or value column. | De-identification can work column by column. |

## 2. File layout

| File | Records | Columns | Exact duplicate rows |
|---|---:|---:|---:|
| patients.csv | 3,539 | 25 | 0 |
| conditions.csv | 35,874 | 6 | 0 |
| medications.csv | 371,210 | 13 | 0 |
| observations.csv | 1,480,409 | 8 | 1,249 |

All four files: UTF-8, no BOM, LF line endings, comma-separated, a final newline, no quote characters, no embedded commas or newlines, no NUL bytes, no ragged rows. Physical lines equal records plus one header. Only patients.csv has non-ASCII characters (accents in names).

Some text contains double spaces where a comma would be expected, for example `heparin sodium  porcine`. Commas were probably removed before delivery (inferred). This affects 4 drug names (42,326 rows), 12,463 medication reasons, 294 condition descriptions, 1,801 observation descriptions and every `BIRTHPLACE`.

## 3. Columns

"Blank" means an empty field. No column has leading or trailing spaces. The only literal null-like string is `null`, in `UNITS`. Distinct counts exclude blanks. Where a distinct count would reveal a patient count from 1 to 9 by subtraction, it is rounded.

**patients.csv** (columns in file order)

| Column | Shape | Blank | Distinct |
|---|---|---:|---:|
| `Id` | UUID | 0 | 3,539 |
| `BIRTHDATE` | date | 0 | 1,947 |
| `DEATHDATE` | date | 2,000 | 1,474 |
| `SSN` | text, nnn-nn-nnnn | 0 | about 3,500 |
| `DRIVERS` | text | 55 | 3,424 |
| `PASSPORT` | text | 104 | 3,435 |
| `PREFIX` | text | 60 | 3 |
| `FIRST` | text, ends in digits | 0 | 2,212 |
| `LAST` | text, ends in digits | 0 | 629 |
| `SUFFIX` | text | 3,477 | 3 |
| `MAIDEN` | text, ends in digits | 2,424 | 491 |
| `MARITAL` | text: M, S | 292 | 2 |
| `RACE` | text | 0 | 5 |
| `ETHNICITY` | text: hispanic, nonhispanic | 0 | 2 |
| `GENDER` | text: F, M | 0 | 2 |
| `BIRTHPLACE` | text | 0 | 424 |
| `ADDRESS` | text | 0 | 3,539 |
| `CITY` | text | 0 | 322 |
| `STATE` | text | 0 | 1 |
| `COUNTY` | text | 0 | 14 |
| `ZIP` | 5 digits, leading 0 | 1,660 | 270 |
| `LAT` | decimal | 0 | 3,539 |
| `LON` | decimal | 0 | 3,539 |
| `HEALTHCARE_EXPENSES` | decimal | 0 | 3,539 |
| `HEALTHCARE_COVERAGE` | decimal | 0 | 3,386 |

**conditions.csv** (columns in file order)

| Column | Shape | Blank | Distinct |
|---|---|---:|---:|
| `START` | date | 0 | 17,396 |
| `STOP` | date | 22,007 | 7,770 |
| `PATIENT` | UUID | 0 | about 3,500 |
| `ENCOUNTER` | UUID | 0 | 31,091 |
| `CODE` | integer code | 0 | 152 |
| `DESCRIPTION` | text | 0 | 152 |

**medications.csv** (columns in file order)

| Column | Shape | Blank | Distinct |
|---|---|---:|---:|
| `START` | timestamp UTC | 0 | 162,803 |
| `STOP` | timestamp UTC | 11,819 | 156,384 |
| `PATIENT` | UUID | 0 | 3,447 |
| `PAYER` | UUID | 0 | 10 |
| `ENCOUNTER` | UUID | 0 | 176,936 |
| `CODE` | integer code | 0 | 161 |
| `DESCRIPTION` | text | 0 | 164 |
| `BASE_COST` | decimal | 0 | 65,554 |
| `PAYER_COVERAGE` | decimal | 0 | 48,007 |
| `DISPENSES` | integer | 0 | 987 |
| `TOTALCOST` | decimal | 0 | 92,501 |
| `REASONCODE` | integer code | 83,270 | 40 |
| `REASONDESCRIPTION` | text | 83,270 | 40 |

**observations.csv** (columns in file order)

| Column | Shape | Blank | Distinct |
|---|---|---:|---:|
| `DATE` | timestamp UTC | 0 | 123,879 |
| `PATIENT` | UUID | 0 | 3,539 |
| `ENCOUNTER` | UUID | 69,531 | 100,812 |
| `CODE` | LOINC, integer or word | 0 | 155 |
| `DESCRIPTION` | text | 0 | 167 |
| `VALUE` | decimal or text | 0 | 9,097 |
| `UNITS` | text | 51,831 | 39 |
| `TYPE` | text: numeric, text | 0 | 2 |

## 4. Dates and time

Dates are `YYYY-MM-DD`; timestamps are `YYYY-MM-DDTHH:MM:SSZ`. Each column uses one format only, and all values parse.

| Column | Years | After today | Before birth | After death date, raw UTC day | After death date, US Eastern day |
|---|---|---:|---:|---:|---:|
| patients.BIRTHDATE | 1911 to 2003 | 0 | n/a | n/a | n/a |
| patients.DEATHDATE | 1916 to 2021 | 0 | 0 | n/a | n/a |
| conditions.START | 1912 to 2021 | 0 | 0 | 0 | n/a |
| conditions.STOP | 1912 to 2021 | 0 | 0 | 0 | n/a |
| medications.START | 1912 to 2021 | 0 | 0 | 141 | 0 |
| medications.STOP | 1912 to 2021 | 0 | 0 | 195 | <10 |
| observations.DATE | 1911 to 2021 | 0 | 0 | 2,081 | 2,014 |

- **Data ends in July 2021.** An age or "still active" rule should use that as its reference, not today.
- **Times are real.** All but `<10` medication starts, and every observation, have a time other than midnight.
- **Stop before start:** 0 conditions; 70 medications, all 2 to 6 days apart across 11 drugs, mostly cardiac. Same-instant start and stop: 42,422 medication rows (single administrations).
- **Observations after death** are 1,489 cause-of-death records and 525 quality-of-life scores (`QALY`, `DALY`, `QOLS`). Neither is a clinical event.
- **Open records of deceased patients:** 6,624 medication rows and 12,143 condition rows have no stop date although the patient has died.
- 188 of 2,000 patients with no death date would be over 100 years old in July 2021.

### Time zone evidence

Conditions carry a local date; medications and observations of the same encounter carry a UTC time. The share of condition rows whose date equals the date of the first linked event:

| Interpretation | Medications (17,271 rows) | Observations (7,884 rows) |
|---|---:|---:|
| UTC day as written | 77.1% | 73.8% |
| Fixed UTC-5 | 91.9% | 87.9% |
| Fixed UTC-4 | 91.9% | 88.1% |
| **America/New_York** | **93.9%** | **89.7%** |
| America/Chicago | 90.7% | 86.7% |
| America/Los_Angeles | 83.8% | 79.4% |

Under New York time, every patient whose first observation falls near birth has it on the birth date, and all 141 medication starts "after death" disappear. All patients live in Massachusetts. The files do not state a time zone, so this is a strong inference, not a documented fact.

Converting to New York time changes the calendar day of 60,958 medication starts (16.4%) and 247,736 observations (16.7%), including 4,537 of 28,065 metformin rows and 5,148 of 31,234 HbA1c rows.

## 5. Duplicates and key conflicts

| File and key | Groups with more than one row | Rows in them | What differs |
|---|---:|---:|---|
| patients: Id | 0 | 0 | |
| conditions: PATIENT + START + CODE | 0 | 0 | |
| conditions: PATIENT + CODE | 2,401 | 5,926 | START, STOP, ENCOUNTER: recurring episodes |
| medications: PATIENT + START + CODE | 8,455 | 17,003 | STOP in all; also ENCOUNTER (5,355), DISPENSES (6,489), PAYER (798) and costs. Drug name never differs |
| observations: PATIENT + DATE + ENCOUNTER + CODE | 8,035 | 17,362 | See below |

The 8,035 observation groups:

| Group type | Groups | Reading |
|---|---:|---|
| Exact copies (one extra copy each) | 1,249 | 177 each for seven basic metabolic panel codes; the other 10 rows are creatinine, pain score and HbA1c |
| 5767-9, "Appearance of Urine" and "Odor of Urine" | 4,733 | Two different findings under one code |
| 29303009, ECG image and waveform | 1,072 | Two representations of one test |
| 75325-1, Symptom | 323 | Up to 6 symptoms recorded together |
| 33914-3, two eGFR labels and units | 103 | Two eGFR results with different values |
| 21908-9, cancer stage | 40 | Two stage values |
| Same code and unit, different number | 515 | Creatinine (171), four lipid codes (79 each), pain score (14), panel codes (14). True conflicts |

For HbA1c there is no conflict at the same timestamp. There are 19 patient-days with more than one HbA1c row, `<10` of them with different values.

## 6. References between files

- Patient IDs: all lower-case UUIDs, 3,539 distinct, no duplicates, no case or spacing variants.
- Orphans: 0 rows in any file.
- Every patient has observations; 92 have no medications and `<10` have no conditions.
- No encounter ID belongs to more than one patient. There is no encounters or payers file, so `ENCOUNTER` and `PAYER` cannot be resolved.
- `ENCOUNTER` is blank on 69,531 observation rows: all `QALY`, `DALY` and `QOLS` rows and no others.

### Patients who look like duplicates

547 groups covering 2,067 patients share birth date, gender, city, race and ethnicity, with up to 13 patients in a group. Full names, SSNs, addresses and death dates differ, and no two patients share a full condition history. In 528 groups exactly one patient is alive, in 19 none is, and never more than one. This fits a generator that re-simulates a person until one survives. That explanation is inferred; the separate histories are verified.

## 7. Codes and descriptions

| Column pair | Distinct codes | Codes with several descriptions | Descriptions with several codes |
|---|---:|---:|---:|
| conditions CODE | 152 | 0 | 0 |
| medications CODE | 161 | 3 (capitalisation only) | 0 |
| medications REASONCODE | 40 | 0 | 0 |
| observations CODE | 155 | 21 | 9 |

- The three drug codes are 1049221 (`Oxycodone`/`oxyCODONE`), 583214 (`Paclitaxel`/`PACLitaxel`) and 1000126 (`medroxyprogesterone`/`medroxyPROGESTERone`).
- The 21 observation codes mostly pair a long LOINC name with a short name (`Glucose`). Only 5767-9 mixes two meanings.
- The 9 shared descriptions include `Glucose`, `Sodium`, `Potassium` and `Creatinine`, each under a serum code and a general code. Match on code, not on name.
- `CODE` in observations is not purely LOINC: it also holds two SNOMED codes (29303009 and 417181009) and the words `QALY`, `DALY` and `QOLS`.

Conditions whose description contains "diabet" (any case):

| SNOMED | Description | Rows |
|---|---|---:|
| 15777000 | Prediabetes | 1,516 |
| 44054006 | Diabetes | 382 |
| 127013003 | Diabetic renal disease (disorder) | 234 |
| 368581000119106 | Neuropathy due to type 2 diabetes mellitus (disorder) | 139 |
| 422034002 | Diabetic retinopathy associated with type II diabetes mellitus (disorder) | 111 |
| 1551000119108 | Nonproliferative diabetic retinopathy due to type 2 diabetes mellitus (disorder) | 66 |
| 90781000119102 | Microalbuminuria due to type 2 diabetes mellitus (disorder) | 35 |
| 97331000119101 | Macular edema and retinopathy due to type 2 diabetes mellitus (disorder) | 32 |
| 1501000119109 | Proliferative diabetic retinopathy due to type II diabetes mellitus (disorder) | 25 |
| 157141000119108 | Proteinuria due to type 2 diabetes mellitus (disorder) | <10 |
| 427089005 | Diabetes from Cystic Fibrosis | <10 |
| 60951000119105 | Blindness due to type 2 diabetes mellitus (disorder) | <10 |

- Every 44054006 row has a blank `STOP`.
- `Prediabetes` and `Diabetes from Cystic Fibrosis` match a "diabetes" text search and are not type 2 diabetes.

## 8. Observations

`TYPE` is `numeric` on 1,372,101 rows and `text` on 108,308. Every numeric value parses and has exactly one decimal place. No text value is a plain number.

**Units.** Blank on 51,831 rows, all text, across 19 codes. The literal string `null` is the unit of all 1,539 cause-of-death rows (69453-9). Five codes have more than one unit:

| LOINC | Test | Units (rows) | Comment |
|---|---|---|---|
| 10834-0 | Globulin | g/L (12,773), g/dL (10) | Values labelled g/L run 2.0 to 3.5, which is the g/dL scale |
| 33914-3 | eGFR | mL/min/{1.73_m2} (17,164), mL/min (14,640) | Two labels, similar ranges |
| 1742-6 | ALT | U/L (14,574), [iU]/L (10) | Same unit, two spellings |
| 1920-8 | AST | U/L (14,574), [iU]/L (10) | Same unit, two spellings |
| 6768-6 | Alkaline phosphatase | U/L (14,574), [iU]/L (10) | Same unit, two spellings |

**Implausible or unusable values**

| LOINC | Finding |
|---|---|
| 2885-2 Total protein | Always labelled g/dL, but 12,773 rows are 60 to 80 (the g/L scale) and 1,811 are 8.5 or less. Nothing lies between |
| 38483-4 Creatinine | 279 rows above 15 mg/dL, 83 above 30 |
| 33914-3 eGFR | 551 rows below 5 |
| 89579-7 Troponin I | All 1,801 rows are 0.0; rounding to one decimal removed the signal |
| 5811-5 Urine specific gravity | All 4,733 rows are 1.0, for the same reason |
| 85318-4 HER2 by FISH | Unit is `ratio`, values are text such as `greater than 2.2` |

Diastolic pressure is never equal to or above systolic in the same reading.

**ECG rows (29303009).** 1,072 recordings, each stored twice: once as a base64 PNG (400 by 200 pixels) and once as 401 numbers.

### HbA1c (4548-4)

| Property | Value |
|---|---|
| Rows | 31,234, one description, no other HbA1c code in the file |
| Unit and type | `%` and `numeric` on every row; no blanks |
| Precision | One decimal on every row |
| Percentiles 1, 5, 25, 50, 75, 95, 99 | 2.3, 2.4, 3.9, 5.4, 6.1, 6.4, 7.0 |
| Below 4.0 | 9,908 rows (31.7%) |
| Exactly 5.7 | 168 rows, so "above 5.7" and "5.7 or above" differ |
| Years | 1938 to 2021, including decades before the test existed |

Values below about 4% are uncommon in real patients. Here they look like an artefact of the generator.

## 9. Medications

164 distinct `DESCRIPTION` strings, 161 when capitalisation is ignored, 161 RxNorm codes. The full list is in Appendix A. Shapes overlap, so the counts do not add up to 164.

| Shape | Names | Example |
|---|---:|---|
| No combination marker in the name | 136 | `lisinopril 10 MG Oral Tablet` |
| Combination with ` / ` | 16 | `Amoxicillin 250 MG / Clavulanate 125 MG Oral Tablet` |
| Combination with `/` and no strength | 1 | `Acetaminophen/Hydrocodone` |
| Brand in `[brackets]` | 5 | `1 ML Epoetin Alfa 4000 UNT/ML Injection [Epogen]` |
| Brand with generic in parentheses | 1 | `Pulmozyme (Dornase Alfa)` |
| Brand name only, day pack | 11 | `Yaz 28 Day Pack`, `Levora 0.15/30 28 Day Pack` |
| Leading volume, `n ML` | 24 | `10 ML Furosemide 10 MG/ML Injection` |
| Leading duration, `n HR` | 5 | `24 HR Metformin hydrochloride 500 MG Extended Release Oral Tablet` |
| Leading dose count, `n ACTUAT` | 3 | `120 ACTUAT Fluticasone propionate 0.044 MG/ACTUAT Metered Dose Inhaler` |
| Leading `NDA` number | 2 | `NDA020503 200 ACTUAT Albuterol 0.09 MG/ACTUAT Metered Dose Inhaler` |
| Extended or delayed release | 5 | `duloxetine 20 MG Delayed Release Oral Capsule` |
| Leading `Abuse-Deterrent` | 1 | `Abuse-Deterrent 12 HR Oxycodone Hydrochloride 15 MG Extended Release Oral Tablet` |
| No strength with a unit | 16 | The 11 day packs, `Carbamazepine[Tegretol]`, `24hr nicotine transdermal patch` |
| Strength but no dose form | 1 | `Verapamil Hydrochloride 40 MG` |
| Mixed-case ingredient | 15 | `amLODIPine`, `predniSONE`, `DOCEtaxel` |
| Packs in `{ }` | 0 | |

The 136 names without a combination marker exclude the day packs. They are not all single ingredients: a brand name such as `NuvaRing 0.12/0.015 MG per 24HR 21 Day Vaginal Ring` can hide two.

| Names | Dose form |
|---:|---|
| 69 | Oral Tablet |
| 28 | Injection |
| 11 | Day Pack |
| 9 | Injectable Solution, Oral Capsule |
| 5 | No dose form |
| 3 | Chewable Tablet, Extended Release Oral Tablet, Intrauterine System, Oral Solution, Prefilled Syringe |
| 2 | Drug Implant, Metered Dose Inhaler |
| 1 | Auto-Injector, Delayed Release Oral Capsule, Dry Powder Inhaler, Extended Release Oral Capsule, Inhalant Solution, Inhalation Solution, Injectable Suspension, Mucosal Spray, Oral Suspension, Pen Injector, Topical Cream, transdermal patch, Transdermal System, Vaginal Ring |

Strength units are MG, MG/ML, MG/ACTUAT, MG/HR, UNT and UNT/ML. Other brand-only names are `Verzenio`, `Mirena`, `Kyleena`, `Liletta` and `NuvaRing`. One name is misspelled in the source (`Amiodarone hydrocholoride`).

**Metformin.** One name contains it in any case: `24 HR Metformin hydrochloride 500 MG Extended Release Oral Tablet`, RxNorm 860975, 28,065 rows, all with reason 44054006. No brand or combination product with metformin appears. 599 groups of rows share patient and start time and differ in stop date.

**Costs.** `TOTALCOST` equals `BASE_COST` times `DISPENSES` on every row, and payer coverage never exceeds the total. `DISPENSES` has a median of 10, with 1,207 rows above 400.

## 10. Identifiers

| Class | Columns |
|---|---|
| Direct | patients: `Id`, `SSN`, `DRIVERS`, `PASSPORT`, `FIRST`, `LAST`, `MAIDEN`, `ADDRESS`, `LAT`, `LON`; `PATIENT` in the other files |
| Record keys that link back to a person | `ENCOUNTER`; ECG values in `observations.VALUE` |
| Indirect | `BIRTHDATE`, `DEATHDATE`, `ZIP`, `CITY`, `COUNTY`, `BIRTHPLACE`, `RACE`, `ETHNICITY`, `GENDER`, `MARITAL`, `PREFIX`, `SUFFIX`, exact event timestamps |
| Unique or nearly unique amounts | `HEALTHCARE_EXPENSES` (unique per patient), `HEALTHCARE_COVERAGE` |
| Sensitive content | HIV status, sexual orientation, housing and abuse status, cause of death (in observations) |

- Address and coordinates are unique for every patient. Birth date, gender and ZIP single out 2,062 of 3,539 patients (ZIP is blank for 1,660).
- All SSNs start with 999, which is not an issued range. Fewer than 10 values are each shared by two unrelated patients, so SSN is not a key.
- `STATE` has one value. All 1,879 ZIP codes present start with 0, so reading them as numbers breaks them.
- **Free-text search.** Every distinct description, reason, unit and short text value was compared with all patient IDs, SSNs, licence and passport numbers, addresses and names as delivered: no match. ECG values were checked differently. All 1,072 waveforms contain only numbers. The 1,072 PNG files carry no text metadata, and two were viewed; both show only a plot titled "Electrocardiogram".
- Every synthetic name ends in digits. Without the digits, some match ordinary English words, anatomical terms or a drug brand, so a name scrubber applied to descriptions would damage clinical terms.

## 11. Suggested rules

These are suggestions from profiling, not decisions.

| # | Issue | Suggested rule |
|---|---|---|
| S1 | UTC times against local dates | Keep the UTC instant for ordering events. Derive calendar dates and ages in America/New_York. Report how much the result changes under UTC |
| S2 | Low HbA1c values | Keep them and flag values below 4.0. Do not drop them silently |
| S3 | Type 2 diabetes | Match code 44054006 exactly. Never match on description text |
| S4 | Drug names | Normalise case, spaces, salts, strengths, forms and prefixes to an ingredient list. Keep the original name and code. Map brand-only names through a small reviewed table that allows several ingredients per name |
| S5 | Exact duplicate observations | Remove the 1,249 extra copies and record the count |
| S6 | Same key, different content | Keep all rows and flag the 515 numeric conflicts. Include `DESCRIPTION` in the key so that 5767-9 stays intact |
| S7 | Medication stop before start | Keep the row and its start, set the stop to missing, and flag it |
| S8 | Repeated medication starts | Keep them. For "first use", take the earliest start |
| S9 | Total protein and globulin units | Correct the unit label by value scale, keep the original, and flag the row |
| S10 | Unit spelling | Map `[iU]/L` to `U/L` and `ng/dl` to `ng/dL`. Turn the literal `null` and blanks into missing |
| S11 | Extreme or flattened labs | Flag creatinine above 30, and mark 89579-7 and 5811-5 as not usable for analysis |
| S12 | Records after death | Keep cause of death and quality-of-life scores, tagged as non-clinical. Quarantine any other event after death, tested on New York dates |
| S13 | Open records of deceased patients | For any "active on this date" logic, treat the death date as the end. Leave the source stop date blank |
| S14 | Two eGFR labels and units | Treat both as eGFR in mL/min/{1.73_m2} only after review. Until then keep the two labels as separate tests |
| S15 | Extreme `DISPENSES` | Flag values above 400. Do not use dispenses or total cost as a measure of exposure without review |
| S16 | Look-alike patients | Never merge on demographics. `Id` is the only patient key |
| S17 | ECG payloads | Leave them out of the research tables |
| S18 | Reading the files | Load every column as text with automatic null detection off, so that ZIP codes, long SNOMED codes and `null` survive |
| S19 | Identifiers | Drop direct identifiers, replace patient and encounter IDs with keyed pseudonyms, and publish age bands, not dates |

## 12. Not verified, and how checks were made

- Whether RxNorm, SNOMED and LOINC codes match their official descriptions. Codes were compared only within these files.
- The time zone and the reason for look-alike patients. Both are inferred, as explained above.
- The content of the 1,070 ECG images that were not viewed.
- Main counts for duplicates, orphans, stop before start, HbA1c and total protein were confirmed twice, with DuckDB and with plain Python. Other numbers come from one DuckDB query each.
- Clinical plausibility limits, which are general engineering judgement and not a medical review.

## Appendix A. Drug names

Row counts are withheld when fewer than 10 patients have the drug. All 164 distinct names, sorted alphabetically without regard to case.

| Drug name as delivered | RxNorm | Rows |
|---|---|---:|
| `0.25 ML Leuprolide Acetate 30 MG/ML Prefilled Syringe` | 752899 | 350 |
| `1 ML DOCEtaxel 20 MG/ML Injection` | 1860480 | 350 |
| `1 ML Epinephrine 1 MG/ML Injection` | 1660014 | 69 |
| `1 ML Epoetin Alfa 4000 UNT/ML Injection [Epogen]` | 205923 | 21,331 |
| `1 ML heparin sodium  porcine 5000 UNT/ML Injection` | 1659263 | 10 |
| `1 ML medroxyPROGESTERone acetate 150 MG/ML Injection` | 1000126 | 55 |
| `1 ML medroxyprogesterone acetate 150 MG/ML Injection` | 1000126 | 160 |
| `1 ML Morphine Sulfate 5 MG/ML Injection` | 1732136 | 10 |
| `10 ML Alfentanil 0.5 MG/ML Injection` | 1723208 | withheld |
| `10 ML Doxorubicin Hydrochloride 2 MG/ML Injection` | 1790099 | withheld |
| `10 ML Fentanyl 0.05 MG/ML Injection` | 1735006 | withheld |
| `10 ML Furosemide 10 MG/ML Injection` | 1719286 | 319 |
| `10 ML oxaliplatin 5 MG/ML Injection` | 1736776 | 164 |
| `100 ML Epirubicin Hydrochloride 2 MG/ML Injection` | 1732186 | withheld |
| `100 ML Propofol 10 MG/ML Injection` | 1808217 | 10 |
| `100 ML zoledronic acid 0.04 MG/ML Injection` | 1114085 | withheld |
| `12 HR Cefaclor 500 MG Extended Release Oral Tablet` | 309043 | withheld |
| `120 ACTUAT Fluticasone propionate 0.044 MG/ACTUAT Metered Dose Inhaler` | 895994 | 7,359 |
| `168 HR Ethinyl Estradiol 0.00146 MG/HR / norelgestromin 0.00625 MG/HR Transdermal System` | 1534809 | 43 |
| `2 ML Ondansetron 2 MG/ML Injection` | 1740467 | 20 |
| `20 ML Ciprofloxacin 10 MG/ML Injection` | 1665227 | withheld |
| `24 HR Donepezil hydrochloride 10 MG / Memantine hydrochloride 28 MG Extended Release Oral Capsule` | 1599803 | 67 |
| `24 HR Metformin hydrochloride 500 MG Extended Release Oral Tablet` | 860975 | 28,065 |
| `24hr nicotine transdermal patch` | 198031 | 133 |
| `3 ML Amiodarone hydrocholoride 50 MG/ML Prefilled Syringe` | 834357 | 64 |
| `3 ML liraglutide 6 MG/ML Pen Injector` | 897122 | withheld |
| `5 ML fulvestrant 50 MG/ML Prefilled Syringe` | 727762 | withheld |
| `5 ML hyaluronidase-oysk 2000 UNT/ML / trastuzumab 120 MG/ML Injection` | 2119714 | withheld |
| `5 ML SUFentanil 0.05 MG/ML Injection` | 1809104 | withheld |
| `60 ACTUAT Fluticasone propionate 0.25 MG/ACTUAT / salmeterol 0.05 MG/ACTUAT Dry Powder Inhaler` | 896209 | 4,812 |
| `Abuse-Deterrent 12 HR Oxycodone Hydrochloride 15 MG Extended Release Oral Tablet` | 1860154 | 305 |
| `Acetaminophen 160 MG Chewable Tablet` | 313820 | 28 |
| `Acetaminophen 21.7 MG/ML / Dextromethorphan Hydrobromide 1 MG/ML / doxylamine succinate 0.417 MG/ML Oral Solution` | 1043400 | 421 |
| `Acetaminophen 300 MG / HYDROcodone Bitartrate 5 MG Oral Tablet` | 856987 | 325 |
| `Acetaminophen 325 MG / HYDROcodone Bitartrate 7.5 MG Oral Tablet` | 857005 | 239 |
| `Acetaminophen 325 MG / oxyCODONE Hydrochloride 2.5 MG Oral Tablet` | 1049635 | withheld |
| `Acetaminophen 325 MG / Oxycodone Hydrochloride 5 MG Oral Tablet` | 1049221 | 316 |
| `Acetaminophen 325 MG / oxyCODONE Hydrochloride 5 MG Oral Tablet` | 1049221 | 344 |
| `Acetaminophen 325 MG Oral Tablet` | 313782 | 2,258 |
| `Acetaminophen/Hydrocodone` | 856980 | 36 |
| `Alendronic acid 10 MG Oral Tablet` | 904419 | 374 |
| `Allopurinol 100 MG Oral Tablet` | 197319 | 47 |
| `Alteplase 100 MG Injection` | 1804799 | 539 |
| `amLODIPine 2.5 MG Oral Tablet` | 308136 | 39,819 |
| `Amlodipine 5 MG Oral Tablet` | 197361 | 9,093 |
| `Amoxicillin 250 MG / Clavulanate 125 MG Oral Tablet` | 562251 | 832 |
| `Amoxicillin 250 MG Oral Capsule` | 308182 | withheld |
| `Amoxicillin 500 MG Oral Tablet` | 308192 | 101 |
| `Ampicillin 100 MG/ML Injectable Solution` | 789980 | withheld |
| `Aspirin 81 MG Oral Tablet` | 243670 | 174 |
| `Astemizole 10 MG Oral Tablet` | 197378 | 21 |
| `atomoxetine 100 MG Oral Capsule` | 608139 | withheld |
| `Atorvastatin 80 MG Oral Tablet` | 259255 | 129 |
| `Atropine Sulfate 1 MG/ML Injectable Solution` | 1190795 | 69 |
| `Calcium Carbonate 1250 MG / Cholecalciferol 1000 UNT / Vitamin K 0.4 MG Chewable Tablet` | 1362805 | 382 |
| `Camila 28 Day Pack` | 748962 | 154 |
| `canagliflozin 100 MG Oral Tablet` | 1373463 | withheld |
| `Captopril 25 MG Oral Tablet` | 833036 | 175 |
| `Carbamazepine[Tegretol]` | 308971 | 62 |
| `carvedilol 25 MG Oral Tablet` | 200033 | 988 |
| `Cefaclor 250 MG Oral Capsule` | 309045 | withheld |
| `Cefuroxime 250 MG Oral Tablet` | 309097 | 36 |
| `cetirizine hydrochloride 10 MG Oral Tablet` | 1014678 | withheld |
| `cetirizine hydrochloride 5 MG Oral Tablet` | 1014676 | withheld |
| `Chlorpheniramine Maleate 2 MG/ML Oral Solution` | 477045 | 38 |
| `Chlorpheniramine Maleate 4 MG Oral Tablet` | 1363309 | withheld |
| `Cisplatin 50 MG Injection` | 1736854 | 6,156 |
| `clonazePAM 0.25 MG Oral Tablet` | 204892 | 52 |
| `Clopidogrel 75 MG Oral Tablet` | 309362 | 8,551 |
| `Colchicine 0.6 MG Oral Tablet` | 197541 | 15 |
| `Cyclophosphamide 1000 MG Injection` | 1734919 | withheld |
| `cycloSPORINE  modified 100 MG Oral Capsule` | 241834 | withheld |
| `desflurane 1000 MG/ML Inhalation Solution` | 562366 | withheld |
| `Diazepam 5 MG Oral Tablet` | 197591 | 54 |
| `Diazepam 5 MG/ML Injectable Solution` | 309845 | withheld |
| `Digoxin 0.125 MG Oral Tablet` | 197604 | 11,181 |
| `diphenhydrAMINE Hydrochloride 25 MG Oral Tablet` | 1049630 | 72 |
| `Donepezil hydrochloride 10 MG Oral Tablet` | 997223 | 71 |
| `Donepezil hydrochloride 23 MG Oral Tablet` | 1100184 | 105 |
| `Doxycycline Monohydrate 100 MG Oral Tablet` | 1650142 | withheld |
| `Doxycycline Monohydrate 50 MG Oral Tablet` | 1652673 | withheld |
| `duloxetine 20 MG Delayed Release Oral Capsule` | 596926 | 23 |
| `Errin 28 Day Pack` | 831533 | 120 |
| `Estrostep Fe 28 Day Pack` | 1359133 | withheld |
| `Etonogestrel 68 MG Drug Implant` | 389221 | 138 |
| `Etoposide 100 MG Injection` | 1734340 | 1,145 |
| `exemestane 25 MG Oral Tablet` | 310261 | withheld |
| `ferrous sulfate 325 MG Oral Tablet` | 310325 | 206 |
| `Fexofenadine hydrochloride 30 MG Oral Tablet` | 997488 | 22 |
| `Fexofenadine hydrochloride 60 MG Oral Tablet` | 997501 | withheld |
| `FLUoxetine 20 MG Oral Capsule` | 310385 | 27 |
| `Furosemide 40 MG Oral Tablet` | 313988 | 2,150 |
| `Galantamine 4 MG Oral Tablet` | 310436 | 267 |
| `Hydrochlorothiazide 25 MG Oral Tablet` | 310798 | 41,477 |
| `Hydrocortisone 10 MG/ML Topical Cream` | 106258 | 102 |
| `Ibuprofen 100 MG Oral Tablet` | 198405 | 13 |
| `Ibuprofen 200 MG Oral Tablet` | 310965 | 790 |
| `insulin human  isophane 70 UNT/ML / Regular Insulin  Human 30 UNT/ML Injectable Suspension [Humulin]` | 106892 | 42,284 |
| `Insulin Lispro 100 UNT/ML Injectable Solution [Humalog]` | 865098 | withheld |
| `Isoflurane 999 MG/ML Inhalant Solution` | 542347 | withheld |
| `Jolivette 28 Day Pack` | 757594 | 203 |
| `Kyleena 19.5 MG Intrauterine System` | 1856546 | 30 |
| `letrozole 2.5 MG Oral Tablet` | 200064 | withheld |
| `Leucovorin 100 MG Injection` | 1803932 | 164 |
| `Levonorgestrel 0.00354 MG/HR Drug Implant` | 1366343 | withheld |
| `Levora 0.15/30 28 Day Pack` | 748879 | 128 |
| `Levothyroxine Sodium 0.075 MG Oral Tablet` | 966222 | 50 |
| `Liletta 52 MG Intrauterine System` | 1605257 | 26 |
| `lisinopril 10 MG Oral Tablet` | 314076 | 51,133 |
| `lisinopril 20 MG Oral Tablet` | 314077 | 782 |
| `Loratadine 10 MG Oral Tablet` | 311372 | withheld |
| `Loratadine 5 MG Chewable Tablet` | 665078 | 26 |
| `losartan potassium 50 MG Oral Tablet` | 979492 | 758 |
| `Memantine hydrochloride 2 MG/ML Oral Solution` | 996740 | 144 |
| `Meperidine Hydrochloride 50 MG Oral Tablet` | 861467 | 282 |
| `Mestranol / Norethynodrel [Enovid]` | 235389 | 78 |
| `Methotrexate 2.5 MG Oral Tablet` | 105585 | withheld |
| `Methylphenidate Hydrochloride 20 MG Oral Tablet` | 1091392 | withheld |
| `Midazolam 1 MG/ML Injectable Solution` | 311700 | withheld |
| `Milnacipran hydrochloride 100 MG Oral Tablet` | 833135 | 21 |
| `Mirena 52 MG Intrauterine System` | 807283 | 109 |
| `Naproxen 500 MG Oral Tablet` | 198014 | 80 |
| `Naproxen sodium 220 MG Oral Tablet` | 849574 | 1,140 |
| `Natazia 28 Day Pack` | 978950 | 137 |
| `NDA020503 200 ACTUAT Albuterol 0.09 MG/ACTUAT Metered Dose Inhaler` | 2123111 | 7,359 |
| `NDA020800 0.3 ML Epinephrine 1 MG/ML Auto-Injector` | 1870230 | 84 |
| `neratinib 40 MG Oral Tablet` | 1940648 | withheld |
| `NITROFURANTOIN  MACROCRYSTALS 50 MG Oral Capsule` | 311995 | 15 |
| `Nitrofurantoin 5 MG/ML Oral Suspension` | 311989 | 104 |
| `Nitroglycerin 0.4 MG/ACTUAT Mucosal Spray` | 705129 | 12,790 |
| `Norinyl 1+50 28 Day Pack` | 749882 | 27 |
| `NuvaRing 0.12/0.015 MG per 24HR 21 Day Vaginal Ring` | 1367439 | 77 |
| `Ortho Tri-Cyclen 28 Day Pack` | 749785 | 26 |
| `PACLitaxel 100 MG Injection` | 583214 | 5,011 |
| `Paclitaxel 100 MG Injection` | 583214 | 148 |
| `palbociclib 100 MG Oral Capsule` | 1601380 | withheld |
| `Pancreatin 600 MG Oral Tablet` | 198767 | withheld |
| `Penicillin G 375 MG/ML Injectable Solution` | 105078 | withheld |
| `Penicillin V Potassium 250 MG Oral Tablet` | 834061 | 37 |
| `Penicillin V Potassium 500 MG Oral Tablet` | 834102 | 304 |
| `Phenazopyridine hydrochloride 100 MG Oral Tablet` | 1094107 | 104 |
| `Piperacillin 4000 MG / tazobactam 500 MG Injection` | 1659149 | 10 |
| `predniSONE 20 MG Oral Tablet` | 312615 | withheld |
| `predniSONE 5 MG Oral Tablet` | 312617 | 13 |
| `pregabalin 100 MG Oral Capsule` | 483438 | 27 |
| `Pulmozyme (Dornase Alfa)` | 205532 | withheld |
| `remifentanil 2 MG Injection` | 1729584 | withheld |
| `ribociclib 200 MG Oral Tablet` | 1873983 | withheld |
| `Rocuronium bromide 10 MG/ML Injectable Solution` | 1234995 | 10 |
| `sacubitril 97 MG / valsartan 103 MG Oral Tablet` | 1656354 | 295 |
| `Seasonique 91 Day Pack` | 749762 | 123 |
| `Sertraline 100 MG Oral Tablet` | 312938 | 52 |
| `Simvastatin 10 MG Oral Tablet` | 314231 | 20,631 |
| `Simvastatin 20 MG Oral Tablet` | 312961 | 9,909 |
| `Sodium Chloride 9 MG/ML Injectable Solution` | 313002 | 10 |
| `Tacrine 10 MG Oral Capsule` | 313185 | 47 |
| `Tamoxifen 10 MG Oral Tablet` | 198240 | 26 |
| `Terfenadine 60 MG Oral Tablet` | 141918 | withheld |
| `Trinessa 28 Day Pack` | 751905 | 122 |
| `Verapamil Hydrochloride 40 MG` | 897718 | 10,821 |
| `Verzenio 100 MG Oral Tablet` | 1946840 | 12 |
| `Vitamin B 12 5 MG/ML Injectable Solution` | 2001499 | 226 |
| `Warfarin Sodium 5 MG Oral Tablet` | 855332 | 11,181 |
| `Yaz 28 Day Pack` | 748856 | 130 |
## Appendix B. Observation codes

One line per code and unit. The description shown is the most frequent one. For numeric values the table gives the 5th percentile, the median and the 95th percentile, because a minimum or maximum is the result of one person. Rows of fewer than 10 patients are withheld.

| Code | Description | Unit | Rows | 5% / median / 95% |
|---|---|---|---:|---:|
| 10230-1 | Left ventricular Ejection fraction | `%` | 1,652 | 14.4 / 48.6 / 94.9 |
| 10480-2 | Estrogen+Progesterone receptor Ag [Presence] in Tissue by Immune stain | blank | 21 | text |
| 10834-0 | Globulin [Mass/volume] in Serum by calculation | `g/L` | 12,773 | 2.1 / 2.7 / 3.4 |
| 10834-0 | Globulin | `g/dL` | 10 | 2.4 / 3.3 / 3.9 |
| 14959-1 | Microalbumin Creatinine Ratio | `mg/g` | 17,164 | 5.6 / 104.0 / 397.0 |
| 1742-6 | Alanine aminotransferase [Enzymatic activity/volume] in Serum or Plasma | `U/L` | 14,574 | 16.5 / 37.9 / 57.7 |
| 1742-6 | ALT (Elevated) | `[iU]/L` | 10 | 105.3 / 144.1 / 197.0 |
| 1751-7 | Albumin [Mass/volume] in Serum or Plasma | `g/dL` | 14,584 | 3.6 / 4.5 / 5.4 |
| 17861-6 | Calcium [Mass/volume] in Serum or Plasma | `mg/dL` | 1,811 | 8.6 / 9.4 / 10.1 |
| 18262-6 | Low Density Lipoprotein Cholesterol | `mg/dL` | 34,858 | 67.5 / 99.4 / 149.0 |
| 19123-9 | Magnesium [Mass/volume] in Serum or Plasma | `mg/dL` | 1,801 | 1.6 / 1.9 / 2.3 |
| 1920-8 | Aspartate aminotransferase [Enzymatic activity/volume] in Serum or Plasma | `U/L` | 14,574 | 7.1 / 22.7 / 38.3 |
| 1920-8 | AST (Elevated) | `[iU]/L` | 10 | 103.5 / 125.9 / 183.5 |
| 1975-2 | Bilirubin.total [Mass/volume] in Serum or Plasma | `mg/dL` | 14,574 | 0.2 / 0.7 / 1.1 |
| 19926-5 | FEV1/FVC | `%` | 2,004 | 11.6 / 25.7 / 73.3 |
| 2028-9 | Carbon dioxide  total [Moles/volume] in Serum or Plasma | `mmol/L` | 1,811 | 20.4 / 24.5 / 28.5 |
| 20454-5 | Protein [Presence] in Urine by Test strip | `{nominal}` | 4,733 | text |
| 20505-4 | Bilirubin.total [Mass/volume] in Urine by Test strip | `mg/dL` | 4,733 | 0.3 / 0.8 / 1.4 |
| 20565-8 | Carbon Dioxide | `mmol/L` | 43,577 | 20.4 / 24.5 / 28.6 |
| 20570-8 | Hematocrit [Volume Fraction] of Blood | `%` | 280 | 25.8 / 33.5 / 35.8 |
| 2069-3 | Chloride | `mmol/L` | 43,577 | 101.5 / 106.1 / 110.5 |
| 2075-0 | Chloride [Moles/volume] in Serum or Plasma | `mmol/L` | 1,811 | 101.5 / 106.1 / 110.5 |
| 2085-9 | High Density Lipoprotein Cholesterol | `mg/dL` | 34,858 | 37.4 / 63.1 / 78.3 |
| 2093-3 | Total Cholesterol | `mg/dL` | 34,858 | 160.9 / 187.6 / 234.1 |
| 21000-5 | Erythrocyte distribution width [Entitic volume] by Automated count | `fL` | 9,684 | 39.4 / 42.5 / 45.7 |
| 2160-0 | Creatinine [Mass/volume] in Serum or Plasma | `mg/dL` | 1,811 | 0.5 / 0.8 / 2.6 |
| 21905-5 | Primary tumor.clinical [Class] Cancer | blank | 46 | text |
| 21906-3 | Regional lymph nodes.clinical [Class] Cancer | blank | 46 | text |
| 21907-1 | Distant metastases.clinical [Class] Cancer | blank | 46 | text |
| 21908-9 | Stage group.clinical Cancer | blank | 86 | text |
| 21924-6 | Tumor marker Cancer | blank | withheld | withheld |
| 2276-4 | Ferritin [Mass/volume] in Serum or Plasma | `ug/L` | 1,801 | 37.3 / 91.3 / 143.9 |
| 2339-0 | Glucose | `mg/dL` | 43,577 | 66.4 / 87.8 / 121.2 |
| 2345-7 | Glucose [Mass/volume] in Serum or Plasma | `mg/dL` | 1,811 | 65.5 / 82.8 / 104.1 |
| 2498-4 | Iron [Mass/volume] in Serum or Plasma | `ug/dL` | 1,801 | 42.2 / 100.3 / 160.0 |
| 2500-7 | Iron binding capacity [Mass/volume] in Serum or Plasma | `ug/dL` | 1,801 | 261.3 / 348.7 / 439.2 |
| 2502-3 | Iron saturation [Mass Fraction] in Serum or Plasma | `%` | 1,801 | 17.3 / 35.3 / 53.1 |
| 2514-8 | Ketones [Presence] in Urine by Test strip | `{nominal}` | 4,733 | text |
| 25428-4 | Glucose [Presence] in Urine by Test strip | `{nominal}` | 4,733 | text |
| 2571-8 | Triglycerides | `mg/dL` | 34,858 | 103.9 / 139.0 / 195.1 |
| 26453-1 | Red Blood Cell | `10*6/uL` | 10 | 4.5 / 5.1 / 5.7 |
| 26464-8 | White Blood Cell (Elevated) | `K/uL` | 10 | 12.0 / 12.9 / 14.1 |
| 26515-7 | Platelet Count | `K/uL` | 10 | 157.9 / 211.8 / 376.9 |
| 2708-6 | Oxygen saturation in Arterial blood | `%` | 1,485 | 75.0 / 81.0 / 88.0 |
| 2823-3 | Potassium [Moles/volume] in Serum or Plasma | `mmol/L` | 1,811 | 3.8 / 4.5 / 5.1 |
| 28245-9 | Abuse Status [OMAHA] | `{nominal}` | 204 | text |
| 2857-1 | Prostate specific Ag [Mass/volume] in Serum or Plasma | `ng/mL` | 1,493 | 0.7 / 2.7 / 7.0 |
| 2885-2 | Protein [Mass/volume] in Serum or Plasma | `g/dL` | 14,584 | 7.0 / 68.6 / 78.9 |
| 29303009 | Electrocardiographic procedure | blank | 2,144 | text |
| 29463-7 | Body Weight | `kg` | 48,226 | 61.0 / 82.6 / 102.1 |
| 2947-0 | Sodium | `mmol/L` | 43,577 | 136.4 / 140.0 / 143.6 |
| 2951-2 | Sodium [Moles/volume] in Serum or Plasma | `mmol/L` | 1,811 | 136.4 / 140.0 / 143.6 |
| 3016-3 | Thyrotropin [Units/volume] in Serum or Plasma | `m[IU]/L` | withheld | withheld |
| 3024-7 | Thyroxine (T4) free [Mass/volume] in Serum or Plasma | `ng/dl` | withheld | withheld |
| 30385-9 | RBC Distribution Width | `%` | 10 | 11.9 / 13.0 / 14.4 |
| 30428-7 | MCV | `fL` | 10 | 81.9 / 90.2 / 95.3 |
| 3094-0 | Urea nitrogen [Mass/volume] in Serum or Plasma | `mg/dL` | 1,811 | 7.7 / 13.3 / 19.3 |
| 32167-9 | Clarity of Urine | `{nominal}` | 4,733 | text |
| 32207-3 | Platelet distribution width [Entitic volume] in Blood by Automated count | `fL` | 9,684 | 168.1 / 337.2 / 501.3 |
| 32465-7 | Physical findings of Prostate | `{nominal}` | 1,493 | text |
| 32623-1 | Platelet mean volume [Entitic volume] in Blood by Automated count | `fL` | 9,684 | 9.5 / 10.8 / 12.2 |
| 33037-3 | Anion Gap | `mmol/L` | 10 | 2.8 / 10.2 / 13.1 |
| 33728-7 | Size.maximum dimension in Tumor | `cm` | 46 | 0.3 / 2.1 / 4.8 |
| 33756-8 | Polyp size greatest dimension by CAP cancer protocols | `mm` | 377 | 2.3 / 4.8 / 16.9 |
| 33762-6 | NT-proBNP | `pg/mL` | 1,801 | 292.5 / 1112.8 / 1900.0 |
| 33914-3 | Estimated Glomerular Filtration Rate | `mL/min/{1.73_m2}` | 17,164 | 10.6 / 25.3 / 110.6 |
| 33914-3 | Glomerular filtration rate/1.73 sq M.predicted | `mL/min` | 14,640 | 7.6 / 71.0 / 120.6 |
| 38265-5 | DXA [T-score] Bone density | `{T-score}` | 760 | -3.5 / -0.2 / 0.4 |
| 38483-4 | Creatinine | `mg/dL` | 43,577 | 0.5 / 2.5 / 4.8 |
| 39156-5 | Body Mass Index | `kg/m2` | 46,076 | 23.2 / 28.0 / 30.7 |
| 417181009 | Estrogen+Progesterone receptor Ag [Presence] in Tissue by Immune stain | blank | withheld | withheld |
| 42719-5 | Total Bilirubin (Elevated) | `mg/dL` | 10 | 1.3 / 2.0 / 2.4 |
| 44667-4 | Site of distant metastasis in Breast tumor | blank | 40 | text |
| 4544-3 | Hematocrit [Volume Fraction] of Blood by Automated count | `%` | 11,233 | 34.5 / 42.2 / 49.3 |
| 4548-4 | Hemoglobin A1c/Hemoglobin.total in Blood | `%` | 31,234 | 2.4 / 5.4 / 6.4 |
| 46240-8 | History of Hospitalizations+Outpatient visits | `{count}` | 204 | 0.8 / 6.0 / 9.7 |
| 46288-7 | US Guidance for biopsy of Prostate | `{nominal}` | 316 | text |
| 49765-1 | Calcium | `mg/dL` | 43,577 | 8.6 / 9.3 / 10.1 |
| 55277-8 | HIV status | `{nominal}` | 204 | text |
| 5767-9 | Appearance of Urine | `{nominal}` | 9,466 | text |
| 5770-3 | Bilirubin.total [Presence] in Urine by Test strip | `{nominal}` | 4,733 | text |
| 5778-6 | Color of Urine | `{nominal}` | 4,733 | text |
| 57905-2 | Hemoglobin.gastrointestinal [Presence] in Stool by Immunologic method | `ng/mL` | 377 | 1.3 / 13.4 / 360.0 |
| 5792-7 | Glucose [Mass/volume] in Urine by Test strip | `mg/dL` | 4,733 | 0.6 / 1.5 / 2.4 |
| 5794-3 | Hemoglobin [Presence] in Urine by Test strip | `{nominal}` | 4,733 | text |
| 5797-6 | Ketones [Mass/volume] in Urine by Test strip | `mg/dL` | 4,733 | 1.0 / 10.2 / 19.1 |
| 5799-2 | Leukocyte esterase [Presence] in Urine by Test strip | `{nominal}` | 4,733 | text |
| 5802-4 | Nitrite [Presence] in Urine by Test strip | `{nominal}` | 4,733 | text |
| 5803-2 | pH of Urine by Test strip | `pH` | 4,733 | 5.1 / 6.0 / 6.9 |
| 5804-0 | Protein [Mass/volume] in Urine by Test strip | `mg/dL` | 4,733 | 258.1 / 347.1 / 439.3 |
| 5811-5 | Specific gravity of Urine by Test strip | `{nominal}` | 4,733 | 1.0 / 1.0 / 1.0 |
| 59557-9 | Treatment status Cancer | blank | 42 | text |
| 59576-9 | Body mass index (BMI) [Percentile] Per age and gender | `%` | 2,068 | 7.8 / 63.5 / 97.0 |
| 6075-6 | Cladosporium herbarum IgE Ab in Serum | `kU/L` | 92 | 0.0 / 0.2 / 85.9 |
| 6082-2 | Codfish IgE Ab in Serum | `kU/L` | 92 | 0.0 / 0.2 / 52.6 |
| 6085-5 | Common Ragweed IgE Ab in Serum | `kU/L` | 92 | 0.0 / 0.2 / 80.9 |
| 6095-4 | American house dust mite IgE Ab in Serum | `kU/L` | 92 | 0.0 / 0.2 / 64.8 |
| 6106-9 | Egg white IgE Ab in Serum | `kU/L` | 92 | 0.0 / 0.2 / 56.8 |
| 6158-0 | Latex IgE Ab in Serum | `kU/L` | 92 | 0.0 / 0.2 / 32.1 |
| 6189-5 | White oak IgE Ab in Serum | `kU/L` | 92 | 0.0 / 0.2 / 39.7 |
| 6206-7 | Peanut IgE Ab in Serum | `kU/L` | 92 | 0.0 / 0.2 / 62.8 |
| 6246-3 | Shrimp IgE Ab in Serum | `kU/L` | 92 | 0.0 / 0.2 / 84.8 |
| 6248-9 | Soybean IgE Ab in Serum | `kU/L` | 92 | 0.1 / 0.2 / 0.3 |
| 6273-7 | Walnut IgE Ab in Serum | `kU/L` | 92 | 0.0 / 0.2 / 0.3 |
| 6276-0 | Wheat IgE Ab in Serum | `kU/L` | 92 | 0.0 / 0.2 / 0.3 |
| 6298-4 | Potassium | `mmol/L` | 43,577 | 3.8 / 4.5 / 5.1 |
| 6299-2 | Urea Nitrogen | `mg/dL` | 43,577 | 7.7 / 13.5 / 19.4 |
| 63513-6 | Are you covered by health insurance or some other kind of health care plan [PhenX] | `{nominal}` | 204 | text |
| 66519-0 | Percentage area affected by eczema Head and Neck | `%` | withheld | withheld |
| 66524-0 | Percentage area affected by eczema Upper extremitiy - bilateral | `%` | withheld | withheld |
| 66529-9 | Percentage area affected by eczema Trunk | `%` | withheld | withheld |
| 66534-9 | Percentage area affected by eczema Lower extremitiy - bilateral | `%` | withheld | withheld |
| 6690-2 | Leukocytes [#/volume] in Blood by Automated count | `10*3/uL` | 11,485 | 1.4 / 5.8 / 10.1 |
| 6768-6 | Alkaline phosphatase [Enzymatic activity/volume] in Serum or Plasma | `U/L` | 14,574 | 27.1 / 80.0 / 132.8 |
| 6768-6 | Alkaline Phosphatase | `[iU]/L` | 10 | 36.6 / 71.0 / 95.6 |
| 6833-8 | Cat dander IgE Ab in Serum | `kU/L` | 92 | 0.0 / 0.2 / 73.1 |
| 6844-5 | Honey bee IgE Ab in Serum | `kU/L` | 92 | 0.0 / 0.2 / 78.9 |
| 69453-9 | Cause of Death [US Standard Certificate of Death] | `null` | 1,539 | text |
| 718-7 | Hemoglobin [Mass/volume] in Blood | `g/dL` | 11,513 | 11.5 / 14.5 / 17.2 |
| 71802-3 | Housing status | `{nominal}` | 204 | text |
| 71970-8 | PROMIS-10 Global Mental Health (GMH) score | `units` | withheld | withheld |
| 71972-4 | PROMIS-10 Global Physical Health (GPH) score | `units` | withheld | withheld |
| 72106-8 | Total score [MMSE] | `{score}` | 1,617 | 1.3 / 12.7 / 23.6 |
| 72166-2 | Tobacco smoking status NHIS | blank | 46,425 | text |
| 72514-3 | Pain severity - 0-10 verbal numeric rating [Score] - Reported | `{score}` | 73,397 | 0.0 / 3.0 / 6.0 |
| 7258-7 | Cow milk IgE Ab in Serum | `kU/L` | 92 | 0.0 / 0.2 / 45.8 |
| 74006-8 | Weight difference [Mass difference] --pre dialysis - post dialysis | `kg` | 22,504 | 1.2 / 3.0 / 4.8 |
| 75325-1 | Symptom | blank | 1,938 | text |
| 75443-2 | Mental health Outpatient Note | `{nominal}` | withheld | withheld |
| 76690-7 | Sexual orientation | `{nominal}` | 204 | text |
| 77606-2 | Weight-for-length Per age and sex | `%` | 476 | 6.8 / 64.8 / 95.5 |
| 777-3 | Platelets [#/volume] in Blood by Automated count | `10*3/uL` | 11,485 | 164.4 / 296.5 / 434.0 |
| 785-6 | MCH [Entitic mass] by Automated count | `pg` | 11,485 | 27.2 / 29.9 / 32.7 |
| 786-4 | MCHC [Mass/volume] by Automated count | `g/dL` | 11,485 | 32.8 / 34.4 / 35.8 |
| 787-2 | MCV [Entitic volume] by Automated count | `fL` | 11,485 | 80.6 / 87.5 / 94.5 |
| 788-0 | Erythrocyte distribution width [Ratio] by Automated count | `%` | 1,801 | 12.4 / 13.8 / 15.3 |
| 789-8 | Erythrocytes [#/volume] in Blood by Automated count | `10*6/uL` | 11,485 | 4.0 / 4.7 / 5.5 |
| 80271-0 | Physical findings of Abdomen by Palpation | blank | 10 | text |
| 8302-2 | Body Height | `cm` | 46,425 | 154.5 / 170.9 / 186.4 |
| 8310-5 | Body temperature | `Cel` | 2,582 | 37.0 / 37.5 / 38.7 |
| 84215-3 | Mental health Telehealth Note | `{nominal}` | withheld | withheld |
| 8462-4 | Diastolic Blood Pressure | `mm[Hg]` | 54,439 | 44.0 / 82.0 / 87.0 |
| 8480-6 | Systolic Blood Pressure | `mm[Hg]` | 54,439 | 117.0 / 152.0 / 171.0 |
| 85318-4 | HER2 [Presence] in Breast cancer specimen by FISH | `ratio` | 46 | text |
| 85319-2 | HER2 [Presence] in Breast cancer specimen by Immune stain | blank | 46 | text |
| 85337-4 | Estrogen receptor Ag [Presence] in Breast cancer specimen by Immune stain | blank | 46 | text |
| 85339-0 | Progesterone receptor Ag [Presence] in Breast cancer specimen by Immune stain | blank | 46 | text |
| 85343-2 | Lymph nodes with macrometastases [#] in Cancer specimen by Light microscopy | `{#}` | 15 | 5.6 / 12.4 / 22.6 |
| 85344-0 | Lymph nodes with micrometastases [#] in Cancer specimen by Light microscopy | `{#}` | 11 | 1.2 / 1.5 / 2.7 |
| 85352-3 | Lymph nodes with isolated tumor cells [#] in Cancer specimen by Light microscopy | `{#}` | 20 | 0.0 / 0.0 / 0.0 |
| 88020-3 | Functional capacity NYHA | blank | 323 | text |
| 88021-1 | Objective assessment of cardiovascular disease NYHA | blank | 323 | text |
| 88040-1 | Response to cancer treatment | blank | 193 | text |
| 8867-4 | Heart rate | `/min` | 46,425 | 62.0 / 80.0 / 98.0 |
| 89579-7 | Troponin I.cardiac [Mass/volume] in Serum or Plasma by High sensitivity method | `pg/mL` | 1,801 | 0.0 / 0.0 / 0.0 |
| 9279-1 | Respiratory rate | `/min` | 46,425 | 12.0 / 14.0 / 16.0 |
| 9843-4 | Head Occipital-frontal circumference | `cm` | 476 | 35.2 / 45.7 / 50.4 |
| DALY | DALY | `a` | 23,177 | 0.0 / 1.7 / 21.6 |
| QALY | QALY | `a` | 23,177 | 15.9 / 54.2 / 91.7 |
| QOLS | QOLS | `{score}` | 23,177 | 0.5 / 0.9 / 1.0 |
