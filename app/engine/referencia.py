"""Modelo a partir de um vídeo de referência.

No PC (0 tokens): mede os cortes, o ritmo, o volume, a fala e tira uma folha de quadros.
Depois, uma chamada curta ao Claude olha a folha e descreve o estilo como modelo.
Só o estilo é guardado: nenhuma imagem nem áudio do vídeo de referência vai para os seus vídeos.
"""
import json, os, re, subprocess
from . import ff

def cuts(path, thresh=0.12):
    """Cortes secos de quem fala para a câmera mudam pouco a imagem: limiar baixo e no mínimo 0,4 s entre cortes."""
    p = subprocess.run([ff.ffmpeg(), '-hide_banner', '-i', path, '-vf', f"select='gt(scene,{thresh})',showinfo", '-an', '-f', 'null', '-'],
                       capture_output=True, text=True, encoding='utf-8', errors='ignore', creationflags=ff.NOWIN)
    out = []
    for m in re.findall(r'pts_time:([\d.]+)', p.stderr):
        t = round(float(m), 2)
        if not out or t - out[-1] >= 0.4: out.append(t)
    return out

def loudness(path):
    p = subprocess.run([ff.ffmpeg(), '-hide_banner', '-i', path, '-af', 'loudnorm=print_format=json', '-vn', '-f', 'null', '-'],
                       capture_output=True, text=True, encoding='utf-8', errors='ignore', creationflags=ff.NOWIN)
    m = re.search(r'"input_i"\s*:\s*"(-?[\d.]+)"', p.stderr)
    return float(m[1]) if m else None

def measure(path, words=None):
    info = ff.probe(path); c = cuts(path); dur = info['dur'] or 1
    bounds = [0.0] + c + [dur]; lens = [b - a for a, b in zip(bounds, bounds[1:]) if b - a > 0.2]
    wps = round(len(words) / dur, 2) if words else None
    return {'duracao_s': round(dur, 1), 'resolucao': f"{info['w']}x{info['h']}", 'cortes': len(c),
            'corte_medio_s': round(sum(lens) / len(lens), 1) if lens else None, 'momentos_de_corte': c[:40],
            'lufs': loudness(path), 'palavras_por_s': wps}

SPEC_EXAMPLE = {
    "nome": "Nome curto", "resumo": "uma linha que descreve o estilo",
    "ritmo": {"corte_medio_s": 4.3, "tirar_pausas": True, "zoom_nos_cortes": [1.0, 1.18, 1.0, 1.28]},
    "titulos": {"tipo": "pilha | hero | text | pills | nenhum", "descricao": "...", "fonte": "...", "caixa": "alta | normal",
                "cor": "#F4D4AC", "posicao": "...", "frequencia": "um a cada ~6 s"},
    "legendas": {"tipo": "mini | destaque | nenhuma", "tamanho": 40, "posicao_y": 1180, "mostrar_durante_titulos": False},
    "cor": {"grade": "natural | cinema | quente | frio | pb", "notas": "..."},
    "som": {"musica": "nenhuma | baixa | presente", "efeitos": "...", "lufs": -14},
}

def prompt(stats, words_sample):
    return ('A imagem mostra quadros de um vídeo de referência (em ordem). Descreva o ESTILO de edição como um modelo para '
            'reaplicar em outros vídeos (não copie textos nem imagens). Medidas feitas no PC: '
            + json.dumps(stats, ensure_ascii=False) +
            '\nComeço da fala: ' + words_sample[:400] +
            '\nResponda só com um JSON neste formato:\n' + json.dumps(SPEC_EXAMPLE, ensure_ascii=False))

def local_spec(stats, name):
    """Sem o Claude: só o que dá para medir."""
    return {'nome': name, 'resumo': f"corte a cada ~{stats.get('corte_medio_s')}s", 'origem': 'medido no PC',
            'ritmo': {'corte_medio_s': stats.get('corte_medio_s'), 'tirar_pausas': True},
            'som': {'lufs': -14}, 'medidas': stats}
