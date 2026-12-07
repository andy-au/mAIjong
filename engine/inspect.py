"""Inspect one hand: shanten, waits, discards and what a win would be worth.

This is the shared core of the validation interfaces: the CLI
(`python -m engine.inspect "123m 456m ..."`) and the backend's `/api/inspect`
both call `analyse`, so the command line and the web page cannot drift apart.

Modified in this fork: the whole module is new in this fork.  The shanten and
the waits are meld-aware (the melds hold copies the concealed part can no
longer use), and the tai comes from the rules profile, so the same hand can be
read under `taiwan-standard` and under `maijong-compat`.
"""

from __future__ import annotations

from typing import Any

from engine import tiles
from engine.hand import Meld, MeldType, meld_counts
from engine.profile import Profile, default_profile, get_profile
from engine.score import WinContext, score_hand
from engine.shanten import discard_table, shanten, uke_ire

__all__ = ["analyse", "parse_melds", "main"]


def parse_melds(spec: str) -> list[Meld]:
    """Parse melds written as `chi 123m`, `pon 5m`, `kong 5m` (one per line).

    A pon and a kong may name their kind once (`pon 5m`); a chi has to name
    its three tiles (`chi 123m`).
    """
    melds: list[Meld] = []
    for raw in spec.splitlines():
        line = raw.strip()
        if not line:
            continue
        head, _, rest = line.partition(" ")
        kind = head.lower()
        ts = tuple(tiles.parse(rest.strip()))
        if kind == "chi":
            if len(ts) != 3:
                raise ValueError(f"吃要三張牌（{rest.strip()!r}）")
            melds.append(Meld(MeldType.CHI, ts, called=ts[0]))
        elif kind == "pon":
            if len(ts) == 1:
                ts = ts * 3
            if len(ts) != 3:
                raise ValueError(f"碰要三張牌（{rest.strip()!r}）")
            melds.append(Meld(MeldType.PON, ts, called=ts[0]))
        elif kind == "kong":
            if len(ts) == 1:
                ts = ts * 4
            if len(ts) != 4:
                raise ValueError(f"槓要四張牌（{rest.strip()!r}）")
            melds.append(Meld(MeldType.AN_KONG, ts))
        else:
            raise ValueError(f"unknown meld kind {head!r} (use chi/pon/kong)")
    return melds



def _win(
    concealed: list[int],
    melds: list[Meld],
    win_tile: int,
    prof: Profile,
    seat_wind: int,
    round_wind: int,
    self_draw: bool,
) -> dict[str, Any]:
    """What the hand is worth when it wins on `win_tile`."""
    ctx = WinContext(
        winner=0,
        dealer=1,
        dealer_streak=0,
        seat_wind=seat_wind,
        round_wind=round_wind,
        concealed=tuple(sorted([*concealed, win_tile])),
        melds=tuple(melds),
        flowers=(),
        win_tile=win_tile,
        loser=None if self_draw else 1,
        self_draw=self_draw,
        tile_from_other=not self_draw,
    )
    score = score_hand(ctx, prof)
    return {
        "tai": score.tai,
        "items": [{"id": i.id, "name": i.name, "tai": i.tai} for i in score.items],
    }


