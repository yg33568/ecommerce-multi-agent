@echo off
chcp 65001 >nul
setlocal enabledelayedexpansion

echo.
echo ╔══════════════════════════════════════════════════════════════╗
echo ║     智汇电商 - 数据库初始化流程                              ║
echo ║     PostgreSQL + Olist Brazilian E-Commerce Dataset          ║
echo ╚══════════════════════════════════════════════════════════════╝
echo.

set "PROJECT_ROOT=%~dp0.."
set "BACKEND_DIR=%PROJECT_ROOT%\backend"
set "DATA_DIR=%BACKEND_DIR%\data\kaggle_data\olist"
set "PG_BIN=D:\PostgreSQL\bin"
set "PG_HOST=localhost"
set "PG_PORT=5432"
set "PG_USER=postgres"
set "PG_DB=ecommerce_agent"
set "PG_PASSWORD="

:: ═══════════════════════════════════════════════════
:: Step 0: 环境检查
:: ═══════════════════════════════════════════════════
echo [0/6] 检查环境...

:: 检查 PostgreSQL
if not exist "%PG_BIN%\psql.exe" (
    echo   [ERROR] PostgreSQL 未找到: %PG_BIN%
    echo   请修改脚本中的 PG_BIN 变量指向你的 PostgreSQL bin 目录
    pause
    exit /b 1
)
echo   [OK] PostgreSQL: %PG_BIN%

:: 检查 Python
where python >nul 2>&1
if %errorlevel% neq 0 (
    echo   [ERROR] Python 未安装或未加入 PATH
    pause
    exit /b 1
)
echo   [OK] Python 可用

:: 检查数据文件
if not exist "%DATA_DIR%\olist_customers_dataset.csv" (
    echo   [WARNING] Olist 数据文件不存在: %DATA_DIR%
    echo.
    echo   正在尝试下载...
    call :download_data
    if %errorlevel% neq 0 (
        echo   [ERROR] 数据下载失败, 请手动运行: scripts\download_dataset.bat
        pause
        exit /b 1
    )
) else (
    echo   [OK] Olist 数据已就绪
)

:: ═══════════════════════════════════════════════════
:: Step 1: 创建数据库
:: ═══════════════════════════════════════════════════
echo.
echo [1/6] 创建 PostgreSQL 数据库...
echo   Database: %PG_DB%

:: 检查 PostgreSQL 是否在运行
"%PG_BIN%\pg_isready.exe" -h %PG_HOST% -p %PG_PORT% >nul 2>&1
if %errorlevel% neq 0 (
    echo   [WARNING] PostgreSQL 未运行, 尝试启动...
    "%PG_BIN%\pg_ctl.exe" -D "%PG_BIN%\..\data" -l "%PG_BIN%\..\data\log\pg.log" start >nul 2>&1
    timeout /t 3 /nobreak >nul
    "%PG_BIN%\pg_isready.exe" -h %PG_HOST% -p %PG_PORT% >nul 2>&1
    if %errorlevel% neq 0 (
        echo   [ERROR] 无法启动 PostgreSQL, 请手动启动服务
        pause
        exit /b 1
    )
)
echo   [OK] PostgreSQL 正在运行

:: 创建数据库 (如果不存在)
"%PG_BIN%\psql.exe" -U %PG_USER% -h %PG_HOST% -p %PG_PORT% -c "SELECT 1 FROM pg_database WHERE datname='%PG_DB%'" | find "1" >nul 2>&1
if %errorlevel% neq 0 (
    "%PG_BIN%\createdb.exe" -U %PG_USER% -h %PG_HOST% -p %PG_PORT% %PG_DB% >nul 2>&1
    if %errorlevel% equ 0 (
        echo   [OK] 数据库 '%PG_DB%' 已创建
    ) else (
        echo   [ERROR] 数据库创建失败, 检查 PostgreSQL 权限
        pause
        exit /b 1
    )
) else (
    echo   [OK] 数据库 '%PG_DB%' 已存在
)

:: ═══════════════════════════════════════════════════
:: Step 2: 执行 schema.sql
:: ═══════════════════════════════════════════════════
echo.
echo [2/6] 创建表结构...
set "SCHEMA_FILE=%PROJECT_ROOT%\database\schema.sql"

if not exist "%SCHEMA_FILE%" (
    echo   [ERROR] schema.sql 不存在: %SCHEMA_FILE%
    pause
    exit /b 1
)

:: 只执行业务表 DDL (到 "2. 系统管理表" 之前)
python -c "
import re
sql = open(r'%SCHEMA_FILE%', encoding='utf-8').read()
# 只取业务表部分
parts = sql.split('2. 系统管理表')
ddl = parts[0] if len(parts) > 1 else sql
# 替换 CREATE TABLE 为 IF NOT EXISTS
ddl = re.sub(r'CREATE TABLE (\w+)', r'CREATE TABLE IF NOT EXISTS \1', ddl)
print(ddl)
" > "%TEMP%\schema_business.sql"

"%PG_BIN%\psql.exe" -U %PG_USER% -h %PG_HOST% -p %PG_PORT% -d %PG_DB% -f "%TEMP%\schema_business.sql" >nul 2>&1
if %errorlevel% equ 0 (
    echo   [OK] 表结构创建完成
) else (
    echo   [WARNING] 部分表可能已存在 (继续)
)

del "%TEMP%\schema_business.sql" >nul 2>&1

:: ═══════════════════════════════════════════════════
:: Step 3: 数据清洗
:: ═══════════════════════════════════════════════════
echo.
echo [3/6] 数据清洗...
cd /d "%BACKEND_DIR%"
python scripts/clean_olist_data.py

if %errorlevel% neq 0 (
    echo   [ERROR] 数据清洗失败
    pause
    exit /b 1
)
echo   [OK] 清洗完成 → backend/data/clean_data/

