"""Re-score the fixed synthetic chain locally. Does not call the engine."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import re

import chain

ROOT = Path(__file__).resolve().parents[1] / "data"
LEVELS = (0, 72, 128, 192)


def reference():
    counts = iter(json.loads((ROOT / "counts.json").read_text(encoding="utf-8")))
    previous = chain.token_count
    try:
        # Reconstruct the exact page lengths used by the original tokenizer.
        chain.token_count = lambda text: next(counts)
        labels, pages = chain.fixture()
        assert next(counts, None) is None
    finally:
        chain.token_count = previous
    digest = hashlib.sha256(json.dumps(pages, ensure_ascii=False).encode()).hexdigest()
    assert len(labels) == len(set(labels.values())) == 50
    return labels, pages, digest


def read(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def export(directory, levels, target):
    """Only export allowlisted, synthetic fields. Never include the working histories."""
    labels, pages, _ = reference()
    rows = []
    for level in levels:
        folder = directory / f"arm-{level}"
        for r, raw in zip(read(folder / "metrics.jsonl"), read(folder / "private.jsonl"), strict=True):
            assert all(r[k] == v for k, v in raw["meta"].items())
            assert raw["expected"] == labels and raw["state"] == pages[r["page"]-1][1]
            snapshot = folder / f"private-{r['page']}.json"
            history = json.loads(snapshot.read_text(encoding="utf-8"))
            summary = "\n".join(str(m.get("content")) for m in history if m.get("_compressed_summary"))
            r["in_summary"] = [k for k, v in labels.items() if v in summary]
            values = raw["values"]
            assert set(values) <= set(chain.FIELDS)
            assert all(v is None or re.fullmatch(r"[a-f0-9]{8}", str(v)) for v in values.values())
            r["recall"]["values"] = values
            calls = raw["calls"]
            r["task"]["calls"] = [
                dict(name=c["function"]["name"], args=json.loads(c["function"]["arguments"])) for c in calls
            ]
            rows.append(r)
    check(rows, levels)
    with target.open("w", encoding="utf-8", newline="\n") as f:
        for record in rows:
            print(json.dumps(record, ensure_ascii=False, separators=(",", ":")), file=f)


def check(rows, levels):
    labels, pages, digest = reference()
    source_sizes = {}
    for level in levels:
        arm = [r for r in rows if r["level"] == level]
        assert arm and arm[-1]["page"] == chain.PAGES
        assert [r["page"] for r in arm] == sorted(set(r["page"] for r in arm))
        cycle = 0
        for r in arm:
            p = r["page"]
            assert r["fixture"] == digest
            assert source_sizes.setdefault(p, r["source"]) == r["source"]
            if r["event"] == "compressed":
                cycle += 1
                assert level and r["pre"] >= 1000 * level > r["post"]
                assert r["method"] == "llm_summary" and not r["failure"]
                assert len(r["aux"]) == 1
                assert r["aux"][0]["finish"] == "stop" and r["aux"][0]["reasoning"] == 0
            else:
                assert r["pre"] == r["post"]
                assert p == chain.PAGES or (level == 0 and p == 8)
            assert cycle == r["cycle"]
            assert set(r["visible"]) <= set(labels)
            assert set(r["in_summary"]) <= set(r["visible"])
            assert len(r["visible"]) == len(set(r["visible"]))
            recall, task = r["recall"], r["task"]
            matched = {k for k, v in labels.items() if recall["values"].get(k) == v}
            assert matched == set(recall["correct"]) and len(matched) == len(recall["correct"])
            state = pages[p-1][1]
            assert state["name"] == task["expected"]
            calls = task["calls"]
            for call in calls:
                assert call["name"] in ("read_log", "prepare", "recheck", "deliver")
                for k, v in call["args"].items():
                    assert k in set(state["args"]) | {"page"}
                    assert any(v == s["args"].get(k) for _, s in pages[:p] if s) or (
                        k in ("amount", "page") and type(v) is int and 0 <= v < 100000
                    ) or re.fullmatch(r"(?:[a-f0-9]{6,64}|weigh_[a-f0-9]+\.csv|LAB-\d{2})", str(v))
            success = task["finish"] == "tool_calls" and calls == [state]
            assert success == (not task["errors"]), (level, p, task)
        if level:
            assert cycle >= 2
        else:
            assert [r["page"] for r in arm] == [8, chain.PAGES]
    assert set(r["level"] for r in rows) == set(levels)


def summarize(rows, target):
    table = []
    for r in rows:
        rec, action = r["recall"], r["task"]
        aux = (r.get("aux") or [{}])[0]
        ok = set(rec["correct"])
        counts = {g:sum(k in ok and chain.FIELDS[k] == g for k in chain.FIELDS)
                  for g in ("decision","note","tool")}
        row = dict(level_k=r["level"], page=r["page"], event=r["event"], cycle=r["cycle"],
                   source_tokens=r["source"], before=r["pre"], after=r["post"],
                   compression_s=r.get("compression_s"), summary_input=aux.get("prompt"),
                   summary_output=aux.get("output"), in_summary=len(r["in_summary"]),
                   visible=len(r["visible"]), correct=len(ok),
                   **counts, expected=action["expected"], actual=action["actual"],
                   action_ok=int(not action["errors"]), errors=" ".join(action["errors"]),
                   recall_s=rec["seconds"], task_s=action["seconds"])
        table.append(row)
    with target.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=table[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(table)
    for level in sorted({r["level_k"] for r in table}):
        arm = [r for r in table if r["level_k"] == level]
        checkpoints = [r for r in arm if r["event"] == "compressed"]
        print("level", level, "cycles", len(checkpoints),
              "summary_seconds", round(sum(r["compression_s"] for r in checkpoints), 3),
              "literal", [r["visible"] for r in arm],
              "recall", [r["correct"] for r in arm],
              "action", [r["action_ok"] for r in arm])


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--export", type=Path, help="Local parent of complete arm-* folders")
    cli.add_argument("--out", type=Path, default=ROOT)
    cli.add_argument("--levels", nargs="+", type=int, default=LEVELS, choices=LEVELS)
    args = cli.parse_args()
    args.out.mkdir(exist_ok=True, parents=True)
    data = args.out / "chain.jsonl"
    if args.export:
        export(args.export, args.levels, data)
    data_rows = read(data)
    check(data_rows, args.levels)
    summarize(data_rows, args.out / "chain.csv")
