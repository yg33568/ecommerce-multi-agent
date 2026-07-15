-- ============================================================
-- 智汇电商 - PostgreSQL 数据库 Schema
-- 数据源: Brazilian E-Commerce Public Dataset by Olist
-- 设计目标: 方便 SQL Agent 自然语言查询
-- ============================================================

-- 先清空（开发环境）
-- DROP TABLE IF EXISTS chat_history, agent_logs, permission_assign, permissions, user_roles, roles, users, reviews, payments, order_items, orders, products, sellers, geolocation, customers CASCADE;

-- ============================================================
-- 1. 业务表 — Olist 电商数据
-- ============================================================

-- ──────────────────────────────────────
-- 1.1 客户表
-- ──────────────────────────────────────
CREATE TABLE customers (
    customer_id                 VARCHAR(50) PRIMARY KEY,
    customer_unique_id          VARCHAR(50)  NOT NULL,
    customer_zip_code_prefix    VARCHAR(10),
    customer_city               VARCHAR(100),
    customer_state              VARCHAR(5),

    -- 索引
    CONSTRAINT chk_customer_state CHECK (customer_state ~ '^[A-Z]{2}$')
);

CREATE INDEX idx_customers_city        ON customers (customer_city);
CREATE INDEX idx_customers_state       ON customers (customer_state);
CREATE INDEX idx_customers_unique      ON customers (customer_unique_id);
CREATE INDEX idx_customers_zip_prefix  ON customers (customer_zip_code_prefix);

COMMENT ON TABLE customers IS '客户信息 — 按 customer_unique_id 去重（一个用户可能有多个 customer_id）';
COMMENT ON COLUMN customers.customer_unique_id IS '去重用的用户唯一ID，同一用户多次购买会有不同的 customer_id';


-- ──────────────────────────────────────
-- 1.2 商品表
-- ──────────────────────────────────────
CREATE TABLE products (
    product_id              VARCHAR(50) PRIMARY KEY,
    product_category_name   VARCHAR(100),
    product_weight_g        DECIMAL(10,2),
    product_length_cm       DECIMAL(10,2),
    product_height_cm       DECIMAL(10,2),
    product_width_cm        DECIMAL(10,2),

    -- 索引
    CONSTRAINT chk_product_weight CHECK (product_weight_g > 0)
);

CREATE INDEX idx_products_category ON products (product_category_name);

COMMENT ON TABLE products IS '商品信息 — 含品类、尺寸、重量';


-- ──────────────────────────────────────
-- 1.3 卖家表
-- ──────────────────────────────────────
CREATE TABLE sellers (
    seller_id               VARCHAR(50) PRIMARY KEY,
    seller_zip_code_prefix  VARCHAR(10),
    seller_city             VARCHAR(100),
    seller_state            VARCHAR(5),

    CONSTRAINT chk_seller_state CHECK (seller_state ~ '^[A-Z]{2}$')
);

CREATE INDEX idx_sellers_city       ON sellers (seller_city);
CREATE INDEX idx_sellers_state      ON sellers (seller_state);
CREATE INDEX idx_sellers_zip_prefix ON sellers (seller_zip_code_prefix);

COMMENT ON TABLE sellers IS '卖家信息';


-- ──────────────────────────────────────
-- 1.4 地理位置表
-- ──────────────────────────────────────
CREATE TABLE geolocation (
    geolocation_id          SERIAL PRIMARY KEY,
    geolocation_zip_code_prefix VARCHAR(10) NOT NULL,
    geolocation_lat         DECIMAL(10,7),
    geolocation_lng         DECIMAL(10,7),
    geolocation_city        VARCHAR(100),
    geolocation_state       VARCHAR(5),

    CONSTRAINT chk_geo_state CHECK (geolocation_state ~ '^[A-Z]{2}$')
);

CREATE INDEX idx_geo_zip_prefix ON geolocation (geolocation_zip_code_prefix);
CREATE INDEX idx_geo_city       ON geolocation (geolocation_city);
CREATE INDEX idx_geo_state      ON geolocation (geolocation_state);
CREATE INDEX idx_geo_lat_lng    ON geolocation (geolocation_lat, geolocation_lng);

