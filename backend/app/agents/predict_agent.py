"""
Prediction Agent — 销售预测 Agent

职责:
    接收历史销售数据，使用 Prophet 预测未来趋势。

输入:
    历史销售数据: [{"ds": "2024-01-01", "y": 15000}, ...]
    或 SQL Agent 结果: {columns: ["date", "sales"], rows: [[...], ...]}

输出:
    {
        "forecast": [{"ds": "2024-07-01", "yhat": 18500, "yhat_lower": 16000, "yhat_upper": 21000}, ...],
        "trend": "upward" | "downward" | "stable",
        "change_pct": 12.5,
        "peak_date": "2024-07-20",
        "peak_value": 22000,
        "periods": 30
    }

用法:
    from app.agents.predict_agent import PredictAgent

    agent = PredictAgent()
    result = agent.run(historical_data, periods=30)
"""

import warnings
from datetime import date, datetime, timedelta
from typing import Any

import pandas as pd
from loguru import logger

warnings.filterwarnings("ignore", category=FutureWarning)


# ──────────────────────────────────────────────
# PredictAgent
# ──────────────────────────────────────────────

class PredictAgent:
    """
    Prediction Agent — 时序预测

    使用 Prophet 进行时间序列预测，支持:
    - 趋势分析 (上升/下降/平稳)
    - 置信区间
    - 峰值/谷值识别
    - 增长率计算

    Attributes:
        name: "predict_agent"
        description: "销售预测 — 基于历史数据的时序预测"
    """

    name = "predict_agent"
    description = "销售预测 Agent — 基于 Prophet 的时序预测，支持趋势分析和置信区间"

    # ================================================================
    # 核心方法
    # ================================================================

    def run(
        self,
        data: list[dict] | dict,
        periods: int = 30,
        freq: str = "D",
        include_history: bool = True,
    ) -> dict:
        """
        执行预测

        Args:
            data:            历史数据，支持两种格式:
                             (a) [{"ds": "2024-01-01", "y": 15000}, ...]
                             (b) SQL Agent 结果 {"columns": [...], "rows": [[...]]}
            periods:         预测天数
            freq:            频率 ("D"=天, "W"=周, "M"=月)
            include_history: 是否在结果中包含历史数据

        Returns:
            {
                "forecast": [...],      # 预测数据点
                "history": [...],       # 历史数据 (如 include_history=True)
                "trend": str,           # upward/downward/stable
                "change_pct": float,    # 变化百分比
                "peak_date": str,
                "peak_value": float,
                "periods": int,
            }
        """
        logger.info(f"[PredictAgent] predicting {periods} periods")

        # 1. 统一数据格式
        df = self._normalize_data(data)

        if df.empty or len(df) < 3:
            return {
                "error": "数据不足，至少需要 3 个数据点",
                "forecast": [],
                "trend": "unknown",
            }

        logger.info(f"[PredictAgent] input: {len(df)} rows, range={df['ds'].min()} ~ {df['ds'].max()}")

        # 2. 尝试 Prophet，失败回退
        try:
            result = self._prophet_forecast(df, periods, freq)
            result["method"] = "prophet"
        except Exception as e:
            logger.warning(f"[PredictAgent] Prophet 失败，回退到简单预测: {e}")
            result = self._simple_forecast(df, periods, freq)
            result["method"] = "simple_ma"

        # 3. 附加历史数据
        if include_history and "history" not in result:
            history = []
            for _, row in df.iterrows():
                history.append({"ds": str(row["ds"])[:10], "y": row["y"]})
            result["history"] = history

        result["periods"] = periods
        result["input_rows"] = len(df)

        logger.info(
            f"[PredictAgent] done: trend={result.get('trend')} "
            f"change={result.get('change_pct', 0):.1f}% "
            f"method={result.get('method')}"
        )
        return result

    # ================================================================
    # 数据规范化
    # ================================================================

    def _normalize_data(self, data: list[dict] | dict) -> pd.DataFrame:
        """将多种输入格式统一为 pd.DataFrame [ds, y]"""
        if isinstance(data, dict) and "columns" in data:
            # SQL Agent 结果格式: {columns: [...], rows: [[...]]}
            cols = [c.lower() for c in data["columns"]]
            rows = data["rows"]
            # 找日期列和数值列
            date_idx = None
            val_idx = None
            for i, c in enumerate(cols):
                if c in ("ds", "date", "order_date", "month", "day", "date_column"):
                    date_idx = i
                elif c in ("y", "sales", "revenue", "price", "value", "amount", "quantity"):
                    if val_idx is None:
                        val_idx = i
            if date_idx is None:
                date_idx = 0
            if val_idx is None:
                val_idx = 1 if len(cols) > 1 else 0

            records = []
            for row in rows:
                try:
                    ds = pd.to_datetime(row[date_idx])
                    y = float(row[val_idx]) if row[val_idx] is not None else 0.0
                    records.append({"ds": ds, "y": y})
                except (ValueError, TypeError, IndexError):
                    continue
            return pd.DataFrame(records)

        if isinstance(data, list):
            # 直接格式: [{"ds": ..., "y": ...}, ...]
            records = []
            for item in data:
                try:
                    ds = pd.to_datetime(item.get("ds", item.get("date", "")))
                    y = float(item.get("y", item.get("sales", item.get("value", 0))))
                    records.append({"ds": ds, "y": y})
                except (ValueError, TypeError):
                    continue
            return pd.DataFrame(records)

        return pd.DataFrame()

    # ================================================================
    # Prophet 预测
    # ================================================================

    def _prophet_forecast(self, df: pd.DataFrame, periods: int, freq: str) -> dict:
        """使用 Prophet 进行预测"""
        from prophet import Prophet

        # 日数据最少需要2个非NaN点
        df = df.dropna(subset=["ds", "y"])
        if len(df) < 2:
            raise ValueError("Not enough data for Prophet")

        model = Prophet(
            growth="linear",
            yearly_seasonality=len(df) > 30,
            weekly_seasonality=len(df) > 14,
            daily_seasonality=False,
            changepoint_prior_scale=0.05,
        )
        model.fit(df)

        future = model.make_future_dataframe(periods=periods, freq=freq)
        forecast = model.predict(future)

        # 提取趋势
        trend = self._calc_trend(forecast, periods)
        change_pct = self._calc_change(forecast, periods)
        peak = self._find_peak(forecast, periods)

        # 只返回预测期的数据
        future_forecast = forecast.iloc[-periods:]

        forecast_data = []
        for _, row in future_forecast.iterrows():
            forecast_data.append({
                "ds": str(row["ds"])[:10],
                "yhat": round(float(row["yhat"]), 2),
                "yhat_lower": round(float(row["yhat_lower"]), 2),
                "yhat_upper": round(float(row["yhat_upper"]), 2),
            })

        return {
            "forecast": forecast_data,
            "trend": trend,
            "change_pct": round(change_pct, 1),
            "peak_date": peak["date"],
            "peak_value": peak["value"],
        }

    # ================================================================
    # 简单预测（回退模式：移动平均 + 线性外推）
    # ================================================================

    def _simple_forecast(self, df: pd.DataFrame, periods: int, freq: str) -> dict:
        """简单预测: 线性回归 + 移动平均残差"""
        df = df.dropna().sort_values("ds")

        values = df["y"].values
        n = len(values)

        # 计算趋势线
        x = list(range(n))
        mean_x = sum(x) / n
        mean_y = sum(values) / n

        if n < 2 or max(values) == min(values):
            # 数据太少或为常数
            slope = 0
            intercept = mean_y
        else:
            num = sum((x[i] - mean_x) * (values[i] - mean_y) for i in range(n))
            den = sum((x[i] - mean_x) ** 2 for i in range(n))
            slope = num / den if den != 0 else 0
            intercept = mean_y - slope * mean_x

        # 生成预测
        last_date = df["ds"].max()
        freq_delta = {"D": 1, "W": 7, "M": 30}.get(freq, 1)

        forecast_data = []
        for i in range(1, periods + 1):
            pred_x = n + i - 1
            pred_y = intercept + slope * pred_x
            pred_date = last_date + timedelta(days=freq_delta * i)

            # 简单置信区间：±15%
            margin = abs(pred_y * 0.15)
            forecast_data.append({
                "ds": str(pred_date)[:10],
                "yhat": round(max(0, pred_y), 2),
                "yhat_lower": round(max(0, pred_y - margin), 2),
                "yhat_upper": round(pred_y + margin, 2),
            })

        # 趋势
        first_pred = forecast_data[0]["yhat"] if forecast_data else 0
        last_pred = forecast_data[-1]["yhat"] if forecast_data else 0
        trend = "upward" if last_pred > first_pred * 1.03 else (
            "downward" if last_pred < first_pred * 0.97 else "stable"
        )

        # 变化率
        last_hist = values[-1] if len(values) > 0 else 1
        change_pct = ((last_pred - last_hist) / last_hist * 100) if last_hist != 0 else 0

        # 峰值
        max_item = max(forecast_data, key=lambda x: x["yhat"])
        peak_date = max_item["ds"]
        peak_value = max_item["yhat"]

        return {
            "forecast": forecast_data,
            "trend": trend,
            "change_pct": round(change_pct, 1),
            "peak_date": peak_date,
            "peak_value": peak_value,
        }

    # ================================================================
    # 辅助计算
    # ================================================================

    def _calc_trend(self, forecast: pd.DataFrame, periods: int) -> str:
        """判断趋势方向"""
        if len(forecast) < periods + 3:
            return "stable"
        recent = forecast.iloc[-periods:]
        start_val = recent["yhat"].iloc[0]
        end_val = recent["yhat"].iloc[-1]
        pct = (end_val - start_val) / start_val * 100 if start_val > 0 else 0
        if pct > 5:
            return "upward"
        elif pct < -5:
            return "downward"
        return "stable"

    def _calc_change(self, forecast: pd.DataFrame, periods: int) -> float:
        """计算预测期变化百分比"""
        if len(forecast) < periods + 3:
            return 0.0
        recent = forecast.iloc[-periods:]
        start = recent["yhat"].iloc[0]
        end = recent["yhat"].iloc[-1]
        return (end - start) / start * 100 if start > 0 else 0.0

    def _find_peak(self, forecast: pd.DataFrame, periods: int) -> dict:
        """找到预测期内的峰值"""
        if len(forecast) < periods + 3:
            return {"date": "", "value": 0}
        recent = forecast.iloc[-periods:]
        idx = recent["yhat"].idxmax()
        row = forecast.loc[idx]
        return {
            "date": str(row["ds"])[:10],
            "value": round(float(row["yhat"]), 2),
        }


# ──────────────────────────────────────────────
# 全局单例
# ──────────────────────────────────────────────

_predict_agent: PredictAgent | None = None


def get_predict_agent() -> PredictAgent:
    global _predict_agent
    if _predict_agent is None:
        _predict_agent = PredictAgent()
    return _predict_agent
