"""On the identical failing history, compare restored quotes, the remaining quotes and a ledger."""
from pathlib import Path
import copy
import json
import sys
import changes
from run import c,infer
import ledger
from fact_store import as_text, view as quoted, BUDGET
import score

PROBES=(36,42,48,68)
def read(p):
    return [json.loads(v) for v in p.read_text(encoding="utf-8").splitlines() if v]

class Cached:
    def __init__(self,*args):
        self.cursor=0
    def update(self,turns,cycle):
        assert self.cursor+1==cycle
        self.cursor=cycle
        u=copy.deepcopy(self.entries[cycle-1])
        return u.pop("stats"),u

def main(folder):
    assert not Path("incident.jsonl").exists()
    _,pages=changes.fixture()
    assert changes.fingerprint(pages)==changes.FINGERPRINT
    inputs=read(folder/"updates.jsonl")
    mem=ledger.Ledger("state.json",infer,c.token_count,Cached,c.idle)
    mem.base.entries=inputs
    previous=0
    for u in inputs:
        p=u["page"]
        turns=[m for block,_ in pages[previous:p] for m in block]
        info,audit=mem.update(turns,u["cycle"])
        c.save("rebuilt.jsonl",dict(**audit,stats=info))
        previous=p
        if p in PROBES: probe(folder,p,mem.load(),u["state"])
    assert previous<68
    probe(folder,68,mem.load(),inputs[-1]["state"])
    print("done",flush=True)

def probe(folder,p,state,shadow):
    base=json.loads((folder/f"base-{p}.json").read_text(encoding="utf-8"))
    old=quoted(base,shadow)
    assert old==json.loads((folder/f"private-{p}.json").read_text(encoding="utf-8"))
    modes={"quotes":(old,as_text(shadow["cards"])),"ledger":(ledger.view(base,state),ledger.display(state)),
           "trimmed":(quoted(base,state),as_text(state["cards"]))}
    # Vary presentation order across checkpoints. The answers are never added to history.
    order=list(modes)
    turn=PROBES.index(p)%3
    for k in order[turn:]+order[:turn]:
        h,text=modes[k]
        amount=c.token_count(text)
        assert amount<=BUDGET
        a,stats=c.probe(h,changes.QUESTION,4096)
        result=dict(page=p,mode=k,tokens=amount,content=a.get("content"),calls=a.get("tool_calls") or [],stats=stats)
        c.save("incident.jsonl",result)
        plan=score.plan_check(result,p)
        print(p,k,sum(x["label"]=="correct" for x in plan),"/",len(plan),"layout",score.flat_ok(result),flush=True)

if __name__=="__main__":
    main(Path(sys.argv[1]))