COMMENT ON TABLE geolocation IS '巴西邮政编码经纬度 — 通过 zip_code_prefix 关联客户和卖家';


-- ──────────────────────────────────────
-- 1.5 订单表
-- ──────────────────────────────────────
CREATE TABLE orders (
    order_id                        VARCHAR(50) PRIMARY KEY,
    customer_id                     VARCHAR(50)  NOT NULL REFERENCES customers(customer_id),
    order_status                    VARCHAR(30)  NOT NULL,
    order_purchase_timestamp        TIMESTAMP    NOT NULL,
    order_approved_at               TIMESTAMP,
    order_delivered_carrier_date    TIMESTAMP,
    order_delivered_customer_date   TIMESTAMP,
    order_estimated_delivery_date   TIMESTAMP,

    -- 派生字段：方便 SQL Agent 做时间维度聚合
    purchase_year                   INT GENERATED ALWAYS AS (EXTRACT(YEAR  FROM order_purchase_timestamp)) STORED,
    purchase_month                  INT GENERATED ALWAYS AS (EXTRACT(MONTH FROM order_purchase_timestamp)) STORED,
    purchase_day                    INT GENERATED ALWAYS AS (EXTRACT(DAY   FROM order_purchase_timestamp)) STORED,
    delivery_days                   INT GENERATED ALWAYS AS (
                                        EXTRACT(DAY FROM (order_delivered_customer_date - order_purchase_timestamp))
                                    ) STORED,

    CONSTRAINT chk_order_status CHECK (order_status IN (
        'delivered','shipped','canceled','unavailable','invoiced',
        'processing','created','approved'
    ))
);

-- 时间索引（SQL Agent 最常查询的维度）
CREATE INDEX idx_orders_customer       ON orders (customer_id);
CREATE INDEX idx_orders_status         ON orders (order_status);
CREATE INDEX idx_orders_purchase_ts    ON orders (order_purchase_timestamp);
CREATE INDEX idx_orders_purchase_ym    ON orders (purchase_year, purchase_month);
CREATE INDEX idx_orders_delivered_ts   ON orders (order_delivered_customer_date);
CREATE INDEX idx_orders_delivery_days  ON orders (delivery_days);

COMMENT ON TABLE orders IS '订单主表 — 含时间派生字段(year/month/day/delivery_days)便于聚合查询';
COMMENT ON COLUMN orders.purchase_year IS '购买年份 (派生字段)';
COMMENT ON COLUMN orders.purchase_month IS '购买月份 1-12 (派生字段)';
COMMENT ON COLUMN orders.delivery_days IS '配送天数 = 签收日 - 下单日 (派生字段)';


-- ──────────────────────────────────────
-- 1.6 订单明细表
-- ──────────────────────────────────────
CREATE TABLE order_items (
    order_id            VARCHAR(50) NOT NULL REFERENCES orders(order_id),
    order_item_id       INT         NOT NULL,
    product_id          VARCHAR(50) NOT NULL REFERENCES products(product_id),
    seller_id           VARCHAR(50) NOT NULL REFERENCES sellers(seller_id),
    shipping_limit_date TIMESTAMP,
    price               DECIMAL(12,2) NOT NULL,
    freight_value       DECIMAL(12,2) NOT NULL,

    PRIMARY KEY (order_id, order_item_id),

    CONSTRAINT chk_price_positive   CHECK (price > 0),
    CONSTRAINT chk_freight_positive CHECK (freight_value >= 0)
);

CREATE INDEX idx_order_items_product ON order_items (product_id);
CREATE INDEX idx_order_items_seller  ON order_items (seller_id);

COMMENT ON TABLE order_items IS '订单明细 — 每个订单包含1-N个商品，含价格和运费';


