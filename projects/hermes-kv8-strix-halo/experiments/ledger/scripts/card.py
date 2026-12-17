"""Plot decision and factual scores on the same final base, plus a replay of the incident."""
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
final={(int(r["level"]),r["mode"]):r for r in read("cycles") if r["page"]=="68" and r["scenario"]=="changes"}
frozen={(int(r["page"]),r["mode"]):r for r in read("incident")}
bg="#10192B"
white="#F6FAFF"
grey="#BDCCE0"
line="#2D405F"
on="#54E1BB"
off="#A3B4CF"
lavender="#C6B0FF"
gold="#FFBC78"
fig=plt.figure(figsize=(12,11.8),facecolor=bg)
def text(x,y,s,size=13,color=white,bold=False,align="left"):
    fig.text(x,y,str(s),ha=align,va="center",fontsize=size,color=color,
             fontweight="bold" if bold else "normal")
def rule(y):
    fig.add_artist(plt.Line2D([.052,.946],[y,y],lw=1,color=line))
text(.053,.954,"HERMES    /    РЕЕСТР РЕШЕНИЙ",13,on,True)
text(.946,.954,"17.12.2026    ·    QWEN4-35B-A3B    ·    HT4    ·    KV8",11,grey,False,"right")
text(.051,.898,"Помнит ли агент последнее решение?",28,white,True)
text(.053,.852,"543 603 токена  ·  18 заказов  ·  25 диалогов  ·  до 1 280 токенов на всю справку",13,grey)
rule(.811)
for i,(k,title,color) in enumerate([("ledger","Реестр и цитаты",on),("quotes","Только цитаты",lavender),("off","Без справки",off)]):
    text([.052,.348,.646][i],.771,title,14,color,True)
text(.052,.705,"Порог",12,grey,True)
for x,title in zip([.182,.574],["Верные решения из 18","Детали диалогов из 50"]):
    text(x,.705,title,15,white,True)
for i,l in enumerate(levels):
    y=.641-.106*i
    text(.052,y,str(l)+"k",20,white,True)
    for x,col,denom in [(.182,"correct",18),(.574,"recall",50)]:
        ax=fig.add_axes([x,y-.041,.307,.082],facecolor=bg)
        ax.set_xlim(0,denom)
        ax.set_ylim(-.5,2.5)
        ax.axis("off")
        for a,(mode,color) in enumerate([("ledger",on),("quotes",lavender),("off",off)]):
            value=int(final[l,mode][col])
            ax.barh([2-a],[denom],height=.58,color=line)
            ax.barh([2-a],[value],height=.58,color=color)
            text(x+.320,y+.02733*(1-a),value,13.4,color,True)
rule(.36)
text(.052,.32,"Повтор на прежних снимках с ошибками при 72k",17,white,True)
text(.052,.284,"Верные решения из 18 на каждой странице. Пересказ и конец истории оставались неизменными.",12.2,grey)
for x,head in [(.053,"Страница"),(.25,"Только цитаты"),(.485,"Часть цитат¹"),(.714,"Те же цитаты и реестр")]:
    text(x,.239,head,11.8,grey,True)
for j,p in enumerate((36,42,48,68)):
    y=.204-.034*j
    text(.054,y,p,13,white,True)
    for x,mode,color in [(.25,"quotes",lavender),(.485,"trimmed",off),(.714,"ledger",on)]:
        r=frozen[p,mode]
        text(x,y,r["correct"]+" / 18",13,color,True)
rule(.077)
text(.052,.054,"¹ Убраны цитаты, вошедшие в реестр. По одному полному прогону на порог. Оценено содержание.",11.4,grey)
text(.052,.027,"Решения проверяли без выполнения действий. Время проверки человеком не измерялось.",11.4,grey)
fig.savefig(root/"comparison.png",dpi=136,facecolor=bg)
