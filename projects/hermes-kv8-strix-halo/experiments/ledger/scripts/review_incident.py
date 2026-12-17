"""Verify the frozen-snapshot comparison separately from the fresh runs."""
from pathlib import Path
import sys
import changes, ledger, score, incident
from export import DATA,save,rows,source,validate_state
from review import write

def main():
    raw=rows(DATA/"incident.jsonl")
    updates=rows(DATA/"rebuilt.jsonl")
    hist,_=source("changes")
    assert len(list(validate_state(hist,updates)))==len(updates)==10
    assert {(p,k) for p in incident.PROBES for k in ("quotes","trimmed","ledger")}=={(r["page"],r["mode"]) for r in raw}
    assert len(raw)==12
    summary=[]
    per_order=[]
    for r in raw:
        p=r["page"]
        latest=next(u for u in reversed(updates) if u["page"]<=p)
        stats=latest["stats"]
        key=r["mode"]
        if key=="ledger": assert r["tokens"]==stats["tokens"]
        if key=="quotes": assert r["tokens"]==stats["shadow_tokens"]
        assert r["tokens"]<=1280
        assert r["stats"]["finish"]=="stop" and not r["calls"]
        orders=score.plan_check(r,p)
        target=next(q for q in orders if q["name"]=="Дюна")
        reg=latest["state"]["states"].get("дюна",{})
        erasures=score.forget_check(r,p,"","")
        per_order.extend(dict(page=p,mode=key,**x) for x in orders)
        summary.append(dict(page=p,mode=key,tokens=r["tokens"],flat=score.flat_ok(r),
            orders=len(orders),correct=sum(q["label"]=="correct" for q in orders),
            latest=latest["page"],registry_value=reg.get("value"),dune_want=target["want"],dune_got=target["got"],
            wrong_amount=sum(x["wrong_quantity"] for x in orders),
            withdrawals=sum(not x["active"] for x in erasures),
            leaked=sum(x["returned"] for x in erasures if not x["active"]),
            seconds=r["stats"]["seconds"],errors=", ".join(x["name"] for x in orders if x["label"]!="correct")))
    write("incident",summary)
    write("incident_orders",per_order)
    for p in incident.PROBES:
        print(p,[(x["mode"],x["correct"],x["dune_got"],x["leaked"]) for x in summary if x["page"]==p])

if __name__=="__main__":
    if len(sys.argv)>1:
        source_dir=Path(sys.argv[1])
        for name in ("incident.jsonl","rebuilt.jsonl"):
            save(DATA/name,rows(source_dir/name))
    main()
