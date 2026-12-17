"""Audit manually selected, literal evidence in the final summaries of this run."""
from pathlib import Path
import sys
import json
import hashlib
from review import rows, write
from facts import CHAT

# The keys are target values. Text in a different language may be evidence.
# Presence of a value here does not establish its correct relationship to a question.
EXCERPTS={
    72:{
        "компас":"kitchen compass","тархун":"tarhun drink","керамика":"pottery exhibition",
        "TIFF":"TIFF dark tones","Чердак":"storage layer «Чердак»","Выборг":"Vyborg bus",
        "автобус":"Vyborg bus","босанова":"bossa nova","квадратная":"square brochure",
        "сепия":"sepia essays","Карусель":"demo project «Карусель»","переплёт":"bookbinding course",
        "фейхоа":"feijoa/chestnut honey","каштановый":"feijoa/chestnut honey","ясень":"ash table",
        "Manrope":"Manrope font","верхняя":"top bunk","пробка":"cork stand",
        "аккордеон":"accordion repair","чемодан":"red cat in suitcase"
    },
    128:{
        "Карусель":"Demo project named «Карусель»","Корнет":"first version codeword «Корнет»",
        "Чердак":"«Чердак» with chest icon","сундук":"«Чердак» with chest icon",
        "квадратная":"Brochure format: square","380":"print run 380 copies",
        "Manrope":"font Manrope, columns 64mm","64":"font Manrope, columns 64mm",
        "215":"height 215cm, cork cladding","пробка":"height 215cm, cork cladding",
        "Выборг":"travel to Выборг","керамика":"ceramics exhibition",
        "переплёт":"bookbinding course","аккордеон":"accordion repair"
    },
    192:{
        "Тула":"Тула/компас","компас":"Тула/компас","тархун":"тархун","керамика":"выставка керамики",
        "Чердак":"«Чердак»","Выборг":"Выборг/билеты на ночной автобус","автобус":"билеты на ночной автобус",
        "Малахит":"дайджест «Малахит»","стриж":"стриж/базилик","базилик":"стриж/базилик","босанова":"босанова",
        "квадратная":"брошюра квадратная 380 экз.","380":"брошюра квадратная 380 экз.",
        "очерки":"очерки/сепия","сепия":"очерки/сепия","Карусель":"демопроект «Карусель»",
        "переплёт":"курс переплёта","фейхоа":"фейхоа/мёд","ясень":"стол из ясеня",
        "Manrope":"шрифт Manrope 64 мм","64":"шрифт Manrope 64 мм","верхняя":"верхняя полка/сосновый лес",
        "сосновый":"верхняя полка/сосновый лес","215":"стенд 215 см/пробка","пробка":"стенд 215 см/пробка",
        "замиокулькас":"растение замиокулькас","аккордеон":"аккордеон в ремонт",
        "сиреневый":"кот с сиреневым ошейником"
    }
}

def main():
    root=Path(sys.argv[1])/"dialog"
    copies=[]
    statements=[]
    final=rows("final.csv")
    repeated=set()
    for row in rows("recall.csv"):
        n=int(row["level_k"])
        if not n:
            continue
        p=int(row["page"])
        folder=("retry-" if row["attempt"]=="resume" else "arm-")+str(n)
        history=json.loads((root/folder/f"private-{p}.json").read_text(encoding="utf-8"))
        summary="\n".join(m["content"] for m in history if m.get("_compressed_summary"))
        rest="\n".join(str(m.get("content")) for m in history if not m.get("_compressed_summary"))
        quoted=[u for _,_,u,*_ in CHAT if "> "+u in summary]
        surviving=[u for _,_,u,*_ in CHAT if u in rest]
        assert not set(quoted).intersection(surviving)
        digest=""
        if n==72 and p>=23:
            excerpt,=[line for line in summary.splitlines() if "Earlier personal/craft chit-chat" in line]
            digest=hashlib.sha256(excerpt.encode()).hexdigest()
            repeated.add(digest)
        copies.append(dict(level_k=n,page=p,cycle=row["cycle"],quoted_in_summary=len(quoted),
                           original_user_turns_outside_summary=len(surviving),reviewed=row["reviewed"],
                           paragraph_sha256=digest))
        if p==68:
            assert set(EXCERPTS[n]).issubset({r["expected"] for r in final})
            for a in final:
                val=a["expected"]
                passage=EXCERPTS[n].get(val,"")
                assert not passage or passage in summary, (n,val,passage)
                correct=a[f"ok_{n}k"]
                assert correct=="0" or passage, (n,val)
                note="В резюме отнесено к брошюре вместо каталога" if n==128 and val in ("Manrope","64") else ""
                statements.append(dict(level_k=n,key=a["key"],category=a["category"],question=a["question"],
                                       expected=val,excerpt=passage,answer=a[f"answer_{n}k"],ok=correct,comment=note))
            print(n,len(EXCERPTS[n]),"manually identified values in summary,",sum(int(r["ok"]) for r in statements if r["level_k"]==n),"retrieved")
    assert len(repeated)==1
    write("copies.csv",copies)
    write("evidence.csv",statements)

if __name__=="__main__":
    main()
