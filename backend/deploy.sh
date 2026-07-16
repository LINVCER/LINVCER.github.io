#!/bin/bash
# 一键上传并启动 Flask API
set -eu

VM_HOST="${VM_HOST:-192.168.153.100}"
VM_USER="${VM_USER:-root}"
APP_DIR="${VM_APP_DIR:-/opt/app/order-analytics}"

echo "=== 部署后端到 VM ==="

ssh "${VM_USER}@${VM_HOST}" "mkdir -p ${APP_DIR}/backend ${APP_DIR}/jobs"

scp -r ../spark/jobs/* "${VM_USER}@${VM_HOST}:${APP_DIR}/jobs/"
scp *.py "${VM_USER}@${VM_HOST}:${APP_DIR}/backend/"

ssh "${VM_USER}@${VM_HOST}" "
    pkill -f 'python3.*app.py' 2>/dev/null || true
    cd ${APP_DIR}
    nohup python3 backend/app.py > /tmp/flask-api.log 2>&1 &
    sleep 2
    curl -s http://localhost:5000/api/health
"

echo "✅ Flask API 部署完成"
