"""Re-score the exported answers and tool calls without access to the model."""
import json
import csv
import sys
from pathlib import Path
from collections import Counter

SRC=Path(__file__).resolve().parent
sys.path.insert(0,str(SRC/'dialog'))
from facts import LABELS, DETAILS, equivalent, contains, norm
DATA=SRC.parent/'data'
ORIGINAL=SRC.parent/'baseline'
GROUPS=['work','plans','preferences','casual','assistant']
# Same post-run equivalences as the previous local reference. No new exceptions by default.
ACCEPT={('автобус','ночной автобус'),('переплёт','переплётное дело'),
        ('сосновый','сосновый лес'),('верхняя','верхняя полка'),('фейхоа','фейхоя')}

def grade(target,value):
    return int(equivalent(target,value) or (target,str(value).lower()) in ACCEPT)

def read(path):
    with path.open(encoding="utf-8-sig",newline="") as file:
        return list(csv.DictReader(file))

def write(name,items):
    if not items:
        return
    with (DATA/name).open("w",encoding="utf-8-sig",newline="") as file:
        w=csv.DictWriter(file,list(items[0]),lineterminator="\n")
        w.writeheader()
        w.writerows(items)

def key(r):
    return int(r["level_k"]),r["mode"],int(r["page"])

def main():
    runs=read(DATA/"cycles.csv")
    answers=read(DATA/"answers.csv")
    actions=[json.loads(line) for line in (DATA/"actions.jsonl").read_text(encoding="utf-8").splitlines()]
    assert len(set(map(key,runs)))==len(runs)==len(actions)
    assert len(answers)==50*len(runs)
    # Rebuild source turns without inference and verify each final quote, including the author.
    import chain as replay
    from fact_store import as_text, blocks
    from facts import marks
    lengths=iter(json.loads((ORIGINAL/"counts.json").read_text(encoding="utf-8")))
    replay.token_count=lambda text: next(lengths)
    _,pages=replay.fixture()
    originals=blocks([m for block,_ in pages for m in block],1)
    for row in map(json.loads,(DATA/"memory.jsonl").read_text(encoding="utf-8").splitlines()):
        for card in row["cards"]:
            ref=originals[card["n"]]
            assert [list(ref[i-1]) for i in card["indices"]]==card["lines"]
            assert not card["topic"] or any(card["topic"] in s for who,s in ref if who=="П")
        marked=set(marks(as_text(row["cards"])))
        assert {a["key"] for a in answers if key(a)==(row["level_k"],row["mode"],68) and int(a["matched_in_memory"])}==marked
    old=read(ORIGINAL/"final.csv")
    ref=read(ORIGINAL/"recall.csv")
    assert len(old)==50
    comparison=[]
    exceptions=[]
    for event,task in zip(runs,actions,strict=True):
        assert key(event)==key(task)
        call_ok=task["called"]==[task["expected"]] and task["finish"]=="tool_calls"
        assert int(event["action_ok"])==task["correct"]==int(call_ok)
        sample=[a for a in answers if key(a)==key(event)]
        assert set(a["key"] for a in sample)==set(LABELS) and len(sample)==50
        for row in sample:
            k=row["key"]
            target=LABELS[k]
            assert target==row["expected"] and DETAILS[k][2]==row["question"]
            value=None if int(row["null"]) else row["answer"]
            assert equivalent(target,value)==int(row["auto"])
            assert grade(target,value)==int(row["reviewed"])
            if value is not None and row["auto"]=="0":
                exceptions.append(dict(level_k=row["level_k"],mode=row["mode"],page=row["page"],
                    key=k,expected=target,answer=value,accepted=row["reviewed"]))
        for col in ("auto","reviewed","null"):
            assert int(event[col])==sum(int(a[col]) for a in sample)
        for g in GROUPS:
            assert int(event[g])==sum(int(a["reviewed"]) for a in sample if a["category"]==g)
        assert int(event["reviewed"])+int(event["null"])+int(event["wrong"])==50
    for level in (72,128,192):
        group=[e for e in runs if int(e["level_k"])==level]
        if not group:
            continue
        modes=[r["mode"] for r in group if r["page"]=="68"]
        assert modes[:2]==["memory","paired"]
        previous=next(r for r in ref if int(r["level_k"])==level and r["page"]=="68")
        assert int(previous["reviewed"])==sum(int(b[f"ok_{level}k"]) for b in old)
        new=[]
        for gold in old:
            k=gold["key"]
            row=dict(level_k=level,key=k,category=gold["category"],question=gold["question"],
                expected=gold["expected"],baseline=gold[f"answer_{level}k"],baseline_ok=gold[f"ok_{level}k"])
            for name in modes:
                a=next(x for x in answers if key(x)==(level,name,68) and x["key"]==k)
                row[name]=a["answer"] if a["null"]=="0" else "null"
                row[name+"_ok"]=int(a["reviewed"])
                if name!="paired":
                    row[name+"_match"]=int(a["matched_in_memory"])
            new.append(row)
        comparison.extend(new)
        print(level,"prior",previous["reviewed"],"replay",[(e["mode"],e["page"],int(e["reviewed"]),e["action_ok"]) for e in group])
        print("gained/lost vs paired",sum(r["memory_ok"]>r["paired_ok"] for r in new),
            sum(r["memory_ok"]<r["paired_ok"] for r in new))
    write("final.csv",comparison)
    write("exceptions.csv",exceptions)
    if (DATA/"individual.jsonl").is_file():
        individuals=[json.loads(line) for line in (DATA/"individual.jsonl").read_text(encoding="utf-8").splitlines()]
        previous=read(ORIGINAL/"singles.csv")
        assert len(individuals) in (60,90)
        out=[]
        for r in individuals:
            level=r["level"]
            k=r["key"]
            target=LABELS[k]
            pre=next(v for v in previous if v["key"]==k and int(v["level_k"])==level)
            assert pre["question"]==r["question"] and r["stats"]["finish"]=="stop" and not r["tool"]
            value=r["answer"]
            ok=contains(target,value) and "не знаю" not in value.lower()
            out.append(dict(level_k=level,mode=r["series"],key=k,question=r["question"],
                  expected=target,answer=value,ok=int(ok),baseline_ok=pre["single_ok"]))
        for level in (72,128,192):
            for mode in (("paired","memory","extra") if len(individuals)==90 else ("paired","memory")):
                g=[a for a in out if a["level_k"]==level and a["mode"]==mode]
                assert len(set(a["key"] for a in g))==10
                print(level,mode,"individual",sum(a["ok"] for a in g))
        write("singles.csv",out)
    print("verified",len(answers),"answers and",len(actions),"function checks")

if __name__=="__main__":
    main()
