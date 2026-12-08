"""Corte. — servidor local do editor. Abra http://127.0.0.1:8765 depois de iniciar."""
import os, sys, json, time, uuid, shutil, threading, traceback, re, webbrowser
from typing import List, Optional
from fastapi import FastAPI, UploadFile, File, Form, HTTPException, Body
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

APP = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, APP)
from engine import ff, planner, render, ai, transcribe, uso, vicios, referencia, drive

DATA = os.environ.get('CORTE_DATA') or os.path.join(os.path.dirname(APP), 'dados')
PROJ = os.path.join(DATA, 'projetos'); LIB = os.path.join(DATA, 'biblioteca')
KINDS = {'broll': ('.mp4', '.mov', '.m4v', '.webm', '.mkv'), 'luts': ('.cube',), 'music': ('.mp3', '.wav', '.m4a', '.aac', '.ogg', '.flac'),
         'sfx': ('.mp3', '.wav', '.m4a', '.ogg'), 'fonts': ('.ttf', '.otf')}
for d in [PROJ] + [os.path.join(LIB, k) for k in KINDS]:
    os.makedirs(d, exist_ok=True)

def jload(path, default):
    try:
        with open(path, encoding='utf-8') as f: return json.load(f)
    except Exception:
        return default

def jsave(path, obj):
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f: json.dump(obj, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)

SETTINGS = os.path.join(DATA, 'configuracoes.json'); IDENT = os.path.join(DATA, 'identidades.json'); LIBJ = os.path.join(LIB, 'descricoes.json')
DEFAULT_IDENT = [{'id': 'meu-canal', 'name': 'Meu canal', 'accent': '#F2B33D', 'cream': '#FFF0D6', 'display_font': 'anton',
                  'serif_font': 'serif', 'bold_font': 'mont800', 'grade': 'cinema', 'lut': None, 'music': 'synth', 'notes': ''}]
def settings(): return {**{'ai_mode': 'auto', 'api_key': '', 'model': 'claude-sonnet-5-5', 'whisper': 'small',
                           'drive_exports': True, 'drive_backup': True, 'drive_backup_full': False, 'drive_dir': '',
                           'cli_model': 'sonnet', 'denoise': 'medio', 'denoise_auto': True}, **uso.DEFAULTS, **jload(SETTINGS, {})}
USAGE = uso.Usage(os.path.join(DATA, 'uso.jsonl'))
WORK = os.path.join(DATA, 'claude'); os.makedirs(WORK, exist_ok=True)  # pasta vazia: sem CLAUDE.md de projeto
def identities(): return jload(IDENT, None) or DEFAULT_IDENT
def safe(name):
    name = os.path.basename(name or 'arquivo')
    name = re.sub(r'[^\w\-. ]', '_', name, flags=re.UNICODE).strip() or 'arquivo'
    return name

def library():
    desc = jload(LIBJ, {}); out = {}
    for k in KINDS:
        items = []
        for f in sorted(os.listdir(os.path.join(LIB, k))):
            if f.lower().endswith(KINDS[k]):
                items.append({'file': f, 'desc': desc.get(f'{k}/{f}', '')})
        out[k] = items
    return out

def ai_library(sel=None):
    lib = library()
    br = [b for b in lib['broll'] if sel is None or b['file'] in sel]
    return {'broll': [{'file': b['file'], 'desc': b['desc'] or b['file']} for b in br],
            'luts': [x['file'] for x in lib['luts']], 'music': ['synth'] + [x['file'] for x in lib['music']]}

def libdirs():
    return {k: os.path.join(LIB, k) for k in KINDS}

# ---------------------------------------------------------------- projetos e tarefas
def pdir(pid):
    d = os.path.join(PROJ, safe(pid))
    if not os.path.isdir(d): raise HTTPException(404, 'Projeto não encontrado')
    return d
def pload(pid): return jload(os.path.join(pdir(pid), 'projeto.json'), {})
def psave(pid, p): jsave(os.path.join(pdir(pid), 'projeto.json'), p)
def plan_load(pid): return jload(os.path.join(pdir(pid), 'plano.json'), None)
def plan_save(pid, plan):
    d = pdir(pid); hist = os.path.join(d, 'historico'); os.makedirs(hist, exist_ok=True)
    cur = os.path.join(d, 'plano.json')
    if os.path.exists(cur):
        shutil.copy(cur, os.path.join(hist, f'{int(time.time() * 1000)}.json'))
        olds = sorted(os.listdir(hist))
        for o in olds[:-40]: os.remove(os.path.join(hist, o))
    jsave(cur, plan)

JOBS = {}; LOCK = threading.Lock()
class WaitLimit(Exception):
    def __init__(self, msg, when): super().__init__(msg); self.when = when

TIMERS = {}
def schedule_retry(pid, when):
    """Fila: quando o limite reiniciar, o projeto volta sozinho (uma chamada por vez)."""
    if pid in TIMERS: TIMERS[pid].cancel()
    t = threading.Timer(max(5, when - time.time() + 60), lambda: (TIMERS.pop(pid, None), reprocess(pid)))
    t.daemon = True; TIMERS[pid] = t; t.start()

def rearm_queue():
    if not os.path.isdir(os.path.join(DATA, 'projetos')): return
    for pid in os.listdir(os.path.join(DATA, 'projetos')):
        try:
            p = pload(pid)
            if p.get('state') == 'na_fila' and p.get('retry_at'): schedule_retry(pid, p['retry_at'])
        except Exception:
            pass

def job(pid, kind, fn):
    jid = uuid.uuid4().hex[:10]
    JOBS[jid] = {'id': jid, 'project': pid, 'kind': kind, 'progress': 0.0, 'msg': 'Na fila', 'status': 'running'}
    def prog(p, m): JOBS[jid].update(progress=round(p, 3), msg=m)
    def runner():
        with LOCK:  # um trabalho pesado por vez
            try:
                fn(prog); JOBS[jid].update(status='done', progress=1.0)
                p = pload(pid)
                had = p.pop('error', None) is not None; had = p.pop('retry_at', None) is not None or had
                if had: psave(pid, p)
            except WaitLimit as e:
                JOBS[jid].update(status='error', msg=str(e))
                p = pload(pid); p['state'] = 'na_fila'; p['retry_at'] = e.when; p['error'] = str(e); psave(pid, p)
                schedule_retry(pid, e.when)
            except Exception as e:
                traceback.print_exc(); JOBS[jid].update(status='error', msg=str(e)[:500])
                try:  # não deixa o projeto preso em "processando"
                    p = pload(pid)
                    p['state'] = 'editor' if plan_load(pid) and os.path.exists(os.path.join(pdir(pid), 'previa.mp4')) else 'erro'
                    p['error'] = str(e)[:500]; psave(pid, p)
                except Exception:
                    traceback.print_exc()
    p = pload(pid); p['job'] = jid; psave(pid, p)
    threading.Thread(target=runner, daemon=True).start()
    return jid

