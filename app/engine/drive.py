"""Google Drive pelo programa "Google Drive para computador": o Corte. só copia arquivos para a
pasta "Meu Drive" e o próprio Drive envia para a nuvem. Sem login, sem chave, sem token."""
import json, os, shutil, string, time

NAMES = ('Meu Drive', 'My Drive', 'Mi unidad')

def find():
    """Acha a pasta Meu Drive (G:\\Meu Drive, ou outra letra, ou dentro da pasta do usuário)."""
    cands = []
    if os.name == 'nt':
        for L in string.ascii_uppercase[3:]:
            for n in NAMES: cands.append(f'{L}:\\{n}')
    home = os.path.expanduser('~')
    for n in NAMES:
        cands += [os.path.join(home, 'Google Drive', n), os.path.join(home, n)]
    cands.append(os.path.join(home, 'Google Drive'))
    for c in cands:
        try:
            if os.path.isdir(c): return c
        except OSError:
            pass
    return None

def root(settings):
    base = settings.get('drive_dir') or find()
    return os.path.join(base, 'Corte') if base and os.path.isdir(base) else None

def copy_exports(settings, project_name, files):
    """Copia os arquivos exportados para Meu Drive\\Corte\\<projeto>. Devolve a pasta."""
    r = root(settings)
    if not r: return None
    dest = os.path.join(r, project_name); os.makedirs(dest, exist_ok=True)
    for f in files:
        if os.path.isfile(f): shutil.copy2(f, os.path.join(dest, os.path.basename(f)))
    return dest

SKIP = {'cache', 'exportados', 'previa.mp4', 'historico'}
def backup(settings, pdir, full=False):
    """Cópia de segurança do projeto: a edição (leve) e, se quiser, os vídeos originais."""
    r = root(settings)
    if not r: return None
    pid = os.path.basename(pdir); dest = os.path.join(r, 'Cópias dos projetos', pid)
    os.makedirs(dest, exist_ok=True)
    for item in os.listdir(pdir):
        if item in SKIP or item.endswith('.tmp'): continue
        s, t = os.path.join(pdir, item), os.path.join(dest, item)
        if item == 'fontes':
            if not full: continue
            os.makedirs(t, exist_ok=True)
            for v in os.listdir(s):
                sv, tv = os.path.join(s, v), os.path.join(t, v)
                if not os.path.exists(tv) or os.path.getsize(tv) != os.path.getsize(sv): shutil.copy2(sv, tv)
        elif os.path.isfile(s):
            shutil.copy2(s, t)
    with open(os.path.join(dest, '.copia.json'), 'w', encoding='utf-8') as f:
        json.dump({'t': time.time(), 'full': full}, f)
    return dest

def backups(settings):
    r = root(settings)
    d = os.path.join(r, 'Cópias dos projetos') if r else None
    if not d or not os.path.isdir(d): return []
    out = []
    for pid in sorted(os.listdir(d), reverse=True):
        try:
            with open(os.path.join(d, pid, 'projeto.json'), encoding='utf-8') as f: p = json.load(f)
            meta = {}
            if os.path.exists(os.path.join(d, pid, '.copia.json')):
                with open(os.path.join(d, pid, '.copia.json'), encoding='utf-8') as f: meta = json.load(f)
            out.append({'id': pid, 'name': p.get('name', pid), 't': meta.get('t'),
                        'videos': os.path.isdir(os.path.join(d, pid, 'fontes'))})
        except Exception:
            continue
    return out

def restore(settings, pid, projects_dir):
    src = os.path.join(root(settings) or '', 'Cópias dos projetos', os.path.basename(pid))
    if not os.path.isdir(src): raise FileNotFoundError('Cópia não encontrada no Drive')
    dest = os.path.join(projects_dir, os.path.basename(pid))
    shutil.copytree(src, dest, dirs_exist_ok=True, ignore=shutil.ignore_patterns('.copia.json'))
    for k in ('cache', 'fontes'): os.makedirs(os.path.join(dest, k), exist_ok=True)
    return dest
