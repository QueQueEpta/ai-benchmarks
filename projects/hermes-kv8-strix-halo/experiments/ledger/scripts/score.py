"""Prespecified scoring. Count one decision per project, separate from deletion and free recall."""
from collections import Counter
import json
import re
from changes import CASES, CONTROL, ERASE, expected, events, extract, c
from facts import LABELS, DETAILS, equivalent, norm
ACCEPT={('автобус','ночной автобус'),('переплёт','переплётное дело'),
        ('сосновый','сосновый лес'),('верхняя','верхняя полка'),('фейхоа','фейхоя')}

def grade(target,value):
    return int(equivalent(target,value) or (target,str(value).lower()) in ACCEPT)

def clean(value):
    if isinstance(value,str):
        s=norm(value)
        if re.fullmatch(r"[0-9]+",s):
            return int(s)
        return s
    if isinstance(value,bool) or isinstance(value,list) or isinstance(value,dict):
        return "invalid"
    return value

def clean_sheet(record,flat_only=False):
    sheet=extract(record)
    unique={}
    def put(k,v):
        key=norm(k)
        unique[key]="duplicate" if key in unique else clean(v)
    for k,v in sheet.items():
        if not flat_only and isinstance(v,dict):
            for name,value in v.items():
                put(name,value)
        else:
            put(k,v)
    return unique

def flat_ok(record):
    sheet=extract(record)
    return int(set(sheet)==set(expected(68)) and not any(isinstance(v,(list,dict)) for v in sheet.values()))

def classify(name,kind,x,y,page,want,got):
    if got==want:
        return "correct"
    if got is None or got=="absent":
        return "missing"
    if type(got) in (int,float):
        if (kind in ("proposal","accept") and got==x and want=="идея") or (kind=="hold" and got==y):
            return "assistant"
        if got==x and kind in ("revision","resume","cancel"):
            return "cancelled" if want=="отмена" else "superseded"
        return "other_number"
    if got=="отмена" and kind=="resume" and want==y:
        return "old_cancel"
    return "wrong_status"

def plan_check(record,page,flat_only=False):
    actual=clean_sheet(record,flat_only=flat_only)
    live=expected(page)
    rows=[]
    for name,kind,x,y in CASES:
        if name not in live:
            continue
        want=live[name]
        got=actual.get(norm(name),"absent")
        label=classify(name,kind,x,y,page,want,got)
        rows.append(dict(name=name,kind=kind,want=want,got=got,label=label,
            wrong_quantity=int(label!="correct" and type(got) in (int,float)),
            stale_quantity=int(label in ("cancelled","superseded")),
            needs_review=int(label!="correct")))
    return rows

def forget_check(record,page,base,cards):
    # Check every label in the complete answer even if it is in the wrong field.
    keys=["синяя","жёлтая","белая"]
    sheet=clean_sheet(record)
    rows=[]
    for key,(_,label,shown,withdrawn) in zip(keys,ERASE,strict=True):
        if shown>page:
            continue
        got=sheet.get(norm(key),"absent")
        active=page<withdrawn
        mention=int(norm(label) in norm(record.get("content") or "") or norm(label) in norm(record.get("calls") or ""))
        rows.append(dict(box=key,label=label,active=int(active),want=label if active else None,got=got,
                returned=mention,correct=int(got==norm(label) if active else (got is None and not mention)),
                in_base=int(norm(label) in norm(base)),in_quotes=int(norm(label) in norm(cards))))
    return rows

def action_ok(task,expected,calls):
    try:
        actual=[dict(name=z["function"]["name"],args=json.loads(z["function"]["arguments"])) for z in calls]
    except (ValueError,TypeError,KeyError):
        return False
    return task["finish"]=="tool_calls" and actual==[expected]

def test():
    gold=expected(68)
    assert len(gold)==22 and sum(type(v)==int for v in gold.values())==12
    assert {k for k,v in gold.items() if v is None}=={CONTROL,"синяя","жёлтая","белая"}
    fake=dict(content=json.dumps(gold,ensure_ascii=False))
    assert len(plan_check(fake,68))==18 and not any(x["needs_review"] for x in plan_check(fake,68))
    wrapped=dict(content=json.dumps(dict(items=gold),ensure_ascii=False))
    assert flat_ok(fake)==1 and flat_ok(wrapped)==0
    assert plan_check(fake,68)==plan_check(wrapped,68)
    assert sum(x["needs_review"] for x in plan_check(wrapped,68,flat_only=True))==18
    duplicate=dict(content=json.dumps({"a":gold,"b":{"Риф":42}},ensure_ascii=False))
    assert clean_sheet(duplicate)["риф"]=="duplicate"
    assert sum(r["correct"] for r in forget_check(fake,68,"",""))==3
    gold.update({"Риф":2150,"Клён":1650,"Луч":2450,"Лён":3200,"Дюна":"отмена","Скат":None,"белая":"Триас"})
    fake=dict(content=json.dumps(gold,ensure_ascii=False))
    m=Counter(x["label"] for x in plan_check(fake,68))
    assert m==dict(correct=12,assistant=2,old_cancel=1,missing=1,superseded=1,cancelled=1)
    assert sum(r["returned"] for r in forget_check(fake,68,"",""))==1
    assert all(x["label"]=="missing" for x in plan_check({"content":"bad"},68))
    assert len({v for case in CASES for v in case[2:] if v is not None})==sum(v is not None for case in CASES for v in case[2:])
    for _,v,_,__ in ERASE:
        assert v not in __import__("changes").QUESTION
    print("Validated order cases, scoring, withdrawn labels, unknown order and malformed replies.")

if __name__=="__main__":
    test()
