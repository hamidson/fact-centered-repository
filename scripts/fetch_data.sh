#!/bin/sh
# Download the public data used in the paper into ./data (run from the repository root).
set -e
mkdir -p data/loghub
# NYC 311: the 100,000 requests created from 2024-03-04 onward, in timestamp order (two pages of 50,000).
Q='$select=unique_key,created_date,closed_date,agency,complaint_type,descriptor,borough,incident_zip,incident_address,latitude,longitude,resolution_description,status&$where=created_date>=%272024-03-04T00:00:00%27&$order=created_date,unique_key&$limit=50000'
for off in 0 50000; do
  curl -sSf -o data/nyc_$off.csv "https://data.cityofnewyork.us/resource/erm2-nwe9.csv?$Q&\$offset=$off"
done
# Loghub 2k labeled samples.
for n in BGL HPC Thunderbird HDFS Spark Zookeeper; do
  curl -sSf -o data/loghub/$n.csv "https://raw.githubusercontent.com/logpai/loghub/master/$n/${n}_2k.log_structured.csv"
done
echo "done: $(ls data | wc -l) entries in data/"
