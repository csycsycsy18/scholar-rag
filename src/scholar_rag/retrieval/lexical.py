"""Domain-aware sparse retrieval without external token dictionaries."""

from __future__ import annotations

import math
import re
import unicodedata
from collections import Counter

ALIASES = (
    ("gbn", "回退n帧", "后退n帧"),
    ("tcp", "传输控制协议"),
    ("cache", "高速缓存", "高速缓冲存储器"),
    ("tlb", "快表"),
    ("bst", "二叉排序树", "二叉搜索树", "二叉查找树"),
    ("avl", "平衡二叉树"),
    ("哈希", "散列"),
    ("prim", "普里姆"),
    ("mst", "最小生成树", "最小支撑树"),
    ("pv操作", "信号量"),
    ("dijkstra", "迪杰斯特拉", "戴克斯特拉"),
    ("cloze", "完型", "完形填空"),
    ("小标题", "段落标题", "heading"),
    ("同义替换", "paraphrase"),
    ("synonym", "同义词"),
    ("主旨", "main idea", "写作意图"),
    ("应用文", "信件", "小作文"),
    ("线代", "线性代数"),
    ("反常积分", "广义积分"),
    ("交叉项", "混合项"),
    ("马原", "马克思主义基本原理"),
    ("思修", "思想道德与法治"),
    ("史纲", "中国近现代史纲要"),
    ("新思想", "习思想", "习近平新时代中国特色社会主义思想概论"),
)
EXPANSIONS = {
    "math": [
        (r"积分.{0,8}(?:次序|顺序)|更换积分顺序", "二重积分 换序"),
        (r"消去.{0,4}(?:交叉|混合)项", "二次型 正交变换"),
        (r"间断点.{0,6}补|补充定义", "可去间断点"),
        (r"斜率为零", "驻点 导数"),
    ],
    "english": [(r"段落.{0,6}标题", "小标题匹配"), (r"猜词", "词义推断"), (r"看图写", "图表作文")],
    "cs": [(r"等待.{0,8}时间.{0,10}服务时间", "响应比 调度"), (r"缓存.{0,6}命中", "cache 命中率")],
    "politics": [(r"劳动.{0,6}报酬", "工资 劳动力"), (r"对立.{0,5}统一", "矛盾 辩证法")],
}
STOP = set(
    [
        "关于",
        "题目",
        "一道",
        "查找",
        "给我",
        "哪个",
        "什么",
        "如何",
        "多少",
        "相关",
        "试题",
        "考研",
        "的是",
        "the",
        "a",
        "an",
        "is",
        "and",
        "to",
        "of",
        "in",
    ]
)
TOKEN = re.compile(r"[a-z]+(?:/[a-z]+)*\d*|\d+|[\u4e00-\u9fff]+")


def expand(course, raw):
    return " ".join(
        [raw]
        + [label for pattern, label in EXPANSIONS.get(course, ()) if re.search(pattern, raw, re.I)]
    )


def terms(raw: str) -> Counter:
    raw = unicodedata.normalize("NFKC", raw).casefold()
    raw = re.sub(r"(?<=[\u4e00-\u9fff])\s+(?=[\u4e00-\u9fff])", "", raw)
    out: Counter[str] = Counter()
    for match in TOKEN.findall(raw):
        if "\u4e00" <= match[0] <= "\u9fff":
            out.update(
                piece
                for i in range(max(1, len(match) - 1))
                if (piece := match[i : i + 2]) not in STOP
            )
        elif match not in STOP and not match.isdigit():
            out[match] += 1
    # Permit whitespace at Chinese/Latin boundaries without joining unrelated English words.
    mixed = re.sub(r"(?<=[\u4e00-\u9fff])\s+(?=[a-z])|(?<=[a-z])\s+(?=[\u4e00-\u9fff])", "", raw)
    for family in ALIASES:
        if any(
            (alias in out)
            if alias.isascii() and " " not in alias
            else (alias in raw or alias in mixed)
            for alias in family
        ):
            out["@" + family[0]] += 2
    return out


def bm25(query, documents):
    if not documents:
        return {}
    tokens = {key: terms(doc) for key, doc in documents.items()}
    dfs = Counter(t for doc in tokens.values() for t in doc)
    avg = max(1, sum(d.total() for d in tokens.values()) / len(tokens))
    q = terms(query)
    result = {}
    for key, doc in tokens.items():
        normal = 1.2 * (0.25 + 0.75 * doc.total() / avg)
        result[key] = sum(
            math.log(1 + (len(tokens) - dfs[t] + 0.5) / (dfs[t] + 0.5))
            * doc[t]
            * 2.2
            / (doc[t] + normal)
            * count
            for t, count in q.items()
            if doc[t]
        )
    return result
