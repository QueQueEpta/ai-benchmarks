"""Rebuild report tables from replay snapshots on disk, without a model connection."""
import csv
import json
import hashlib
import re
from pathlib import Path
import sys
import copy
from collections import Counter

from run import c, FIXTURE, SCRIPTS
from facts import LABELS, DETAILS, equivalent, marks, contains, norm
from fact_store import as_text, selection_input, blocks, validate, view, BUDGET
from extra import expand
from review import DATA, ORIGINAL, GROUPS, ACCEPT, read, write, grade

def lines(path):
    return [json.loads(v) for v in path.read_text(encoding="utf-8").splitlines() if v.strip()]

def load(path):
    return json.loads(path.read_text(encoding="utf-8"))

def source():
    lengths=iter(load(ORIGINAL/"counts.json"))
    c.token_count=lambda text: next(lengths)
    expected,pages=c.fixture()
    assert expected==LABELS
    assert hashlib.sha256(json.dumps(pages,ensure_ascii=False).encode()).hexdigest()==FIXTURE
    assert not marks(c.RECALL)
    return pages

def evidence(item,items):
    """Check the stored line verbatim against both source and role."""
    src=items[item["n"]]
    if item["topic"]:
        assert any(item["topic"] in s for role,s in src if role=="П")
    assert [list(src[n-1]) for n in item["indices"]]==item["lines"]

def verify_memory(folder,pages,level,ledger):
    old=[]
    first=1
    prev=0
    histories={}
    all_items={}
    for cycle,u in enumerate(lines(folder/"updates.jsonl"),1):
        p=u["page"]
        subset=[m for block,_ in pages[prev:p] for m in block]
        items=blocks(subset,first)
        assert selection_input(items)==u["input"]
        assert not any(token in u["input"] for token in ("Q01","Q50","SHA-256 проверен","Архив LAB-42"))
        all_items.update(items)
        first+=len(items)
        prev=p
        state=u["state"]
        s=u["stats"]
        assert s["finish"]=="stop" and s["reasoning"]==0 and s["tokens"]<=BUDGET
        assert state["cycle"]==cycle==u["cycle"] and first==state["next_id"]
        picked,rejects,bad_titles=validate(u["reply"],items)
        assert (len(picked),rejects,bad_titles)==(s["picked"],s["rejects"],s["bad_titles"])
        for x in json.loads(json.dumps(picked,ensure_ascii=False)):
            old=[prev_card for prev_card in old if prev_card["lines"]!=x["lines"]]+[x]
        for k in s["evicted"]:
            assert old.pop(0)["n"]==k
        assert old==state["cards"] and len(old)==s["stored"]
        for card in old:
            evidence(card,all_items)
        ledger.append(dict(level_k=level,page=p,cycle=cycle,blocks=s["blocks"],picked=s["picked"],
            stored=s["stored"],evicted=len(s["evicted"]),invalid_ids=rejects,discarded_titles=bad_titles,
            user_quotes=sum(r=="П" for card in old for r,_ in card["lines"]),
            assistant_quotes=sum(r=="А" for card in old for r,_ in card["lines"]),
            tokens=s["tokens"],matched=len(marks(as_text(old))),seconds=s["seconds"],
            prompt=s["prompt"],output=s["output"],reasoning=s["reasoning"]))
        histories[cycle]=state
    return histories,all_items

