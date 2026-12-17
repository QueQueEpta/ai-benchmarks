"""Resume a failed synthetic arm from the last successful *pre-probe* snapshot.
Use an empty working directory. Hermes rehydrates its summary from the transcript.
Neither earlier answers nor any content from the failed call is fed to the model.
"""
import copy
import hashlib
import json
from pathlib import Path
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parent / sys.argv[1]))
import chain as c

origin = Path(sys.argv[2]).resolve()
assert origin != Path.cwd() and not Path("metrics.jsonl").exists()
failure = json.loads((origin/"failure.jsonl").read_text(encoding="utf-8").splitlines()[-1])
level = failure["level"]
last = json.loads((origin/"metrics.jsonl").read_text(encoding="utf-8").splitlines()[-1])
prev = last["page"]
labels,pages=c.fixture()
fingerprint=hashlib.sha256(json.dumps(pages,ensure_ascii=False).encode()).hexdigest()
assert failure["fixture"] == last["fixture"] == fingerprint
history=json.loads((origin/f"private-{prev}.json").read_text(encoding="utf-8"))
assert c.token_count(c.render(history)) == last["post"]
all_rows=[c.msg("system",c.FIRST)]+[row for block,_ in pages[:prev] for row in block]
aux=[]
cc=c.setup(level,aux)
cycle=last["cycle"]
print("resume",level,"after page",prev,"cycle",cycle,flush=True)
for page,(block,state) in enumerate(pages[prev:],prev+1):
    history.extend(copy.deepcopy(block))
    all_rows.extend(block)
    tokens=c.token_count(c.render(history))
    meta=dict(level=level,cycle=cycle,page=page,fixture=fingerprint,pre=tokens)
    work=False
    if cc.should_compress(tokens):
        cycle+=1
        if cycle==last["cycle"]+1:
            assert (page,cycle,tokens,len(history)) == (failure["page"],failure["cycle"],failure["pre"],failure["rows_before"])
        print("compress",level,page,cycle,tokens,flush=True)
        c.idle()
        aux.clear()
        t=time.monotonic()
        out=cc.compress(copy.deepcopy(history),current_tokens=tokens)
        dt=round(time.monotonic()-t,3)
        tel=cc._last_compression_telemetry or {}
        meta.update(cycle=cycle,compression_s=dt,rows_before=len(history),rows_after=len(out),
                    method=tel.get("method"),failure=tel.get("failure_class"),aux=aux.copy())
        if not (out!=history and cc._previous_summary and meta["method"]=="llm_summary"):
            c.save("failure.jsonl",meta)
            raise RuntimeError(f"Compression failed {meta}")
        history=out
        work=True
        print("compressed",dt,aux,flush=True)
    if work or page==c.PAGES:
        meta.update(event="compressed" if work else "end",
                    source=c.token_count(c.render(all_rows)),post=c.token_count(c.render(history)))
        Path(f"private-{page}.json").write_text(json.dumps(history,ensure_ascii=False),encoding="utf-8")
        c.measure(history,labels,state,meta)
print("done",level,cycle,flush=True)
