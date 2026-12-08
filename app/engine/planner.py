"""Monta o plano de edicao: automatico (cortes) + o que o Claude decidir."""
import json, copy, uuid
from .render import timeline, src_to_out

ZOOMS = [1.0, 1.14, 1.0, 1.22, 1.07, 1.16]
GRADES = ['cinema', 'quente', 'frio', 'pb', 'natural', 'none']
SFX = ['whoosh', 'boom', 'hit', 'pop', 'riser', 'ding']

def uid():
    return uuid.uuid4().hex[:8]

def live_words(plan):
    return [(i, w) for i, w in enumerate(plan['words']) if not w.get('cut') and not w.get('merged')]

def rebuild_segments(plan, gap=0.30, punch=None, zoom_on=True):
    """Recria os trechos a partir das palavras que ficaram (tira pausas e trechos cortados)."""
    punch = set(punch if punch is not None else plan.get('punch', []))
    srcdur = {k: s.get('dur', 1e9) for k, s in enumerate(plan['sources'])}
    lw = live_words(plan); zp = plan.get('zoom_pattern') or ZOOMS
    runs, cur = [], []
    for j, (i, w) in enumerate(lw):
        if cur:
            pi, pw = cur[-1]
            # palavras cortadas entre as duas tambem quebram o trecho
            removed_between = any(plan['words'][x].get('cut') for x in range(pi + 1, i))
            if w['src'] != pw['src'] or w['s'] - pw['e'] > gap or i in punch or removed_between:
                runs.append(cur); cur = []
        cur.append((i, w))
    if cur: runs.append(cur)
    segs = []
    for k, r in enumerate(runs):
        w0, w1 = r[0][1], r[-1][1]
        s = max(0.0, w0['s'] - 0.08); e = w1['e'] + 0.15
        if k + 1 < len(runs) and runs[k + 1][0][1]['src'] == w1['src']:
            nxt = runs[k + 1][0][1]['s']; g = nxt - w1['e']
            nxt_i = runs[k + 1][0][0]
            cut_between = any(plan['words'][x].get('cut') for x in range(r[-1][0] + 1, nxt_i))
            if g <= gap and not cut_between:
                e = w1['e'] + g / 2
            e = min(e, nxt - 0.03)
        if segs and segs[-1]['src'] == w0['src']:
            s = max(s, segs[-1]['out'])
        e = min(e, srcdur.get(w0['src'], 1e9))
        if e - s < 0.1: continue
        segs.append({'src': w0['src'], 'in': round(s, 3), 'out': round(e, 3),
                     'zoom': zp[len(segs) % len(zp)] if zoom_on else 1.0})
    if segs:
        last = segs[-1]; last['out'] = round(min(last['out'] + 0.4, srcdur.get(last['src'], 1e9)), 3)
    plan['segments'] = hook_first(plan, segs)
    return plan

def hook_first(plan, segs):
    """Se há um gancho escolhido, os trechos dele vão para o começo do vídeo."""
    h = plan.get('hook'); W = plan['words']
    if not h or not h.get('on') or not (0 <= h.get('from', -1) <= h.get('to', -1) < len(W)): return segs
    src = W[h['from']].get('src', 0); a = W[h['from']]['s'] - 0.08; b = W[h['to']]['e'] + 0.2
    head, rest = [], []
    for sg in segs:
        if sg.get('src', 0) != src or sg['out'] <= a or sg['in'] >= b:
            rest.append(sg); continue
        if sg['in'] < a: rest.append({**sg, 'out': round(a, 3)})
        head.append({**sg, 'in': round(max(sg['in'], a), 3), 'out': round(min(sg['out'], b), 3)})
        if sg['out'] > b: rest.append({**sg, 'in': round(b, 3)})
    if not head or segs[:len(head)] == head: return segs
    return [x for x in head + rest if x['out'] - x['in'] >= 0.1]

