"""Plot measured checkpoints and final recall on one matched synthetic transcript."""
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from review import rows, GROUPS, NAMES

ROOT=Path(__file__).resolve().parents[1]
table=rows('recall.csv')
groups={l:[r for r in table if int(r["level_k"])==l] for l in (72,128,192,0)}
bg="#10192B"
white="#F1F6FF"
muted="#BCC9DE"
line="#30435D"
mint="#64E7C3"
gold="#FFC078"
lavender="#BAAAFF"
palette={72:gold,128:mint,192:lavender,0:white}
fig=plt.figure(figsize=(11.6,11.3),facecolor=bg)
def label(x,y,s,size=13,c=white,b=False,align="left"):
    fig.text(x,y,s,ha=align,va="center",fontsize=size,color=c,
             fontweight="bold" if b else "normal")
def rule(y):
    fig.add_artist(plt.Line2D([.055,.946],[y,y],lw=1,color=line))
label(.055,.955,"HERMES    /    ПАМЯТЬ ДИАЛОГА",13,mint,True)
label(.945,.955,"16.12.2026    ·    QWEN4-35B-A3B    ·    HT4    ·    KV8",11,muted,False,"right")
label(.053,.897,"Что осталось от 50 деталей?",32,white,True)
label(.055,.849,"25 коротких диалогов в журнале на 541 771 токен. Просьбы запомнить не было.",14,muted)
rule(.814)
label(.055,.780,"Верные ответы после каждого сжатия",17,white,True)
label(.89,.780,"Финал",14,muted,True,"center")
for i,l in enumerate((72,128,192)):
    g=groups[l]
    c=palette[l]
    y=.700-i*.105
    label(.055,y,f"{l}k",19,c,True)
    count=sum(r['event']=='compressed' for r in g)
    label(.055,y-.030,f"{count} " + ("сжатия" if count in (2,3,4) else "сжатий"),11,muted)
    traj=[r for r in g if r['event']=='compressed']
    xs=[int(r['source'])/1000 for r in traj]
    ys=[int(r["reviewed"]) for r in traj]
    ax=fig.add_axes([.16,y-.030,.638,.071],facecolor=bg)
    ax.set_xlim(39,555)
    ax.set_ylim(-6,75)
    ax.axis("off")
    for v in (0,50):
        ax.axhline(v,color=line,linewidth=1,zorder=1)
    ax.plot(xs,ys,lw=2.2,color=c,alpha=.67,zorder=2)
    for x,n,r in zip(xs,ys,traj):
        mark='o' if not (l==72 and int(r["cycle"])==2) else 'D'
        ax.scatter([x],[n],s=60,marker=mark,color=c,edgecolor=bg,zorder=3)
        ax.text(x,n+9,str(n),va='bottom',ha='center',color=c,fontsize=12,fontweight='bold')
    if g[-1]['page']=='68':
        label(.89,y,g[-1]["reviewed"]+" / 50",19,c,True,"center")
    if i==2:
        for x,t in ((100,'100k'),(200,'200k'),(300,'300k'),(400,'400k'),(500,'500k')):
            ax.text(x,-14,t,ha='center',va='top',color=muted,fontsize=10)
label(.055,.408,"По горизонтали — объём исходной истории. Ромб отмечает повтор после обрыва.",12,muted)
rule(.380)
label(.055,.348,"После всех 68 страниц",17,white,True)
for x,l in zip([.450,.584,.718,.877],[72,128,192,0]):
    label(x,.348,str(l)+"k" if l else "Без сжатия",13,palette[l],True,"center")
for i,category in enumerate(GROUPS):
    y=.305-i*.039
    label(.056,y,NAMES[category],13,white)
    for x,l in zip([.450,.584,.718,.877],[72,128,192,0]):
        g=groups[l]
        if g and g[-1]['page']=='68':
            label(x,y,f"{g[-1][category]} / 10",14,palette[l],True,"center")
rule(.114)
label(.055,.083,"50 вопросов одним списком. Ответы проверены по смыслу и не попадали в историю.",12,muted)
label(.055,.050,"Один сценарий на порог. В журнале преобладают результаты инструментов.",12,muted)
fig.savefig(ROOT/"recall.png",dpi=154,facecolor=bg)