-- ──────────────────────────────────────
-- 1.7 支付表
-- ──────────────────────────────────────
CREATE TABLE payments (
    payment_id              SERIAL PRIMARY KEY,
    order_id                VARCHAR(50)  NOT NULL REFERENCES orders(order_id),
    payment_sequential      INT          NOT NULL DEFAULT 1,
    payment_type            VARCHAR(30)  NOT NULL,
    payment_installments    INT          NOT NULL DEFAULT 1,
    payment_value           DECIMAL(12,2) NOT NULL,

    CONSTRAINT chk_payment_value_positive CHECK (payment_value > 0),
    CONSTRAINT chk_payment_type CHECK (payment_type IN (
        'credit_card','boleto','voucher','debit_card','not_defined'
    ))
);

CREATE INDEX idx_payments_order  ON payments (order_id);
CREATE INDEX idx_payments_type   ON payments (payment_type);

COMMENT ON TABLE payments IS '支付信息 — 一个订单可能有多次支付(分期/多方式)';


-- ──────────────────────────────────────
-- 1.8 评价表
-- ──────────────────────────────────────
CREATE TABLE reviews (
    review_id               VARCHAR(50) PRIMARY KEY,
    order_id                VARCHAR(50) NOT NULL REFERENCES orders(order_id),
    review_score            INT         NOT NULL,
    review_comment_title    TEXT,
    review_comment_message  TEXT,
    review_creation_date    TIMESTAMP,
    review_answer_timestamp TIMESTAMP,

    CONSTRAINT chk_review_score CHECK (review_score BETWEEN 1 AND 5)
);

CREATE INDEX idx_reviews_order  ON reviews (order_id);
CREATE INDEX idx_reviews_score  ON reviews (review_score);
CREATE INDEX idx_reviews_date   ON reviews (review_creation_date);

COMMENT ON TABLE reviews IS '商品评价 — 评分1-5，含评论标题和正文';


-- ============================================================
-- 2. 系统管理表
-- ============================================================

-- ──────────────────────────────────────
-- 2.1 角色表
-- ──────────────────────────────────────
CREATE TABLE roles (
    role_id         SERIAL PRIMARY KEY,
    role_name       VARCHAR(50) UNIQUE NOT NULL,
    role_label      VARCHAR(50) NOT NULL,      -- 中文标签
    description     TEXT,
    created_at      TIMESTAMP DEFAULT NOW()
);

COMMENT ON TABLE roles IS '角色定义 — ADMIN/MANAGER/ANALYST/VISITOR';


-- ──────────────────────────────────────
-- 2.2 权限表
-- ──────────────────────────────────────
CREATE TABLE permissions (
    permission_id   SERIAL PRIMARY KEY,
    permission_code VARCHAR(100) UNIQUE NOT NULL,  -- 如 'sales:read', 'chart:create'
    description     TEXT,
    created_at      TIMESTAMP DEFAULT NOW()
);

COMMENT ON TABLE permissions IS '权限定义 — 如 sales:read / chart:create';


-- ──────────────────────────────────────
-- 2.3 角色-权限关联表
-- ──────────────────────────────────────
CREATE TABLE role_permissions (
    role_id         INT NOT NULL REFERENCES roles(role_id) ON DELETE CASCADE,
    permission_id   INT NOT NULL REFERENCES permissions(permission_id) ON DELETE CASCADE,
    PRIMARY KEY (role_id, permission_id)
);

COMMENT ON TABLE role_permissions IS '角色权限关联 (多对多)';


-- ──────────────────────────────────────
-- 2.4 用户表
-- ──────────────────────────────────────
CREATE TABLE users (
    user_id         SERIAL PRIMARY KEY,
    username        VARCHAR(100) UNIQUE NOT NULL,
    password_hash   VARCHAR(256) NOT NULL,
    email           VARCHAR(200),
    role_id         INT NOT NULL REFERENCES roles(role_id),
    is_active       BOOLEAN DEFAULT TRUE,
    last_login      TIMESTAMP,
    created_at      TIMESTAMP DEFAULT NOW(),
    updated_at      TIMESTAMP DEFAULT NOW()
);

