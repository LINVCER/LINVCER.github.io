#!/bin/bash
# VM Setup — 安装 Python 3.9 + pip3 + 开发工具
# CentOS 7 默认 Python 3.6 不满足 PySpark 3.5 要求（需 ≥3.8）
# 通过 IUS 仓库安装 Python 3.9
set -eu

echo "=== 安装 IUS 仓库 ==="
yum install -y https://repo.ius.io/ius-release-el7.rpm || true

echo "=== 安装 Python 3.9 ==="
yum install -y python39 python39-pip python39-devel gcc

echo "=== 设置 python3 指向 python3.9 ==="
alternatives --install /usr/bin/python3 python3 /usr/bin/python3.9 1
alternatives --set python3 /usr/bin/python3.9 || true
# 如果 alternatives 不可用，手动创建软链接
if ! command -v python3 &>/dev/null; then
    ln -sf /usr/bin/python3.9 /usr/local/bin/python3
fi
ln -sf /usr/bin/pip3.9 /usr/local/bin/pip3 2>/dev/null || true

echo "=== 验证安装 ==="
python3 --version
pip3 --version

echo "=== 升级 pip ==="
pip3 install --upgrade pip setuptools wheel

echo "✅ Python 3 安装完成"