def record(m,r,mode,history,store,pages):
    lvl=m["level"]
    page=m["page"]
    assert all(m[key]==val for key,val in r["meta"].items())
    assert r["expected"]==LABELS and r["state"]==pages[page-1][1]
    expected=r["state"]
    rec,task=m["recall"],m["task"]
    parsed=r["values"]
    valid=json.loads(re.search(r"\{.*\}",r["reply"],re.S)[0])
    assert parsed==valid and set(parsed)==set(LABELS) and rec["parsed"]==50
    assert not rec["called"] and rec["finish"]=="stop"
    calls=[dict(name=z["function"]["name"],args=json.loads(z["function"]["arguments"])) for z in r["calls"]]
    good=task["finish"]=="tool_calls" and calls==[expected]
    assert good==(not task["errors"])
    transcript="\n".join(str(v.get("content")) for v in history if v.get("_compressed_summary"))
    assert set(marks(transcript))==set(m["in_summary"])
    text=as_text(store["cards"]) if store else ""
    if store:
        assert transcript.count(text)==1
    present=set(marks(text))
    result=[]
    event=dict(level_k=lvl,mode=mode,page=page,cycle=m["cycle"],event=m["event"])
    for k,target in LABELS.items():
        val=parsed[k]
        strict=equivalent(target,val)
        assert strict==(k in rec["correct"])
        _,cat,q,ref=DETAILS[k]
        assert ref==target
        result.append(dict(**event,key=k,category=cat,question=q,expected=ref,answer=val,
                           auto=int(strict),reviewed=grade(ref,val),null=int(val is None),
                           matched_in_memory=int(k in present),matched_in_prompt=int(k in m["visible"])))
    correct=sum(a["reviewed"] for a in result)
    null=sum(a["null"] for a in result)
    cats=Counter(a["category"] for a in result if a["reviewed"])
    action=dict(**event,expected=expected,called=calls,finish=task["finish"],correct=int(good))
    aux=(m.get("aux") or [{}])[0]
    row=dict(**event,source=m["source"],before=m["pre"],before_without_memory=m.get("pre_base",""),after=m["post"],base=m.get("post_base",m["post"] if mode=="paired" else m["pre"]),
        card_tokens=m.get("card_tokens",0),extra_tokens=m["post"]-m.get("post_base",m["post"] if mode=="paired" else m["pre"]),
        auto=len(rec["correct"]),reviewed=correct,null=null,wrong=50-null-correct,
        **{g:cats[g] for g in GROUPS},action_ok=int(good),compression_s=m.get("compression_s",""),
        memory_s=m.get("memory",{}).get("seconds",""),summary_in=aux.get("prompt"),summary_out=aux.get("output"),
        summary_reasoning=aux.get("reasoning"),summary_finish=aux.get("finish"),recall_s=rec["seconds"],
        recall_in=rec["prompt"],recall_out=rec["output"],recall_cached=rec["cached"],recall_tps=rec["decode_tps"],
        recall_reasoning=rec["reasoning"],task_s=task["seconds"],task_in=task["prompt"],task_out=task["output"],
        task_cached=task["cached"],task_tps=task["decode_tps"],task_reasoning=task["reasoning"])
    return row,result,action

