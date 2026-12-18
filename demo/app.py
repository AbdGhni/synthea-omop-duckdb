"""Gradio demo: browse the OMOP database, the data quality report, and build a
simple cohort (patients with a condition) with its demographics and drugs.

Run from the repository root after the ETL:
    python demo/app.py
"""
import json
import pathlib

import duckdb
import gradio as gr
import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parents[1]
DB = str(ROOT / "omop.duckdb")
con = duckdb.connect(DB, read_only=True)

TABLES = ["person", "death", "observation_period", "visit_occurrence", "condition_occurrence",
          "procedure_occurrence", "drug_exposure", "measurement", "observation"]


def overview():
    rows = [(t, con.execute(f"SELECT count(*) FROM cdm.{t}").fetchone()[0]) for t in TABLES]
    return pd.DataFrame(rows, columns=["table", "rows"])


def dq_table(status):
    df = pd.DataFrame(json.load(open(ROOT / "results" / "dq_results.json")))
    if status != "All":
        df = df[df.status == status]
    return df[["status", "category", "id", "description", "violations", "denominator", "rate", "threshold"]]


CONDITIONS = con.execute("""
    SELECT c.concept_name, co.condition_concept_id, count(DISTINCT co.person_id) AS n
    FROM cdm.condition_occurrence co JOIN vocab.concept c ON c.concept_id = co.condition_concept_id
    GROUP BY ALL HAVING n >= 10 ORDER BY n DESC""").fetchall()
CHOICES = [f"{name} ({cid}, {n} patients)" for name, cid, n in CONDITIONS]


def cohort(choice):
    cid = int(choice.split("(")[-1].split(",")[0])
    base = f"""WITH c AS (SELECT person_id, min(condition_start_date) AS index_date
                FROM cdm.condition_occurrence WHERE condition_concept_id = {cid} GROUP BY person_id)"""
    demo = con.execute(base + """
        SELECT CASE p.gender_concept_id WHEN 8507 THEN 'Male' WHEN 8532 THEN 'Female' ELSE 'Unknown' END AS gender,
               count(*) AS patients,
               round(avg(year(c.index_date) - p.year_of_birth), 1) AS mean_age_at_index
        FROM c JOIN cdm.person p USING (person_id) GROUP BY 1 ORDER BY 2 DESC""").fetchdf()
    drugs = con.execute(base + """
        SELECT dc.concept_name AS drug, count(DISTINCT d.person_id) AS patients
        FROM c JOIN cdm.drug_exposure d USING (person_id)
        JOIN vocab.concept dc ON dc.concept_id = d.drug_concept_id
        WHERE d.drug_exposure_start_date >= c.index_date AND d.drug_concept_id <> 0
        GROUP BY 1 ORDER BY 2 DESC LIMIT 10""").fetchdf()
    sql = base + "\nSELECT count(*) FROM c;"
    return demo, drugs, sql


with gr.Blocks(title="Synthea to OMOP CDM") as app:
    gr.Markdown("# Synthea to OMOP CDM v5.4 (DuckDB)\nSynthetic data only. "
                "1,171 Synthea patients converted with the OHDSI vocabulary subset from Eunomia.")
    with gr.Tab("Tables"):
        gr.Dataframe(overview())
    with gr.Tab("Data quality"):
        status = gr.Radio(["All", "FAIL", "PASS"], value="FAIL", label="Status")
        dq = gr.Dataframe(dq_table("FAIL"), wrap=True)
        status.change(dq_table, status, dq)
    with gr.Tab("Cohort"):
        dd = gr.Dropdown(CHOICES, value=CHOICES[0], label="Condition (standard SNOMED concept)")
        btn = gr.Button("Build cohort")
        out_demo = gr.Dataframe(label="Demographics at first diagnosis")
        out_drugs = gr.Dataframe(label="Top 10 drugs after index date")
        out_sql = gr.Code(language="sql", label="Cohort definition")
        btn.click(cohort, dd, [out_demo, out_drugs, out_sql])

if __name__ == "__main__":
    app.launch(server_name="0.0.0.0", server_port=7861)
