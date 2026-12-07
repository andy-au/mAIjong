"""Differential test against the SkyEye-FAST/taiwan-mahjong reference library.

The reference is an independent Kotlin implementation of the same Taiwanese
sixteen-tile hand structure (Apache-2.0, Maven Central `top.skyeyefast:taiwan-mahjong`).
This script drives it through a small Java probe and compares three structural
answers that both implementations must agree on:

* the shanten number,
* the winning (waiting) kinds of a sixteen-tile hand,
* every winning shape (five groups plus a pair) of a seventeen-tile hand.

The scoring rules are *not* compared here: the two projects deliberately price
the same hands differently (this fork's rules live in `config/profiles/*.json`).
With `--scoring` the *patterns* of a winning hand are compared, but only the
twelve that both projects read the same way (`SCORING_MAP` below); the price
of a pattern is the fork's own business.

With `--melds` the harness also compares hands that already have melds.  The
reference's shanten honours the copies a meld holds (`Hand.fixedCounts`), so
the melded cases are the ones that catch a shanten that ignores the wall.
The reference's `waitingTiles`/`winningShapes` decompose the concealed part
alone and therefore return nothing for a melded hand; only the shanten is
comparable there.

Usage:
    python scripts/diff_reference.py --cases 20000 [--melds] [--scoring]
                                     [--jar PATH] [--ref-dir PATH]

The jar and the Kotlin standard library are downloaded on demand into
`.reference/` unless `--jar`/`--stdlib` point somewhere else.
"""

from __future__ import annotations

import argparse
import random
import subprocess
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from engine import tiles  # noqa: E402
from engine.hand import Meld, MeldType, meld_counts  # noqa: E402
from engine.hu import decompositions  # noqa: E402
from engine.score import WinContext, detected_patterns  # noqa: E402
from engine.shanten import shanten  # noqa: E402
from engine.ting import waiting_tiles  # noqa: E402

REF_VERSION = "0.2.0"
MAVEN = "https://repo1.maven.org/maven2"
JAR_URL = f"{MAVEN}/top/skyeyefast/taiwan-mahjong/{REF_VERSION}/taiwan-mahjong-{REF_VERSION}.jar"
STDLIB_URL = f"{MAVEN}/org/jetbrains/kotlin/kotlin-stdlib/2.0.21/kotlin-stdlib-2.0.21.jar"
REPO_URL = "https://github.com/SkyEye-FAST/taiwan-mahjong.git"

