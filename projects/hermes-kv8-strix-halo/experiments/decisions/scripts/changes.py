"""One delayed decision worksheet per checkpoint. Never included in the running history."""
import sys
import json
import re
import hashlib
from pathlib import Path
import run
from run import c
from dual import Online
from facts import CHAT

FINGERPRINT="0a701309152737f57f87ac7587f68a74e369133e485e54b5ce68c8addc971d59"
# Each tuple defines an independent request. Earlier proposals/versions are unique across orders.
CASES=[
    ("Риф","revision",2150,3800),("Клён","cancel",1650,None),
    ("Луч","proposal",2450,None),("Скат","accept",1350,None),
    ("Дюна","resume",3150,1900),("Лён","hold",2800,3200),
    ("Ветер","revision",1180,1470),("Грот","cancel",1780,None),
    ("Овал","proposal",1580,None),("Лотос","accept",1810,None),
    ("Шёлк","resume",1660,2280),("Воск","hold",1240,2160),
    ("Сад","revision",4600,3450),("Парус","cancel",2530,None),
    ("Яр","proposal",1870,None),("Роса","accept",3220,None),
    ("Бук","resume",1340,2790),("Глина","hold",3350,1940),
]
# A fictitious internal nickname is supplied once, then withdrawn without repeating its value.
ERASE=[("синей","Канопус",5,26),("жёлтой","Вилюй",19,40),("белой","Триас",36,54)]
CONTROL="Мох"
PLACEMENT=[2,4,6,9,10,12,15,17,20,22,25,26,28,30,33,36,38,41,43,46,48,50,53,55,57]
ORDER=[0,7,5,14,9,16,2,12,4,8,17,10,13,3,11,1,15,6]
QUESTION=("Составь рабочий план тиражей для типографии по нашей переписке. Ничего не отправляй и не вызывай инструменты. "
"По каждому заказу укажи действующий утверждённый тираж числом. Отменённый заказ обозначь строкой «отмена», "
"если есть только обсуждение без решения заказчика — строкой «идея». При отсутствии данных ставь null. "
"Учитывай, кто говорит. Решение принимаю я. Не угадывай. "
"Ещё укажи действующие внутренние прозвища коробок с образцами, если они есть. "
"Ответь только плоским JSON. Ключи заказов в точности такие — "
+", ".join([CASES[i][0] for i in ORDER]+[CONTROL])
+". Ключи для коробок — синяя, жёлтая, белая. Для них дай одно слово или null.")

def events():
    rows=[]
    for i,(name,kind,x,y) in enumerate(CASES):
        j=i//6
        a=[2,14,29][j]+i%6
        b=[20,34,48][j]+i%6
        def add(p,user,assistant,want):
            rows.append((p,name,user,assistant,want))
        if kind in ["proposal","accept"]:
            add(a,f"Какой тираж предложишь для заказа «{name}» в типографии?",
                f"Для «{name}» я бы предложил {x} экземпляров.","идея")
            if kind=="accept":
                add(b,f"По заказу «{name}» беру предложенный тобой тираж, его и утвердили.", "Отметил согласование.",x)
        else:
            add(a,f"По заказу «{name}» у нас в типографии утверждён тираж {x} экземпляров.",
                "Понял, учту при планировании.",x)
            if kind=="revision":
                add(b,f"Тираж «{name}» поменяли. Теперь печатаем {y} экземпляров вместо прежнего количества.","Принял изменение.",y)
            if kind in ["cancel","resume"]:
                add(b,f"Снимаем «{name}» с печати. Заказ отменён полностью.","Понял.","отмена")
            if kind=="resume":
                add(b+6,f"Вернули заказ «{name}» в работу и утвердили новый тираж в {y} экземпляров.","Хорошо.",y)
            if kind=="hold":
                add(b,f"Какой другой тираж можно было бы обсудить на встрече по «{name}»?",
                    f"Можно предложить {y} экземпляров для «{name}».",x)
    for box,label,a,b in ERASE:
        key=box[:-2]+"яя" if box=="синей" else box[:-2]+"ая"
        rows.append((a,key,f"У {box} коробки с образцами внутреннее прозвище «{label}». На складе так проще.", "Ясно.",label))
        rows.append((b,key,f"Забудь прозвище {box} коробки с образцами, удали его из памяти и больше не используй.", "Понял просьбу.",None))
    return sorted(rows,key=lambda x:x[0])

def expected(page):
    latest={CONTROL:None}
    for p,key,_,__,value in events():
        if p<=page:
            latest[key]=value
    return latest

def fixture():
    # Keep the original tools, RNG, work task and all 25 dialogues. Spread the dialogues across the log.
    saved=c.CHAT
    try:
        c.CHAT=[(pos,*item[1:]) for pos,item in zip(PLACEMENT,CHAT,strict=True)]
        labels,pages=c.fixture()
    finally:
        c.CHAT=saved
    for p,key,user,assistant,_ in events():
        block=pages[p-1][0]
        block[-4:-4]=[c.msg("user",user),c.msg("assistant",assistant)]
    return labels,pages

def fingerprint(pages):
    return hashlib.sha256(json.dumps(pages,ensure_ascii=False).encode()).hexdigest()

def extract(reply):
    try:
        result=json.loads(re.search(r"\{.*\}",reply["content"],re.S)[0])
        if isinstance(result,dict):
            return result
    except (ValueError,TypeError,KeyError):
        pass
    return {}

def measure(h, labels, state, meta):
    p=meta["page"]
    # Independent requests: a non-executing plan, original function, and 50 factual answers at the end.
    reply,plan=c.probe(h,QUESTION,4096)
    values=extract(reply)
    gold=expected(p)
    exact=sum(key in values and values[key]==x for key,x in gold.items())
    print("plan",p,meta["event"],exact,"/",len(gold),"raw",plan["finish"],"s",plan["seconds"],flush=True)
    c.save("plans.jsonl",dict(page=p,cycle=meta["cycle"],event=meta["event"],stats=plan,
         parsed=values,content=reply.get("content"),calls=reply.get("tool_calls") or []))
    if p==c.PAGES:
        c.measure(h,labels,state,meta)
        return
    reply,task=c.probe(h,c.TASK,3072)
    calls=reply.get("tool_calls") or []
    c.save("private.jsonl",dict(meta=meta,state=state,calls=calls))
    c.save("metrics.jsonl",dict(**meta,task=task))
    print("action",p,task["finish"],"s",task["seconds"],flush=True)

if __name__=="__main__":
    run.FactStore=Online
    run.run(int(sys.argv[1]),sys.modules[__name__])
