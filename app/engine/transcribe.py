"""Transcricao palavra por palavra com faster-whisper (roda no seu computador)."""
import os, wave
import numpy as np
from . import ff

_MODELS = {}

def load_model(name):
    if name in _MODELS:
        return _MODELS[name]
    from faster_whisper import WhisperModel
    path = os.environ.get('CORTE_WHISPER_MODEL') or name
    model = None
    try:
        import ctranslate2
        if ctranslate2.get_cuda_device_count() > 0:  # placa NVIDIA: bem mais rapido
            model = WhisperModel(path, device='cuda', compute_type='float16')
    except Exception:
        model = None
    if model is None:
        model = WhisperModel(path, device='cpu', compute_type='int8')
    _MODELS[name] = model
    return model

def audio_array(path, tmp_wav):
    ff.run(['-i', path, '-vn', '-ac', '1', '-ar', '16000', tmp_wav])
    with wave.open(tmp_wav) as w:
        a = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768
    return a

def transcribe(path, src_index, tmp_dir, model_name='small', language='pt', progress=None):
    say = progress or (lambda p, m: None)
    say(0.02, 'Carregando o modelo de transcrição')
    model = load_model(model_name)
    a = audio_array(path, os.path.join(tmp_dir, f'audio_{src_index}.wav'))
    dur = len(a) / 16000 or 1
    segs, info = model.transcribe(a, language=language, word_timestamps=True, vad_filter=False,
                                  initial_prompt='Transcrição literal, com hesitações: é... hum... tipo, né, então, assim.')
    words = []
    for s in segs:
        for w in (s.words or []):
            txt = w.word.strip()
            if txt:
                words.append({'s': round(w.start, 3), 'e': round(w.end, 3), 'w': txt, 'src': src_index})
        say(min(0.98, s.end / dur), f'Transcrevendo ({int(s.end)}s de {int(dur)}s)')
    return words
