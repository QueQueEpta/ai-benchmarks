"""Create the comparison card from the validated tables."""
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from review import DATA, read, GROUPS

rows=read(DATA/"cycles.csv")
colors={"paired":"#B4BED3","memory":"#54E1BB","extra":"#C2AEFF"}
modes=["paired","memory","extra"]
levels=[72,128,192]
final={(int(r["level_k"]),r["mode"]):r for r in rows if r["page"]=="68"}
bg="#10192B"
white="#F6FAFF"
grey="#C0CDE4"
line="#2D405F"
fig=plt.figure(figsize=(12,11.8),facecolor=bg)
def text(x,y,s,size=13,color=white,bold=False,align="left"):
    fig.text(x,y,s,ha=align,va="center",fontsize=size,color=color,
             fontweight="bold" if bold else "normal")
def rule(y):
    fig.add_artist(plt.Line2D([.052,.946],[y,y],lw=1,color=line))
text(.053,.952,"HERMES    /    ПАМЯТЬ ДИАЛОГА",13,colors["memory"],True)
text(.946,.952,"17.12.2026    ·    QWEN4-35B-A3B    ·    HT4    ·    KV8",11,grey,False,"right")
text(.051,.893,"Сколько деталей вернул Hermes?",30,white,True)
text(.053,.846,"25 диалогов в журнале на 541 771 токен. Пользователь не просил запоминать факты.",13.5,grey)
rule(.811)
text(.052,.778,"Верные ответы из 50 на последней странице",17,white,True)
for x,name,t in zip([.052,.34,.63],modes,["Без записей","С автосохранением","С дополнительным отбором¹"]):
    text(x,.737,"●  "+t,12.5,colors[name],True)
for idx,l in enumerate(levels):
    y=.654-.114*idx
    text(.053,y+.010,str(l)+"k",21,white,True)
    n=int(final[l,"memory"]["cycle"])
    text(.053,y-.020,str(n)+(" сжатия" if n in (2,3,4) else " сжатий"),11.5,grey)
    ax=fig.add_axes([.196,y-.044,.706,.089],facecolor=bg)
    ax.set_xlim(0,51)
    ax.set_ylim(-.5,2.5)
    ax.axis("off")
    for j,key in enumerate(modes):
        k=2-j
        n=int(final[l,key]["reviewed"])
        ax.barh([k],[50],height=.62,color=line)
        ax.barh([k],[n],height=.62,color=colors[key])
        x=.196+.706*n/51+.009
        text(x,y+.001+(1-j)*.0296,str(n),14,colors[key],True)
rule(.354)
text(.052,.321,"Что удалось вспомнить с автосохранением",16,white,True)
for x,l in zip([.663,.775,.887],levels):
    text(x,.321,str(l)+"k",14,colors['memory'],True,"center")
for idx,(group,label) in enumerate(zip(GROUPS,["Рабочие решения","Планы","Предпочтения","Бытовые детали","Советы ассистента"])):
    y=.279-.036*idx
    text(.053,y,label,13.4)
    for x,l in zip([.663,.775,.887],levels):
        n=final[l,"memory"][group]
        text(x,y,n+" / 10",14,white,True,"center")
rule(.106)
text(.053,.075,"Для каждого порога меняли только блок памяти на одном и том же финальном снимке.",12,grey)
text(.053,.042,"¹ Отдельная проверка отбора советов ассистента. Сжатия заново не запускались.",12,colors["extra"])
fig.savefig(DATA.parent/"comparison.png",dpi=150,facecolor=bg)
