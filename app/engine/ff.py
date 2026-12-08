"""Localiza o FFmpeg e oferece utilitarios simples."""
import os, re, shutil, subprocess, json

_FF = None

def ffmpeg():
    global _FF
    if _FF:
        return _FF
    env = os.environ.get('CORTE_FFMPEG')
    if env and os.path.exists(env):
        _FF = env
    elif shutil.which('ffmpeg'):
        _FF = shutil.which('ffmpeg')
    else:
        import imageio_ffmpeg  # traz um ffmpeg pronto (Windows/Mac/Linux)
        _FF = imageio_ffmpeg.get_ffmpeg_exe()
    return _FF

NOWIN = 0x08000000 if os.name == 'nt' else 0  # nao abrir janela preta no Windows

_VER = None
def version():
    """Versao principal do ffmpeg (ex.: 6, 7, 9)."""
    global _VER
    if _VER is None:
        try:
            out = subprocess.run([ffmpeg(), '-hide_banner', '-version'], capture_output=True, text=True,
                                 encoding='utf-8', errors='ignore', creationflags=NOWIN).stdout
            m = re.search(r'version\s+n?(\d+)\.', out)
            _VER = int(m[1]) if m else 7
        except Exception:
            _VER = 7
    return _VER

def filter_file(path):
    """Le o filtro de um arquivo. O ffmpeg 7+ usa -/filter_complex; o 9 removeu o -filter_complex_script."""
    return ['-/filter_complex', path] if version() >= 7 else ['-filter_complex_script', path]

def run(args, cwd=None, check=True, **kw):
    return subprocess.run([ffmpeg(), '-hide_banner', '-v', 'error', '-y'] + args, cwd=cwd, check=check,
                          creationflags=NOWIN, **kw)

def popen(args, cwd=None, **kw):
    return subprocess.Popen([ffmpeg(), '-hide_banner', '-v', 'error', '-y'] + args, cwd=cwd, creationflags=NOWIN, **kw)

def probe(path):
    """Duracao, largura, altura, fps e se tem audio, lendo a saida do ffmpeg -i."""
    p = subprocess.run([ffmpeg(), '-hide_banner', '-i', path], capture_output=True, text=True,
                       encoding='utf-8', errors='ignore', creationflags=NOWIN)
    txt = p.stderr
    info = {'dur': 0.0, 'w': 0, 'h': 0, 'fps': 30.0, 'audio': False, 'rotate': 0}
    m = re.search(r'Duration: (\d+):(\d+):(\d+\.\d+)', txt)
    if m:
        info['dur'] = int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3])
    m = re.search(r'Video:.*?(\d{2,5})x(\d{2,5})', txt)
    if m:
        info['w'], info['h'] = int(m[1]), int(m[2])
    m = re.search(r'(\d+(?:\.\d+)?) fps', txt)
    if m:
        info['fps'] = float(m[1])
    m = re.search(r'rotate\s*:\s*(-?\d+)', txt) or re.search(r'rotation of (-?\d+)', txt)
    if m:
        info['rotate'] = int(float(m[1])) % 360
    if info['rotate'] in (90, 270):
        info['w'], info['h'] = info['h'], info['w']
    info['audio'] = 'Audio:' in txt
    return info

def thumb(path, out, t=1.0, width=320):
    run(['-ss', f'{t:.2f}', '-i', path, '-frames:v', '1', '-vf', f'scale={width}:-2', out], check=False)
    return os.path.exists(out)

def fesc(path):
    """Escapa um caminho para usar dentro de um filtro do ffmpeg."""
    p = path.replace('\\', '/')
    return p.replace(':', r'\:').replace("'", r"\'")

def contact_sheet(path, dur, out, n=12, cols=6, width=160, t0=0.0, t1=None):
    """Uma única imagem com n quadros do vídeo (o Claude "assiste" gastando ~1 imagem só)."""
    t1 = t1 or dur
    step = max(0.1, (t1 - t0) / n)
    run(['-ss', f'{t0 + step / 2:.2f}', '-i', path, '-vf',
         f'fps=1/{step:.3f},scale={width}:-2,tile={cols}x{(n + cols - 1) // cols}:padding=4:color=white',
         '-frames:v', '1', '-q:v', '5', out], check=False)
    return os.path.exists(out)

def reframe(src, out, fmt, fast=False):
    """9:16 -> 1:1 ou 16:9: o vídeo vertical inteiro no centro, com o fundo desfocado (títulos não se perdem)."""
    W, H = {'1:1': (1080, 1080), '16:9': (1920, 1080)}[fmt]
    vf = (f'[0:v]split[a][b];[a]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},'
          f'boxblur=40:2,eq=brightness=-0.10:saturation=0.9[bg];[b]scale=-2:{H}[fg];'
          f'[bg][fg]overlay=(W-w)/2:0,format=yuv420p[v]')
    run(['-i', src, '-filter_complex', vf, '-map', '[v]', '-map', '0:a?', '-c:v', 'libx264',
         '-preset', 'veryfast', '-crf', '23' if fast else '19', '-c:a', 'copy',
         '-movflags', '+faststart', out])
    return out
