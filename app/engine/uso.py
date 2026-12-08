"""Uso do Claude em PORCENTAGEM, igual o Claude mostra (claude.ai → Configurações → Uso, ou /usage).

Regras do plano:
- janela de 5 horas: começa na primeira mensagem feita fora de uma janela ativa e dura 5h;
- semana: reinicia num dia e hora fixos da sua conta.

De onde vêm os números:
1. os pedidos do próprio Corte. (conta exata em tokens);
2. o histórico do Claude Code neste PC (~/.claude/projects): acha sozinho a hora em que a janela começou;
3. "Acertar com a sua conta": você copia a % e a hora de reinício; cobre o chat no claude.ai/celular;
4. o aviso de limite do próprio Claude ("limite atingido · libera às 15:00").
Por dentro tudo é token; na tela é sempre %. Quantos tokens valem 1% é aprendido a cada acerto.
"""
import glob, json, os, re, threading, time
from datetime import datetime, timedelta

WINDOW = 5 * 3600
_LOCK = threading.Lock()
DEFAULTS = {'stop_5h_pct': 90, 'stop_week_pct': 85, 'week_reset_day': 0, 'week_reset_time': '09:00',
            'tpp_5h': 2000, 'tpp_week': 20000, 'calibration': None, 'read_claude_code': True,
            'confirm_estimate': True, 'queue_one_by_one': True, 'queue_wait_window': True}

def tokens_of(u):
    """Tokens que contam para o limite. Leitura de cache conta 10%, que é como ela pesa no custo."""
    return int((u.get('input_tokens') or 0) + (u.get('cache_creation_input_tokens') or 0) + (u.get('output_tokens') or 0)
               + 0.1 * (u.get('cache_read_input_tokens') or 0))

def estimate(prompt_chars, out_tokens=1500, images=0):
    """Estimativa antes do pedido: ~3,5 caracteres por token em português, ~1.600 por imagem."""
    return int(prompt_chars / 3.5) + images * 1600 + out_tokens + 300

# ---------------------------------------------------------------- histórico do Claude Code neste PC
_CC = {}
def claude_code_dirs():
    base = os.environ.get('CLAUDE_CONFIG_DIR') or os.path.join(os.path.expanduser('~'), '.claude')
    return [os.path.join(base, 'projects')]

def _iso(ts):
    try: return datetime.fromisoformat(ts.replace('Z', '+00:00')).timestamp()
    except Exception: return None

def claude_code_events(since):
    """Mensagens do Claude Code dos últimos dias: [(t, tokens)]. O Corte. chama o Claude sem
    guardar sessão, então os pedidos dele não aparecem aqui (não conta duas vezes)."""
    out, seen = [], set()
    for d in claude_code_dirs():
        for f in glob.glob(os.path.join(d, '**', '*.jsonl'), recursive=True):
            try:
                st = os.stat(f)
                if st.st_mtime < since: continue
                key = (st.st_mtime, st.st_size)
                if _CC.get(f, (None,))[0] != key:
                    ev = []
                    with open(f, encoding='utf-8', errors='ignore') as fh:
                        for line in fh:
                            if '"usage"' not in line: continue
                            try: r = json.loads(line)
                            except Exception: continue
                            m = r.get('message') or {}; u = m.get('usage') if isinstance(m, dict) else None
                            t = _iso(r.get('timestamp') or '')
                            if u and t: ev.append((t, tokens_of(u), m.get('id') or r.get('requestId') or r.get('uuid')))
                    _CC[f] = (key, ev)
                for t, tok, mid in _CC[f][1]:
                    if t >= since and (mid is None or mid not in seen):
                        if mid: seen.add(mid)
                        out.append((t, tok))
            except OSError:
                continue
    return out

# ---------------------------------------------------------------- aviso de limite do Claude
def parse_limit(text, now=None):
    """Lê o aviso de limite e devolve (quando_libera, 'janela'|'semana') ou None."""
    if not text: return None
    now = now or time.time(); low = text.lower()
    if not re.search(r'usage limit|limite de uso|hit your limit|limit reached|limit will reset|5-hour limit|weekly limit|session limit|limite (?:da|de) (?:sess|semana|janela)', low): return None
    which = 'semana' if re.search(r'week|semana', low) else 'janela'
    m = re.search(r'\|\s*(\d{10})\b', text)  # formato antigo: "...limit reached|1765213200"
    if m: return float(m[1]), which
    m = re.search(r'(?:resets?|reinicia|libera)\D{0,12}?(\d{1,2})(?::(\d{2}))?\s*(am|pm)?', low)
    if not m: return (now + 3600, which)  # sem hora: tenta de novo em 1h
    h, mi, ap = int(m[1]), int(m[2] or 0), m[3]
    if ap == 'pm' and h < 12: h += 12
    if ap == 'am' and h == 12: h = 0
    d = datetime.fromtimestamp(now).replace(hour=h % 24, minute=mi, second=0, microsecond=0)
    days = ['mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun']; dpt = ['seg', 'ter', 'qua', 'qui', 'sex', 'sáb', 'dom']
    wd = next((k for k in range(7) if re.search(r'\b(' + days[k] + '|' + dpt[k] + r')', low)), None)
    if wd is not None:
        d += timedelta(days=(wd - d.weekday()) % 7)
    if d.timestamp() <= now: d += timedelta(days=7 if wd is not None else 1)
    return d.timestamp(), which

