# 数据初始化完整流程

> 智汇电商 — Brazilian E-Commerce Public Dataset by Olist

## 环境要求

| 组件 | 版本 | 说明 |
|------|------|------|
| Windows | 11 | 开发环境 |
| PostgreSQL | 18 | 数据库 (默认 localhost:5432) |
| Python | 3.10+ | conda 环境 (LLM) |
| 硬盘空间 | ~500 MB | 原始CSV + 清洗数据 + 数据库 |

## 快速开始 (一键初始化)

双击运行以下脚本，自动完成全部步骤：

```
scripts\init_database.bat
```

脚本自动执行:
1. 检查环境 (PostgreSQL / Python / 数据)
2. 创建数据库 `ecommerce_agent`
3. 执行 `schema.sql` 建表
4. 运行数据清洗 (`clean_olist_data.py`)
5. 导入 PostgreSQL (`import_olist_data.py`)
6. 数据验证 + 创建视图

## 手动执行 (分步操作)

### Step 1: 启动 PostgreSQL

```cmd
:: 检查服务状态
D:\PostgreSQL\bin\pg_isready.exe

:: 如果未运行, 手动启动
D:\PostgreSQL\bin\pg_ctl.exe -D D:\PostgreSQL\data -l D:\PostgreSQL\data\log\pg.log start
```

### Step 2: 创建数据库

```cmd
D:\PostgreSQL\bin\createdb.exe -U postgres ecommerce_agent
```

### Step 3: 下载数据集

```cmd
cd D:\python\ecommerce-multi-agent

:: 方式A: kagglehub (推荐, 不需配置)
python -c "import kagglehub; kagglehub.dataset_download('olistbr/brazilian-ecommerce')"

:: 方式B: Kaggle CLI (需配置 kaggle.json)
kaggle datasets download -d olistbr/brazilian-ecommerce -p backend\data\kaggle_data\olist\
cd backend\data\kaggle_data\olist
tar -xf brazilian-ecommerce.zip
```

### Step 4: 数据清洗

```cmd
cd D:\python\ecommerce-multi-agent\backend
conda activate LLM
python scripts\clean_olist_data.py
```

**输出**:
- `backend/data/clean_data/clean_*.csv` (8个文件)
- `docs/data_quality_report.md` (质量报告)

### Step 5: 导入数据库

```cmd
cd D:\python\ecommerce-multi-agent\backend
python scripts\import_olist_data.py
```

**输出**:
- PostgreSQL 8张表 (~65万行)
- `backend/logs/import_olist_*.log` (导入日志)

### Step 6: 验证

```cmd
D:\PostgreSQL\bin\psql.exe -U postgres -d ecommerce_agent -c "
SELECT table_name, 
       pg_size_pretty(pg_total_relation_size(quote_ident(table_name))) AS size
FROM information_schema.tables
WHERE table_schema = 'public' AND table_type = 'BASE TABLE'
ORDER BY pg_total_relation_size(quote_ident(table_name)) DESC;
"
```

## 项目文件结构

```
ecommerce-multi-agent/
│
├── scripts/
│   ├── init_database.bat        ← 一键初始化 (推荐)
│   └── download_dataset.bat     ← 仅下载数据
│
├── database/
│   └── schema.sql               ← DDL (8张业务表 + 5张系统表 + 3个视图)
│
├── backend/
│   ├── scripts/
│   │   ├── clean_olist_data.py  ← 数据清洗
│   │   └── import_olist_data.py ← 数据导入
│   │
│   ├── data/
│   │   ├── kaggle_data/olist/   ← 原始 CSV (9个文件, ~123MB)
│   │   ├── clean_data/          ← 清洗后 CSV (8个文件)
│   │   └── database_schema.md   ← 数据库知识描述 (供SQL Agent)
│   │
│   └── logs/
│       └── import_olist_*.log   ← 导入日志
│
├── docs/
│   ├── data_download.md         ← 下载指南
│   └── data_quality_report.md   ← 数据质量报告
│
└── README_DATA.md               ← 本文档
```

## 数据库最终状态

| 表名 | 行数 | 说明 |
|------|------|------|
| customers | 99,441 | 巴西客户 (27个州) |
| orders | 99,441 | 订单主表 (2016.09-2018.08) |
| order_items | 112,650 | 订单明细 (1:N) |
| payments | 103,886 | 支付记录 (信用卡为主) |
| products | 32,951 | 商品 (73个品类) |
| reviews | 98,410 | 评价 (1-5分) |
| sellers | 3,095 | 卖家 |
| geolocation | 100,000 | 地理坐标 |
| **总计** | **~650,000** | |

### 视图

| 视图 | 说明 |
|------|------|
| `v_sales_monthly` | 月度销售汇总 (年份/月份/订单数/收入) |
| `v_product_ranking` | 商品品类排行榜 (销量/收入/评分) |
| `v_order_full` | 订单全景 (客户+商品+支付+评价) |

## 关键表关系

```
customers ──1:N──→ orders ──1:N──→ order_items ──N:1──→ products
                       │                         └──N:1──→ sellers
                       ├──1:N──→ payments
                       └──1:N──→ reviews
```

## 重要字段说明

| 需求 | 字段 | 表 |
|------|------|-----|
| 销售额 | `payment_value` | payments |
| 商品单价 | `price` | order_items |
| 订单时间 | `order_purchase_timestamp` | orders |
| 时间筛选 | `purchase_year`, `purchase_month` | orders (派生字段) |
| 有效订单 | `order_status = 'delivered'` | orders |
| 客户地区 | `customer_state` | customers |
| 品类 | `product_category_name` | products (葡萄牙语) |
| 评分 | `review_score` | reviews (1-5) |
| 配送天数 | `delivery_days` | orders (派生字段) |

## 常见问题

### PostgreSQL 启动失败
```cmd
:: 以管理员身份运行 CMD
net start postgresql-x64-18

:: 或手动启动
D:\PostgreSQL\bin\pg_ctl.exe -D D:\PostgreSQL\data start
```

### 导入时约束冲突
```sql
-- 放宽产品重量约束 (原始数据有0值)
ALTER TABLE products DROP CONSTRAINT chk_product_weight;
ALTER TABLE products ADD CONSTRAINT chk_product_weight CHECK (product_weight_g >= 0);

-- 放宽支付金额约束 (原始数据有0值)
ALTER TABLE payments DROP CONSTRAINT chk_payment_value_positive;
ALTER TABLE payments ADD CONSTRAINT chk_payment_value_positive CHECK (payment_value >= 0);
```

### 数据重新导入
```cmd
:: 清空所有数据
D:\PostgreSQL\bin\psql.exe -U postgres -d ecommerce_agent -c "TRUNCATE customers, orders, products, sellers CASCADE;"

:: 重新导入
cd backend
python scripts\import_olist_data.py
```