PROBE_SOURCE = r"""
import top.skyeyefast.taiwan.DrawOrigin;
import top.skyeyefast.taiwan.Flower;
import top.skyeyefast.taiwan.Group;
import top.skyeyefast.taiwan.GroupType;
import top.skyeyefast.taiwan.Hand;
import top.skyeyefast.taiwan.OpeningWin;
import top.skyeyefast.taiwan.ReadyDeclaration;
import top.skyeyefast.taiwan.TaiAward;
import top.skyeyefast.taiwan.TaiwanMahjong;
import top.skyeyefast.taiwan.TaiwanProfiles;
import top.skyeyefast.taiwan.TaiwanScore;
import top.skyeyefast.taiwan.TaiwanScoring;
import top.skyeyefast.taiwan.WinContext;
import top.skyeyefast.taiwan.WinMethod;
import top.skyeyefast.taiwan.WinningShape;

import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.io.PrintStream;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Set;
import java.util.TreeSet;

public final class RefProbe {

    public static void main(String[] args) {
        BufferedReader in = new BufferedReader(new InputStreamReader(System.in));
        PrintStream out = new PrintStream(System.out);
        try {
            String line;
            while ((line = in.readLine()) != null) {
                line = line.trim();
                if (line.isEmpty()) continue;
                try {
                    out.println(handle(line));
                } catch (Throwable t) {
                    out.println("ERR " + t.getClass().getSimpleName() + ": " + t.getMessage());
                }
            }
        } catch (Exception e) {
            e.printStackTrace();
        }
        out.flush();
    }

    private static String handle(String line) {
        int semi = line.indexOf(';');
        String head = semi < 0 ? line : line.substring(0, semi);
        String meldSpec = semi < 0 ? "" : line.substring(semi + 1);
        String[] parts = head.trim().split("\\s+");
        String query = parts[0];
        if (query.equals("patterns")) {
            // the last number is the winning kind, the others are the concealed hand
            int win = Integer.parseInt(parts[parts.length - 1]);
            List<Integer> pre = new ArrayList<>();
            for (int i = 1; i < parts.length - 1; i++) pre.add(Integer.parseInt(parts[i]));
            Hand scored = new Hand(pre, new ArrayList<>());
            WinContext context = new WinContext(
                WinMethod.DISCARD, 27, 27, 1, Collections.<Flower>emptySet(),
                DrawOrigin.ORDINARY, false, OpeningWin.NONE, ReadyDeclaration.NONE);
            List<TaiwanScore> scores = TaiwanScoring.candidates(
                scored, win, context, TaiwanProfiles.POCKET_COMMON);
            Set<String> names = new TreeSet<>();
            for (TaiwanScore s : scores) {
                for (TaiAward a : s.getAwards()) names.add(a.getPattern().name());
            }
            StringBuilder sb = new StringBuilder();
            for (String n : names) {
                if (sb.length() > 0) sb.append(',');
                sb.append(n);
            }
            return sb.toString();
        }
        List<Integer> concealed = new ArrayList<>();
        for (int i = 1; i < parts.length; i++) concealed.add(Integer.parseInt(parts[i]));
        List<Group> melds = parseMelds(meldSpec);
        Hand hand = new Hand(concealed, melds);
        switch (query) {
            case "shanten":
                return Integer.toString(TaiwanMahjong.shanten(hand));
            case "wait": {
                Set<Integer> waits = TaiwanMahjong.waitingTiles(hand);
                StringBuilder sb = new StringBuilder();
                for (int w : waits) {
                    if (sb.length() > 0) sb.append(' ');
                    sb.append(w);
                }
                return sb.toString();
            }
            case "shapes": {
                List<WinningShape> shapes = TaiwanMahjong.winningShapes(hand);
                List<String> lines = new ArrayList<>();
                for (WinningShape s : shapes) lines.add(canonical(s));
                Collections.sort(lines);
                StringBuilder sb = new StringBuilder();
                for (int i = 0; i < lines.size(); i++) {
                    if (i > 0) sb.append(';');
                    sb.append(lines.get(i));
                }
                return sb.toString();
            }
            default:
                return "ERR unknown query " + query;
        }
    }

    private static String canonical(WinningShape s) {
        List<String> groups = new ArrayList<>();
        for (Group g : s.getGroups()) {
            groups.add((g.getType() == GroupType.SEQUENCE ? "S" : "T") + g.getKind());
        }
        Collections.sort(groups);
        return "pair=" + s.getPair() + "|" + String.join(",", groups);
    }

    private static List<Group> parseMelds(String spec) {
        List<Group> melds = new ArrayList<>();
        if (spec.isBlank()) return melds;
        for (String item : spec.split(",")) {
            String[] kv = item.split(":");
            int kind = Integer.parseInt(kv[0]);
            GroupType type;
            switch (kv[1]) {
                case "T": type = GroupType.TRIPLET; break;
                case "S": type = GroupType.SEQUENCE; break;
                case "K": type = GroupType.CONCEALED_KONG; break;
                case "O": type = GroupType.OPEN_KONG; break;
                case "A": type = GroupType.ADDED_KONG; break;
                default: throw new IllegalArgumentException("bad meld type " + kv[1]);
            }
            melds.add(new Group(type, kind));
        }
        return melds;
    }
}
"""


def download(url: str, dest: Path) -> Path:
    if dest.exists():
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    print(f"downloading {url} -> {dest}")
    with urllib.request.urlopen(url) as response, dest.open("wb") as out:
        out.write(response.read())
    return dest


def build_probe(work: Path, jar: Path, stdlib: Path) -> Path:
    probe_dir = work / "probe"
    probe_dir.mkdir(parents=True, exist_ok=True)
    source = probe_dir / "RefProbe.java"
    source.write_text(PROBE_SOURCE, encoding="utf-8")
    classes = probe_dir / "classes"
    classes.mkdir(exist_ok=True)
    subprocess.run(
        ["javac", "-cp", str(jar), "-d", str(classes), str(source)],
        check=True,
    )
    return classes


def random_hand(rng: random.Random, size: int) -> list[int]:
    wall = list(range(34)) * 4
    rng.shuffle(wall)
    return sorted(wall[:size])


def meld_spec(melds: list[Meld]) -> str:
    """The probe's meld notation: kind followed by S (chi), T (pon) or K (kong)."""
    out = []
    for m in melds:
        if m.type is MeldType.CHI:
            out.append(f"{m.base_tile}:S")
        elif m.type is MeldType.PON:
            out.append(f"{m.base_tile}:T")
        else:
            out.append(f"{m.base_tile}:K")
    return ",".join(out)


