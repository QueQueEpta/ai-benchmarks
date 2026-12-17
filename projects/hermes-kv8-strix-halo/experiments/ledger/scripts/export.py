"""Audit raw snapshots and save only re-gradable synthetic probes and quotes."""
import sys
import json
from pathlib import Path
import run, changes, extra, ledger
from fact_store import as_text, blocks, selection_input, validate, view, BUDGET
from facts import LABELS
DATA=Path(__file__).resolve().parents[1]/"data"
ROOT=DATA.parent

def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))
def rows(path):
    return [json.loads(s) for s in path.read_text(encoding="utf-8-sig").splitlines() if s.strip()]
def save(path,objects):
    path.write_text("".join(json.dumps(obj,ensure_ascii=False)+"\n" for obj in objects),encoding="utf-8")

def source(scenario):
    counts=iter(load(ROOT/"baseline"/"counts.json"))
    run.c.token_count=lambda text: next(counts)
    labels,pages=(changes.fixture() if scenario=="changes" else run.c.fixture())
    assert labels==LABELS and len(pages)==68 and next(counts,None) is None
    fp=changes.fingerprint(pages)
    assert fp==(changes.FINGERPRINT if scenario=="changes" else run.FIXTURE)
    return pages,fp

def validate_state(pages,updates):
    start=0
    first=1
    old=[]
    all_items={}
    additions={}
    previous={}
    used=[]
    for cycle,u in enumerate(updates,1):
        p=u["page"]
        subset=[m for block,_ in pages[start:p] for m in block]
        items=blocks(subset,first)
        assert selection_input(items)==u["input"]
        assert all(w not in u["input"] for w in ("Q01","Q50","SHA-256 проверен","Архив LAB-42","Составь рабочий план тиражей"))
        all_items.update(items)
        first+=len(items)
        start=p
        state=u["shadow"]
        s=u["stats"]
        assert s["finish"]=="stop" and s["tokens"]<=BUDGET and s["base_tokens"]<=BUDGET
        assert state["cycle"]==cycle==u["cycle"] and first==state["next_id"]
        picked,rejects,bad_titles=validate(u["reply"],items)
        assert (len(picked),rejects,bad_titles)==(s["picked"],s["rejects"],s["bad_titles"])
        for x in json.loads(json.dumps(picked,ensure_ascii=False)):
            old=[prev for prev in old if prev["lines"]!=x["lines"]]+[x]
        for k in s["evicted"]:
            assert old.pop(0)["n"]==k
        assert old==u["primary"]["cards"] and len(old)==s["base_cards"]
        known={x["n"]:x["indices"] for x in old}
        eligible={k:src for k,src in items.items() if any(
            role=="А" and j not in known.get(k,[]) for j,(role,t) in enumerate(src,1))}
        if eligible:
            assert u["extra"]["input"]==selection_input(eligible) and u["extra"]["stats"]["finish"]=="stop"
            ids=json.loads(u["extra"]["reply"].strip().removeprefix("```json").removeprefix("```").removesuffix("```"))
            allowed=[k for k in ids if type(k)==int and k in eligible]
            assert list(dict.fromkeys(allowed))==s["selected"]
            assert [k for k in ids if type(k)!=int or k not in eligible]==u["extra"].get("rejected",[])
        else:
            assert not u["extra"] and not s["selected"]
        for n in s["selected"]:
            additions[n]=items[n]
        lost=[k for k in additions if k not in s["kept"]]
        additions={k:additions[k] for k in s["kept"]}
        rebuilt,ids=extra.expand(u["primary"],additions,lambda text:0)
        assert ids==s["kept"] and rebuilt==state and len(state["cards"])==s["shadow_cards"]
        assert s["shadow_tokens"]<=BUDGET
        for card in state["cards"]:
            src=all_items[card["n"]]
            assert [list(src[n-1]) for n in card["indices"]]==card["lines"]
            assert not card["topic"] or any(card["topic"] in v for r,v in src if r=="П")
        log=u["classification"]
        def replay(model_prompt,request):
            assert request==log["input"] and model_prompt==ledger.CLASSIFY
            return log["reply"],log["stats"]
        labels,record=ledger.classify(items,replay)
        assert json.loads(json.dumps(record))==log
        current,trail=ledger.apply_events(previous,items,labels)
        assert trail==u["journal"] and current==u["state"]["states"]
        used.extend(x["n"] for x in trail if x["error"] is None)
        assert u["state"]["used"]==used and s["subjects"]==len(current)
        actual=[card for card in state["cards"] if card["n"] not in used]
        for n in s["dropped"]:
            assert actual.pop(0)["n"]==n
        assert actual==u["state"]["cards"] and len(actual)==s["stored"]
        assert u["state"]["cycle"]==cycle and first==u["state"]["next_id"]
        previous=current
        yield p,lost

