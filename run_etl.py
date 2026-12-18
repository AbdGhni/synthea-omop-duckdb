"""Build an OMOP CDM v5.4 database (DuckDB) from Synthea CSV files.

Usage:
    python run_etl.py --raw data/synthea/csv --vocab data/vocab --db omop.duckdb
"""
import argparse
import json
import pathlib
import time

import duckdb

ETL_DIR = pathlib.Path(__file__).parent / "etl"
CDM_TABLES = ["person", "death", "observation_period", "visit_occurrence", "condition_occurrence",
              "procedure_occurrence", "drug_exposure", "measurement", "observation", "device_exposure"]


def build(raw, vocab, db):
    con = duckdb.connect(db)
    timings = {}
    for sql_file in sorted(ETL_DIR.glob("*.sql")):
        t0 = time.time()
        sql = sql_file.read_text().format(raw=raw, vocab=vocab)
        con.execute(sql)
        timings[sql_file.name] = round(time.time() - t0, 2)
        print(f"{sql_file.name}: {timings[sql_file.name]} s")
    counts = {t: con.execute(f"SELECT count(*) FROM cdm.{t}").fetchone()[0] for t in CDM_TABLES}
    con.close()
    return counts, timings


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", default="data/synthea/csv")
    ap.add_argument("--vocab", default="data/vocab")
    ap.add_argument("--db", default="omop.duckdb")
    a = ap.parse_args()
    counts, timings = build(a.raw, a.vocab, a.db)
    print(json.dumps(counts, indent=1))
    pathlib.Path("results").mkdir(exist_ok=True)
    json.dump({"row_counts": counts, "timings_s": timings}, open("results/etl_summary.json", "w"), indent=2)
