"""Plot measured compaction costs, with one segment per actual compression."""
import csv
from pathlib import Path
from statistics import median

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

root = Path(__file__).resolve().parents[1]
with (root / "data" / "chain.csv").open(encoding="utf-8") as file:
    rows = list(csv.DictReader(file))

levels = (72, 128, 192)
arms = {k: [r for r in rows if int(r["level_k"]) == k] for k in (*levels, 0)}
cycles = {k: [r for r in arms[k] if r["event"] == "compressed"] for k in levels}
costs = {k: [float(r["compression_s"]) for r in cycles[k]] for k in levels}
source = int(arms[0][-1]["source_tokens"])
assert all(int(arm[-1]["source_tokens"]) == source for arm in arms.values())

bg, white, grey = "#111A2B", "#F5F7FF", "#BBC6DB"
violet, green, orange = "#B6A8FF", "#54E3BD", "#FFB867"
colors = {72: violet, 128: green, 192: orange}
fig = plt.figure(figsize=(10.8, 10.8), facecolor=bg)


def text(x, y, label, size, color=white, bold=False, align="left"):
    fig.text(x, y, label, fontsize=size, color=color, va="center", ha=align,
             weight="bold" if bold else "normal")


def number(x):
    return f"{x:.1f}".replace(".", ",")


text(.063, .948, "HERMES    /    ПОВТОРНОЕ СЖАТИЕ", 13, violet, True)
text(.937, .948, "AMD STRIX HALO    /    @pleasurequant", 13, grey, False, "right")
text(.060, .866, f"Один журнал · {source:,} токена".replace(",", " "), 34, white, True)
text(.063, .799, "Qwen4-35B-A3B  ·  HT4  ·  KV8  ·  MTP  ·  Halogen 0.22.4", 16, grey)
text(.063, .714, "Сколько времени заняли все сжатия", 19, white, True)
text(.063, .668, "Каждый отрезок — одно сжатие. Длина показывает время в секундах.", 13, grey)

ax = fig.add_axes([.192, .433, .74, .204], facecolor=bg)
ax.spines[:].set_visible(False)
ax.set_xticks([])
ax.set_yticks([])
ax.set_ylim(-.5, 2.5)
maximum = max(map(sum, costs.values()))
ax.set_xlim(0, maximum * 1.24)
for i, level in enumerate(levels):
    y = 2 - i
    text(.063, .433+(y+.5)*.068, f"{level}k", 17, colors[level], True)
    start = 0
    for value in costs[level]:
        ax.barh(y, value, left=start, height=.54, color=colors[level], edgecolor=bg, linewidth=1.6)
        start += value
    ax.text(start+maximum*.024, y, number(start)+" с", va="center", color=white,
            fontsize=15, weight="bold")

positions = [.063, .263, .466, .662, .863]
for x, label in zip(positions, ["Порог", "Сжатий", "Пауза¹", "Коды²", "Действия³"]):
    text(x, .376, label, 13, grey, True, "left" if x == positions[0] else "center")

for i, level in enumerate(levels):
    group = cycles[level]
    right = sum(int(r["action_ok"]) for r in group)
    line = [f"{level}k", str(len(group)), number(median(costs[level]))+" с",
            arms[level][-1]["correct"]+"/50", f"{right}/{len(group)}"]
    for j, (x, label) in enumerate(zip(positions, line)):
        text(x, .323-i*.054, label, 16, colors[level] if j == 0 else white, True,
             "left" if j == 0 else "center")

text(.063, .148, "¹ Медиана одного сжатия.   ² Верные коды в конце журнала.", 12, grey)
text(.063, .113, "³ Нужный инструмент и все шесть аргументов сразу после каждого сжатия.", 12, grey)
text(.063, .056, "Один синтетический сценарий. Время контрольных запросов вынесено отдельно.", 11, grey)
fig.savefig(root / "chain.png", dpi=125, facecolor=bg)
plt.close(fig)