def do_preview(pid, prog):
    plan = plan_load(pid)
    render.render(plan, pdir(pid), os.path.join(pdir(pid), 'previa.mp4'), preview=True, lib=libdirs(), progress=prog, texts=False)
    p = pload(pid); p['state'] = 'editor'; p['preview_v'] = int(time.time()); p['preview_clean'] = True; psave(pid, p)

def ask_ai(pid, prompt, kind, prog, image=None):
    s = settings()
    if s.get('ai_mode') != 'manual':
        est = uso.estimate(len(prompt), 5000 if kind == 'first' else 1200, 1 if image else 0)
        ok, why, when = USAGE.check(s, est)
        if not ok: limit_stop(kind, s, why, when, USAGE.pct_of(s, est)[0], real=bool(USAGE.status(s)['blocked']))
    prog(0.1, 'O Claude está montando a edição' if kind == 'first' else 'O Claude está ajustando')
    try:
        text = ai.ask(prompt, s, image=image, workdir=WORK)
    except Exception as e:
        hit = uso.parse_limit(str(e))
        if not hit: raise
        USAGE.block(hit[0], hit[1])  # o próprio Claude avisou: acerta o medidor e espera
        limit_stop(kind, s, 'limite da semana' if hit[1] == 'semana' else 'limite da janela de 5 horas', hit[0], None, real=True)
    if ai.LAST_USAGE.get('usage'):
        USAGE.record(kind, pid, ai.LAST_USAGE['usage'], ai.LAST_USAGE.get('cost'))
    p = pload(pid)
    if text is None:  # modo manual: a tela mostra o pedido para copiar
        p['pending_ai'] = {'kind': kind, 'prompt': prompt, 'image': image}; p['state'] = 'aguardando_ia'; psave(pid, p)
        return False
    apply_ai(pid, text, kind); return True

def limit_stop(kind, s, why, when, est_pct, real=False):
    hora = time.strftime(' às %H:%M' if when and when - time.time() < 86400 else ' em %d/%m às %H:%M', time.localtime(when)) if when else ''
    quem = 'O Claude avisou que acabou o ' + why if real else f"Esta edição usa ~{str(est_pct).replace('.', ',')}% e passaria do {why}"
    if kind == 'first' and when and s.get('queue_wait_window', True):
        raise WaitLimit(f'{quem}. Começa sozinho{hora}.', when)
    raise RuntimeError(f'{quem}. Libera{hora or " na próxima janela"}.')

def apply_ai(pid, text, kind):
    r = ai.extract_json(text); plan = plan_load(pid); p = pload(pid)
    if r.get('rule_suggestion'):
        st = settings(); sug = str(r['rule_suggestion'])[:200]
        if sug not in st.get('rules', []) and sug not in st.get('rule_suggestions', []):
            st.setdefault('rule_suggestions', []).append(sug); jsave(SETTINGS, {k: v for k, v in st.items()})
    if kind == 'first':
        vs = planner.apply_versions(plan, r, ai_library(p.get('broll_sel')))
        jsave(os.path.join(pdir(pid), 'versoes.json'), vs)
        plan = vs[0]['plan']
        h = r.get('hook')
        if isinstance(h, dict) and isinstance(h.get('from'), int) and isinstance(h.get('to'), int):
            p['hook'] = {'from': h['from'], 'to': h['to'], 'why': str(h.get('why', ''))[:240], 'on': False,
                         'text': ' '.join(w['w'] for w in plan['words'][h['from']:h['to'] + 1])}
        if isinstance(r.get('post'), dict):
            po = r['post']; p['post'] = {'caption': str(po.get('caption', '')), 'title': str(po.get('title', ''))[:100],
                                         'hashtags': [str(x).lstrip('#') for x in po.get('hashtags', [])][:12]}
        p['version'] = 0
    else:
        before = json.dumps(plan, sort_keys=True)
        plan = planner.apply_edit(plan, r)
        changed = json.dumps(plan, sort_keys=True) != before
        msg = str(r.get('msg') or '').strip()[:300]
        p['last_ai_reply'] = (msg or 'Pronto, ajustei.') if changed else \
            ('Não mudei nada. ' + msg if msg else 'Não consegui mudar nada com esse pedido. Tente descrever de outro jeito ou ajuste direto no editor.')
        p['last_ai_changed'] = changed
    plan_save(pid, plan); p.pop('pending_ai', None); p['state'] = 'renderizando'; psave(pid, p)

def pipeline(pid, prog):
    p = pload(pid); d = pdir(pid); s = settings()
    words = []; sources = []
    for k, src in enumerate(p['sources']):
        path = os.path.join(d, 'fontes', src)
        info = ff.probe(path); sources.append({'path': path, 'dur': info['dur'], 'name': src})
        words += transcribe.transcribe(path, k, os.path.join(d, 'cache'), s.get('whisper', 'small'),
                                       progress=lambda a, m, k=k: prog(0.02 + 0.4 * (k + a) / len(p['sources']), m))
    jsave(os.path.join(d, 'transcricao.json'), words)
    ident = next((i for i in identities() if i['id'] == p.get('identity')), identities()[0])
    plan = planner.base_plan(sources, words, ident)
    plan['audio']['denoise'] = s.get('denoise', 'medio') if s.get('denoise_auto', True) else 'off'
    if p.get('mode') == 'montar':
        plan['segments'] = planner.rebuild_segments(plan)['segments']
    plan_save(pid, plan)
    if p.get('mode') != 'montar':
        if vicios.find(plan['words']):  # tem vício de fala: para e mostra a revisão (antes de gastar tokens)
            p = pload(pid); p['state'] = 'revisao'; psave(pid, p); return
        return first_edit(pid, prog)
    do_preview(pid, lambda a, m: prog(0.5 + 0.5 * a, m))

VERSION = (open(os.path.join(os.path.dirname(APP), 'VERSAO'), encoding='utf-8').read().strip()
           if os.path.exists(os.path.join(os.path.dirname(APP), 'VERSAO')) else '1.0.0')
UPDATE = {}
TEMPL = os.path.join(DATA, 'modelos.json')
def templates():
    T = jload(TEMPL, None)
    if T is None:  # primeira vez: já vem com o modelo "Bloqueio sem dó"
        T = []
        f = os.path.join(APP, 'assets', 'modelos', 'bloqueio_sem_do.json')
        if os.path.exists(f):
            spec = jload(f, {})
            T.append({'id': 'bloqueio', 'name': spec.get('nome', 'Bloqueio sem dó'), 'spec': spec,
                      'summary': 'Títulos empilhados creme · legenda mini · corte a cada ~4s · cor natural'})
        jsave(TEMPL, T)
    return T