CREATE INDEX idx_users_username ON users (username);
CREATE INDEX idx_users_role     ON users (role_id);

COMMENT ON TABLE users IS '系统用户表';


-- ──────────────────────────────────────
-- 2.5 Agent 执行日志表
-- ──────────────────────────────────────
CREATE TABLE agent_logs (
    log_id          SERIAL PRIMARY KEY,
    user_id         INT REFERENCES users(user_id),
    agent_name      VARCHAR(100) NOT NULL,     -- sql_agent / chart_agent / rag_agent 等
    intent          VARCHAR(50),                -- 意图分类结果
    input_text      TEXT,                       -- 用户输入
    output_text     TEXT,                       -- Agent 输出
    llm_model       VARCHAR(100),               -- 使用的模型 (qwen-max / qwen2:7b)
    execution_time_ms INT,                      -- 执行耗时(毫秒)
    success         BOOLEAN DEFAULT TRUE,
    error_message   TEXT,
    created_at      TIMESTAMP DEFAULT NOW()
);

CREATE INDEX idx_agent_logs_user    ON agent_logs (user_id);
CREATE INDEX idx_agent_logs_agent   ON agent_logs (agent_name);
CREATE INDEX idx_agent_logs_time    ON agent_logs (created_at);
CREATE INDEX idx_agent_logs_success ON agent_logs (success);

COMMENT ON TABLE agent_logs IS 'Agent 执行日志 — 用于监控/审计/性能分析';


-- ──────────────────────────────────────
-- 2.6 对话历史表
-- ──────────────────────────────────────
CREATE TABLE chat_history (
    chat_id         SERIAL PRIMARY KEY,
    user_id         INT REFERENCES users(user_id),
    session_id      VARCHAR(100) NOT NULL,      -- 会话标识（一次连续对话）
    role            VARCHAR(20)  NOT NULL,      -- user / assistant
    content         TEXT NOT NULL,
    message_type    VARCHAR(50) DEFAULT 'text', -- text / table / chart / error
    metadata        JSONB,                       -- 附加数据 (SQL结果、图表类型等)
    created_at      TIMESTAMP DEFAULT NOW()
);

CREATE INDEX idx_chat_history_user    ON chat_history (user_id);
CREATE INDEX idx_chat_history_session ON chat_history (session_id);
CREATE INDEX idx_chat_history_time    ON chat_history (created_at);

COMMENT ON TABLE chat_history IS '对话历史 — 用于上下文记忆和会话恢复';


-- ============================================================
-- 3. 视图 — 方便 SQL Agent 一步查询常用业务
-- ============================================================

-- ──────────────────────────────────────
-- 3.1 订单全景视图
-- ──────────────────────────────────────
CREATE OR REPLACE VIEW v_order_full AS
SELECT
    o.order_id,
    o.order_status,
    o.order_purchase_timestamp,
    o.purchase_year,
    o.purchase_month,
    o.delivery_days,
    c.customer_id,
    c.customer_unique_id,
    c.customer_city,
    c.customer_state,
    oi.product_id,
    p.product_category_name,
    oi.price,
    oi.freight_value,
    s.seller_id,
    s.seller_city,
    s.seller_state,
    pay.payment_type,
    pay.payment_installments,
    pay.payment_value,
    rv.review_score
FROM orders o
JOIN customers c    ON c.customer_id = o.customer_id
JOIN order_items oi ON oi.order_id = o.order_id
JOIN products p     ON p.product_id = oi.product_id
JOIN sellers s      ON s.seller_id = oi.seller_id
LEFT JOIN payments pay ON pay.order_id = o.order_id AND pay.payment_sequential = 1
LEFT JOIN reviews rv   ON rv.order_id = o.order_id;

COMMENT ON VIEW v_order_full IS '订单全景视图 — 一键查询订单/客户/商品/卖家/支付/评价';