def export_arm(folder):
    scenario,level=folder.name.split("-")
    pages,fp=source(scenario)
    assert ("done "+level+" ") in (folder/"run.log").read_text(encoding="utf-8")
    info=dict(scenario=scenario,level=int(level))
    updates=rows(folder/"updates.jsonl")
    states={}
    for (p,lost),u in zip(validate_state(pages,updates),updates,strict=True):
        states[u["cycle"]]=u["state"]
        yield "memory",dict(**info,discarded=lost,**u)
    probes=rows(folder/"metrics.jsonl")
    raw=rows(folder/"private.jsonl")
    plans=rows(folder/"plans.jsonl") if scenario=="changes" else [None]*len(raw)
    assert probes[-1]["event"]=="paired" and probes[-2]["page"]==68
    assert len(updates)==sum(m["event"]=="compressed" for m in probes)
    for m,r,plan in zip(probes,raw,plans,strict=True):
        p=m["page"]
        assert m["fixture"]==fp and m["level"]==int(level)
        assert r["state"]==pages[p-1][1] and r["meta"]["event"]==m["event"]
        if m["event"]=="compressed":
            assert m["method"]=="llm_summary" and m["pre"]>=int(level)*1000
            assert updates[m["cycle"]-1]["page"]==p and m["memory"]==updates[m["cycle"]-1]["stats"]
        base=load(folder/f"base-{p}.json")
        if m["event"]=="paired":
            cards=""
            assert probes[-2]["post_base"]==m["post"] and probes[-2]["cycle"]==m["cycle"]
        elif m["event"]=="quotes":
            assert p==68 and scenario=="changes"
            shadow=updates[m["cycle"]-1]["shadow"]
            assert view(base,shadow)==load(folder/"quotes-68.json")
            assert m["card_tokens"]==updates[m["cycle"]-1]["stats"]["shadow_tokens"]
            assert m["post_base"]==probes[-3]["post_base"]
        else:
            state=states[m["cycle"]]
            cards=ledger.display(state)
            assert ledger.view(base,state)==load(folder/f"private-{p}.json")
            assert m["card_tokens"]==updates[m["cycle"]-1]["stats"]["tokens"]
        if plan:
            assert (plan["page"],plan["event"])==(p,m["event"])
            assert plan["parsed"]==changes.extract(plan)
        if "values" in r:
            assert r["expected"]==LABELS and r["values"]==changes.extract({"content":r["reply"]})
        text="\n".join(str(v.get("content")) for v in base)
        assert changes.QUESTION not in text and run.c.RECALL not in text
        present=[label for _,label,_,__ in changes.ERASE if label.casefold() in text.casefold()]
        yield "observations",dict(**info,stats=m,calls=r["calls"],expected=r["state"],plan=plan,
                                   reply=r.get("reply"),base_labels=present)
    if (folder/"failures.jsonl").exists():
        for failure in rows(folder/"failures.jsonl"):
            yield "failures",dict(**info,stats=failure)

def main(path):
    parts={"observations":[],"memory":[],"failures":[]}
    arms=sorted([f for f in path.iterdir() if f.is_dir() and f.name.startswith(("dual-","changes-"))])
    assert arms
    for folder in arms:
        for name,obj in export_arm(folder):
            parts[name].append(obj)
        print("verified",folder.name)
    DATA.mkdir(exist_ok=True)
    for name,lst in parts.items():
        save(DATA/(name+".jsonl"),lst)

if __name__=="__main__":
    main(Path(sys.argv[1]))
