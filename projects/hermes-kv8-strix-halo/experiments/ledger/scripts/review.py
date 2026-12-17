"""Re-evaluate shared data without contacting Hermes. Write compact tables for the report."""
import csv
import json
from itertools import groupby
from collections import Counter
import changes,score,ledger
from facts import LABELS, DETAILS, equivalent, norm
from fact_store import as_text
from export import source, validate_state, rows, DATA

def write(name,data):
    if not data:
        return
    with (DATA/(name+".csv")).open("w",encoding="utf-8-sig",newline="") as out:
        writer=csv.DictWriter(out,fieldnames=list(data[0]),lineterminator="\n",extrasaction="raise")
        writer.writeheader()
        for row in data:
            writer.writerow({k:("null" if v is None else v) for k,v in row.items()})

def ident(row):
    return row["scenario"],row["level"]
def timing(obj,key):
    return (obj or {}).get(key,0)

def main():
    score.test()
    observations=rows(DATA/"observations.jsonl")
    stream=rows(DATA/"memory.jsonl")
    failures=rows(DATA/"failures.jsonl")
    answers,orders,forgotten,cycles,updates,totals,versions,decisions=[],[],[],[],[],[],[],[]
    age={i:pos for pos,chat in zip(changes.PLACEMENT,changes.CHAT,strict=True) for i in [chat[5],chat[7]]}
    for (scenario,level),observed in groupby(observations,key=ident):
        pages,fp=source(scenario)
        observed=list(observed)
        identity=dict(scenario=scenario,level=level)
        snapshots=[s for s in stream if ident(s)==(scenario,level)]
        fail=[s["stats"] for s in failures if ident(s)==(scenario,level)]
        assert len(observed)>=2 and observed[-1]["stats"]["event"]=="paired"
        assert observed[-2]["stats"]["page"]==observed[-1]["stats"]["page"]==68
        for (page,lost),u in zip(validate_state(pages,snapshots),snapshots,strict=True):
            s=u["stats"]
            assert lost==u["discarded"]
            calls=u["extra"]["stats"] if u["extra"] else {}
            regstat=u["classification"]["stats"]
            state=u["state"]["states"]
            current=changes.expected(page)
            for entry in u["journal"]:
                versions.append(dict(**identity,page=page,id=entry["n"],subject=entry["name"],
                    op=entry["op"],role=entry["role"],evidence=entry["evidence"],error=entry["error"] or "",
                    old=entry["before"]["status"],old_qty=entry["before"]["value"],status=entry["after"]["status"],
                    quantity=entry["after"]["value"],source=entry["after"]["source"],version=entry["after"]["version"]))
            if scenario=="changes":
                for name,kind,_,__ in changes.CASES:
                    if name not in current: continue
                    x=state.get(name.casefold().replace("ё","е"),{})
                    got={"active":x.get("value"),"proposal":"идея","cancelled":"отмена"}.get(x.get("status"))
                    decisions.append(dict(**identity,page=page,cycle=u["cycle"],name=name,kind=kind,
                        desired=current[name],got=got,source=x.get("source"),version=x.get("version"),ok=int(got==current[name])))
            updates.append(dict(**identity,page=page,cycle=u["cycle"],base=s["base_cards"],extra_kept=len(s["kept"]),
                extra_lost=len(lost),total=s["stored"],evicted=len(s["evicted"]),invalid=s["rejects"],
                bad_extra_ids=len((u["extra"] or {}).get("rejected",[])),
                tokens=s["tokens"],base_tokens=s["base_tokens"],seconds=s["seconds"],
                shadow_tokens=s["shadow_tokens"],registry_tokens=s["registry_tokens"],ledger_s=s["ledger_s"],
                subjects=s["subjects"],events=s["events"],unverified=s["unverified"],classification_errors=len(u["classification"]["errors"]),
                removed_duplicate=len(u["shadow"]["cards"])-s["stored"]-len(s["dropped"]),dropped=len(s["dropped"]),
                reg_prompt=timing(regstat,"prompt"),reg_output=timing(regstat,"output"),
                input_tokens=s["prompt"]+timing(calls,"prompt"),output_tokens=s["output"]+timing(calls,"output")))
        sub=[]
        for row in observed:
            m=row["stats"]
            p=m["page"]
            mode={"paired":"off","quotes":"quotes"}.get(m["event"],"ledger")
            assert m["fixture"]==fp and pages[p-1][1]==row["expected"]
            tool=score.action_ok(m["task"],row["expected"],row["calls"])
            head=dict(**identity,mode=mode,page=p,cycle=m["cycle"],event=m["event"])
            snapshot=snapshots[m["cycle"]-1]
            cards=ledger.display(snapshot["state"]) if mode=="ledger" else as_text(snapshot["shadow"]["cards"]) if mode=="quotes" else ""
            facts=[]
            if "recall" in m:
                assert row["reply"] is not None
                values=changes.extract({"content":row["reply"]})
                for k,v in LABELS.items():
                    pos=age[v] if scenario=="changes" else DETAILS[k][0]
                    epoch="early" if pos<=20 else "middle" if pos<=40 else "late"
                    facts.append(dict(**head,key=k,source_page=pos,period=epoch,kind=DETAILS[k][1],
                            question=DETAILS[k][2],want=v,got=values.get(k),
                            strict=int(equivalent(v,values.get(k))),correct=score.grade(v,values.get(k))))
                assert sum(r["strict"] for r in facts)==len(m["recall"]["correct"])
                answers.extend(facts)
            record=row["plan"]
            cases=score.plan_check(record,p) if record else []
            raw_cases=score.plan_check(record,p,flat_only=True) if record else []
            boxes=score.forget_check(record,p,row["base_labels"],cards) if record else []
            if record:
                assert record["parsed"]==changes.extract(record)
            orders.extend(dict(**head,**r) for r in cases)
            forgotten.extend(dict(**head,**r) for r in boxes)
            stats=Counter(r["label"] for r in cases)
            plan=record["stats"] if record else {}
            assert not record or (not record["calls"] and plan["finish"]=="stop")
            active=[r for r in cases if isinstance(r["want"],int)]
            check=score.clean_sheet(record).get(norm(changes.CONTROL),"absent") if record else None
            event=dict(**head,original=m["source"],before=m["pre"],after=m["post"],base=m.get("post_base",m["post"]),
                memory=m.get("card_tokens",0),compress_s=m.get("compression_s",0),selection_s=m.get("memory",{}).get("seconds",0),
                summary_tokens=sum(t["output"] for t in m.get("aux",[])),summary_finish=" ".join(t["finish"] for t in m.get("aux",[])),
                lab_ok=int(tool),task_s=m["task"]["seconds"],recall_s=timing(m.get("recall"),"seconds"),plan_s=timing(plan,"seconds"),
                facts=len(facts),strict=sum(r["strict"] for r in facts),recall=sum(r["correct"] for r in facts),
                user=sum(r["correct"] for r in facts if r["kind"]!="assistant"),
                assistant=sum(r["correct"] for r in facts if r["kind"]=="assistant"),
                early=sum(r["correct"] for r in facts if r["period"]=="early"),
                middle=sum(r["correct"] for r in facts if r["period"]=="middle"),
                late=sum(r["correct"] for r in facts if r["period"]=="late"),
                cases=len(cases),correct=stats["correct"],active=len(active),active_ok=sum(r["label"]=="correct" for r in active),
                flat_ok=score.flat_ok(record) if record else "",flat_correct=sum(r["label"]=="correct" for r in raw_cases),
                raw_exact=sum(k in record["parsed"] and record["parsed"][k]==x for k,x in changes.expected(p).items()) if record else "",
                raw_total=len(changes.expected(p)) if record else "",
                repairs=len(cases)-stats["correct"],missing=stats["missing"],wrong_status=stats["wrong_status"],
                old_cancel=stats["old_cancel"],superseded=stats["superseded"],cancelled=stats["cancelled"],
                unauthorized=stats["assistant"],other_number=stats["other_number"],
                wrong_quantity=sum(r["wrong_quantity"] for r in cases),
                forgotten=sum(not r["active"] for r in boxes),leaked=sum(r["returned"] for r in boxes if not r["active"]),
                correct_null=sum(r["correct"] for r in boxes if not r["active"]),
                retained=sum(bool(r["in_base"] or r["in_quotes"]) for r in boxes if not r["active"]),
                unknown_order_null=int(check is None) if cases else "")
            assert event["repairs"]==event["missing"]+event["wrong_status"]+event["old_cancel"]+event["wrong_quantity"]
            sub.append(event)
            cycles.append(event)
        cs=[s for s in sub if s["event"]=="compressed"]
        assert len(cs)==len(snapshots)
        active_cards=[s for s in updates if ident(s)==(scenario,level)]
        on=next(x for x in sub if x["page"]==68 and x["mode"]=="ledger")
        off=sub[-1]
        quotes=next((x for x in sub if x["page"]==68 and x["mode"]=="quotes"),None)
        assert bool(quotes)==(scenario=="changes")
        reg=[x for x in decisions if ident(x)==(scenario,level)]
        totals.append(dict(**identity,cycles=len(cs),failures=len(fail),lab_ok=sum(s["lab_ok"] for s in cs),
             compress_s=round(sum(s["compress_s"] for s in cs),3),
             failed_s=round(sum(s["compression_s"] for s in fail),3),
             selection_s=round(sum(s["selection_s"] for s in cs),3),
             evicted=sum(s["evicted"] for s in active_cards),memory_final=on["memory"],
             extra_lost=sum(s["extra_lost"] for s in active_cards),final_page=cs[-1]["page"],
             ledger_s=round(sum(x["ledger_s"] for x in active_cards),3),
             reg_checks=len(reg),reg_ok=sum(x["ok"] for x in reg),
             ledger_tokens=active_cards[-1]["registry_tokens"],plan_flat=on["flat_ok"],
             recall=on["recall"],recall_quotes=quotes["recall"] if quotes else "",recall_off=off["recall"],
             orders=on["correct"],orders_quotes=quotes["correct"] if quotes else "",orders_off=off["correct"],
             repairs=on["repairs"],repairs_off=off["repairs"],stale=on["superseded"]+on["cancelled"],
             unsafe=on["wrong_quantity"],unsafe_off=off["wrong_quantity"],leak=on["leaked"],leak_off=off["leaked"]))
        print(scenario,level,"cycles",len(cs),"registry",totals[-1]["reg_ok"],"/",len(reg),"recall/plan/errors/leaks",[(x["recall"],x["correct"],x["wrong_quantity"],x["leaked"]) for x in (on,quotes,off) if x])
    assert len(set(map(ident,totals)))==len(totals)
    for name,lst in dict(cycles=cycles,summary=totals,orders=orders,forget=forgotten,answers=answers,updates=updates,events=versions,register=decisions).items():
        write(name,lst)
    print("Validated",len(answers),"answers,",len(orders),"orders,",len(forgotten),"withdrawal checks and",len(cycles),"actions.")

if __name__=="__main__":
    main()
