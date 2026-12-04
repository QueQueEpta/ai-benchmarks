"""Rebuild the public benchmark figures from the recorded measurements."""
from __future__ import annotations

import json
from pathlib import Path
from statistics import median

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import MultipleLocator

ROOT = Path(__file__).resolve().parent
BACKGROUND = "#111A2B"
INK = "#F5F7FF"
MUTED = "#BBC6DB"
COLORS = {"qwen": "#A99AFF", "qwen4": "#54E3BD", "giga": "#FFB867"}
NAMES = {"qwen": "Qwen3.8", "qwen4": "Qwen4", "giga": "GigaChat4"}


def read(name):
    return json.loads((ROOT / "data" / f"{name}.json").read_text(encoding="utf-8"))


def frame(title, subtitle, note):
    fig = plt.figure(figsize=(10.8, 6.4), facecolor=BACKGROUND)
    fig.text(.075, .924, "@pleasurequant  /  LOCAL AI BENCHMARKS", color="#A99AFF",
             fontsize=10, weight="bold")
    fig.text(.075, .83, title, color=INK, fontsize=28, weight="bold")
    fig.text(.075, .773, subtitle, color=MUTED, fontsize=13)
    fig.text(.075, .061, note, color=MUTED, fontsize=10)
    return fig


def label(n):
    return f"{n:.1f}".replace(".", ",")


def axis(fig, bounds):
    ax = fig.add_axes(bounds, facecolor=BACKGROUND)
    ax.spines[:].set_visible(False)
    ax.tick_params(length=0, labelcolor=MUTED, labelsize=10, pad=8)
    ax.set_axisbelow(True)
    ax.grid(axis="x", color="#31405A", lw=.65)
    return ax


def save(fig, name):
    fig.savefig(ROOT / "charts" / name, dpi=160, facecolor=BACKGROUND)
    plt.close(fig)


def long_input():
    fig = frame("Сколько ждать на длинном входе",
                "Один и тот же текст, секунды до полного ответа ↓",
                "iGPU · MTP включён · рассуждения выключены · медиана трёх прогонов")
    ax = axis(fig, [.238, .16, .674, .53])
    for level, units in enumerate((128, 1024, 2048)):
        for index, key in enumerate(NAMES):
            values = [r["wall_s"] for r in read(f"{key}_long")
                      if r["units"] == units and r["mode"] == "off"]
            n = median(values)
            y = (2-level)*3.9 + (1-index)*.86
            ax.barh(y, n, height=.64, color=COLORS[key])
            ax.text(n+1, y, label(n), va="center", color=INK, fontsize=11, weight="bold")
    ax.set_yticks([7.8, 3.9, 0], ["≈ 2 тыс. токенов", "≈ 15 тыс.", "≈ 30 тыс."])
    ax.set_xlim(0, 70)
    ax.set_ylim(-1.5, 9.2)
    ax.xaxis.set_major_locator(MultipleLocator(10))
    for i, key in enumerate(NAMES):
        fig.text(.245+i*.195, .711, "●  " + NAMES[key], color=COLORS[key], fontsize=11)
    save(fig, "long-input.png")


def repair():
    fig = frame("Исправление функции через Hermes",
                "Что произошло после правки кода, из шести попыток на модель",
                "Три запуска с рассуждениями и три без. Проверяли одни и те же тесты.")
    independent = read("extra_repair_independent")
    for index, key in enumerate(NAMES):
        agent = [r for r in read(f"{key}_agents_extra") if r["case"] == "repair"]
        counts = [sum(r["exit"] == 0 for r in independent[f"{key}_{mode}"])
                  for mode in ("none", "medium")]
        x = .075 + .295 * index
        fig.text(x, .64, NAMES[key], fontsize=17, weight="bold", color=COLORS[key])
        fig.text(x, .49, f"{sum(counts)}/6", fontsize=48, weight="bold", color=INK)
        fig.text(x, .415, "прошли повторный запуск тестов", fontsize=10, color=MUTED)
        for slot in range(6):
            fig.text(x+.034*slot, .315, "●", fontsize=18,
                     color=COLORS[key] if slot<sum(counts) else "#40506B")
        status = sum(r["exit"] == 0 for r in agent)
        fig.text(x, .213, f"{status}/6 завершений Hermes с кодом 0", fontsize=10, color=MUTED)
    save(fig, "hermes-code.png")


def mtp():
    fig = frame("Что дал MTP у Qwen4",
                "Секунды до конца потока · 512 выходных токенов ↓",
                "Один запрос · iGPU · по три прогона на режим · все ответы дошли до лимита")
    ax = axis(fig, [.242, .16, .66, .53])
    before, after = read("qwen4_stream_mtp_off"), read("qwen4_stream_mtp_on")
    for i, mode in enumerate(("off", "on")):
        original, speculative = (median(r["wall_s"] for r in rows if r["mode"] == mode)
                                 for rows in (before, after))
        y = 2.45 - 2.1*i
        for offset, n, color in ((.3, original, "#7787A9"), (-.3, speculative, COLORS["qwen4"])):
            ax.barh(y+offset, n, height=.45, color=color)
            ax.text(n+.19, y+offset, label(n), va="center", color=INK, fontsize=12, weight="bold")
    ax.set_yticks([2.45,.35], ["Без рассуждений", "С рассуждениями"])
    ax.set_xlim(0, 14)
    ax.xaxis.set_major_locator(MultipleLocator(2))
    fig.text(.243, .713, "●  Без MTP", color="#AAB8D5", fontsize=11)
    fig.text(.43, .713, "●  С MTP", color=COLORS["qwen4"], fontsize=11)
    save(fig, "qwen4-mtp.png")


if __name__ == "__main__":
    (ROOT / "charts").mkdir(exist_ok=True)
    plt.rcParams.update({"font.family": "DejaVu Sans"})
    long_input()
    repair()
    mtp()
