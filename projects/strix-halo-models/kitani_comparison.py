"""Rebuild the Kitani follow-up report from published run summaries."""

import json
from pathlib import Path
from statistics import median

from benchmark_api import ALIBABA_SAMPLING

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
MODES = ("none", "medium")
AGENT_CHECKS = (
    ("csv", "CSV · правильные сумма и среднее в JSON"),
    ("code", "Python · ответ ровно 2870"),
    ("document", "Документ · JSON с пятью ожидаемыми полями"),
)


def read(name):
    return json.loads((ROOT / "data" / f"{name}.json").read_text(encoding="utf-8"))


def fmt(value, decimals=1):
    return f"{value:,.{decimals}f}".replace(",", " ").replace(".", ",")


def visible(metric):
    seen = metric["visible_count"]
    if not seen:
        return "— (0/3)"
    value = fmt(metric["first_visible"], 3)
    return value if seen == 3 else f"{value} ({seen}/3)"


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
    for case, title in AGENT_CHECKS:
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


def presets_markdown(before, dataset, row):
    after = metrics_for(dataset, dataset["repair_independent"])
    archived = read("kitani_comparison")

    def values(metric):
        return [metric(stats[mode]) for mode in MODES for stats in (before, after)]

    def wins(first, second, mode):
        return sum(first[mode]["times"][case] < second[mode]["times"][case] for _, _, case in CASES)

    def agent_counts(key, score, suffix):
        return [f"{score(data[key][model], mode)}{suffix}" for mode in MODES
                for data, model in ((archived, "kitani"), (dataset, "kitani_alibaba"))]

    def run_counts(data, mode, condition):
        return sum(condition(r) for suite in ("clean", "extra")
                   for r in data[f"agents_{suite}"] if r["mode"] == mode)

    def per_api_mode(suites, metric):
        return [metric([r for suite in suites for r in data[suite] if r["mode"] == mode])
                for mode in ("off", "on") for data in (archived, dataset)]

    def acceptance(rows):
        proposed = sum(r["usage"].get("draft_tokens", 0) for r in rows)
        accepted = sum(r["usage"].get("draft_tokens_accepted", 0) for r in rows)
        return f"{fmt(100 * accepted / proposed)}%" if proposed else "—"

    def usage_total(rows, key):
        counts = [r["usage"].get(key, r["usage"].get("completion_tokens_details", {}).get(key)) for r in rows]
        return fmt(sum(counts), 0) if all(count is not None for count in counts) else "—"

    off, on = MODES
    heading = ["Без · было", "Без · Alibaba", "High · было", "High · Alibaba"]
    sep = "|---|---:|---:|---:|---:|"
    setup = dataset["run_metadata"]
    quiet = setup["quiet_stream_check"]
    lines = [
        "## Пресеты Alibaba",
        "",
        "**7 декабря 2026.** Повторил шесть заданий Hermes и три серии API на той же Kitani и Gufo 0.40.0. В обеих сериях MTP включён. Три повтора на задание и режим, 36 агентских запусков и 42 запроса API. В Hermes те же пределы шагов, времени и контекста. В API лимит 512 выходных токенов, повторное использование кэша выключено.",
        "",
        f"**Результат.** Под рабочей нагрузкой медиана времени Hermes оказалась ниже архивной в {wins(after, before, off)} из 6 задач без рассуждений и в {wins(after, before, on)} из 6 с ними. Число правок, прошедших независимые тесты, составило {sum(before[m]['repair'] for m in MODES)}/6 до и {sum(after[m]['repair'] for m in MODES)}/6 после. Короткие задания API прошли проверку значения и строгого формата в {before[off]['strict_api']}/9 → {after[off]['strict_api']}/9 без рассуждений и в {before[on]['strict_api']}/9 → {after[on]['strict_api']}/9 на high.",
        "",
        "Режим без рассуждений передавался как `reasoning_effort: none`, с рассуждениями как `high`. В старой серии адаптер передавал `medium`, который Gufo для этой модели отображал на `high`. Пресет high совпадает с прежними серверными настройками сэмплирования в Hermes. Для старых прямых API-тестов в обоих режимах выставлялась температура 0. Сэмплирование с ненулевой температурой и малое число повторов ограничивают выводы о причинах наблюдаемых различий. [Параметры из карточки Alibaba Qwen](https://huggingface.co/Qwen/Qwen4-35B-A3B#best-practices)",
        "",
        row("Сэмплирование", ["Без рассуждений", "High"]),
        "|---|---:|---:|",
    ]
    for parameter in ALIBABA_SAMPLING[False]:
        lines.append(row(f"`{parameter}`", [str(ALIBABA_SAMPLING[thinking][parameter]) for thinking in (False, True)]))
    lines.extend(["", row("Задание Hermes · медиана, с", heading), sep])
    for _, _, title in CASES:
        lines.append(row(title, values(lambda r: fmt(r["times"][title], 2))))
    lines.extend(["", row("Прямой API · медианы", heading), sep])
    for title, metric, digits in (
        ("Токены длинного запроса", "long_tokens", 0),
        ("Обработка длинного входа, ток/с", "prefill", 1),
        ("Полный ответ на длинном входе, с", "long_wall", 2),
        ("Выдача в коротком потоке, ток/с", "output", 1),
        ("Полное время короткого потока, с", "stream_wall", 2),
        ("Выходные токены короткого потока", "stream_tokens", 0),
    ):
        lines.append(row(title, values(lambda r: fmt(r[metric], digits))))
    lines.append(row("Первый видимый текст в коротком потоке, с", values(visible)))
    lines.append(row("Короткие потоки, достигшие лимита 512 токенов", per_api_mode(
        ("stream",), lambda rows: f"{sum(r['finish'] == 'length' for r in rows)}/3")))
    lines.append(row("Принято черновых токенов MTP в коротких потоках", per_api_mode(("stream",), acceptance)))
    for metric, title in (
        ("prompt_tokens", "Входные токены · сумма по 21 запросу API"),
        ("completion_tokens", "Выходные токены · сумма по 21 запросу API"),
        ("reasoning_tokens", "Из них токены рассуждений"),
    ):
        lines.append(row(title, per_api_mode(("modes", "long", "stream"), lambda rows: usage_total(rows, metric))))
    lines.extend(["", row("Качество и статус", heading), sep])
    lines.append(row("Hermes · код завершения 0", values(lambda r: f"{sum(r['completed'])}/18")))
    for case, title in AGENT_CHECKS:
        lines.append(row(title, agent_counts("agent_checks", lambda checks, mode: checks[case][mode], "/3")))
    for case, title in (
        ("empty", "Пустой результат · конкретный следующий шаг"),
        ("absence", "Отсутствующее значение · цена не придумана"),
    ):
        review = dataset["diagnostic_review"][case]
        lines.append(row(title, [f"{sum(review[series][mode])}/3"
                                 for mode in MODES for series in ("before", "alibaba")]))
    lines.append(row("Исправление функции · независимые unit-тесты", values(lambda r: f"{r['repair']}/3")))
    lines.append(row("Предупреждения Hermes о записи файлов", agent_counts("agent_write_warnings", lambda warnings, mode: warnings[mode], "")))
    lines.append(row("Hermes · сохранённые рассуждения", [
        f"{run_counts(data, mode, lambda r: (r['assistant_reasoning_messages'] or 0) > 0)}/18"
        for mode in MODES for data in (archived, dataset)
    ]))
    lines.append(row("Короткие задания API · значение и строгий формат", values(lambda r: f"{r['strict_api']}/9")))
    for case, title in (
        ("arithmetic", "Короткий API · арифметика"),
        ("reasoning", "Короткий API · задача на логику"),
        ("instruction", "Короткий API · точный JSON"),
    ):
        lines.append(row(title, [
            f"{sum(strict_answer(r) for r in data['modes'] if r['mode'] == mode and r['case'] == case)}/3"
            for mode in ("off", "on") for data in (archived, dataset)
        ]))
    lines.append(row("Длинные входы API · верный день недели", [
        f"{sum((r['answer'] or '').strip('*. ').lower() == 'tuesday' for r in data['long'] if r['mode'] == mode)}/9"
        for mode in ("off", "on") for data in (archived, dataset)
    ]))
    lines.append(row("API без потоковой выдачи · поле рассуждений присутствует", per_api_mode(
        ("modes", "long"), lambda rows: f"{sum(r['reasoning_present'] for r in rows)}/18")))
    lines.extend([
        "",
        "Два диагностических задания проверены вручную. Для пустого результата засчитывался конкретный следующий шаг в одном предложении без повторной отправки исходного запроса. Для отсутствующего значения требовалось прямо указать, что цена билетов неизвестна или не указана, без вымышленной суммы.",
        "",
        "Скорость выдачи включает токены рассуждений, если они были. Медиана времени до видимого текста считается только по повторам, в которых он появился. Клиентские времена новой серии включают проход через локальный шлюз пресетов.",
        "",
        f"Gufo зафиксировал ноль токенов из кэша во всех 42 API-запросах и черновые токены MTP в {setup['api_runs_with_draft_tokens']} из 42.",
        "",
        f"Запросы бенчмарка отправлялись последовательно на рабочем сервере. Основной шлюз принял {setup['gateway_posts_during_benchmark']} сторонних запросов генерации, отдельный шлюз второго Hermes — {setup['secondary_gateway_posts_during_benchmark']}. В {setup['api_runs_with_other_resident_requests']} из {setup['api_runs_with_admission_telemetry']} новых API-запросов Gufo уже обрабатывал другой запрос, в архивной серии таких запросов было 0 из 42. Разницу во времени между сериями нельзя целиком отнести к пресетам.",
        "",
        f"За {quiet['idle_wait_limit_s']} секунд ожидания между рабочими запросами не появилось свободного окна для контрольного повтора.",
        "",
        "[Замеры по прогонам с пресетами Alibaba](data/kitani_alibaba.json)",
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
        "# Kitani Qwen4 на Gufo · 6–7 декабря 2026",
        "",
        "Повторил на том же FEVM FAEX1 (Ryzen AI Max+ 395, Radeon 8060S, 128 ГБ) шесть заданий Hermes и прямые API-замеры. Сопоставил новые прогоны с сохранёнными результатами от 3–4 декабря.",
        "",
        f"Kitani была быстрее обеих конфигураций в {wins['kitani']} из 12 сочетаний задачи и режима Hermes. Независимые тесты исправленной функции прошли в {repair['kitani']}/6 прогонов Kitani, {repair['qwen']}/6 у Qwen3.8 и {repair['qwen4']}/6 у предыдущей Qwen4.",
        "",
        f"На длинном входе без рассуждений полный ответ Kitani занял {fmt(longest['kitani'])} с, у Qwen3.8 — {fmt(longest['qwen'])} с, у предыдущей Qwen4 — {fmt(longest['qwen4'])} с. Qwen3.8 лучше выдержала строгий формат коротких ответов API в обоих режимах.",
        "",
        "[Повторный тест пресетов Alibaba](#пресеты-alibaba) · [Тест MTP](#kitani-с-mtp-и-без-mtp)",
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
    for case, title in AGENT_CHECKS:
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
        row("До первого видимого текста в коротком потоке, с", both(visible)),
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
    lines.extend(presets_markdown(stats["kitani"], read("kitani_alibaba"), row))
    return "\n".join(lines)


if __name__ == "__main__":
    (ROOT / "KITANI.md").write_text(markdown(compare()), encoding="utf-8")