def apply_template_defaults(plan, spec):
    """O que o modelo define sem precisar do Claude: legendas, cor e som."""
    if not spec: return plan
    leg = spec.get('legendas') or {}
    if leg.get('tipo') == 'mini' or leg.get('modo') == 'mini':
        plan['captions'].update(mode='mini', size=int(leg.get('tamanho', 40)), y=int(leg.get('posicao_y', 1180)),
                                hide_with_titles=not leg.get('mostrar_durante_titulos', False), upper=False)
    elif 'esconder_com_titulo' in leg:
        plan['captions']['hide_with_titles'] = bool(leg['esconder_com_titulo'])
    cor = spec.get('cor')
    g = cor.get('grade') if isinstance(cor, dict) else cor
    if g in planner.GRADES: plan['color']['grade'] = g
    som = spec.get('som') or {}
    if 'nenhuma' in str(som.get('musica', '')): plan['audio']['music'] = None
    if 'musica' in spec and spec['musica'] is None: plan['audio']['music'] = None
    z = (spec.get('ritmo') or {}).get('zoom_nos_cortes')
    if isinstance(z, list) and z:
        plan['zoom_pattern'] = [float(x) for x in z]
        for k, sg in enumerate(plan['segments']): sg['zoom'] = plan['zoom_pattern'][k % len(z)]
    return plan

def chat_add(pid, who, text, **extra):
    f = os.path.join(pdir(pid), 'conversa.json'); c = jload(f, [])
    c.append({'who': who, 'text': text, 't': time.time(), **{k: v for k, v in extra.items() if v is not None}})
    jsave(f, c[-200:])

def first_edit(pid, prog):
    """Uma chamada ao Claude: 3 versões + gancho + post. Depois gera a prévia da primeira."""
    p = pload(pid); d = pdir(pid); s = settings(); plan = plan_load(pid)
    ident = next((i for i in identities() if i['id'] == p.get('identity')), identities()[0])
    src = plan['sources'][0]
    sheet = os.path.join(d, 'cache', 'folha.jpg')
    if not os.path.exists(sheet): ff.contact_sheet(src['path'], src['dur'], sheet)
    tpl = next((t for t in templates() if t.get('id') == p.get('template')), None)
    if tpl: plan = apply_template_defaults(plan, tpl.get('spec')); plan_save(pid, plan)
    prompt = planner.versions_prompt(plan, {'text': p.get('brief', '')}, ident, ai_library(p.get('broll_sel')),
                                     s.get('rules', []), tpl and tpl.get('spec'), os.path.exists(sheet))
    p['state'] = 'processando'; psave(pid, p)
    if not ask_ai(pid, prompt, 'first', lambda a, m: prog(0.2, m), image=sheet if os.path.exists(sheet) else None):
        return
    version_previews(pid, lambda a, m: prog(0.3 + 0.7 * a, m))

def version_previews(pid, prog, only=None):
    """Monta uma prévia leve de cada versão (no PC, 0 tokens), uma de cada vez.
    A tela de versões já mostra a primeira enquanto as outras terminam."""
    vs = jload(os.path.join(pdir(pid), 'versoes.json'), [])
    vd = os.path.join(pdir(pid), 'versoes'); os.makedirs(vd, exist_ok=True)
    p = pload(pid); p['state'] = 'versoes'; p.setdefault('versions_ready', []); psave(pid, p)
    todo = [k for k in range(len(vs)) if (only is None or k in only)]
    for n, k in enumerate(todo):
        out = os.path.join(vd, f'v{k}.mp4')
        def sub(a, m, n=n, k=k):
            prog((n + a) / len(todo), f'Prévia {chr(65 + k)}: {m}')
            VPROG[pid] = {'k': k, 'pct': round(a, 3)}
        render.render(json.loads(json.dumps(vs[k]['plan'])), pdir(pid), out, preview=True, lib=libdirs(), progress=sub, texts=True)
        p = pload(pid); r = set(p.get('versions_ready', [])); r.add(k); p['versions_ready'] = sorted(r); p['versions_v'] = int(time.time()); psave(pid, p)
    VPROG.pop(pid, None)

VPROG = {}

# ---------------------------------------------------------------- API
app = FastAPI(title='Corte.')

@app.get('/api/estado')
def estado():
    projs = []
    for f in sorted(os.listdir(PROJ), reverse=True):
        p = jload(os.path.join(PROJ, f, 'projeto.json'), None)
        if p: projs.append({k: p.get(k) for k in ('id', 'name', 'created', 'state', 'thumb')})
    s = settings(); s_pub = {**s, 'api_key': ('••••' + s['api_key'][-4:]) if s.get('api_key') else ''}
    return {'settings': s_pub, 'claude_cli': ai.claude_cli_available(), 'claude_path': ai.find_claude(),
            'usage': USAGE.status(s), 'drive': drive.root(s), 'identities': identities(), 'templates': templates(), 'version': VERSION,
            'update': UPDATE.get('info'),
            'library': library(), 'projects': projs}

@app.post('/api/configuracoes')
def set_settings(body: dict = Body(...)):
    s = settings()
    for k in ('ai_mode', 'model', 'whisper', 'user_name', 'update_repo'):
        if k in body: s[k] = str(body[k])[:80]
    for k in ('stop_5h_pct', 'stop_week_pct'):
        if k in body: s[k] = max(5, min(100, int(body[k])))
    if 'week_reset_day' in body: s['week_reset_day'] = max(0, min(6, int(body['week_reset_day'])))
    if 'drive_dir' in body: s['drive_dir'] = str(body['drive_dir']).strip()
    if body.get('denoise') in ('off', 'leve', 'medio', 'forte'): s['denoise'] = body['denoise']
    for k in ('read_claude_code', 'drive_exports', 'drive_backup', 'drive_backup_full', 'denoise_auto'):
        if k in body: s[k] = bool(body[k])
    if 'week_reset_time' in body and re.fullmatch(r'\d{1,2}:\d{2}', body['week_reset_time']): s['week_reset_time'] = body['week_reset_time']
    for k in ('confirm_estimate', 'queue_one_by_one', 'queue_wait_window'):
        if k in body: s[k] = bool(body[k])
    if body.get('api_key') and not body['api_key'].startswith('••••'): s['api_key'] = body['api_key'].strip()
    if body.get('api_key') == '': s['api_key'] = ''
    jsave(SETTINGS, s); return {'ok': True}

@app.post('/api/identidades')
def save_identity(body: dict = Body(...)):
    ids = identities(); body.setdefault('id', uuid.uuid4().hex[:8])
    ids = [i for i in ids if i['id'] != body['id']] + [body]; jsave(IDENT, ids); return body

@app.delete('/api/identidades/{iid}')
def del_identity(iid: str):
    ids = [i for i in identities() if i['id'] != iid] or DEFAULT_IDENT; jsave(IDENT, ids); return {'ok': True}

@app.post('/api/biblioteca/{kind}')
async def lib_upload(kind: str, files: List[UploadFile] = File(...), desc: str = Form('')):
    if kind not in KINDS: raise HTTPException(400, 'Tipo inválido')
    saved = []; descs = jload(LIBJ, {})
    for uf in files:
        name = safe(uf.filename)
        if not name.lower().endswith(KINDS[kind]): continue
        with open(os.path.join(LIB, kind, name), 'wb') as f: shutil.copyfileobj(uf.file, f)
        if desc: descs[f'{kind}/{name}'] = desc
        if kind == 'broll': ff.thumb(os.path.join(LIB, kind, name), os.path.join(LIB, kind, '.' + name + '.jpg'))
        saved.append(name)
    jsave(LIBJ, descs); return {'saved': saved}

