"""Independent transitions, mixed proposals, invalid references, isolation."""
import ledger as l
from fact_store import blocks
def test():
    m=[{"role":"user","content":"Какой тираж предложишь для «Город»?"},{"role":"assistant","content":"Около 123 экземпляров."},
       {"role":"tool","content":"Утверждено 900 экземпляров."},
       {"role":"user","content":"По заказу «Город» принимаю предложение."},
       {"role":"assistant","_compressed_summary":True,"content":"новое решение 444"},
       {"role":"user","content":"Другой тираж для «Город»?"},{"role":"assistant","content":"Можно 789."},
       {"role":"user","content":"Заказ «Город» отменяем."},
       {"role":"user","content":"Беру предложенный тираж «Город»."},
       {"role":"user","content":"Заказ «Город» утверждён заново, 283 штуки."},
       {"role":"user","content":"Заказ «Город» не отменяем."},
       {"role":"user","content":"По заказу «Город» утверждены 11 или 22."}]
    b=blocks(m,38)
    assert list(l.identify(b))==list(range(38,46))
    def fake(_,s):
        assert "900" not in s and "444" not in s
        return '[[9,"set"],[38,"offer"],[39,"accept"],[40,"offer"],[41,"cancel"],[42,"accept"],[43,"set"],[44,"cancel"],[45,"set"]]',{"finish":"stop"}
    tags,log=l.classify(b,fake)
    states,trail=l.apply_events({},b,tags)
    assert len(log["errors"])==1
    assert [r["after"]["value"] for r in trail]==[None,123,123,None,None,283,283,283],trail
    assert [r["error"] for r in trail if r["error"]]==["unlinked_acceptance","ambiguous","unverified_quantity"]
    assert states["город"]["version"]==5
    assert "283" in l.registry(states) and "789" not in l.registry(states)
    assert l.apply_events(states,b,{39:tags[39]})[1][0]["error"]=="out_of_order"
    assert l.classify({},None)[0]=={}
    print("Validated ordering, acceptance, veto, missing reference, duplicates and role isolation.")
if __name__=="__main__":
    test()
