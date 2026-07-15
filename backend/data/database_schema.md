# 智汇电商 — 数据库知识描述

> **用途**: 供 SQL Agent (LLM) 理解数据库结构，生成自然语言 → SQL 查询。
> **数据库名**: `ecommerce_agent`
> **引擎**: PostgreSQL 18
> **数据来源**: Brazilian E-Commerce Public Dataset by Olist (2016.09 ~ 2018.08)

---

## 一、表关系总览

```
customers (客户)
    │ 1:N
    ▼
orders (订单) ────────────1:N──→ payments (支付)
    │ 1:N                        │ payment_type
    ▼                             │ payment_value ← 销售额计算基准
order_items (订单明细)            │ payment_installments
    │ price          ← 商品销售额
    │ freight_value  ← 运费
    │
    ├── N:1 → products (商品)
    │              product_category_name
    │
    └── N:1 → sellers (卖家)
                   seller_state

reviews (评价)
    │ N:1 → orders
    │ review_score (1-5)

geolocation (地理)
    │ zip_code_prefix → customers / sellers
```

---

## 二、表详细说明

### 2.1 customers — 客户表

| 字段 | 类型 | 说明 |
|------|------|------|
| `customer_id` | VARCHAR(50) PK | 客户唯一ID（每次购买都不同） |
| `customer_unique_id` | VARCHAR(50) | 去重用唯一ID（同一用户多次购买共享） |
| `customer_zip_code_prefix` | VARCHAR(10) | 邮编前缀（关联geolocation） |
| `customer_city` | VARCHAR(100) | 城市 |
| `customer_state` | VARCHAR(5) | 州缩写（2字母大写，如 SP/RJ/MG） |

**关键统计**: 99,441 个 customer_id, ~96,096 个 unique_id（复购率约3.5%）。
**主要州**: SP(41,746) > RJ(12,852) > MG(11,635)

### 2.2 orders — 订单表

| 字段 | 类型 | 说明 |
|------|------|------|
| `order_id` | VARCHAR(50) PK | 订单唯一ID |
| `customer_id` | VARCHAR(50) FK | 关联 customers |
| `order_status` | VARCHAR(30) | 状态：delivered/shipped/canceled 等 |
| `order_purchase_timestamp` | TIMESTAMP | 下单时间（最常用） |
| `order_approved_at` | TIMESTAMP | 审核时间 |
| `order_delivered_carrier_date` | TIMESTAMP | 快递揽收时间 |
| `order_delivered_customer_date` | TIMESTAMP | 客户签收时间 |
| `order_estimated_delivery_date` | TIMESTAMP | 预计送达时间 |
| `purchase_year` | INT | **派生字段**: 购买年份 (2016-2018) |
| `purchase_month` | INT | **派生字段**: 购买月份 (1-12) |
| `purchase_day` | INT | **派生字段**: 购买日 |
| `delivery_days` | INT | **派生字段**: 配送天数 = 签收日 - 下单日 |

**订单状态分布**: delivered(96,478) > shipped(1,107) > canceled(625)
**⚠️ 注意**: 只统计 `order_status = 'delivered'` 的订单才是有效销售。

### 2.3 order_items — 订单明细表

| 字段 | 类型 | 说明 |
|------|------|------|
| `order_id` | VARCHAR(50) PK | 订单ID |
| `order_item_id` | INT PK | 明细序号 (1,2,3...) |
| `product_id` | VARCHAR(50) FK | 关联 products |
| `seller_id` | VARCHAR(50) FK | 关联 sellers |
| `shipping_limit_date` | TIMESTAMP | 发货截止日期 |
| `price` | DECIMAL(12,2) | **商品单价** (R$) |
| `freight_value` | DECIMAL(12,2) | 运费 (R$) |

**⚠️ 关键**: 一个订单(order_id)包含多个 order_item (1~N)，`price` 是单件商品价格。
**商品销售额** = `SUM(order_items.price)` (按商品维度)
**总销售额含运费** = `SUM(order_items.price + order_items.freight_value)`

### 2.4 payments — 支付表

| 字段 | 类型 | 说明 |
|------|------|------|
| `payment_id` | SERIAL PK | 自增主键 |
| `order_id` | VARCHAR(50) FK | 关联 orders |
| `payment_sequential` | INT | 支付序号（一个订单可分多次支付） |
| `payment_type` | VARCHAR(30) | 支付方式：credit_card/boleto/voucher/debit_card |
| `payment_installments` | INT | 分期数 (1-24) |
| `payment_value` | DECIMAL(12,2) | **支付金额** ← 订单实际销售额 |