-- ──────────────────────────────────────
-- 3.2 销售月度汇总视图
-- ──────────────────────────────────────
CREATE OR REPLACE VIEW v_sales_monthly AS
SELECT
    purchase_year,
    purchase_month,
    COUNT(DISTINCT o.order_id)      AS order_count,
    COUNT(DISTINCT o.customer_id)   AS customer_count,
    SUM(oi.price)                   AS total_revenue,
    SUM(oi.freight_value)           AS total_freight,
    ROUND(AVG(oi.price), 2)         AS avg_order_value,
    ROUND(AVG(o.delivery_days), 1)  AS avg_delivery_days
FROM orders o
JOIN order_items oi ON oi.order_id = o.order_id
WHERE o.order_status = 'delivered'
GROUP BY purchase_year, purchase_month
ORDER BY purchase_year, purchase_month;

COMMENT ON VIEW v_sales_monthly IS '月度销售汇总 — 订单数/客户数/收入/运费/客单价/平均配送天数';


-- ──────────────────────────────────────
-- 3.3 商品销售排行榜视图
-- ──────────────────────────────────────
CREATE OR REPLACE VIEW v_product_ranking AS
SELECT
    p.product_category_name,
    COUNT(DISTINCT oi.order_id)     AS order_count,
    SUM(oi.price)                   AS total_revenue,
    ROUND(AVG(oi.price), 2)         AS avg_price,
    ROUND(AVG(rv.review_score), 2)  AS avg_review_score,
    COUNT(DISTINCT o.customer_id)   AS buyer_count
FROM order_items oi
JOIN products p    ON p.product_id = oi.product_id
JOIN orders o      ON o.order_id = oi.order_id
LEFT JOIN reviews rv ON rv.order_id = oi.order_id
WHERE o.order_status = 'delivered'
GROUP BY p.product_category_name
ORDER BY total_revenue DESC;

COMMENT ON VIEW v_product_ranking IS '商品销售排行榜 — 按品类汇总销售额/订单量/评分/购买人数';


-- ============================================================
-- 4. 种子数据 — 角色和权限
-- ============================================================

INSERT INTO roles (role_name, role_label, description) VALUES
    ('ADMIN',    '运营总监',   '全部权限，可管理用户和系统配置'),
    ('MANAGER',  '区域经理',   '销售数据查询、预测分析'),
    ('ANALYST',  '数据分析师', '数据查询、图表生成、分析报告'),
    ('VISITOR',  '普通访客',   '仅知识库问答');

INSERT INTO permissions (permission_code, description) VALUES
    ('admin:*',            '系统管理全部权限'),
    ('admin:users',        '用户管理'),
    ('sales:read',         '销售数据查询'),
    ('sales:predict',      '销售预测'),
    ('data:read',          '数据查询'),
    ('data:export',        '数据导出'),
    ('chart:view',         '查看图表'),
    ('chart:create',       '创建图表'),
    ('analysis:run',       '执行分析'),
    ('analysis:report',    '生成报告'),
    ('knowledge:query',    '知识库问答');

-- ADMIN: 全部权限
INSERT INTO role_permissions (role_id, permission_id)
SELECT (SELECT role_id FROM roles WHERE role_name='ADMIN'), permission_id FROM permissions;

-- MANAGER: 销售查询+预测
INSERT INTO role_permissions (role_id, permission_id)
SELECT (SELECT role_id FROM roles WHERE role_name='MANAGER'), permission_id
FROM permissions WHERE permission_code IN ('sales:read', 'sales:predict');

-- ANALYST: 数据+图表+分析
INSERT INTO role_permissions (role_id, permission_id)
SELECT (SELECT role_id FROM roles WHERE role_name='ANALYST'), permission_id
FROM permissions WHERE permission_code IN ('data:read', 'chart:view', 'chart:create', 'analysis:run', 'analysis:report');

-- VISITOR: 仅知识库
INSERT INTO role_permissions (role_id, permission_id)
SELECT (SELECT role_id FROM roles WHERE role_name='VISITOR'), permission_id
FROM permissions WHERE permission_code = 'knowledge:query';
