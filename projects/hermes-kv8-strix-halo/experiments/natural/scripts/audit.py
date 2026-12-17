"""Audit synthetic replays. The inputs are benchmark runs, never a live agent profile."""
import csv
import json
import re
import sys
import hashlib
import importlib.util
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
DATA = SCRIPTS.parent / "data"
sys.path.insert(0,str(SCRIPTS))
sys.path.insert(0,str(SCRIPTS / "dialog"))
from facts import DETAILS, LABELS, marks, equivalent, norm


def source(variant):
    name = SCRIPTS / variant / "chain.py"
    spec = importlib.util.spec_from_file_location(variant, name)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    lengths = iter(json.loads((DATA / "counts.json").read_text()))
    module.token_count = lambda text: next(lengths)
    expected, pages = module.fixture()
    digest = hashlib.sha256(json.dumps(pages,ensure_ascii=False).encode()).hexdigest()
    if variant == "codes":
        pages[0][0][0]["content"] = pages[0][0][0]["content"].replace(
            " Позже", " Сохраняй постоянные метки K01–K50 для итоговой сверки. Позже")
        restored = hashlib.sha256(json.dumps(pages,ensure_ascii=False).encode()).hexdigest()
        assert restored == "ee8dec93e02772d8dccce140d0d49a174be0831f393238da89431551f981b3bd"
    else:
        assert not marks(module.RECALL)
        assert not re.search("запомни|сохраняй|постоянные метки|для итоговой сверки",
                             json.dumps(pages,ensure_ascii=False), re.I)
    return expected, pages, digest


def read(path):
    return [json.loads(s) for s in path.read_text(encoding="utf-8").splitlines()]


