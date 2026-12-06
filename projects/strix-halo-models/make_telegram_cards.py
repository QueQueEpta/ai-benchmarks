"""Export the benchmark as a seven-card, 1080 × 1350 Telegram album."""
import json
from statistics import median

from make_charts import COLORS, NAMES, ROOT, label, plt, read
from matplotlib.patches import FancyBboxPatch

OUT = ROOT / "telegram"
BG = "#111A2B"
PANEL = "#1A2640"
RULE = "#33425E"
WHITE = "#F5F7FF"
MUTED = "#BFCBE0"
ACCENT = COLORS["qwen"]
ALBUM_SIZE = 7
PLACE_COLORS = ("#62E6A7", "#FFDA73", "#FF8490")


def words(fig, x, y, value, size, color=WHITE, weight="normal", align="left"):
    fig.text(x, y, value, fontsize=size, color=color, weight=weight, ha=align, va="top",
             linespacing=1.05)


def block(fig, x, y, width, height, color=PANEL):
    radius = min(width / 2, height / 2, .018)
    fig.add_artist(FancyBboxPatch((x, y), width, height, transform=fig.transFigure,
                                boxstyle=f"round,pad=0,rounding_size={radius}",
                                facecolor=color, edgecolor="none", zorder=0))


def card(number, title, subtitle, note):
    fig = plt.figure(figsize=(7.2, 9), facecolor=BG)
    words(fig, .075, .948, "@pleasurequant   /   AI BENCHMARKS", 12, ACCENT, "bold")
    if number is not None:
        words(fig, .925, .948, f"{number:02d} / {ALBUM_SIZE:02d}", 11, MUTED, align="right")
    words(fig, .075, .887, title, 30 if number is None else 35, weight="bold")
    words(fig, .075, .756, subtitle, 15, MUTED)
    block(fig, .075, .122, .85, .0025, RULE)
    words(fig, .075, .103, note, 12, MUTED)
    return fig


def save(fig, filename):
    fig.savefig(OUT / filename, dpi=150, facecolor=BG)
    plt.close(fig)


def cover():
    fig = card(1, "Три модели.\nОдин сервер.", "Какую связку оставить для длинных\nзадач и инструментов в Hermes?",
               "Сервер для ИИ-инференса FEVM FAEX1\nAMD Ryzen AI Max+ 395 · Radeon 8060S · 128 ГБ")
    for i, (key, engine) in enumerate(zip(NAMES, ("Halogen", "llama.cpp", "llama.cpp"))):
        y = .566 - i*.092
        block(fig, .075, y, .85, .073)
        words(fig, .105, y+.052, NAMES[key], 20, COLORS[key], "bold")
        words(fig, .902, y+.049, engine, 13, MUTED, align="right")
    words(fig, .075, .326, "15,8 с", 57, ACCENT, "bold")
    words(fig, .079, .228, "Qwen3.8 на входе около 30 тыс. токенов.\nЭто самая быстрая связка в этом тесте.", 15)
    save(fig, "01-cover.png")


def long_latency():
    fig = card(2, "Длинный вход", "Сколько прошло до полного ответа\nна одном и том же тексте?",
               "Около 30 тыс. входных токенов · по 3 прогона\niGPU · MTP включён · рассуждения выключены")
    for i, key in enumerate(NAMES):
        rows = [r for r in read(f"{key}_long") if r["units"] == 2048 and r["mode"] == "off"]
        seconds = median(r["wall_s"] for r in rows)
        tokens = rows[0]["usage"]["prompt_tokens"]
        y = .626 - i*.145
        words(fig, .075, y, NAMES[key], 20, COLORS[key], "bold")
        words(fig, .925, y+.006, label(seconds) + " с", 26, weight="bold", align="right")
        block(fig, .075, y-.077, .85, .023, PANEL)
        block(fig, .075, y-.077, .85*seconds/65, .023, COLORS[key])
        words(fig, .075, y-.092, f"{tokens:,}".replace(",", " ") + " входных токенов", 12, MUTED)
    save(fig, "02-long-input.png")


