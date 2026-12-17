"""Only narrow excerpts from the synthetic 72k incident. No raw profile, prompts or local paths."""
import json,re,sys
from pathlib import Path
from export import DATA, load, rows
from fact_store import as_text
from review import write
from score import plan_check

def main(folder):
    raw=folder/"changes-72"
    states={u["page"]:u["state"] for u in rows(raw/"updates.jsonl")}
    probes=rows(raw/"plans.jsonl")
    records=[]
    for p,state in states.items():
        if p<30:
            continue
        plan=next(r for r in probes if r["page"]==p)
        context=load(raw/f"base-{p}.json")
        excerpt=next(m["content"] for m in context if m.get("_compressed_summary"))
        relevant=[s for s in excerpt.splitlines() if "Дюна" in s and len(s)<230 and not any(w in s for w in ["/","\\","http","@"])]
        quotes=[s for s in as_text(state["cards"]).splitlines() if "Дюна" in s]
        x=next(r for r in plan_check(plan,p) if r["name"]=="Дюна")
        records.append(dict(page=p,expected=x["want"],answer=x["got"],label=x["label"],
                        quotes=" | ".join(quotes),summary_lines=" | ".join(relevant[:4]),
                        ellipsis=int("\n...\n\n## Anchor Index" in excerpt)))
    write("incident",records)

if __name__=="__main__":
    main(Path(sys.argv[1]))
