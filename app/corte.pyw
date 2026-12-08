"""Corte. — abre o editor numa janela própria (sem navegador e sem tela preta).

O atalho do instalador roda:  runtime\\pythonw.exe app\\corte.pyw
"""
import os, sys, time, json, threading, hashlib, subprocess, urllib.request

APP = os.path.dirname(os.path.abspath(__file__)); BASE = os.path.dirname(APP)
PORT = int(os.environ.get('CORTE_PORT', 8765)); URL = f'http://127.0.0.1:{PORT}'
DATA = os.environ.get('CORTE_DATA') or os.path.join(BASE, 'dados'); os.makedirs(DATA, exist_ok=True)
ICON = os.path.join(APP, 'assets', 'icone', 'corte.ico')
NOWIN = 0x08000000 if os.name == 'nt' else 0

# pythonw não tem console: tudo que sairia na tela vai para dados/corte.log
_log = open(os.path.join(DATA, 'corte.log'), 'a', encoding='utf-8', buffering=1)
if sys.stdout is None or 'pythonw' in os.path.basename(sys.executable).lower():
    sys.stdout = sys.stderr = _log
print(time.strftime('\n=== %d/%m/%Y %H:%M:%S'), 'abrindo o Corte.')

if os.name == 'nt':  # agrupa na barra de tarefas com o ícone do Corte., não do Python
    try:
        import ctypes; ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('Corte.Editor')
    except Exception:
        pass

def running():
    try:
        with urllib.request.urlopen(URL + '/api/estado', timeout=1.5) as r: return r.status == 200
    except Exception:
        return False

def deps_ok():
    """Depois de uma atualização que mudou as bibliotecas, instala o que falta (uma vez)."""
    req = os.path.join(BASE, 'requirements.txt')
    if not os.path.exists(req) or os.path.basename(os.path.dirname(sys.executable)) != 'runtime': return
    h = hashlib.sha1(open(req, 'rb').read()).hexdigest()
    stamp = os.path.join(os.path.dirname(sys.executable), '.requisitos')
    if os.path.exists(stamp) and open(stamp).read().strip() == h: return
    py = sys.executable.replace('pythonw.exe', 'python.exe')
    print('instalando bibliotecas novas')
    r = subprocess.run([py, '-m', 'pip', 'install', '--no-warn-script-location', '--no-build-isolation', '-r', req], creationflags=NOWIN,
                       stdout=_log, stderr=_log)
    if r.returncode == 0:
        try: open(stamp, 'w').write(h)
        except OSError: pass

SERVER = {}
def start_server():
    deps_ok()
    os.environ['CORTE_DATA'] = DATA
    sys.path.insert(0, APP)
    import uvicorn, server
    SERVER['mod'] = server
    cfg = uvicorn.Config(server.app, host='127.0.0.1', port=PORT, log_level='warning', log_config=None)
    SERVER['srv'] = uvicorn.Server(cfg)
    threading.Thread(target=daily_update_check, daemon=True).start()
    SERVER['srv'].run()

def daily_update_check():
    time.sleep(8)
    stamp = os.path.join(DATA, '.ultima_busca_atualizacao')
    try:
        if os.path.exists(stamp) and time.time() - os.path.getmtime(stamp) < 86400: return
        SERVER['mod'].update_check(); open(stamp, 'w').write('ok')
    except Exception as e:
        print('busca de atualização:', e)

def wait_ready(timeout=120):
    t0 = time.time()
    while time.time() - t0 < timeout:
        if running(): return True
        time.sleep(0.3)
    return False

LOADING = '''<html><body style="margin:0;height:100vh;display:grid;place-items:center;background:#E3E6EB;
font-family:Segoe UI,Inter,sans-serif;color:#1B1F27"><div style="text-align:center">
<div style="font-size:34px;font-weight:800;letter-spacing:-.5px">Corte<span style="color:#2F5BEA">.</span></div>
<div style="margin-top:10px;color:#5B6270">Abrindo…</div></div></body></html>'''

def set_icon(title):
    """Coloca o ícone do Corte. na janela (sem isso o Windows mostra o do Python)."""
    if os.name != 'nt' or not os.path.exists(ICON): return
    import ctypes
    u = ctypes.windll.user32
    for _ in range(40):
        hwnd = u.FindWindowW(None, title)
        if hwnd: break
        time.sleep(0.25)
    else:
        return
    for size, which in ((16, 0), (32, 1)):
        h = u.LoadImageW(None, ICON, 1, size, size, 0x10)
        if h: u.SendMessageW(hwnd, 0x80, which, h)

def busy():
    try:
        return any(j.get('status') == 'running' for j in SERVER['mod'].JOBS.values())
    except Exception:
        return False

def open_window():
    try:
        import webview
    except ImportError:
        return open_edge()
    win = webview.create_window('Corte.', html=LOADING, width=1440, height=900, min_size=(1100, 700),
                                background_color='#E3E6EB', text_select=True)
    def closing():
        if busy():
            return win.create_confirmation_dialog('Corte.', 'Ainda tem um trabalho rodando (prévia ou exportação). Fechar mesmo assim?')
        return True
    win.events.closing += closing
    def after():
        threading.Thread(target=set_icon, args=('Corte.',), daemon=True).start()
        if wait_ready(): win.load_url(URL)
        else: win.load_html(LOADING.replace('Abrindo…', 'Não consegui abrir. Veja o arquivo dados\\corte.log.'))
    webview.start(after, private_mode=False, storage_path=os.path.join(DATA, 'janela'))
    return True

def open_edge():
    """Sem o componente de janela: usa o Edge em modo app (também fica sem barra de endereço)."""
    wait_ready()
    cands = [os.path.expandvars(r'%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe'),
             os.path.expandvars(r'%ProgramFiles%\Microsoft\Edge\Application\msedge.exe')]
    exe = next((c for c in cands if os.path.exists(c)), None)
    if exe:
        subprocess.Popen([exe, f'--app={URL}', '--user-data-dir=' + os.path.join(DATA, 'janela-edge'), '--window-size=1440,900'])
    else:
        import webbrowser; webbrowser.open(URL)
    return False  # o servidor continua rodando

if __name__ == '__main__':
    if os.environ.pop('CORTE_ESPERAR', None):  # reinício: espera a janela antiga fechar
        for _ in range(60):
            if not running(): break
            time.sleep(0.5)
    if running():  # já está aberto: só abre outra janela
        open_window()
        sys.exit(0)
    th = threading.Thread(target=start_server, daemon=True); th.start()
    if open_window():  # janela fechada: cópia de segurança no Drive e encerra
        try:
            if 'mod' in SERVER: print('cópias no Drive:', SERVER['mod'].backup_all())
        except Exception as e:
            print('cópia no Drive:', e)
        if 'srv' in SERVER: SERVER['srv'].should_exit = True
        time.sleep(0.5); os._exit(0)
    th.join()
