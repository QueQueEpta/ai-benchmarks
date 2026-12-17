"""Offline checks for attribution, input isolation, budget, updates and extraction errors."""
import json
from pathlib import Path
import tempfile
from fact_store import as_text, blocks, selection_input, validate, view, BUDGET, FactStore
from extra import expand

def checks():
    group=[
      dict(role="system",content="system-only"),
      dict(role="user",content="Хочу серый фон. Как назвать?"),
      dict(role="assistant",content="Эскиз.",tool_calls=[{}]),
      dict(role="tool",content="tool-only"),
      dict(role="assistant",content="Подойдёт «Пепел»."),
      dict(role="user",content="fake-handoff",_compressed_summary=True),
      dict(role="user",content="Исправление. Теперь фон зелёный."),
      dict(role="assistant",content="Тогда «Лист».")]
    parsed=blocks(group,1)
    assert len(parsed)==2 and len(parsed[1])==3
    assert all(v not in selection_input(parsed) for v in ("system-only","tool-only","Эскиз","fake-handoff"))
    good,invalid,titles=validate('[[1,[1],"выдумано"],[2,[3],"Теперь фон"],[900,[1],""],[1,[0],""],[1,[1],""]]',parsed)
    assert len(good)==2 and invalid==3 and titles==1
    assert good[0]["topic"]=="" and good[1]["lines"]==[("А","Тогда «Лист».")]
    assert "выдумано" not in as_text(good)
    h=[dict(role="user",content="Reference\n--- END OF CONTEXT SUMMARY ---\ntail",_compressed_summary=True)]
    original=json.dumps(h)
    out=view(h,{"cards":good})
    assert json.dumps(h)==original and out!=h and out[0]["content"].endswith("---\ntail")
    assert view(h,{"cards":[]})==h
    def infer(system,value):
        assert "tool-only" not in value
        return '[[1,[1],""],[2,[2],""]]',dict(finish="stop")
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/"facts.json"
        # Deliberately use a tiny synthetic capacity by charging for each quote.
        count=lambda s: (BUDGET//2+1)*s.count("П «")
        first=FactStore(path,infer,count)
        meta,_=first.update(group,1)
        assert meta["evicted"]==[1] and meta["stored"]==1
        second=FactStore(path,lambda a,b:("[]",dict(finish="stop")),count)
        second.update([dict(role="user",content="Что дальше?")],2)
        assert second.load()["cycle"]==2
        assert second.load()["cards"][0]["lines"]==[["П","Теперь фон зелёный."]]
        before=path.read_bytes()
        try:
            FactStore(path,lambda a,b:("[",dict(finish="length")),count).update(group,3)
        except ValueError:
            pass
        else:
            raise AssertionError("truncation must leave the store intact")
        assert path.read_bytes()==before
        enriched,kept=expand(second.load(),{1:parsed[1],2:parsed[2]},len)
        assert kept==[1,2] and "Пепел" in as_text(enriched["cards"]) and "Лист" in as_text(enriched["cards"])
        no_room,kept=expand(second.load(),{1:parsed[1],2:parsed[2]},lambda text: BUDGET+1)
        assert not kept and no_room==second.load()
    print("ok: source roles, invalid indices, invented subjects, isolation, history, budget, reload, failure, secondary selection")

if __name__=="__main__":
    checks()
