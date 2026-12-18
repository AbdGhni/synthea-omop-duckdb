-- Source code -> source concept -> standard concept ("Maps to").
-- If several standard targets exist, the lowest concept_id is kept and the case
-- is counted by the data quality step (dq/checks.py, check MAP_MULTI_TARGET).
CREATE OR REPLACE TABLE cdm.source_to_standard AS
WITH src AS (
  SELECT concept_id AS source_concept_id, concept_code, vocabulary_id
  FROM vocab.concept
  WHERE vocabulary_id IN ('SNOMED', 'RxNorm', 'LOINC')
),
maps AS (
  SELECT cr.concept_id_1 AS source_concept_id, c.concept_id AS target_concept_id, c.domain_id AS target_domain
  FROM vocab.concept_relationship cr
  JOIN vocab.concept c ON c.concept_id = cr.concept_id_2
  WHERE cr.relationship_id = 'Maps to' AND c.standard_concept = 'S'
    AND cr.invalid_reason IS NULL AND c.invalid_reason IS NULL
)
SELECT s.vocabulary_id, s.concept_code, s.source_concept_id,
       min(m.target_concept_id) AS target_concept_id,
       arg_min(m.target_domain, m.target_concept_id) AS target_domain,
       count(m.target_concept_id) AS n_targets
FROM src s
LEFT JOIN maps m USING (source_concept_id)
GROUP BY ALL;

-- Integer ids for persons and visits.
CREATE OR REPLACE TABLE cdm.person_map AS
  SELECT Id AS patient_uuid, row_number() OVER (ORDER BY Id) AS person_id FROM raw.patients;
CREATE OR REPLACE TABLE cdm.visit_map AS
  SELECT Id AS encounter_uuid, row_number() OVER (ORDER BY Id) AS visit_occurrence_id FROM raw.encounters;