def repair():
    fig = card(3, "Код через Hermes", "Агент правил функцию, затем я повторно\nзапустил тесты на итоговом файле.",
               "По 3 прогона с рассуждениями и без.\nИсходные тесты во всех прогонах сохранились.")
    independent = read("extra_repair_independent")
    for i, key in enumerate(NAMES):
        rows = [r for r in read(f"{key}_agents_extra") if r["case"] == "repair"]
        passed = sum(r["exit"] == 0 for mode in ("none", "medium")
                     for r in independent[f"{key}_{mode}"])
        completed = sum(r["exit"] == 0 for r in rows)
        y = .537 - i*.128
        block(fig, .075, y, .85, .103)
        words(fig, .107, y+.074, NAMES[key], 19, COLORS[key], "bold")
        words(fig, .107, y+.035, f"Hermes завершился с кодом 0: {completed}/6", 12, MUTED)
        words(fig, .895, y+.087, f"{passed}/6", 32, weight="bold", align="right")
    words(fig, .075, .228, "Справа — сколько раз прошли тесты.\nКод завершения агента показан отдельно.", 14, MUTED)
    save(fig, "03-hermes-code.png")


def format_success(row):
    expected = {"arithmetic": "751", "reasoning": "3"}
    answer = row["answer"].strip()
    if row["case"] in expected:
        return answer == expected[row["case"]]
    try:
        return json.loads(answer) == {"result": 17}
    except ValueError:
        return False


def answer_format():
    fig = card(4, "Ответ по формату", "Засчитывал правильное число или JSON\nтолько в том формате, который просил.",
               "Арифметика, логика и JSON · 3 повтора.\nДевять ответов в ячейке, три разных задания.")
    words(fig, .591, .629, "Без рассужд.", 13, MUTED, align="right")
    words(fig, .895, .629, "С рассужд.", 13, MUTED, align="right")
    for i, key in enumerate(NAMES):
        rows = read(f"{key}_modes")
        y = .512 - i*.108
        block(fig, .075, y, .85, .087)
        words(fig, .105, y+.059, NAMES[key], 18, COLORS[key], "bold")
        for x, mode in ((.591, "off"), (.895, "on")):
            results = [r for r in rows if r["mode"] == mode]
            count = sum(format_success(r) for r in results)
            words(fig, x, y+.064, f"{count}/{len(results)}", 23,
                  WHITE if count == len(results) else "#FFCC80", "bold", "right")
    words(fig, .075, .216, "У Qwen4 часть верных значений шла\nс Markdown или лишним текстом.", 14, MUTED)
    save(fig, "04-answer-format.png")


def first_visible():
    fig = card(5, "Когда виден текст?", "От отправки запроса до первого\nвидимого фрагмента ответа, секунды.",
               "Короткий запрос на развёрнутый ответ.\nПо 3 повтора. Рассуждения могли идти в потоке раньше.")
    words(fig, .591, .629, "Без рассужд.", 13, MUTED, align="right")
    words(fig, .895, .629, "С рассужд.", 13, MUTED, align="right")
    for i, key in enumerate(NAMES):
        rows = read("qwen4_stream_mtp_on" if key == "qwen4" else f"{key}_stream")
        y = .512 - i*.108
        block(fig, .075, y, .85, .087)
        words(fig, .105, y+.059, NAMES[key], 18, COLORS[key], "bold")
        for x, mode in ((.591, "off"), (.895, "on")):
            seconds = median(r["first_visible_s"] for r in rows if r["mode"] == mode)
            words(fig, x, y+.064, f"{seconds:.2f} с".replace(".", ","), 21, WHITE, "bold", "right")
    words(fig, .075, .216, "Это задержка до начала ответа,\nполная генерация занимала дольше.", 14, MUTED)
    save(fig, "05-first-visible.png")


