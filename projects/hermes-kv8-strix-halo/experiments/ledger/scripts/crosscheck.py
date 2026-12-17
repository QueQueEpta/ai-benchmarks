"""Post-hoc audit only. Compare model decisions to saved states before looking up the evaluation key."""
from export import DATA, rows
from review import write
import score

def compare(plan, state):
    answer=score.clean_sheet(plan)
    for key,item in state["states"].items():
        value={"active":item["value"],"proposal":"идея","cancelled":"отмена"}[item["status"]]
        got=answer.get(key,"absent")
        yield dict(name=item["name"],source=item["source"],registered=value,model=got,
                   conflict=int(got!=value))

def probes():
    updates=rows(DATA/"memory.jsonl")
    for x in rows(DATA/"observations.jsonl"):
        m=x["stats"]
        if x["scenario"]!="changes" or m["event"] not in ("compressed","end"):
            continue
        u,=[v for v in updates if v["scenario"]=="changes" and v["level"]==x["level"]
            and v["cycle"]==m["cycle"]]
        yield "new",x["level"],m["page"],u,x["plan"]
    historic=rows(DATA/"rebuilt.jsonl")
    for x in rows(DATA/"incident.jsonl"):
        if x["mode"]=="ledger":
            u=next(v for v in reversed(historic) if v["page"]<=x["page"])
            yield "snapshot",72,x["page"],u,x

def main():
    report=[]
    for arm,level,page,u,plan in probes():
        # No expected answer is used in deciding whether to flag a mismatch.
        checked=list(compare(plan,u["state"]))
        gold={q["name"]:q["want"] for q in score.plan_check(plan,page)}
        assert u["page"]<=page and {v["name"] for v in checked}==set(gold)
        for v in checked:
            target=gold[v["name"]]
            report.append(dict(arm=arm,level=level,page=page,as_of=u["page"],**v,
                target=target,model_ok=int(v["model"]==target),state_ok=int(v["registered"]==target)))
    write("crosscheck",report)
    for arm in ("new","snapshot"):
        part=[v for v in report if v["arm"]==arm]
        mismatch=[(v["level"],v["page"],v["name"],v["registered"],v["model"]) for v in part if v["conflict"]]
        print(arm,"checked",len(part),"conflicts",mismatch)

if __name__=="__main__":
    main()
