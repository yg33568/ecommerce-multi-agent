@echo off
chcp 65001 >nul
setlocal enabledelayedexpansion

echo ============================================================
echo   Olist Brazilian E-Commerce Dataset Downloader
echo   智汇电商 - 数据集下载工具
echo ============================================================
echo.

:: ── 1. 检查 Kaggle CLI ──
echo [1/5] 检查 Kaggle CLI...
where kaggle >nul 2>&1
if %errorlevel% neq 0 (
    echo   [ERROR] Kaggle CLI 未安装.
    echo   请运行: pip install kaggle
    pause
    exit /b 1
)
echo   [OK] Kaggle CLI 已安装

:: ── 2. 检查 kaggle.json ──
echo [2/5] 检查 API Key...
if not exist "%USERPROFILE%\.kaggle\kaggle.json" (
    echo   [ERROR] kaggle.json 未找到.
    echo   路径: %USERPROFILE%\.kaggle\kaggle.json
    echo.
    echo   请按以下步骤操作:
    echo   1. 登录 https://www.kaggle.com
    echo   2. Settings ^> API ^> Create New API Token
    echo   3. 下载 kaggle.json
    echo   4. 放入 %USERPROFILE%\.kaggle\ 目录
    pause
    exit /b 1
)
echo   [OK] kaggle.json 已配置

:: ── 3. 创建目标目录 ──
echo [3/5] 创建目标目录...
set "TARGET_DIR=%~dp0..\backend\data\kaggle_data\olist"
if not exist "%TARGET_DIR%" mkdir "%TARGET_DIR%"
echo   Target: %TARGET_DIR%

:: ── 4. 下载数据集 ──
echo [4/5] 下载数据集...
echo   数据集: olistbr/brazilian-ecommerce
echo   这可能需要几分钟, 请耐心等待...
echo.

cd /d "%TARGET_DIR%"

kaggle datasets download -d olistbr/brazilian-ecommerce

if %errorlevel% neq 0 (
    echo.
    echo   [ERROR] 下载失败!
    echo   请检查:
    echo   - 网络连接是否正常
    echo   - Kaggle API Key 是否有效
    echo   - 是否接受过数据集条款 (需在网页上点击 Download 同意)
    pause
    exit /b 1
)
echo   [OK] 下载完成

:: ── 5. 解压 ──
echo [5/5] 解压文件...
set "ZIP_FILE=%TARGET_DIR%\brazilian-ecommerce.zip"

if not exist "%ZIP_FILE%" (
    echo   [WARNING] 压缩包未找到, 可能已解压或下载失败
    goto :check_files
)

:: 使用 tar 解压 (Windows 11 自带)
tar -xf "%ZIP_FILE%" 2>nul
if %errorlevel% equ 0 (
    echo   [OK] 解压完成 (tar)
) else (
    :: 回退到 PowerShell
    powershell -Command "Expand-Archive -Path '%ZIP_FILE%' -DestinationPath '%TARGET_DIR%' -Force"
    if %errorlevel% equ 0 (
        echo   [OK] 解压完成 (PowerShell)
    ) else (
        echo   [ERROR] 解压失败, 请手动解压: %ZIP_FILE%
        pause
        exit /b 1
    )
)

:: 删除压缩包
del "%ZIP_FILE%" 2>nul
echo   [OK] 已清理压缩包

:: ── 检查文件 ──
:check_files
echo.
echo ============================================================
echo   文件清单:
echo ============================================================
set "FILE_COUNT=0"
for %%f in ("%TARGET_DIR%\*.csv") do (
    set /a FILE_COUNT+=1
    echo   %%~nxf
)

if %FILE_COUNT% geq 8 (
    echo.
    echo   [OK] 数据集下载完成! 共 %FILE_COUNT% 个 CSV 文件.
) else (
    echo.
    echo   [WARNING] 文件数量不足! 期望: 8+, 实际: %FILE_COUNT%
    echo   请检查下载是否完整.
)

echo.
echo   目标目录: %TARGET_DIR%
echo ============================================================
pause
