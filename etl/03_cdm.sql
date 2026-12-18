-- OMOP CDM v5.4-shaped clinical tables (the columns Synthea can fill).
-- Ids are numbered with a deterministic ORDER BY so reruns give the same ids.
-- Type concept 32817 = "EHR" for every record.

-- PERSON --------------------------------------------------------------
CREATE OR REPLACE TABLE cdm.person AS
SELECT pm.person_id,
       CASE p.GENDER WHEN 'M' THEN 8507 WHEN 'F' THEN 8532 ELSE 0 END AS gender_concept_id,
       year(p.BIRTHDATE)  AS year_of_birth,
       month(p.BIRTHDATE) AS month_of_birth,
       day(p.BIRTHDATE)   AS day_of_birth,
       CAST(p.BIRTHDATE AS TIMESTAMP) AS birth_datetime,
       CASE p.RACE WHEN 'white' THEN 8527 WHEN 'black' THEN 8516 WHEN 'asian' THEN 8515
                   WHEN 'native' THEN 8657 ELSE 0 END AS race_concept_id,
       CASE p.ETHNICITY WHEN 'hispanic' THEN 38003563 WHEN 'nonhispanic' THEN 38003564 ELSE 0 END
         AS ethnicity_concept_id,
       p.Id AS person_source_value,
       p.GENDER AS gender_source_value,
       p.RACE AS race_source_value,
       p.ETHNICITY AS ethnicity_source_value
FROM raw.patients p JOIN cdm.person_map pm ON pm.patient_uuid = p.Id;

-- DEATH ---------------------------------------------------------------
CREATE OR REPLACE TABLE cdm.death AS
SELECT pm.person_id, CAST(p.DEATHDATE AS DATE) AS death_date, 32817 AS death_type_concept_id
FROM raw.patients p JOIN cdm.person_map pm ON pm.patient_uuid = p.Id
WHERE p.DEATHDATE IS NOT NULL;

-- VISIT_OCCURRENCE ----------------------------------------------------
CREATE OR REPLACE TABLE cdm.visit_occurrence AS
SELECT vm.visit_occurrence_id, pm.person_id,
       CASE e.ENCOUNTERCLASS WHEN 'inpatient' THEN 9201
                             WHEN 'emergency' THEN 9203 WHEN 'urgentcare' THEN 9203
                             ELSE 9202 END AS visit_concept_id,
       CAST(e.START AS DATE) AS visit_start_date, CAST(e.START AS TIMESTAMP) AS visit_start_datetime,
       CAST(coalesce(e.STOP, e.START) AS DATE) AS visit_end_date,
       CAST(coalesce(e.STOP, e.START) AS TIMESTAMP) AS visit_end_datetime,
       32817 AS visit_type_concept_id,
       e.ENCOUNTERCLASS AS visit_source_value
FROM raw.encounters e
JOIN cdm.visit_map vm ON vm.encounter_uuid = e.Id
JOIN cdm.person_map pm ON pm.patient_uuid = e.PATIENT;

-- STEM: every coded event with its source code, then routed by the
-- domain of its standard concept (OMOP convention).
CREATE OR REPLACE TABLE cdm.stem AS
WITH events AS (
  SELECT 'conditions' AS src_table, 'Condition' AS default_domain, PATIENT, ENCOUNTER,
         CAST(START AS DATE) AS start_date, CAST(STOP AS DATE) AS end_date,
         CAST(CODE AS VARCHAR) AS code, 'SNOMED' AS vocabulary_id, DESCRIPTION,
         NULL::DOUBLE AS value_as_number, NULL::VARCHAR AS value_as_string, NULL::VARCHAR AS unit,
         NULL::INTEGER AS quantity
  FROM raw.conditions
  UNION ALL
  SELECT 'procedures', 'Procedure', PATIENT, ENCOUNTER, CAST(DATE AS DATE), CAST(DATE AS DATE),
         CAST(CODE AS VARCHAR), 'SNOMED', DESCRIPTION, NULL, NULL, NULL, NULL
  FROM raw.procedures
  UNION ALL
  SELECT 'medications', 'Drug', PATIENT, ENCOUNTER, CAST(START AS DATE), CAST(STOP AS DATE),
         CAST(CODE AS VARCHAR), 'RxNorm', DESCRIPTION, NULL, NULL, NULL, NULL
  FROM raw.medications
  UNION ALL
  SELECT 'observations', 'Measurement', PATIENT, ENCOUNTER, CAST(DATE AS DATE), CAST(DATE AS DATE),
         CODE, 'LOINC', DESCRIPTION,
         CASE WHEN TYPE = 'numeric' THEN TRY_CAST(VALUE AS DOUBLE) END,
         CASE WHEN TYPE <> 'numeric' THEN VALUE END,
         UNITS, NULL
  FROM raw.observations
  UNION ALL
  SELECT 'immunizations', 'Drug', PATIENT, ENCOUNTER, CAST(DATE AS DATE), CAST(DATE AS DATE),
         CAST(CODE AS VARCHAR), 'CVX', DESCRIPTION, NULL, NULL, NULL, NULL
  FROM raw.immunizations
)
SELECT ev.*, pm.person_id, vm.visit_occurrence_id,
       coalesce(m.source_concept_id, 0) AS source_concept_id,
       coalesce(m.target_concept_id, 0) AS concept_id,
       coalesce(m.target_domain, ev.default_domain) AS domain_id,
       coalesce(m.n_targets, 0) AS n_targets,
       u.concept_id AS unit_concept_id
