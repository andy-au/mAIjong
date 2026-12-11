"""The tai table as data.

Added in this fork (the upstream engine hard-coded the tai table in `engine/score.py`).

Every scoring pattern has a stable id, a Chinese name, a category, a default value and
the set of patterns it *replaces* (the supersede relation).  The value of each pattern is
read from a rules profile (see `engine/profile.py`), so changing the rules of the
platform is a JSON edit rather than a code change.

The supersede relation is a directed acyclic graph: "門清自摸 replaces 門清 + 自摸",
"大三元 replaces 三元刻", "字一色 replaces 碰碰胡".  A pattern that is replaced is dropped
from the breakdown instead of being counted twice.
"""

from __future__ import annotations

from dataclasses import dataclass

# categories (kept in English: they are keys, the Chinese label lives in `name`)
CAT_BASIC = "basic"  # 自摸 / 門清 / 宣告聽牌
CAT_SHAPE = "shape"  # 暗刻 / 碰碰胡 / 平胡 / 全求人
CAT_FLUSH = "flush"  # 清一色 / 湊一色 / 字一色
CAT_HONOR = "honor"  # 圈風 / 門風 / 三元 / 四喜
CAT_FLOWER = "flower"  # 正花 / 花槓 / 八仙過海
CAT_WAIT = "wait"  # 地聽 / 天聽 / 中洞 / 邊張 / 單釣
CAT_SPECIAL = "special"  # 天胡 / 地胡 / 人胡 / 搶槓 / 槓上開花 / 海底撈月
CAT_DEALER = "dealer"  # 莊家 / 連莊拉莊


@dataclass(frozen=True, slots=True)
class Pattern:
    """One entry of the tai table."""

    id: str
    name: str
    category: str
    default_tai: int
    supersedes: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "name": self.name,
            "category": self.category,
            "default_tai": self.default_tai,
            "supersedes": list(self.supersedes),
        }


def _p(
    pid: str, name: str, category: str, tai: int, supersedes: tuple[str, ...] = ()
) -> Pattern:
    return Pattern(pid, name, category, tai, supersedes)


#: The full tai table.  Ids are stable: they are written into replays, into the API
#: payload (`tai_breakdown`) and into the frontend's translation table.
PATTERNS: dict[str, Pattern] = {
    p.id: p
    for p in (
        _p("T00", "屁胡", CAT_BASIC, 0),
        _p("T01", "莊家", CAT_DEALER, 1),
        _p("T02", "連莊拉莊", CAT_DEALER, 1),
        _p("T03", "宣告聽牌", CAT_BASIC, 1),
        _p("T04", "自摸", CAT_BASIC, 1),
        _p("T05", "門清", CAT_BASIC, 1),
        _p("T06", "門清自摸", CAT_BASIC, 3, ("T05", "T04")),
        _p("T07", "圈風刻", CAT_HONOR, 1),
        _p("T08", "門風刻", CAT_HONOR, 1),
        _p("T09", "三元刻", CAT_HONOR, 1),
        _p("T10", "正花", CAT_FLOWER, 1),
        _p("T11", "花槓", CAT_FLOWER, 2),
        _p("T12", "配牌花胡", CAT_FLOWER, 4),
        _p("T13", "八仙過海", CAT_FLOWER, 8),
        _p("T14", "七搶一", CAT_FLOWER, 8),
        _p("T15", "天胡", CAT_SPECIAL, 24, ("T06", "T05", "T04")),
        _p("T16", "地胡", CAT_SPECIAL, 16, ("T06", "T05", "T04")),
        _p("T17", "人胡", CAT_SPECIAL, 8),
        _p("T18", "地聽", CAT_WAIT, 8, ("T05",)),
        _p("T19", "大四喜", CAT_HONOR, 16, ("T07", "T08", "T20")),
        _p("T20", "小四喜", CAT_HONOR, 8),
        _p("T21", "大三元", CAT_HONOR, 8, ("T09", "T22")),
        _p("T22", "小三元", CAT_HONOR, 4, ("T09",)),
        _p("T23", "字一色", CAT_FLUSH, 16, ("T29",)),
        _p("T24", "清一色", CAT_FLUSH, 8),
        _p("T25", "湊一色", CAT_FLUSH, 4),
        _p("T26", "五暗刻", CAT_SHAPE, 8, ("T27", "T28")),
        _p("T27", "四暗刻", CAT_SHAPE, 5, ("T28",)),
        _p("T28", "三暗刻", CAT_SHAPE, 2),
        _p("T29", "碰碰胡", CAT_SHAPE, 4),
        _p("T30", "平胡", CAT_SHAPE, 2),
        _p("T31", "全求人", CAT_SHAPE, 2),
        _p("T32", "半求人", CAT_SHAPE, 1),
        _p("T33", "中洞", CAT_WAIT, 1),
        _p("T34", "邊張", CAT_WAIT, 1),
        _p("T35", "單釣", CAT_WAIT, 1),
        _p("T36", "搶槓", CAT_SPECIAL, 1),
        _p("T37", "槓上開花", CAT_SPECIAL, 1),
        _p("T38", "海底撈月", CAT_SPECIAL, 1),
        _p("T39", "天聽", CAT_WAIT, 16),
        _p("T40", "河底撈魚", CAT_SPECIAL, 1),
        _p("T41", "嚦咕嚦咕", CAT_SHAPE, 8),
        _p("T42", "MIGI", CAT_WAIT, 8, ("T03", "T05")),
    )
}

#: id → Chinese name (kept for callers that only need the label).
TAI_NAMES: dict[str, str] = {pid: p.name for pid, p in PATTERNS.items()}
TAI_NAMES.update({
    "H01": "平糊", "H02": "正花", "H03": "無花", "H04": "自摸",
    "H05": "三元牌", "H06": "門風刻", "H07": "圈風刻", "H08": "搶槓",
    "H09": "海底撈月", "H10": "門前清", "H11": "花槓", "H12": "槓上自摸",
    "H13": "混一色", "H14": "對對糊", "H15": "小三元", "H16": "花么",
    "H17": "大三元", "H18": "清一色", "H19": "四暗刻", "H20": "全番子",
    "H21": "大四喜", "H22": "十八羅漢", "H23": "清么九", "H24": "天糊",
    "H25": "地糊", "H26": "人糊", "H27": "十三么", "H28": "九子連環",
    "H29": "花糊",
})

#: Display order of the breakdown, roughly the order a player reads a hand.
TAI_ORDER: tuple[str, ...] = (
    "T15", "T16", "T17", "T18", "T39", "T42",
    "T03", "T06", "T05", "T04",
    "T19", "T20", "T07", "T08",
    "T21", "T22", "T09",
    "T23", "T24", "T25",
    "T26", "T27", "T28", "T29", "T30", "T31", "T32", "T41",
    "T33", "T34", "T35",
    "T36", "T37", "T38", "T40",
    "T13", "T14", "T12", "T11", "T10",
    "T00", "T01", "T02",
)


def pattern(pid: str) -> Pattern:
    """Look up a pattern by id."""
    try:
        return PATTERNS[pid]
    except KeyError:
        raise KeyError(f"unknown tai pattern {pid!r}") from None


def is_pattern_id(pid: str) -> bool:
    return pid in PATTERNS


def order_index(pid: str) -> int:
    """Position of a pattern in the display order (unknown ids sort last)."""
    try:
        return TAI_ORDER.index(pid)
    except ValueError:
        return len(TAI_ORDER)
