"""Integration tests. They build the database first if it is missing, and fail
(not skip) when the input data has not been downloaded."""
import pathlib
import subprocess
import sys

import duckdb
import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
DB = ROOT / "omop.duckdb"
EVENT_TABLES = {"condition_occurrence": ("condition_concept_id", "Condition", "condition_occurrence_id"),
                "procedure_occurrence": ("procedure_concept_id", "Procedure", "procedure_occurrence_id"),
                "drug_exposure": ("drug_concept_id", "Drug", "drug_exposure_id"),
                "measurement": ("measurement_concept_id", "Measurement", "measurement_id"),
                "observation": ("observation_concept_id", "Observation", "observation_id"),
                "device_exposure": ("device_concept_id", "Device", "device_exposure_id")}


@pytest.fixture(scope="module")
def con():
    assert (ROOT / "data/synthea/csv/patients.csv").exists(), "run bash data/download.sh first"
    if not DB.exists():
        subprocess.run([sys.executable, "run_etl.py"], cwd=ROOT, check=True)
    c = duckdb.connect(str(DB), read_only=True)
    c.execute("SET TimeZone = 'UTC'")
    yield c
    c.close()


def q(con, sql):
    return con.execute(sql).fetchone()[0]


def test_one_person_per_patient(con):
    assert q(con, "SELECT count(*) FROM cdm.person") == q(con, "SELECT count(*) FROM raw.patients")


@pytest.mark.parametrize("table,id_col", [("person", "person_id"), ("visit_occurrence", "visit_occurrence_id"),
                                          ("observation_period", "observation_period_id")] +
                         [(t, v[2]) for t, v in EVENT_TABLES.items()])
def test_ids_unique(con, table, id_col):
    assert q(con, f"SELECT count(*) - count(DISTINCT {id_col}) FROM cdm.{table}") == 0


def test_every_person_has_one_observation_period(con):
    assert q(con, "SELECT count(*) FROM cdm.observation_period") == q(con, "SELECT count(*) FROM cdm.person")


def test_no_raw_record_lost(con):
    raw = sum(q(con, f"SELECT count(*) FROM raw.{t}") for t in
              ["conditions", "procedures", "medications", "observations", "immunizations"])
    routed = sum(q(con, f"SELECT count(*) FROM cdm.{t}") for t in EVENT_TABLES)
    assert routed == raw


@pytest.mark.parametrize("table", list(EVENT_TABLES))
def test_concepts_land_in_their_domain_table(con, table):
    cid, domain, _ = EVENT_TABLES[table]
    bad = q(con, f"""SELECT count(*) FROM cdm.{table} x JOIN vocab.concept c ON c.concept_id = x.{cid}
                     WHERE x.{cid} <> 0 AND c.domain_id <> '{domain}'""")
    assert bad == 0


def test_visit_dates_match_raw_utc_dates(con):
    bad = q(con, """SELECT count(*) FROM cdm.visit_occurrence v
                    JOIN cdm.visit_map m USING (visit_occurrence_id)
                    JOIN raw.encounters e ON e.Id = m.encounter_uuid
                    WHERE v.visit_start_date <> CAST(timezone('UTC', e.START) AS DATE)""")
    assert bad == 0


def test_observation_period_never_after_death(con):
    assert q(con, """SELECT count(*) FROM cdm.observation_period o JOIN cdm.death d USING (person_id)
                     WHERE o.observation_period_end_date > d.death_date""") == 0


def test_gender_concepts(con):
    assert q(con, "SELECT count(*) FROM cdm.person WHERE gender_concept_id NOT IN (8507, 8532)") == 0


def test_visits_point_to_existing_persons(con):
    assert q(con, """SELECT count(*) FROM cdm.visit_occurrence v
                     LEFT JOIN cdm.person p USING (person_id) WHERE p.person_id IS NULL""") == 0