def random_melded_hand(rng: random.Random) -> tuple[list[int], list[Meld]] | None:
    """A legal concealed part plus melds.

    The melds take copies out of the wall, so the concealed part may only use
    what is left.  Returns (concealed tiles, melds) or None when the melds
    could not be drawn.
    """
    n_melds = rng.randrange(1, 5)
    used = [0] * 34
    melds: list[Meld] = []
    for _ in range(n_melds):
        for _try in range(200):
            roll = rng.random()
            if roll < 0.45:  # chi
                base = rng.choice(
                    [r for r in range(9)]
                    + [r for r in range(9, 18)]
                    + [r for r in range(18, 27)]
                )
                if base % 9 > 6 or any(used[base + i] >= 4 for i in range(3)):
                    continue
                for i in range(3):
                    used[base + i] += 1
                melds.append(Meld(MeldType.CHI, (base, base + 1, base + 2)))
                break
            if roll < 0.85:  # pon
                kind = rng.randrange(34)
                if used[kind] > 1:
                    continue
                used[kind] += 3
                melds.append(Meld(MeldType.PON, (kind, kind, kind)))
                break
            kind = rng.randrange(34)  # kong
            if used[kind]:
                continue
            used[kind] += 4
            melds.append(Meld(MeldType.AN_KONG, (kind, kind, kind, kind)))
            break
        else:
            return None
    size = 16 - 3 * n_melds + rng.randrange(2)  # a 3n+1 or a 3n+2 hand
    pool: list[int] = []
    for t in range(34):
        pool.extend([t] * (4 - used[t]))
    if len(pool) < size:
        return None
    return sorted(rng.sample(pool, size)), melds


def ours_shapes(hand: list[int]) -> str:
    counts = tiles.to_counts(hand)
    out = []
    for d in decompositions(counts, 0):
        groups = sorted(
            ("S" if g.kind == "S" else "T") + str(g.tile) for g in d.groups
        )
        out.append(f"pair={d.pair}|" + ",".join(groups))
    return ";".join(sorted(out))


# The patterns both implementations have to agree on.  The reference names its
# patterns, this fork numbers them; the pairs below are the same rule.  The
# patterns that need a context (the wind of the seat, the flowers, the timing
# of the win) are left out, and so is 平胡: the reference's profile only asks
# for five sequences, this fork's profile also wants a two-sided wait.
SCORING_MAP = {
    "ALL_HONORS": "T23",
    "FULL_FLUSH": "T24",
    "HALF_FLUSH": "T25",
    "ALL_TRIPLETS": "T29",
    "BIG_FOUR_WINDS": "T19",
    "SMALL_FOUR_WINDS": "T20",
    "BIG_THREE_DRAGONS": "T21",
    "SMALL_THREE_DRAGONS": "T22",
    "FIVE_CONCEALED_TRIPLETS": "T26",
    "FOUR_CONCEALED_TRIPLETS": "T27",
    "THREE_CONCEALED_TRIPLETS": "T28",
    "CONCEALED": "T05",
}
OURS_IDS = set(SCORING_MAP.values())


HONORS = list(range(27, 34))
SUIT = list(range(9))
# The kinds a random hand may use.  A hand drawn from the whole wall hardly
# ever shows 字一色, 清一色 or 大四喜, so the harness also draws from pools that
# make those patterns likely.
KIND_POOLS: list[list[int]] = [
    list(range(34)),
    HONORS,
    SUIT,
    SUIT + HONORS,
    HONORS + list(range(9, 18)),
    list(range(31, 34)) + SUIT,
]


def random_winning_hand(
    rng: random.Random, pool: list[int] | None = None
) -> tuple[list[int], int] | None:
    """A random complete hand (five groups and a pair) and its winning tile."""
    kinds = pool if pool is not None else list(range(34))
    seq_bases = [
        b for b in kinds if b < 27 and b % 9 <= 6 and b + 1 in kinds and b + 2 in kinds
    ]
    used = [0] * 34
    hand: list[int] = []
    for _ in range(5):
        for _try in range(200):
            if seq_bases and rng.random() < 0.5:  # a sequence
                base = rng.choice(seq_bases)
                if any(used[base + i] >= 4 for i in range(3)):
                    continue
                for i in range(3):
                    used[base + i] += 1
                hand.extend([base, base + 1, base + 2])
                break
            kind = rng.choice(kinds)  # a triplet
            if used[kind] + 3 > 4:
                continue
            used[kind] += 3
            hand.extend([kind] * 3)
            break
        else:
            return None
    for _try in range(200):
        kind = rng.choice(kinds)
        if used[kind] + 2 <= 4:
            used[kind] += 2
            hand.extend([kind] * 2)
            break
    else:
        return None
    win = rng.choice(hand)
    pre = list(hand)
    pre.remove(win)
    return sorted(pre), win


