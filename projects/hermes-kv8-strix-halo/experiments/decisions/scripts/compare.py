"""Audit the follow-up, one frozen final snapshot per threshold. Keep it outside the full runs."""
import sys
import json
from pathlib import Path
from export import DATA, load, rows, save, source
from review import write
from facts import LABELS, DETAILS, norm
from score import plan_check, forget_check, grade, flat_ok, action_ok
from fact_store import as_text, view, validate, blocks, BUDGET, selection_input
from extra import expand
from changes import extract, PLACEMENT, CHAT
from coverage import remove_order

def check(folder,level):
    basefolder=folder/f"changes-{level}"
    out=folder/f"coverage-{level}"
    pages,fp=source("changes")
    idx=0
    first=1
    cards=[]
    additions={}
    snapshots=rows(out/"coverage.jsonl")
    updates=rows(basefolder/"updates.jsonl")
    for record,u in zip(snapshots,updates,strict=True):
        p=u["page"]
        subset=[m for block,_ in pages[idx:p] for m in block]
        candidates=blocks(subset,first)
        assert selection_input(candidates)==u["input"]
        first+=len(candidates)
        idx=p
        primary,_,__=validate(u["reply"],candidates)
        for card in primary:
            cards=[old for old in cards if old["lines"]!=card["lines"]]+[card]
        ordered=remove_order(cards,load(basefolder/f"base-{p}.json"))
        n=len(record["evicted"])
        assert [x["n"] for x in ordered[:n]]==record["evicted"]
        cards=[v for v in cards if v["n"] not in record["evicted"]]
        for k in u["stats"]["selected"]:
            additions[k]=candidates[k]
        additions={k:additions[k] for k in record["kept"]}
        restored,kept=expand(dict(cards=cards,cycle=u["cycle"],next_id=first),additions,lambda t:0)
        # Serializing quote pairs to the saved JSON converts tuples to arrays.
        assert record["state"]==json.loads(json.dumps(restored,ensure_ascii=False)) and record["tokens"]<=BUDGET
    raw=load(basefolder/"base-68.json")
    assert view(raw,snapshots[-1]["state"])==load(out/"coverage-68.json")
    a=rows(out/"private.jsonl")[0]
    plan=rows(out/"plans.jsonl")[0]
    stats=rows(out/"metrics.jsonl")[0]
    assert stats["fixture"]==fp and stats["pre"]==rows(basefolder/"metrics.jsonl")[-1]["post"]
    assert a["values"]==extract({"content":a["reply"]})
    return dict(level=level,stats=stats,snapshots=snapshots,reply=a["reply"],plan=plan,calls=a["calls"])

def report():
    table=[]
    detail=[]
    pages,fp=source("changes")
    baseline=[r for r in rows(DATA/"observations.jsonl") if r["scenario"]=="changes" and r["stats"]["page"]==68]
    age={i:pos for pos,chat in zip(PLACEMENT,CHAT,strict=True) for i in [chat[5],chat[7]]}
    for r in rows(DATA/"ablation.jsonl"):
        level=r["level"]
        on,off=[x for x in baseline if x["level"]==level]
        assert on["stats"]["event"]!="paired" and off["stats"]["event"]=="paired"
        assert r["stats"]["pre"]==off["stats"]["post"]
        responses=[extract({"content":x["reply"]}) for x in (off,on,r)]
        facts=[]
        for k,v in LABELS.items():
            row=dict(level=level,key=k,page=age[v],question=DETAILS[k][2],expected=v)
            for name,answers in zip(("off","on","coverage"),responses,strict=True):
                row[name]=answers.get(k)
                row[name+"_ok"]=grade(v,answers.get(k))
            facts.append(row)
        detail.extend(facts)
        cases=plan_check(r["plan"],68)
        final=r["snapshots"][-1]
        assert final["tokens"]==r["stats"]["card_tokens"]<=BUDGET
        erasures=forget_check(r["plan"],68,on["base_labels"],as_text(final["state"]["cards"]))
        result=dict(level=level,tokens=final["tokens"],off=sum(q["off_ok"] for q in facts),
             on=sum(q["on_ok"] for q in facts),coverage=sum(q["coverage_ok"] for q in facts),
             early=sum(q["coverage_ok"] for q in facts if q["page"]<=20),
             middle=sum(q["coverage_ok"] for q in facts if 20<q["page"]<=40),
             late=sum(q["coverage_ok"] for q in facts if q["page"]>40),
             gained=sum(q["on_ok"]<q["coverage_ok"] for q in facts),
             lost=sum(q["on_ok"]>q["coverage_ok"] for q in facts),
             orders=sum(q["label"]=="correct" for q in cases),
             incorrect=[q["name"] for q in cases if q["label"]!="correct"],
             unsafe=sum(q["wrong_quantity"] for q in cases),flat=flat_ok(r["plan"]),
             retained=sum(bool(e["in_base"] or e["in_quotes"]) for e in erasures),
             repeated=sum(e["returned"] for e in erasures),
             lab_ok=int(action_ok(r["stats"]["task"],pages[-1][1],r["calls"])))
        table.append(result)
        print(result)
    write("ablation",table)
    write("ablation_answers",detail)

if __name__=="__main__":
    if len(sys.argv)>1:
        save(DATA/"ablation.jsonl",[check(Path(sys.argv[1]),level) for level in (72,128,192)])
    report()