**⚠️ 关键公式**:
- **订单销售额** = `SUM(payments.payment_value)` (按 order_id 聚合)
- **总销售额** = `SUM(payments.payment_value)` (整表)
- 一个 order_id 可能有多条 payment (多方式/分期支付)

### 2.5 products — 商品表

| 字段 | 类型 | 说明 |
|------|------|------|
| `product_id` | VARCHAR(50) PK | 商品ID |
| `product_category_name` | VARCHAR(100) | **品类名称**（葡萄牙语） |
| `product_weight_g` | DECIMAL | 重量(克) |
| `product_length_cm` | DECIMAL | 长(cm) |
| `product_height_cm` | DECIMAL | 高(cm) |
| `product_width_cm` | DECIMAL | 宽(cm) |

**品类数量**: 32,951 个商品, 73 个品类。
**Top 品类**: cama_mesa_banho(3029), esporte_lazer(2867), moveis_decoracao(2657)

### 2.6 sellers — 卖家表

| 字段 | 类型 | 说明 |
|------|------|------|
| `seller_id` | VARCHAR(50) PK | 卖家ID |
| `seller_zip_code_prefix` | VARCHAR(10) | 邮编前缀 |
| `seller_city` | VARCHAR(100) | 城市 |
| `seller_state` | VARCHAR(5) | 州缩写 |

**卖家数量**: 3,095 个。

### 2.7 reviews — 评价表

| 字段 | 类型 | 说明 |
|------|------|------|
| `review_id` | VARCHAR(50) PK | 评价ID |
| `order_id` | VARCHAR(50) FK | 关联 orders |
| `review_score` | INT | **评分 (1-5)** |
| `review_comment_title` | TEXT | 评价标题 |
| `review_comment_message` | TEXT | 评价正文 |
| `review_creation_date` | TIMESTAMP | 评价时间 |

**评分分布**: 5分(56,910) > 4分(19,007) > 1分(11,282) > 3分(8,097) > 2分(3,114)

### 2.8 geolocation — 地理坐标表

| 字段 | 类型 | 说明 |
|------|------|------|
| `geolocation_id` | SERIAL PK | 自增 |
| `geolocation_zip_code_prefix` | VARCHAR(10) | 邮编前缀 |
| `geolocation_lat` | DECIMAL | 纬度 |
| `geolocation_lng` | DECIMAL | 经度 |
| `geolocation_city` | VARCHAR(100) | 城市 |
| `geolocation_state` | VARCHAR(5) | 州 |

**关联方式**: 通过 `zip_code_prefix` 关联 customers 和 sellers。

---

## 三、关键计算口径

| 指标 | SQL 计算公式 | 说明 |
|------|-------------|------|
| **订单销售额** | `SUM(payments.payment_value)` | 按 payments 表计算 |
| **商品销售额** | `SUM(order_items.price)` | 按 order_items 表计算 |
| **订单数量** | `COUNT(order_id)` 或 `COUNT(DISTINCT order_id)` | 前者含明细, 后者纯订单 |
| **客单价** | `SUM(payment_value) / COUNT(DISTINCT o.customer_id)` | 总销售 / 去重客户数 |
| **均价** | `AVG(order_items.price)` | 商品均价 |
| **平均评分** | `AVG(reviews.review_score)` | 评分平均值 |
| **配送天数** | `delivery_days` 派生字段 或 `order_delivered_customer_date - order_purchase_timestamp` | orders 表直接可用 |
| **月度统计** | `GROUP BY purchase_year, purchase_month` | 派生字段免计算 |
| **地区过滤** | `WHERE customer_state = 'SP'` | 州缩写用大写 |
| **有效订单** | `WHERE order_status = 'delivered'` | 排除取消和未完成 |

**⚠️ 重要提示**:
- 金额字段是巴西雷亚尔 (R$), 不需要汇率转换
- 所有 ID 字段都是字符串 (UUID 格式), 不是数字
- `purchase_year/month/day` 是派生字段, 直接用, 不需要 `EXTRACT`
- 查品类用 `product_category_name`, 是葡萄牙语 (如 beleza_saude=健康美容)

---

## 四、测试问题集 (10个自然语言SQL问题)

### Q1 — 品类销售排行
**问题**: 查询销售额最高的商品品类
**期望SQL**:
```sql
SELECT p.product_category_name, SUM(oi.price) AS total_sales
FROM order_items oi
JOIN products p ON p.product_id = oi.product_id
JOIN orders o ON o.order_id = oi.order_id
WHERE o.order_status = 'delivered'
GROUP BY p.product_category_name
ORDER BY total_sales DESC
LIMIT 10;
```