def save_csv(name, rows):
    if not rows:
        return
    with (DATA / name).open("w",encoding="utf-8-sig",newline="") as out:
        w = csv.DictWriter(out, list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def review(variant, folder, level, ref, failures, actions, cycle=0, attempt='initial'):
    expected, pages, digest = ref
    events, answers = [], []
    error_file = folder / "failure.jsonl"
    details = read(error_file) if error_file.exists() else []
    runs = read(folder/"metrics.jsonl") if (folder/"metrics.jsonl").exists() else []
    replies = read(folder/"private.jsonl") if (folder/"private.jsonl").exists() else []
    for m, raw in zip(runs, replies, strict=True):
        assert all(m[key] == v for key,v in raw["meta"].items())
        assert m["fixture"] == digest and m["level"] == level
        page = m["page"]
        assert expected == raw["expected"] and raw["state"] == pages[page-1][1]
        if m["event"] == "compressed":
            cycle += 1
            assert m["method"] == "llm_summary" and not m["failure"]
            assert m["pre"] >= level*1000 > m["post"]
            assert len(m["aux"]) == 1
            assert m["aux"][0]["finish"] == "stop" and m["aux"][0]["reasoning"] == 0
        else:
            assert m["event"] in ("start", "end")
            assert m["pre"] == m["post"]
        assert cycle == m["cycle"]
        rec, action = m["recall"],m["task"]
        history=json.loads((folder/f"private-{page}.json").read_text(encoding="utf-8"))
        summary="\n".join(str(row.get("content")) for row in history if row.get("_compressed_summary"))
        if variant == "codes":
            found = {k for k,v in expected.items() if v in summary}
        else:
            found = set(marks(summary))
            assert found == set(m["in_summary"])
        inputs=(m.get("aux") or [{}])[0]
        results=[]
        assert not rec["called"] and rec["finish"]=="stop"
        assert set(raw["values"]) == set(expected)
        for k, gold in expected.items():
            value = raw["values"].get(k)
            if variant=="dialog":
                _, group, question, target = DETAILS[k]
                assert target == gold
                ok = equivalent(gold, value)
                exact = norm(gold) == norm(value)
            else:
                group = "decision" if int(k[1:])<=20 else "note" if int(k[1:])<=35 else "tool"
                question=k
                ok = exact = gold == value
            assert ok == (k in rec["correct"]), (variant,level,page,k)
            if value is not None:
                assert isinstance(value,(str,int,float))
                assert len(str(value))<=240
            results.append(dict(series=variant,level_k=level,attempt=attempt,page=page,cycle=cycle,event=m["event"],
                                key=k,category=group,question=question,expected=gold,answer=value,
                                score=int(ok),exact=int(exact),null=int(value is None),
                                in_summary=int(k in found),in_context=int(k in m["visible"]),
                                in_summarizer=int(k in inputs["sent"]) if "sent" in inputs else None))
        answers.extend(results)
        calls=raw["calls"]
        called=[dict(name=c["function"]["name"],args=json.loads(c["function"]["arguments"])) for c in calls]
        valid = action["finish"]=="tool_calls" and called==[raw["state"]]
        assert valid == (not action["errors"])
        actions.append(dict(series=variant,level_k=level,attempt=attempt,cycle=cycle,page=page,
                            expected=raw["state"],requested=called,finish=action["finish"],correct=valid))
        n=sum(r["score"] for r in results)
        missing=sum(r["null"] for r in results)
        events.append(dict(series=variant,level_k=level,attempt=attempt,cycle=cycle,page=page,event=m["event"],
                           source=m["source"],before=m["pre"],after=m["post"],
                           rows_before=m.get("rows_before"),rows_after=len(history),
                           tool_rows=sum(r["role"]=="tool" for r in history),
                           tool_file_refs=sum(r["role"]=="tool" and "full result:" in r.get("content","") for r in history),
                           input_hits=len(inputs["sent"]) if "sent" in inputs else None,
                           summary_hits=len(found),context_hits=len(m["visible"]),correct=n,
                           exact=sum(r["exact"] for r in results),null=missing,wrong=50-n-missing,
                           parsed=rec["parsed"],finish=rec["finish"],expected=action["expected"],
                           actual=action["actual"],action_ok=int(valid),errors=" ".join(action["errors"]),
                           compression_s=m.get("compression_s"),summary_in=inputs.get("prompt"),
                           summary_out=inputs.get("output"),recall_s=rec["seconds"],task_s=action["seconds"],
                           recall_in=rec["prompt"],recall_out=rec["output"],recall_cached=rec["cached"],
                           recall_tps=rec["decode_tps"],recall_reasoning=rec["reasoning"],
                           recall_prefill_ms=rec["prefill_ms"],task_prefill_ms=action["prefill_ms"],
                           task_reasoning=action["reasoning"],task_in=action["prompt"],task_out=action["output"],
                           task_cached=action["cached"],task_tps=action["decode_tps"]))
    if details:
        assert len(details) == 1
        failure = details[0]
        assert failure["level"] == level and failure["cycle"] == cycle+1 and failure["fixture"]==digest
        aux=failure["aux"][0]
        failures.append(dict(series=variant,level_k=level,attempt=attempt,cycle=cycle+1,page=failure["page"],
                             before=failure["pre"],rows_in=failure["rows_before"],rows_out=failure["rows_after"],
                             method=failure["method"],failure=failure["failure"],finish=aux["finish"],
                             summary_in=aux["prompt"],summary_out=aux["output"],reasoning=aux["reasoning"],
                             compression_s=failure["compression_s"]))
        print("FAILED",failures[-1])
    else:
        assert events[-1]["page"]==68 and (level==0 or cycle>=2)
    assert len(set(m["page"] for m in events))==len(events)
    print(variant,level,"cycles",cycle,"seconds",round(sum(r["compression_s"] or 0 for r in events),2),
          "summary",[r["summary_hits"] for r in events],"recall",[r["correct"] for r in events],
          "wrong",[r["wrong"] for r in events],"tools",[r["action_ok"] for r in events])
    return events, answers


def audit(root, partial=False):
    ev, ans, failures, actions = [], [], [], []
    for variant in ["codes","dialog"]:
        ref = source(variant)
        print(variant,"fixture",ref[-1])
        for level in (72,128,192,0):
            folder=root/variant/f"arm-{level}"
            if partial and not (folder/"metrics.jsonl").exists() and not (folder/"failure.jsonl").exists():
                continue
            e,a = review(variant,folder,level,ref,failures,actions)
            ev.extend(e)
            ans.extend(a)
            retry=root/variant/f"retry-{level}"
            if retry.is_dir():
                assert (folder/"failure.jsonl").exists()
                e,a=review(variant,retry,level,ref,failures,actions,e[-1]["cycle"],"resume")
                ev.extend(e)
                ans.extend(a)
    with (DATA/"actions.jsonl").open("w",encoding="utf-8") as file:
        for record in actions:
            print(json.dumps(record,ensure_ascii=False),file=file)
    save_csv("failures.csv",failures)
    save_csv("cycles.csv",ev)
    save_csv("answers.csv",ans)


if __name__=="__main__":
    audit(Path(sys.argv[1]),"--partial" in sys.argv)
