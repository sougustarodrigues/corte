"""Acha vícios de fala e repetições na transcrição, no seu PC (0 tokens).

Cada item vem com uma sugestão (remover ou manter) e o motivo. Nada é cortado
sem a decisão do usuário.
"""
import re

HESIT = {'é', 'éé', 'éee', 'ééé', 'eh', 'ehh', 'hum', 'hm', 'hmm', 'ham', 'hã', 'ãh', 'ahn', 'ã', 'aa', 'ah', 'uhm', 'uh'}
MULETA = {'né', 'tipo', 'assim', 'então', 'enfim', 'cara', 'mano', 'sabe', 'entendeu'}
PROMPT_VERBATIM = 'Transcrição literal, com hesitações: é... hum... tipo, né, então, assim.'

def norm(w):
    return re.sub(r'[^\wà-ú]', '', (w or '').lower())

def _gap(W, i, side):
    if side < 0:
        return W[i]['s'] - W[i - 1]['e'] if i > 0 and W[i - 1].get('src') == W[i].get('src') else 1.0
    return W[i + 1]['s'] - W[i]['e'] if i + 1 < len(W) and W[i + 1].get('src') == W[i].get('src') else 1.0

def _punct_after(w):
    return bool(re.search(r'[,.;!?…]$', w.get('w', '')))

def find(words):
    """Devolve uma lista de itens: {id, t, idx:[...], kind, label, why, suggest, before, after}."""
    W = words; out = []; used = set()
    live = [i for i, w in enumerate(W) if not w.get('merged')]

    def ctx(a, b):
        pre = [W[k]['w'] for k in live if a - 6 <= k < a]
        pos = [W[k]['w'] for k in live if b < k <= b + 6]
        return ' '.join(pre), ' '.join(pos)

    def add(idx, kind, label, why, suggest):
        if any(i in used for i in idx): return
        used.update(idx)
        before, after = ctx(idx[0], idx[-1])
        out.append({'id': f'{kind}-{idx[0]}', 't': W[idx[0]]['s'], 'dur': round(W[idx[-1]]['e'] - W[idx[0]]['s'], 2), 'src': W[idx[0]].get('src', 0), 'idx': idx,
                    'kind': kind, 'label': label, 'text': ' '.join(W[i]['w'] for i in idx),
                    'why': why, 'suggest': suggest, 'before': before, 'after': after})

    # 1) recomeços: "no fim eu perdi um tempo, no fim eu perdi um grande tempo"
    toks = [(i, norm(W[i]['w'])) for i in live]
    for a in range(len(toks)):
        for n in (4, 3, 2):
            if a + n > len(toks): continue
            gram = [t for _, t in toks[a:a + n]]
            if not all(gram) or sum(len(g) for g in gram) < 6: continue
            for b in range(a + n, min(a + n + 5, len(toks) - n + 1)):
                ib = toks[b][0]; prev = toks[b - 1][0]
                quebra = b == a + n or _punct_after(W[prev]) or W[ib]['s'] - W[prev]['e'] > 0.25
                if quebra and [t for _, t in toks[b:b + n]] == gram:
                    idx = [i for i, _ in toks[a:b]]
                    add(idx, 'repeticao', 'Frase repetida',
                        'Fica só a segunda vez, que costuma sair mais completa.', 'remover')
                    break
            else:
                continue
            break

    # 2) palavra dobrada: "eu eu", "que que"
    for k in range(len(toks) - 1):
        (i, a), (j, b) = toks[k], toks[k + 1]
        if a and a == b and W[j]['s'] - W[i]['e'] < 0.6 and a not in ('mais', 'muito', 'bem', 'pra'):
            add([i], 'repeticao', 'Palavra dobrada', 'Gaguejo curto; o corte quase não aparece.', 'remover')

    # 3) hesitações e muletas
    for i in live:
        t = norm(W[i]['w'])
        if t in ('é', 'e'):
            # "é" também é verbo ("meu nome é Ricardo"): só conta se for arrastado e cercado de pausa
            dur = W[i]['e'] - W[i]['s']
            if W[i]['w'].endswith(('...', '…')) or (dur >= 0.3 and max(_gap(W, i, -1), _gap(W, i, 1)) > 0.25):
                add([i], 'hesitacao', 'Hesitação', 'Som de pensar alto, arrastado e entre pausas.', 'remover')
        elif t in HESIT:
            add([i], 'hesitacao', 'Hesitação', 'Som de pensar alto, sem conteúdo.', 'remover')
        elif t in MULETA:
            pausa = max(_gap(W, i, -1), _gap(W, i, 1)) > 0.18 or _punct_after(W[i])
            if t == 'né':
                add([i], 'muleta', 'Muleta', 'Pede confirmação sem acrescentar nada.' if pausa else
                    'Está colado na frase; cortar pode soar seco. Ouça antes.', 'remover' if pausa else 'manter')
            elif t == 'tipo':
                add([i], 'muleta', 'Muleta', 'Solto entre pausas, só enche.' if pausa else
                    'No meio de frase boa; cortar deixa a fala truncada.', 'remover' if pausa else 'manter')
            elif t in ('então', 'assim', 'enfim'):
                # só sugere quando abre frase com pausa ("Então... ") — no meio costuma ter sentido
                abre = i == 0 or _punct_after(W[i - 1]) or _gap(W, i, -1) > 0.35
                if abre and _gap(W, i, 1) > 0.18:
                    add([i], 'muleta', 'Muleta', 'Abre a frase com uma pausa; a frase começa melhor sem.', 'remover')
            else:
                if pausa:
                    add([i], 'muleta', 'Muleta', 'Solto entre pausas.', 'manter')
    out.sort(key=lambda x: (x['src'], x['t']))
    return out

def summary(items, decisions, words):
    """Quanto o vídeo encurta com as decisões atuais (segundos aproximados)."""
    secs = 0.0
    for it in items:
        if decisions.get(it['id'], it['suggest']) == 'remover':
            a, b = it['idx'][0], it['idx'][-1]
            secs += max(0.0, words[b]['e'] - words[a]['s'])
    return round(secs, 2)
