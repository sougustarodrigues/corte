"""Conversa com o Claude: pelo Claude Code (seu plano), pela API ou no modo manual."""
import json, os, re, shutil, subprocess, urllib.request

def extract_json(text):
    text = text.strip()
    m = re.search(r'```(?:json)?\s*(\{.*\})\s*```', text, re.S)
    if m:
        text = m.group(1)
    a, b = text.find('{'), text.rfind('}')
    if a < 0 or b < 0:
        raise ValueError('A resposta não tem um JSON.')
    return json.loads(text[a:b + 1])

def find_claude():
    """Acha o Claude Code mesmo fora do PATH (instalação nativa do Windows fica em ~/.local/bin)."""
    exe = shutil.which('claude')
    if exe: return exe
    home = os.path.expanduser('~')
    cands = [os.path.join(home, '.local', 'bin', 'claude.exe'), os.path.join(home, '.local', 'bin', 'claude'),
             os.path.join(os.environ.get('APPDATA', ''), 'npm', 'claude.cmd'),
             os.path.join(home, '.claude', 'local', 'claude')]
    return next((c for c in cands if c and os.path.isfile(c)), None)

def claude_cli_available():
    return find_claude() is not None

def claude_version():
    exe = find_claude()
    if not exe: return None
    try:
        p = subprocess.run([exe, '--version'], capture_output=True, text=True, timeout=20,
                           creationflags=0x08000000 if os.name == 'nt' else 0)
        return (p.stdout or '').strip().split(' ')[0] or None
    except Exception:
        return None

LAST_USAGE = {}

SYSTEM = ('Você é o editor de vídeo do app Corte. Responda somente com o JSON pedido, sem texto antes ou depois, '
          'sem explicações. Seja econômico.')

def _cli_args(exe, settings, image, workdir):
    args = [exe, '-p', '--output-format', 'json', '--system-prompt', SYSTEM, '--strict-mcp-config',
            '--disable-slash-commands', '--no-session-persistence']
    if settings.get('cli_model'): args += ['--model', settings['cli_model']]
    if image:
        args += ['--tools', 'Read', '--allowedTools', 'Read', '--add-dir', os.path.dirname(image), '--max-turns', '3']
    else:
        args += ['--tools', '', '--max-turns', '1']
    return args

def ask(prompt, settings, timeout=600, image=None, workdir=None):
    """Devolve o texto da resposta, ou None no modo manual. O uso fica em LAST_USAGE['usage'].
    image: caminho de uma imagem (folha de quadros) que o Claude deve olhar."""
    LAST_USAGE.clear()
    mode = settings.get('ai_mode', 'auto')
    if mode == 'auto':
        mode = 'cli' if claude_cli_available() else ('api' if settings.get('api_key') else 'manual')
    if mode == 'manual':
        return None
    if mode == 'cli':
        exe = find_claude()
        if not exe:
            raise RuntimeError('Não encontrei o Claude Code neste computador. Instale ou troque o modo em Configurações.')
        if image:
            prompt = f'Primeiro leia a imagem {image} (quadros do vídeo, em ordem, da esquerda para a direita).\n\n' + prompt
        run = lambda a: subprocess.run(a, input=prompt, capture_output=True, text=True, encoding='utf-8', errors='ignore',
                                       timeout=timeout, cwd=workdir, creationflags=0x08000000 if os.name == 'nt' else 0)
        p = run(_cli_args(exe, settings, image, workdir))
        if p.returncode != 0 and re.search(r'unknown option|unrecognized', (p.stderr or ''), re.I):
            p = run([exe, '-p', '--output-format', 'json'])  # Claude Code antigo: chamada simples
        if p.returncode != 0:
            try:
                d = json.loads(p.stdout); msg = str(d.get('result') or d.get('error') or p.stdout)
            except Exception:
                msg = (p.stderr or '') + ' ' + (p.stdout or '')
            raise RuntimeError('O Claude Code respondeu com erro: ' + msg.strip()[-400:])
        try:
            data = json.loads(p.stdout)
        except Exception:
            LAST_USAGE['usage'] = {'input_tokens': len(prompt) // 4, 'output_tokens': len(p.stdout) // 4}
            return p.stdout
        LAST_USAGE['usage'] = data.get('usage') or {'input_tokens': len(prompt) // 4}
        LAST_USAGE['cost'] = data.get('total_cost_usd')
        if data.get('is_error'):
            raise RuntimeError('O Claude Code respondeu com erro: ' + str(data.get('result'))[:400])
        return data.get('result', '')
    if mode == 'api':
        key = settings.get('api_key')
        if not key:
            raise RuntimeError('Falta a chave da API em Configurações.')
        content = [{'type': 'text', 'text': prompt}]
        if image and os.path.isfile(image):
            import base64
            with open(image, 'rb') as f:
                content.insert(0, {'type': 'image', 'source': {'type': 'base64', 'media_type': 'image/jpeg',
                                                               'data': base64.b64encode(f.read()).decode()}})
        body = json.dumps({'model': settings.get('model', 'claude-sonnet-5-5'), 'max_tokens': 12000, 'system': SYSTEM,
                           'messages': [{'role': 'user', 'content': content}]}).encode()
        req = urllib.request.Request('https://api.anthropic.com/v1/messages', data=body, headers={
            'x-api-key': key, 'anthropic-version': '2023-06-01', 'content-type': 'application/json'})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = json.loads(r.read())
        LAST_USAGE['usage'] = data.get('usage') or {}
        return ''.join(c.get('text', '') for c in data.get('content', []))
    raise RuntimeError('Modo de IA desconhecido: ' + mode)
