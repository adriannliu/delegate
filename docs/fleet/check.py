"""Offline fleet oracle extending the original queue checks."""

import json
from copy import deepcopy
from pathlib import Path
from random import Random

from docs.queue import check as queue


def printer(name="p", rate=30, ready=0):
    return {"id": name, "rate": rate, "ready": ready}


def expected(jobs, printers, start):
    # Independently schedule each candidate by recomputing its entire assigned queue.
    assigned = {p["id"]: [] for p in printers}
    plans = {}
    rows = []
    for job in sorted(jobs, key=lambda j: queue.rank(j["label"])):
        choices = []
        for i, p in enumerate(printers):
            plan = queue.expected(
                assigned[p["id"]] + [job], max(start, p["ready"]), p["rate"]
            )
            row = plan["rows"][-1]
            choices.append((row["end"], row["start"], i, plan))
        _, _, index, plan = min(choices)
        name = printers[index]["id"]
        assigned[name].append(job)
        plans[name] = plan
        rows.append(dict(plan["rows"][-1], printer=name))
    loads = {}
    totals = {0: 0, 1: 0, 2: 0}
    for name, tasks in assigned.items():
        end = plans[name]["end"] if tasks else start
        work = 0
        if tasks:
            for rank, minutes in plans[name]["by_rank"].items():
                totals[rank] += minutes
                work += minutes
        loads[name] = {
            "count": len(tasks),
            "minutes": work,
            "end": end,
            "idle": end - start - work,
        }
    return {
        "rows": rows,
        "end": max(load["end"] for load in loads.values()),
        "loads": loads,
        "by_rank": totals,
    }


def schedules():
    pair = [printer("z"), printer("a")]
    yield [], pair, 0
    yield [], [printer(ready=1440)], 777
    yield [queue.job()], pair, 540
    yield [queue.job(pages=2)], [printer("a", 2, 541), printer("z", 1, 540)], 540
    yield [queue.job(pages=3)], [printer("a", 3, 541), printer("z", 1, 540)], 540
    yield [queue.job("a"), queue.job("b")], pair, 719
    yield [queue.job("big", pages=420000000 - 3)], [printer(rate=1)], 540
    yield [queue.job("a")], [printer("a"), printer("b", ready=999999)], 720
    rng = Random(420)
    for jobs, start, _ in queue.schedules():
        fleet = [
            printer(
                str(99 - i),
                rng.choice((1, 7, 30, 30)),
                start + rng.choice((0, 0, 1, 180, 1440)),
            )
            for i in range(rng.randint(1, 4))
        ]
        yield jobs, fleet, start


def invalid():
    for bad in (
        None,
        (),
        "x",
        {},
        [],
        [None],
        [printer(), printer()],
        [dict(printer(), extra=1)],
    ):
        yield [], bad, 540
    for field in printer():
        yield [], [{k: v for k, v in printer().items() if k != field}], 540
    for field, values in {
        "id": ("", " a", "b ", 1, None, []),
        "rate": (False, True, 0, -1, 1.5, "1", None),
        "ready": (False, True, -1, 1.5, "1", None),
    }.items():
        for value in values:
            yield [], [printer("ok"), dict(printer(), **{field: value})], 540
    for args in queue.invalid():
        if len(args) <= 2:
            yield (
                args[0],
                [printer("p"), printer("q")],
                args[1] if len(args) == 2 else 540,
            )


def same(a, b):
    if type(a) is not type(b):
        return False
    if type(a) is dict:
        return a.keys() == b.keys() and all(same(a[k], b[k]) for k in a)
    if type(a) is list:
        return len(a) == len(b) and all(same(x, y) for x, y in zip(a, b))
    return a == b


def run(fleet):
    results = {}

    def record(name, args, want, bad=False):
        counts = results.setdefault(name + ("_invalid" if bad else ""), [0, 0])
        inputs = deepcopy(args)
        try:
            actual = getattr(fleet, name)(*inputs)
            ok = not bad and same(actual, want)
        except ValueError:
            ok = bad
        except Exception:  # noqa: BLE001 - score any candidate exception as a failure
            ok = False
        counts[0] += int(ok and same(inputs, args))
        counts[1] += 1

    for jobs, printers, start in schedules():
        plan = expected(jobs, printers, start)
        outages = {
            p["id"]: expected(jobs, printers[:i] + printers[i + 1 :], start)["end"]
            - plan["end"]
            if len(printers) > 1
            else None
            for i, p in enumerate(printers)
        }
        for name, want in (("dispatch", plan), ("outages", outages)):
            record(name, (jobs, printers, start), want)
            if start == 540:
                record(name, (jobs, printers), want)
    for args in invalid():
        for name in ("dispatch", "outages"):
            record(name, args, None, bad=True)
    return results


def audit():
    data = json.loads(Path(__file__).with_name("results.json").read_text())
    trial = json.loads(Path(__file__).with_name("worker-120b.json").read_text())
    cases = {key: pair[1] for key, pair in data["checks"]["direct"].items()}
    for model, scores in (
        ("20b", data["raw_scoring"]["diagnostic_checks"]),
        ("120b", trial["checks"]),
    ):
        assert {key: pair[1] for key, pair in scores.items()} == cases
        assert all(0 <= passed <= total for passed, total in scores.values())
        fleet = trial["fleet_with_direct_planner"][model]
        assert sum(pair[1] for pair in fleet.values()) == 400
        passed = sum(pair[0] for pair in scores.values())
        controlled = sum(pair[0] for pair in fleet.values())
        print(f"{model} raw {passed}/865   fleet with direct planner {controlled}/400")

    totals = {}
    for name in ("direct", "assisted"):
        row = data["sessions"][name]
        assert 0 <= row["cached"] <= row["input"] and row["output"] > 0
        scores = data["checks"][name]
        assert sum(pair[1] for pair in scores.values()) == 865
        assert all(passed == total for passed, total in scores.values())
        assert data["test_suites"][name] == {"direct": 7, "assisted": 7}
        total = row["input"] + row["output"]
        totals[name] = total - row["cached"]
        print(f"{name:8} {total:,} total   {totals[name]:,} excluding cached input")
    print(
        f"Lead token change excluding cached input {totals['assisted'] / totals['direct'] - 1:+.1%}"
    )


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--score", action="store_true", help="import trusted planner and fleet modules"
    )
    queue.check_fixtures()
    if parser.parse_args().score:
        import fleet
        import planner

        results = {**queue.run(planner), **run(fleet)}
        print(json.dumps(results))
        if any(passed != total for passed, total in results.values()):
            raise SystemExit(1)
    else:
        # The first two choices tie on finish. The earlier start beats list order.
        jobs = [queue.job(pages=2)]
        printers = [printer("a", 2, 541), printer("z", 1, 540)]
        assert expected(jobs, printers, 540)["rows"][0]["printer"] == "z"
        assert expected(jobs, printers[::-1], 540)["rows"][0]["printer"] == "z"
        assert (
            expected(jobs, [printer("z"), printer("a")], 540)["rows"][0]["printer"]
            == "z"
        )
        assert expected([], [printer(ready=900)], 540)["end"] == 540
        valid = sum(1 + (start == 540) for _, _, start in schedules())
        bad = sum(1 for _ in invalid())
        assert (valid, bad) == (130, 70)
        print(
            f"Fleet fixtures for two functions, {valid} valid and {bad} invalid per function"
        )
        audit()