@app.post('/api/biblioteca/{kind}/{name}/descricao')
def lib_desc(kind: str, name: str, body: dict = Body(...)):
    descs = jload(LIBJ, {}); descs[f'{kind}/{safe(name)}'] = body.get('desc', ''); jsave(LIBJ, descs); return {'ok': True}

@app.delete('/api/biblioteca/{kind}/{name}')
def lib_del(kind: str, name: str):
    path = os.path.join(LIB, kind, safe(name))
    if kind in KINDS and os.path.isfile(path): os.remove(path)
    return {'ok': True}

@app.get('/midia/biblioteca/{kind}/{name}')
def lib_media(kind: str, name: str):
    path = os.path.join(LIB, kind, safe(name)) if not name.startswith('.') else os.path.join(LIB, kind, '.' + safe(name[1:]))
    if kind not in KINDS or not os.path.isfile(path): raise HTTPException(404)
    return FileResponse(path)

@app.post('/api/projetos')
async def new_project(files: List[UploadFile] = File(...), name: str = Form(''), mode: str = Form('identidade'),
                      brief: str = Form(''), reference: str = Form(''), identity: str = Form(''),
                      use_broll: str = Form('1'), broll_sel: str = Form(''), template: str = Form(''),
                      formats: str = Form('9:16')):
    pid = time.strftime('%Y%m%d-%H%M%S') + '-' + uuid.uuid4().hex[:4]
    d = os.path.join(PROJ, pid); os.makedirs(os.path.join(d, 'fontes')); os.makedirs(os.path.join(d, 'cache'))
    srcs = []
    for uf in files:
        n = safe(uf.filename)
        with open(os.path.join(d, 'fontes', n), 'wb') as f: shutil.copyfileobj(uf.file, f)
        srcs.append(n)
    if not srcs: raise HTTPException(400, 'Envie pelo menos um vídeo')
    ff.thumb(os.path.join(d, 'fontes', srcs[0]), os.path.join(d, 'capa.jpg'), 1.0, 240)
    sel = [x for x in broll_sel.split('|') if x] if use_broll == '1' else []
    p = {'id': pid, 'name': name or os.path.splitext(srcs[0])[0], 'created': time.strftime('%d/%m/%Y %H:%M'),
         'mode': mode, 'brief': brief, 'reference': reference, 'identity': identity or identities()[0]['id'],
         'sources': srcs, 'broll_sel': sel if use_broll == '1' and sel else ([] if use_broll != '1' else None),
         'state': 'processando', 'thumb': True, 'exports': [], 'template': template or None,
         'formats': [f for f in formats.split(',') if f in ('9:16', '1:1', '16:9')] or ['9:16']}
    jsave(os.path.join(d, 'projeto.json'), p)
    jid = job(pid, 'pipeline', lambda prog: pipeline(pid, prog))
    return {'id': pid, 'job': jid}

@app.get('/api/projetos/{pid}')
def get_project(pid: str):
    p = pload(pid); j = JOBS.get(p.get('job'))
    if j and j['status'] == 'running' and p.get('state') == 'editor': p['state'] = 'renderizando'
    return {'project': p, 'plan': plan_load(pid), 'job': j}

@app.delete('/api/projetos/{pid}')
def del_project(pid: str):
    shutil.rmtree(pdir(pid), ignore_errors=True); return {'ok': True}

@app.put('/api/projetos/{pid}/plano')
def put_plan(pid: str, plan: dict = Body(...)):
    if not plan.get('segments'): raise HTTPException(400, 'Plano sem trechos de vídeo')
    plan_save(pid, plan); return {'ok': True}

@app.post('/api/projetos/{pid}/palavras')
def edit_words(pid: str, body: dict = Body(...)):
    plan = planner.edit_words(plan_load(pid), body.get('cut', []), body.get('uncut', []), body.get('texts', {}))
    plan_save(pid, plan); return {'plan': plan}

@app.get('/api/projetos/{pid}/revisao')
def review(pid: str):
    plan = plan_load(pid); p = pload(pid)
    if not plan: raise HTTPException(400, 'O projeto ainda não tem transcrição')
    items = vicios.find(plan['words']); dec = p.get('review', {})
    for it in items: it['decision'] = dec.get(it['id'], it['suggest'])
    total = planner.timeline_total(plan)
    return {'items': items, 'duration': total, 'saves': vicios.summary(items, dec, plan['words']),
            'hook': p.get('hook'), 'tokens': 0}

@app.post('/api/projetos/{pid}/revisao')
def review_apply(pid: str, body: dict = Body(...)):
    """body: {decisions: {id: 'remover'|'manter'}}. Aplica no plano; nada sai sem decisão."""
    plan = plan_load(pid); p = pload(pid)
    items = {it['id']: it for it in vicios.find(plan['words'])}
    dec = {**p.get('review', {}), **{k: v for k, v in (body.get('decisions') or {}).items() if k in items and v in ('remover', 'manter')}}
    cut, uncut = [], []
    sent = body.get('decisions') or {}
    for k, it in items.items():
        if dec.get(k, it['suggest']) == 'remover': cut.extend(it['idx'])
        elif sent.get(k) == 'manter': uncut.extend(it['idx'])  # só restaura o que você marcou agora
    plan = planner.edit_words(plan, cut, uncut, {})
    plan_save(pid, plan); p['review'] = dec; p['reviewed'] = True; psave(pid, p)
    return {'plan': plan, 'duration': planner.timeline_total(plan)}

@app.post('/api/projetos/{pid}/gerar')
def generate(pid: str):
    """Depois da revisão: chama o Claude (uma vez) para montar as versões."""
    p = pload(pid)
    if p.get('mode') == 'montar':
        return {'job': job(pid, 'preview', lambda prog: do_preview(pid, prog))}
    return {'job': job(pid, 'first', lambda prog: first_edit(pid, prog))}

@app.post('/api/projetos/{pid}/reprocessar')
def reprocess(pid: str):
    if pid in TIMERS: TIMERS.pop(pid).cancel()
    p = pload(pid); p['state'] = 'processando'; p.pop('error', None); p.pop('retry_at', None); psave(pid, p)
    if plan_load(pid): return generate(pid)
    return {'job': job(pid, 'pipeline', lambda prog: pipeline(pid, prog))}

@app.post('/api/projetos/{pid}/desfazer')
def undo_last(pid: str):
    """Volta o plano para a versão anterior (desfaz o último ajuste do Claude)."""
    hist = os.path.join(pdir(pid), 'historico')
    olds = sorted(os.listdir(hist)) if os.path.isdir(hist) else []
    if not olds: raise HTTPException(400, 'Nada para desfazer')
    last = os.path.join(hist, olds[-1]); plan = jload(last, None); os.remove(last)
    jsave(os.path.join(pdir(pid), 'plano.json'), plan)
    chat_add(pid, 'claude', 'Desfiz o último ajuste.')
    return {'plan': plan}

