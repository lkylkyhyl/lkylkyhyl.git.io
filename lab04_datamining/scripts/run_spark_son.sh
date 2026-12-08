#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

export JAVA_HOME=${JAVA_HOME:-/usr/lib/jvm/java-8-openjdk-amd64}
export HADOOP_HOME=${HADOOP_HOME:-$HOME/bigdata/hadoop}
export HADOOP_CONF_DIR=$HADOOP_HOME/etc/hadoop
export SPARK_HOME=${SPARK_HOME:-$HOME/bigdata/spark}
export PATH=$JAVA_HOME/bin:$HADOOP_HOME/bin:$HADOOP_HOME/sbin:$SPARK_HOME/bin:$PATH
export PYSPARK_PYTHON=python3

MIN_SUPPORT=${MIN_SUPPORT:-0.005}
MIN_CONFIDENCE=${MIN_CONFIDENCE:-0.30}
PARTITIONS=${PARTITIONS:-4}
RUN_ID=${RUN_ID:-$(date +%Y%m%d%H%M%S)}
HDFS_INPUT=/user/sasuke/lab4/input
HDFS_OUTPUT=/user/sasuke/lab4/output_${RUN_ID}

mkdir -p results/local results/spark logs

echo "=== 1. Environment Snapshot ==="
{
  lsb_release -a 2>/dev/null || uname -a
  java -version 2>&1
  hadoop version | head -n 3
  head -n 3 "$SPARK_HOME/RELEASE" 2>/dev/null || echo "Spark 3.5.3"
  python3 --version
  free -h
  df -h /
  jps
} > results/environment.txt

echo "=== 2. Upload Dataset to HDFS ==="
hdfs dfs -mkdir -p "$HDFS_INPUT"
hdfs dfs -put -f data/groceries.csv "$HDFS_INPUT/groceries.csv"
hdfs dfs -ls "$HDFS_INPUT" > logs/hdfs_input.log

echo "=== 3. Run Single-Machine Non-Parallel Apriori ==="
python3 src/apriori_local.py \
  --input data/groceries.csv \
  --output-dir results/local \
  --min-support "$MIN_SUPPORT" \
  --min-confidence "$MIN_CONFIDENCE" \
  | tee logs/local_apriori.log

echo "=== 4. Submit Spark RDD SON/Apriori to YARN ==="
spark-submit \
  --master yarn \
  --deploy-mode client \
  --driver-memory 512m \
  --executor-memory 512m \
  --executor-cores 1 \
  --num-executors 1 \
  --conf spark.yarn.am.memory=512m \
  --conf spark.default.parallelism="$PARTITIONS" \
  --conf spark.ui.enabled=false \
  src/son_apriori_spark.py \
  --input "hdfs://${HDFS_INPUT}/groceries.csv" \
  --hdfs-output "hdfs://${HDFS_OUTPUT}" \
  --local-output-dir results/spark \
  --min-support "$MIN_SUPPORT" \
  --min-confidence "$MIN_CONFIDENCE" \
  --partitions "$PARTITIONS" \
  2>&1 | tee logs/spark_son.log

echo "=== 5. Collect HDFS Distributed Outputs & YARN Metadata ==="
hdfs dfs -ls "$HDFS_OUTPUT" > logs/hdfs_output_ls.log
{
  printf "k\titemset\tcount\tsupport\n"
  hdfs dfs -cat "${HDFS_OUTPUT}/frequent_itemsets/part-*"
} > results/spark/hdfs_frequent_itemsets.tsv
{
  printf "antecedent\tconsequent\tsupport_count\tsupport\tconfidence\tlift\n"
  hdfs dfs -cat "${HDFS_OUTPUT}/association_rules/part-*"
} > results/spark/hdfs_association_rules.tsv

curl -s "http://127.0.0.1:8088/ws/v1/cluster/apps?limit=10" > results/yarn_apps.json || true

echo "=== 6. Verify 100% Consistency ==="
python3 scripts/verify_consistency.py | tee logs/verification.log
echo "EXPERIMENT_RUN_COMPLETE"