def base_plan(sources, words, identity=None, settings=None):
    identity = identity or {}
    plan = {
        'version': 1, 'fps': 30, 'width': 1080, 'height': 1920,
        'sources': sources, 'words': words, 'segments': [], 'punch': [],
        'titles': [], 'broll': [], 'sfx': [],
        'captions': {'on': True, 'words': 3, 'y': 1290, 'size': 66, 'upper': False},
        'style': {'accent': identity.get('accent', '#F2B33D'), 'cream': identity.get('cream', '#FFF0D6'),
                  'display_font': identity.get('display_font', 'anton'), 'serif_font': identity.get('serif_font', 'serif'),
                  'bold_font': identity.get('bold_font', 'mont800'), 'semi_font': 'mont600', 'shade': True},
        'color': {'grade': identity.get('grade', 'cinema'), 'lut': identity.get('lut'), 'lut_mix': 0.7, 'grain': True},
        'audio': {'music': identity.get('music', 'synth'), 'music_vol': 0.55, 'sfx_vol': 0.8, 'voice_vol': 1.0, 'lufs': -14},
    }
    return rebuild_segments(plan)

# ------------------------------------------------------------------ prompts
def transcript_lines(plan, per_line=14):
    out = []; line = []
    for i, w in enumerate(plan['words']):
        if w.get('merged'): continue
        line.append(f"[{i}]{w['w']}")
        if len(line) >= per_line or w['w'][-1:] in '.?!':
            t = plan['words'][int(line[0].split(']')[0][1:])]['s']
            out.append(f'{t:6.2f}s  ' + ' '.join(line)); line = []
    if line:
        t = plan['words'][int(line[0].split(']')[0][1:])]['s']
        out.append(f'{t:6.2f}s  ' + ' '.join(line))
    return '\n'.join(out)

SCHEMA = '''{
  "corrections": [{"from": 36, "to": 36, "text": "Listinha."}],
  "cut_words": [{"from": 120, "to": 128, "why": "frase repetida / erro"}],
  "punch": [8, 37],
  "titles": [
    {"kind": "hero", "kicker": "daqui a", "text": "24 DIAS", "color": "accent", "from": 0, "to": 7},
    {"kind": "text", "text": "e se existisse uma *listinha*?", "font": "serif", "from": 135, "to": 142},
    {"kind": "list", "items": [{"text": "EDITAL » *PDF*", "word": 79}, {"text": "TAREFAS » *CELULAR*", "word": 87}], "to": 94},
    {"kind": "pills", "items": [{"text": "24H", "word": 158}, {"text": "7 DIAS", "word": 160}], "caption": "revisões automáticas", "to": 164},
    {"kind": "cta", "text": "COMENTA \\"LISTA\\"", "sub": "e entra na lista de espera", "from": 253}
  ],
  "badge": "DIA 12 · LISTINHA",
  "badge_from": 22,
  "broll": [{"file": "nome_do_arquivo.mp4", "from": 40, "to": 46}],
  "sfx": [{"kind": "whoosh", "word": 37}],
  "grade": "cinema",
  "lut": null,
  "music": "synth",
  "captions_upper": false
}'''

RULES = '''Regras:
- "from"/"to"/"word" são os números entre colchetes da transcrição. O título aparece do início da palavra "from" até o fim da palavra "to".
- Títulos ficam no topo (acima da cabeça). Não coloque dois títulos ao mesmo tempo. Use 6 a 12 títulos num vídeo de 1 minuto, só nas frases de impacto: gancho, números, viradas, nome do produto, chamada final.
- kind "pilha" (só quando o modelo pedir): {"kind": "pilha", "lines": ["conector", "*PALAVRA-CHAVE*"], "from": 10, "to": 14}; 2 a 4 linhas curtas, a linha entre *asteriscos* sai grande.
- kind: "hero" (frase curta pequena em itálico + palavra grande em caixa alta), "text" (uma linha; font "serif" itálico elegante, "bold" ou "display"), "list" (itens que entram um a um no momento da palavra), "pills" (2 a 4 selos curtos), "cta" (chamada final em selo), "badge" (não use aqui, use o campo "badge").
- Em textos, *asteriscos* marcam a palavra na cor de destaque. "color": "accent" ou "white" (no hero).
- Títulos curtos: hero até 2 palavras grandes; list/pills até 3 palavras por item.
- "corrections": corrija palavras que a transcrição errou (nomes próprios, termos). Pode juntar várias palavras numa só.
- "cut_words": trechos para tirar (tropeços, frases repetidas, "é...", começo falso). Não corte conteúdo bom.
- "punch": palavras onde entra um corte com zoom para dar ritmo (6 a 12 no vídeo, nas ênfases).
- "sfx": efeitos em palavras: whoosh (entrada de título), boom (revelação grande, 1 ou 2 no vídeo), hit (frase forte), pop (itens e selos), riser, ding.
- "grade": um de cinema, quente, frio, pb, natural. "lut": um arquivo da lista ou null. "music": um arquivo da lista, "synth" ou null.
- "broll": só arquivos da lista de B-roll, em trechos onde a imagem ilustra a fala (2 a 5 segundos cada).
Responda SOMENTE com o JSON, sem texto antes ou depois.'''