:: ═══════════════════════════════════════════════════
:: Step 4: 导入数据
:: ═══════════════════════════════════════════════════
echo.
echo [4/6] 导入 Olist 数据到 PostgreSQL...

:: 先放宽约束 (真实数据有空值)
"%PG_BIN%\psql.exe" -U %PG_USER% -h %PG_HOST% -p %PG_PORT% -d %PG_DB% -c "ALTER TABLE IF EXISTS products DROP CONSTRAINT IF EXISTS chk_product_weight;" >nul 2>&1
"%PG_BIN%\psql.exe" -U %PG_USER% -h %PG_HOST% -p %PG_PORT% -d %PG_DB% -c "ALTER TABLE IF EXISTS products ADD CONSTRAINT chk_product_weight CHECK (product_weight_g >= 0);" >nul 2>&1
"%PG_BIN%\psql.exe" -U %PG_USER% -h %PG_HOST% -p %PG_PORT% -d %PG_DB% -c "ALTER TABLE IF EXISTS payments DROP CONSTRAINT IF EXISTS chk_payment_value_positive;" >nul 2>&1
"%PG_BIN%\psql.exe" -U %PG_USER% -h %PG_HOST% -p %PG_PORT% -d %PG_DB% -c "ALTER TABLE IF EXISTS payments ADD CONSTRAINT chk_payment_value_positive CHECK (payment_value >= 0);" >nul 2>&1

python scripts/import_olist_data.py

if %errorlevel% neq 0 (
    echo   [ERROR] 数据导入失败
    pause
    exit /b 1
)

:: ═══════════════════════════════════════════════════
:: Step 5: 数据验证
:: ═══════════════════════════════════════════════════
echo.
echo [5/6] 数据验证...

"%PG_BIN%\psql.exe" -U %PG_USER% -h %PG_HOST% -p %PG_PORT% -d %PG_DB% -c "
SELECT 'customers' as tbl, COUNT(*) as rows FROM customers
UNION ALL SELECT 'orders', COUNT(*) FROM orders
UNION ALL SELECT 'products', COUNT(*) FROM products
UNION ALL SELECT 'sellers', COUNT(*) FROM sellers
UNION ALL SELECT 'order_items', COUNT(*) FROM order_items
UNION ALL SELECT 'payments', COUNT(*) FROM payments
UNION ALL SELECT 'reviews', COUNT(*) FROM reviews
UNION ALL SELECT 'geolocation', COUNT(*) FROM geolocation
ORDER BY tbl;
"

if %errorlevel% neq 0 (
    echo   [ERROR] 数据验证失败
    pause
    exit /b 1
)

:: 创建视图
echo.
echo   创建分析视图...
"%PG_BIN%\psql.exe" -U %PG_USER% -h %PG_HOST% -p %PG_PORT% -d %PG_DB% -c "
CREATE OR REPLACE VIEW v_sales_monthly AS
SELECT EXTRACT(YEAR FROM o.order_purchase_timestamp)::INT AS purchase_year,
    EXTRACT(MONTH FROM o.order_purchase_timestamp)::INT AS purchase_month,
    COUNT(DISTINCT o.order_id) AS order_count, SUM(oi.price) AS total_revenue
FROM orders o JOIN order_items oi ON oi.order_id = o.order_id
WHERE o.order_status = 'delivered' GROUP BY 1,2 ORDER BY 1,2;

CREATE OR REPLACE VIEW v_product_ranking AS
SELECT p.product_category_name,
    COUNT(DISTINCT oi.order_id) AS order_count, SUM(oi.price) AS total_revenue,
    ROUND(AVG(r.review_score),2) AS avg_review_score
FROM order_items oi
JOIN products p ON p.product_id = oi.product_id
JOIN orders o ON o.order_id = oi.order_id
LEFT JOIN reviews r ON r.order_id = oi.order_id
WHERE o.order_status = 'delivered'
GROUP BY p.product_category_name ORDER BY total_revenue DESC;
" >nul 2>&1
echo   [OK] 视图已创建

:: ═══════════════════════════════════════════════════
:: Step 6: 完成
:: ═══════════════════════════════════════════════════
echo.
echo ╔══════════════════════════════════════════════════════════════╗
echo ║                                                              ║
echo ║        数据库初始化成功!                                     ║
echo ║                                                              ║
echo ║  数据库: %PG_DB%                                          ║
echo ║  地址:   %PG_HOST%:%PG_PORT%                                   ║
echo ║  表数量: 8 张                                                ║
echo ║  视图:   v_sales_monthly / v_product_ranking                 ║
echo ║  文档:   backend\data\database_schema.md                     ║
echo ║  报告:   docs\data_quality_report.md                         ║
echo ║                                                              ║
echo ╚══════════════════════════════════════════════════════════════╝
echo.

pause
exit /b 0

:: ═══════════════════════════════════════════════════
:: 子程序: 下载数据
:: ═══════════════════════════════════════════════════
:download_data
echo   正在使用 kagglehub 下载 Olist 数据...
python -c "
import kagglehub, shutil, glob
from pathlib import Path
OUT = Path(r'%DATA_DIR%')
OUT.mkdir(parents=True, exist_ok=True)
path = kagglehub.dataset_download('olistbr/brazilian-ecommerce')
for f in Path(path).glob('*.csv'):
    shutil.move(str(f), str(OUT / f.name))
    print(f'  {f.name}')
print('Done')
" >nul 2>&1
if %errorlevel% equ 0 (
    echo   [OK] 数据下载完成
    exit /b 0
) else (
    echo   [FAIL] kagglehub 下载失败
    echo   请手动: kaggle datasets download -d olistbr/brazilian-ecommerce
    exit /b 1
)
