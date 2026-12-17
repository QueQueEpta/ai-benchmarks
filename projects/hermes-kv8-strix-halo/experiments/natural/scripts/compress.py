import os, sys, time, json, copy
from pathlib import Path
from bench import model, idle, base
root = Path.cwd()
if (root / 'tools.jsonl').exists():
    raise SystemExit('Use an empty output directory')
profile = root / 'profile'
profile.mkdir(mode=0o700, exist_ok=False)
os.environ.update(HERMES_HOME=str(profile), HERMES_PRIORITY_COMPRESSION_PROFILE=str(profile), HERMES_COMPRESSION_TOOL_EVIDENCE_PROFILE=str(profile), HERMES_ANALYTICS='0', OPENAI_BASE_URL=base + '/v1', OPENAI_API_KEY='local-only')
cfg = dict(model=dict(default=model, provider='custom', base_url=os.environ['OPENAI_BASE_URL'], context_length=262144), compression=dict(enabled=True, threshold=0.6, target_ratio=0.2, protect_first_n=3, protect_last_n=20, min_tail_user_messages=1, proactive_prune_tokens=32000, abort_on_summary_failure=True, threshold_tokens=72000), auxiliary=dict(compression=dict(provider='main', reasoning_effort='none')))
(profile / 'config.yaml').write_text(json.dumps(cfg))
from hermes_cli import venv_sync
venv_sync.prepare_launch = lambda *a, **kw: None
from agent.context_compressor import ContextCompressor
from hermes_constants import get_hermes_home
assert get_hermes_home().resolve() == profile.resolve()

def compressor(cap):
    return ContextCompressor(model=model, threshold_percent=0.6, threshold_tokens_cap=cap, protect_first_n=3, protect_last_n=20, min_tail_user_messages=1, summary_target_ratio=0.2, abort_on_summary_failure=True, proactive_prune_tokens=32000, provider='custom', base_url=cfg['model']['base_url'], api_key='local-only', config_context_length=262144, api_mode='chat_completions', quiet_mode=True)

def shrink(h, level, tokens):
    c = compressor(level * 1000)
    assert c.should_compress(tokens), (tokens, c.threshold_tokens)
    idle()
    t = time.monotonic()
    out = c.compress(copy.deepcopy(h), current_tokens=tokens)
    tel = c._last_compression_telemetry or {}
    meta = {k: v for k, v in tel.items() if k in ['method', 'failure_class', 'summary_input_chars', 'summary_input_sampled_chars', 'summary_input_omitted_chars', 'aux_call_duration_ms']}
    meta.update(seconds=round(time.monotonic() - t, 2), trigger=c.threshold_tokens, rows_before=len(h), rows_after=len(out), changed=out != h, summary=bool(c._previous_summary))
    print('compression', meta, flush=True)
    return (out, meta)
if __name__ == '__main__':
    print([compressor(k * 1000).threshold_tokens for k in (72, 128, 160, 192, 224)])
    if len(sys.argv) > 1:
        from test_tools import test
        for seed in map(int, sys.argv[1:]):
            test(seed, [72, 96, 128, 160, 192], shrink)