def first_prompt(plan, brief, mode, identity, library):
    ident = ''
    if identity:
        ident = f"Identidade visual: {identity.get('name','')}. Notas de estilo aprendidas: {identity.get('notes','(nenhuma ainda)')}\n"
    ref = ''
    if mode == 'referencia' and brief.get('reference'):
        ref = f"Referência de estilo que a pessoa quer seguir: {brief['reference']}\n"
    lib = (f"B-roll disponível (arquivo: descrição): {json.dumps(library.get('broll', []), ensure_ascii=False)}\n"
           f"LUTs disponíveis: {json.dumps(library.get('luts', []), ensure_ascii=False)}\n"
           f"Músicas disponíveis: {json.dumps(library.get('music', []), ensure_ascii=False)}\n")
    return f'''Você é o editor de vídeo do app Corte. Edite um vídeo vertical (9:16) para Instagram/TikTok a partir da transcrição abaixo.

Pedido da pessoa: {brief.get('text') or '(sem pedido específico)'}
{ref}{ident}{lib}
Transcrição com o número de cada palavra e o tempo de início de cada linha:
{transcript_lines(plan)}

Devolva um JSON neste formato (exemplo):
{SCHEMA}

{RULES}'''

def compact_plan(plan):
    starts, total = timeline(plan)
    return {
        'duracao_final': round(total, 2),
        'titles': [{k: v for k, v in x.items() if k != 'id'} for x in plan['titles']],
        'broll': [{k: v for k, v in x.items() if k != 'id'} for x in plan['broll']],
        'sfx': [{k: v for k, v in x.items() if k != 'id'} for x in plan['sfx']],
        'captions': plan['captions'], 'color': plan['color'], 'audio': plan['audio'],
    }

def edit_prompt(plan, request, library, rules=()):
    starts, total = timeline(plan)
    lines = []; cur = []; t0 = None
    for i, w in live_words(plan):
        t = src_to_out(plan, w['src'], w['s'], starts)
        if t is None: continue
        if t0 is None: t0 = t
        cur.append(w['w'])
        if len(cur) >= 10 or w['w'][-1:] in '.?!':
            lines.append(f"{t0:.1f}s {' '.join(cur)}"); cur = []; t0 = None
    if cur: lines.append(f"{t0:.1f}s {' '.join(cur)}")
    return f'''Você é o editor do app Corte. Este é o plano atual de um vídeo já montado (tempos em segundos no vídeo final).
Fala (tempo de início de cada trecho no vídeo final):
{chr(10).join(lines)}

Plano atual:
{json.dumps(compact_plan(plan), ensure_ascii=False)}

B-roll disponível: {json.dumps(library.get('broll', []), ensure_ascii=False)}
LUTs: {json.dumps(library.get('luts', []), ensure_ascii=False)} · Músicas: {json.dumps(library.get('music', []), ensure_ascii=False)}
Efeitos sintetizados: {SFX} · Cores: {GRADES}
Áudio: "audio.denoise" remove ruído da voz (chiado, ventilador, ar-condicionado): "off", "leve", "medio" ou "forte". Volumes: music_vol, sfx_vol, voice_vol.
Cor: "color.lut" (arquivo da lista ou null) e "color.lut_mix" (0 a 1, força da LUT).

{('Regras de gosto: ' + '; '.join(rules)) if rules else ''}
Pedido de ajuste: {request}

Devolva SOMENTE um JSON com as chaves que mudarem (titles, broll, sfx, captions, color, audio), cada uma com a lista/objeto COMPLETO novo, no mesmo formato do plano atual (campos "t" e "d" em segundos do vídeo final). Não mude o que não foi pedido.
Inclua sempre "msg": uma frase curta em português dizendo o que você mudou. Se o pedido não puder ser feito com essas chaves (ex.: cortar uma fala, trocar o vídeo), não invente: não mude nada e explique em "msg" o que a pessoa pode fazer no editor.
Se o pedido mostrar um gosto que vale para todos os vídeos, inclua "rule_suggestion": "regra curta"; senão não inclua.'''

