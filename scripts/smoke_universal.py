#!/usr/bin/env python3
"""Smoke test live provider universal NeXa Dev (owner-only).

Membaca env NEXA_<PROVIDER>_API_KEY + NEXA_<PROVIDER>_MODELS (atau NEXA_QWEN_MODELS),
kirim 1 prompt sangat kecil, cetak OK / SKIP / GAGAL tanpa mencetak kredensial.
"""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from gateway.universal import (ClaudeProvider, GeminiProvider, DeepSeekProvider,
                               GrokProvider, QwenProvider)

PROMPT = [{'role': 'user', 'content': 'Balas satu kata: ok'}]
SPECS = [
    ('NEXA_CLAUDE_API_KEY', 'NEXA_CLAUDE_MODELS', ClaudeProvider),
    ('NEXA_GEMINI_API_KEY', 'NEXA_GEMINI_MODELS', GeminiProvider),
    ('NEXA_DEEPSEEK_API_KEY', 'NEXA_DEEPSEEK_MODELS', DeepSeekProvider),
    ('NEXA_GROK_API_KEY', 'NEXA_GROK_MODELS', GrokProvider),
]


def main():
    results = []
    for key_name, models_name, cls in SPECS:
        key = os.environ.get(key_name)
        raw = os.environ.get(models_name, '')
        if not key or not raw:
            print('SKIP', cls.__name__, '(env belum di-set)')
            results.append((cls.__name__, 'skip'))
            continue
        models = [m.strip() for m in raw.split(',') if m.strip()]
        try:
            adapter = cls(key, models)
            active = adapter.active_models()
            model = next((m for m in models if m in active), None)
            if not model:
                print('SKIP', cls.__name__, '(model tidak ada di katalog aktif)')
                results.append((cls.__name__, 'skip'))
                continue
            text = adapter.generate(model, PROMPT)
            print('OK', cls.__name__, model, 'len=' + str(len(text)))
            results.append((cls.__name__, 'ok'))
        except Exception as exc:
            print('GAGAL', cls.__name__, type(exc).__name__)
            results.append((cls.__name__, 'fail'))

    qwen_models = os.environ.get('NEXA_QWEN_MODELS', '')
    if not qwen_models:
        print('SKIP QwenProvider (NEXA_QWEN_MODELS belum di-set)')
    else:
        models = [m.strip() for m in qwen_models.split(',') if m.strip()]
        try:
            adapter = QwenProvider('local-qwen', models)
            active = adapter.active_models()
            model = next((m for m in models if m in active), None)
            if not model:
                print('SKIP QwenProvider (model tidak ada di katalog server lokal)')
            else:
                text = adapter.generate(model, PROMPT)
                print('OK QwenProvider', model, 'len=' + str(len(text)))
        except Exception as exc:
            print('GAGAL QwenProvider', type(exc).__name__)

    fails = [n for n, s in results if s == 'fail']
    return 1 if fails else 0


if __name__ == '__main__':
    raise SystemExit(main())
