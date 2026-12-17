"""Resume after an idle wait expired between two attempts. Never retry a second failure."""
import json
from pathlib import Path
from run import c,dump
from fact_store import blocks

def restore(folder,pages,memory,cc,digest):
    def load(name):
        return json.loads((folder/name).read_text(encoding="utf-8"))
    def rows(name):
        return [json.loads(v) for v in (folder/name).read_text(encoding="utf-8").splitlines()]
    assert "RuntimeError: busy" in (folder/"run.log").read_text(encoding="utf-8")
    last=rows("updates.jsonl")[-1]
    failed=rows("failures.jsonl")[-1]
    assert failed["fixture"]==digest and failed["level"]==72
    assert failed["attempt"]==1 and failed["failure"]=="summary_truncated_failure"
    cycle=last["cycle"]
    assert cycle+1==failed["cycle"] and cycle==len(rows("metrics.jsonl"))==len(rows("plans.jsonl"))
    for name in ("updates.jsonl","metrics.jsonl","plans.jsonl","private.jsonl","failures.jsonl"):
        Path(name).write_bytes((folder/name).read_bytes())
    for item in rows("updates.jsonl"):
        for stem in ("private","base"):
            name=f'{stem}-{item["page"]}.json'
            Path(name).write_bytes((folder/name).read_bytes())
    for k,out in [("primary",memory.base.main.path),("shadow",memory.base.path),("state",memory.path)]:
        assert load("profile/"+out.name)==last[k]
        dump(out,last[k])
    prior=[m for block,state in pages[:last["page"]] for m in block]
    all_items=blocks(prior,1)
    memory.base.additions={n:all_items[n] for n in last["stats"]["kept"]}
    assert memory.load()["next_id"]==1+len(all_items)
    cc.compression_count=cycle
    # The Hermes compressor restores its previous summary from the in-transcript handoff.
    checkpoint=load(f'failed-{failed["page"]}.json')
    history=load(f'base-{last["page"]}.json')
    assert history+[m for b,_ in pages[last["page"]:failed["page"]] for m in b]==checkpoint
    print("restored",last["page"],failed["page"],"retry=2",flush=True)
    return dict(last=last["page"],page=failed["page"],cycle=cycle,history=history,
                full=[c.msg("system",c.FIRST)]+prior,checkpoint=checkpoint,pre=failed["pre"])