@app.post('/api/projetos/{pid}/previa')
def preview(pid: str):
    return {'job': job(pid, 'preview', lambda prog: do_preview(pid, prog))}

@app.post('/api/projetos/{pid}/pedir')
def ask(pid: str, body: dict = Body(...)):
    req = (body.get('request') or '').strip()
    if not req: raise HTTPException(400, 'Escreva o ajuste')
    p = pload(pid)
    prompt = planner.edit_prompt(plan_load(pid), req, ai_library(p.get('broll_sel')), settings().get('rules', []))
    chat_add(pid, 'user', req)
    def go(prog):
        if ask_ai(pid, prompt, 'edit', prog):
            pp = pload(pid)
            chat_add(pid, 'claude', pp.get('last_ai_reply') or 'Pronto, ajustei.', pct=USAGE.pct_of(settings(), (USAGE._load() or [{}])[-1].get('tokens') or 0)[0])
            if pp.get('last_ai_changed', True): do_preview(pid, lambda a, m: prog(0.3 + 0.7 * a, m))
            else: pp = pload(pid); pp['state'] = 'editor'; psave(pid, pp)
    return {'job': job(pid, 'ask', go)}

@app.post('/api/projetos/{pid}/resposta-ia')
def ai_answer(pid: str, body: dict = Body(...)):
    p = pload(pid); pend = p.get('pending_ai')
    if not pend: raise HTTPException(400, 'Nenhum pedido aguardando resposta')
    try:
        apply_ai(pid, body.get('text', ''), pend['kind'])
    except Exception as e:
        raise HTTPException(400, f'Não consegui ler a resposta: {e}')
    return {'job': job(pid, 'preview', lambda prog: do_preview(pid, prog))}

@app.post('/api/projetos/{pid}/pular-ia')
def skip_ai(pid: str):
    p = pload(pid); p.pop('pending_ai', None); psave(pid, p)
    return {'job': job(pid, 'preview', lambda prog: do_preview(pid, prog))}

@app.post('/api/projetos/{pid}/exportar')
def export(pid: str, body: dict = Body(default={})):
    """Renderiza o 9:16 uma vez e tira os outros formatos dele (tudo no PC, 0 tokens)."""
    fmts = [f for f in (body.get('formats') or ['9:16']) if f in ('9:16', '1:1', '16:9')] or ['9:16']
    fast = body.get('quality') == 'rapida'
    def go(prog):
        p = pload(pid); stem = safe(p['name']).replace(' ', '_') + time.strftime('_%Y%m%d_%H%M')
        outd = os.path.join(pdir(pid), 'exportados'); os.makedirs(outd, exist_ok=True)
        plan = plan_load(pid); n = len(fmts) + 1
        main = os.path.join(outd, stem + '_9x16.mp4')
        span = 0.95 if fmts == ['9:16'] else 1 / n
        render.render(plan, pdir(pid), main, preview=fast, lib=libdirs(), texts=True, progress=lambda a, m: prog(a * span, m))
        made = []
        if '9:16' in fmts: made.append(os.path.basename(main))
        for k, f in enumerate([f for f in fmts if f != '9:16']):
            prog((k + 1) / n, f'Fazendo o formato {f}')
            out = os.path.join(outd, f"{stem}_{f.replace(':', 'x')}.mp4")
            ff.reframe(main, out, f, fast); made.append(os.path.basename(out))
        if '9:16' not in fmts: os.remove(main)
        if body.get('srt'):
            srt = os.path.join(outd, stem + '.srt')
            with open(srt, 'w', encoding='utf-8') as fh: fh.write(planner.captions_srt(plan))
            made.append(os.path.basename(srt))
        if body.get('cover', True):
            cov = os.path.join(outd, stem + '_capa.jpg'); src = os.path.join(outd, made[0]) if made[0].endswith('.mp4') else main
            ff.thumb(src, cov, 0.6, 1080)
            if os.path.exists(cov): made.append(os.path.basename(cov))
        po = p.get('post')
        if po and (po.get('caption') or po.get('hashtags')):
            txt = os.path.join(outd, stem + '_post.txt')
            with open(txt, 'w', encoding='utf-8') as fh:
                fh.write(po.get('caption', '') + '\n\n' + ' '.join('#' + h for h in po.get('hashtags', [])) + ('\n\nTítulo: ' + po['title'] if po.get('title') else '') + '\n')
            made.append(os.path.basename(txt))
        p = pload(pid); p.setdefault('exports', []).extend(made); p['state'] = 'editor'
        s = settings(); to_drive = body.get('drive', s.get('drive_exports'))
        if to_drive:
            prog(0.98, 'Copiando para o Google Drive')
            try:
                dd = drive.copy_exports(s, safe(p['name']), [os.path.join(outd, f) for f in made])
                p['drive_last'] = dd
            except Exception as e:
                traceback.print_exc(); p['drive_error'] = str(e)[:200]
        psave(pid, p); backup_project(pid)
    return {'job': job(pid, 'export', go)}

# ---------------------------------------------------------------- versões, gancho, post, conversa
@app.get('/api/projetos/{pid}/versoes')
def versions(pid: str):
    vs = jload(os.path.join(pdir(pid), 'versoes.json'), [])
    p = pload(pid); ready = set(p.get('versions_ready', []))
    ready = {k for k in ready if os.path.exists(os.path.join(pdir(pid), 'versoes', f'v{k}.mp4'))}
    j = JOBS.get(p.get('job') or '', {})
    return {'versions': [{**{k: v[k] for k in ('name', 'note', 'duration', 'cuts') if k in v},
                          'ready': i in ready, 'denoise': (v.get('plan', {}).get('audio') or {}).get('denoise', 'off')} for i, v in enumerate(vs)],
            'chosen': p.get('version', 0), 'stamp': p.get('versions_v', 0),
            'working': j.get('status') == 'running', 'progress': VPROG.get(pid)}

@app.post('/api/projetos/{pid}/versoes/previas')
def version_previews_missing(pid: str):
    """Projetos antigos: monta as prévias que faltam."""
    vs = jload(os.path.join(pdir(pid), 'versoes.json'), [])
    miss = [k for k in range(len(vs)) if not os.path.exists(os.path.join(pdir(pid), 'versoes', f'v{k}.mp4'))]
    if not miss: return {'job': None}
    return {'job': job(pid, 'versoes', lambda prog: version_previews(pid, prog, miss))}

def _with_hook(pid, plan):
    h = pload(pid).get('hook')
    plan['hook'] = {'from': h['from'], 'to': h['to'], 'on': bool(h.get('on'))} if h else None
    segs = [s for s in plan['segments']]
    plan['segments'] = planner.hook_first(plan, segs) if h and h.get('on') else plan['segments']
    return plan

