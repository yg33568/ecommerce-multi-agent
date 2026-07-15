# Olist 巴西电商数据集下载指南

## 数据集信息

- **名称**: Brazilian E-Commerce Public Dataset by Olist
- **来源**: Kaggle
- **ID**: `olistbr/brazilian-ecommerce`
- **大小**: ~120 MB (压缩后 ~40 MB)
- **数据范围**: 2016年10月 ~ 2018年8月

## 一、安装 Kaggle CLI

打开 PowerShell 或 CMD：

```cmd
pip install kaggle
```

验证安装：

```cmd
kaggle --version
```

## 二、配置 Kaggle API Key

### 1. 获取 API Key

1. 登录 https://www.kaggle.com
2. 点击右上角头像 → **Settings**
3. 滚动到 **API** 部分
4. 点击 **Create New API Token**
5. 下载 `kaggle.json` 文件

### 2. 放置 kaggle.json

**Windows 路径** (必须放在此位置):

```cmd
# 检查目录是否存在, 不存在则创建
mkdir %USERPROFILE%\.kaggle

# 将下载的 kaggle.json 移动到该目录
move %USERPROFILE%\Downloads\kaggle.json %USERPROFILE%\.kaggle\
```

或者手动操作:
1. 打开 `C:\Users\<你的用户名>\.kaggle\` （如果 `.kaggle` 文件夹不存在就新建）
2. 把 `kaggle.json` 复制进去

### 3. Windows 11 注意事项

**权限问题**: 如果遇到权限错误, 右键 `.kaggle` 文件夹 → 属性 → 安全 → 确保当前用户有完全控制权限。

**路径问题**: `kaggle.json` 必须放在 `%USERPROFILE%\.kaggle\` 目录下:
```
C:\Users\<你的用户名>\.kaggle\kaggle.json
```

验证配置:
```cmd
kaggle datasets list
```
正常会列出数据集列表。

## 三、下载数据集

### 方式一: 使用批处理脚本 (推荐)

双击运行 `scripts/download_dataset.bat`

或在 CMD 中:
```cmd
cd D:\python\ecommerce-multi-agent
scripts\download_dataset.bat
```

### 方式二: 手动命令

```cmd
# 进入项目目录
cd D:\python\ecommerce-multi-agent

# 下载 (自动下载到当前目录)
kaggle datasets download -d olistbr/brazilian-ecommerce

# 移动到目标目录
move brazilian-ecommerce.zip backend\data\kaggle_data\olist\

# 解压
cd backend\data\kaggle_data\olist
tar -xf brazilian-ecommerce.zip

# 删除 zip 包 (可选)
del brazilian-ecommerce.zip
```

## 四、数据集文件清单

下载解压后，`backend/data/kaggle_data/olist/` 目录下应有：

| 文件名 | 大小 (约) | 说明 |
|--------|-----------|------|
| `olist_customers_dataset.csv` | 40 MB | 客户信息 |
| `olist_orders_dataset.csv` | 12 MB | 订单主表 |
| `olist_order_items_dataset.csv` | 7 MB | 订单明细 |
| `olist_order_payments_dataset.csv` | 5 MB | 支付信息 |
| `olist_products_dataset.csv` | 3 MB | 商品信息 |
| `olist_reviews_dataset.csv` | 12 MB | 商品评价 |
| `olist_sellers_dataset.csv` | 2 MB | 卖家信息 |
| `olist_geolocation_dataset.csv` | 100 MB | 地理信息 |
| `product_category_name_translation.csv` | 1 KB | 品类英文翻译 |

**总计**: 9 个 CSV 文件, ~180 MB

## 五、常见问题

### 下载失败 / 403 错误
```cmd
# 检查 API key 是否正确
kaggle datasets list

# 重新生成 kaggle.json (Settings → API → Create New Token)
```

### 解压失败 (tar 命令不可用)
Windows 11 自带的 tar 命令可能不可用, 使用 PowerShell:
```powershell
Expand-Archive -Path brazilian-ecommerce.zip -DestinationPath .
```

### 网络太慢
```cmd
# 配置代理 (如果有)
set HTTP_PROXY=http://proxy:port
set HTTPS_PROXY=http://proxy:port
```
