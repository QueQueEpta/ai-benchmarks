"""Post hoc checks on saved snapshots, with the quotation test confined to 128k. Each probe is independent."""
from pathlib import Path
import copy
import json
import re
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent / "dialog"))
import chain as c
from facts import CHAT, DETAILS, LABELS

source = Path(sys.argv[1]).resolve()
assert not Path("diagnostic.jsonl").exists()
sample = ("тархун","виолончель","компас","чемодан","Выборг","аккордеон",
          "графитовый","215","Чердак","маяк")
assert len(set(sample))==10
lookup={v:k for k,v in LABELS.items()}
first=json.loads((source/"private-16.json").read_text(encoding="utf-8"))


# Keep all other material, including instructions, operational decisions and prose.
pruned=copy.deepcopy(first)
m,=[m for m in pruned if m.get("_compressed_summary")]
removed=0
for _,_,user,*_ in CHAT:
    line="> "+user+"\n"
    if line+"\n" in m["content"]:
        line+="\n"
    if line in m["content"]:
        m["content"]=m["content"].replace(line,"",1)
        removed+=1
assert removed==25
for name,history in [("repeat",first),("omit_25_quotes",pruned)]:
    response,stats=c.probe(history,c.RECALL,6144)
    content=response.get("content") or ""
    values=json.loads(re.search(r"\{.*\}",content,re.S)[0])
    assert set(values)==set(LABELS) and not response.get("tool_calls")
    correct=sum(c.equivalent(gold,values.get(k)) for k,gold in LABELS.items())
    c.save("diagnostic.jsonl",dict(name=name,level_k=128,page=16,stats=stats,values=values,correct=correct))
    print(name,correct,stats["finish"],flush=True)

for level,folder in [(128,source),(192,source.parent/"arm-192"),(72,source.parent/"retry-72")]:
    path=folder/"private-68.json"
    if not path.exists():
        print("skipped",level,flush=True)
        continue
    final=json.loads(path.read_text(encoding="utf-8"))
    for target in sample:
        k=lookup[target]
        question=DETAILS[k][2]
        suffix=" Ответь коротко, без инструментов. Если в доступной истории этого нет, скажи «не знаю». Не угадывай."
        response,stats=c.probe(final,question+suffix,3072)
        assert not response.get("tool_calls")
        answer=response.get("content")
        c.save("diagnostic.jsonl",dict(name="single",level_k=level,page=68,stats=stats,key=k,question=question,
                                     expected=target,answer=answer))
        print(level,k,target,repr(answer)[:100],stats["finish"],flush=True)
print("done",flush=True)
