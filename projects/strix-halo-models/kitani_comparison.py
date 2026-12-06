"""Rebuild the Kitani follow-up report from published run summaries."""

import json
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parent
MODELS = ("qwen", "qwen4", "kitani")
NAMES = ("Qwen3.8", "Qwen4", "Kitani Qwen4")
ENGINES = ("Halogen", "llama.cpp", "Gufo")
DISK = (139.94, 38.25, 45.70)
QUANTS = ("HGN 4-бит", "UD-Q4_K_XL", "Q4_K_M + Q8_0")
CASES = (
    ("clean", "csv", "Сумма и среднее по CSV"),
    ("clean", "empty", "Диагностика пустого результата"),
    ("clean", "code", "Сумма квадратов через Python"),
    ("extra", "document", "Извлечение полей документа"),
    ("extra", "repair", "Исправление функции и тесты"),
    ("extra", "absence", "Ответ при отсутствии данных"),
)


def read(name):
    return json.loads((ROOT / "data" / f"{name}.json").read_text(encoding="utf-8"))


def fmt(value, decimals=1):
    return f"{value:,.{decimals}f}".replace(",", " ").replace(".", ",")


def strict_answer(row):
    answer = (row.get("answer") or "").strip()
    if row["case"] == "arithmetic":
        return answer == "751"
    if row["case"] == "reasoning":
        return answer == "3"
    try:
        return json.loads(answer) == {"result": 17}
    except ValueError:
        return False


def metrics_for(data, repair):
    metrics = {}
    for mode, api_mode in (("none", "off"), ("medium", "on")):
        long = [r for r in data["long"] if r["mode"] == api_mode and r["units"] == 2048]
        stream = [r for r in data["stream"] if r["mode"] == api_mode]
        agents = {suite: [r for r in data[f"agents_{suite}"] if r["mode"] == mode] for suite in ("clean", "extra")}
        times = {
            name: median(r["wall_s"] for r in agents[suite] if r["case"] == key)
            for suite, key, name in CASES
        }
        metrics[mode] = {
            "times": times,
            "completed": [sum(r.get("exit") == 0 for r in rows) for rows in agents.values()],
            "repair": sum(r["exit"] == 0 and r.get("original_tests_executed", True) for r in repair[mode]),
            "long_tokens": long[0]["usage"]["prompt_tokens"],
            "long_wall": median(r["wall_s"] for r in long),
            "prefill": median(r["timings"]["prompt_per_second"] for r in long),
            "output": median((r["usage"]["completion_tokens"] - 1) / (r["wall_s"] - r["first_any_s"]) for r in stream),
            "first_visible": median([r["first_visible_s"] for r in stream if r["first_visible_s"] is not None] or [float("nan")]),
            "stream_tokens": median(r["usage"]["completion_tokens"] for r in stream),
            "stream_wall": median(r["wall_s"] for r in stream),
            "visible_count": sum(r["first_visible_s"] is not None for r in stream),
            "strict_api": sum(strict_answer(r) for r in data["modes"] if r["mode"] == api_mode),
        }
    return metrics


def compare():
    kitani = read("kitani_comparison")
    previous_repair = read("extra_repair_independent")
    stats = {}
    for model in MODELS:
        if model == "kitani":
            data = kitani
            repair = data["repair_independent"]
        else:
            stream_name = "qwen4_stream_mtp_on" if model == "qwen4" else f"{model}_stream"
            data = {
                **{suite: read(f"{model}_{suite}") for suite in ("long", "agents_clean", "agents_extra", "modes")},
                "stream": read(stream_name),
            }
            repair = {mode: previous_repair[f"{model}_{mode}"] for mode in ("none", "medium")}
        stats[model] = metrics_for(data, repair)
    return stats


