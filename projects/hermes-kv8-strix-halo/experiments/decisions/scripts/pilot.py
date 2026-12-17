"""Build six counterbalanced worksheets, or score locally collected review files."""
import csv
import json
from pathlib import Path
import random
import sys
from collections import Counter,defaultdict
from export import DATA, ROOT, rows
from changes import CASES, events, expected, CHAT
from facts import LABELS
from score import clean_sheet, clean, grade, norm

ARMS=[(level,mode) for level in (72,128,192) for mode in ("on","off")]
VERSION="hermes-review-20261217-v1"

def make_forms():
    ordered=rows(DATA/"observations.jsonl")
    last={(s["level"],"off" if s["stats"]["event"]=="paired" else "on"):s for s in ordered
          if s["scenario"]=="changes" and s["stats"]["page"]==68}
    assert set(last)==set(ARMS)
    lookup={v:k for k,v in LABELS.items()}
    qa={(int(x["level"]),x["mode"],x["key"]):x["got"] for x in
        csv.DictReader((DATA/"answers.csv").read_text(encoding="utf-8-sig").splitlines())
        if x["page"]=="68" and x["scenario"]=="changes"}
    jobs=[]
    for name,*_ in CASES:
        turns=[[u,r] for _,k,u,r,__ in events() if k==name]
        proposals=[["" if (got:=clean_sheet(last[a]).get(norm(name))) is None else str(got)] for a in ARMS]
        jobs.append(dict(kind="order",name=name,turns=turns,asks=["Какой тираж действует по заказу «"+name+"»?"],
                targets=[expected(68)[name]],proposals=proposals))
    rng=random.Random(171226)
    rng.shuffle(jobs)
    dialogs=[]
    for _,kind,u,a,q1,v1,q2,v2 in CHAT:
        proposals=[["" if (v:=qa[l,mode,lookup[t]])=="null" else v for t in (v1,v2)] for l,mode in ARMS]
        dialogs.append(dict(kind="dialog",name="Детали разговора",turns=[[u,a]],asks=[q1,q2],
                    targets=[v1,v2],proposals=proposals))
    rng.shuffle(dialogs)
    jobs+=dialogs
    assert len(jobs)==43
    forms=[]
    key={}
    for n in range(6):
        part=[]
        for i,j in enumerate(jobs):
            k=(n+i)%6
            token=f"T{i+1:02d}"
            part.append(dict(id=token,kind=j["kind"],title=j["name"],turns=j["turns"],asks=j["asks"],given=j["proposals"][k]))
            key[n+1,token]=dict(arm=ARMS[k],kind=j["kind"],targets=j["targets"],given=j["proposals"][k])
        rng.shuffle(part)
        forms.append(part)
        assert sorted(Counter(key[n+1,r["id"]]["arm"] for r in part).values())==[7,7,7,7,7,8]
        assert all(sum(key[n+1,r["id"]]["arm"]==a and r["kind"]=="order" for r in part)==3 for a in ARMS)
    for r in forms[0]:
        assert {key[n,r["id"]]["arm"] for n in range(1,7)}==set(ARMS)
    return forms,key

def build():
    forms,key=make_forms()
    text=(ROOT/"scripts"/"pilot_template.html").read_text(encoding="utf-8")
    bundle=json.dumps(forms,ensure_ascii=False,separators=(",",":")).replace("<","\\u003c")
    html=text.replace("__FORMS__",bundle).replace("__VERSION__",VERSION)
    (ROOT/"pilot.html").write_text(html,encoding="utf-8")
    print("Validated six forms with 43 tasks each. Wrote pilot.html.")

def points(key,values):
    if key["kind"]=="order":
        return int(clean(values[0])==key["targets"][0])
    return sum(grade(t,v) for t,v in zip(key["targets"],values,strict=True))

def summarize(paths):
    forms,key=make_forms()
    total=defaultdict(Counter)
    samples=Counter()
    for path in paths:
        result=json.loads(Path(path).read_text(encoding="utf-8-sig"))
        assert result["version"]==VERSION
        n=result["form"]
        assert type(n)==int and 1<=n<=6
        samples[n]+=1
        assert len(result["rows"])==43,"only complete forms"
        for template,r in zip(forms[n-1],result["rows"],strict=True):
            assert template["id"]==r["id"]
            spec=key[n,r["id"]]
            assert len(r["after"])==len(spec["targets"])
            assert type(r["ms"])==int and r["ms"]>=0 and type(r["skipped"])==bool
            before=points(spec,spec["given"])
            after=0 if r["skipped"] else points(spec,r["after"])
            count=len(spec["targets"])
            total[(*spec["arm"],spec["kind"])].update(
                tasks=1,ms=r["ms"],skipped=int(r["skipped"]),interruptions=r["interruptions"],
                fields=count,correct_before=before,correct_after=after,
                edited=int(not r["skipped"] and r["after"]!=spec["given"]),accepted=int(after==count))
    print("Forms",dict(samples))
    if len(samples)!=6 or len(set(samples.values()))!=1:
        print("Unbalanced worksheet counts. Do not rank modes by time.")
    for (level,mode,kind),r in sorted(total.items()):
        print(level,mode,kind,dict(r),"seconds per fully correct task",
              round(r["ms"]/1000/r["accepted"],2) if r["accepted"] else None)

if __name__=="__main__":
    if len(sys.argv)==1: build()
    else: summarize(sys.argv[1:])
