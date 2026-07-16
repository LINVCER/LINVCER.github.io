#!/bin/bash
# VM Setup — 安装项目 Python 依赖
# 注意：pyspark 由 VM 上 Spark 自带，不需要 pip 安装
# spark-submit 会自动将 $SPARK_HOME/python/lib/pyspark.zip 加入 PYTHONPATH
set -eu

pip3 config set global.index-url https://mirrors.aliyun.com/pypi/simple/ 2>/dev/null || true

echo "=== 安装 Python 依赖 ==="
pip3 install \
    flask==3.0.3 \
    flask-cors==4.0.1 \
    numpy==1.26.4 \
    pandas==2.2.2 \
    openpyxl==3.1.5 \
    psycopg2-binary==2.9.9

# 如果需要 ML 功能，取消注释：
# pip3 install scikit-learn==1.5.0

echo "✅ Python 依赖安装完成"
