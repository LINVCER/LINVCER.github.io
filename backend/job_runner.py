"""
backend/job_runner.py — Spark 作业异步执行器
Flask 本地运行，通过 SSH 远程提交 spark-submit 到 VM 的 YARN
"""
import os
import subprocess
import threading

from db import execute, query_one

VM_HOST = os.getenv("VM_HOST", "192.168.153.100")
VM_USER = os.getenv("VM_USER", "root")
SCHEMA = os.getenv("POSTGRES_SCHEMA", "analytics")

# VM 上的 Spark 作业脚本路径
JOB_SCRIPTS = {
    "etl": "/opt/app/order-analytics/jobs/etl.py",
    "train": "/opt/app/order-analytics/jobs/train.py",
}


def start_job(job_type: str) -> dict:
    if job_type not in JOB_SCRIPTS:
        raise ValueError(f"未知作业类型：{job_type}")

    running = query_one(
        f"SELECT id, job_type FROM {SCHEMA}.job_runs "
        f"WHERE status = 'RUNNING' ORDER BY id DESC LIMIT 1"
    )
    if running:
        raise RuntimeError(
            f"作业 #{running['id']} ({running['job_type']}) 正在运行，请等待完成"
        )

    job = execute(
        f"INSERT INTO {SCHEMA}.job_runs (job_type, status, message) "
        f"VALUES (%s, 'RUNNING', %s) RETURNING id, job_type, status, started_at",
        (job_type, "通过 API 提交"),
        returning=True,
    )

    t = threading.Thread(target=_run_job, args=(job["id"], job_type), daemon=True)
    t.start()
    return job


def _run_job(job_id: int, job_type: str) -> None:
    # 通过 SSH 在 VM 上远程执行 spark-submit
    # SSH 非登录 shell 不加载 .bashrc，需要 source /etc/profile 或使用绝对路径
    ssh_cmd = (
        f"export HADOOP_HOME=/opt/module/hadoop-3.1.3 "
        f"SPARK_HOME=/opt/servers/spark "
        f"JAVA_HOME=/opt/servers/jdk-11.0.29 "
        f"PATH=/opt/servers/spark/bin:/opt/module/hadoop-3.1.3/bin:$PATH "
        f"PYSPARK_PYTHON=/usr/bin/python3 "
        f"PYSPARK_DRIVER_PYTHON=/usr/bin/python3 "
        f"&& /opt/servers/spark/bin/spark-submit --master 'local[2]' "
        f"--conf spark.hadoop.fs.defaultFS=hdfs://master:9820 "
        f"--driver-memory 2G "
        f"{JOB_SCRIPTS[job_type]}"
    )
    cmd = [
        "ssh",
        "-o", "StrictHostKeyChecking=no",
        "-o", "ConnectTimeout=10",
        f"{VM_USER}@{VM_HOST}",
        ssh_cmd,
    ]
    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=1800,
        )
        status = "SUCCESS" if result.returncode == 0 else "FAILED"
        log = (result.stdout + result.stderr)[-8000:]
    except subprocess.TimeoutExpired:
        status, log = "FAILED", "作业超时（30分钟）"
    except Exception as e:
        status, log = "FAILED", str(e)

    execute(
        f"UPDATE {SCHEMA}.job_runs "
        f"SET status=%s, finished_at=NOW(), message=%s WHERE id=%s",
        (status, log, job_id),
    )
