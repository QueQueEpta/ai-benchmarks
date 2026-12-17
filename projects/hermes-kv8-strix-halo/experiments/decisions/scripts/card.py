"""Plot measured paired outcomes in the report. No model or raw histories required."""
import csv
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

root=Path(__file__).resolve().parents[1]
def read(name):
    with (root/"data"/(name+".csv")).open(encoding="utf-8-sig") as src:
        return list(csv.DictReader(src))
levels=[72,128,192]
rows=read("cycles")
final={(r["scenario"],int(r["level"]),r["mode"]):r for r in rows if r["page"]=="68"}
bg="#10192B"
white="#F6FAFF"
grey="#BDCCE0"
line="#2D405F"
on="#54E1BB"
off="#C6B0FF"
warn="#FFBC78"
fig=plt.figure(figsize=(12,11.8),facecolor=bg)
def text(x,y,s,size=13,color=white,bold=False,align="left"):
    fig.text(x,y,str(s),ha=align,va="center",fontsize=size,color=color,
             fontweight="bold" if bold else "normal")
def rule(y):
    fig.add_artist(plt.Line2D([.052,.946],[y,y],lw=1,color=line))
text(.053,.952,"HERMES    /    ПАМЯТЬ И РЕШЕНИЯ",13,on,True)
text(.946,.952,"17.12.2026    ·    QWEN4-35B-A3B    ·    HT4    ·    KV8",11,grey,False,"right")
text(.051,.893,"Что осталось после серии сжатий?",29,white,True)
text(.053,.848,"В финале меняли только блок цитат. По одному полному прогону каждого сценария на порог.",12.5,grey)
rule(.811)
text(.052,.775,"Верные решения и ответы",16,white,True)
text(.600,.775,"С цитатами",13,on,True)
text(.787,.775,"Без цитат",13,off,True)
series=[("dual","recall",50,"Ранние факты"),("changes","recall",50,"Факты по ходу работы"),("changes","correct",18,"План заказов")]
for j,(scenario,col,denom,name) in enumerate(series):
    x=.176+.271*j
    text(x,.728,name,13,white,True)
    text(x,.7,("Из 18 заказов" if denom==18 else "Из 50 деталей"),11,grey)
for i,l in enumerate(levels):
    y=.637-.097*i
    text(.052,y,str(l)+"k",20,white,True)
    for j,(scenario,col,denom,name) in enumerate(series):
        x=.176+.271*j
        ax=fig.add_axes([x,y-.032,.188,.064],facecolor=bg)
        ax.set_xlim(0,denom)
        ax.set_ylim(-.5,1.5)
        ax.axis("off")
        for a,(mode,color) in enumerate([("on",on),("off",off)]):
            value=int(final[scenario,l,mode][col])
            ax.barh([1-a],[denom],height=.62,color=line)
            ax.barh([1-a],[value],height=.62,color=color)
            text(x+.200,y+.016-a*.032,value,14,color,True)
rule(.385)
text(.052,.348,"После каждого сжатия",16,white,True)
text(.052,.309,"Показано число верных решений по уже поступившим заказам. Ошибки выделены оранжевым.",12,grey)
for i,l in enumerate(levels):
    rr=[r for r in rows if r["scenario"]=="changes" and int(r["level"])==l and r["event"]=="compressed"]
    y=.257-.055*i
    text(.052,y,str(l)+"k",14,white,True)
    for j,r in enumerate(rr):
        x=.18+.775*j/max(10,len(rr))
        val=r["correct"]+"/"+r["cases"]
        text(x,y,val,12.5,(warn if r["repairs"]!="0" else on),True,"center")
rule(.102)
text(.052,.07,"Ранние факты и факты по ходу работы взяты из двух разных журналов. В обоих одни и те же 50 вопросов.",11.4,grey)
text(.052,.038,"В плане оценено содержание. Нарушения формата JSON и результаты просьб забыть данные приведены в отчёте.",11.4,grey)
fig.savefig(root/"comparison.png",dpi=140,facecolor=bg)
