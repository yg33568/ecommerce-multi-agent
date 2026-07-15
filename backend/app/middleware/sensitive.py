"""
敏感词过滤模块

功能:
- 加载敏感词文件 (data/sensitive_words.txt)
- 输入检测: 用户问题进入系统前过滤
- 输出检测: Agent 回答返回前过滤
- 动态重新加载词库
- 过滤日志记录

用法:
    from app.middleware.sensitive import get_filter

    sf = get_filter()
    result = sf.check("用户输入文本")
    # → {"blocked": True/False, "clean_text": "...", "matched": [...]}
"""

import os
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from threading import Lock
from typing import ClassVar

from loguru import logger


# ──────────────────────────────────────────────
# 数据结构
# ──────────────────────────────────────────────

@dataclass
class FilterResult:
    """过滤结果"""
    blocked: bool = False
    clean_text: str = ""
    matched: list[str] = field(default_factory=list)


@dataclass
class FilterLog:
    """过滤日志"""
    timestamp: str = ""
    user: str = ""
    input_text: str = ""
    blocked: bool = False
    matched: list[str] = field(default_factory=list)


# ──────────────────────────────────────────────
# SensitiveFilter 单例
# ──────────────────────────────────────────────

class SensitiveFilter:
    """
    敏感词过滤器

    特性:
    - 大小写不敏感匹配
    - 支持从文件加载词库
    - 线程安全的热重载
    - 自动记录过滤日志
    """

    _instance: ClassVar["SensitiveFilter | None"] = None
    _lock: ClassVar[Lock] = Lock()

    def __new__(cls) -> "SensitiveFilter":
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    obj = super().__new__(cls)
                    obj._words: set[str] = set()
                    obj._word_file: Path | None = None
                    obj._last_mtime: float = 0.0
                    obj._hit_count: int = 0
                    obj._logs: list[FilterLog] = []
                    cls._instance = obj
        return cls._instance

    # ================================================================
    # 加载词库
    # ================================================================

    def load_from_file(self, filepath: str | Path, auto_reload: bool = True) -> int:
        """
        从文件加载敏感词

        Args:
            filepath:    敏感词文件路径（每行一个词）
            auto_reload: 是否开启自动重载（文件修改后自动刷新）

        Returns:
            加载的敏感词数量
        """
        path = Path(filepath).resolve()
        if not path.exists():
            logger.error(f"敏感词文件不存在: {path}")
            return 0

        self._word_file = path

        words: set[str] = set()
        with open(path, encoding="utf-8") as f:
            for line in f:
                word = line.strip()
                # 跳过空行和注释
                if not word or word.startswith("#"):
                    continue
                words.add(word.lower())  # 统一小写

        self._words = words
        self._last_mtime = path.stat().st_mtime if auto_reload else 0.0

        logger.info(f"敏感词加载完成: {len(words)} 个词 (路径: {path})")
        return len(words)

    def reload(self) -> int:
        """手动重新加载词库"""
        if self._word_file is None:
            logger.warning("未设置词库文件路径，无法重载")
            return 0
        return self.load_from_file(self._word_file)

    def _maybe_auto_reload(self):
        """检查文件是否被修改，是则自动重载"""
        if self._word_file is None:
            return
        try:
            mtime = self._word_file.stat().st_mtime
            if mtime > self._last_mtime:
                logger.info("检测到词库文件变更，自动重载...")
                self.load_from_file(self._word_file)
                self._last_mtime = mtime
        except OSError:
            pass

    # ================================================================
    # 核心检测
    # ================================================================

    def check(self, text: str, user: str = "anonymous") -> FilterResult:
        """
        检测文本是否包含敏感词

        Args:
            text: 输入文本
            user: 用户名（用于日志）

        Returns:
            FilterResult { blocked, clean_text, matched }
        """
        if not text:
            return FilterResult(blocked=False, clean_text="")

        # 尝试自动重载
        self._maybe_auto_reload()

        # 大小写不敏感匹配
        lower_text = text.lower()
        matched: list[str] = []

        for word in self._words:
            if word in lower_text:
                matched.append(word)

        blocked = len(matched) > 0

        # 生成清洗文本（用 * 替换敏感词）
        clean_text = text
        if blocked:
            for word in matched:
                # 大小写不敏感的正则替换
                pattern = re.compile(re.escape(word), re.IGNORECASE)
                clean_text = pattern.sub("*" * len(word), clean_text)

        # 记录日志
        self._log(user, text, blocked, matched)

        return FilterResult(
            blocked=blocked,
            clean_text=clean_text,
            matched=matched,
        )

    def is_safe(self, text: str, user: str = "anonymous") -> bool:
        """快速检查文本是否安全（无敏感词）"""
        result = self.check(text, user)
        return not result.blocked

    def filter_input(self, text: str, user: str = "anonymous") -> FilterResult:
        """输入过滤（用户问题进入系统前）"""
        logger.debug(f"[输入过滤] user={user} text={text[:80]}...")
        return self.check(text, user)

    def filter_output(self, text: str, user: str = "anonymous") -> FilterResult:
        """输出过滤（Agent 回答返回前）"""
        logger.debug(f"[输出过滤] user={user} text={text[:80]}...")
        return self.check(text, user)

    # ================================================================
    # 日志
    # ================================================================

    def _log(self, user: str, text: str, blocked: bool, matched: list[str]):
        entry = FilterLog(
            timestamp=time.strftime("%Y-%m-%d %H:%M:%S"),
            user=user,
            input_text=text[:500],  # 截断长文本
            blocked=blocked,
            matched=matched,
        )
        self._logs.append(entry)
        self._hit_count += 1

        if blocked:
            logger.warning(
                f"[敏感词拦截] user={user} matched={matched} "
                f"text={text[:100]}..."
            )

        # 仅保留最近 1000 条日志
        if len(self._logs) > 1000:
            self._logs = self._logs[-500:]

    def get_logs(self, limit: int = 50) -> list[FilterLog]:
        """获取最近的过滤日志"""
        return self._logs[-limit:]

    def get_stats(self) -> dict:
        """获取过滤器统计"""
        return {
            "total_checks": self._hit_count,
            "words_loaded": len(self._words),
            "log_count": len(self._logs),
        }


# ──────────────────────────────────────────────
# 工厂函数
# ──────────────────────────────────────────────

def get_filter(word_file: str | Path | None = None) -> SensitiveFilter:
    """
    获取 SensitiveFilter 单例，首次调用时自动加载默认词库
    """
    sf = SensitiveFilter()

    # 首次调用时自动加载
    if len(sf._words) == 0:
        if word_file is None:
            # 默认路径：相对于当前模块的 data 目录
            default = Path(__file__).resolve().parent.parent / "data" / "sensitive_words.txt"
            word_file = str(default)
        sf.load_from_file(word_file)

    return sf
