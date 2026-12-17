"""Report incomplete branches and output-limit failures separately from the completed runs."""
from pathlib import Path
import sys
from export import DATA,load,rows,save,validate_state,source
from review import write
import score,ledger

def collect(folder,label):
    scenario,k=folder.name.split('-')
    pages,_=source(scenario)
    updates=rows(folder/"updates.jsonl") if (folder/"updates.jsonl").exists() else []
    assert len(list(validate_state(pages,updates)))==len(updates)
    metrics=rows(folder/"metrics.jsonl") if (folder/"metrics.jsonl").exists() else []
    probes=rows(folder/"plans.jsonl") if (folder/"plans.jsonl").exists() else [None]*len(metrics)
    for m,pr in zip(metrics,probes,strict=True):
        u=updates[m["cycle"]-1]
        h=load(folder/f'base-{m["page"]}.json')
        assert ledger.view(h,u["state"])==load(folder/f'private-{m["page"]}.json')
        yield dict(series=label,scenario=scenario,level=int(k),stats=m,plan=pr)
    if (folder/"failures.jsonl").exists():
        for m in rows(folder/"failures.jsonl"):
            yield dict(series=label,scenario=scenario,level=int(k),stats=m,plan=None)

def main():
    report=[]
    for r in rows(DATA/"incomplete.jsonl"):
        m=r["stats"]
        orders=score.plan_check(r["plan"],m["page"]) if r["plan"] else []
        report.append(dict(series=r["series"],scenario=r["scenario"],level=r["level"],cycle=m["cycle"],
            page=m["page"],attempt=m["attempt"],seconds=m["compression_s"],output=m["aux"][0]["output"],
            finish=m["aux"][0]["finish"],failure=m["failure"] or "",ledger=m.get("memory",{}).get("subjects",""),
            correct=sum(q["label"]=="correct" for q in orders) if orders else "",orders=len(orders) if orders else ""))
    write("incomplete",report)
    print("Interrupted runs, successful checkpoints and failures",len(report))

if __name__=="__main__":
    if len(sys.argv)>1:
        save(DATA/"incomplete.jsonl",[r for i,folder in enumerate(sys.argv[1:],1) for r in collect(Path(folder),i)])
    main()