# ------------------------------------------------------------------ aplicar respostas
def apply_first(plan, r, library=None):
    plan = copy.deepcopy(plan); W = plan['words']; n = len(W)
    ok = lambda i: isinstance(i, int) and 0 <= i < n
    for c in r.get('corrections', []):
        a, b = c.get('from'), c.get('to', c.get('from'))
        if ok(a) and ok(b) and b >= a and c.get('text'):
            W[a]['w'] = c['text']; W[a]['e'] = W[b]['e']
            for x in range(a + 1, b + 1): W[x]['merged'] = True
    for c in r.get('cut_words', []):
        a, b = c.get('from'), c.get('to', c.get('from'))
        if ok(a) and ok(b) and b >= a:
            for x in range(a, b + 1): W[x]['cut'] = True
    plan['punch'] = [p for p in r.get('punch', []) if ok(p)]
    rebuild_segments(plan)
    starts, total = timeline(plan)

    def ws(i):
        for x in range(i, n):
            w = W[x]
            if not w.get('cut') and not w.get('merged'):
                t = src_to_out(plan, w['src'], w['s'], starts)
                if t is not None: return t
        return total
    def we(i):
        for x in range(i, -1, -1):
            w = W[x]
            if not w.get('cut') and not w.get('merged'):
                t = src_to_out(plan, w['src'], max(w['s'], w['e'] - 0.01), starts)
                if t is not None: return t
        return 0.0

    titles = []; sfx = []
    for t in r.get('titles', []):
        kind = t.get('kind', 'text')
        if kind == 'list' or kind == 'pills':
            items = [dict(text=it.get('text', ''), at=round(ws(it['word']), 3)) for it in t.get('items', []) if ok(it.get('word'))]
            if not items: continue
            t0 = items[0]['at'] - 0.15
            t1 = we(t['to']) + 0.4 if ok(t.get('to')) else items[-1]['at'] + 2.0
            tt = dict(kind=kind, items=items, t=round(t0, 3), d=round(t1 - t0, 3))
            if t.get('caption'): tt['caption'] = t['caption']
            for it in items: sfx.append(dict(id=uid(), t=round(it['at'] - 0.05, 3), kind='pop'))
        else:
            a = t.get('from'); b = t.get('to')
            if not ok(a): continue
            t0 = ws(a) - 0.05
            t1 = (we(b) + 0.4) if ok(b) else (total if kind == 'cta' else t0 + 2.5)
            tt = {k: v for k, v in t.items() if k not in ('from', 'to')}
            tt.update(t=round(max(0, t0), 3), d=round(max(0.6, t1 - t0), 3))
            if kind == 'hero': sfx.append(dict(id=uid(), t=round(max(0, t0 - 0.2), 3), kind='whoosh'))
        tt['id'] = uid(); titles.append(tt)
    titles.sort(key=lambda x: x['t'])
    # sem sobreposicao: cada titulo termina quando o proximo comeca
    for a, b in zip(titles, titles[1:]):
        if a['t'] + a['d'] > b['t']:
            a['d'] = round(max(0.4, b['t'] - a['t'] - 0.02), 3)
    if r.get('badge'):
        b0 = ws(r['badge_from']) if ok(r.get('badge_from')) else 3.0
        titles.append(dict(id=uid(), kind='badge', text=r['badge'], t=round(b0, 3), d=round(total - b0, 3), y=110))
    for s in r.get('sfx', []):
        if ok(s.get('word')):
            sfx.append(dict(id=uid(), t=round(max(0, ws(s['word']) - (0.25 if s.get('kind') == 'whoosh' else 0.05)), 3),
                            kind=s.get('kind', 'pop') if s.get('kind') in SFX else 'pop'))
    if titles and titles[0]['t'] < 0.3:
        sfx.append(dict(id=uid(), t=0.0, kind='boom'))
    # tira efeitos repetidos muito proximos
    sfx.sort(key=lambda x: x['t']); clean = []
    for s in sfx:
        if clean and abs(clean[-1]['t'] - s['t']) < 0.12 and clean[-1]['kind'] == s['kind']: continue
        clean.append(s)
    plan['titles'] = titles; plan['sfx'] = clean
    br = []
    names = {b['file'] for b in (library or {}).get('broll', [])} if library else None
    for b in r.get('broll', []):
        if ok(b.get('from')) and (names is None or b.get('file') in names):
            t0 = ws(b['from']); t1 = we(b['to']) if ok(b.get('to')) else t0 + 3
            br.append(dict(id=uid(), file=b['file'], t=round(t0, 3), d=round(max(1.0, t1 - t0), 3)))
    plan['broll'] = br
    if r.get('grade') in GRADES: plan['color']['grade'] = r['grade']
    if 'lut' in r: plan['color']['lut'] = r['lut']
    if 'music' in r: plan['audio']['music'] = r['music']
    if 'captions_upper' in r: plan['captions']['upper'] = bool(r['captions_upper'])
    return plan

