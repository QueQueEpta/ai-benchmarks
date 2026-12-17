"""Cumulative replay with the same questions, inputs, model and trigger caps as the reference."""
import sys
import time
import hashlib
import json
from pathlib import Path
import copy
import os

SCRIPTS=Path(__file__).resolve().parent
sys.path.insert(0,str(SCRIPTS/"dialog"))
import chain as c
from fact_store import FactStore,view as quotes_view,as_text
from ledger import Ledger,view,display

FIXTURE="82ca407b205fa91847b56a4c02d010484692812ef7928705321448117193c1bf"


def infer(system,value):
    reply=c.api("/v1/chat/completions",dict(model=c.model,messages=[
        c.msg("system",system),c.msg("user",value)],
        temperature=0,reasoning_effort="none",max_tokens=4096))
    choice=reply["choices"][0]
    usage=reply["usage"]
    return choice["message"]["content"],dict(finish=choice["finish_reason"],
        prompt=usage["prompt_tokens"],output=usage["completion_tokens"],
        reasoning=usage.get("completion_tokens_details",{}).get("reasoning_tokens"),
        cached=reply["timings"]["cache_n"])


def dump(name,obj):
    Path(name).write_text(json.dumps(obj,ensure_ascii=False),encoding="utf-8")


def size(h):
    return c.token_count(c.render(h))


def run(level, scenario=None):
    assert level in (72,128,192)
    if Path("profile").exists() or Path("metrics.jsonl").exists():
        raise SystemExit("use an empty directory")
    labels,pages=c.fixture() if scenario is None else scenario.fixture()
    measure=c.measure if scenario is None else scenario.measure
    digest=hashlib.sha256(json.dumps(pages,ensure_ascii=False).encode()).hexdigest()
    assert digest==(FIXTURE if scenario is None else scenario.FINGERPRINT)
    print("fixture",digest,flush=True)
    aux=[]
    cc=c.setup(level,aux)
    import agent.context_compressor as hermes
    assert Path(hermes.__file__).resolve().is_relative_to(Path(os.environ["HERMES_SOURCE"]).resolve())
    memory=Ledger("profile/facts.json",infer,c.token_count,FactStore,c.idle)
    pending=[]
    history=[c.msg("system",c.FIRST)]
    full=history.copy()
    cycle=0
    recovered=None
    if os.environ.get("LEDGER_RESUME") and scenario is not None and level==72:
        from resume import restore
        recovered=restore(Path(os.environ["LEDGER_RESUME"]),pages,memory,cc,digest)
        history,full,cycle=recovered["history"],recovered["full"],recovered["cycle"]
    for page,(block,state) in enumerate(pages,1):
        if recovered and page<=recovered["last"]:
            continue
        history.extend(copy.deepcopy(block))
        full.extend(block)
        pending.extend(block)
        store=memory.load()
        assert store["cycle"]==cycle
        tokens=size(view(history,store))
        work=cc.should_compress(tokens)
        meta=dict(level=level,cycle=cycle,page=page,fixture=digest,pre=tokens)
        if work:
            cycle+=1
            base_tokens=size(history) if display(store) else tokens
            print("compress",level,page,cycle,tokens,"base",base_tokens,flush=True)
            retries=(1,2)
            if recovered:
                assert page==recovered["page"] and tokens==recovered["pre"]
                assert history==recovered["checkpoint"]
                retries=(2,)
                recovered=None
            for attempt in retries:
                c.idle()
                aux.clear()
                t=time.monotonic()
                out=cc.compress(copy.deepcopy(history),current_tokens=tokens)
                dt=round(time.monotonic()-t,3)
                telemetry=cc._last_compression_telemetry or {}
                meta.update(cycle=cycle,compression_s=dt,rows_before=len(history),rows_after=len(out),
                            method=telemetry.get("method"),failure=telemetry.get("failure_class"),
                            aux=copy.deepcopy(aux),attempt=attempt,pre_base=base_tokens)
                if out!=history and cc._previous_summary and meta["method"]=="llm_summary":
                    break
                c.save("failures.jsonl",meta)
                dump(f"failed-{page}.json",history)
                print("failed",cycle,attempt,meta["failure"],flush=True)
                if attempt==2 or meta["failure"]!="summary_truncated_failure":
                    raise RuntimeError("no summary")
                # One retry of the identical history, after the cooldown. No fact update on failure.
                time.sleep(65)
            history=out
            print("compressed",dt,aux[0]["output"],flush=True)
            c.idle()
            info,audit=memory.update(pending,cycle)
            pending=[]
            store=memory.load()
            meta["memory"]=info
            c.save("updates.jsonl",dict(page=page,cycle=cycle,stats=info,**audit))
            print("registry",page,info["subjects"],"events",info["events"],"unverified",info["unverified"],"tokens",info["registry_tokens"],"errors",len(audit["classification"]["errors"]),flush=True)
            print("facts",page,info["picked"],info["stored"],info["tokens"],"evicted",
                  len(info["evicted"]),"rejects",info["rejects"],"sec",info["seconds"],flush=True)
        if work or page==c.PAGES:
            live=view(history,store)
            base_count=size(history)
            meta.update(event="compressed" if work else "end",source=size(full),post=size(live),
                        post_base=base_count,card_tokens=c.token_count(display(store)))
            dump(f"base-{page}.json",history)
            dump(f"private-{page}.json",live)
            measure(live,labels,state,meta)
        if page==c.PAGES:
            assert size(full)==(541771 if scenario is None else 543603)
            if scenario is not None:
                shadow=memory.base.load()
                old=quotes_view(history,shadow)
                dump("quotes-68.json",old)
                print("full quotes control",level,page,flush=True)
                measure(old,labels,state,dict(level=level,page=page,cycle=cycle,fixture=digest,
                    pre=base_count,post=size(old),post_base=base_count,source=meta["source"],
                    card_tokens=c.token_count(as_text(shadow["cards"])),event="quotes"))
            print("paired control without memory",level,page,flush=True)
            measure(history,labels,state,dict(level=level,page=page,cycle=cycle,fixture=digest,
                pre=base_count,post=base_count,source=meta["source"],event="paired"))
    print("done",level,cycle,flush=True)


if __name__=="__main__":
    run(int(sys.argv[1]))
