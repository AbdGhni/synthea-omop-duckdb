"""Data quality checks on the OMOP tables, grouped like the OHDSI Data Quality
Dashboard (Kahn framework): conformance, completeness, plausibility.

Each check returns the number of violating rows and the denominator. A check
fails when the violation rate is above its threshold.

Usage: python dq/checks.py --db omop.duckdb
"""
import argparse
import json
import pathlib

import duckdb

EVENT_TABLES = {
    "condition_occurrence": ("condition_concept_id", "condition_start_date", "Condition"),
    "procedure_occurrence": ("procedure_concept_id", "procedure_date", "Procedure"),
    "drug_exposure": ("drug_concept_id", "drug_exposure_start_date", "Drug"),
    "measurement": ("measurement_concept_id", "measurement_date", "Measurement"),
    "observation": ("observation_concept_id", "observation_date", "Observation"),
}


def checks():
    out = []
    for t, (cid, date, domain) in EVENT_TABLES.items():
        out += [
            dict(id=f"FK_PERSON_{t}", category="Conformance", table=t, threshold=0.0, by_construction=True,
                 description="person_id exists in PERSON",
                 num=f"SELECT count(*) FROM cdm.{t} x LEFT JOIN cdm.person p USING (person_id) WHERE p.person_id IS NULL",
                 den=f"SELECT count(*) FROM cdm.{t}"),
            dict(id=f"DOMAIN_{t}", category="Conformance", table=t, threshold=0.0, by_construction=True,
                 description=f"mapped concept belongs to the {domain} domain",
                 num=f"SELECT count(*) FROM cdm.{t} x JOIN vocab.concept c ON c.concept_id = x.{cid} "
                     f"WHERE x.{cid} <> 0 AND c.domain_id <> '{domain}'",
                 den=f"SELECT count(*) FROM cdm.{t} WHERE {cid} <> 0"),
            dict(id=f"STANDARD_{t}", category="Conformance", table=t, threshold=0.0, by_construction=True,
                 description="mapped concept is a standard concept",
                 num=f"SELECT count(*) FROM cdm.{t} x JOIN vocab.concept c ON c.concept_id = x.{cid} "
                     f"WHERE x.{cid} <> 0 AND coalesce(c.standard_concept, '') <> 'S'",
                 den=f"SELECT count(*) FROM cdm.{t} WHERE {cid} <> 0"),
            dict(id=f"UNMAPPED_{t}", category="Completeness", table=t, threshold=0.05,
                 description="records with concept_id = 0 (source code not mapped)",
                 num=f"SELECT count(*) FROM cdm.{t} WHERE {cid} = 0",
                 den=f"SELECT count(*) FROM cdm.{t}"),
            dict(id=f"BEFORE_BIRTH_{t}", category="Plausibility", table=t, threshold=0.0,
                 description="event date before date of birth",
                 num=f"SELECT count(*) FROM cdm.{t} x JOIN cdm.person p USING (person_id) "
                     f"WHERE x.{date} < CAST(p.birth_datetime AS DATE)",
                 den=f"SELECT count(*) FROM cdm.{t}"),
            dict(id=f"AFTER_DEATH_{t}", category="Plausibility", table=t, threshold=0.0,
                 description="event more than 30 days after death",
                 num=f"SELECT count(*) FROM cdm.{t} x JOIN cdm.death d USING (person_id) "
                     f"WHERE x.{date} > d.death_date + INTERVAL 30 DAY",
                 den=f"SELECT count(*) FROM cdm.{t}"),
            dict(id=f"OUTSIDE_OBS_PERIOD_{t}", category="Plausibility", table=t, threshold=0.0,
                 by_construction=False,
                 description="event date outside the person's observation period",
                 num=f"SELECT count(*) FROM cdm.{t} x JOIN cdm.observation_period o USING (person_id) "
                     f"WHERE x.{date} < o.observation_period_start_date OR x.{date} > o.observation_period_end_date",
                 den=f"SELECT count(*) FROM cdm.{t}"),
        ]
    out += [
        dict(id="PERSON_GENDER_UNKNOWN", category="Completeness", table="person", threshold=0.0,
             description="gender_concept_id = 0",
             num="SELECT count(*) FROM cdm.person WHERE gender_concept_id = 0",
             den="SELECT count(*) FROM cdm.person"),
        dict(id="PERSON_RACE_UNKNOWN", category="Completeness", table="person", threshold=0.05,
             description="race_concept_id = 0 (Synthea 'other' has no OMOP race concept)",
             num="SELECT count(*) FROM cdm.person WHERE race_concept_id = 0",
             den="SELECT count(*) FROM cdm.person"),
        dict(id="PERSON_NO_OBS_PERIOD", category="Completeness", table="person", threshold=0.0,
             description="person without an observation period",
             num="SELECT count(*) FROM cdm.person p LEFT JOIN cdm.observation_period o USING (person_id) "
                 "WHERE o.person_id IS NULL",
             den="SELECT count(*) FROM cdm.person"),
        dict(id="VISIT_START_AFTER_DEATH", category="Plausibility", table="visit_occurrence", threshold=0.0,
             description="visit starting after the death date",
             num="SELECT count(*) FROM cdm.visit_occurrence v JOIN cdm.death d USING (person_id) "
                 "WHERE v.visit_start_date > d.death_date",
             den="SELECT count(*) FROM cdm.visit_occurrence"),
        dict(id="OBS_PERIOD_AFTER_DEATH", category="Plausibility", table="observation_period", threshold=0.0,
             description="observation period ending after the death date",
             num="SELECT count(*) FROM cdm.observation_period o JOIN cdm.death d USING (person_id) "
                 "WHERE o.observation_period_end_date > d.death_date",
             den="SELECT count(*) FROM cdm.observation_period"),
        dict(id="VISIT_END_BEFORE_START", category="Plausibility", table="visit_occurrence", threshold=0.0,
             description="visit_end_date before visit_start_date",
             num="SELECT count(*) FROM cdm.visit_occurrence WHERE visit_end_date < visit_start_date",
             den="SELECT count(*) FROM cdm.visit_occurrence"),
        dict(id="DRUG_END_BEFORE_START", category="Plausibility", table="drug_exposure", threshold=0.0,
             description="drug_exposure_end_date before start date",
             num="SELECT count(*) FROM cdm.drug_exposure WHERE drug_exposure_end_date < drug_exposure_start_date",
             den="SELECT count(*) FROM cdm.drug_exposure"),
        dict(id="MEAS_NUMERIC_NO_UNIT", category="Completeness", table="measurement", threshold=0.10,
             description="numeric measurement with a source unit that did not map to UCUM",
             num="SELECT count(*) FROM cdm.measurement WHERE value_as_number IS NOT NULL "
                 "AND unit_source_value IS NOT NULL AND unit_concept_id = 0",
             den="SELECT count(*) FROM cdm.measurement WHERE value_as_number IS NOT NULL "
                 "AND unit_source_value IS NOT NULL"),
        dict(id="MEAS_NEGATIVE_VALUE", category="Plausibility", table="measurement", threshold=0.0,
             description="negative numeric value where the unit does not allow it (T-scores excluded)",
             num="SELECT count(*) FROM cdm.measurement WHERE value_as_number < 0 "
                 "AND coalesce(unit_source_value, '') <> '{T-score}'",
             den="SELECT count(*) FROM cdm.measurement WHERE value_as_number IS NOT NULL"),
        dict(id="MAP_MULTI_TARGET", category="Conformance", table="stem", threshold=0.0,
             description="source code with several standard targets (only the first is kept)",
             num="SELECT count(*) FROM cdm.stem WHERE n_targets > 1",
             den="SELECT count(*) FROM cdm.stem"),
    ]
    return out