def apply_edit(plan, r):
    plan = copy.deepcopy(plan)
    for k in ('titles', 'broll', 'sfx'):
        if isinstance(r.get(k), list):
            items = []
            for it in r[k]:
                if isinstance(it, dict) and 't' in it:
                    it.setdefault('id', uid()); items.append(it)
            plan[k] = items
    for k in ('captions', 'color', 'audio'):
        if isinstance(r.get(k), dict):
            plan[k].update(r[k])
    return plan

# ------------------------------------------------------------------ edicao pela transcricao
def timeline_total(plan):
    return round(timeline(plan)[1], 2) if plan.get('segments') else 0.0

def out_to_src(plan, t, starts=None):
    if starts is None: starts, _ = timeline(plan)
    from .render import seg_len
    fps = plan.get('fps', 30)
    for k, s in enumerate(plan['segments']):
        L = seg_len(s, fps)
        if starts[k] - 1e-3 <= t < starts[k] + L or k == len(plan['segments']) - 1:
            return s.get('src', 0), s['in'] + max(0.0, min(t - starts[k], L))
    return None

def edit_words(plan, cut=(), uncut=(), texts=None):
    """Corta/restaura palavras e corrige texto; titulos, B-roll e efeitos continuam presos a fala."""
    plan = copy.deepcopy(plan)
    starts, total = timeline(plan)
    anchors = []
    for k in ('titles', 'broll', 'sfx'):
        for it in plan.get(k, []):
            a = out_to_src(plan, it['t'], starts)
            b = out_to_src(plan, it['t'] + it.get('d', 0), starts) if 'd' in it else None
            items = [(x, out_to_src(plan, x['at'], starts)) for x in it.get('items', [])]
            anchors.append((it, a, b, items, it.get('d') is not None and it['t'] + it['d'] >= total - 0.05))
    W = plan['words']
    for i in cut:
        if 0 <= i < len(W): W[i]['cut'] = True
    for i in uncut:
        if 0 <= i < len(W): W[i].pop('cut', None)
    for i, txt in (texts or {}).items():
        i = int(i)
        if 0 <= i < len(W) and txt.strip(): W[i]['w'] = txt.strip()
    old_zoom = {(s.get('src', 0), round(s['in'], 2)): s.get('zoom', 1.0) for s in plan['segments']}
    rebuild_segments(plan)
    for s in plan['segments']:
        z = old_zoom.get((s.get('src', 0), round(s['in'], 2)))
        if z is not None: s['zoom'] = z
    starts2, total2 = timeline(plan)
    def remap(p, fallback):
        if p is None: return fallback
        v = src_to_out(plan, p[0], p[1], starts2)
        if v is None:  # o ponto foi cortado: pega o proximo trecho
            nxt = [starts2[k] for k, s in enumerate(plan['segments']) if s.get('src', 0) == p[0] and s['in'] >= p[1]]
            v = nxt[0] if nxt else fallback
        return v
    keep = {'titles': [], 'broll': [], 'sfx': []}
    for it, a, b, items, to_end in anchors:
        t0 = remap(a, it['t'])
        if 'd' in it:
            t1 = total2 if to_end else remap(b, t0 + it['d'])
            it['d'] = round(max(0.4, t1 - t0), 3)
        it['t'] = round(min(t0, max(0, total2 - 0.3)), 3)
        for x, p in items: x['at'] = round(remap(p, x['at']), 3)
    ts = sorted([t for t in plan.get('titles', []) if t.get('kind') != 'badge'], key=lambda x: x['t'])
    for a, b in zip(ts, ts[1:]):  # dois títulos nunca ao mesmo tempo
        if a['t'] + a.get('d', 0) > b['t']: a['d'] = round(max(0.4, b['t'] - a['t'] - 0.02), 3)
    return plan


