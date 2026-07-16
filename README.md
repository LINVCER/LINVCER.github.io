# 外卖订单智能分析平台

基于 **Hadoop HDFS + Apache Spark + PostgreSQL + Flask + Vue3** 的五层架构外卖订单数据分析平台，包含 ETL 清洗、7 个 ML 预测模型、REST API 和交互式前端可视化大屏。

---

## 技术栈

| 层次 | 组件 | 版本 |
|------|------|------|
| 分布式存储 | Hadoop HDFS | 3.1.3 |
| 计算引擎 | Apache Spark (PySpark on YARN) | 3.x |
| 关系数据库 | PostgreSQL | 16 |
| API 层 | Flask + psycopg2 | 3.x |
| 前端 | Vue 3 + ECharts + Vite | — |

---

## 项目结构

```
order-analytics/
├── vm_setup/              # VM 环境初始化脚本
│   ├── setup_python3.sh
│   ├── setup_postgresql.sh
│   └── setup_requirements.sh
├── data/raw/              # 原始 CSV 数据
├── db/init/
│   └── 001_schema.sql     # PostgreSQL 完整建表 DDL
├── spark/jobs/
│   ├── common.py          # Spark 公共基础模块（连接、写入）
│   ├── etl.py             # ETL 清洗 + 扩展聚合（一体化管道）
│   ├── train.py           # 7 个 ML 模型训练
│   └── analytics.py       # 扩展聚合函数（被 etl.py 调用）
├── backend/
│   ├── app.py             # Flask REST API（18 个端点）
│   ├── db.py              # PostgreSQL 数据库访问层
│   └── job_runner.py      # Spark 作业异步执行器（SSH + 子进程）
└── frontend/
    └── src/
        ├── App.vue         # 应用外壳（侧边栏导航）
        ├── api.js          # Axios API 封装
        ├── styles.css      # 全局设计系统
        └── pages/
            ├── Overview.vue   # 平台总览（KPI + 趋势）
            ├── Analytics.vue  # 深度分析（模型误差 + 热力图）
            ├── Models.vue     # 模型预测（7 模型对比）
            ├── Monitor.vue    # 监控中心（作业状态 + 模型健康度）
            └── Dashboard.vue  # 交互大屏（多图联动 + 过滤下钻）
```

---

## ML 模型列表

| 模型 | 目标 | 算法 | 主要指标 |
|------|------|------|---------|
| **A** | 月度订单量预测 | LinearRegression | R², RMSE |
| **B** | 客户流失预测 | LogisticRegression | AUC, Accuracy |
| **C** | 配送时长预测 | LinearRegression | MAE, R² |
| **D** | 订单取消风险预测 | LogisticRegression | AUC, Accuracy |
| **E** | 复购周期预测 | LinearRegression | MAE, R² |
| **F** | 餐厅评分预测 | GradientBoostedTrees | Accuracy, F1 |
| **G** | 高价值客户识别 | RandomForestClassifier | AUC, Accuracy |

---

## 快速开始

### 1. 配置环境变量

```bash
cp .env.example .env
# 编辑 .env，填写 VM IP、数据库密码等
```

### 2. 本地 hosts 配置（一次性）

在 `C:\Windows\System32\drivers\etc\hosts` 添加：

```
192.168.153.100    master
```

### 3. VM 环境初始化（一次性）

```bash
ssh root@192.168.153.100 "bash -s" < vm_setup/setup_python3.sh
ssh root@192.168.153.100 "bash -s" < vm_setup/setup_postgresql.sh
ssh root@192.168.153.100 "bash -s" < vm_setup/setup_requirements.sh
```

### 4. 建表 + 上传数据 + 部署代码

```bash
# 建表（含所有聚合表和模型输出表）
scp db/init/001_schema.sql root@192.168.153.100:/tmp/
ssh root@192.168.153.100 "psql -U order_app -d order_analytics -f /tmp/001_schema.sql"

# 上传原始数据
scp data/raw/synthetic_12months.csv root@192.168.153.100:/data/order-analytics/raw/

# 部署 Spark 作业和后端代码
scp -r spark/jobs/* root@192.168.153.100:/opt/app/order-analytics/jobs/
scp -r backend/*    root@192.168.153.100:/opt/app/order-analytics/backend/
```

### 5. 启动服务

