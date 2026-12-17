import sys
import hashlib
import json
import copy
from pathlib import Path
src=Path(__file__).resolve().parent
sys.path.insert(0,str(src/'codes'))
import chain as neutral
from compress import compressor
import agent.context_compressor as backend
test=neutral.fixture()[1]
raw=copy.deepcopy(test)
raw[0][0][0]["content"]=raw[0][0][0]["content"].replace(" Позже"," Сохраняй постоянные метки K01–K50 для итоговой сверки. Позже")
assert hashlib.sha256(json.dumps(raw,ensure_ascii=False).encode()).hexdigest()=="ee8dec93e02772d8dccce140d0d49a174be0831f393238da89431551f981b3bd"
assert raw[1:]==test[1:] and raw[0][0][1:]==test[0][0][1:]
class StopBeforeRequest(BaseException):
    pass
capture=[]
def stop(**kw):
    capture.append(kw['messages'])
    raise StopBeforeRequest()
backend.call_llm=stop
for level,at in [(72,9),(128,16),(192,24)]:
    snapshots=[]
    for pages in [raw,test]:
        obj=compressor(level*1000)
        history=[neutral.msg("system",neutral.FIRST)]
        for block,_ in pages[:at]:
            history.extend(copy.deepcopy(block))
        tokens=neutral.token_count(neutral.render(history))
        assert obj.should_compress(tokens)
        try:
            obj.compress(history,current_tokens=tokens)
        except StopBeforeRequest:
            stored=json.dumps(capture[-1],ensure_ascii=False,sort_keys=True)
            snapshots.append(stored)
    print(level,[len(x) for x in snapshots], 'contains reminder', ['Сохраняй постоянные' in x for x in snapshots], 'identical',snapshots[0]==snapshots[1])
    assert snapshots[0]==snapshots[1] and 'Сохраняй постоянные' not in snapshots[0]