# ------------------------------------------------------------------ 3 versões numa chamada
VERSIONS_SCHEMA = '''{
  "shared": {"corrections": [{"from": 36, "to": 36, "text": "Listinha."}], "badge": "DIA 12 · LISTINHA", "badge_from": 22,
             "grade": "natural", "lut": null, "music": null, "captions_upper": false},
  "hook": {"from": 8, "to": 12, "why": "o número zero cria curiosidade"},
  "post": {"caption": "texto do post com quebra de linha e chamada", "hashtags": ["concursos", "estudos"], "title": "título do YouTube"},
  "rule_suggestion": null,
  "versions": [
    {"name": "Direta", "note": "uma frase sobre a versão", "cut_words": [{"from": 120, "to": 128}], "punch": [8, 37],
     "titles": [{"kind": "hero", "kicker": "daqui a", "text": "24 DIAS", "color": "accent", "from": 0, "to": 7}],
     "sfx": [{"kind": "whoosh", "word": 37}], "broll": []},
    {"name": "História", "...": "..."},
    {"name": "Curta", "...": "..."}
  ]
}'''

def versions_prompt(plan, brief, identity, library, rules=(), template=None, has_sheet=False):
    lib = ''
    if library.get('broll'): lib += f"B-roll (arquivo: descrição): {json.dumps(library['broll'], ensure_ascii=False)}\n"
    if library.get('luts'): lib += f"LUTs: {json.dumps(library['luts'], ensure_ascii=False)}\n"
    if len(library.get('music', [])) > 1: lib += f"Músicas: {json.dumps(library['music'], ensure_ascii=False)}\n"
    t = {k: v for k, v in (template or {}).items() if k not in ('medidas', 'nome', 'origem', 'estilo')}  # só o que muda a edição
    tpl = f"Modelo de estilo a seguir: {json.dumps(t, ensure_ascii=False, separators=(',', ':'))}\n" if t else ''
    rl = ('Regras de gosto da pessoa (siga sempre): ' + '; '.join(rules) + '\n') if rules else ''
    sheet = 'A imagem mostra quadros do vídeo em ordem; use para saber onde está o rosto e o que aparece.\n' if has_sheet else ''
    return f'''Edite um vídeo vertical 9:16 a partir da transcrição. Faça 3 versões numa resposta:
"Direta" (corta pausas e excessos, ritmo rápido), "História" (segue a fala, mais respiro), "Curta" (até ~30s, só o essencial).
Pedido da pessoa: {brief.get('text') or '(nenhum)'}
{rl}{tpl}{sheet}{lib}Transcrição ([número]palavra):
{transcript_lines(plan)}

Formato (exemplo):
{VERSIONS_SCHEMA}

{RULES}
- "shared" vale para as 3. "hook": a frase da fala que mais prende para abrir o vídeo, só se for melhor que o começo atual; senão null.
- "post": legenda de post (até 400 caracteres), 3 a 6 hashtags sem #, e título para YouTube (até 70 caracteres).
- "rule_suggestion": só se perceber um gosto claro da pessoa que ainda não está nas regras; senão null.
- Seja econômico: sem campos vazios, sem explicações.'''

def apply_versions(plan, r, library=None):
    """Devolve a lista de versões, cada uma com seu plano pronto."""
    shared = r.get('shared') or {}
    out = []
    for v in (r.get('versions') or [])[:3]:
        rr = {**shared, **{k: v[k] for k in ('cut_words', 'punch', 'titles', 'sfx', 'broll') if k in v}}
        pv = apply_first(plan, rr, library)
        starts, total = timeline(pv)
        out.append({'name': v.get('name', f'Versão {len(out) + 1}'), 'note': v.get('note', ''), 'plan': pv,
                    'duration': round(total, 2), 'cuts': len(pv['segments'])})
    if not out:  # resposta no formato antigo (uma versão só)
        pv = apply_first(plan, r, library); starts, total = timeline(pv)
        out.append({'name': 'Edição', 'note': '', 'plan': pv, 'duration': round(total, 2), 'cuts': len(pv['segments'])})
    return out


