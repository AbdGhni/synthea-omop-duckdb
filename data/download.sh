#!/usr/bin/env bash
# Downloads the public inputs (not stored in this repository).
# - Synthea sample data, CSV, April 2020 (1,171 synthetic patients)
# - OHDSI Eunomia "Synthea27Nj" CDM 5.4, for its vocabulary subset (CONCEPT, CONCEPT_RELATIONSHIP)
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p synthea vocab tmp
curl -sL -o tmp/synthea.zip https://synthetichealth.github.io/synthea-sample-data/downloads/synthea_sample_data_csv_apr2020.zip
unzip -o -q tmp/synthea.zip -d synthea
curl -sL -o tmp/eunomia.zip https://raw.githubusercontent.com/OHDSI/EunomiaDatasets/main/datasets/Synthea27Nj/Synthea27Nj_5.4.zip
unzip -o -q -j tmp/eunomia.zip CONCEPT.csv CONCEPT_RELATIONSHIP.csv -d vocab
rm -rf tmp
echo "Data ready in data/synthea/csv and data/vocab"