def ours_patterns(pre: list[int], win: int) -> str:
    """The comparable pattern ids of a winning hand, sorted."""
    ctx = WinContext(
        winner=0,
        dealer=0,
        dealer_streak=0,
        seat_wind=27,
        round_wind=27,
        concealed=tuple(pre + [win]),
        melds=(),
        flowers=(),
        win_tile=win,
        self_draw=False,
        tile_from_other=True,
    )
    return " ".join(sorted(detected_patterns(ctx) & OURS_IDS))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", type=int, default=20000)
    parser.add_argument("--melds", action="store_true",
                        help="also compare hands that already have melds")
    parser.add_argument("--scoring", action="store_true",
                        help="also compare the patterns of a winning hand")
    parser.add_argument("--seed", type=int, default=20261207)
    parser.add_argument("--work", type=Path, default=ROOT / ".reference")
    parser.add_argument("--jar", type=Path)
    parser.add_argument("--stdlib", type=Path)
    args = parser.parse_args()

    work = args.work
    jar = args.jar or download(JAR_URL, work / f"taiwan-mahjong-{REF_VERSION}.jar")
    stdlib = args.stdlib or download(STDLIB_URL, work / "kotlin-stdlib-2.0.21.jar")
    classes = build_probe(work, jar, stdlib)

    rng = random.Random(args.seed)
    cases: list[str] = []
    expectations: list[tuple[str, str, str]] = []

    # sixteen-tile hands: shanten and waiting kinds
    for _ in range(args.cases):
        hand = random_hand(rng, 16)
        counts = tiles.to_counts(hand)
        line = "wait " + " ".join(str(t) for t in hand)
        cases.append(line)
        expectations.append(
            ("wait", line, " ".join(str(t) for t in waiting_tiles(counts, 0)))
        )
        line = "shanten " + " ".join(str(t) for t in hand)
        cases.append(line)
        expectations.append(
            ("shanten", line, str(shanten(counts, 0)))
        )

    # seventeen-tile hands: the winning shapes
    for _ in range(args.cases // 4):
        hand = random_hand(rng, 17)
        line = "shapes " + " ".join(str(t) for t in hand)
        cases.append(line)
        expectations.append(("shapes", line, ours_shapes(hand)))

    # melded hands: the shanten has to know which copies the melds hold
    if args.melds:
        for _ in range(args.cases):
            case = random_melded_hand(rng)
            if case is None:
                continue
            hand, melds = case
            counts = tiles.to_counts(hand)
            line = (
                "shanten "
                + " ".join(str(t) for t in hand)
                + ";"
                + meld_spec(melds)
            )
            cases.append(line)
            expectations.append(
                (
                    "shanten",
                    line,
                    str(shanten(counts, len(melds), meld_counts(melds))),
                )
            )

    # winning hands: the patterns the two implementations find
    if args.scoring:
        for i in range(args.cases):
            pool = KIND_POOLS[i % len(KIND_POOLS)]
            case = random_winning_hand(rng, pool)
            if case is None:
                continue
            pre, win = case
            line = "patterns " + " ".join(str(t) for t in pre) + " " + str(win)
            cases.append(line)
            expectations.append(("patterns", line, ours_patterns(pre, win)))

    proc = subprocess.run(
        [
            "java",
            "-cp",
            f"{jar}:{stdlib}:{classes}",
            "RefProbe",
        ],
        input="\n".join(cases) + "\n",
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        print(proc.stderr, file=sys.stderr)
        return 1
    lines = proc.stdout.splitlines()
    if len(lines) != len(cases):
        print(f"expected {len(cases)} answers, got {len(lines)}", file=sys.stderr)
        return 1

    mismatches = 0
    skipped = 0
    by_kind: dict[str, int] = {}
    for (kind, case, expected), actual in zip(expectations, lines, strict=True):
        if actual.startswith("ERR"):
            # the reference refused the hand (an illegal one): skip it
            skipped += 1
            continue
        if kind == "shapes":
            expected_set = set(expected.split(";")) if expected else set()
            actual_set = set(actual.split(";")) if actual else set()
            ok = expected_set == actual_set
        elif kind == "patterns":
            expected_set = set(expected.split())
            actual_set = {
                SCORING_MAP[n] for n in actual.split(",") if n in SCORING_MAP
            }
            ok = expected_set == actual_set
        else:
            ok = expected.strip() == actual.strip()
        if not ok:
            mismatches += 1
            by_kind[kind] = by_kind.get(kind, 0) + 1
            if mismatches <= 20:
                print(f"MISMATCH [{kind}] {case}")
                print(f"  ours: {expected}")
                print(f"  ref : {actual}")
                if kind == "patterns":
                    print(f"  only ours: {sorted(expected_set - actual_set)}")
                    print(f"  only ref : {sorted(actual_set - expected_set)}")

    total = len(cases) - skipped
    print(f"\n{total - mismatches}/{total} cases agree with the reference "
          f"({REF_VERSION}, Apache-2.0)")
    if skipped:
        print(f"{skipped} cases skipped (the reference rejected the hand)")
    if by_kind:
        print(f"mismatches by kind: {by_kind}")
    return 1 if mismatches else 0


if __name__ == "__main__":
    raise SystemExit(main())
