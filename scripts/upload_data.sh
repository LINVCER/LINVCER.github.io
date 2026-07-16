#!/bin/bash
# 将本地 data/raw/ 下的文件上传到 VM
# 用法：bash scripts/upload_data.sh

set -eu
VM_HOST="${VM_HOST:-192.168.153.100}"
VM_USER="${VM_USER:-root}"
VM_DATA_DIR="${VM_DATA_DIR:-/opt/data/order-analytics}"
LOCAL_RAW="./data/raw"

echo "=== 上传数据到 VM ==="
echo "源: $LOCAL_RAW"
echo "目标: ${VM_USER}@${VM_HOST}:${VM_DATA_DIR}/raw/"

ssh "${VM_USER}@${VM_HOST}" "mkdir -p ${VM_DATA_DIR}/raw ${VM_DATA_DIR}/processed"

for file in "$LOCAL_RAW"/*; do
    if [ -f "$file" ] && [ "$(basename "$file")" != ".gitkeep" ]; then
        echo "📤 上传: $(basename "$file")"
        scp "$file" "${VM_USER}@${VM_HOST}:${VM_DATA_DIR}/raw/"
    fi
done

echo ""
read -p "是否同时上传到 HDFS？[y/N] " yn
if [ "${yn,,}" = "y" ]; then
    ssh "${VM_USER}@${VM_HOST}" "
        hdfs dfs -mkdir -p /data/order-analytics/raw
        hdfs dfs -put -f ${VM_DATA_DIR}/raw/* /data/order-analytics/raw/
        hdfs dfs -ls /data/order-analytics/raw/
    "
    echo "✅ 已上传到 HDFS"
fi

echo "🎉 数据上传完成"
