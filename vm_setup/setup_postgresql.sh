#!/bin/bash
# VM Setup — 安装 PostgreSQL 15（CentOS 7）
# 注意：PG12/13 仓库已失效(410 Gone)，使用 PG15
set -eu

echo "=== 添加 PostgreSQL 官方 YUM Repo ==="
yum install -y https://download.postgresql.org/pub/repos/yum/reporpms/EL-7-x86_64/pgdg-redhat-repo-latest.noarch.rpm

echo "=== 禁用已失效的旧版本仓库 ==="
yum-config-manager --disable pgdg12 --save 2>/dev/null || true
yum-config-manager --disable pgdg13 --save 2>/dev/null || true

echo "=== 安装 PostgreSQL 15 ==="
yum install -y --enablerepo=pgdg15 --nogpgcheck postgresql15-server postgresql15

echo "=== 初始化数据库 ==="
/usr/pgsql-15/bin/postgresql-15-setup initdb

echo "=== 配置监听地址（允许远程连接） ==="
PG_HBA="/var/lib/pgsql/15/data/pg_hba.conf"
PG_CONF="/var/lib/pgsql/15/data/postgresql.conf"

if ! grep -q "0.0.0.0/0" "$PG_HBA" 2>/dev/null; then
    echo "host    all             all             0.0.0.0/0               md5" >> "$PG_HBA"
fi

if grep -q "^#listen_addresses" "$PG_CONF" 2>/dev/null; then
    sed -i "s/^#listen_addresses = .*/listen_addresses = '*'/" "$PG_CONF"
elif grep -q "^listen_addresses" "$PG_CONF" 2>/dev/null; then
    sed -i "s/^listen_addresses = .*/listen_addresses = '*'/" "$PG_CONF"
else
    echo "listen_addresses = '*'" >> "$PG_CONF"
fi

echo "=== 启动 PostgreSQL ==="
systemctl enable postgresql-15
systemctl start postgresql-15

echo "=== 创建数据库和用户 ==="
su - postgres -c "psql -c \"CREATE USER order_app WITH PASSWORD 'order_pass_2024';\""
su - postgres -c "psql -c \"CREATE DATABASE order_analytics OWNER order_app;\""
su - postgres -c "psql -c \"GRANT ALL PRIVILEGES ON DATABASE order_analytics TO order_app;\""

echo "✅ PostgreSQL 15 安装完成"
echo "   连接字符串: psql -h 192.168.153.100 -U order_app -d order_analytics"
