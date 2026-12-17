"""Generate the Russian summary card from the recorded synthetic results."""
import csv
from pathlib import Path
from statistics import mean, median
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

root = Path(__file__).resolve().parents[1]
with (root / "data" / "summary.csv").open(encoding="utf-8") as f:
    rows = list(csv.DictReader(f))

bg, white, grey, violet, green, orange = "#111A2B", "#F5F7FF", "#BBC6DB", "#B6A8FF", "#54E3BD", "#FFB867"
fig = plt.figure(figsize=(10.8, 10.8), facecolor=bg)


def text(x, y, label, size, color=white, bold=False, align="left"):
    fig.text(x, y, label, color=color, fontsize=size,
             weight="bold" if bold else "normal", va="center", ha=align)


def number(n):
    return f"{n:.1f}".replace(".", ",")


text(.067, .943, "HERMES    /    ЛОКАЛЬНЫЕ МОДЕЛИ", 13, violet, True)
text(.933, .943, "16.12.2026    /    @pleasurequant", 13, grey, False, "right")
text(.064, .864, "Когда сжимать историю?", 36, white, True)
text(.067, .800, "Qwen4-35B-A3B  ·  HT4  ·  KV8  ·  MTP  ·  AMD Strix Halo", 16, grey)
text(.065, .702, "72k → 128k", 36, green, True)
text(.495, .728, "Оба порога дали 35/36 точных полей", 14, white, True)
text(.495, .685, "и 2/2 верных вызовов после сжатия.", 14, white)
text(.067, .598, "Порог", 13, grey, True)
text(.202, .598, "Среднее время сжатия, с", 13, grey, True)
text(.866, .598, "Вызовы¹", 13, grey, True, "center")
levels = [72, 96, 128, 160, 192]
ax = fig.add_axes([.202, .223, .546, .335], facecolor=bg)
ax.spines[:].set_visible(False)
ax.tick_params(length=0, labelcolor=bg, labelsize=1)
ax.set_yticks([])
ax.set_xlim(0, 55)
ax.set_ylim(-.5, 4.5)
for i, level in enumerate(levels):
    group = [r for r in rows if r["stage"] == "after" and int(r["level_k"]) == level]
    assert len(group) == 2
    seconds = mean(float(r["compression_s"]) for r in group)
    valid = sum(int(r["passed"]) for r in group)
    y = 4 - i
    h = .223 + (y + .5) * .335 / 5
    color = green if level == 128 else "#627BA2"
    ax.barh(y, seconds, height=.54, color=color)
    ax.text(seconds+1.1, y, number(seconds), va="center", color=white, fontsize=15, weight="bold")
    text(.067, h, f"{level}k", 16, green if level == 128 else white, True)
    text(.866, h, f"{valid}/2", 16, orange if valid < 2 else white, True, "center")

text(.067, .182, "¹ Верный инструмент и все шесть аргументов с первой попытки.", 13, grey)
text(.067, .145, "На 160k модель один раз запросила журнал повторно.", 13, orange)
speed = median(float(r["decode_tps"]) for r in rows if r["level_k"] == "128" and r["stage"] == "facts")
text(.067, .079, f"128k   /   {number(speed)} ток/с в тесте фактов   ·   29,97 ГБ с MTP и n-gram", 13, white, True)
text(.067, .043, "Три журнала для фактов, два сценария для инструментов. Данные синтетические.", 11, grey)
fig.savefig(root / "hermes-kv8.png", dpi=125, facecolor=bg)
plt.close(fig)
