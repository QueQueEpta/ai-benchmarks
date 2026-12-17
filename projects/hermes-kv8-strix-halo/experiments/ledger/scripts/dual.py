"""Online extension of the two selectors in the previous replay, with a single bounded prompt."""
import sys
import json
import time
from pathlib import Path
import run
import extra
from fact_store import FactStore, as_text, blocks, BUDGET, selection_input

class Online:
    def __init__(self, path, infer, token_count):
        self.main=FactStore(path,infer,token_count)
        self.count=token_count
        self.path=Path(path).with_name("expanded.json")
        self.additions={}

    def load(self):
        if self.path.is_file():
            return json.loads(self.path.read_text(encoding="utf-8"))
        return self.main.load()

    def update(self, turns, cycle):
        t=time.monotonic()
        items=blocks(turns,self.main.load()["next_id"])
        info,audit=self.main.update(turns,cycle)
        assert selection_input(items)==audit["input"]
        main=self.main.load()
        selected,second=extra.choose(items,main)
        for k in selected:
            self.additions[k]=items[k]
        enriched,kept=extra.expand(main,self.additions,self.count)
        self.additions={k:self.additions[k] for k in kept}
        length=self.count(as_text(enriched["cards"])) if enriched["cards"] else 0
        assert length<=BUDGET
        tmp=self.path.with_suffix(".tmp")
        run.dump(tmp,enriched)
        tmp.replace(self.path)
        assert self.load()==enriched
        info.update(base_s=info["seconds"],base_tokens=info["tokens"],base_cards=info["stored"],
                    tokens=length,stored=len(enriched["cards"]),seconds=round(time.monotonic()-t,3),
                    selected=selected,kept=kept)
        audit.update(extra=second,primary=main,state=enriched)
        return info,audit

if __name__=="__main__":
    run.FactStore=Online
    run.run(int(sys.argv[1]))
