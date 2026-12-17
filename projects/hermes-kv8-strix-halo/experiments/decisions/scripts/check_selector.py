"""Regression test for a local index mistakenly returned instead of a source block number."""
import extra
import json

def test():
    eligible=[70,71,72,74,76,77,78,79,80,81,82,83,84]
    items={k:[("П","Запрос"),("А",f"Вариант {k}")] for k in eligible}
    items[75]=[("П","Без ответа")]
    previous=(extra.c.idle,extra.infer)
    try:
        extra.c.idle=lambda:None
        for ids,correct in [([5],[]),([5,70,72,72,71.0,"74",True,None,[],75],[70,72]),([79,70],[79,70])]:
            extra.infer=lambda *args:("```json\n"+json.dumps(ids)+"\n```",dict(finish="stop"))
            kept,info=extra.choose(items,{"cards":[]})
            assert kept==correct
            assert info["rejected"]==[i for i in ids if type(i)!=int or i not in eligible]
    finally:
        extra.c.idle,extra.infer=previous
    print("Validated bad ID 5, mixed references, duplicates and valid references.")

if __name__=="__main__":
    test()