def mtp():
    fig = card(6, "MTP на Qwen4", "Один запрос. Одинаковый лимит.\nСравнил время до конца потока.",
               "512 выходных токенов · iGPU · по 3 прогона\nВ каждом режиме поток остановился по лимиту.")
    before, after = read("qwen4_stream_mtp_off"), read("qwen4_stream_mtp_on")
    for i, (mode, caption) in enumerate((("off", "Без рассуждений"), ("on", "С рассуждениями"))):
        seconds_before, seconds_after = (
            median(r["wall_s"] for r in rows if r["mode"] == mode) for rows in (before, after)
        )
        y = .471 - i*.157
        block(fig, .075, y, .85, .132)
        words(fig, .107, y+.106, caption, 14, MUTED)
        words(fig, .107, y+.074, f"{label(seconds_before)} → {label(seconds_after)} с", 27, weight="bold")
        change = (1-seconds_after/seconds_before)*100
        words(fig, .893, y+.067, f"−{change:.0f}%", 22, COLORS["qwen4"], "bold", "right")
    words(fig, .075, .229, "Меньше времени на 10–12%\nв этом конкретном тесте.", 16, MUTED)
    save(fig, "06-qwen4-mtp.png")


def model_summary():
    fig = card(
        7, "Вес, квант, скорость", "Три модели на AMD Strix Halo",
        "Текстовые файлы с MTP и n-gram, без vision.\n"
        "Вход ≈30 тыс. токенов, выход — короткий поток.\n"
        "Медианы 3 прогонов без рассуждений.",
    )
    columns = (.400, .615, .821)
    variants = ("Flash-Next", "35B-A3B", "37B-A4B")
    quants = ("4 бит · HGN\nсмеш. точность", "UD-Q4_K_XL\nGGUF", "Q4_K_M\nGGUF")
    disk_gb = (139.94, 38.25, 23.64)
    prefill, output = [], []
    for key, x, variant in zip(NAMES, columns, variants, strict=True):
        words(fig, x, .675, NAMES[key], 17, COLORS[key], "bold", "center")
        words(fig, x, .636, variant, 12, MUTED, align="center")
        prefill.append(median(
            r["timings"]["prompt_per_second"] for r in read(f"{key}_long")
            if r["units"] == 2048 and r["mode"] == "off"
        ))
        stream_name = "qwen4_stream_mtp_on" if key == "qwen4" else f"{key}_stream"
        output.append(median(
            (r["usage"]["completion_tokens"] - 1) / (r["wall_s"] - r["first_any_s"])
            for r in read(stream_name) if r["mode"] == "off"
        ))

    rows = (
        ("На диске ↓\nГБ", disk_gb, .507, 2, False),
        ("Квант\nвесов", quants, .410, None, False),
        ("Вход ↑\nток/с", prefill, .313, 1, True),
        ("Выход ↑\nток/с", output, .216, 1, True),
    )
    for caption, values, y, decimals, descending in rows:
        block(fig, .075, y, .85, .082)
        words(fig, .097, y+.061, caption, 13, MUTED, "bold")
        if decimals is None:
            for x, value in zip(columns, values, strict=True):
                words(fig, x, y+.063, value, 12, WHITE, "bold", "center")
            continue
        ordered = sorted(values, reverse=descending)
        for x, value in zip(columns, values, strict=True):
            number = f"{value:,.{decimals}f}".replace(",", " ").replace(".", ",")
            words(fig, x, y+.064, number, 23, PLACE_COLORS[ordered.index(value)], "bold", "center")

    for x, color, caption in zip((.083, .376, .669), PLACE_COLORS,
                                 ("1-е место", "2-е место", "3-е место"), strict=True):
        block(fig, x, .159, .021, .0165, color)
        words(fig, x+.032, .177, caption, 13, MUTED)
    save(fig, "07-model-summary.png")


