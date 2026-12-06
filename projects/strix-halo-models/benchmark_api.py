"""Replay the three public API benchmark suites without restarting any service."""
import argparse
import json
import os
from pathlib import Path
import time
import urllib.request


SHORT = {
    "arithmetic": "Ответь только числом: (37 * 19) + 48.",
    "reasoning": "В коробке 3 красных и 5 синих шаров. Сколько шаров нужно достать вслепую, чтобы гарантировать два одного цвета? Ответь только числом.",
    "instruction": "Ответь строго JSON объектом с единственным полем result, равным 17.",
}
LONG = {
    units: "The transit schedule changed on Tuesday. The sample contains ordinary public information.\n" * units
    + "\nAnswer only: what weekday is mentioned?"
    for units in (128, 1024, 2048)
}
STREAM = "Напиши связное объяснение круговорота воды в природе на русском языке, не менее 200 слов."
ALIBABA_SAMPLING = {
    False: dict(temperature=0.7, top_p=0.80, presence_penalty=1.5, top_k=20, min_p=0.0, repeat_penalty=1.0),
    True: dict(temperature=1.0, top_p=0.95, presence_penalty=0.0, top_k=20, min_p=0.0, repeat_penalty=1.0),
}


def stream_result(response, started):
    first_any = first_visible = finish = usage = None
    contents = []
    for raw in response:
        if not raw.startswith(b"data:"):
            continue
        line = raw[5:].strip()
        if line == b"[DONE]":
            break
        event = json.loads(line)
        if event.get("usage"):
            usage = event["usage"]
        for choice in event.get("choices", []):
            delta = choice.get("delta") or {}
            content = delta.get("content")
            if first_any is None and (content or delta.get("reasoning_content")):
                first_any = time.monotonic() - started
            if content:
                if first_visible is None:
                    first_visible = time.monotonic() - started
                contents.append(content)
            if choice.get("finish_reason"):
                finish = choice["finish_reason"]
    return {"first_any_s": first_any, "first_visible_s": first_visible,
            "answer_chars": sum(map(len, contents)), "usage": usage, "finish": finish}


def request(args, prompt, thinking):
    body = {"model": args.model, "messages": [{"role": "user", "content": prompt}],
            "temperature": 0, "max_tokens": 512, "stream": args.suite == "stream"}
    if args.engine == "halogen":
        body.update(enable_thinking=thinking, prompt_cache_policy="no_store")
    else:
        body.update(chat_template_kwargs={"enable_thinking": thinking}, cache_prompt=False)
    if args.engine == "gufo":
        body["reasoning_effort"] = "high" if thinking else "none"
        if args.alibaba_presets:
            body.update(ALIBABA_SAMPLING[thinking])
    if body["stream"]:
        body["stream_options"] = {"include_usage": True}
    headers = {"Content-Type": "application/json"}
    if key := os.getenv("BENCHMARK_API_KEY"):
        headers["Authorization"] = f"Bearer {key}"
    req = urllib.request.Request(args.base_url.rstrip("/") + "/chat/completions",
                                 data=json.dumps(body).encode(), headers=headers)
    started = time.monotonic()
    with urllib.request.urlopen(req, timeout=240) as response:
        if body["stream"]:
            row = stream_result(response, started)
        else:
            result = json.load(response)
            choice = result["choices"][0]
            row = {"answer": choice["message"].get("content"),
                   "reasoning_present": bool(choice["message"].get("reasoning_content")),
                   "finish": choice.get("finish_reason"), "usage": result.get("usage"),
                   "timings": result.get("timings")}
    return row | {"wall_s": time.monotonic() - started}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--engine", choices=("halogen", "llamacpp", "gufo"), required=True)
    parser.add_argument("--alibaba-presets", action="store_true", help="use the Qwen4 sampling presets with Gufo")
    parser.add_argument("--suite", choices=("short", "long", "stream"), required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.alibaba_presets and args.engine != "gufo":
        parser.error("--alibaba-presets requires --engine gufo")
    suites = {"short": SHORT, "long": LONG, "stream": {"stream": STREAM}}
    rows = []
    for case, prompt in suites[args.suite].items():
        for thinking in (False, True):
            mode = "on" if thinking else "off"
            for repetition in range(1, 4):
                row = request(args, prompt, thinking)
                case_key = "units" if args.suite == "long" else "case"
                rows.append({case_key: case, "mode": mode, "run": repetition} | row)
                args.output.write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\n",
                                       encoding="utf-8")
                print(case, mode, repetition, round(row["wall_s"], 3), row["finish"], flush=True)


if __name__ == "__main__":
    main()
