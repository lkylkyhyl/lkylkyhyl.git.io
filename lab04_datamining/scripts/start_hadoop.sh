#!/usr/bin/env bash
set -euo pipefail

export JAVA_HOME=${JAVA_HOME:-/usr/lib/jvm/java-8-openjdk-amd64}
export HADOOP_HOME=${HADOOP_HOME:-$HOME/bigdata/hadoop}
export PATH=$JAVA_HOME/bin:$HADOOP_HOME/bin:$HADOOP_HOME/sbin:$PATH

for d in namenode datanode secondarynamenode; do
  hdfs --daemon start "$d" </dev/null >/dev/null 2>&1 || true
done
for d in resourcemanager nodemanager; do
  yarn --daemon start "$d" </dev/null >/dev/null 2>&1 || true
done

for i in $(seq 1 40); do
  if ss -tln | grep -q ':9000 ' && ss -tln | grep -q ':8088 '; then
    echo "HDFS_YARN_PORTS_UP at attempt $i"
    break
  fi
  sleep 3
done

hdfs dfsadmin -safemode wait || true
jps