@app.post('/api/projetos/{pid}/versoes/{k}')
def choose_version(pid: str, k: int):
    vs = jload(os.path.join(pdir(pid), 'versoes.json'), [])
    if not 0 <= k < len(vs): raise HTTPException(404, 'Versão não existe')
    plan = _with_hook(pid, json.loads(json.dumps(vs[k]['plan'])))
    plan_save(pid, plan); p = pload(pid); p['version'] = k; psave(pid, p)
    return {'job': job(pid, 'preview', lambda prog: do_preview(pid, prog))}

@app.post('/api/projetos/{pid}/visto')
def seen(pid: str):
    p = pload(pid); p['version_seen'] = True; psave(pid, p); return {'ok': True}

@app.post('/api/projetos/{pid}/gancho')
def hook(pid: str, body: dict = Body(...)):
    """Liga/desliga o gancho na versão escolhida (no PC, 0 tokens)."""
    p = pload(pid); h = p.get('hook')
    if not h: raise HTTPException(400, 'Sem sugestão de gancho')
    if body.get('dismiss'): p.pop('hook', None); psave(pid, p); return {'ok': True}
    h['on'] = bool(body.get('on')); p['hook'] = h; psave(pid, p)
    vs = jload(os.path.join(pdir(pid), 'versoes.json'), [])
    k = p.get('version', 0)
    if h['on']:
        plan = _with_hook(pid, plan_load(pid))
    else:  # volta à ordem da versão escolhida, mantendo as palavras cortadas
        plan = plan_load(pid); plan['hook'] = None
        base = vs[k]['plan']['segments'] if 0 <= k < len(vs) else None
        plan['segments'] = base or planner.rebuild_segments(plan)['segments']
    plan_save(pid, plan)
    return {'job': job(pid, 'preview', lambda prog: do_preview(pid, prog))}

@app.get('/api/projetos/{pid}/post')
def get_post(pid: str):
    po = pload(pid).get('post') or {}
    return {'caption': po.get('caption', ''), 'hashtags': po.get('hashtags', []), 'title': po.get('title', '')}

@app.put('/api/projetos/{pid}/post')
def put_post(pid: str, body: dict = Body(...)):
    p = pload(pid)
    p['post'] = {'caption': str(body.get('caption', ''))[:5000], 'title': str(body.get('title', ''))[:100],
                 'hashtags': [str(x).lstrip('#').strip() for x in body.get('hashtags', []) if str(x).strip()][:30]}
    psave(pid, p); return p['post']

@app.get('/api/projetos/{pid}/conversa')
def conversation(pid: str):
    return jload(os.path.join(pdir(pid), 'conversa.json'), [])

@app.post('/api/projetos/{pid}/estimativa')
def estimate(pid: str, body: dict = Body(...)):
    """Quanto um ajuste deve custar, antes de mandar (conta feita no PC)."""
    p = pload(pid); s = settings()
    prompt = planner.edit_prompt(plan_load(pid), body.get('request') or '', ai_library(p.get('broll_sel')), s.get('rules', []))
    est = uso.estimate(len(prompt), 1200, 0); ok, why, when = USAGE.check(s, est)
    return {'pct': USAGE.pct_of(s, est)[0], 'ok': ok, 'why': why, 'when': when, 'manual': s.get('ai_mode') == 'manual'}

@app.get('/midia/projetos/{pid}/quadro')
def frame(pid: str, t: float = 0.0, src: int = 0):
    """Um quadro do vídeo original (miniaturas das versões e do gancho). Fica em cache."""
    d = pdir(pid); ps = pload(pid).get('sources', [])
    if not 0 <= src < len(ps): raise HTTPException(404)
    out = os.path.join(d, 'cache', f'q_{src}_{int(t * 10)}.jpg')
    if not os.path.exists(out): ff.thumb(os.path.join(d, 'fontes', ps[src]), out, max(0.0, t), 360)
    if not os.path.isfile(out): raise HTTPException(404)
    return FileResponse(out)

# ---------------------------------------------------------------- gosto (regras), uso, Claude
@app.get('/api/gosto')
def taste():
    s = settings(); return {'rules': s.get('rules', []), 'suggestions': s.get('rule_suggestions', [])}

@app.put('/api/gosto')
def taste_put(body: dict = Body(...)):
    s = jload(SETTINGS, {}); s['rules'] = [str(r).strip()[:200] for r in body.get('rules', []) if str(r).strip()][:30]
    jsave(SETTINGS, s); return {'ok': True}

@app.post('/api/gosto/sugestao')
def taste_suggestion(body: dict = Body(...)):
    """O Claude sugere, você aprova: só vira regra se você aprovar."""
    s = jload(SETTINGS, {}); t = str(body.get('text', ''))
    s['rule_suggestions'] = [x for x in s.get('rule_suggestions', []) if x != t]
    if body.get('approve') and t and t not in s.get('rules', []): s.setdefault('rules', []).append(t)
    jsave(SETTINGS, s); return {'ok': True}

@app.get('/api/uso')
def usage():
    return USAGE.status(settings())

@app.post('/api/uso/acertar')
def usage_calibrate(body: dict = Body(...)):
    """Você copia da sua conta (claude.ai → Configurações → Uso): % usado e quando reinicia."""
    def at(hhmm):  # próxima vez que o relógio marca hh:mm (até 5h para frente)
        if not hhmm or not re.fullmatch(r'\d{1,2}:\d{2}', hhmm): return None
        h, m = map(int, hhmm.split(':')); now = time.time()
        d = time.localtime(now); t = time.mktime((d.tm_year, d.tm_mon, d.tm_mday, h, m, 0, 0, 0, -1))
        return t + 86400 if t <= now else t
    num = lambda v: None if v in (None, '') else max(0.0, min(100.0, float(str(v).replace(',', '.'))))
    s = settings()
    upd = USAGE.calibrate(s, num(body.get('s_pct')), at(body.get('s_reset')), num(body.get('w_pct')),
                          body.get('w_day'), body.get('w_time'))
    raw = jload(SETTINGS, {}); raw.update(upd); jsave(SETTINGS, raw)
    return USAGE.status(settings())

@app.get('/api/claude')
def claude_info():
    return {'available': ai.claude_cli_available(), 'path': ai.find_claude(), 'version': ai.claude_version()}

# ---------------------------------------------------------------- Google Drive (pasta Meu Drive do PC)
def backup_project(pid):
    s = settings()
    if not s.get('drive_backup'): return None
    try:
        return drive.backup(s, pdir(pid), full=bool(s.get('drive_backup_full')))
    except Exception:
        traceback.print_exc(); return None

def backup_all():
    """Ao fechar o Corte.: copia os projetos que mudaram desde a última cópia."""
    s = settings(); r = drive.root(s)
    if not s.get('drive_backup') or not r: return 0
    n = 0
    for pid in os.listdir(PROJ):
        d = os.path.join(PROJ, pid); mark = os.path.join(r, 'Cópias dos projetos', pid, '.copia.json')
        try:
            last = os.path.getmtime(mark) if os.path.exists(mark) else 0
            changed = max(os.path.getmtime(os.path.join(d, f)) for f in os.listdir(d) if os.path.isfile(os.path.join(d, f)))
            if changed > last: backup_project(pid); n += 1
        except Exception:
            traceback.print_exc()
    return n

