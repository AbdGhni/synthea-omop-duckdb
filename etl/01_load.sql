-- Stage the raw Synthea CSVs and the OHDSI vocabulary subset as tables.
-- Synthea timestamps carry a UTC offset; casting them to DATE must not depend
-- on the machine's timezone.
SET TimeZone = 'UTC';
CREATE SCHEMA IF NOT EXISTS raw;
CREATE SCHEMA IF NOT EXISTS vocab;
CREATE SCHEMA IF NOT EXISTS cdm;

CREATE OR REPLACE TABLE raw.patients     AS SELECT * FROM read_csv_auto('{raw}/patients.csv');
CREATE OR REPLACE TABLE raw.encounters   AS SELECT * FROM read_csv_auto('{raw}/encounters.csv');
CREATE OR REPLACE TABLE raw.conditions   AS SELECT * FROM read_csv_auto('{raw}/conditions.csv');
CREATE OR REPLACE TABLE raw.medications  AS SELECT * FROM read_csv_auto('{raw}/medications.csv');
CREATE OR REPLACE TABLE raw.procedures   AS SELECT * FROM read_csv_auto('{raw}/procedures.csv');
CREATE OR REPLACE TABLE raw.observations AS SELECT * FROM read_csv_auto('{raw}/observations.csv', all_varchar = true);
CREATE OR REPLACE TABLE raw.immunizations AS SELECT * FROM read_csv_auto('{raw}/immunizations.csv');

CREATE OR REPLACE TABLE vocab.concept AS
  SELECT * FROM read_csv_auto('{vocab}/CONCEPT.csv', types = {{'concept_code': 'VARCHAR'}});
CREATE OR REPLACE TABLE vocab.concept_relationship AS
  SELECT * FROM read_csv_auto('{vocab}/CONCEPT_RELATIONSHIP.csv');
