import json
from pathlib import Path

from skills.delegate.scripts import delegate as d


def score(task, answer):
    spec = json.loads(Path("examples", task + ".json").read_text())
    if task == "pages":
        spec["hidden"].extend(
            [
                [[9007199254740993, 2], 4503599627370497],
                [[18, 6], 3],
                [[19, 6], 4],
                [[17, 6], 3],
                [[0, 1], 0],
            ]
        )
    elif task == "labels":
        spec["hidden"].extend(
            [
                [[" wAiTiNG  "], 2],
                [["ready2"], 0],
                [["ready now"], 0],
                [["READY"], 1],
                [[" "], 0],
            ]
        )
    d.prepare(spec)
    result = d.check(spec, answer)
    if task == "tests":
        rows = result["review_expected_values"]
        if not all((1 if n < 1 else min(n, 100)) == y for [n], y in rows):
            raise ValueError("wrong expected value")
        return {
            "valid": len(rows),
            "covered": len({n for [n], y in rows} & {0, 1, 2, 99, 100, 101}),
        }
    return {"passed": result["examples"] + result["hidden"]}


def main():
    data = json.loads(Path(__file__).with_name("results.json").read_text())
    for task, row in data["workers"].items():
        print("worker", task, score(task, row["draft"]))

    for arm in ("direct", "skip", "replay"):
        runs = [r for r in data["runs"] if r["trial"].endswith("-" + arm)]
        assert sorted(r["trial"] for r in runs) == sorted(
            t + "-" + arm for t in data["workers"]
        )
        for row in runs:
            task = row["trial"].split("-")[0]
            result = score(task, row["answer"])
            if task == "tests":
                assert result["covered"] == 6
            assert 0 <= row["cached"] <= row["input"]
            assert row["previews"] == int(arm != "direct")
            assert row["sends"] == int(arm == "replay")
        total = sum(r["input"] + r["output"] for r in runs)
        fresh = total - sum(r["cached"] for r in runs)
        seconds = sum(r["seconds"] for r in runs)
        print(
            f"{arm:7} {total:,} total   {fresh:,} excluding cached input   {seconds:.2f}s"
        )


if __name__ == "__main__":
    main()