### Q2 — 月度订单趋势
**问题**: 统计2017年每个月的订单数量
**期望SQL**:
```sql
SELECT purchase_month, COUNT(DISTINCT order_id) AS order_count
FROM orders
WHERE purchase_year = 2017 AND order_status = 'delivered'
GROUP BY purchase_month
ORDER BY purchase_month;
```

### Q3 — 州销售额排名
**问题**: 哪个州的销售额最高
**期望SQL**:
```sql
SELECT c.customer_state, SUM(pay.payment_value) AS total_revenue
FROM payments pay
JOIN orders o ON o.order_id = pay.order_id
JOIN customers c ON c.customer_id = o.customer_id
WHERE o.order_status = 'delivered'
GROUP BY c.customer_state
ORDER BY total_revenue DESC
LIMIT 5;
```

### Q4 — 平均客单价
**问题**: 平均每个客户花了多少钱
**期望SQL**:
```sql
SELECT ROUND(SUM(pay.payment_value) / COUNT(DISTINCT c.customer_unique_id), 2) AS avg_customer_spend
FROM payments pay
JOIN orders o ON o.order_id = pay.order_id
JOIN customers c ON c.customer_id = o.customer_id
WHERE o.order_status = 'delivered';
```

### Q5 — 评分最高的品类
**问题**: 评价最高的商品类别有哪些
**期望SQL**:
```sql
SELECT p.product_category_name,
       ROUND(AVG(r.review_score), 2) AS avg_score,
       COUNT(DISTINCT r.review_id) AS review_count
FROM reviews r
JOIN orders o ON o.order_id = r.order_id
JOIN order_items oi ON oi.order_id = o.order_id
JOIN products p ON p.product_id = oi.product_id
WHERE o.order_status = 'delivered'
GROUP BY p.product_category_name
HAVING COUNT(DISTINCT r.review_id) >= 100
ORDER BY avg_score DESC
LIMIT 10;
```

### Q6 — 支付方式分布
**问题**: 各种支付方式的使用比例是多少
**期望SQL**:
```sql
SELECT payment_type, COUNT(*) AS count,
       ROUND(COUNT(*) * 100.0 / SUM(COUNT(*)) OVER(), 1) AS percentage
FROM payments
GROUP BY payment_type
ORDER BY count DESC;
```

### Q7 — 月度销售额趋势(2017-2018)
**问题**: 展示每月销售额变化趋势
**期望SQL**:
```sql
SELECT o.purchase_year, o.purchase_month,
       SUM(pay.payment_value) AS monthly_revenue,
       COUNT(DISTINCT o.order_id) AS order_count
FROM orders o
JOIN payments pay ON pay.order_id = o.order_id
WHERE o.order_status = 'delivered'
GROUP BY o.purchase_year, o.purchase_month
ORDER BY o.purchase_year, o.purchase_month;
```

### Q8 — 平均配送天数
**问题**: 平均配送需要多少天
**期望SQL**:
```sql
SELECT ROUND(AVG(delivery_days), 1) AS avg_delivery_days,
       ROUND(AVG(delivery_days) FILTER (WHERE customer_state = 'SP'), 1) AS SP_avg,
       ROUND(AVG(delivery_days) FILTER (WHERE customer_state = 'RJ'), 1) AS RJ_avg
FROM orders o
JOIN customers c ON c.customer_id = o.customer_id
WHERE o.order_status = 'delivered' AND delivery_days IS NOT NULL;
```

### Q9 — 分期付款偏好
**问题**: 分期付款的平均期数是多少, 跟销售额有关系吗
**期望SQL**:
```sql
SELECT payment_installments,
       COUNT(*) AS order_count,
       ROUND(AVG(payment_value), 2) AS avg_amount
FROM payments
WHERE payment_type = 'credit_card'
GROUP BY payment_installments
ORDER BY payment_installments;
```

### Q10 — 各州最畅销品类
**问题**: 每个州卖得最好的商品品类是什么
**期望SQL**:
```sql
SELECT customer_state, product_category_name, total_sales
FROM (
    SELECT c.customer_state, p.product_category_name,
           SUM(oi.price) AS total_sales,
           ROW_NUMBER() OVER (PARTITION BY c.customer_state ORDER BY SUM(oi.price) DESC) AS rn
    FROM order_items oi
    JOIN orders o ON o.order_id = oi.order_id
    JOIN customers c ON c.customer_id = o.customer_id
    JOIN products p ON p.product_id = oi.product_id
    WHERE o.order_status = 'delivered'
    GROUP BY c.customer_state, p.product_category_name
) sub
WHERE rn = 1
ORDER BY total_sales DESC;
```
