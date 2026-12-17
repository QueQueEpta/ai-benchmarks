"""Repeat the previous ten individual questions on the final paired snapshots."""
import csv
import json
from pathlib import Path
import sys
from run import c, SCRIPTS

SUFFIX=" Ответь коротко, без инструментов. Если в доступной истории этого нет, скажи «не знаю». Не угадывай."


def run(root,extra=False):
    with (SCRIPTS.parent/"baseline"/"singles.csv").open(encoding="utf-8-sig",newline="") as file:
        sample=[(row["key"],row["question"]) for row in csv.DictReader(file) if row["level_k"]=="128"]
    assert len(sample)==10 and len(set(sample))==10
    for level in (128,192,72):
        for series,kind in ([("extra","extra")] if extra else [("memory","private"),("paired","base")]):
            path=(root/"extra"/f"extra-{level}.json") if extra else (root/f"arm-{level}"/f"{kind}-68.json")
            history=json.loads(path.read_text(encoding="utf-8"))
            for k,question in sample:
                ans,stats=c.probe(history,question+SUFFIX,3072)
                c.save("singles.jsonl",dict(level=level,series=series,key=k,question=question,
                       answer=ans.get("content"),tool=bool(ans.get("tool_calls")),stats=stats))
                print(level,series,k,repr(ans.get("content"))[:75],stats["finish"],flush=True)


if __name__=="__main__":
    if Path("singles.jsonl").exists():
        raise SystemExit("use a new empty directory")
    run(Path(sys.argv[1]),"--extra" in sys.argv)
    print("done")