def analyse(
    concealed: list[int],
    melds: list[Meld] | tuple[Meld, ...] = (),
    *,
    profile: Profile | str | None = None,
    seat_wind: int = 0,
    round_wind: int = 0,
    self_draw: bool = False,
    win_tile: int | None = None,
) -> dict[str, Any]:
    """Shanten, waits and discards of one hand.

    A hand of 3n+2 tiles (the size before a discard) is ranked by discard; a
    hand of 3n+1 tiles (the size before a draw) is tenpai or not and lists its
    waiting tiles.  `win_tile` scores the hand as if it had won on that tile.
    """
    prof = get_profile(profile) if profile is not None else default_profile()
    melds = list(melds)
    counts = tiles.to_counts(concealed)
    n_melds = len(melds)
    fixed = meld_counts(melds)
    need = 3 * (5 - n_melds)
    size = len(concealed)
    if size not in (need + 1, need + 2):
        raise ValueError(f"手牌應有 {need + 1} 或 {need + 2} 張（目前 {size} 張）")
    if max(counts, default=0) > 4:
        raise ValueError("同一種牌超過四張")

    out: dict[str, Any] = {
        "tiles": size,
        "melds": n_melds,
        "profile": prof.name,
        "shanten": shanten(counts, n_melds, fixed),
        "hand": tiles.names(sorted(concealed)),
    }
    if win_tile is not None:
        out["win"] = _win(concealed, melds, win_tile, prof, seat_wind, round_wind, self_draw)

    if size == need + 2:
        table = discard_table(counts, n_melds, fixed)
        discards = []
        for t, (sh, uke) in sorted(table.items()):
            rest = list(concealed)
            rest.remove(t)
            live = sum(4 - counts[u] - fixed[u] + (1 if u == t else 0) for u in uke)
            entry: dict[str, Any] = {
                "tile": t,
                "name": tiles.name(t),
                "shanten_after": sh,
                "live": live,
            }
            if sh == 0:
                best = max(
                    (_win(rest, melds, w, prof, seat_wind, round_wind, self_draw)["tai"]
                     for w in uke),
                    default=None,
                )
                entry["waits"] = [
                    {
                        "tile": w,
                        "name": tiles.name(w),
                        "tai": _win(rest, melds, w, prof, seat_wind, round_wind,
                                   self_draw)["tai"],
                    }
                    for w in uke
                ]
                entry["best_tai"] = best
            discards.append(entry)
        discards.sort(key=lambda e: (e["shanten_after"], -e["live"], e["tile"]))
        out["discards"] = discards
    else:
        uke = uke_ire(counts, n_melds, fixed)
        out["waits"] = [
            {
                "tile": w,
                "name": tiles.name(w),
                "live": 4 - counts[w] - fixed[w],
                "tai": _win(concealed, melds, w, prof, seat_wind, round_wind,
                            self_draw)["tai"],
            }
            for w in uke
        ]
    return out


# ---------------------------------------------------------------------------
# command line
# ---------------------------------------------------------------------------

def _render(result: dict[str, Any]) -> str:
    lines = [
        f"手牌：{result['hand']}（{result['tiles']} 張，副露 {result['melds']} 組）",
        f"規則：{result['profile']}",
        f"向聽數：{result['shanten']}",
    ]
    if "win" in result:
        win = result["win"]
        detail = " + ".join(f"{i['name']} {i['tai']}" for i in win["items"]) or "無台"
        lines.append(f"假設和牌：{win['tai']} 台（{detail}）")
    if "waits" in result:
        if not result["waits"]:
            lines.append("聽牌：無")
        for w in result["waits"]:
            lines.append(
                f"  聽 {w['name']}（尚有 {w['live']} 張）→ {w['tai']} 台"
            )
    if "discards" in result:
        lines.append("打牌建議（依向聽數、有效牌排序）：")
        for d in result["discards"]:
            line = f"  打 {d['name']} → 向聽 {d['shanten_after']}"
            if d["shanten_after"] == 0:
                waits = "、".join(
                    f"{w['name']}({w['tai']} 台)" for w in d["waits"]
                )
                line += f"，聽 {waits}，有效牌 {d['live']} 張"
            lines.append(line)
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    import argparse
    import json

    ap = argparse.ArgumentParser(
        prog="python -m engine.inspect",
        description="檢查一副手牌的向聽數、聽牌與台數。",
    )
    ap.add_argument("hand", help='手牌，例如 "123m 456m 789m 123p 55p"')
    ap.add_argument("--melds", default="",
                    help='副露，每行一組，例如 "chi 123m" 或 "pon 5m"')
    ap.add_argument("--profile", default=None, help="規則 profile（預設 taiwan-standard）")
    ap.add_argument("--win", default=None, help="假設以這張牌和牌")
    ap.add_argument("--self-draw", action="store_true", help="假設自摸")
    ap.add_argument("--json", action="store_true", help="輸出 JSON")
    args = ap.parse_args(argv)

    try:
        concealed = tiles.parse(args.hand)
        melds = parse_melds(args.melds)
        win_tile = tiles.parse(args.win)[0] if args.win else None
        result = analyse(
            concealed,
            melds,
            profile=args.profile,
            self_draw=args.self_draw,
            win_tile=win_tile,
        )
    except (ValueError, IndexError) as e:
        print(f"錯誤：{e}")
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2) if args.json
          else _render(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
