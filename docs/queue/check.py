"""Independent fixtures for the print-queue benchmark."""

import argparse
import json
from copy import deepcopy
from itertools import product
from pathlib import Path
from random import Random

ROOT = Path(__file__).parent
SLOTS = [*range(540, 720), *range(780, 1020)]
LABELS = ["urgent", "hot", "normal", "standard", "bulk", "economy"]


def rank(label):
    key = label.lower().strip()
    return LABELS.index(key) // 2 if key in LABELS else -1


def duration(pages, copies, duplex, rate):
    sheets = len(range(0, pages, 2 if duplex else 1)) * copies
    return (
        3 + 2 * duplex + len(range(0, sheets, rate)) + 4 * len(range(250, sheets, 250))
    )


def finish(start, duration):
    offset = SLOTS.index(start % 1440)
    days, last = divmod(offset + duration - 1, len(SLOTS))
    return (start // 1440 + days) * 1440 + SLOTS[last] + 1


def job(name="a", label="hot", pages=1, copies=1, duplex=False):
    return {
        "id": name,
        "label": label,
        "pages": pages,
        "copies": copies,
        "duplex": duplex,
    }


def schedules():
    yield [], 1020, 1
    for start in (
        0,
        539,
        540,
        716,
        717,
        719,
        720,
        779,
        780,
        1016,
        1019,
        1020,
        1440,
        2460,
    ):
        yield [job("z"), job("a", " urgent "), job("A", "eCoNomY")], start, 30
    yield [job("big", "hot", 420000000 - 3), job("next", "hot")], 540, 1
    random = Random(721)
    for _ in range(100):
        jobs = [
            job(
                str(20 - i),
                random.choice(LABELS),
                random.randint(1, 1200),
                random.randint(1, 5),
                random.choice([False, True]),
            )
            for i in range(random.randint(1, 12))
        ]
        yield jobs, random.randrange(4320), random.randrange(1, 100)


def expected(jobs, start, rate):
    now = start
    rows = []
    totals = {0: 0, 1: 0, 2: 0}
    for j in sorted(jobs, key=lambda x: rank(x["label"])):
        while now % 1440 not in SLOTS:
            now += 1
        length = duration(j["pages"], j["copies"], j["duplex"], rate)
        end = finish(now, length)
        rows.append({"id": j["id"], "start": now, "end": end, "minutes": length})
        now = end
        totals[rank(j["label"])] += length
    return {
        "rows": rows,
        "end": now,
        "idle": now - start - sum(totals.values()),
        "by_rank": totals,
    }


def invalid():
    for x in (None, (), "abc", {}, [None], [job(), job()], [{**job(), "extra": 1}]):
        yield (x,)
    for field in job():
        yield ([{k: v for k, v in job().items() if k != field}],)
    for field, values in {
        "id": ["", " ", "z ", " a", 1, None, []],
        "label": ["bad", "", 0, None, []],
        "pages": [0, -1, False, True, 1.5, "3", None],
        "copies": [0, -1, True, 1.0, None],
        "duplex": [0, 1, None, "yes"],
    }.items():
        for x in values:
            yield ([{**job(), field: x}],)
    for x in (-1, True, False, 0.1, None, "0"):
        yield [], x, 30
        yield [], 540, x
    yield [], 0, 0


def helpers():
    for x in LABELS + [
        "  HoT",
        "unknown",
        "standardx",
        "",
        "  Urgent  ",
        "Bulk ",
        "ECONOMY",
    ]:
        yield "rank", (x,), rank(x)
    for args in product(
        [1, 2, 3, 249, 250, 251, 499, 500, 501], [1, 2, 3], [True, False], [1, 7, 30]
    ):
        yield "duration", args, duration(*args)
    for args in product(
        [540, 600, 719, 780, 1019, 1980, 2220, 2459],
        [1, 2, 119, 120, 179, 180, 181, 240, 241, 419, 420, 421, 840, 841, 420000001],
    ):
        yield "finish", args, finish(*args)


def check_fixtures():
    for fn in (rank, duration, finish):
        spec = json.loads((ROOT / "examples" / (fn.__name__ + ".json")).read_bytes())
        for args, want in spec["examples"] + spec["hidden"]:
            assert fn(*args) == want, (args, want, fn(*args))


def run(module):
    results = {}

    def record(group, ok):
        count = results.setdefault(group, [0, 0])
        count[0] += int(ok)
        count[1] += 1

    for name, args, want in helpers():
        try:
            value = getattr(module, name)(*args)
            ok = type(value) is int and value == want
        except Exception:  # noqa: BLE001 - score any candidate exception as a failure
            ok = False
        record(name, ok)
    for jobs, start, rate in schedules():
        saved = deepcopy(jobs)
        want = expected(jobs, start, rate)
        try:
            got = module.plan(jobs, start, rate)
            ok = (
                got == want
                and saved == jobs
                and json.dumps(got, sort_keys=True) == json.dumps(want, sort_keys=True)
            )
        except Exception:  # noqa: BLE001 - score any candidate exception as a failure
            ok = False
        record("plan", ok)
    try:
        ok = module.plan([job()]) == expected([job()], 540, 30)
    except Exception:  # noqa: BLE001 - score any candidate exception as a failure
        ok = False
    record("plan", ok)
    for args in invalid():
        saved = deepcopy(args)
        try:
            module.plan(*args)
        except ValueError:
            ok = args == saved
        except Exception:  # noqa: BLE001 - score any candidate exception as a failure
            ok = False
        else:
            ok = False
        record("invalid", ok)
    return results


def audit():
    data = json.loads((ROOT / "results.json").read_text())
    assert [(r["arm"], r["pair"]) for r in data["runs"]] == [
        ("direct", 1),
        ("replay", 1),
        ("replay", 2),
        ("direct", 2),
    ]
    cases = (
        sum(1 for _ in helpers())
        + sum(1 for _ in schedules())
        + 1
        + sum(1 for _ in invalid())
    )
    assert cases == 465
    print("Original two pairs")
    report(data["runs"], cases)

    followup = json.loads((ROOT / "followup.json").read_text())
    direct, replay = followup["runs"]
    assert (direct["arm"], replay["arm"]) == ("direct", "replay")
    assert (direct["batches"], replay["batches"]) == (0, 1)
    assert direct["tests_passed"] and replay["tests_passed"]
    print("One-command follow-up")
    report(followup["runs"], cases)


def report(runs, cases):
    for arm in ("direct", "replay"):
        rows = [row for row in runs if row["arm"] == arm]
        for row in rows:
            assert 0 <= row["cached"] <= row["input"]
            assert row["checks"] == cases and row["tests"] > 0
        tokens = sum(r["input"] + r["output"] for r in rows)
        fresh = tokens - sum(r["cached"] for r in rows)
        seconds = sum(r["seconds"] for r in rows)
        print(
            f"{arm:7} {tokens:,} total   {fresh:,} excluding cached input   {seconds:.2f}s"
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--planner",
        action="store_true",
        help="score a trusted planner.py on the Python import path",
    )
    check_fixtures()
    if parser.parse_args().planner:
        import planner

        scores = run(planner)
        print(json.dumps(scores))
        if any(passed != total for passed, total in scores.values()):
            raise SystemExit(1)
    else:
        audit()
