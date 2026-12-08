"""Transforma um plano de edicao (JSON) em video."""
import os, json, hashlib, wave, math
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter
from . import ff

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FONT_DIRS = [os.path.join(HERE, 'assets', 'fonts')]
SR = 48000

def hex2rgba(h, a=255):
    h = h.lstrip('#')
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), a)

# ---------------------------------------------------------------- tempo
def seg_len(seg, fps):
    return max(1, round((seg['out'] - seg['in']) * fps)) / fps

def timeline(plan):
    """Inicio de cada trecho no video final."""
    fps = plan.get('fps', 30); acc = 0.0; starts = []
    for s in plan['segments']:
        starts.append(acc); acc += seg_len(s, fps)
    return starts, acc

def src_to_out(plan, src, t, starts=None):
    if starts is None:
        starts, _ = timeline(plan)
    fps = plan.get('fps', 30)
    for k, s in enumerate(plan['segments']):
        if s.get('src', 0) == src and s['in'] - 1e-3 <= t < s['out']:
            return starts[k] + min(t - s['in'], seg_len(s, fps))
    return None

# ---------------------------------------------------------------- graficos
class Gfx:
    def __init__(self, plan, library_fonts=None):
        st = plan.get('style', {})
        self.accent = hex2rgba(st.get('accent', '#F2B33D'))
        self.cream = hex2rgba(st.get('cream', '#FFF0D6'))
        self.white = (255, 255, 255, 255)
        self.dark = hex2rgba(st.get('dark', '#140E04'))
        self.fonts = {'display': st.get('display_font', 'anton'), 'serif': st.get('serif_font', 'serif'),
                      'bold': st.get('bold_font', 'mont800'), 'semi': st.get('semi_font', 'mont600')}
        self.dirs = FONT_DIRS + ([library_fonts] if library_fonts else [])
        self._cache = {}

    def font(self, role, size):
        key = (role, size)
        if key not in self._cache:
            name = self.fonts.get(role, role)
            path = None
            for d in self.dirs:
                for ext in ('', '.ttf', '.otf'):
                    p = os.path.join(d, name + ext)
                    if os.path.isfile(p):
                        path = p; break
                if path: break
            if not path:
                path = os.path.join(FONT_DIRS[0], {'display': 'anton', 'serif': 'serif', 'bold': 'mont800', 'semi': 'mont600'}[role] + '.ttf')
            self._cache[key] = ImageFont.truetype(path, size)
        return self._cache[key]

    def color(self, name, default):
        if isinstance(name, str) and name.startswith('#') and len(name) in (4, 7):
            return hex2rgba(name)
        return {'accent': self.accent, 'white': self.white, 'cream': self.cream, 'dark': self.dark}.get(name, default)

    def stack(self, lines, size, color, scale=2.6, lh=0.86, maxw=980):
        """Títulos empilhados: linhas em caixa alta, *linha* sai grande (estilo Bloqueio sem dó)."""
        rows = []
        for ln in lines:
            big = ln.strip().startswith('*') and ln.strip().endswith('*')
            t = ln.replace('*', '').strip().upper()
            if not t: continue
            sz = int(size * (scale if big else 1)); f = self.font('bold', sz)
            while sz > 24 and self.width([(t, color)], f) > maxw:
                sz = int(sz * 0.92); f = self.font('bold', sz)
            rows.append((t, f, sz))
        if not rows: return Image.new('RGBA', (2, 2), (0, 0, 0, 0))
        pad = 40; d0 = ImageDraw.Draw(Image.new('RGBA', (1, 1)))
        w = int(max(d0.textlength(t, font=f) for t, f, _ in rows)) + pad * 2
        h = int(sum(sz * lh for _, _, sz in rows) + rows[-1][2] * (1 - lh) * 1.6) + pad * 2
        txt = Image.new('RGBA', (w, h), (0, 0, 0, 0)); d = ImageDraw.Draw(txt); y = pad
        for t, f, sz in rows:
            tw = d.textlength(t, font=f); asc, _ = f.getmetrics()
            d.text(((w - tw) / 2, y - (asc - sz * 0.74)), t, font=f, fill=color); y += sz * lh
        sh = Image.new('RGBA', (w, h), (0, 0, 0, 0))
        sh.putalpha(txt.getchannel('A').point(lambda a: int(min(255, a * 0.69))))
        sh = sh.filter(ImageFilter.GaussianBlur(16))
        out = Image.new('RGBA', (w, h), (0, 0, 0, 0)); out.alpha_composite(sh, (0, 6)); out.alpha_composite(txt)
        return out

    def parts(self, text, base):
        """'texto com *destaque*' -> [(trecho, cor)]"""
        out = []; acc = False
        for i, chunk in enumerate(text.split('*')):
            if chunk:
                out.append((chunk, self.accent if acc else base))
            acc = not acc
        return out or [(' ', base)]

    def width(self, parts, font):
        d = ImageDraw.Draw(Image.new('RGBA', (1, 1)))
        return sum(d.textlength(t, font=font) for t, _ in parts)

    def fit(self, parts, role, size, maxw=980, minsize=28):
        while size > minsize and self.width(parts, self.font(role, size)) > maxw:
            size = int(size * 0.92)
        return self.font(role, size)

    def text(self, parts, font, shadow=10, pad=40, dark=0.75):
        widths = []
        d0 = ImageDraw.Draw(Image.new('RGBA', (1, 1)))
        for t, _ in parts:
            widths.append(d0.textlength(t, font=font))
        asc, desc = font.getmetrics()
        w = int(sum(widths)) + pad * 2; h = asc + desc + pad * 2
        txt = Image.new('RGBA', (w, h), (0, 0, 0, 0)); d = ImageDraw.Draw(txt); x = pad
        for (t, c), tw in zip(parts, widths):
            d.text((x, pad), t, font=font, fill=c); x += tw
        sh = Image.new('RGBA', (w, h), (0, 0, 0, 0))
        sh.putalpha(txt.getchannel('A').point(lambda a: int(min(255, a * dark))))
        sh = sh.filter(ImageFilter.GaussianBlur(shadow))
        out = Image.new('RGBA', (w, h), (0, 0, 0, 0)); out.alpha_composite(sh, (0, 6)); out.alpha_composite(txt)
        return out

    def pill(self, text, font, fill, color, padx=34, pady=16, dot=False):
        d0 = ImageDraw.Draw(Image.new('RGBA', (1, 1)))
        tw = d0.textlength(text, font=font); asc, desc = font.getmetrics()
        lead = 30 if dot else 0
        w = int(tw) + padx * 2 + lead; h = asc + desc + pady * 2
        im = Image.new('RGBA', (w + 40, h + 40), (0, 0, 0, 0))
        sh = Image.new('RGBA', im.size, (0, 0, 0, 0))
        ImageDraw.Draw(sh).rounded_rectangle((20, 26, 20 + w, 26 + h), radius=h // 2, fill=(0, 0, 0, 150))
        im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(10)))
        d = ImageDraw.Draw(im); d.rounded_rectangle((20, 20, 20 + w, 20 + h), radius=h // 2, fill=fill)
        d.text((20 + padx + lead, 20 + pady), text, font=font, fill=color)
        if dot:
            cy = 20 + h // 2; d.ellipse((20 + padx, cy - 7, 20 + padx + 14, cy + 7), fill=self.accent)
        return im

def np_img(im):
    a = np.asarray(im).astype(np.float32) / 255.0
    a[..., :3] *= a[..., 3:4]
    return a

# ---------------------------------------------------------------- elementos
def build_elements(plan, W, H, library_fonts=None):
    g = Gfx(plan, library_fonts)
    starts, total = timeline(plan)
    EL = []
    def add(im, cx, y, t0, t1, anim='up', fo=True):
        if t1 - t0 <= 0.01: return
        EL.append(dict(a=np_img(im), cx=cx, y=y, t0=t0, t1=t1, anim=anim, fo=fo))

    # degrade suave no topo e atras das legendas
    if plan.get('style', {}).get('shade', True):
        gr = np.zeros((H, W, 4), np.uint8)
        n = int(H * 0.4); gr[:n, :, 3] = ((np.clip(1 - np.arange(n) / n, 0, 1) ** 1.6) * 120).astype(np.uint8)[:, None]
        cy = plan.get('captions', {}).get('y', 1290)
        a, b = max(0, cy - 140), min(H, cy + 310)
        yy = np.arange(a, b); gr[a:b, :, 3] = np.maximum(gr[a:b, :, 3], (np.sin(np.pi * (yy - a) / max(1, b - a)) ** 2 * 70).astype(np.uint8)[:, None])
        add(Image.fromarray(gr, 'RGBA'), W // 2, 0, 0.0, total + 1, 'none', fo=False)

    for tt in plan.get('titles', []):
        t0 = float(tt['t']); t1 = t0 + float(tt.get('d', 2))
        y = int(tt.get('y', 170)); kind = tt.get('kind', 'text')
        if kind == 'hero':
            ky = y
            if tt.get('kicker'):
                add(g.text(g.parts(tt['kicker'], g.cream), g.fit(g.parts(tt['kicker'], g.cream), 'serif', 84)), W // 2, ky, t0, t1)
                y += 80
            base = g.color(tt.get('color', 'accent'), g.accent)
            p = g.parts(tt.get('text', ''), base)
            strong = base == g.white
            add(g.text(p, g.fit(p, 'display', int(tt.get('size', 230))), shadow=18 if strong else 10, dark=1.6 if strong else 0.75),
                W // 2, y, t0 + 0.06, t1, 'pop')
        elif kind == 'text':
            role = {'serif': 'serif', 'bold': 'bold', 'display': 'display'}.get(tt.get('font', 'serif'), 'serif')
            base = g.color(tt.get('color', 'cream' if role == 'serif' else 'white'), g.cream)
            p = g.parts(tt.get('text', ''), base)
            size = int(tt.get('size', {'serif': 80, 'bold': 58, 'display': 160}[role]))
            add(g.text(p, g.fit(p, role, size)), W // 2, y, t0, t1, tt.get('anim', 'up'))
        elif kind == 'pilha':
            lines = tt.get('lines') or str(tt.get('text', '')).split('\n')
            col = g.color(tt.get('color', '#F4D4AC'), hex2rgba('#F4D4AC'))
            add(g.stack(lines, int(tt.get('size', 90)), col, float(tt.get('scale', 2.6))), W // 2, y, t0, t1, tt.get('anim', 'up'))
        elif kind == 'list':
            for k, it in enumerate(tt.get('items', [])):
                p = g.parts(it.get('text', ''), g.white)
                at = float(it.get('at', t0 + k * 0.4))
                add(g.text(p, g.fit(p, 'bold', 58)), W // 2, y + k * 96, max(t0, at - 0.12), t1, 'left')
        elif kind == 'pills':
            items = tt.get('items', []); n = max(1, len(items))
            size = 84
            while size > 40:
                f = g.font('display', size)
                if sum(g.width([(it.get('text', ''), g.dark)], f) + 108 for it in items) < W - 80: break
                size -= 6
            f = g.font('display', size)
            ims = [g.pill(it.get('text', ''), f, g.accent, g.dark) for it in items]
            tot = sum(im.width - 40 for im in ims) + 24 * (n - 1); x = (W - tot) // 2
            for it, im in zip(items, ims):
                at = float(it.get('at', t0))
                add(im, x + (im.width - 40) // 2, y, max(t0, at - 0.05), t1, 'pop'); x += im.width - 40 + 24
            if tt.get('caption'):
                add(g.text(g.parts(tt['caption'], g.cream), g.font('serif', 72)), W // 2, y + 170, t0, t1)
        elif kind == 'cta':
            f = g.font('display', 96)
            while f.size > 50 and g.width([(tt.get('text', ''), g.dark)], f) > W - 200:
                f = g.font('display', f.size - 6)
            add(g.pill(tt.get('text', ''), f, g.accent, g.dark, 44, 18), W // 2, y, t0, t1, 'pop')
            if tt.get('sub'):
                p = g.parts(tt['sub'], g.cream)
                add(g.text(p, g.fit(p, 'serif', 72)), W // 2, y + 190, t0 + 0.4, t1)
        elif kind == 'badge':
            im = g.pill(tt.get('text', ''), g.font('semi', 30), (12, 26, 32, 210), g.cream, 26, 12, dot=True)
            add(im, 60 + im.width // 2, int(tt.get('y', 110)), t0, t1, 'fade')

    # legendas
    cap = plan.get('captions', {})
    if cap.get('on', True):
        words = []
        for w in plan.get('words', []):
            if w.get('hide'): continue
            a = src_to_out(plan, w.get('src', 0), w['s'], starts)
            if a is None: continue
            b = src_to_out(plan, w.get('src', 0), max(w['s'], w['e'] - 0.01), starts)
            words.append([a, b if b is not None else a + 0.2, w['w']])
        words.sort(key=lambda x: x[0])
        mini = cap.get('mode') == 'mini'
        if cap.get('hide_with_titles'):
            wins = [(float(x['t']), float(x['t']) + float(x.get('d', 2))) for x in plan.get('titles', []) if x.get('kind') != 'badge']
            words = [w for w in words if not any(a - 0.05 <= w[0] <= b for a, b in wins)]
        per = int(cap.get('words', 3)); f = g.font('semi' if mini else 'bold', int(cap.get('size', 40 if mini else 66)))
        clean = lambda t: t.strip('.,;')
        tx = (lambda t: t.upper()) if cap.get('upper') else (lambda t: t)
        chunks, cur = [], []
        for w in words:
            cur.append(w)
            txt = ' '.join(tx(clean(x[2])) for x in cur)
            if len(cur) == per or w[2][-1:] in '.,?!:' or g.width([(txt, g.white)], f) > W - 220:
                chunks.append(cur); cur = []
        if cur: chunks.append(cur)
        cy = int(cap.get('y', 1180 if mini else 1290))
        for ci, ch in enumerate(chunks):
            t_end = ch[-1][1] + 0.12
            if ci + 1 < len(chunks):
                nxt = chunks[ci + 1][0][0]
                t_end = nxt if nxt - ch[-1][1] < 0.5 else min(t_end, nxt)
            for k, w in enumerate(ch):
                parts = [(tx(clean(x[2])) + (' ' if j < len(ch) - 1 else ''), g.accent if (j == k and not mini) else g.white) for j, x in enumerate(ch)]
                t0 = w[0] if k else w[0] - 0.04
                t1 = ch[k + 1][0] if k + 1 < len(ch) else t_end
                add(g.text(parts, f, shadow=8, pad=30, dark=1.2), W // 2, cy, t0, t1, 'cap' if k == 0 else 'none', fo=(k == len(ch) - 1))
    return EL, total

def ease(x):
    return 1 - (1 - min(max(x, 0), 1)) ** 3

class Compositor:
    def __init__(self, EL, W, H, total, scale=1.0):
        self.W, self.H, self.total, self.s = int(W * scale) // 2 * 2, int(H * scale) // 2 * 2, total, scale
        self.EL = []
        for e in EL:
            a = e['a']
            if scale != 1.0:
                h, w = a.shape[:2]
                im = Image.fromarray((a * 255).astype(np.uint8), 'RGBA').resize((max(1, int(w * scale)), max(1, int(h * scale))), Image.BILINEAR)
                a = np.asarray(im).astype(np.float32) / 255
            self.EL.append(dict(e, a=a, cx=e['cx'] * scale, y=e['y'] * scale))
        self.prev_key = None; self.prev = None

    def state(self, e, t):
        p_in = ease((t - e['t0']) / 0.22); p_out = min(1, (e['t1'] - t) / 0.15)
        if e['anim'] == 'none': p_in = 1.0
        if e['anim'] == 'cap': p_in = ease((t - e['t0']) / 0.12)
        if not e['fo'] or e['t1'] >= self.total - 0.01: p_out = 1.0
        return p_in, p_in * p_out

    def frame(self, t):
        act = []
        for i, e in enumerate(self.EL):
            if e['t0'] <= t < e['t1']:
                p_in, al = self.state(e, t)
                act.append((i, round(p_in, 2), round(al, 2)))
        key = tuple(act)
        if key == self.prev_key:
            return self.prev
        can = np.zeros((self.H, self.W, 4), np.float32)
        for i, p_in, alpha in act:
            e = self.EL[i]; a = e['a']; h, w = a.shape[:2]; dx = dy = 0
            if e['anim'] in ('up', 'pop', 'cap'): dy = int((1 - p_in) * (40 if e['anim'] != 'cap' else 18) * self.s)
            if e['anim'] == 'left': dx = int(-(1 - p_in) * 80 * self.s)
            x0 = int(e['cx'] - w / 2) + dx; y0 = int(e['y']) + dy
            if e['anim'] == 'pop' and p_in < 1:
                sc = 0.86 + 0.14 * p_in
                im = Image.fromarray((a * 255).astype(np.uint8), 'RGBA').resize((max(1, int(w * sc)), max(1, int(h * sc))), Image.BILINEAR)
                a2 = np.asarray(im).astype(np.float32) / 255; h2, w2 = a2.shape[:2]
                x0 += (w - w2) // 2; y0 += (h - h2) // 2; a, h, w = a2, h2, w2
            xa, ya = max(0, x0), max(0, y0); xb, yb = min(self.W, x0 + w), min(self.H, y0 + h)
            if xa >= xb or ya >= yb: continue
            src = a[ya - y0:yb - y0, xa - x0:xb - x0] * alpha
            dst = can[ya:yb, xa:xb]; dst *= (1 - src[..., 3:4]); dst += src
        out = (np.clip(can, 0, 1) * 255).astype(np.uint8).tobytes()
        self.prev_key, self.prev = key, out
        return out

# ---------------------------------------------------------------- audio
def onepole(x, alpha):
    """Passa-baixa simples (alpha fixo ou por amostra)."""
    y = np.empty_like(x); acc = 0.0
    al = np.broadcast_to(alpha, x.shape)
    for i in range(len(x)):
        acc += al[i] * (x[i] - acc); y[i] = acc
    return y

def synth_music(total, mood='calm'):
    n = int((total + 1) * SR); t = np.arange(n) / SR
    chords = [[110, 164.8, 220, 261.6], [87.3, 130.8, 174.6, 220], [130.8, 196, 261.6, 329.6], [98, 146.8, 196, 246.9]]
    mus = np.zeros(n); L = 4.0
    for c in range(int(total / L) + 2):
        a, b = int(c * L * SR), min(n, int((c * L + L + 1.5) * SR))
        if a >= n: break
        tt = t[a:b] - c * L
        env = np.minimum(1, tt / 1.2) * np.clip((L + 1.5 - tt) / 1.5, 0, 1)
        for f in chords[c % 4]:
            for det in (0.997, 1.003):
                mus[a:b] += env * (np.sin(2 * np.pi * f * det * tt) + 0.25 * np.sin(4 * np.pi * f * det * tt)) * 0.05
    beat = 60 / 72
    for k in range(int(total / beat)):
        a = int(k * beat * SR); m = min(n - a, int(0.5 * SR)); tt = np.arange(m) / SR
        mus[a:a + m] += 0.12 * np.sin(2 * np.pi * 50 * tt) * np.exp(-tt * 9)
    # passa-baixa vetorizado por blocos (rapido o bastante)
    k = np.exp(-np.arange(200) / 12.0); k /= k.sum()
    return np.convolve(mus, k, mode='same')

def synth_sfx(kind, rng):
    if kind == 'whoosh':
        m = int(0.55 * SR); tt = np.arange(m) / SR; env = np.sin(np.pi * tt / 0.55) ** 2
        return onepole(rng.standard_normal(m), 0.02 + 0.25 * env) * env * 0.5
    if kind == 'boom':
        m = int(1.4 * SR); tt = np.arange(m) / SR; f = 60 * np.exp(-tt * 1.5) + 32
        return 0.7 * np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-tt * 3.2)
    if kind == 'hit':
        m = int(0.6 * SR); tt = np.arange(m) / SR
        return 0.45 * np.sin(2 * np.pi * np.cumsum(90 * np.exp(-tt * 6) + 45) / SR) * np.exp(-tt * 7) + 0.08 * rng.standard_normal(m) * np.exp(-tt * 40)
    if kind == 'riser':
        m = int(1.0 * SR); tt = np.arange(m) / SR; env = (tt / 1.0) ** 2
        return onepole(rng.standard_normal(m), 0.01 + 0.3 * env) * env * 0.4
    if kind == 'ding':
        m = int(0.8 * SR); tt = np.arange(m) / SR
        return 0.2 * (np.sin(2 * np.pi * 1318 * tt) + 0.5 * np.sin(2 * np.pi * 1976 * tt)) * np.exp(-tt * 6)
    m = int(0.09 * SR); tt = np.arange(m) / SR  # pop
    return 0.22 * np.sin(2 * np.pi * (700 + 900 * np.exp(-tt * 60)) * tt) * np.exp(-tt * 45)

def decode_audio(path, dur=None):
    args = ['-i', path] + (['-t', f'{dur:.3f}'] if dur else []) + ['-ac', '1', '-ar', str(SR), '-f', 'f32le', '-']
    p = ff.run(args, capture_output=True, check=False)
    return np.frombuffer(p.stdout, np.float32).astype(np.float64)

def write_wav(path, y):
    y = np.clip(y, -1, 1); st = (np.stack([y, y], 1) * 32000).astype(np.int16)
    with wave.open(path, 'wb') as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes(st.tobytes())

def sfx_track(plan, total, sfx_dir):
    n = int((total + 1) * SR); y = np.zeros(n); rng = np.random.default_rng(3)
    for s in plan.get('sfx', []):
        if s.get('file') and sfx_dir and os.path.exists(os.path.join(sfx_dir, s['file'])):
            sig = decode_audio(os.path.join(sfx_dir, s['file']), 4.0) * 0.8
        else:
            sig = synth_sfx(s.get('kind', 'pop'), rng)
        sig = sig * float(s.get('gain', 1.0))
        a = int(max(0, float(s['t'])) * SR); m = min(len(sig), n - a)
        if m > 0: y[a:a + m] += sig[:m]
    return y

# ---------------------------------------------------------------- video
def crop_filter(info, zoom, W, H, fy=0.46):
    sw, sh = info['w'], info['h']; r = W / H
    if sw / sh > r: ch, cw = sh, sh * r
    else: cw, ch = sw, sw / r
    cw, ch = int(cw / zoom) // 2 * 2, int(ch / zoom) // 2 * 2
    x = (sw - cw) // 2
    y = int(min(max(0, fy * sh - ch * 0.46), sh - ch)) // 2 * 2
    return f'crop={cw}:{ch}:{x}:{y},scale={W}:{H}:flags=lanczos,setsar=1'

GRADES = {
    'cinema': ('eq=contrast=1.10:brightness=-0.035:saturation=0.86:gamma=0.96,'
               'colorbalance=rs=-0.05:bs=0.07:rm=0.02:bm=-0.01:rh=0.07:gh=0.02:bh=-0.06,'
               'curves=all=0/0.03 0.25/0.21 0.75/0.79 1/0.97,vignette=angle=PI/4.6'),
    'quente': 'eq=contrast=1.06:saturation=1.05,colorbalance=rm=0.05:bm=-0.04:rh=0.06:bh=-0.05,vignette=angle=PI/5',
    'frio': 'eq=contrast=1.06:saturation=0.9,colorbalance=rs=-0.04:bs=0.06:rh=-0.02:bh=0.03,vignette=angle=PI/5',
    'pb': 'hue=s=0,eq=contrast=1.18:brightness=-0.02,vignette=angle=PI/4.5',
    'natural': 'eq=contrast=1.03:saturation=1.02',
    'none': 'null',
}

# remoção de ruído da voz (ffmpeg afftdn: tira chiado, ventilador, ar-condicionado)
DENOISE = {'off': '', 'leve': 'afftdn=nr=8:nf=-38:tn=1', 'medio': 'afftdn=nr=14:nf=-32:tn=1',
           'forte': 'afftdn=nr=30:nf=-25:tn=1'}

def render(plan, pdir, out_path, preview=False, sources_dir=None, lib=None, progress=None, texts=True):
    """pdir: pasta do projeto (cache fica em pdir/cache). lib: dict com pastas da biblioteca."""
    lib = lib or {}
    say = progress or (lambda p, m: None)
    fps = int(plan.get('fps', 30)); W, H = int(plan.get('width', 1080)), int(plan.get('height', 1920))
    scale = 0.5 if preview else 1.0
    VW, VH = int(W * scale) // 2 * 2, int(H * scale) // 2 * 2
    cache = os.path.join(pdir, 'cache'); os.makedirs(cache, exist_ok=True)
    srcs = plan['sources']
    infos = [ff.probe(s['path']) for s in srcs]
    starts, total = timeline(plan)

    # 1) trechos do video (com cache)
    lst = []
    nseg = len(plan['segments'])
    for k, s in enumerate(plan['segments']):
        d = seg_len(s, fps); info = infos[s.get('src', 0)]
        key = hashlib.md5(json.dumps([srcs[s.get('src', 0)]['path'], s['in'], s['out'], s.get('zoom', 1), VW, VH, fps]).encode()).hexdigest()[:16]
        fn = os.path.join(cache, f'seg_{key}.mkv')
        if not os.path.exists(fn):
            vf = crop_filter(info, float(s.get('zoom', 1.0)), VW, VH, float(s.get('fy', 0.46))) + f',fps={fps}'
            af = f'aresample={SR},aformat=channel_layouts=stereo,afade=t=in:d=0.012,afade=t=out:st={max(0, d - 0.02):.3f}:d=0.02,apad,atrim=0:{d:.4f}'
            args = ['-ss', f"{s['in']:.3f}", '-i', srcs[s.get('src', 0)]['path'], '-frames:v', str(round(d * fps)), '-vf', vf]
            if info['audio']:
                args += ['-af', af]
            else:
                args += ['-f', 'lavfi', '-t', f'{d:.4f}', '-i', f'anullsrc=r={SR}:cl=stereo', '-map', '0:v', '-map', '1:a']
            args += ['-c:v', 'libx264', '-preset', 'ultrafast' if preview else 'veryfast', '-crf', '20' if preview else '14',
                     '-pix_fmt', 'yuv420p', '-c:a', 'pcm_s16le', '-ar', str(SR), '-ac', '2', fn + '.tmp.mkv']
            ff.run(args)
            os.replace(fn + '.tmp.mkv', fn)
        lst.append(fn)
        say(0.05 + 0.35 * (k + 1) / nseg, f'Cortando trechos ({k + 1}/{nseg})')
    lf = os.path.join(cache, 'concat.txt')
    with open(lf, 'w', encoding='utf-8') as f:
        f.write('\n'.join("file '" + p.replace('\\', '/').replace("'", "'\\''") + "'" for p in lst))
    base = os.path.join(cache, f'base_{"p" if preview else "f"}.mkv')
    ff.run(['-f', 'concat', '-safe', '0', '-i', lf, '-c', 'copy', base])

    # 2) B-roll (com cache)
    broll_inputs = []
    for b in plan.get('broll', []):
        path = os.path.join(lib.get('broll', ''), b['file'])
        if not os.path.exists(path): continue
        info = ff.probe(path); d = float(b['d'])
        key = hashlib.md5(json.dumps([path, b.get('in', 0), d, b.get('zoom', 1), VW, VH]).encode()).hexdigest()[:16]
        fn = os.path.join(cache, f'broll_{key}.mp4')
        if not os.path.exists(fn):
            ff.run(['-ss', f"{float(b.get('in', 0)):.3f}", '-stream_loop', '-1', '-i', path, '-t', f'{d:.3f}', '-an',
                    '-vf', crop_filter(info, float(b.get('zoom', 1.0)), VW, VH, 0.5) + f',fps={fps}',
                    '-c:v', 'libx264', '-preset', 'ultrafast', '-crf', '18', '-pix_fmt', 'yuv420p', fn])
        broll_inputs.append((fn, float(b['t']), d))
    say(0.45, 'Preparando trilha e efeitos')

    # 3) audio
    au = plan.get('audio', {})
    mus = au.get('music', 'synth')
    music_wav = os.path.join(cache, 'music.wav')
    if mus and mus != 'synth' and os.path.exists(os.path.join(lib.get('music', ''), mus)):
        m = decode_audio(os.path.join(lib['music'], mus))
        if len(m) == 0: m = np.zeros(SR)
        reps = int(math.ceil((total + 1) * SR / len(m)))
        m = np.tile(m, reps)[:int((total + 1) * SR)]
        fade = int(1.0 * SR); m[-fade:] *= np.linspace(1, 0, fade)
        write_wav(music_wav, m * 0.9)
    elif mus:
        write_wav(music_wav, synth_music(total))
    else:
        write_wav(music_wav, np.zeros(int((total + 1) * SR)))
    sfx_wav = os.path.join(cache, 'sfx.wav'); write_wav(sfx_wav, sfx_track(plan, total, lib.get('sfx')))

    # 4) camada de textos
    say(0.5, 'Desenhando títulos e legendas')
    # texts=False: só a sombra; títulos e legendas aparecem ao vivo no editor (sem renderizar de novo)
    EL, _ = build_elements(plan if texts else {**plan, 'titles': [], 'captions': {**plan.get('captions', {}), 'on': False}},
                           W, H, lib.get('fonts'))
    comp = Compositor(EL, W, H, total, scale)

    col = plan.get('color', {})
    grade = GRADES.get(col.get('grade', 'cinema'), 'null')
    chain = []
    cur = '[0:v]'
    inputs = ['-i', base, '-f', 'rawvideo', '-pix_fmt', 'rgba', '-s', f'{VW}x{VH}', '-r', str(fps), '-i', 'pipe:0',
              '-i', music_wav, '-i', sfx_wav]
    for i, (fn, t0, d) in enumerate(broll_inputs):
        inputs += ['-i', fn]; idx = 4 + i
        chain.append(f'[{idx}:v]setpts=PTS-STARTPTS+{t0:.3f}/TB[b{i}]')
        chain.append(f"{cur}[b{i}]overlay=enable='between(t,{t0:.3f},{t0 + d:.3f})':eof_action=pass[vb{i}]")
        cur = f'[vb{i}]'
    lut = col.get('lut')
    lut_path = os.path.join(lib.get('luts', ''), lut) if lut else None
    if lut_path and os.path.exists(lut_path):
        local = os.path.join(cache, 'look.cube')
        with open(lut_path, 'rb') as a, open(local, 'wb') as b2: b2.write(a.read())
        mix = float(col.get('lut_mix', 0.7))
        chain.append(f'{cur}split[l0][l1];[l1]lut3d=file=look.cube[l2];[l0][l2]blend=all_mode=normal:all_opacity={mix:.2f}[lt]')
        cur = '[lt]'
    noise = ',noise=alls=5:allf=t' if col.get('grain', True) and col.get('grade', 'cinema') != 'none' else ''
    chain.append(f'{cur}{grade}{noise}[g]')
    chain.append(f'[g][1:v]overlay=format=auto:shortest=1,fade=t=in:st=0:d=0.25,fade=t=out:st={max(0, total - 0.5):.2f}:d=0.5,format=yuv420p[v]')
    vlufs = float(au.get('lufs', -14)) - 1
    dn = DENOISE.get(au.get('denoise', 'off'), '')
    chain.append(f'[0:a]highpass=f=80,{dn + "," if dn else ""}equalizer=f=3200:t=q:w=1.2:g=2.5,equalizer=f=250:t=q:w=1:g=-2,'
                 f'acompressor=threshold=-20dB:ratio=3:attack=8:release=120,loudnorm=I={vlufs}:TP=-1.5:LRA=8,'
                 f'volume={float(au.get("voice_vol", 1.0)):.2f},asplit[vo][key]')
    chain.append(f'[2:a]aecho=0.8:0.7:90|160:0.35|0.25,volume={float(au.get("music_vol", 0.55)):.2f}[m0]')
    chain.append('[m0][key]sidechaincompress=threshold=0.02:ratio=6:attack=30:release=500[m]')
    chain.append(f'[3:a]volume={float(au.get("sfx_vol", 0.8)):.2f}[s]')
    chain.append(f'[vo][m][s]amix=inputs=3:normalize=0:duration=first,alimiter=limit=0.9,afade=t=out:st={max(0, total - 0.5):.2f}:d=0.5[a]')
    fcs = os.path.join(cache, 'final_filter.txt')
    with open(fcs, 'w', encoding='utf-8') as f: f.write(';\n'.join(chain))
    tmp = out_path + '.tmp.mp4'
    args = inputs + ff.filter_file(fcs) + ['-map', '[v]', '-map', '[a]', '-c:v', 'libx264',
                     '-preset', 'ultrafast' if preview else 'veryfast', '-crf', '26' if preview else '19',
                     '-c:a', 'aac', '-b:a', '128k' if preview else '192k', '-movflags', '+faststart', '-t', f'{total:.3f}', tmp]
    errf = open(os.path.join(cache, 'ffmpeg_erro.txt'), 'w+', encoding='utf-8', errors='ignore')
    p = ff.popen(args, cwd=cache, stdin=__import__('subprocess').PIPE, stderr=errf)
    nfr = int(total * fps) + 1
    try:
        for i in range(nfr):
            p.stdin.write(comp.frame(i / fps))
            if i % 15 == 0: say(0.5 + 0.5 * i / nfr, 'Renderizando' if not preview else 'Gerando prévia')
        p.stdin.close()
    except BrokenPipeError:
        pass
    if p.wait() != 0:
        errf.seek(0); det = errf.read().strip().splitlines()[-4:]; errf.close()
        print('ffmpeg final:', det)
        raise RuntimeError('O ffmpeg falhou ao montar o vídeo final.' + ('\n' + '\n'.join(det) if det else ''))
    errf.close()
    os.replace(tmp, out_path)
    say(1.0, 'Pronto')
    return out_path