```bash
# 启动 HDFS + YARN
ssh root@192.168.153.100 "start-dfs.sh && sleep 10 && start-yarn.sh"

# 启动 Flask API（后台运行，端口 5000）
ssh root@192.168.153.100 \
  "cd /opt/app/order-analytics && nohup python3 backend/app.py > /tmp/flask.log 2>&1 &"

# 运行 ETL（含扩展聚合，约 5~10 分钟）
ssh root@192.168.153.100 \
  "spark-submit --master local[2] \
   --conf spark.hadoop.fs.defaultFS=hdfs://master:9820 \
   --driver-memory 2G \
   /opt/app/order-analytics/jobs/etl.py"

# 运行 ML 训练（约 10~20 分钟）
ssh root@192.168.153.100 \
  "spark-submit --master local[2] \
   --conf spark.hadoop.fs.defaultFS=hdfs://master:9820 \
   --driver-memory 2G \
   /opt/app/order-analytics/jobs/train.py"

# 本地启动前端（端口 5173）
cd frontend && npm install && npm run dev
```

浏览器访问：**http://localhost:5173**（Vue 开发服务器）或 Vite 提示的实际端口。

---

## API 端点

### 基础

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/api/health` | 健康检查（含数据库连通性）|
| POST | `/api/jobs/etl` | 触发 ETL 作业（异步）|
| POST | `/api/jobs/train` | 触发 ML 训练（异步）|
| GET | `/api/jobs` | 作业运行记录（最近 50 条）|

### 数据统计

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/api/summary` | 平台汇总 KPI |
| GET | `/api/stats/monthly` | 月度趋势 |
| GET | `/api/stats/cities` | 城市分布 |
| GET | `/api/stats/order-status` | 订单状态分布 |
| GET | `/api/restaurants/top` | Top 餐厅排行 |
| GET | `/api/clusters` | 餐厅聚类结果 |
| GET | `/api/metrics` | 所有模型评估指标 |

### 大屏扩展

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/api/analytics/overview` | 大屏一次性全量数据 |
| GET | `/api/analytics/rating-dist` | 评分分布 |
| GET | `/api/analytics/delivery` | 配送时效分析 |
| GET | `/api/analytics/cities` | 城市综合指标 |
| GET | `/api/analytics/customer-segments` | 客户 RFM 分层 |
| GET | `/api/analytics/hourly-heatmap` | 时段热力图（7×24）|
| GET | `/api/analytics/forecast-series` | 月度预测时序（Model A）|
| GET | `/api/analytics/prediction-series/<model>` | 模型预测样本对比 |
| GET | `/api/analytics/city-detail/<city>` | 城市详情（Top 餐厅 + 指标）|
| GET | `/api/analytics/restaurant-detail/<rid>` | 餐厅详情 |
| GET | `/api/analytics/cluster-detail/<id>` | 聚类成员列表 |

---

## 数据流程

```
CSV (原始数据)
  → Spark ETL (etl.py)
      ├── 清洗 → HDFS Parquet（原始层 + 清洗层）
      ├── 核心聚合 → PostgreSQL（summary / monthly / city / top_restaurants ...）
      └── 扩展聚合 → PostgreSQL（rating / delivery / city_comprehensive / rfm / heatmap）
  → Spark Train (train.py)
      └── 7 个 ML 模型 → PostgreSQL（model_metrics / forecast_series / prediction_series / restaurant_clusters）
  → Flask API
      └── Vue3 前端
```

---

## 前端页面

| 页面 | 功能 |
|------|------|
| **平台总览** | KPI 卡片、月度营收趋势（含环比）、城市/状态饼图 |
| **深度分析** | 模型误差指标、配送时间/复购仪表盘、RFM 分层、热力图 |
| **模型预测** | 7 个模型指标摘要卡、预测对比折线图、流失特征重要性、聚类饼图 |
| **监控中心** | 实时时钟、KPI 大数字、作业运行记录、模型健康度评级 |
| **交互大屏** | 芯片筛选器、城市/评分/聚类图表联动、月份范围滑块、餐厅搜索/排序/分页、右侧详情面板 |

---

## 数据源

Kaggle Zomato 外卖订单历史数据（`synthetic_12months.csv`），覆盖 59,058 条订单记录，包含餐厅、城市、订单金额、评分、配送时间等字段。