class Usage:
    def __init__(self, path):
        self.path = path

    def _load(self):
        out = []
        try:
            with open(self.path, encoding='utf-8') as f:
                for line in f:
                    try: out.append(json.loads(line))
                    except Exception: pass
        except FileNotFoundError:
            pass
        return out

    def _append(self, rec):
        with _LOCK:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            with open(self.path, 'a', encoding='utf-8') as f:
                f.write(json.dumps(rec, ensure_ascii=False) + '\n')
        return rec

    def record(self, kind, project, usage, cost=None, now=None):
        rec = {'t': now or time.time(), 'kind': kind, 'project': project, 'tokens': tokens_of(usage), 'usage': usage}
        if cost is not None: rec['cost'] = cost
        return self._append(rec)

    def block(self, until, which, now=None):
        """O Claude avisou que o limite acabou: até `until` está 100%."""
        return self._append({'t': now or time.time(), 'kind': 'bloqueio', 'until': until, 'which': which, 'tokens': 0})

    @staticmethod
    def week_start(now, day, hhmm):
        h, m = (int(x) for x in (hhmm or '09:00').split(':')[:2])
        d = datetime.fromtimestamp(now)
        anchor = (d - timedelta(days=(d.weekday() - day) % 7)).replace(hour=h, minute=m, second=0, microsecond=0)
        if anchor > d: anchor -= timedelta(days=7)
        return anchor.timestamp()

    def _events(self, cfg, now):
        """Tudo que gastou da conta: [(t, tokens, do_corte)]."""
        recs = [r for r in self._load() if r.get('kind') != 'bloqueio' and r['t'] <= now]
        ev = [(r['t'], r['tokens'], True) for r in recs]
        if cfg.get('read_claude_code', True):
            ev += [(t, tok, False) for t, tok in claude_code_events(now - 8 * 86400) if t <= now]
        return sorted(ev)

    @staticmethod
    def _window(ev, now, cal):
        """Início da janela ativa: a primeira mensagem fora de uma janela, como o Claude faz.
        Um acerto com a conta ("reinicia às 15:00") manda sobre o que o PC enxerga."""
        if cal and cal.get('s_reset') and cal['s_reset'] - WINDOW <= now < cal['s_reset']:
            return cal['s_reset'] - WINDOW
        start = None
        if cal and cal.get('s_reset') and cal['s_reset'] <= now: ev = [e for e in ev if e[0] >= cal['s_reset']]
        for t, _, _ in ev:
            if start is None or t >= start + WINDOW: start = t
        return start if start is not None and now < start + WINDOW else None

    def status(self, cfg, now=None):
        now = now or time.time(); cfg = {**DEFAULTS, **(cfg or {})}
        cal = cfg.get('calibration') or None
        tpp5, tppw = max(50.0, float(cfg['tpp_5h'])), max(500.0, float(cfg['tpp_week']))
        ev = self._events(cfg, now)
        # janela
        ws = self._window(ev, now, cal)
        win = {'active': ws is not None, 'start': ws, 'resets': ws + WINDOW if ws else None,
               'pct': 0.0, 'corte_pct': 0.0, 'outside_pct': 0.0, 'source': None}
        if ws is not None:
            known = [e for e in ev if ws <= e[0] <= now]
            corte = sum(tok for _, tok, c in known if c) / tpp5
            pct = sum(tok for _, tok, _ in known) / tpp5
            if cal and cal.get('t') and ws <= cal['t'] <= now and cal.get('s_pct') is not None:
                k_cal = sum(tok for t, tok, _ in known if t <= cal['t']) / tpp5
                pct += max(0.0, cal['s_pct'] - k_cal)  # o que você gastou no chat até o acerto
                win['source'] = 'conta'
            else:
                win['source'] = 'claude_code' if any(not c for _, _, c in known) else 'corte'
            win.update(pct=round(min(100, pct), 1), corte_pct=round(min(100, corte), 1),
                       outside_pct=round(max(0, min(100, pct) - corte), 1))
        # semana
        wk = self.week_start(now, int(cfg['week_reset_day']), cfg['week_reset_time'])
        kw = [e for e in ev if wk <= e[0] <= now]
        wpct = sum(tok for _, tok, _ in kw) / tppw; wcorte = sum(tok for _, tok, c in kw if c) / tppw
        if cal and cal.get('t') and wk <= cal['t'] <= now and cal.get('w_pct') is not None:
            wpct += max(0.0, cal['w_pct'] - sum(tok for t, tok, _ in kw if t <= cal['t']) / tppw)
        recs = [r for r in self._load() if wk <= r['t'] <= now]
        week = {'start': wk, 'resets': wk + 7 * 86400, 'pct': round(min(100, wpct), 1), 'corte_pct': round(min(100, wcorte), 1),
                'outside_pct': round(max(0, min(100, wpct) - wcorte), 1),
                'edits': sum(1 for r in recs if r['kind'] == 'first'), 'adjusts': sum(1 for r in recs if r['kind'] == 'edit')}
        # aviso do Claude: manda sobre tudo
        blocked = None
        for r in self._load():
            if r.get('kind') == 'bloqueio' and r['t'] <= now < r['until']:
                blocked = {'until': r['until'], 'which': r['which']}
        if blocked:
            if blocked['which'] == 'semana': week['pct'] = 100.0
            else: win.update(active=True, pct=100.0, resets=blocked['until'], start=blocked['until'] - WINDOW, source='aviso')
        return {'window': win, 'week': week, 'blocked': blocked, 'stop_5h_pct': cfg['stop_5h_pct'],
                'stop_week_pct': cfg['stop_week_pct'], 'calibrated_at': (cal or {}).get('t'),
                'tokens_per_pct': {'janela': round(tpp5), 'semana': round(tppw)}}

    def pct_of(self, cfg, tokens):
        cfg = {**DEFAULTS, **(cfg or {})}
        return round(tokens / max(50.0, float(cfg['tpp_5h'])), 1), round(tokens / max(500.0, float(cfg['tpp_week'])), 1)

    def check(self, cfg, est, now=None):
        """Cabe um pedido de `est` tokens sem passar dos % que você definiu? (ok, motivo, quando_libera)"""
        now = now or time.time(); cfg = {**DEFAULTS, **(cfg or {})}
        s = self.status(cfg, now); w, k = s['window'], s['week']
        e5, ew = self.pct_of(cfg, est)
        if s['blocked']:
            return False, 'limite da semana' if s['blocked']['which'] == 'semana' else 'limite da janela de 5 horas', s['blocked']['until']
        if k['pct'] + ew > cfg['stop_week_pct']:
            return False, f"limite da semana ({cfg['stop_week_pct']}%)", k['resets']
        if w['active'] and w['pct'] + e5 > cfg['stop_5h_pct']:
            return False, f"limite da janela de 5 horas ({cfg['stop_5h_pct']}%)", w['resets']
        if not w['active'] and e5 > cfg['stop_5h_pct']:
            return False, 'pedido maior que a janela de 5 horas', None
        return True, '', None

    def calibrate(self, cfg, s_pct=None, s_reset=None, w_pct=None, w_day=None, w_time=None, now=None):
        """Você copiou da sua conta: '% usado' e 'reinicia às'. Devolve as configurações novas.
        Se já houve um acerto nesta mesma janela, aprende quantos tokens valem 1%."""
        now = now or time.time(); cfg = {**DEFAULTS, **(cfg or {})}
        old = cfg.get('calibration') or {}
        new = {'t': now, 's_pct': s_pct, 's_reset': s_reset, 'w_pct': w_pct}
        upd = {}
        if old.get('t') and s_pct is not None and old.get('s_pct') is not None and old.get('s_reset') == s_reset:
            dk = sum(tok for t, tok, _ in self._events(cfg, now) if old['t'] < t <= now)
            dp = s_pct - old['s_pct']
            if dp >= 3 and dk > 0:  # mistura com o que já sabia, para não pular demais
                upd['tpp_5h'] = round(0.5 * float(cfg['tpp_5h']) + 0.5 * dk / dp)
        if w_day is not None: upd['week_reset_day'] = int(w_day)
        if w_time and re.fullmatch(r'\d{1,2}:\d{2}', w_time): upd['week_reset_time'] = w_time
        upd['calibration'] = new
        return upd