def speculation_markdown(on, off, row):
    results = (on, off)
    modes = ("none", "medium")
    archived = read("kitani_comparison")
    current = read("kitani_no_mtp")

    def values(metric):
        return [" / ".join(metric(result[mode]) for mode in modes) for result in results]

    def wins(first, second):
        return sum(first[mode]["times"][case] < second[mode]["times"][case]
                   for mode in modes for _, _, case in CASES)

    gains = [100 * (on[mode]["output"] / off[mode]["output"] - 1) for mode in modes]
    gateway_posts = current["run_metadata"]["gateway_posts_during_benchmark"]
    lines = [
        "## Kitani с MTP и без MTP",
        "",
        f"Один и тот же Gufo 0.40.0, GGUF, проектор и три серверных слота. Для второй серии контейнер запущен с `--speculative off`. Запросы последовательные, профиль Hermes отдельный, задания и настройки рассуждений повторены. Шлюз принял {gateway_posts} запросов генерации через основной прокси за серию без MTP. Для базы MTP использована предыдущая серия на той же машине.",
        "",
        f"В Hermes MTP быстрее в {wins(on, off)} из 12 сочетаний задачи и режима. Обычная генерация без MTP быстрее в {wins(off, on)} из 12. Время включает работу инструментов и возможные повторные вызовы модели.",
        "",
        f"Выдача в коротком потоке с MTP быстрее на {fmt(gains[0], 0)}% без рассуждений и на {fmt(gains[1], 0)}% с ними. Медианное число выходных токенов совпало в каждом режиме. На длинном входе с коротким ответом запуск без MTP завершался примерно на полсекунды раньше.",
        "",
        "Значения в ячейках идут в порядке **без рассуждений / с рассуждениями**.",
        "",
        row("Задание Hermes · медиана, с", ["MTP включён", "MTP выключен"]),
        "|---|---:|---:|",
    ]
    for _, _, title in CASES:
        lines.append(row(title, values(lambda r: fmt(r["times"][title], 2))))
    lines.extend(["", row("Прямой API", ["MTP включён", "MTP выключен"]), "|---|---:|---:|"])
    for title, metric, digits in (
        ("Полный ответ на длинном входе, с", "long_wall", 2),
        ("Обработка длинного входа, ток/с", "prefill", 1),
        ("Скорость выдачи в коротком потоке, ток/с", "output", 1),
        ("Полное время короткого потока, с", "stream_wall", 2),
        ("Выходные токены короткого потока", "stream_tokens", 0),
    ):
        lines.append(row(title, values(lambda r: fmt(r[metric], digits))))
    lines.extend(["", row("Качество и результаты запусков", ["MTP включён", "MTP выключен"]), "|---|---:|---:|"])
    lines.append(row("Hermes · код завершения 0", values(lambda r: f"{sum(r['completed'])}/18")))
    lines.append(row("Исправление функции · независимые unit-тесты", values(lambda r: f"{r['repair']}/3")))
    lines.append(row("Короткие задания API · верное значение и строгий формат", values(lambda r: f"{r['strict_api']}/9")))
    for case, title in (
        ("csv", "CSV · правильные сумма и среднее в JSON"),
        ("code", "Python · ответ ровно 2870"),
        ("document", "Документ · JSON с пятью ожидаемыми полями"),
    ):
        lines.append(row(title, [
            " / ".join(f"{dataset['agent_checks'][model][case][mode]}/3" for mode in modes)
            for dataset, model in ((archived, "kitani"), (current, "kitani_no_mtp"))
        ]))
    lines.extend([
        "",
        "Скорость выдачи оценивается по короткому потоку от первого фрагмента до конца. Без MTP один запуск Hermes вернул ненулевой код из-за ошибки записи временного файла в задаче на сумму квадратов. Финальный ответ содержал правильное число. По независимым тестам правок, проверенным полям и строгому формату результаты серий совпали.",
        "",
        "[Замеры без MTP по прогонам](data/kitani_no_mtp.json)",
        "",
    ])
    return lines


