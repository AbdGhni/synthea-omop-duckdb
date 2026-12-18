# Synthea to OMOP CDM v5.4 with DuckDB

An ETL that converts synthetic patient records (Synthea) into tables shaped like the OMOP Common Data Model v5.4, maps source codes to standard concepts with the OHDSI vocabulary, and runs data quality checks modelled on the OHDSI Data Quality Dashboard. Once the data is downloaded, the ETL runs in about 3 seconds on a laptop.

Synthetic data only. No real patient data is used.

![Cohort demo](results/demo_cohort.png)

## What it does

1. Loads 1,171 synthetic patients (Synthea sample, CSV, April 2020) and the OHDSI vocabulary subset shipped with Eunomia (`Synthea27Nj`, CDM 5.4).
2. Maps each source code (SNOMED, RxNorm, LOINC) to its standard concept through `Maps to`.
3. Routes each record to the table of its standard concept's domain, as OMOP requires. A SNOMED code from Synthea's `procedures.csv` whose standard concept is a measurement goes to `MEASUREMENT`, not `PROCEDURE_OCCURRENCE`.
4. Builds `PERSON`, `DEATH`, `OBSERVATION_PERIOD`, `VISIT_OCCURRENCE`, `CONDITION_OCCURRENCE`, `PROCEDURE_OCCURRENCE`, `DRUG_EXPOSURE`, `MEASUREMENT`, `OBSERVATION`, `DEVICE_EXPOSURE`.
5. Runs 45 data quality checks (conformance, completeness, plausibility) and writes `results/dq_results.json`.
6. A Gradio demo shows the tables, the quality report and a cohort builder.

## Results

Row counts (`results/etl_summary.json`):

| Table | Rows |
|---|---|
| person | 1,171 |
| death | 171 |
| observation_period | 1,171 |
| visit_occurrence | 53,346 |
| condition_occurrence | 7,744 |
| procedure_occurrence | 27,862 |
| drug_exposure | 58,467 |
| measurement | 293,310 |
| observation | 14,138 |
| device_exposure | 0 (no Synthea code maps to a Device concept in this subset) |

Share of source records mapped to a standard concept:

| Source file | Records | Mapped |
|---|---|---|
| conditions | 8,376 | 96.2% |
| procedures | 34,981 | 95.6% |
| observations | 299,697 | 88.5% |
| medications | 42,989 | 81.7% |
| immunizations (CVX) | 15,478 | 0% |

Domain routing moved 21,081 records to a table other than the one their source file suggests (for example 6,899 procedure codes whose standard concept is a measurement, 13,249 LOINC observations whose standard concept is an observation).

Data quality (`results/dq_results.json`): 45 checks, 33 pass, 12 fail. 15 of the passing checks hold by construction (foreign keys come from inner joins; domain and standard-concept checks use the same field as the routing). They are kept as regression guards, not as evidence of quality. The failures are real findings:

| Check | Violations | Rate | Cause |
|---|---|---|---|
| Unmapped drug_exposure | 23,359 / 58,467 | 40.0% | CVX vaccine codes are absent from the vocabulary subset (15,478 rows); 5 RxNorm codes are absent too (7,881 rows) |
| Unmapped measurement | 34,574 / 293,310 | 11.8% | Synthea's DALY, QALY and QOLS have no LOINC code (30,363 rows); LOINC 33914-3, eGFR, is absent from the subset (4,210 rows); 1 SNOMED code sits in the LOINC file |
| Numeric measurement, unit not mapped | 36,982 / 278,277 | 13.3% | `{score}`, `U/L`, `mL/min/{1.73_m2}`, `kU/L`, `{nominal}` and a few others are absent from the UCUM subset |
| Unmapped procedure_occurrence | 1,540 / 27,862 | 5.5% | 13 SNOMED codes absent from the subset (CT chest, X-rays, childbirth...) |
| Records outside the observation period | 13 + 9 + 80 + 1 | <0.05% | Records dated after death, cut off by the death-capped observation period |
| Measurement > 30 days after death | 66 | 0.02% | Synthea generates a few records after death |
| Visit starting after death | 9 visits (9 persons) | 0.02% | Same Synthea behaviour |
| Drug end before start | 5 | 0.01% | Source data |
| Negative value (T-scores excluded) | 2 | <0.01% | Negative QALY values from Synthea |

Two lessons from building the checks. A first negative-value check flagged 57 DXA T-scores (LOINC 38265-5), which are negative by definition: plausibility rules need clinical knowledge. And casting Synthea's timestamps to dates depends on the machine's timezone unless the session is set to UTC; without it, about 4,650 visits moved by one day. The ETL now sets UTC and a test checks it.

## Run it

```bash
pip install -r requirements.txt
bash data/download.sh          # Synthea CSV + Eunomia vocabulary subset
python run_etl.py              # builds omop.duckdb
python dq/checks.py            # data quality report
pytest -q tests                # 22 integration tests
python demo/app.py             # demo on http://localhost:7861
```

Or open `notebooks/synthea_omop_colab.ipynb` in Google Colab: it clones the repo and runs everything (CPU is enough).

## Repository

```
etl/01_load.sql      raw CSV and vocabulary staging
etl/02_mapping.sql   source code -> standard concept, person and visit ids
etl/03_cdm.sql       CDM tables, domain routing, observation periods
run_etl.py           runs the SQL files in order
dq/checks.py         45 data quality checks
tests/test_etl.py    integration tests
demo/app.py          Gradio demo
```

## Limitations

- The tables follow the CDM v5.4 column names for the columns Synthea can fill, but they are created with `CREATE TABLE AS`, not the official DDL, and there is no `CDM_SOURCE`. The gender, race and type concepts are not in the vocabulary subset. So OHDSI tools (Achilles, the official DQD, ATLAS) have not been run on it.
- The vocabulary is the Eunomia subset (2,178 standard concepts), not a full Athena download. With the full vocabulary, CVX vaccines, the missing RxNorm and LOINC codes and the units would map. The mapping rates above describe this subset, not the ETL logic.
- Coded answers are kept as text: there is no `value_as_concept_id` (for example smoking status, LOINC 72166-2), and `OBSERVATION` has no unit or value source columns.
- `drug_exposure.quantity` is left empty: Synthea's DISPENSES counts fills, not units dispensed.
- Simplifications: one standard target per source code (no code had several here), one observation period per person from the first to the last record and capped at death, `urgentcare` mapped to Emergency Room Visit, type concept 32817 (EHR) everywhere, no `CARE_SITE`, `PROVIDER`, `COST` or era tables.
- Race `other` has no OMOP race concept and is stored as 0 (2 persons).
- The notebook's cohort uses a concept-name search for type 2 diabetes. A real cohort would use concept ids and their descendants from `CONCEPT_ANCESTOR`.
- This is a learning project. The OHDSI reference implementation is [ETL-Synthea](https://github.com/OHDSI/ETL-Synthea).

## Data sources

- Synthea sample data: https://synthetichealth.github.io/synthea-sample-data/ (synthetic patients from the Synthea generator, MITRE).
- OHDSI Eunomia datasets: https://github.com/OHDSI/EunomiaDatasets (Apache-2.0).

## Author

Abdullah Ghani, Data & AI engineering student at ECE Paris, apprentice Data & AI engineer at Danone Research.
