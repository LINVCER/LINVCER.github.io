#!/bin/bash
# 从本地远程提交 Spark 作业到 VM
# 用法：bash scripts/remote_submit.sh etl
#       bash scripts/remote_submit.sh train

set -eu
JOB_TYPE="${1:-}"
VM_HOST="${VM_HOST:-192.168.153.100}"
VM_USER="${VM_USER:-root}"
APP_DIR="${VM_APP_DIR:-/opt/app/order-analytics}"

if [ -z "$JOB_TYPE" ]; then
    echo "用法: $0 <job_type>"
    echo "可用作业: etl, train"
    exit 1
fi

echo "=== 远程提交 Spark 作业: ${JOB_TYPE} ==="
echo "目标: ${VM_USER}@${VM_HOST}"

ssh "${VM_USER}@${VM_HOST}" "
    export HADOOP_HOME=${HADOOP_HOME:-/opt/module/hadoop-3.1.3}
    export SPARK_HOME=${SPARK_HOME:-/opt/servers/spark}
    export PATH=\$HADOOP_HOME/bin:\$SPARK_HOME/bin:\$PATH

    spark-submit \
        --master yarn \
        --deploy-mode client \
        --conf spark.hadoop.fs.defaultFS=hdfs://master:9820 \
        --executor-memory 2G \
        --executor-cores 2 \
        --driver-memory 2G \
        ${APP_DIR}/jobs/${JOB_TYPE}.py
"

echo "🎉 作业 ${JOB_TYPE} 提交完成"