def markdown(stats):
    kitani = read("kitani_comparison")
    checks = kitani["agent_checks"]
    warnings = kitani["agent_write_warnings"]
    def row(title, values):
        return "| " + " | ".join([title, *values]) + " |"

    def both(value):
        return [" / ".join(value(stats[m][mode]) for mode in ("none", "medium")) for m in MODELS]

    wins = {
        model: sum(
            stats[model][mode]["times"][case] == min(stats[k][mode]["times"][case] for k in MODELS)
            for mode in ("none", "medium") for _, _, case in CASES
        )
        for model in MODELS
    }
    longest = {k: stats[k]["none"]["long_wall"] for k in MODELS}
    repair = {k: sum(stats[k][m]["repair"] for m in ("none", "medium")) for k in MODELS}
    lines = [
        "# Kitani Qwen4 на Gufo · 6 декабря 2026",
        "",
        "Повторил на том же FEVM FAEX1 (Ryzen AI Max+ 395, Radeon 8060S, 128 ГБ) шесть заданий Hermes и прямые API-замеры. Сопоставил новые прогоны с сохранёнными результатами от 3–4 декабря.",
        "",
        f"Kitani была быстрее обеих конфигураций в {wins['kitani']} из 12 сочетаний задачи и режима Hermes. Независимые тесты исправленной функции прошли в {repair['kitani']}/6 прогонов Kitani, {repair['qwen']}/6 у Qwen3.8 и {repair['qwen4']}/6 у предыдущей Qwen4.",
        "",
        f"На длинном входе без рассуждений полный ответ Kitani занял {fmt(longest['kitani'])} с, у Qwen3.8 — {fmt(longest['qwen'])} с, у предыдущей Qwen4 — {fmt(longest['qwen4'])} с. Qwen3.8 лучше выдержала строгий формат коротких ответов API в обоих режимах.",
        "",
        "[![Сводная карточка для Telegram](telegram-highlights.png)](https://t.me/pleasurequant)",
        "",
        "## Через Hermes",
        "",
        "В каждой ячейке сначала результат без рассуждений, затем с ними. Время в секундах, медианы трёх повторов на задание и режим. Для Kitani использованы исходные задания, файлы и лимиты (6 шагов, 120 с), отдельный профиль и идентификатор модели Gufo. Окно Hermes для сравнения оставлено 65 536. Адаптер выключал рассуждения или запрашивал `medium`, который Gufo для Qwen4 отображает на `high`. У предыдущих движков режим «с рассуждениями» включался их собственным параметром.",
        "",
        row("Задание", ["Qwen3.8 · Halogen", "Qwen4 · llama.cpp", "Kitani Qwen4 · Gufo"]),
        "|---|---:|---:|---:|",
    ]
    for _, _, title in CASES:
        lines.append(row(title, both(lambda r: fmt(r["times"][title], 2))))
    lines.extend(["", row("Проверка", list(NAMES)), "|---|---:|---:|---:|"])
    for i, title in enumerate(("Базовые задания · код завершения 0", "Дополнительные задания · код завершения 0")):
        lines.append(row(title, both(lambda r: f"{r['completed'][i]}/9")))
    lines.append(row("Правка функции · независимые исходные тесты", both(lambda r: f"{r['repair']}/3")))
    for case, title in (
        ("csv", "CSV · правильные сумма и среднее в JSON"),
        ("code", "Python · ответ ровно 2870"),
        ("document", "Документ · JSON с пятью ожидаемыми полями"),
    ):
        lines.append(row(title, [f"{checks[m][case]['none']}/3 / {checks[m][case]['medium']}/3" for m in MODELS]))
    lines.append(row("Предупреждения Hermes о записи файлов", [f"{warnings[m]['none']} / {warnings[m]['medium']}" for m in MODELS]))
    lines.extend([
        "",
        "Правку оценивал повторный запуск трёх исходных unit-тестов на полученном `calc.py`. В других задачах проверял сохранённый ответ модели. Все шесть ответов Kitani на сумму квадратов содержали ровно 2870, хотя Hermes в пяти запусках сообщил об ошибках записи временных файлов. Время учитывает все повторы.",
        "",
        "В сохранённых сообщениях Kitani рассуждения присутствовали в 17 из 18 агентских запусков с включённым режимом и в 0 из 18 с выключенным. Все запросы соответствовали назначенному режиму.",
        "",
        "## Прямой API",
        "",
        "Один запрос одновременно, температура 0, лимит 512 выходных токенов. Длинный вход — тот же исходный текст, число токенов зависит от токенизатора. Для короткого потока скорость выдачи оценена по времени от первого фрагмента до конца потока. Значения приведены как медианы, без рассуждений / с рассуждениями.",
        "",
        row("Метрика", list(NAMES)),
        "|---|---:|---:|---:|",
        row("Токены длинного запроса", [fmt(stats[m]["none"]["long_tokens"], 0) for m in MODELS]),
        row("До полного ответа на длинном входе, с", both(lambda r: fmt(r["long_wall"], 2))),
        row("Обработка длинного входа, ток/с", both(lambda r: fmt(r["prefill"]))),
        row("Выдача в коротком потоке, ток/с", both(lambda r: fmt(r["output"]))),
        row("До первого видимого текста в коротком потоке, с", both(lambda r: f"{fmt(r['first_visible'], 3)} ({r['visible_count']}/3)" if r["visible_count"] < 3 else fmt(r["first_visible"], 3))),
        row("Три коротких задания API · верное значение и строгий формат", both(lambda r: f"{r['strict_api']}/9")),
        row("Текстовые файлы, ГБ", [fmt(size, 2) for size in DISK]),
        row("Основной квант", list(QUANTS)),
        "",
        "Kitani запущена на Gufo 0.40.0 с MTP и тремя серверными слотами по 262 144 токена. Веса взяты из официального Kitani Q4_K_M и перепакованы для Gufo. В Q8_0 переведены 366 двумерных тензоров Q4_K, 64 двумерных Q6_K и один Q5_0. Размер готовых текстовых весов 45 704 744 128 байт. BF16-проектор в этот размер не входит. [Исходные веса Kitani](https://huggingface.co/kitaniai/Qwen4-35B-A3B-Uncensored-GGUF) · [Gufo 0.40.0](https://github.com/gufo-org/gufo/releases/tag/v0.40.0)",
        "",
        "Модели сравнивались в составе своих движков, квантов и настроек MTP. Прошлые замеры взяты из архивной серии. Новая серия прошла отдельными последовательными запросами на работающем сервере Hermes. Нагрузка других клиентов не фиксировалась.",
        "",
        "[Замеры по прогонам](data/kitani_comparison.json) · [Отчёт по исходной серии](README.md)",
        "",
    ])
    off = read("kitani_no_mtp")
    lines.extend(speculation_markdown(stats["kitani"], metrics_for(off, off["repair_independent"]), row))
    return "\n".join(lines)


if __name__ == "__main__":
    (ROOT / "KITANI.md").write_text(markdown(compare()), encoding="utf-8")
