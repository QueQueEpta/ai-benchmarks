"""Independently audit the exported answers and requested actions without inference."""
import csv
import json
from pathlib import Path
import sys
from collections import Counter

SRC=Path(__file__).resolve().parent
sys.path.insert(0,str(SRC/'dialog'))
from facts import DETAILS, LABELS, equivalent, norm, contains
DATA=SRC.parent/'data'
GROUPS=['work','plans','preferences','casual','assistant']
NAMES=dict(zip(GROUPS,['Рабочие решения','Планы','Предпочтения','Бытовые детали','Советы ассистента']))

# Explicit post-run adjudication. Keep the original metric unchanged.
ACCEPT={
    ('автобус','ночной автобус'),
    ('переплёт','переплётное дело'),
    ('сосновый','сосновый лес'),
    ('верхняя','верхняя полка'),
    ('фейхоа','фейхоя'),
}

def accept(answer):
    return int(answer["score"]) or int((answer["expected"],answer["answer"].lower()) in ACCEPT)

def rows(name):
    with (DATA/name).open(encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file))

def write(name,items):
    with (DATA/name).open("w",encoding="utf-8-sig",newline="") as out:
        w=csv.DictWriter(out,list(items[0]),lineterminator="\n")
        w.writeheader()
        w.writerows(items)

def key(row):
    return (row["series"],int(row["level_k"]),row["attempt"],int(row["page"]))

def diagnostics(final):
    data=[json.loads(line) for line in (DATA/"diagnostic.jsonl").read_text(encoding="utf-8").splitlines()]
    assert len(data)==32
    singles=[]
    ablation=[]
    for r in data:
        assert r["stats"]["finish"]=="stop"
        if r["name"]!="single":
            assert set(r["values"])==set(LABELS)
            strict=0
            graded=0
            for key,answer in r["values"].items():
                target=LABELS[key]
                yes=equivalent(target,answer)
                verdict=yes or (target,str(answer).lower()) in ACCEPT
                strict+=int(yes)
                graded+=int(verdict)
                ablation.append(dict(name=r["name"],key=key,question=DETAILS[key][2],
                                     expected=target,answer=answer,auto=int(yes),reviewed=int(verdict)))
            assert strict==r["correct"]
            print(r["name"],"auto",strict,"reviewed",graded)
            continue
        level=r["level_k"]
        key=r["key"]
        assert DETAILS[key][2:]==(r["question"],r["expected"])
        matched=next(f for f in final if f["key"]==key)
        ok=contains(r["expected"],r["answer"])
        declined="не знаю" in r["answer"].lower()
        assert declined or ok
        singles.append(dict(level_k=level,key=key,category=matched["category"],question=r["question"],
                            expected=r["expected"],batch=matched[f"answer_{level}k"],batch_ok=matched[f"ok_{level}k"],
                            single=r["answer"],single_ok=int(ok and not declined),mentioned_but_declined=int(ok and declined)))
    for k in (72,128,192):
        group=[r for r in singles if r["level_k"]==k]
        assert len({r["key"] for r in group})==10
        assert set(Counter(r["category"] for r in group).values())=={2}
        print(k,"same 10 in batch",sum(r["batch_ok"] for r in group),"single",sum(r["single_ok"] for r in group),
              "mentioned but declined",sum(r["mentioned_but_declined"] for r in group))
    write("singles.csv",singles)
    write("quotes.csv",ablation)


def main():
    events=rows("cycles.csv")
    answers=rows("answers.csv")
    actions=[json.loads(line) for line in (DATA/"actions.jsonl").read_text(encoding="utf-8").splitlines()]
    assert len({key(e) for e in events})==len(events)==len(actions)
    assert len(answers)==50*len(events)
    trials={}
    checks=[]
    for e,a in zip(events,actions,strict=True):
        assert key(e)==key(a)
        seq,level,attempt,page=key(e)
        chosen=a["requested"]==[a["expected"]] and a["finish"]=="tool_calls"
        assert chosen==a["correct"]==bool(int(e["action_ok"]))
        sample=[r for r in answers if key(r)==key(e)]
        assert len(set(r["key"] for r in sample))==len(sample)==int(e["parsed"])==50
        assert int(e["correct"])==sum(int(r["score"]) for r in sample)
        assert int(e["null"])==sum(int(r["null"]) for r in sample)
        for r in sample:
            value=None if r['null']=='1' else r['answer']
            if seq=="codes":
                assert int(r["score"])==(r['expected']==value)
                continue
            _,g,q,target=DETAILS[r["key"]]
            assert (r['category'],r['question'],r['expected'])==(g,q,target)
            assert int(r["score"])==equivalent(target,value)
            assert int(r["exact"])==(norm(target)==norm(value))
            if r["score"]=="0" and value is not None:
                checks.append(dict(level_k=level,page=page,key=r["key"],question=q,
                                   expected=target,answer=value,accepted=accept(r)))
        if seq=="codes":
            continue
        totals=Counter(r["category"] for r in sample if accept(r))
        ok=sum(totals.values())
        trials[level,page]=dict(level_k=level,page=page,cycle=int(e["cycle"]),attempt=attempt,event=e["event"],
                                source=int(e["source"]),tokens_after=int(e["after"]),auto=int(e["correct"]),
                                reviewed=ok,null=int(e["null"]),wrong=50-int(e["null"])-ok,
                                **{g:totals[g] for g in GROUPS},action_ok=int(chosen),compression_s=e["compression_s"])
    for l in (72,128,192,0):
        group=[v for (k,p),v in trials.items() if k==l]
        print(l,'auto',[r['auto'] for r in group],'review',[r['reviewed'] for r in group])
        if group and group[-1]["page"]==68:
            print({k:group[-1][k] for k in GROUPS+["null","wrong"]})
    write("recall.csv",list(trials.values()))
    write("exceptions.csv",checks)
    final=[]
    for k,(_,g,q,t) in sorted(DETAILS.items(),key=lambda item:(GROUPS.index(item[1][1]),item[1][0])):
        row=dict(category=NAMES[g],key=k,question=q,expected=t)
        for r in answers:
            if r["key"]==k and r["series"]=="dialog" and r["page"]=="68":
                col=r["level_k"]+"k" if int(r["level_k"]) else "full"
                row["answer_"+col]=r["answer"] if r["null"]=="0" else "null"
                row["ok_"+col]=accept(r)
        final.append(row)
    write("final.csv",final)
    if "--skip-diagnostics" not in sys.argv:
        diagnostics(final)
    print("Validated",len(answers),"answers,",len(actions),"function checks")

if __name__=="__main__":
    main()
