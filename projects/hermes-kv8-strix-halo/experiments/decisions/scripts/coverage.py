"""Exploratory paired snapshot replay. Replace FIFO eviction only, no re-summarisation."""
import re
import sys
import time
import json
from pathlib import Path
import changes
from run import c, size, dump
from fact_store import as_text, blocks, selection_input, validate, view, BUDGET
from extra import expand

def terms(text):
    atoms=re.findall(r"[a-zа-я0-9]+",text.casefold().replace("ё","е"))
    return {atom if atom.isdigit() else atom[:5] for atom in atoms if len(atom)>=4 or atom.isdigit()}

def overlap(card,present):
    words=terms(" ".join(line for role,line in card["lines"]))
    return len(words & present)/len(words) if words else 1.0

def remove_order(candidates,history):
    # No probes, target names, answer keys or future turns. Assess the base snapshot available now.
    text="\n".join(str(m.get("content")) for m in history if m["role"] in ("user","assistant") and not m.get("tool_calls"))
    present=terms(text)
    return sorted(candidates,key=lambda d:(-overlap(d,present),d["n"]))

def line_iter(path):
    return [json.loads(s) for s in path.read_text(encoding="utf-8").splitlines() if s]

def load(path):
    return json.loads(path.read_text(encoding="utf-8"))

def alternative(level,root):
    folder=root/f"changes-{level}"
    labels,pages=changes.fixture()
    assert changes.fingerprint(pages)==changes.FINGERPRINT
    cursor=0
    first=1
    cards=[]
    additions={}
    for event in line_iter(folder/"updates.jsonl"):
        start=time.monotonic()
        p=event["page"]
        subset=[m for block,_ in pages[cursor:p] for m in block]
        candidates=blocks(subset,first)
        assert selection_input(candidates)==event["input"]
        first+=len(candidates)
        cursor=p
        new,_,__=validate(event["reply"],candidates)
        for card in new:
            cards=[old for old in cards if old["lines"]!=card["lines"]]+[card]
        unaugmented=load(folder/f"base-{p}.json")
        priority=remove_order(cards,unaugmented)
        dropped=[]
        while cards and c.token_count(as_text(cards))>BUDGET:
            victim=priority.pop(0)
            cards.remove(victim)
            dropped.append(victim["n"])
        for n in event["stats"]["selected"]:
            additions[n]=candidates[n]
        core=dict(cards=cards,cycle=event["cycle"],next_id=first)
        expanded,kept=expand(core,additions,c.token_count)
        additions={n:additions[n] for n in kept}
        tokens=c.token_count(as_text(expanded["cards"]))
        assert tokens<=BUDGET
        c.save("coverage.jsonl",dict(page=p,cycle=event["cycle"],state=expanded,core=core,
            tokens=tokens,evicted=dropped,kept=kept,seconds=round(time.monotonic()-start,3)))
    old=load(folder/"base-68.json")
    live=view(old,expanded)
    dump("coverage-68.json",live)
    paired=line_iter(folder/"metrics.jsonl")[-1]
    assert paired["event"]=="paired" and size(old)==paired["post"]
    print("coverage",level,tokens,"cycle",expanded["cycle"],flush=True)
    changes.measure(live,labels,pages[-1][1],dict(level=level,cycle=expanded["cycle"],page=68,
        event="coverage",source=paired["source"],pre=paired["post"],post=size(live),card_tokens=tokens,
        fixture=changes.FINGERPRINT))
    print("done",level,expanded["cycle"],flush=True)

if __name__=="__main__":
    if Path("coverage.jsonl").exists():
        raise SystemExit("use a new empty directory")
    alternative(int(sys.argv[1]),Path(sys.argv[2]))