def run(db):
    con = duckdb.connect(db, read_only=True)
    results = []
    for c in checks():
        num = con.execute(c["num"]).fetchone()[0]
        den = con.execute(c["den"]).fetchone()[0]
        rate = num / den if den else 0.0
        results.append({k: c[k] for k in ("id", "category", "table", "description", "threshold")} |
                       {"by_construction": c.get("by_construction", False)} |
                       {"violations": num, "denominator": den, "rate": round(rate, 6),
                        "status": "PASS" if rate <= c["threshold"] else "FAIL"})
    unmapped = con.execute(
        "SELECT src_table, vocabulary_id, code, any_value(DESCRIPTION) AS description, count(*) AS n "
        "FROM cdm.stem WHERE concept_id = 0 GROUP BY ALL ORDER BY n DESC LIMIT 15").fetchdf()
    con.close()
    return results, unmapped


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default="omop.duckdb")
    a = ap.parse_args()
    res, unmapped = run(a.db)
    pathlib.Path("results").mkdir(exist_ok=True)
    json.dump(res, open("results/dq_results.json", "w"), indent=2)
    unmapped.to_csv("results/top_unmapped_codes.csv", index=False)
    n_fail = sum(r["status"] == "FAIL" for r in res)
    print(f"{len(res)} checks, {n_fail} failed")
    for r in res:
        if r["status"] == "FAIL" or r["violations"]:
            print(f"{r['status']:4} {r['id']:38} {r['violations']:>7}/{r['denominator']:<7} {r['rate']:.4f}")
    print(unmapped.to_string())