@app.get('/api/drive')
def drive_info():
    s = settings(); r = drive.root(s)
    return {'found': bool(r), 'path': os.path.dirname(r) if r else None, 'auto': drive.find(), 'exports': s['drive_exports'],
            'backup': s['drive_backup'], 'backup_full': s['drive_backup_full'], 'dir': s.get('drive_dir', ''),
            'copies': drive.backups(s) if r else []}

@app.post('/api/drive/copiar')
def drive_backup_now():
    return {'copied': backup_all()}

@app.post('/api/drive/restaurar')
def drive_restore(body: dict = Body(...)):
    """Traz um projeto do Drive (ex.: PC novo). Se a cópia não tinha os vídeos, pede para repor."""
    pid = safe(body.get('id', ''))
    d = drive.restore(settings(), pid, PROJ)
    p = jload(os.path.join(d, 'projeto.json'), {}); plan = jload(os.path.join(d, 'plano.json'), None)
    missing = [n for n in p.get('sources', []) if not os.path.exists(os.path.join(d, 'fontes', n))]
    if plan:  # caminhos do PC antigo → pasta deste PC
        for k, sc in enumerate(plan.get('sources', [])):
            if k < len(p.get('sources', [])): sc['path'] = os.path.join(d, 'fontes', p['sources'][k])
        jsave(os.path.join(d, 'plano.json'), plan)
    p['state'] = 'sem_videos' if missing else ('editor' if plan else 'erro'); p.pop('job', None)
    if missing: p['missing'] = missing
    jsave(os.path.join(d, 'projeto.json'), p)
    if not missing and plan: job(pid, 'preview', lambda prog: do_preview(pid, prog))
    return {'id': pid, 'missing': missing}

@app.post('/api/projetos/{pid}/fontes')
async def put_sources(pid: str, files: List[UploadFile] = File(...)):
    """Repor os vídeos originais de um projeto restaurado (mesmos vídeos, qualquer nome)."""
    p = pload(pid); d = pdir(pid); miss = list(p.get('missing') or [])
    for uf in files:
        n = safe(uf.filename); target = n if n in miss else (miss[0] if miss else n)
        with open(os.path.join(d, 'fontes', target), 'wb') as f: shutil.copyfileobj(uf.file, f)
        if target in miss: miss.remove(target)
    p['missing'] = miss
    if not miss:
        p.pop('missing', None); p['state'] = 'renderizando'; psave(pid, p)
        return {'job': job(pid, 'preview', lambda prog: do_preview(pid, prog)), 'missing': []}
    psave(pid, p); return {'missing': miss}

# ---------------------------------------------------------------- modelos
@app.get('/api/modelos')
def templates_list():
    return templates()

@app.post('/api/modelos')
def template_save(body: dict = Body(...)):
    """Salva o estilo do projeto atual como modelo (no PC, 0 tokens)."""
    pid = body.get('from_project'); plan = plan_load(pid) if pid else None
    if not plan: raise HTTPException(400, 'Projeto sem edição')
    spec = planner.style_spec(plan, body.get('title_example'))
    name = str(body.get('name') or 'Modelo')[:60]; spec['nome'] = name
    T = templates(); t = {'id': uuid.uuid4().hex[:8], 'name': name, 'spec': spec, 'summary': planner.spec_summary(spec),
                          'created': time.strftime('%d/%m/%Y')}
    T.append(t); jsave(TEMPL, T); return t

@app.post('/api/modelos/referencia')
async def template_from_reference(file: UploadFile = File(...), name: str = Form('Modelo')):
    rid = 'ref-' + uuid.uuid4().hex[:6]; d = os.path.join(DATA, 'referencias', rid); os.makedirs(d)
    path = os.path.join(d, safe(file.filename))
    with open(path, 'wb') as f: shutil.copyfileobj(file.file, f)
    jid = uuid.uuid4().hex[:10]
    JOBS[jid] = {'id': jid, 'project': None, 'kind': 'referencia', 'progress': 0.0, 'msg': 'Na fila', 'status': 'running'}
    def prog(a, m): JOBS[jid].update(progress=round(a, 3), msg=m)
    def run():
        with LOCK:
            try:
                prog(0.05, 'Ouvindo a fala')
                words = transcribe.transcribe(path, 0, d, settings().get('whisper', 'small'), progress=lambda a, m: prog(0.05 + 0.4 * a, m))
                prog(0.5, 'Medindo cortes e volume'); stats = referencia.measure(path, words)
                info = ff.probe(path); sheet = os.path.join(d, 'folha.jpg'); ff.contact_sheet(path, info['dur'], sheet)
                s = settings(); spec = None; note = ''
                if s.get('ai_mode') != 'manual':
                    q = referencia.prompt(stats, ' '.join(w['w'] for w in words[:80]))
                    est = uso.estimate(len(q), 900, 1); ok, why, when = USAGE.check(s, est)
                    if not ok: note = f'Sem o Claude: {why}. Guardei só as medidas.'
                    else:
                        prog(0.7, 'O Claude está olhando os quadros')
                        try:
                            txt = ai.ask(q, s, image=sheet, workdir=WORK)
                            if ai.LAST_USAGE.get('usage'): USAGE.record('modelo', None, ai.LAST_USAGE['usage'], ai.LAST_USAGE.get('cost'))
                            spec = ai.extract_json(txt) if txt else None
                        except Exception as e:
                            traceback.print_exc(); note = 'O Claude não respondeu. Guardei só as medidas.'
                spec = spec or referencia.local_spec(stats, name)
                spec['nome'] = name; spec['medidas'] = stats
                T = templates()
                T.append({'id': rid, 'name': name, 'spec': spec, 'summary': planner.spec_summary(spec), 'created': time.strftime('%d/%m/%Y')})
                jsave(TEMPL, T)
                try: os.remove(path)  # o vídeo de referência não fica guardado, só o estilo
                except OSError: pass
                JOBS[jid].update(status='done', progress=1.0, msg=note or 'Modelo criado')
            except Exception as e:
                traceback.print_exc(); JOBS[jid].update(status='error', msg=str(e)[:400])
    threading.Thread(target=run, daemon=True).start()
    return {'job': jid}

@app.delete('/api/modelos/{tid}')
def template_del(tid: str):
    jsave(TEMPL, [t for t in templates() if t.get('id') != tid]); return {'ok': True}

