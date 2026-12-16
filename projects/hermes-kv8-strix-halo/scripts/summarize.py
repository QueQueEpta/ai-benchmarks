"""Recheck synthetic replies independently of model scoring."""
import csv
import json
import re
import sys
from pathlib import Path
from statistics import median

root = Path(sys.argv[1]) if len(sys.argv)>1 else Path(__file__).resolve().parents[1]/'data'
rows = []
seen = set()
for file in ("results.jsonl", "tools.jsonl"):
    if not (root / file).exists():
        continue
    for line in (root / file).read_text(encoding="utf-8").splitlines():
        data = json.loads(line)
        stage = data.get("stage", "facts")
        key = (stage, data["seed"], data["level"])
        assert key not in seen, key
        seen.add(key)
        checks = {}
        if stage == "facts":
            match = re.search(r"\{.*\}", data["answer"] or "", re.S)
            actual = json.loads(match[0]) if match else {}
            assert data["finish"] == "stop"
        else:
            calls = data["calls"]
            checks["call_count"] = len(calls) == 1
            checks["finish"] = data["finish"] == "tool_calls"
            func = calls[0]["function"] if calls else {}
            checks["name"] = func.get("name") == data["expected_tool"]
            actual = json.loads(func.get("arguments", "{}"))
            checks["extra"] = not (actual.keys() - data["expected"].keys())
        for field, value in data["expected"].items():
            checks[field] = field in actual and actual[field] == value
        failed = sorted(k for k, v in checks.items() if not v)
        assert failed == sorted(set(data["bad"]) - {"invalid"}), (key, failed)
        tm, u = data["timings"], data["usage"]
        comp = data.get("compression", {})
        rows.append(dict(stage=stage, seed=key[1], level_k=key[2],
                         passed=int(not failed), errors=" ".join(failed),
                         prompt=u["prompt_tokens"], cached=tm["cache_n"],
                         output=u["completion_tokens"],
                         reasoning=u.get("completion_tokens_details", {}).get("reasoning_tokens"),
                         prefill_s=round(tm["prompt_ms"]/1000, 3),
                         decode_tps=tm["predicted_per_second"], elapsed_s=data["seconds"],
                         compression_s=comp.get("seconds"), method=comp.get("method"),
                         summary=comp.get("summary")))
with (root/"summary.csv").open("w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=rows[0])
    w.writeheader()
    w.writerows(rows)
for stage in ("facts", "before", "after"):
    for level in sorted({r["level_k"] for r in rows if r["stage"] == stage}):
        group = [r for r in rows if r["stage"] == stage and r["level_k"] == level]
        print(stage, level, sum(r["passed"] for r in group), "/", len(group),
              round(median(r["decode_tps"] for r in group), 1),
              [r["errors"] for r in group if r["errors"]])
