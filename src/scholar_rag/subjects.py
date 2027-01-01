"""Subject policies are data, not hardcoded ranges of question numbers."""

from .common import text
from .config import require

ALIASES = {
    "cs": "cs",
    "408": "cs",
    "计算机": "cs",
    "计算机网络": "cs",
    "数据结构": "cs",
    "操作系统": "cs",
    "计算机组成原理": "cs",
    "english": "english",
    "英语二": "english",
    "英语": "english",
    "math": "math",
    "数学二": "math",
    "数学": "math",
    "politics": "politics",
    "政治": "politics",
}
SUBJECTS = ("cs", "english", "math", "politics")
HINTS = {
    "cs": ["画出状态、时序或数据结构", "逐步跟踪每个操作", "换一个输入复验边界条件"],
    "english": ["通读语篇并定位原句", "对照同义改写与干扰项", "换一篇材料独立完成"],
    "math": ["写清定义域与前提", "说明方法选择并逐步推导", "代回或用另一条路径验算"],
    "politics": ["判断材料的年份和设问主体", "逐项核对原理与适用范围", "把材料证据和结论对应起来"],
}


def subject(raw: str) -> str:
    name = ALIASES.get(text(raw).casefold())
    require(name, "Select one supported subject")
    return str(name)


def ancestors(label: str) -> list[str]:
    parts = text(label, 260).split("/")
    require(
        len(parts) <= 8
        and all(item.strip() == item and item and item not in (".", "..") for item in parts),
        "Invalid topic path",
    )
    return ["/".join(parts[:i]) for i in range(1, len(parts) + 1)]


def matches(topic: str | None, labels: list[str]) -> bool:
    return not topic or any(topic.casefold() in term.casefold() for term in labels)
