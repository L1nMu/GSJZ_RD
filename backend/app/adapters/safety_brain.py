"""安全脑（AI 研判）适配。AI 识别不由本系统开发，对方接口文档到位前不对接。

预留：上报后可调用 analyze，把结果写入工单的 ai_label / ai_confidence（可空字段）。
"""

from dataclasses import dataclass
from functools import lru_cache
from typing import Protocol


@dataclass(frozen=True)
class AiResult:
    label: str
    confidence: float  # 0–1


class SafetyBrain(Protocol):
    def analyze(
        self, *, ticket_no: str, description: str, image_keys: list[str]
    ) -> AiResult | None: ...


class NoopSafetyBrain:
    """未对接时的实现：不给出研判结果。"""

    def analyze(
        self, *, ticket_no: str, description: str, image_keys: list[str]
    ) -> AiResult | None:
        return None


@lru_cache
def get_safety_brain() -> SafetyBrain:
    return NoopSafetyBrain()
