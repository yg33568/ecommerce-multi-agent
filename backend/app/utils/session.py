"""
会话上下文管理 — 支持多轮对话历史

功能:
- 保存完整对话历史
- 支持图表追问（"把他们做成图表"）
- 自动清理过期会话
- 限制历史长度，避免上下文过长

用法:
    from app.utils.session import SessionManager

    sm = SessionManager()
    sm.add_message("admin", {"role": "user", "content": "查询销售额", "timestamp": ...})
    sm.add_message("admin", {"role": "assistant", "content": "查询到...", "timestamp": ...})
    history = sm.get_history("admin")
"""
"""
会话上下文管理 —— 支持多轮对话和追问
"""
"""
会话上下文管理
"""

from datetime import datetime, timedelta
from typing import Any, Dict, Optional

class ContextCache:
    def __init__(self):
        self._cache: Dict[str, Dict[str, Any]] = {}
        self._messages: Dict[str, list] = {}

    def save(self, username: str, data: dict) -> None:
        self._cache[username] = {"data": data, "timestamp": datetime.now()}

    def get(self, username: str) -> Optional[dict]:
        record = self._cache.get(username)
        if not record:
            return None
        if datetime.now() - record["timestamp"] > timedelta(minutes=5):
            del self._cache[username]
            return None
        return record["data"]

    def has_data(self, username: str) -> bool:
        return self.get(username) is not None

    def get_history(self, username: str) -> list:
        return self._messages.get(username, [])

    # def add_message(self, username: str, message: dict) -> None:
    #     if username not in self._messages:
    #         self._messages[username] = []
    #     self._messages[username].append(message)

    def add_message(self, username: str, message: dict) -> None:
        if username not in self._messages:
            self._messages[username] = []
        self._messages[username].append(message)

    def get_history_text(self, username: str, max_messages: int = 10) -> str:
        history = self.get_history(username)
        if not history:
            return ""
        recent = history[-max_messages:]
        lines = []
        for msg in recent:
            role = "用户" if msg.get("role") == "user" else "助手"
            content = msg.get("content", "")[:200]
            lines.append(f"{role}: {content}")
        return "\n".join(lines)


_cache: Optional[ContextCache] = None


def get_context_cache() -> ContextCache:
    global _cache
    if _cache is None:
        _cache = ContextCache()
    return _cache


# 主要对外接口
save_context = lambda username, data: get_context_cache().save(username, data)
get_context = lambda username: get_context_cache().get(username)
has_context = lambda username: get_context_cache().has_data(username)
get_session_history = lambda username: get_context_cache().get_history(username)
add_message = lambda username, message: get_context_cache().add_message(username, message)

# 兼容旧代码的别名
get_session_manager = get_context_cache