# ------------------------------------------------------------------ modelos de estilo
def style_spec(plan, title_example=None):
    """Resume o estilo de um plano num modelo curto (vai no pedido ao Claude, por isso enxuto)."""
    fps = plan.get('fps', 30); segs = plan.get('segments', [])
    lens = [max(1, round((s['out'] - s['in']) * fps)) / fps for s in segs] or [4.0]
    starts, total = timeline(plan) if segs else ([], 0)
    T = [t for t in plan.get('titles', []) if t.get('kind') != 'badge']
    kinds = {}
    for t in T: kinds[t.get('kind', 'text')] = kinds.get(t.get('kind', 'text'), 0) + 1
    cap = plan.get('captions', {})
    spec = {
        'ritmo': {'corte_medio_s': round(sum(lens) / len(lens), 1), 'zoom_nos_cortes': any((s.get('zoom') or 1) > 1.01 for s in segs)},
        'titulos': {'tipos': kinds, 'um_a_cada_s': round(total / max(1, len(T)), 1) if T else None,
                    'cor': (title_example or {}).get('color') or 'accent', 'altura_y': (title_example or {}).get('y', 170)},
        'legendas': {'ligadas': cap.get('on', True), 'modo': cap.get('mode', 'normal'), 'palavras': cap.get('words', 3),
                     'caixa_alta': cap.get('upper', False), 'esconder_com_titulo': cap.get('hide_with_titles', False)},
        'cor': plan.get('color', {}).get('grade'), 'musica': plan.get('audio', {}).get('music'),
        'efeitos_por_min': round(60 * len(plan.get('sfx', [])) / max(1, total), 1),
        'estilo': {k: plan.get('style', {}).get(k) for k in ('accent', 'cream', 'display_font', 'serif_font', 'bold_font')},
    }
    if title_example: spec['titulo_exemplo'] = {k: v for k, v in title_example.items() if k not in ('id', 't', 'd', 'items')}
    return spec

def spec_summary(spec):
    if not spec: return ''
    if spec.get('resumo'): return spec['resumo']
    r = spec.get('ritmo', {}); t = spec.get('titulos', {}); l = spec.get('legendas', {})
    parts = []
    if r.get('corte_medio_s'): parts.append(f"corte a cada {r['corte_medio_s']}s")
    if t.get('tipos'): parts.append('títulos ' + ', '.join(t['tipos']))
    if l: parts.append('legenda ' + ('mini' if l.get('modo') == 'mini' else 'destaque') if l.get('ligadas', True) else 'sem legenda')
    if spec.get('cor'): parts.append('cor ' + str(spec['cor']))
    return ' · '.join(parts)


def captions_srt(plan):
    """Legenda .srt do vídeo final (frases curtas, no tempo do vídeo editado)."""
    starts, total = timeline(plan)
    words = []
    for w in plan['words']:
        if w.get('cut') or w.get('merged'): continue
        a = src_to_out(plan, w.get('src', 0), w['s'], starts)
        if a is None: continue
        b = src_to_out(plan, w.get('src', 0), max(w['s'], w['e'] - 0.01), starts)
        words.append((a, b if b is not None else a + 0.3, w['w']))
    words.sort()
    lines, cur = [], []
    for w in words:
        cur.append(w)
        if len(cur) >= 7 or w[2][-1:] in '.?!' or (len(cur) >= 4 and w[2][-1:] == ','):
            lines.append(cur); cur = []
    if cur: lines.append(cur)
    ts = lambda t: '%02d:%02d:%02d,%03d' % (int(t // 3600), int(t % 3600 // 60), int(t % 60), int(round((t % 1) * 1000)) % 1000)
    out = []
    for k, l in enumerate(lines, 1):
        out.append(f"{k}\n{ts(l[0][0])} --> {ts(l[-1][1] + 0.1)}\n{' '.join(x[2] for x in l)}\n")
    return '\n'.join(out)