# ---------------------------------------------------------------- atualização pelo GitHub
def _http_get(url, timeout, what):
    """Baixa da internet com mensagem clara. Se o Windows recusar o certificado, tenta com o do pip."""
    import urllib.request, urllib.error, ssl
    req = urllib.request.Request(url, headers={'User-Agent': 'Corte', 'Accept': 'application/vnd.github+json'})
    ctxs = [None]
    try:
        from pip._vendor import certifi
        ctxs.append(ssl.create_default_context(cafile=certifi.where()))
    except Exception: pass
    last = None
    for ctx in ctxs:
        try:
            with urllib.request.urlopen(req, timeout=timeout, context=ctx) as r: return r.read()
        except urllib.error.HTTPError as e:
            msg = {404: 'não achei nenhuma versão publicada nesse repositório', 403: 'o GitHub limitou as consultas; tente daqui a uma hora'}.get(e.code, f'o GitHub respondeu {e.code}')
            raise HTTPException(502, f'Não deu para {what}: {msg}.')
        except Exception as e:
            last = e
    print('falha ao', what, repr(last))
    raise HTTPException(502, f'Não deu para {what}: {getattr(last, "reason", last)}. Confira a internet e tente de novo.')

def _gh_latest():
    import urllib.request
    rf = os.path.join(os.path.dirname(APP), 'REPO')
    repo = settings().get('update_repo') or os.environ.get('CORTE_REPO', '') or (open(rf, encoding='utf-8').read().strip() if os.path.exists(rf) else '')
    repo = re.sub(r'^https?://github\.com/|\.git$|/$', '', repo.strip())
    if not repo: raise HTTPException(400, 'Nenhum repositório de atualização configurado')
    rel = json.loads(_http_get(f'https://api.github.com/repos/{repo}/releases/latest', 15, 'procurar atualização'))
    tag = str(rel.get('tag_name', '')).lstrip('vV')
    asset = next((a['browser_download_url'] for a in rel.get('assets', []) if a['name'].endswith('.zip')), None)
    return tag, asset, rel.get('body') or ''

def _ver(v): return tuple(int(x) for x in re.findall(r'\d+', v)[:3])

@app.get('/api/atualizacao')
def update_check():
    tag, asset, notes = _gh_latest()
    info = {'available': bool(asset) and _ver(tag) > _ver(VERSION), 'version': tag, 'notes': notes[:1500], 'current': VERSION}
    UPDATE['info'] = info if info['available'] else None; UPDATE['asset'] = asset
    return info

@app.post('/api/atualizar')
def update_apply():
    """Baixa o .zip da versão nova e troca só a pasta do programa. Seus projetos (pasta dados) não mudam."""
    import urllib.request, zipfile, tempfile
    if not UPDATE.get('asset'): update_check()
    if not UPDATE.get('asset') or not UPDATE.get('info'): raise HTTPException(400, 'Nenhuma versão nova')
    tmp = tempfile.mkdtemp(); z = os.path.join(tmp, 'nova.zip')
    with open(z, 'wb') as f: f.write(_http_get(UPDATE['asset'], 300, 'baixar a atualização'))
    with zipfile.ZipFile(z) as zf:
        for n in zf.namelist():
            if n.startswith('/') or '..' in n.split('/'): raise HTTPException(400, 'Pacote inválido')
        zf.extractall(tmp)
    root = next((os.path.join(tmp, x) for x in os.listdir(tmp) if os.path.isdir(os.path.join(tmp, x, 'app'))), tmp)
    if not os.path.isdir(os.path.join(root, 'app')): raise HTTPException(400, 'Pacote sem a pasta app')
    base = os.path.dirname(APP)
    for item in os.listdir(root):
        if item in ('dados',): continue
        s, t = os.path.join(root, item), os.path.join(base, item)
        if os.path.isdir(s): shutil.copytree(s, t, dirs_exist_ok=True)
        else: shutil.copy2(s, t)
    return {'ok': True, 'version': UPDATE['info']['version']}

@app.post('/api/reiniciar')
def restart():
    """Fecha e abre o Corte. de novo (depois de atualizar)."""
    launcher = os.path.join(APP, 'corte.pyw'); exe = sys.executable
    if os.name == 'nt' and exe.lower().endswith('python.exe') and os.path.exists(exe[:-10] + 'pythonw.exe'): exe = exe[:-10] + 'pythonw.exe'
    import subprocess
    subprocess.Popen([exe, launcher], cwd=os.path.dirname(APP), env={**os.environ, 'CORTE_ESPERAR': '1'},
                     creationflags=0x08000000 if os.name == 'nt' else 0)
    threading.Timer(0.8, lambda: os._exit(0)).start()
    return {'ok': True}

@app.get('/api/tarefas/{jid}')
def get_job(jid: str):
    if jid not in JOBS: raise HTTPException(404)
    return JOBS[jid]

def _noise_clip(pid, f):
    """6 s da voz com o nível de ruído pedido (f = 'nivel:tempo'), para ouvir antes/depois."""
    try:
        lvl, t = (f.split(':') + ['0'])[:2]; t = max(0.0, float(t))
    except ValueError:
        return None
    if lvl not in render.DENOISE: return None
    plan = plan_load(pid)
    if not plan: return None
    seg = plan['segments'][0] if plan.get('segments') else {'src': 0}
    src = plan['sources'][seg.get('src', 0)]['path']
    out = os.path.join(pdir(pid), 'cache', f'ruido_{lvl}_{int(t * 10)}.wav')
    if not os.path.exists(out):
        af = 'highpass=f=80,' + (render.DENOISE[lvl] + ',' if render.DENOISE[lvl] else '') + 'loudnorm=I=-16:TP=-1.5'
        ff.run(['-ss', f'{t:.2f}', '-t', '6', '-i', src, '-vn', '-af', af, '-ac', '1', '-ar', '44100', out])
    return out

@app.get('/midia/projetos/{pid}/{kind}')
def proj_media(pid: str, kind: str, f: str = ''):
    d = pdir(pid)
    path = {'previa': os.path.join(d, 'previa.mp4'), 'capa': os.path.join(d, 'capa.jpg'),
            'versao': os.path.join(d, 'versoes', f'v{int(f)}.mp4') if f.isdigit() else None,
            'ruido': _noise_clip(pid, f) if kind == 'ruido' else None,
            'exportado': os.path.join(d, 'exportados', safe(f)), 'folha': os.path.join(d, 'cache', 'folha.jpg'),
            'fonte': (lambda ps: os.path.join(d, 'fontes', ps[int(f)]) if f.isdigit() and int(f) < len(ps) else None)(pload(pid).get('sources', []))}.get(kind)
    if not path or not os.path.isfile(path): raise HTTPException(404)
    return FileResponse(path, filename=safe(f) if kind == 'exportado' else None)

app.mount('/fontes-video', StaticFiles(directory=os.path.join(APP, 'assets', 'fonts')), name='vfonts')
app.mount('/', StaticFiles(directory=os.path.join(APP, 'static'), html=True), name='static')

rearm_queue()

if __name__ == '__main__':
    import uvicorn
    port = int(os.environ.get('CORTE_PORT', 8765))
    if '--sem-navegador' not in sys.argv:
        threading.Timer(1.5, lambda: webbrowser.open(f'http://127.0.0.1:{port}')).start()
    uvicorn.run(app, host='127.0.0.1', port=port, log_level='warning')