def kitani_highlights():
    from kitani_comparison import DISK, ENGINES, MODELS, NAMES, QUANTS, compare, fmt, metrics_for

    stats = compare()
    data = read("kitani_alibaba")
    presets = (stats["kitani"], metrics_for(data, data["repair_independent"]))
    fig = plt.figure(figsize=(7.2, 10.2), facecolor=BG)
    words(fig, .065, .958, "@pleasurequant  /  AI BENCHMARKS", 12, ACCENT, "bold")
    words(fig, .065, .902, "Kitani Qwen4 в Hermes", 30, WHITE, "bold")
    words(fig, .065, .830, "Ryzen AI Max+ 395 · Radeon 8060S · 128 ГБ", 14, MUTED)

    words(fig, .065, .766, "Три модели · исходная серия с MTP", 17, WHITE, "bold")
    columns = (.385, .594, .809)
    for x, name, engine in zip(columns, NAMES, ENGINES, strict=True):
        words(fig, x, .720, name, 12, WHITE, "bold", "center")
        words(fig, x, .692, engine, 10, MUTED, align="center")

    rows = (
        ("Файлы, ГБ ↓", DISK, 2, False),
        ("Квант", QUANTS, None, False),
        ("Вход, ток/с ↑", tuple(stats[k]["none"]["prefill"] for k in MODELS), 0, True),
        ("Выход, ток/с ↑", tuple(stats[k]["none"]["output"] for k in MODELS), 1, True),
    )
    for i, (caption, values, decimals, descending) in enumerate(rows):
        y = .620 - .043*i
        block(fig, .065, y, .87, .036)
        words(fig, .081, y+.0275, caption, 10, MUTED, "bold")
        ranks = sorted(set(values), reverse=descending)
        for x, value in zip(columns, values, strict=True):
            number = value if decimals is None else fmt(value, decimals)
            color = WHITE if decimals is None else PLACE_COLORS[ranks.index(value)]
            words(fig, x, y+.028, number, 11 if decimals is None else 14, color, "bold", "center")

    words(fig, .065, .457, "Kitani · пресеты Alibaba", 19, WHITE, "bold")
    xs = (.418, .565, .715, .862)
    for x, heading in ((.49, "Без рассуждений"), (.79, "Рассуждения · high")):
        words(fig, x, .410, heading, 10.5, MUTED, "bold", "center")
    for x, heading in zip(xs, ("Было", "Alibaba")*2, strict=True):
        words(fig, x, .382, heading, 10, ACCENT if heading == "Alibaba" else MUTED, align="center")

    comparison_rows = (
        ("Вход, ток/с ↑", lambda r: r["prefill"], 0, True, ""),
        ("Выход, ток/с ↑", lambda r: r["output"], 1, True, ""),
        ("Короткий поток, с ↓", lambda r: r["stream_wall"], 2, False, ""),
        ("Правки прошли тесты", lambda r: r["repair"], 0, True, "/3"),
        ("Строгий формат API", lambda r: r["strict_api"], 0, True, "/9"),
    )
    for i, (caption, metric, decimals, descending, suffix) in enumerate(comparison_rows):
        y = .329 - .038*i
        block(fig, .065, y, .87, .032)
        words(fig, .081, y+.0255, caption, 9.6, MUTED, "bold")
        for j, mode in enumerate(("none", "medium")):
            values = [round(metric(stat[mode]), decimals) for stat in presets]
            best = (max if descending else min)(values)
            for x, value in zip(xs[2*j:2*j+2], values, strict=True):
                color = PLACE_COLORS[0] if value == best else PLACE_COLORS[1]
                words(fig, x, y+.026, fmt(value, decimals)+suffix, 12.5, color, "bold", "center")

    passed = sum(presets[1][mode]["repair"] for mode in ("none", "medium"))
    words(fig, .065, .145, f"С Alibaba независимые тесты прошли {passed} из 6 правок", 13, WHITE, "bold")
    words(fig, .065, .106, "Колонки Alibaba — при параллельной нагрузке. MTP включён.\n"
          "Медианы 3 повторов. Длинный вход ≈31 тыс. токенов.\n"
          "Скорости сверху без рассуждений. Файлы без vision.", 9.2, MUTED)
    save(fig, "../telegram-highlights.png")


if __name__ == "__main__":
    plt.rcParams.update({"font.family": "DejaVu Sans"})
    OUT.mkdir(exist_ok=True)
    cover()
    long_latency()
    repair()
    answer_format()
    first_visible()
    mtp()
    model_summary()
    kitani_highlights()