FROM events ev
JOIN cdm.person_map pm ON pm.patient_uuid = ev.PATIENT
LEFT JOIN cdm.visit_map vm ON vm.encounter_uuid = ev.ENCOUNTER
LEFT JOIN cdm.source_to_standard m ON m.vocabulary_id = ev.vocabulary_id AND m.concept_code = ev.code
LEFT JOIN vocab.concept u ON u.vocabulary_id = 'UCUM' AND u.concept_code = ev.unit;

-- CONDITION_OCCURRENCE ------------------------------------------------
CREATE OR REPLACE TABLE cdm.condition_occurrence AS
SELECT row_number() OVER (ORDER BY person_id, start_date, code, visit_occurrence_id, src_table) AS condition_occurrence_id, person_id,
       concept_id AS condition_concept_id, start_date AS condition_start_date,
       end_date AS condition_end_date, 32817 AS condition_type_concept_id,
       visit_occurrence_id, code AS condition_source_value,
       source_concept_id AS condition_source_concept_id
FROM cdm.stem WHERE domain_id = 'Condition';

-- PROCEDURE_OCCURRENCE ------------------------------------------------
CREATE OR REPLACE TABLE cdm.procedure_occurrence AS
SELECT row_number() OVER (ORDER BY person_id, start_date, code, visit_occurrence_id, src_table) AS procedure_occurrence_id, person_id,
       concept_id AS procedure_concept_id, start_date AS procedure_date,
       32817 AS procedure_type_concept_id, visit_occurrence_id,
       code AS procedure_source_value, source_concept_id AS procedure_source_concept_id
FROM cdm.stem WHERE domain_id = 'Procedure';

-- DRUG_EXPOSURE -------------------------------------------------------
CREATE OR REPLACE TABLE cdm.drug_exposure AS
SELECT row_number() OVER (ORDER BY person_id, start_date, code, visit_occurrence_id, src_table) AS drug_exposure_id, person_id,
       concept_id AS drug_concept_id, start_date AS drug_exposure_start_date,
       coalesce(end_date, start_date) AS drug_exposure_end_date,
       32817 AS drug_type_concept_id, NULL::DOUBLE AS quantity, visit_occurrence_id,
       code AS drug_source_value, source_concept_id AS drug_source_concept_id
FROM cdm.stem WHERE domain_id = 'Drug';

-- MEASUREMENT ---------------------------------------------------------
CREATE OR REPLACE TABLE cdm.measurement AS
SELECT row_number() OVER (ORDER BY person_id, start_date, code, visit_occurrence_id, src_table) AS measurement_id, person_id,
       concept_id AS measurement_concept_id, start_date AS measurement_date,
       32817 AS measurement_type_concept_id, value_as_number,
       coalesce(unit_concept_id, 0) AS unit_concept_id, visit_occurrence_id,
       code AS measurement_source_value, source_concept_id AS measurement_source_concept_id,
       unit AS unit_source_value, value_as_string AS value_source_value
FROM cdm.stem WHERE domain_id = 'Measurement';

-- OBSERVATION ---------------------------------------------------------
CREATE OR REPLACE TABLE cdm.observation AS
SELECT row_number() OVER (ORDER BY person_id, start_date, code, visit_occurrence_id, src_table) AS observation_id, person_id,
       concept_id AS observation_concept_id, start_date AS observation_date,
       32817 AS observation_type_concept_id, value_as_number, value_as_string,
       coalesce(unit_concept_id, 0) AS unit_concept_id, visit_occurrence_id,
       code AS observation_source_value, source_concept_id AS observation_source_concept_id
FROM cdm.stem WHERE domain_id = 'Observation';

-- DEVICE_EXPOSURE (only for codes whose standard concept is a Device) -
CREATE OR REPLACE TABLE cdm.device_exposure AS
SELECT row_number() OVER (ORDER BY person_id, start_date, code, visit_occurrence_id, src_table) AS device_exposure_id, person_id,
       concept_id AS device_concept_id, start_date AS device_exposure_start_date,
       end_date AS device_exposure_end_date, 32817 AS device_type_concept_id,
       visit_occurrence_id, code AS device_source_value, source_concept_id AS device_source_concept_id
FROM cdm.stem WHERE domain_id = 'Device';

-- OBSERVATION_PERIOD: first to last recorded activity per person, never
-- extending past the death date (drug and condition STOP dates can).
CREATE OR REPLACE TABLE cdm.observation_period AS
WITH spans AS (
  SELECT person_id, visit_start_date AS d1, visit_end_date AS d2 FROM cdm.visit_occurrence
  UNION ALL
  SELECT person_id, start_date, coalesce(end_date, start_date) FROM cdm.stem
),
per_person AS (
  SELECT person_id, min(d1) AS start_date, max(d2) AS end_date FROM spans GROUP BY person_id
)
SELECT row_number() OVER (ORDER BY pp.person_id) AS observation_period_id, pp.person_id,
       pp.start_date AS observation_period_start_date,
       CASE WHEN d.death_date IS NOT NULL THEN least(pp.end_date, d.death_date) ELSE pp.end_date END
         AS observation_period_end_date,
       32817 AS period_type_concept_id
FROM per_person pp LEFT JOIN cdm.death d USING (person_id);