def main(root):
    pages=source()
    events,answers,actions,ledger,failures=[],[],[],[],[]
    all_history={}
    evidence_rows=[]
    for level in (72,128,192):
        folder=root/f"arm-{level}"
        if "--partial" in sys.argv and not (folder/"metrics.jsonl").is_file():
            continue
        states,items=verify_memory(folder,pages,level,ledger)
        all_history[level]=states,items
        evidence_rows.append(dict(level_k=level,mode="memory",cards=states[max(states)]["cards"]))
        cycle=0
        for m,r in zip(lines(folder/"metrics.jsonl"),lines(folder/"private.jsonl"),strict=True):
            assert m["level"]==level and m["fixture"]==FIXTURE
            page=m["page"]
            if m["event"]=="compressed":
                cycle+=1
                assert m["method"]=="llm_summary" and not m["failure"]
                assert m["pre"]>=level*1000>m["post"]
                assert len(m["aux"])==1 and m["aux"][0]["finish"]=="stop" and m["aux"][0]["reasoning"]==0
                assert m["memory"]["tokens"]==m["card_tokens"]<=BUDGET
            else:
                assert page==68 and m["pre"]==m["post"]
            assert m["cycle"]==cycle
            raw=load(folder/f"base-{page}.json")
            if m["event"]=="paired":
                mode="paired"
                memory=None
                h=raw
            else:
                mode="memory"
                memory=states[cycle]
                h=load(folder/f"private-{page}.json")
                assert h==view(raw,memory)
            e,a,act=record(m,r,mode,h,memory,pages)
            events.append(e)
            answers.extend(a)
            actions.append(act)
        assert cycle==len(states)
        assert events[-1]["event"]=="paired" and events[-2]["page"]==68
        assert events[-2]["base"]==events[-1]["after"] and events[-1]["source"]==541771
        if (folder/"failures.jsonl").is_file():
            for err in lines(folder/"failures.jsonl"):
                failures.append(dict(level_k=level,page=err["page"],cycle=err["cycle"],
                    attempt=err["attempt"],failure=err["failure"],seconds=err["compression_s"],
                    output=err["aux"][0]["output"],finish=err["aux"][0]["finish"]))
    extra=root/"extra"
    if (extra/"metrics.jsonl").is_file():
        last={}
        extras={}
        traces=[]
        for u in lines(extra/"extra.jsonl"):
            level=u["level"]
            stored,items=all_history[level]
            state=u["state"]
            first=stored[state["cycle"]]
            assert u["tokens"]<=BUDGET
            for card in state["cards"]:
                evidence(card,items)
            keyed={b["n"]:b for b in state["cards"]}
            new_ids=set(keyed)-{v["n"] for v in first["cards"]}
            assert new_ids<=set(u["kept"]) and len(keyed)==len(state["cards"])
            for i in new_ids:
                assert keyed[i]["indices"][0]==1 and keyed[i]["lines"][0][0]=="П"
                assert all(role=="А" for role,_ in keyed[i]["lines"][1:])
            for a in first["cards"]:
                b=keyed[a["n"]]
                assert a["topic"]==b["topic"] and b["lines"][:len(a["lines"])]==a["lines"]
                assert all(role=="А" for role,_ in b["lines"][len(a["lines"]):])
            evidence_map=extras.setdefault(level,{})
            if u["info"] is not None:
                assert u["info"]["stats"]["finish"]=="stop"
                for k in u["selected"]:
                    assert k in items and k<state["next_id"]
                    evidence_map[k]=items[k]
            assert set(u["kept"])<=set(evidence_map)
            for k in u["kept"]:
                entry=next(x for x in state["cards"] if x["n"]==k)
                assert all([role,s] in entry["lines"] for role,s in items[k] if role=="А")
            info=u["info"] or {}
            stats=info.get("stats",{})
            traces.append(dict(level_k=level,page=u["page"],selected=len(u["selected"]),kept=len(u["kept"]),
                matched=len(marks(as_text(state["cards"]))),tokens=u["tokens"],seconds=info.get("seconds",""),
                prompt=stats.get("prompt",""),output=stats.get("output","")))
            last[level]=state
        write("extra.csv",traces)
        for m,r in zip(lines(extra/"metrics.jsonl"),lines(extra/"private.jsonl"),strict=True):
            level=m["level"]
            evidence_rows.append(dict(level_k=level,mode="extra",cards=last[level]["cards"]))
            h=load(extra/f"extra-{level}.json")
            assert h==view(load(root/f"arm-{level}/base-68.json"),last[level])
            e,a,act=record(m,r,"extra",h,last[level],pages)
            events.append(e)
            answers.extend(a)
            actions.append(act)
    if (root/"singles/singles.jsonl").is_file():
        content=(root/"singles/singles.jsonl").read_text(encoding="utf-8")
        if (root/"singles-extra/singles.jsonl").is_file():
            content+=(root/"singles-extra/singles.jsonl").read_text(encoding="utf-8")
        (DATA/"individual.jsonl").write_text(content,encoding="utf-8")
    with (DATA/"memory.jsonl").open("w",encoding="utf-8") as file:
        for record_entry in evidence_rows:
            print(json.dumps(record_entry,ensure_ascii=False),file=file)
    write("cycles.csv",events)
    write("answers.csv",answers)
    write("updates.csv",ledger)
    write("failures.csv",failures)
    with (DATA/"actions.jsonl").open("w",encoding="utf-8") as file:
        for record_entry in actions:
            print(json.dumps(record_entry,ensure_ascii=False),file=file)
    print("verified source, snapshots, selected quotes and",len(events),"checkpoints")

if __name__=="__main__":
    main(Path(sys.argv[1]))
