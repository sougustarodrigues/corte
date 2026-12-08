/* Corte. — interface (visual Névoa). Sem frameworks: tudo roda no seu PC. */
'use strict';
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const clone = o => JSON.parse(JSON.stringify(o));
const fmt = t => { t = Math.max(0, t || 0); const m = Math.floor(t / 60), s = t - m * 60; return `${String(m).padStart(2, '0')}:${s.toFixed(1).padStart(4, '0')}`; };
const mmss = t => { t = Math.max(0, Math.round(t || 0)); return `${Math.floor(t / 60)}:${String(t % 60).padStart(2, '0')}`; };
const pctTxt = n => (Math.round((n || 0) * 10) / 10).toLocaleString('pt-BR') + '%';
const toPct = tok => (tok || 0) / Math.max(1, ((ST.usage || {}).tokens_per_pct || {}).janela || 2000);
const kTok = n => n >= 1000 ? (n / 1000).toLocaleString('pt-BR', { maximumFractionDigits: 1 }) + ' mil' : String(Math.round(n || 0));
const hm = ts => ts ? new Date(ts * 1000).toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' }) : '';
const DIAS = ['Segunda', 'Terça', 'Quarta', 'Quinta', 'Sexta', 'Sábado', 'Domingo'];
const dayhm = ts => { const d = new Date(ts * 1000); return `${DIAS[(d.getDay() + 6) % 7].slice(0, 3).toLowerCase()}, ${hm(ts)}`; };
const uid = () => Math.random().toString(16).slice(2, 10);
const APP = $('#app');
const ICON = {
  play: '<svg width="12" height="12" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M7 4v16l13-8z"/></svg>',
  pause: '<svg width="12" height="12" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M6 4h4v16H6zM14 4h4v16h-4z"/></svg>',
};

async function api(path, opt = {}) {
  const o = { method: opt.method || 'GET', headers: {} };
  if (opt.body instanceof FormData) o.body = opt.body;
  else if (opt.body !== undefined) { o.body = JSON.stringify(opt.body); o.headers['content-type'] = 'application/json'; }
  const r = await fetch(path, o);
  if (!r.ok) { let m = r.statusText; try { const j = await r.json(); m = j.detail || m; } catch (e) { } throw new Error(m); }
  return r.json();
}
function toast(msg, ms = 2800) {
  const t = document.createElement('div'); t.className = 'toast'; t.setAttribute('role', 'status'); t.textContent = msg;
  document.body.appendChild(t); setTimeout(() => t.remove(), ms);
}
function modal(html, cls = '') {
  const bg = document.createElement('div'); bg.className = 'modal-bg';
  bg.innerHTML = `<div class="modal ${cls}" role="dialog" aria-modal="true">${html}</div>`;
  document.body.appendChild(bg); return { el: bg.firstChild, close: () => bg.remove() };
}

let ST = null;
async function loadState() { ST = await api('/api/estado'); return ST; }

// ---------------------------------------------------------------- estrutura
const NAV = [['', 'Projetos'], ['modelos', 'Modelos'], ['biblioteca', 'Biblioteca'], ['marca', 'Marca'], ['config', 'Configurações']];
function usageMini(u) {
  if (!u) return '';
  const w = u.window, pct = w.active ? Math.min(100, w.pct) : 0;
  const cls = pct >= (u.stop_5h_pct || 90) ? 'full' : pct >= 70 ? 'warn' : '';
  return `<div class="mini-meter" title="Janela de 5 horas"><span>5h</span><div class="meter ${cls}"><i style="width:${pct}%"></i></div><span class="num">${w.active ? Math.round(pct) + '%' : 'livre'}</span></div>`;
}
function claudeStatus() {
  const mode = ST.settings.ai_mode;
  if (mode === 'manual') return ['Modo manual', false];
  if (mode === 'api') return ['API conectada', !!ST.settings.api_key];
  return ST.claude_cli ? ['Claude Code conectado', true] : ['Claude Code não encontrado', false];
}
function layout(active, inner) {
  const [lbl, on] = claudeStatus();
  return `<div class="shell"><nav class="nav" aria-label="Principal">
    <a class="logo" href="#/">Corte<b>.</b></a>
    ${NAV.map(([k, t]) => `<a class="it ${active === k ? 'on' : ''}" href="#/${k}" ${active === k ? 'aria-current="page"' : ''}>${t}</a>`).join('')}
    <div class="foot"><div class="row" style="gap:8px"><i class="dot ${on ? '' : 'off'}"></i><span>${esc(lbl)}</span></div>${usageMini(ST.usage)}</div>
  </nav><main class="page">${inner}</main></div>`;
}

let CURRENT = null;
async function route() {
  if (CURRENT && CURRENT.leave) CURRENT.leave(); CURRENT = null;
  document.onkeydown = null;
  const h = location.hash.replace(/^#\/?/, '').split('/');
  try {
    await loadState();
    if (h[0] === 'p' && h[1]) return await pageProject(h[1], h[2] || '');
    const pages = { '': pageHome, novo: pageNew, modelos: pageTemplates, biblioteca: pageLibrary, marca: pageBrand, config: pageSettings };
    await (pages[h[0]] || pageHome)();
  } catch (e) { APP.innerHTML = `<div class="page"><h1>Algo deu errado</h1><pre class="prompt">${esc(e.message)}</pre><a class="btn" href="#/">Voltar ao início</a></div>`; }
}
window.addEventListener('hashchange', route);
// medidor de uso da lateral: atualiza sozinho a cada 30 s (sem gastar nada do seu limite)
setInterval(async () => {
  if (document.hidden) return;
  try {
    ST.usage = await api('/api/uso');
    const el = document.querySelector('.mini-meter');
    if (el) el.outerHTML = usageMini(ST.usage);
  } catch (e) { }
}, 30000);

// ---------------------------------------------------------------- início
const STATE_TAG = {
  processando: ['Processando', 'gray'], revisao: ['Revisar falas', 'warn'], aguardando_ia: ['Esperando o Claude', 'warn'],
  renderizando: ['Gerando prévia', 'gray'], versoes: ['Escolher versão', 'warn'], editor: ['Pronto', ''], erro: ['Erro', 'bad'], na_fila: ['Na fila', 'warn'], sem_videos: ['Repor vídeos', 'warn'],
};
function greet() { const h = new Date().getHours(); return h < 12 ? 'Bom dia' : h < 18 ? 'Boa tarde' : 'Boa noite'; }
let PENDING_FILES = null;
function pageHome() {
  const P = ST.projects, T = ST.templates || [];
  const name = ST.settings.user_name || 'Gusta';
  APP.innerHTML = layout('', `
    ${ST.update ? `<div class="banner"><b>Versão ${esc(ST.update.version)} disponível</b><span class="grow"></span><button class="btn primary sm" id="upd">Atualizar</button></div>` : ''}
    <div class="row" style="align-items:baseline"><h1>${greet()}, ${esc(name)}.</h1><span class="serif" style="font-size:22px">o que vamos cortar hoje?</span></div>
    <label class="drop" id="drop" tabindex="0">
      <b style="font-size:15px;color:var(--text)">Arraste seus vídeos aqui</b>
      <span>ou clique para escolher · MP4, MOV</span>
      <input type="file" id="pick" accept="video/*" multiple hidden>
    </label>
    <div class="row"><h2>Projetos recentes</h2><span class="grow"></span><a class="btn primary" href="#/novo">Novo projeto</a></div>
    ${P.length ? `<div class="grid projs">${P.map(p => {
      const [t, c] = STATE_TAG[p.state] || [p.state, 'gray'];
      return `<a class="proj" href="#/p/${esc(p.id)}"><div class="th" style="background-image:url('/midia/projetos/${esc(p.id)}/capa')"></div>
        <div class="in"><span class="nm">${esc(p.name)}</span><div class="row" style="gap:6px"><span class="tag ${c}">${t}</span><span class="muted small">${esc((p.created || '').split(' ')[0])}</span></div></div></a>`;
    }).join('')}</div>` : '<div class="card muted">Nenhum projeto ainda. Arraste um vídeo acima para começar.</div>'}
    <div class="row"><h2>Seus modelos</h2><span class="grow"></span><a class="link" href="#/modelos">Ver todos</a></div>
    <div class="row">${T.length ? T.map(t => `<span class="chip">${esc(t.name)}</span>`).join('') : '<span class="muted">Crie um modelo a partir de um vídeo de referência.</span>'}</div>`);
  const drop = $('#drop'), pick = $('#pick');
  const go = files => { const vids = [...files].filter(f => f.type.startsWith('video/') || /\.(mov|mp4|m4v|mkv|webm)$/i.test(f.name)); if (!vids.length) return toast('Escolha um arquivo de vídeo'); PENDING_FILES = vids; location.hash = '#/novo'; };
  drop.onclick = e => { if (e.target !== pick) pick.click(); };
  drop.onkeydown = e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); pick.click(); } };
  pick.onchange = () => go(pick.files);
  drop.ondragover = e => { e.preventDefault(); drop.classList.add('over'); };
  drop.ondragleave = () => drop.classList.remove('over');
  drop.ondrop = e => { e.preventDefault(); drop.classList.remove('over'); go(e.dataTransfer.files); };
  const upd = $('#upd'); if (upd) upd.onclick = doUpdate;
}
async function doUpdate() {
  const m = modal(`<h2>Atualizando</h2><p class="muted">Baixando a nova versão do GitHub…</p><div class="progress"><i style="width:40%"></i></div>`);
  try { await api('/api/atualizar', { method: 'POST' }); m.el.innerHTML = '<h2>Atualizado</h2><p>Seus projetos continuam onde estavam. Reabra o Corte. para usar a nova versão.</p><div class="row"><button class="btn" id="ok">Depois</button><button class="btn primary" id="rs">Reabrir agora</button></div>'; $('#ok').onclick = m.close;
    $('#rs').onclick = async () => { try { await api('/api/reiniciar', { method: 'POST' }); } catch (e) { } m.el.innerHTML = '<h2>Reabrindo…</h2>'; setTimeout(() => location.reload(), 9000); }; }
  catch (e) { m.el.innerHTML = `<h2>Não deu para atualizar</h2><pre class="prompt">${esc(e.message)}</pre><button class="btn" id="ok">Fechar</button>`; $('#ok').onclick = m.close; }
}

// ---------------------------------------------------------------- novo projeto
function pageNew() {
  const N = { step: 0, files: PENDING_FILES || [], template: '', identity: ST.identities[0].id, mode: 'claude', brief: '', formats: new Set(['9:16']), name: '' };
  PENDING_FILES = null;
  const STEPS = ['Vídeos', 'Estilo', 'Pedido', 'Formatos'];
  const draw = () => {
    const T = ST.templates || [];
    let body = '';
    if (N.step === 0) body = `<h2>Quais vídeos?</h2>
      <label class="drop" id="drop" tabindex="0"><b style="color:var(--text)">Arraste ou clique para escolher</b><span>Vários vídeos viram um só, na ordem da lista</span><input type="file" id="pick" accept="video/*" multiple hidden></label>
      <div class="files">${N.files.map((f, k) => `<div class="fi"><span class="grow">${esc(f.name)}</span><span class="muted small">${(f.size / 1048576).toFixed(0)} MB</span><button class="link" data-rm="${k}">Tirar</button></div>`).join('')}</div>
      <label class="f">Nome do projeto<input type="text" id="nm" value="${esc(N.name)}" placeholder="${esc(N.files[0] ? N.files[0].name.replace(/\.[^.]+$/, '') : 'Ex.: Ricardo dia 12')}"></label>`;
    if (N.step === 1) body = `<h2>Qual estilo?</h2>
      <div class="col">
        <button class="opt ${N.mode === 'claude' && !N.template ? 'on' : ''}" data-tp=""><b>Do meu jeito</b><span>Usa a sua marca e as suas regras de gosto</span></button>
        ${T.map(t => `<button class="opt ${N.template === t.id ? 'on' : ''}" data-tp="${esc(t.id)}"><b>${esc(t.name)}</b><span>${esc(t.summary || 'Modelo salvo')}</span></button>`).join('')}
        <button class="opt ${N.mode === 'montar' ? 'on' : ''}" data-tp="__montar"><b>Só cortar pausas</b><span>Sem o Claude: tira os silêncios e pronto (0 tokens)</span></button>
      </div>
      <label class="f">Marca<select id="ident">${ST.identities.map(i => `<option value="${esc(i.id)}" ${N.identity === i.id ? 'selected' : ''}>${esc(i.name)}</option>`).join('')}</select></label>`;
    if (N.step === 2) body = `<h2>Quer pedir algo?</h2>
      <label class="f">Pedido para o Claude <span class="h">Opcional. Quanto mais curto, menos tokens.</span>
      <textarea id="brief" rows="5" placeholder="Ex.: vídeo para Reels, chamada final pedindo para comentar LISTA">${esc(N.brief)}</textarea></label>`;
    if (N.step === 3) body = `<h2>Em quais formatos?</h2>
      <div class="grid" style="grid-template-columns:repeat(auto-fit,minmax(150px,1fr))">
        ${[['9:16', 'Reels, TikTok, Shorts'], ['1:1', 'Feed quadrado'], ['16:9', 'YouTube horizontal']].map(([f, d]) => `<button class="opt ${N.formats.has(f) ? 'on' : ''}" data-fm="${f}" aria-pressed="${N.formats.has(f)}"><b>${f}</b><span>${d}</span></button>`).join('')}
      </div><p class="muted small">Os formatos extras são feitos no seu PC, na hora de exportar (0 tokens).</p>`;
    const est = N.mode === 'montar' ? 0 : 8000;
    APP.innerHTML = layout('', `<div class="row"><a class="link" href="#/">← Projetos</a></div><h1>Novo projeto</h1>
      <div class="steps">${STEPS.map((s, k) => `<span class="step ${k === N.step ? 'on' : ''}"><i>${k + 1}</i>${s}</span>`).join('<span class="muted">›</span>')}</div>
      <div class="row" style="align-items:flex-start;gap:20px">
        <section class="card col" style="flex:999 1 480px;gap:14px">${body}
          <div class="row"><button class="btn" id="back" ${N.step === 0 ? 'disabled' : ''}>Voltar</button><span class="grow"></span>
          ${N.step < 3 ? '<button class="btn primary" id="next">Continuar</button>' : ''}</div></section>
        <aside class="card col" style="flex:1 1 260px;max-width:340px">
          <h2>Resumo</h2>
          <div class="col small" style="gap:6px">
            <span><b>${N.files.length}</b> vídeo(s)</span>
            <span>Estilo: <b>${N.mode === 'montar' ? 'Só cortar pausas' : esc((T.find(t => t.id === N.template) || {}).name || 'Do meu jeito')}</b></span>
            <span>Formatos: <b>${[...N.formats].join(' · ')}</b></span>
          </div>
          <div style="background:var(--surface);border-radius:9px;padding:10px" class="small">${N.mode === 'montar' ? 'Tudo no seu PC: <b>0 tokens</b>.' : `Transcrição e cortes no seu PC. Uma chamada ao Claude com 3 versões: <b>~${pctTxt(toPct(est))} da janela de 5h</b>.`}</div>
          <button class="btn primary" id="go" ${N.files.length ? '' : 'disabled'}>Gerar edição</button>
        </aside></div>`);
    const pick = $('#pick'), drop = $('#drop');
    if (pick) {
      const add = fs => { N.files.push(...[...fs].filter(f => f.type.startsWith('video/') || /\.(mov|mp4|m4v|mkv|webm)$/i.test(f.name))); draw(); };
      drop.onclick = e => { if (e.target !== pick) pick.click(); }; pick.onchange = () => add(pick.files);
      drop.onkeydown = e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); pick.click(); } };
      drop.ondragover = e => { e.preventDefault(); drop.classList.add('over'); }; drop.ondragleave = () => drop.classList.remove('over');
      drop.ondrop = e => { e.preventDefault(); add(e.dataTransfer.files); };
      $$('[data-rm]').forEach(b => b.onclick = () => { N.files.splice(+b.dataset.rm, 1); draw(); });
      $('#nm').oninput = e => N.name = e.target.value;
    }
    $$('[data-tp]').forEach(b => b.onclick = () => { const v = b.dataset.tp; if (v === '__montar') { N.mode = 'montar'; N.template = ''; } else { N.mode = 'claude'; N.template = v; } draw(); });
    const id = $('#ident'); if (id) id.onchange = e => N.identity = e.target.value;
    const br = $('#brief'); if (br) br.oninput = e => N.brief = e.target.value;
    $$('[data-fm]').forEach(b => b.onclick = () => { const f = b.dataset.fm; if (N.formats.has(f) && N.formats.size > 1) N.formats.delete(f); else N.formats.add(f); draw(); });
    $('#back').onclick = () => { N.step--; draw(); };
    const nx = $('#next'); if (nx) nx.onclick = () => { if (N.step === 0 && !N.files.length) return toast('Escolha pelo menos um vídeo'); N.step++; draw(); };
    $('#go').onclick = submit;
  };
  async function submit() {
    if (!N.files.length) return;
    const fd = new FormData(); N.files.forEach(f => fd.append('files', f));
    fd.append('name', N.name); fd.append('mode', N.mode === 'montar' ? 'montar' : 'identidade'); fd.append('brief', N.brief);
    fd.append('identity', N.identity); fd.append('template', N.template); fd.append('formats', [...N.formats].join(','));
    const m = modal(`<h2>Enviando os vídeos</h2><p class="muted">Copiando para a pasta do Corte.…</p><div class="progress"><i style="width:30%"></i></div>`);
    try { const r = await api('/api/projetos', { method: 'POST', body: fd }); m.close(); location.hash = '#/p/' + r.id; }
    catch (e) { m.close(); toast(e.message, 5000); }
  }
  draw();
}

// ---------------------------------------------------------------- tarefas e modo manual
function jobScreen(title) {
  return `<div class="page" style="max-width:640px;margin:8vh auto"><div class="card col" style="gap:14px">
    <h1 style="font-size:22px">${esc(title)}</h1><div class="progress"><i id="jp" style="width:2%"></i></div>
    <div class="row"><span id="jm" class="muted">Na fila</span><span class="grow"></span><span id="jpc" class="num muted"></span></div>
    <p class="muted small">Pode deixar aberto e fazer outra coisa. O trabalho pesado roda no seu PC.</p></div></div>`;
}
async function waitJob(jid, alive = () => true) {
  while (alive()) {
    let j; try { j = await api('/api/tarefas/' + jid); } catch (e) { return { status: 'error', msg: e.message }; }
    const p = $('#jp'); if (p) { p.style.width = Math.max(2, j.progress * 100) + '%'; $('#jm').textContent = j.msg; $('#jpc').textContent = Math.round(j.progress * 100) + '%'; }
    if (j.status !== 'running') return j;
    await new Promise(r => setTimeout(r, 900));
  }
  return { status: 'left' };
}
async function jobModal(jid, title) {
  const m = modal(`<h2>${esc(title)}</h2><div class="progress"><i id="jp" style="width:2%"></i></div><div class="row"><span id="jm" class="muted">Na fila</span><span class="grow"></span><span id="jpc" class="num muted"></span></div>`);
  const j = await waitJob(jid); m.close(); return j;
}
function manualModal(pid, pend) {
  return new Promise(res => {
    const m = modal(`<h2>Pedido para o Claude</h2>
      <p class="muted">O Corte. está no modo manual. Copie o pedido, cole numa conversa com o Claude e traga a resposta aqui.
      ${pend.image ? 'Anexe também a imagem dos quadros do vídeo.' : ''}</p>
      <pre class="prompt" id="pr">${esc(pend.prompt)}</pre>
      <div class="row"><button class="btn" id="cp">Copiar pedido</button>${pend.image ? `<a class="btn" href="/midia/projetos/${pid}/folha" download="quadros.jpg">Baixar imagem</a>` : ''}</div>
      <label class="f">Resposta do Claude<textarea id="ans" rows="6" placeholder="Cole aqui o JSON que o Claude devolveu"></textarea></label>
      <div class="row"><button class="btn ghost" id="skip">Seguir sem o Claude</button><span class="grow"></span><button class="btn primary" id="ok">Aplicar resposta</button></div>`, 'wide');
    $('#cp').onclick = async () => { try { await navigator.clipboard.writeText(pend.prompt); toast('Pedido copiado'); } catch (e) { toast('Selecione o texto e copie'); } };
    $('#ok').onclick = async () => { try { const r = await api(`/api/projetos/${pid}/resposta-ia`, { method: 'POST', body: { text: $('#ans').value } }); m.close(); res(r.job); } catch (e) { toast(e.message, 5000); } };
    $('#skip').onclick = async () => { const r = await api(`/api/projetos/${pid}/pular-ia`, { method: 'POST' }); m.close(); res(r.job); };
  });
}

// ---------------------------------------------------------------- projeto: decide a tela
async function pageProject(pid, sub) {
  let alive = true; CURRENT = { leave: () => { alive = false; } };
  for (; ;) {
    if (!alive) return;
    const r = await api('/api/projetos/' + pid); const p = r.project;
    if (r.job && r.job.status === 'running' && p.state === 'versoes' && (p.versions_ready || []).length) return pageVersions(pid, p);
    if (r.job && r.job.status === 'running') {
      APP.innerHTML = jobScreen(p.state === 'renderizando' ? 'Gerando a prévia' : p.state === 'processando' && r.plan ? 'O Claude está montando as versões' : 'Preparando ' + p.name);
      const j = await waitJob(r.job.id, () => alive);
      if (j.status === 'error') continue; if (j.status === 'left') return; continue;
    }
    if (p.state === 'aguardando_ia' && p.pending_ai) { APP.innerHTML = layout('', ''); await manualModal(pid, p.pending_ai); continue; }
    if (p.state === 'sem_videos') {
      APP.innerHTML = layout('', `<a class="link" href="#/">← Projetos</a><h1>${esc(p.name)}</h1><div class="card col"><p style="margin:0">A edição voltou do Drive, mas a cópia não tinha os vídeos originais. Escolha os mesmos vídeos de novo:</p>
        <ul style="margin:0">${(p.missing || []).map(n => `<li>${esc(n)}</li>`).join('')}</ul>
        <div class="row"><label class="btn primary"><input type="file" id="sv" accept="video/*" multiple hidden>Escolher vídeos</label></div></div>`);
      $('#sv').onchange = async e => { const fd = new FormData(); [...e.target.files].forEach(f => fd.append('files', f));
        const r = await api(`/api/projetos/${pid}/fontes`, { method: 'POST', body: fd }); if (r.missing && r.missing.length) toast('Ainda falta: ' + r.missing.join(', ')); route(); };
      return;
    }
    if (p.state === 'na_fila') {
      const t = p.retry_at ? new Date(p.retry_at * 1000).toLocaleString('pt-BR', { weekday: 'short', hour: '2-digit', minute: '2-digit' }) : '';
      APP.innerHTML = layout('', `<a class="link" href="#/">← Projetos</a><h1>${esc(p.name)} está na fila</h1><div class="card col"><p>O limite de uso do Claude está cheio agora. Para não gastar além do combinado, o projeto espera e começa sozinho ${t ? 'em ' + esc(t) : 'quando o limite reiniciar'} (com o Corte aberto).</p>
        <p class="muted small">${esc(p.error || '')}</p><div class="row"><button class="btn" id="now">Verificar agora</button><a class="btn ghost" href="#/config">Ver limites</a></div></div>`);
      $('#now').onclick = async () => { await api(`/api/projetos/${pid}/reprocessar`, { method: 'POST' }); route(); };
      return;
    }
    if (p.state === 'erro' || (p.error && p.state !== 'editor')) {
      APP.innerHTML = layout('', `<a class="link" href="#/">← Projetos</a><h1>Não terminou</h1><div class="card col"><p>${esc(p.name)} parou com este erro:</p><pre class="prompt">${esc(p.error || (r.job || {}).msg || 'erro desconhecido')}</pre>
        <div class="row"><button class="btn primary" id="retry">Tentar de novo</button><button class="btn danger" id="del">Apagar projeto</button></div></div>`);
      $('#retry').onclick = async () => { await api(`/api/projetos/${pid}/reprocessar`, { method: 'POST' }); route(); };
      $('#del').onclick = () => delProject(pid);
      return;
    }
    if (p.state === 'revisao' || sub === 'revisao') return pageReview(pid, p, r.plan);
    if (sub === 'versoes') return pageVersions(pid, p);
    if (sub === 'post') return pagePost(pid, p);
    if (!r.plan) { APP.innerHTML = layout('', '<h1>Projeto sem edição</h1><p class="muted">O processamento não terminou.</p>'); return; }
    if (p.state === 'versoes' || (sub !== 'editor' && p.version !== undefined && !p.version_seen)) return pageVersions(pid, p);
    return pageEditor(pid, r);
  }
}
async function delProject(pid) {
  if (!confirm('Apagar este projeto e os vídeos dele? Não dá para desfazer.')) return;
  await api('/api/projetos/' + pid, { method: 'DELETE' }); location.hash = '#/';
}

const DN = [['off', 'Desligado'], ['leve', 'Leve'], ['medio', 'Médio'], ['forte', 'Forte']];
let CLIP = null;
function playClip(url) {
  if (CLIP) CLIP.pause();
  CLIP = new Audio(url); toast('Preparando o trecho…'); CLIP.play().catch(e => toast('Não deu para tocar o trecho'));
}

// trecho do vídeo original tocando escondido (para "ouvir")
let EAR = null;
function listen(pid, src, t0, t1) {
  if (!EAR) { EAR = document.createElement('video'); EAR.style.display = 'none'; document.body.appendChild(EAR); }
  const url = `/midia/projetos/${pid}/fonte?f=${src}`;
  if (!EAR.src.endsWith(url)) EAR.src = url;
  EAR.currentTime = Math.max(0, t0); EAR.play().catch(() => { });
  clearTimeout(EAR._t); EAR._t = setTimeout(() => EAR.pause(), (t1 - t0) * 1000);
}

// ---------------------------------------------------------------- revisão de falas
async function pageReview(pid, p) {
  const R = await api(`/api/projetos/${pid}/revisao`);
  const dec = {}; R.items.forEach(i => dec[i.id] = i.decision);
  if (!R.items.length && p.state === 'revisao') { const g = await api(`/api/projetos/${pid}/gerar`, { method: 'POST' }); void g; return route(); }
  let showAll = false;
  const draw = () => {
    const rm = R.items.filter(i => dec[i.id] === 'remover');
    const secs = rm.reduce((a, i) => a + (i.dur || 0), 0);
    const items = showAll ? R.items : R.items.slice(0, 8);
    APP.innerHTML = `<div class="bar"><a class="link" href="#/">← Projetos</a><span class="title">Revisão antes de editar</span><span class="muted">${esc(p.name)}</span>
        <span class="grow"></span><span class="muted small">Encontrado no seu PC · 0 tokens</span>
        <button class="btn primary" id="go">Continuar</button></div>
      <div class="row" style="align-items:flex-start;gap:20px;padding:22px 28px">
        <section class="card flat col" style="flex:999 1 620px;gap:0">
          <div class="row" style="padding:16px 18px;border-bottom:1px solid var(--line)"><h2>Vícios de fala e repetições</h2><span class="tag">${R.items.length} encontrados</span><span class="grow"></span>
            <button class="btn ghost" id="keepall">Manter todos</button><button class="btn" id="sugg">Seguir as sugestões</button></div>
          ${items.map(i => {
            const on = dec[i.id] === 'remover';
            return `<div class="rv"><span class="t num">${mmss(i.t)}</span>
              <button class="play" data-ear="${esc(i.id)}" aria-label="Ouvir trecho de ${mmss(i.t)}">${ICON.play}</button>
              <div class="tx"><div>…${esc(i.before.split(' ').slice(-6).join(' '))} <mark class="${on ? 'rm' : 'kp'}">${esc(i.text)}</mark> ${esc(i.after.split(' ').slice(0, 6).join(' '))}…</div>
                <div class="muted small" style="margin-top:3px">${esc(i.label)} · ${esc(i.why)} · sugestão: ${i.suggest}</div></div>
              <div class="seg" role="group" aria-label="Decisão para ${mmss(i.t)}"><button class="${on ? 'on' : ''}" data-d="${esc(i.id)}" data-v="remover" aria-pressed="${on}">Remover</button><button class="${!on ? 'on' : ''}" data-d="${esc(i.id)}" data-v="manter" aria-pressed="${!on}">Manter</button></div></div>`;
          }).join('')}
          ${!showAll && R.items.length > 8 ? `<div style="padding:12px 18px" class="muted">+ ${R.items.length - 8} itens · <button class="link" id="all">ver todos</button></div>` : ''}
          <div class="row" style="padding:14px 18px;border-top:1px solid var(--line);color:var(--muted)">
            <span>Sai <b style="color:var(--text)">~${secs.toFixed(1)}s</b> do vídeo</span><span>${rm.length} remover · ${R.items.length - rm.length} manter</span><span class="grow"></span><span>Na dúvida, ouça antes: nada sai sem você ver.</span></div>
        </section></div>`;
    $$('[data-d]').forEach(b => b.onclick = () => { dec[b.dataset.d] = b.dataset.v; draw(); });
    $$('[data-ear]').forEach(b => b.onclick = () => { const i = R.items.find(x => x.id === b.dataset.ear); listen(pid, i.src, i.t - 1.6, i.t + (i.dur || 0.5) + 1.4); });
    $('#keepall').onclick = () => { R.items.forEach(i => dec[i.id] = 'manter'); draw(); };
    $('#sugg').onclick = () => { R.items.forEach(i => dec[i.id] = i.suggest); draw(); };
    const all = $('#all'); if (all) all.onclick = () => { showAll = true; draw(); };
    $('#go').onclick = async () => {
      try {
        await api(`/api/projetos/${pid}/revisao`, { method: 'POST', body: { decisions: dec } });
        if (p.state === 'revisao') { await api(`/api/projetos/${pid}/gerar`, { method: 'POST' }); location.hash = '#/p/' + pid; route(); }
        else location.hash = '#/p/' + pid + '/editor';
      } catch (e) { toast(e.message, 5000); }
    };
  };
  draw();
}

// ---------------------------------------------------------------- 3 versões + gancho
async function pageVersions(pid, p) {
  const V = await api(`/api/projetos/${pid}/versoes`); const r = await api('/api/projetos/' + pid);
  const plan = r.plan; const hook = p.hook; const first = (plan.segments[0] || { in: 0 });
  const thumb = `/midia/projetos/${pid}/quadro?t=${(first.in + 0.6).toFixed(2)}&src=${first.src || 0}`;
  const vMedia = (v, k) => v.ready
    ? `<video class="vthumb" src="/midia/projetos/${pid}/versao?f=${k}&v=${V.stamp}" poster="${thumb}" controls playsinline preload="metadata" ${k === 0 ? '' : 'muted'}></video>`
    : `<div class="vthumb vwait" style="background-image:url('${thumb}')"><div class="vprog"><div class="row" style="justify-content:space-between"><b>Prévia ${String.fromCharCode(65 + k)}</b><span id="vp${k}">${V.working ? 'na fila' : 'falta montar'}</span></div><div class="meter"><i id="vpb${k}" style="width:0%"></i></div></div></div>`;
  APP.innerHTML = `<div class="bar"><a class="link" href="#/">← Projetos</a><span class="title">Escolha a versão</span><span class="muted">${esc(p.name)}</span><span class="grow"></span>
      <span class="tag gray">Prévias montadas no seu PC · 0% do limite</span></div>
    <div style="padding:22px 28px 6px" class="row"><h1>Assista às três e decida</h1><span class="serif" style="font-size:20px">dá pra trocar de versão depois</span></div>
    <div class="row" style="align-items:flex-start;gap:20px;padding:14px 28px 28px">
      <div class="col" style="flex:999 1 720px;gap:12px">
      <div class="row" style="gap:10px"><button class="btn" id="all3">${ICON.play} Tocar as 3 juntas</button>
        <span class="muted small">Som de:</span><div class="seg" id="ear">${V.versions.map((v, k) => `<button class="${k === 0 ? 'on' : ''}" data-ear="${k}">${String.fromCharCode(65 + k)}</button>`).join('')}</div>
        <span class="grow"></span>${V.versions.some(v => !v.ready) && !V.working ? '<button class="btn sm primary" id="mk">Montar as prévias</button>' : ''}</div>
      <div class="grid" style="grid-template-columns:repeat(${Math.max(1, V.versions.length)},minmax(0,1fr))">
      ${V.versions.map((v, k) => `<article class="vcard ${V.chosen === k ? 'on' : ''}" id="vc${k}">
        <div class="row" style="gap:8px"><b style="font-size:15px">${String.fromCharCode(65 + k)} · ${esc(v.name)}</b>${k === 0 ? '<span class="tag">Mais parecida com seu gosto</span>' : ''}</div>
        <div class="vbox" id="vb${k}">${vMedia(v, k)}</div>
        <div class="row muted" style="gap:14px"><span><b style="color:var(--text)">${mmss(v.duration)}</b> duração</span><span><b style="color:var(--text)">${v.cuts}</b> cortes</span>${v.denoise && v.denoise !== 'off' ? '<span>ruído removido</span>' : ''}</div>
        <p style="margin:0;line-height:1.5">${esc(v.note)}</p>
        <button class="btn ${V.chosen === k ? 'primary' : ''}" data-v="${k}" style="margin-top:auto" ${v.ready ? '' : 'disabled'}>Escolher a ${String.fromCharCode(65 + k)}${V.chosen === k ? ' e ir pro editor' : ''}</button></article>`).join('')}
      </div></div>
      ${hook ? `<aside class="card col" style="flex:1 1 300px;max-width:380px">
        <div class="row" style="gap:10px"><span class="tag">Claude</span><b>Sugestão de gancho</b></div>
        <div style="line-height:1.5">Começar com <b>"${esc(hook.text)}"</b> (${mmss(plan.words[hook.from].s)})</div>
        <div class="muted small" style="line-height:1.45">Por quê: ${esc(hook.why)}</div>
        <div class="grid" style="grid-template-columns:1fr 1fr;gap:10px">
          <div class="col" style="gap:6px"><div class="vthumb" style="background-image:url('/midia/projetos/${pid}/quadro?t=${(first.in + 0.3).toFixed(2)}&src=${first.src || 0}')"></div><span class="small muted" style="text-align:center">Como está</span></div>
          <div class="col" style="gap:6px"><div class="vthumb" style="outline:2px solid var(--accent);background-image:url('/midia/projetos/${pid}/quadro?t=${(plan.words[hook.from].s + 0.3).toFixed(2)}&src=${plan.words[hook.from].src || 0}')"></div><span class="small" style="text-align:center;color:var(--accent-t2);font-weight:600">Com o gancho</span></div>
        </div>
        <div class="row"><button class="btn sm" id="hear-a">${ICON.play} Ouvir como está</button><button class="btn sm" id="hear-b">${ICON.play} Ouvir o gancho</button></div>
        <div class="grid" style="grid-template-columns:1fr 1fr;gap:8px"><button class="btn" id="h-off">${hook.on ? 'Tirar gancho' : 'Ignorar'}</button><button class="btn primary" id="h-on" ${hook.on ? 'disabled' : ''}>${hook.on ? 'Gancho aplicado' : 'Usar gancho'}</button></div>
      </aside>` : ''}
    </div>
    <p class="muted" style="padding:0 28px 28px">As prévias são leves (resolução menor) e ficam prontas uma de cada vez: dá pra assistir enquanto as outras terminam. Escolher, trocar de versão ou ligar o gancho é feito no seu PC e não gasta nada do limite.</p>`;
  // som: só a versão escolhida em "Som de" toca com áudio
  let ear = 0;
  const vids = () => V.versions.map((v, k) => $('#vb' + k + ' video'));
  const setEar = k => { ear = k; $$('[data-ear]').forEach(b => b.classList.toggle('on', +b.dataset.ear === k)); vids().forEach((el, i) => { if (el) el.muted = i !== k; }); };
  $$('[data-ear]').forEach(b => b.onclick = () => setEar(+b.dataset.ear));
  const hookVideo = k => { const el = $('#vb' + k + ' video'); if (el) el.onplay = () => { if (!el._all) setEar(k); el._all = false; }; };
  V.versions.forEach((v, k) => hookVideo(k));
  $('#all3').onclick = () => { const vs = vids().filter(Boolean); const playing = vs.some(el => !el.paused);
    vs.forEach(el => { if (playing) el.pause(); else { el._all = true; el.currentTime = 0; el.play().catch(() => { }); } }); setEar(ear); };
  if ($('#mk')) $('#mk').onclick = async () => { await api(`/api/projetos/${pid}/versoes/previas`, { method: 'POST' }); pageVersions(pid, p); };
  // enquanto monta: atualiza o progresso e troca o cartão quando a prévia fica pronta
  const poll = async () => {
    if (!document.getElementById('vb0')) return;
    let W; try { W = await api(`/api/projetos/${pid}/versoes`); } catch (e) { return setTimeout(poll, 3000); }
    W.versions.forEach((v, k) => {
      if (v.ready && !V.versions[k].ready) { V.versions[k].ready = true; V.stamp = W.stamp; $('#vb' + k).innerHTML = vMedia(V.versions[k], k); hookVideo(k); setEar(ear);
        const b = $(`[data-v="${k}"]`); if (b) b.disabled = false; }
      else if (!v.ready) { const t = $('#vp' + k), bar = $('#vpb' + k);
        if (W.progress && W.progress.k === k) { if (t) t.textContent = Math.round(W.progress.pct * 100) + '%'; if (bar) bar.style.width = (W.progress.pct * 100) + '%'; }
        else if (t) t.textContent = W.working ? 'na fila' : 'falta montar'; }
    });
    if (W.working || W.versions.some(v => !v.ready && W.working)) setTimeout(poll, 1500);
  };
  if (V.working) setTimeout(poll, 1500);
  $$('[data-v]').forEach(b => b.onclick = async () => {
    const k = +b.dataset.v;
    if (V.chosen === k) { await api(`/api/projetos/${pid}/visto`, { method: 'POST' }); location.hash = '#/p/' + pid + '/editor'; return; }
    const j = await api(`/api/projetos/${pid}/versoes/${k}`, { method: 'POST' }); await jobModal(j.job, 'Gerando a prévia');
    await api(`/api/projetos/${pid}/visto`, { method: 'POST' }); location.hash = '#/p/' + pid + '/editor';
  });
  if (hook) {
    const W = plan.words;
    $('#hear-a').onclick = () => listen(pid, first.src || 0, first.in, first.in + 4);
    $('#hear-b').onclick = () => listen(pid, W[hook.from].src || 0, W[hook.from].s - 0.1, W[hook.to].e + 0.3);
    $('#h-on').onclick = async () => { await api(`/api/projetos/${pid}/gancho`, { method: 'POST', body: { on: true } }); toast('Gancho aplicado na versão escolhida'); pageVersions(pid, (await api('/api/projetos/' + pid)).project); };
    $('#h-off').onclick = async () => { if (hook.on) await api(`/api/projetos/${pid}/gancho`, { method: 'POST', body: { on: false } }); else { await api(`/api/projetos/${pid}/gancho`, { method: 'POST', body: { on: false, dismiss: true } }); } pageVersions(pid, (await api('/api/projetos/' + pid)).project); };
  }
}

// ---------------------------------------------------------------- texto do post
async function pagePost(pid, p) {
  const P = await api(`/api/projetos/${pid}/post`); let net = 'Instagram';
  const LIM = { Instagram: 2200, TikTok: 2200, 'YouTube Shorts': 5000 };
  const draw = () => {
    APP.innerHTML = `<div class="bar"><a class="link" href="#/p/${pid}/editor">← Editor</a><span class="title">Texto do post</span><span class="grow"></span><span class="muted small">Gerado junto com a edição · 0 tokens a mais</span></div>
    <div class="row" style="align-items:flex-start;gap:20px;padding:22px 28px">
      <div class="col" style="flex:0 1 280px"><div class="vthumb" style="background-image:url('/midia/projetos/${pid}/capa')"></div></div>
      <div class="col" style="flex:999 1 520px;gap:14px">
        <div class="seg light" role="tablist">${Object.keys(LIM).map(n => `<button role="tab" aria-selected="${n === net}" class="${n === net ? 'on' : ''}" data-net="${n}">${n}</button>`).join('')}</div>
        <section class="card col" style="gap:8px"><label class="f" for="leg">Legenda</label>
          <textarea id="leg" rows="8" style="font-size:14px">${esc(P.caption)}</textarea>
          <span class="muted small num" id="cnt"></span></section>
        <section class="card col" style="gap:10px"><b>Hashtags</b>
          <div class="row" style="gap:8px">${P.hashtags.map((h, k) => `<span class="chip">#${esc(h)} <button aria-label="Remover ${esc(h)}" data-hx="${k}">×</button></span>`).join('')}
          <input id="nh" placeholder="+ adicionar" style="width:130px;border-style:dashed;border-radius:16px;padding:6px 12px"></div></section>
        ${net === 'YouTube Shorts' || true ? `<section class="card col" style="gap:8px"><label class="f" for="tit">Título (YouTube)</label><input id="tit" value="${esc(P.title)}"></section>` : ''}
        <div class="row" style="justify-content:flex-end"><button class="btn" id="save">Salvar</button><button class="btn primary" id="copy">Copiar tudo</button></div>
      </div></div>`;
    const cnt = () => { const n = $('#leg').value.length + P.hashtags.reduce((a, h) => a + h.length + 2, 0); $('#cnt').textContent = `${n} / ${LIM[net].toLocaleString('pt-BR')} caracteres`; };
    cnt(); $('#leg').oninput = e => { P.caption = e.target.value; cnt(); };
    $('#tit').oninput = e => P.title = e.target.value;
    $$('[data-net]').forEach(b => b.onclick = () => { net = b.dataset.net; draw(); });
    $$('[data-hx]').forEach(b => b.onclick = () => { P.hashtags.splice(+b.dataset.hx, 1); draw(); });
    $('#nh').onkeydown = e => { if (e.key === 'Enter' && e.target.value.trim()) { P.hashtags.push(...e.target.value.split(/[\s,]+/).map(x => x.replace(/^#/, '')).filter(Boolean)); draw(); $('#nh').focus(); } };
    const save = async () => { Object.assign(P, await api(`/api/projetos/${pid}/post`, { method: 'PUT', body: P })); };
    $('#save').onclick = async () => { await save(); toast('Texto salvo'); };
    $('#copy').onclick = async () => { await save(); const txt = P.caption + '\n\n' + P.hashtags.map(h => '#' + h).join(' '); try { await navigator.clipboard.writeText(txt); toast('Copiado'); } catch (e) { toast('Não deu para copiar'); } };
  };
  draw();
}

// ---------------------------------------------------------------- textos ao vivo (mesmo desenho do render, aproximado)
const VFONT = { display: "'V Anton'", serif: "'V Serif'", bold: "'V Mont800'", semi: "'V Mont600'" };
function richText(s, base, accent) {
  return esc(s).replace(/\*([^*]+)\*/g, (m, a) => `<span style="color:${accent}">${a}</span>`).replace(/^/, '').replace(/$/, '') ;
}
function makeOverlay(plan) {
  // devolve funções: draw(t) que desenha títulos/legendas no tempo t (em segundos do vídeo final)
  const fps = plan.fps || 30;
  const segs = plan.segments; const starts = []; let acc = 0;
  segs.forEach(s => { starts.push(acc); acc += Math.max(1, Math.round((s.out - s.in) * fps)) / fps; });
  const toOut = (src, t) => { for (let k = 0; k < segs.length; k++) { const s = segs[k]; if ((s.src || 0) === src && t >= s.in - 1e-3 && t < s.out) return starts[k] + (t - s.in); } return null; };
  const cap = plan.captions || {}; const chunks = [];
  if (cap.on !== false) {
    const words = [];
    plan.words.forEach(w => { if (w.cut || w.merged || w.hide) return; const a = toOut(w.src || 0, w.s); if (a === null) return; const b = toOut(w.src || 0, Math.max(w.s, w.e - 0.01)); words.push([a, b === null ? a + 0.2 : b, w.w]); });
    words.sort((x, y) => x[0] - y[0]);
    const per = cap.words || 3; let cur = [];
    words.forEach(w => { cur.push(w); if (cur.length >= per || /[.,?!:]$/.test(w[2])) { chunks.push(cur); cur = []; } });
    if (cur.length) chunks.push(cur);
    chunks.forEach((c, i) => { const nx = chunks[i + 1]; c.end = nx ? Math.min(c[c.length - 1][1] + 0.12, nx[0][0]) : c[c.length - 1][1] + 0.12; });
  }
  return { chunks, starts, total: acc, toOut };
}
function drawOverlay(el, plan, O, t) {
  const st = plan.style || {}; const acc = st.accent || '#F2B33D', cream = st.cream || '#FFF0D6', dark = '#111418';
  const sh = '0 4px 18px rgba(0,0,0,.55)';
  let h = '';
  const fadeIn = (t0) => Math.min(1, Math.max(0, (t - t0) / 0.18));
  const at = (y, inner, t0, extra = '') => `<div style="position:absolute;left:0;width:1080px;top:${y}px;text-align:center;opacity:${fadeIn(t0)};transform:translateY(${(1 - fadeIn(t0)) * 24}px);${extra}">${inner}</div>`;
  const pill = (txt, size, bg, fg) => `<span style="display:inline-block;background:${bg};color:${fg};font-family:${VFONT.display};font-size:${size}px;line-height:1.15;padding:${size * 0.18}px ${size * 0.45}px;border-radius:${size}px">${esc(txt)}</span>`;
  for (const tt of plan.titles || []) {
    const t0 = +tt.t, t1 = t0 + (+tt.d || 2); if (t < t0 || t > t1) continue;
    const y = +(tt.y ?? 170); const k = tt.kind || 'text';
    if (k === 'hero') {
      let yy = y;
      if (tt.kicker) { h += at(yy, `<span style="font-family:${VFONT.serif};font-size:84px;color:${cream};text-shadow:${sh}">${richText(tt.kicker, cream, acc)}</span>`, t0); yy += 80; }
      const col = tt.color === 'white' ? '#fff' : acc;
      h += at(yy, `<span style="font-family:${VFONT.display};font-size:${tt.size || 230}px;line-height:1;color:${col};text-shadow:${sh}">${richText(tt.text || '', col, acc)}</span>`, t0 + 0.06);
    } else if (k === 'text') {
      const role = tt.font || 'serif'; const size = tt.size || { serif: 80, bold: 58, display: 160 }[role] || 80;
      const col = tt.color === 'accent' ? acc : tt.color === 'white' ? '#fff' : role === 'serif' ? cream : '#fff';
      h += at(y, `<span style="font-family:${VFONT[role] || VFONT.serif};font-size:${size}px;line-height:1.05;color:${col};text-shadow:${sh};display:inline-block;max-width:960px">${richText(tt.text || '', col, acc)}</span>`, t0);
    } else if (k === 'pilha') {
      const lines = (tt.lines || String(tt.text || '').split('\n'));
      h += at(y, lines.map(l => { const big = /^\*.*\*$/.test(l.trim()); const sz = (tt.size || 90) * (big ? (tt.scale || 2.6) : 1);
        return `<div style="font-family:${VFONT.bold};font-size:${sz}px;line-height:0.86;color:${tt.color || '#F4D4AC'};text-transform:uppercase;text-shadow:0 6px 22px rgba(0,0,0,.6)">${esc(l.replace(/\*/g, ''))}</div>`; }).join(''), t0);
    } else if (k === 'list') {
      (tt.items || []).forEach((it, j) => { const a = +(it.at ?? t0 + j * 0.4); if (t >= a - 0.12) h += at(y + j * 96, `<span style="font-family:${VFONT.bold};font-size:58px;color:#fff;text-shadow:${sh}">${richText(it.text, '#fff', acc)}</span>`, a - 0.12); });
    } else if (k === 'pills') {
      const vis = (tt.items || []).filter((it, j) => t >= +(it.at ?? t0) - 0.05);
      h += at(y, vis.map(it => pill(it.text, 84, acc, dark)).join('<span style="display:inline-block;width:24px"></span>'), t0);
      if (tt.caption) h += at(y + 170, `<span style="font-family:${VFONT.serif};font-size:72px;color:${cream};text-shadow:${sh}">${richText(tt.caption, cream, acc)}</span>`, t0);
    } else if (k === 'cta') {
      h += at(y, pill(tt.text || '', 96, acc, dark), t0);
      if (tt.sub) h += at(y + 190, `<span style="font-family:${VFONT.serif};font-size:72px;color:${cream};text-shadow:${sh}">${richText(tt.sub, cream, acc)}</span>`, t0 + 0.4);
    } else if (k === 'badge') {
      h += `<div style="position:absolute;left:60px;top:${tt.y || 110}px;background:rgba(12,26,32,.82);color:${cream};font-family:${VFONT.semi};font-size:30px;padding:12px 26px;border-radius:40px;display:flex;align-items:center;gap:14px"><i style="width:12px;height:12px;border-radius:6px;background:${acc}"></i>${esc(tt.text)}</div>`;
    }
  }
  const cap = plan.captions || {};
  if (cap.on !== false && !(cap.hide_with_titles && (plan.titles || []).some(x => x.kind !== 'badge' && t >= x.t && t <= x.t + x.d))) {
    const ch = O.chunks.find(c => t >= c[0][0] - 0.04 && t < c.end);
    if (ch) {
      const clean = s => s.replace(/^[.,;]+|[.,;]+$/g, ''); const up = s => cap.upper ? s.toUpperCase() : s;
      const mini = cap.mode === 'mini';
      const sz = mini ? (cap.size || 40) : (cap.size || 66);
      const words = ch.map((w, j) => { const active = t >= w[0] && (j === ch.length - 1 || t < ch[j + 1][0]); return `<span style="color:${active && !mini ? acc : '#fff'}">${esc(up(clean(w[2])))}</span>`; }).join(' ');
      h += `<div style="position:absolute;left:110px;right:110px;top:${cap.y || 1290}px;text-align:center;font-family:${mini ? VFONT.semi : VFONT.bold};font-size:${sz}px;line-height:1.15;text-shadow:0 3px 12px rgba(0,0,0,.7)">${words}</div>`;
    }
  }
  el.innerHTML = h;
}

// ---------------------------------------------------------------- editor
const SFX_KINDS = ['whoosh', 'boom', 'hit', 'pop', 'riser', 'ding'];
const TITLE_KINDS = { hero: 'Destaque', text: 'Frase', pilha: 'Empilhado', list: 'Lista', pills: 'Selos', cta: 'Chamada final', badge: 'Selo fixo' };
const TOOLS = [['editar', 'Editar'], ['cor', 'Cor'], ['texto', 'Texto'], ['som', 'Som'], ['marca', 'Marca']];
const GRADE_TXT = { natural: ['Natural', 'como saiu da câmera, só corrigido'], cinema: ['Cinema', 'contraste suave, sombras frias'], quente: ['Quente', 'dourado, aconchegante'], frio: ['Frio', 'azulado, moderno'], pb: ['Preto e branco', 'clássico'], none: ['Sem cor', 'original sem ajuste'] };
const SWATCH = ['accent', 'white', 'cream', '#F4D4AC', '#FFD23F', '#FF5A5F'];
const BUILTIN_FONTS = [['anton', 'Anton (impacto)'], ['serif', 'Instrument Serif (itálico)'], ['mont800', 'Montserrat ExtraBold'], ['mont600', 'Montserrat SemiBold']];
const fontOpts = cur => BUILTIN_FONTS.concat(ST.library.fonts.map(x => [x.file, x.file])).map(([k, v]) => `<option value="${esc(k)}" ${cur === k ? 'selected' : ''}>${esc(v)}</option>`).join('');

async function pageEditor(pid, r) {
  const E = { pid, tool: 'editar', sel: null, undo: [], redo: [], pxs: 40, snap: true, needRender: false, alive: true,
    cuts: new Set(), uncuts: new Set(), texts: {}, fmt: '9:16', live: true, project: r.project, plan: r.plan, chat: [], saveT: null };
  CURRENT = { leave: () => { E.alive = false; document.onkeydown = null; } };
  const P = () => E.plan;
  let O = makeOverlay(P());
  const total = () => O.total;
  const findSel = () => { if (!E.sel) return null; if (E.sel.type === 'seg') return P().segments[E.sel.idx] || null; return (P()[E.sel.type] || []).find(x => x.id === E.sel.id) || null; };
  // render=true: muda o vídeo (precisa gerar prévia). Títulos e legendas aparecem ao vivo e só salvam.
  const commit = (fn, render = false) => {
    E.undo.push(clone(P())); if (E.undo.length > 60) E.undo.shift(); E.redo = [];
    fn(P()); if (render) E.needRender = true; O = makeOverlay(P()); autosave(); draw();
  };
  const autosave = () => { clearTimeout(E.saveT); E.saveT = setTimeout(() => api(`/api/projetos/${pid}/plano`, { method: 'PUT', body: P() }).catch(e => toast(e.message)), 600); };
  const load = async () => { const rr = await api('/api/projetos/' + pid); E.project = rr.project; E.plan = rr.plan; O = makeOverlay(P()); };
  try { E.chat = await api(`/api/projetos/${pid}/conversa`); } catch (e) { E.chat = []; }

  function shell() {
    const [lbl, on] = claudeStatus();
    APP.innerHTML = `<div class="bar" style="padding:9px 14px">
      <a class="logo" style="padding:0 6px 0 0;font-size:20px" href="#/">Corte<b>.</b></a>
      <span class="muted" style="max-width:180px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(E.project.name)}</span>
      <div class="tools" role="tablist" aria-label="Ferramentas">${TOOLS.map(([k, t]) => `<button role="tab" data-tool="${k}">${t}</button>`).join('')}</div>
      <span class="grow"></span>
      <span id="um">${usageMini(ST.usage)}</span>
      <span class="row small" style="gap:6px"><i class="dot ${on ? '' : 'off'}"></i>${esc(lbl)}</span>
      <button class="btn ghost sm" id="undo" title="Ctrl+Z">↶ Desfazer</button><button class="btn ghost sm" id="redo" title="Ctrl+Shift+Z" aria-label="Refazer">↷</button>
      <a class="btn sm" href="#/p/${pid}/revisao">Falas</a><a class="btn sm" href="#/p/${pid}/versoes">Versões</a><a class="btn sm" href="#/p/${pid}/post">Post</a>
      <button class="btn primary" id="export">Exportar</button></div>
    <div class="ed">
      <aside class="chat" aria-label="Conversa com o Claude">
        <div class="row" style="padding:12px 14px;border-bottom:1px solid var(--line)"><b>Claude</b><span class="grow"></span><button class="btn ghost sm" id="cundo" title="Desfaz o último ajuste do Claude">Desfazer ajuste</button></div>
        <div class="msgs" id="msgs"></div>
        <div class="composer">
          <div class="row" style="gap:6px">${['Títulos maiores', 'Mais ritmo no meio', 'Sem música', 'Chamada final mais forte'].map(s => `<button class="chip" data-sg="${esc(s)}">${esc(s)}</button>`).join('')}</div>
          <textarea id="ask" rows="3" placeholder="Peça um ajuste. Ex.: tira o título do meio e deixa a chamada final maior"></textarea>
          <div class="row"><span class="muted small" id="est">Curto gasta menos.</span><span class="grow"></span><button class="btn primary sm" id="send">Enviar</button></div>
        </div>
      </aside>
      <section class="center">
        <div class="row" style="width:100%;justify-content:center">
          <div class="seg light" role="group" aria-label="Formato">${['9:16', '1:1', '16:9'].map(f => `<button data-fmt="${f}">${f}</button>`).join('')}</div>
          <label class="ck"><input type="checkbox" id="live" ${E.live ? 'checked' : ''}> Textos ao vivo</label>
        </div>
        <div class="stagebox" id="sbox"><div class="stage" id="stage"><div id="stale"></div>
          <video id="bg" muted playsinline preload="auto" style="filter:blur(24px) brightness(.7);transform:scale(1.2);display:none"></video>
          <video id="vid" poster="/midia/projetos/${pid}/capa" src="/midia/projetos/${pid}/previa?v=${E.project.preview_v || 0}" playsinline preload="auto"></video>
          <div class="ov" id="ov"></div></div></div>
        <div class="transport"><button class="round" id="back" aria-label="Voltar 2 segundos">«</button><button class="round play" id="play" aria-label="Tocar">${ICON.play}</button>
          <button class="round" id="fwd" aria-label="Avançar 2 segundos">»</button><span id="tc" class="num small">00:00.0</span>
          <button class="btn sm" id="apply" style="margin-left:8px">Gerar prévia</button></div>
      </section>
      <aside class="insp" id="insp" aria-label="Propriedades"></aside>
      <section class="tl"><div class="tlbar">
          <button class="btn ghost sm" id="split" title="Dividir o trecho no cursor (S)">✂ Dividir</button>
          <button class="btn ghost sm" id="del" title="Apagar selecionado (Delete)">Apagar</button>
          <button class="btn ghost sm ${E.snap ? 'on' : ''}" id="snap" aria-pressed="${E.snap}">Ímã</button>
          <button class="btn ghost sm" id="addt" title="Título no cursor">+ Título</button>
          <span class="grow"></span><span class="muted small">Zoom</span><input type="range" id="zoom" min="12" max="160" value="${E.pxs}" style="width:140px" aria-label="Zoom da linha do tempo"></div>
        <div class="tl-scroll" id="tls"><div class="tl-inner" id="tli"></div></div></section>
    </div>`;
    $$('[data-tool]').forEach(b => b.onclick = () => { E.tool = b.dataset.tool; E.sel = null; draw(); });
    $('#undo').onclick = undo; $('#redo').onclick = redo; $('#apply').onclick = renderPreview; $('#export').onclick = exportDialog;
    $('#cundo').onclick = claudeUndo;
    const v = $('#vid'), bg = $('#bg');
    const playBtn = () => { $('#play').innerHTML = v.paused ? ICON.play : ICON.pause; $('#play').setAttribute('aria-label', v.paused ? 'Tocar' : 'Pausar'); };
    $('#play').onclick = () => v.paused ? v.play() : v.pause();
    $('#back').onclick = () => v.currentTime = Math.max(0, v.currentTime - 2);
    $('#fwd').onclick = () => v.currentTime = Math.min(v.duration || 0, v.currentTime + 2);
    v.onplay = () => { playBtn(); if (E.fmt === '16:9') bg.play(); }; v.onpause = () => { playBtn(); bg.pause(); };
    v.onseeked = () => { bg.currentTime = v.currentTime; tick(); };
    v.ontimeupdate = () => { $('#tc').textContent = `${fmt(v.currentTime)} / ${fmt(v.duration || total())}`; };
    const loop = () => { if (!E.alive) return; tick(); requestAnimationFrame(loop); }; loop();
    $$('[data-fmt]').forEach(b => b.onclick = () => { E.fmt = b.dataset.fmt; layoutStage(); });
    $('#live').onchange = e => { E.live = e.target.checked; tick(true); };
    $('#split').onclick = splitAtPlayhead; $('#del').onclick = deleteSel;
    $('#snap').onclick = () => { E.snap = !E.snap; $('#snap').classList.toggle('on', E.snap); $('#snap').setAttribute('aria-pressed', E.snap); };
    $('#addt').onclick = () => commit(p => { const id = uid(); p.titles.push({ id, kind: 'text', text: 'Novo *título*', font: 'serif', t: +now().toFixed(2), d: 2.5, y: 170 }); p.titles.sort((a, b) => a.t - b.t); E.sel = { type: 'titles', id }; });
    $('#zoom').oninput = e => { E.pxs = +e.target.value; drawTimeline(); };
    // conversa
    $$('[data-sg]').forEach(b => b.onclick = () => { $('#ask').value = b.dataset.sg; estimate(); $('#ask').focus(); });
    let et = null; const estimate = () => { clearTimeout(et); et = setTimeout(async () => {
      const q = $('#ask').value.trim(); if (!q) { $('#est').textContent = 'Curto gasta menos.'; return; }
      try { const e = await api(`/api/projetos/${pid}/estimativa`, { method: 'POST', body: { request: q } });
        $('#est').innerHTML = e.ok ? `~${pctTxt(e.pct)} da janela · cabe` : `<span style="color:var(--bad)">Passa do ${esc(e.why)}${e.when ? ' · libera ' + dayhm(e.when) : ''}</span>`;
        $('#send').disabled = !e.ok; } catch (x) { } }, 400); };
    $('#ask').oninput = estimate;
    $('#ask').onkeydown = e => { if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) askClaude(); };
    $('#send').onclick = askClaude;
    document.onkeydown = e => {
      if (/INPUT|TEXTAREA|SELECT/.test(document.activeElement.tagName)) return;
      if (e.key === ' ') { e.preventDefault(); v.paused ? v.play() : v.pause(); }
      else if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'z') { e.preventDefault(); e.shiftKey ? redo() : undo(); }
      else if (e.key === 'Delete' || e.key === 'Backspace') { e.preventDefault(); deleteSel(); }
      else if (e.key.toLowerCase() === 's') splitAtPlayhead();
    };
    layoutStage(); drawChat();
    const ro = new ResizeObserver(() => { if (E.alive) layoutStage(); }); ro.observe($('#sbox'));
  }
  const now = () => { const v = $('#vid'); return v ? v.currentTime : 0; };
  function layoutStage() {
    const st = $('#stage'), v = $('#vid'), bg = $('#bg');
    const box = $('#sbox'); const ar = E.fmt === '1:1' ? 1 : E.fmt === '16:9' ? 16 / 9 : 9 / 16;
    const bw = box.clientWidth, bh = box.clientHeight; let w = bh * ar, hh = bh; if (w > bw) { w = bw; hh = bw / ar; }
    st.style.width = Math.floor(w) + 'px'; st.style.height = Math.floor(hh) + 'px';
    $$('[data-fmt]').forEach(b => b.classList.toggle('on', b.dataset.fmt === E.fmt));
    if (E.fmt === '16:9') { bg.src = v.currentSrc || v.src; bg.style.display = 'block'; v.style.objectFit = 'contain'; bg.currentTime = v.currentTime; }
    else { bg.style.display = 'none'; bg.removeAttribute('src'); v.style.objectFit = 'cover'; }
    requestAnimationFrame(() => tick(true));
  }
  let lastT = -1;
  function tick(force) {
    const t = now(); movePlayhead();
    if (!force && Math.abs(t - lastT) < 1 / 60) return; lastT = t;
    const ov = $('#ov'), st = $('#stage'); if (!ov) return;
    // o vídeo de 1080x1920 encaixado no palco: cover (9:16 e 1:1) ou contain (16:9)
    const W = st.clientWidth, H = st.clientHeight;
    const sc = E.fmt === '16:9' ? H / 1920 : Math.max(W / 1080, H / 1920);
    ov.style.transform = `translate(${-540 * sc}px, ${(H - 1920 * sc) / 2}px) scale(${sc})`;
    if (E.live) drawOverlay(ov, P(), O, t); else ov.innerHTML = '';
  }
  function draw() {
    $$('[data-tool]').forEach(b => { b.classList.toggle('on', b.dataset.tool === E.tool); b.setAttribute('aria-selected', b.dataset.tool === E.tool); });
    $('#undo').disabled = !E.undo.length; $('#redo').disabled = !E.redo.length;
    const words = E.cuts.size || E.uncuts.size || Object.keys(E.texts).length;
    const stale = E.needRender || words || !E.project.preview_clean;
    $('#stale').innerHTML = stale ? `<div class="stale">${E.project.preview_clean ? 'O vídeo mudou' : 'Prévia antiga'} · clique em <b>Gerar prévia</b></div>` : '';
    $('#apply').classList.toggle('primary', !!stale);
    drawInsp(); drawTimeline(); tick(true);
  }
  function undo() { if (!E.undo.length) return; E.redo.push(clone(P())); E.plan = E.undo.pop(); E.needRender = true; O = makeOverlay(P()); autosave(); draw(); }
  function redo() { if (!E.redo.length) return; E.undo.push(clone(P())); E.plan = E.redo.pop(); E.needRender = true; O = makeOverlay(P()); autosave(); draw(); }
  async function runJob(jid, title) {
    const v = $('#vid'); if (v) v.pause();
    let j = await jobModal(jid, title);
    if (j.status === 'error') toast('Erro: ' + j.msg, 7000);
    await load();
    if (E.project.state === 'aguardando_ia' && E.project.pending_ai) {
      const jid2 = await manualModal(pid, E.project.pending_ai); j = await jobModal(jid2, 'Aplicando'); if (j.status === 'error') toast('Erro: ' + j.msg, 7000); await load();
    }
    try { E.chat = await api(`/api/projetos/${pid}/conversa`); ST.usage = await api('/api/uso'); } catch (e) { }
    E.needRender = false; E.undo = []; E.redo = []; E.sel = null; shell(); draw();
  }
  async function saveWords() {
    clearTimeout(E.saveT);
    await api(`/api/projetos/${pid}/plano`, { method: 'PUT', body: P() });
    if (!(E.cuts.size || E.uncuts.size || Object.keys(E.texts).length)) return;
    const rr = await api(`/api/projetos/${pid}/palavras`, { method: 'POST', body: { cut: [...E.cuts], uncut: [...E.uncuts], texts: E.texts } });
    E.plan = rr.plan; E.cuts.clear(); E.uncuts.clear(); E.texts = {}; O = makeOverlay(P());
  }
  async function renderPreview() { try { await saveWords(); const rr = await api(`/api/projetos/${pid}/previa`, { method: 'POST' }); await runJob(rr.job, 'Gerando prévia'); } catch (e) { toast(e.message); } }
  async function askClaude() {
    const text = $('#ask').value.trim(); if (!text) return;
    try { await saveWords(); const rr = await api(`/api/projetos/${pid}/pedir`, { method: 'POST', body: { request: text } }); await runJob(rr.job, 'O Claude está ajustando'); }
    catch (e) { toast(e.message, 6000); }
  }
  async function claudeUndo() {
    if (!confirm('Desfazer o último ajuste (volta o plano anterior)?')) return;
    try { const rr = await api(`/api/projetos/${pid}/desfazer`, { method: 'POST' }); E.plan = rr.plan; O = makeOverlay(P()); E.needRender = true; E.chat = await api(`/api/projetos/${pid}/conversa`); drawChat(); draw(); }
    catch (e) { toast(e.message); }
  }
  function drawChat() {
    const m = $('#msgs'); if (!m) return;
    m.innerHTML = E.chat.length ? E.chat.map(c => `<div class="msg ${c.who === 'user' ? 'user' : 'claude'}">${esc(c.text)}<span class="meta">${hm(c.t)}${c.pct ? ' · ' + pctTxt(c.pct) + ' da janela' : c.tokens ? ' · ' + pctTxt(toPct(c.tokens)) + ' da janela' : ''}</span></div>`).join('')
      : `<div class="muted small" style="line-height:1.5">Peça ajustes em português. O Claude recebe só a fala resumida e o plano atual, não o vídeo inteiro.<br><br>Títulos, legendas, cortes e cores você muda direto, sem gastar nada.</div>`;
    m.scrollTop = m.scrollHeight;
  }

  // ------------- inspetor
  const slider = (label, id, val, min, max, step) => `<label class="f">${label} <span class="h"><b id="${id}-v" class="num" style="color:var(--text)">${val}</b></span><input type="range" id="${id}" min="${min}" max="${max}" step="${step}" value="${val}"></label>`;
  const bindSlider = (id, fn, render = false) => { const e = $('#' + id); if (!e) return; e.oninput = () => { $('#' + id + '-v').textContent = e.value; }; e.onchange = () => commit(p => fn(p, +e.value), render); };
  let bindInsp = () => { };
  function drawInsp() {
    const it = findSel();
    $('#insp').innerHTML = it ? selPanel(it) : ({ editar: tabEdit, cor: tabColor, texto: tabText, som: tabSound, marca: tabBrand })[E.tool]();
    bindInsp();
  }
  function selPanel(it) {
    const t = E.sel.type;
    let h = `<div class="row"><b class="grow">${{ titles: 'Título', broll: 'B-roll', sfx: 'Efeito sonoro', seg: 'Trecho de vídeo' }[t]}</b><button class="btn ghost sm" id="desel">Fechar</button></div>`;
    if (t === 'titles') {
      h += `<div class="kicker">Tipo</div><div class="list-opt" style="display:grid;grid-template-columns:1fr 1fr">${Object.entries(TITLE_KINDS).map(([k, v]) => `<button data-kind="${k}" class="${it.kind === k ? 'on' : ''}">${v}</button>`).join('')}</div>`;
      if (it.kind === 'list' || it.kind === 'pills') h += `<label class="f">Itens <span class="h">um por linha</span><textarea id="p-items" rows="4">${esc((it.items || []).map(x => x.text).join('\n'))}</textarea></label>` + (it.kind === 'pills' ? `<label class="f">Legenda<input type="text" id="p-caption" value="${esc(it.caption || '')}"></label>` : '');
      else if (it.kind === 'pilha') h += `<label class="f">Linhas <span class="h">uma por linha; *asteriscos* = palavra grande</span><textarea id="p-lines" rows="4">${esc((it.lines || String(it.text || '').split('\n')).join('\n'))}</textarea></label>`;
      else h += `<label class="f">Texto <span class="h">*asteriscos* pintam a palavra com o destaque</span><input type="text" id="p-text" value="${esc(it.text || '')}"></label>`;
      if (it.kind === 'hero') h += `<label class="f">Frase pequena em cima<input type="text" id="p-kicker" value="${esc(it.kicker || '')}"></label>`;
      if (it.kind === 'text') h += `<label class="f">Fonte<select id="p-font">${[['serif', 'Elegante (itálico)'], ['bold', 'Negrito'], ['display', 'Impacto']].map(([k, v]) => `<option value="${k}" ${(it.font || 'serif') === k ? 'selected' : ''}>${v}</option>`).join('')}</select></label>`;
      if (it.kind === 'cta') h += `<label class="f">Texto de apoio<input type="text" id="p-sub" value="${esc(it.sub || '')}"></label>`;
      if (['hero', 'text', 'pilha'].includes(it.kind)) {
        const defSize = { hero: 230, text: { serif: 80, bold: 58, display: 160 }[it.font || 'serif'], pilha: 90 }[it.kind];
        h += slider('Tamanho', 'p-size', it.size || defSize, 30, 320, 2);
        h += `<div class="kicker">Cor</div><div class="sw">${SWATCH.map(c => { const real = c === 'accent' ? P().style.accent : c === 'cream' ? P().style.cream : c === 'white' ? '#FFFFFF' : c; return `<button data-col="${c}" class="${(it.color || '') === c ? 'on' : ''}" style="background:${real}" aria-label="Cor ${c}"></button>`; }).join('')}</div>`;
      }
      h += slider('Altura na tela', 'p-y', it.y ?? 170, 40, 1700, 10);
      h += `<label class="f">Animação<select id="p-anim">${[['up', 'Sobe'], ['pop', 'Salta'], ['left', 'Da esquerda'], ['fade', 'Aparece'], ['none', 'Sem animação']].map(([k, v]) => `<option value="${k}" ${(it.anim || 'up') === k ? 'selected' : ''}>${v}</option>`).join('')}</select></label>`;
    }
    if (t === 'broll') h += `<label class="f">Arquivo<select id="p-file">${ST.library.broll.map(b => `<option ${b.file === it.file ? 'selected' : ''}>${esc(b.file)}</option>`).join('')}</select></label>`;
    if (t === 'sfx') h += `<label class="f">Som<select id="p-sfx">${SFX_KINDS.map(k => `<option ${it.kind === k ? 'selected' : ''}>${k}</option>`).join('')}${ST.library.sfx.map(x => `<option ${it.file === x.file ? 'selected' : ''} value="file:${esc(x.file)}">${esc(x.file)}</option>`).join('')}</select></label>`;
    if (t === 'seg') h += `<div class="muted small">Do original: ${fmt(it.in)} → ${fmt(it.out)} · ${(it.out - it.in).toFixed(2)}s</div>${slider('Zoom', 'p-zoom', it.zoom || 1, 1, 1.6, 0.01)}<div class="muted small">Arraste as bordas do trecho na linha do tempo para aparar.</div>`;
    else h += `<div class="grid" style="grid-template-columns:1fr 1fr;gap:8px"><label class="f">Começa (s)<input type="number" id="p-t" step="0.1" value="${it.t}"></label>${'d' in it ? `<label class="f">Duração (s)<input type="number" id="p-d" step="0.1" value="${it.d}"></label>` : ''}</div>`;
    if (t === 'titles') h += `<button class="btn" id="p-tpl">Salvar estilo como modelo</button>`;
    h += `<div class="row"><button class="btn" id="p-go">${ICON.play} Ver</button><button class="btn danger" id="p-del">Apagar</button></div>`;
    const R = t !== 'titles';
    bindInsp = () => {
      $('#desel').onclick = () => { E.sel = null; draw(); };
      $('#p-del').onclick = deleteSel;
      $('#p-go').onclick = () => { const v = $('#vid'); v.currentTime = t === 'seg' ? O.starts[E.sel.idx] : it.t; v.play(); };
      const on = (id, fn) => { const e = $('#' + id); if (e) e.onchange = () => commit(() => fn(findSel(), e.value), R); };
      const live = (id, fn) => { const e = $('#' + id); if (e) { e.oninput = () => { fn(findSel(), e.value); O = makeOverlay(P()); tick(true); }; e.onchange = () => commit(() => fn(findSel(), e.value), R); } };
      $$('[data-kind]').forEach(b => b.onclick = () => commit(() => { const x = findSel(), v = b.dataset.kind; x.kind = v;
        if ((v === 'list' || v === 'pills') && !x.items) x.items = [{ text: (x.text || 'ITEM').replace(/\*/g, ''), at: x.t + 0.2 }];
        if (!(v === 'list' || v === 'pills') && !x.text) x.text = (x.items || []).map(i => i.text).join(' ');
        if (v === 'pilha' && !x.lines) x.lines = String(x.text || '').split(' '); }));
      live('p-text', (x, v) => x.text = v); live('p-kicker', (x, v) => x.kicker = v); live('p-sub', (x, v) => x.sub = v); live('p-caption', (x, v) => x.caption = v);
      live('p-lines', (x, v) => { x.lines = v.split('\n').filter(s => s.trim()); x.text = x.lines.join(' '); });
      on('p-font', (x, v) => x.font = v); on('p-anim', (x, v) => x.anim = v);
      on('p-items', (x, v) => { const lines = v.split('\n').map(s => s.trim()).filter(Boolean); const step = Math.min(1.2, (x.d - 0.6) / Math.max(1, lines.length));
        x.items = lines.map((s, k) => ({ text: s, at: (x.items && x.items[k]) ? x.items[k].at : +(x.t + 0.15 + k * step).toFixed(2) })); });
      live('p-size', (x, v) => { x.size = +v; $('#p-size-v').textContent = v; }); live('p-y', (x, v) => { x.y = +v; $('#p-y-v').textContent = v; });
      $$('[data-col]').forEach(b => b.onclick = () => commit(() => { findSel().color = b.dataset.col; }));
      on('p-file', (x, v) => x.file = v);
      on('p-sfx', (x, v) => { if (v.startsWith('file:')) { x.kind = 'file'; x.file = v.slice(5); } else { x.kind = v; delete x.file; } });
      on('p-t', (x, v) => { const d = +v - x.t; x.t = Math.max(0, +v); (x.items || []).forEach(i => i.at = +(i.at + d).toFixed(3)); });
      on('p-d', (x, v) => x.d = Math.max(0.3, +v));
      bindSlider('p-zoom', (p, v) => { p.segments[E.sel.idx].zoom = v; }, true);
      const tp = $('#p-tpl'); if (tp) tp.onclick = () => saveTemplateFrom(findSel());
    };
    return h;
  }
  async function saveTemplateFrom(title) {
    const name = prompt('Nome do modelo', E.project.name + ' — estilo'); if (!name) return;
    await api('/api/modelos', { method: 'POST', body: { name, from_project: pid, title_example: title } }); await loadState(); toast('Modelo salvo');
  }
  function tabEdit() {
    const W = P().words;
    let h = `<div class="kicker">Fala</div><div class="muted small">Clique numa palavra para cortar ou trazer de volta. Dois cliques para corrigir.</div><div class="words" id="words">`;
    W.forEach((w, i) => { if (w.merged) return; const cut = (w.cut && !E.uncuts.has(i)) || E.cuts.has(i);
      h += `<span data-w="${i}" class="${cut ? 'cut' : ''} ${E.texts[i] !== undefined ? 'fix' : ''}">${esc(E.texts[i] ?? w.w)}</span> `; });
    h += `</div><div class="kicker">Ritmo</div>
      <label class="ck"><input type="checkbox" id="e-zoom" ${P().segments.some(s => (s.zoom || 1) > 1.01) ? 'checked' : ''}> Zoom alternado nos cortes</label>
      <div class="kicker">B-roll no cursor (${fmt(now())})</div>
      ${ST.library.broll.length ? `<div class="grid" style="grid-template-columns:1fr 1fr;gap:8px">${ST.library.broll.map(b => `<button class="opt" data-add="${esc(b.file)}" style="padding:6px"><img src="/midia/biblioteca/broll/.${encodeURIComponent(b.file)}.jpg" alt="" style="width:100%;border-radius:6px" onerror="this.style.display='none'"><span>${esc(b.desc || b.file)}</span></button>`).join('')}</div>`
        : '<div class="muted small">Sua biblioteca de B-roll está vazia. Adicione em Biblioteca.</div>'}`;
    bindInsp = () => {
      $$('[data-w]').forEach(s => {
        s.onclick = () => { const i = +s.dataset.w, w = W[i]; const isCut = (w.cut && !E.uncuts.has(i)) || E.cuts.has(i);
          if (isCut) { if (E.cuts.has(i)) E.cuts.delete(i); else E.uncuts.add(i); } else { if (E.uncuts.has(i)) E.uncuts.delete(i); else E.cuts.add(i); } draw(); };
        s.ondblclick = () => { const i = +s.dataset.w; const v = prompt('Corrigir palavra', E.texts[i] ?? W[i].w); if (v !== null && v.trim()) { E.texts[i] = v.trim(); draw(); } };
      });
      $('#e-zoom').onchange = e => commit(p => { const Z = [1.0, 1.14, 1.0, 1.22, 1.07, 1.16]; p.segments.forEach((s, k) => s.zoom = e.target.checked ? Z[k % Z.length] : 1.0); }, true);
      $$('[data-add]').forEach(b => b.onclick = () => commit(p => { const id = uid(); p.broll.push({ id, file: b.dataset.add, t: +now().toFixed(2), d: 3 }); E.sel = { type: 'broll', id }; }, true));
    };
    return h;
  }
  function tabColor() {
    const c = P().color;
    const h = `<div class="kicker">Cor do vídeo</div><div class="list-opt">${Object.entries(GRADE_TXT).map(([k, v]) => `<button class="${c.grade === k ? 'on' : ''}" data-g="${k}"><b>${v[0]}</b><span>${v[1]}</span></button>`).join('')}</div>
      <label class="f">LUT<select id="c-lut"><option value="">Nenhuma</option>${ST.library.luts.map(l => `<option ${c.lut === l.file ? 'selected' : ''}>${esc(l.file)}</option>`).join('')}</select></label>
      ${c.lut ? slider('Intensidade da LUT', 'c-mix', c.lut_mix ?? 0.7, 0, 1, 0.05) : ''}
      <label class="ck"><input type="checkbox" id="c-grain" ${c.grain ? 'checked' : ''}> Granulado de filme</label>
      <label class="ck"><input type="checkbox" id="c-shade" ${P().style.shade !== false ? 'checked' : ''}> Escurecer topo e base para o texto aparecer</label>`;
    bindInsp = () => {
      $$('[data-g]').forEach(b => b.onclick = () => commit(p => p.color.grade = b.dataset.g, true));
      $('#c-lut').onchange = e => commit(p => p.color.lut = e.target.value || null, true);
      bindSlider('c-mix', (p, v) => p.color.lut_mix = v, true);
      $('#c-grain').onchange = e => commit(p => p.color.grain = e.target.checked, true);
      $('#c-shade').onchange = e => commit(p => p.style.shade = e.target.checked, true);
    };
    return h;
  }
  function tabText() {
    const T = P().titles, c = P().captions;
    const h = `<div class="row"><div class="kicker grow">Títulos · ${T.length}</div><button class="btn sm" id="t-add">+ No cursor</button></div>
      <div class="list-opt">${T.map(t => `<button data-t="${t.id}"><b>${esc((t.text || (t.items || []).map(i => i.text).join(' · ') || '—').replace(/\*/g, ''))}</b><span>${TITLE_KINDS[t.kind] || t.kind} · ${fmt(t.t)}</span></button>`).join('')}</div>
      <div class="kicker">Legendas</div>
      <label class="ck"><input type="checkbox" id="k-on" ${c.on !== false ? 'checked' : ''}> Mostrar legendas</label>
      <div class="seg light" role="group" aria-label="Estilo da legenda"><button data-cm="normal" class="${c.mode !== 'mini' ? 'on' : ''}">Destaque palavra</button><button data-cm="mini" class="${c.mode === 'mini' ? 'on' : ''}">Mini</button></div>
      <label class="ck"><input type="checkbox" id="k-up" ${c.upper ? 'checked' : ''}> Caixa alta</label>
      <label class="ck"><input type="checkbox" id="k-hide" ${c.hide_with_titles ? 'checked' : ''}> Esconder quando tem título</label>
      ${slider('Palavras por vez', 'k-words', c.words || 3, 1, 6, 1)}${slider('Tamanho', 'k-size', c.size || 66, 30, 100, 2)}${slider('Altura na tela', 'k-y', c.y || 1290, 900, 1700, 10)}`;
    bindInsp = () => {
      $('#t-add').onclick = () => $('#addt').click();
      $$('[data-t]').forEach(b => b.onclick = () => { E.sel = { type: 'titles', id: b.dataset.t }; $('#vid').currentTime = findSel().t + 0.3; draw(); });
      $('#k-on').onchange = e => commit(p => p.captions.on = e.target.checked);
      $('#k-up').onchange = e => commit(p => p.captions.upper = e.target.checked);
      $('#k-hide').onchange = e => commit(p => p.captions.hide_with_titles = e.target.checked);
      $$('[data-cm]').forEach(b => b.onclick = () => commit(p => { p.captions.mode = b.dataset.cm; if (b.dataset.cm === 'mini') Object.assign(p.captions, { size: 40, y: 1180 }); else Object.assign(p.captions, { size: 66, y: 1290 }); }));
      ['k-words', 'k-size', 'k-y'].forEach(id => { const e = $('#' + id); const key = { 'k-words': 'words', 'k-size': 'size', 'k-y': 'y' }[id];
        e.oninput = () => { $('#' + id + '-v').textContent = e.value; P().captions[key] = +e.value; O = makeOverlay(P()); tick(true); };
        e.onchange = () => commit(p => p.captions[key] = +e.value); });
    };
    return h;
  }
  function tabSound() {
    const a = P().audio;
    const h = `<div class="kicker">Música</div><select id="s-music"><option value="" ${!a.music ? 'selected' : ''}>Sem música</option><option value="synth" ${a.music === 'synth' ? 'selected' : ''}>Trilha sintetizada</option>${ST.library.music.map(m => `<option ${a.music === m.file ? 'selected' : ''}>${esc(m.file)}</option>`).join('')}</select>
      ${slider('Volume da música', 's-mv', a.music_vol, 0, 1.5, 0.05)}${slider('Volume dos efeitos', 's-fv', a.sfx_vol, 0, 1.5, 0.05)}${slider('Volume da voz', 's-vv', a.voice_vol, 0.3, 2, 0.05)}
      <div class="muted small">A música abaixa sozinha quando você fala. O volume final fica no padrão do Instagram (-14 LUFS).</div>
      <div class="kicker">Remover ruído da voz</div>
      <div class="seg" id="s-dn">${DN.map(([k, t]) => `<button data-dn="${k}" class="${(a.denoise || 'off') === k ? 'on' : ''}">${t}</button>`).join('')}</div>
      <div class="muted small">Tira chiado, ar-condicionado, ventilador e barulho de fundo constante. Forte limpa mais, mas pode deixar a voz um pouco metálica.</div>
      <div class="row" style="gap:6px"><button class="btn sm" id="dn-a">${ICON.play} Ouvir antes</button><button class="btn sm" id="dn-b">${ICON.play} Ouvir depois</button><span class="muted small">6 s · no seu PC</span></div>
      <div class="kicker">Efeito no cursor (${fmt(now())})</div>
      <div class="row" style="gap:6px">${SFX_KINDS.map(k => `<button class="btn sm" data-sfx="${k}">${k}</button>`).join('')}${ST.library.sfx.map(x => `<button class="btn sm" data-sfxf="${esc(x.file)}">${esc(x.file)}</button>`).join('')}</div>`;
    bindInsp = () => {
      $('#s-music').onchange = e => commit(p => p.audio.music = e.target.value || null, true);
      $$('[data-dn]').forEach(b => b.onclick = () => { $$('[data-dn]').forEach(x => x.classList.toggle('on', x === b)); commit(p => p.audio.denoise = b.dataset.dn, true); });
      const t0 = ((P().segments[0] || {}).in || 0).toFixed(1);
      $('#dn-a').onclick = () => playClip(`/midia/projetos/${pid}/ruido?f=off:${t0}`);
      $('#dn-b').onclick = () => { const l = P().audio.denoise || 'off'; if (l === 'off') return toast('Escolha um nível (Leve, Médio ou Forte) para ouvir o depois'); playClip(`/midia/projetos/${pid}/ruido?f=${l}:${t0}`); };
      bindSlider('s-mv', (p, v) => p.audio.music_vol = v, true); bindSlider('s-fv', (p, v) => p.audio.sfx_vol = v, true); bindSlider('s-vv', (p, v) => p.audio.voice_vol = v, true);
      $$('[data-sfx]').forEach(b => b.onclick = () => commit(p => { p.sfx.push({ id: uid(), t: +now().toFixed(2), kind: b.dataset.sfx }); p.sfx.sort((x, y) => x.t - y.t); }, true));
      $$('[data-sfxf]').forEach(b => b.onclick = () => commit(p => { p.sfx.push({ id: uid(), t: +now().toFixed(2), kind: 'file', file: b.dataset.sfxf }); p.sfx.sort((x, y) => x.t - y.t); }, true));
    };
    return h;
  }
  function tabBrand() {
    const s = P().style;
    const h = `<div class="kicker">Estilo deste vídeo</div>
      <div class="row"><label class="f">Destaque<input type="color" id="y-acc" value="${esc(s.accent)}"></label><label class="f">Cor clara<input type="color" id="y-cream" value="${esc(s.cream)}"></label></div>
      <label class="f">Fonte de impacto<select id="y-disp">${fontOpts(s.display_font)}</select></label>
      <label class="f">Fonte elegante<select id="y-serif">${fontOpts(s.serif_font)}</select></label>
      <label class="f">Fonte das legendas<select id="y-bold">${fontOpts(s.bold_font)}</select></label>
      <label class="f">Aplicar uma marca salva<select id="y-id"><option value="">Escolha…</option>${ST.identities.map(i => `<option value="${esc(i.id)}">${esc(i.name)}</option>`).join('')}</select></label>
      <button class="btn" id="y-save">Salvar como marca</button><button class="btn" id="y-tpl">Salvar estilo como modelo</button>`;
    bindInsp = () => {
      const on = (id, k) => { const e = $('#' + id); e.oninput = () => { P().style[k] = e.value; tick(true); }; e.onchange = () => commit(p => p.style[k] = e.value); };
      on('y-acc', 'accent'); on('y-cream', 'cream'); on('y-disp', 'display_font'); on('y-serif', 'serif_font'); on('y-bold', 'bold_font');
      $('#y-id').onchange = e => { const i = ST.identities.find(x => x.id === e.target.value); if (i) commit(p => { Object.assign(p.style, { accent: i.accent, cream: i.cream, display_font: i.display_font, serif_font: i.serif_font, bold_font: i.bold_font }); p.color.grade = i.grade || p.color.grade; p.color.lut = i.lut || null; }, true); };
      $('#y-save').onclick = async () => { const name = prompt('Nome da marca', E.project.name); if (!name) return;
        await api('/api/identidades', { method: 'POST', body: { name, accent: s.accent, cream: s.cream, display_font: s.display_font, serif_font: s.serif_font, bold_font: s.bold_font, grade: P().color.grade, lut: P().color.lut, music: P().audio.music } }); await loadState(); toast('Marca salva'); };
      $('#y-tpl').onclick = () => saveTemplateFrom(null);
    };
    return h;
  }

  // ------------- linha do tempo
  function drawTimeline() {
    const tli = $('#tli'); const T = total(); const px = E.pxs; const width = Math.max(600, T * px + 40); const starts = O.starts;
    let ruler = ''; const step = px >= 80 ? 1 : px >= 30 ? 2 : 5;
    for (let s = 0; s <= T + 0.01; s += step) ruler += `<span style="left:${s * px}px">${fmt(s).slice(0, 5)}</span>`;
    const clip = (type, it, cls, label, extra = '') => `<div class="clip ${cls} ${E.sel && E.sel.type === type && E.sel.id === it.id ? 'sel' : ''}" data-type="${type}" data-id="${it.id}" style="left:${it.t * px}px;width:${Math.max(6, (it.d ?? 0.3) * px)}px${extra}" title="${esc(label)}">${'d' in it ? '<i class="h l"></i>' : ''}${esc(label)}${'d' in it ? '<i class="h r"></i>' : ''}</div>`;
    const titles = P().titles.filter(t => t.kind !== 'badge').map(t => clip('titles', t, 'c-title', (t.text || (t.items || []).map(i => i.text).join(' · ') || TITLE_KINDS[t.kind]).replace(/\*/g, '')));
    const badges = P().titles.filter(t => t.kind === 'badge').map(t => clip('titles', t, 'c-badge', t.text));
    const br = P().broll.map(b => clip('broll', b, 'c-broll', b.file));
    const sfx = P().sfx.map(s => clip('sfx', s, 'c-sfx', s.kind === 'file' ? s.file : s.kind, ';width:' + Math.max(18, 0.35 * px) + 'px'));
    const segs = P().segments.map((s, k) => { const L = Math.max(1, Math.round((s.out - s.in) * (P().fps || 30))) / (P().fps || 30);
      return `<div class="clip c-seg ${E.sel && E.sel.type === 'seg' && E.sel.idx === k ? 'sel' : ''}" data-type="seg" data-idx="${k}" style="left:${starts[k] * px}px;width:${Math.max(4, L * px - 1)}px"><i class="h l"></i>${(s.zoom || 1) > 1.01 ? '⤢ ' : ''}${L.toFixed(1)}s<i class="h r"></i></div>`; });
    const caps = (P().captions.on !== false) ? O.chunks.map(c => `<div class="clip c-cap" style="left:${c[0][0] * px}px;width:${Math.max(4, (c.end - c[0][0]) * px - 1)}px">${esc(c.map(w => w[2]).join(' '))}</div>`) : [];
    const mus = P().audio.music ? `<div class="clip c-music" style="left:0;width:${T * px}px">${P().audio.music === 'synth' ? 'Trilha sintetizada' : esc(P().audio.music)}</div>` : '';
    tli.style.width = width + 84 + 'px';
    tli.innerHTML = `<div class="ruler" id="ruler" style="width:${width}px">${ruler}</div>
      <div class="track"><span class="name">TEXTO</span><div class="lane" style="width:${width}px">${titles.join('')}</div></div>
      ${badges.length ? `<div class="track" style="height:22px"><span class="name">SELO</span><div class="lane" style="width:${width}px;height:18px">${badges.join('')}</div></div>` : ''}
      <div class="track"><span class="name">LEGENDA</span><div class="lane" style="width:${width}px;height:18px">${caps.join('')}</div></div>
      <div class="track"><span class="name">B-ROLL</span><div class="lane" style="width:${width}px">${br.join('')}</div></div>
      <div class="track"><span class="name">VÍDEO</span><div class="lane tall" style="width:${width}px">${segs.join('')}</div></div>
      <div class="track"><span class="name">EFEITOS</span><div class="lane" style="width:${width}px">${sfx.join('')}</div></div>
      <div class="track"><span class="name">MÚSICA</span><div class="lane" style="width:${width}px">${mus}</div></div>
      <div class="playhead" id="ph" style="left:${84 + now() * px}px"></div>`;
    $('#ruler').onmousedown = e => { const seek = ev => { const r = $('#ruler').getBoundingClientRect(); $('#vid').currentTime = Math.max(0, Math.min(T, (ev.clientX - r.left) / px)); tick(true); };
      seek(e); const mv = ev => seek(ev); const up = () => { removeEventListener('mousemove', mv); removeEventListener('mouseup', up); }; addEventListener('mousemove', mv); addEventListener('mouseup', up); };
    $$('.clip[data-type]', tli).forEach(el => el.onmousedown = e => dragClip(e, el));
  }
  function movePlayhead() { const ph = $('#ph'); if (ph) ph.style.left = (84 + now() * E.pxs) + 'px'; }
  function snapPoints(exceptId) { const pts = [now(), 0, total(), ...O.starts]; ['titles', 'broll'].forEach(k => P()[k].forEach(x => { if (x.id !== exceptId) pts.push(x.t, x.t + x.d); })); return pts; }
  function dragClip(e, el) {
    e.preventDefault(); e.stopPropagation();
    const type = el.dataset.type; const edge = e.target.classList.contains('l') ? 'l' : e.target.classList.contains('r') ? 'r' : 'm';
    E.sel = type === 'seg' ? { type, idx: +el.dataset.idx } : { type, id: el.dataset.id };
    const before = clone(P()); const it = findSel(); const x0 = e.clientX; const px = E.pxs; const orig = clone(it); let moved = false;
    const pts = snapPoints(it.id); const snap = v => { if (!E.snap) return v; for (const p of pts) if (Math.abs(p - v) * px < 7) return p; return v; };
    const mv = ev => {
      const dt = (ev.clientX - x0) / px; if (Math.abs(ev.clientX - x0) > 2) moved = true; if (!moved) return;
      if (type === 'seg') { if (edge === 'l') it.in = Math.min(orig.out - 0.1, Math.max(0, orig.in + dt)); else if (edge === 'r') it.out = Math.max(orig.in + 0.1, Math.min(P().sources[it.src || 0].dur || 1e9, orig.out + dt)); else return; O = makeOverlay(P()); }
      else if (edge === 'm') { let t = Math.max(0, orig.t + dt); if ('d' in it) { const a = snap(t), b = snap(t + it.d) - it.d; t = Math.abs(a - t) <= Math.abs(b - t) ? a : b; } else t = snap(t);
        it.t = +t.toFixed(3); const d = it.t - orig.t; if (it.items) it.items = orig.items.map(x => ({ ...x, at: +(x.at + d).toFixed(3) })); }
      else if (edge === 'l') { const end = orig.t + orig.d; const t = Math.min(end - 0.3, Math.max(0, snap(orig.t + dt))); it.t = +t.toFixed(3); it.d = +(end - t).toFixed(3); }
      else it.d = +Math.max(0.3, snap(orig.t + orig.d + dt) - orig.t).toFixed(3);
      drawTimeline(); tick(true);
    };
    const up = () => {
      removeEventListener('mousemove', mv); removeEventListener('mouseup', up);
      if (moved) { E.undo.push(before); E.redo = []; if (type !== 'titles') E.needRender = true; if (type !== 'seg') P()[type].sort((a, b) => a.t - b.t); autosave(); }
      else if (type !== 'seg') $('#vid').currentTime = it.t + 0.05;
      draw();
    };
    addEventListener('mousemove', mv); addEventListener('mouseup', up);
  }
  function deleteSel() {
    if (!E.sel) return toast('Selecione algo na linha do tempo');
    const s = E.sel; commit(p => { if (s.type === 'seg') { if (p.segments.length > 1) p.segments.splice(s.idx, 1); } else p[s.type] = p[s.type].filter(x => x.id !== s.id); }, s.type !== 'titles');
    E.sel = null; draw();
  }
  function splitAtPlayhead() {
    const t = now(); const st = O.starts; const k = st.findIndex((s, i) => t > s + 0.05 && (i === st.length - 1 || t < st[i + 1] - 0.05)); if (k < 0) return;
    const seg = P().segments[k]; const off = t - st[k]; if (off < 0.1 || seg.out - seg.in - off < 0.1) return toast('Muito perto da borda do trecho');
    commit(p => { const a = p.segments[k]; const b = { ...a, in: +(a.in + off).toFixed(3) }; a.out = +(a.in + off).toFixed(3); p.segments.splice(k + 1, 0, b); E.sel = { type: 'seg', idx: k + 1 }; }, true);
  }

  // ------------- exportar
  function exportDialog() {
    const X = { formats: new Set(E.project.formats || ['9:16']), quality: 'alta', srt: false, cover: true, burn: P().captions.on !== false, drive: !!ST.drive && ST.settings.drive_exports !== false };
    const m = modal('', 'wide');
    const dr = () => {
      m.el.innerHTML = `<div class="row"><h2 class="grow">Exportar</h2><button class="btn ghost sm" id="x-close">Fechar</button></div>
        <div class="grid" style="grid-template-columns:repeat(3,1fr);gap:12px">${[['9:16', '9 / 16'], ['1:1', '1 / 1'], ['16:9', '16 / 9']].map(([f, ar]) => `<button class="opt ${X.formats.has(f) ? 'on' : ''}" data-xf="${f}" aria-pressed="${X.formats.has(f)}" style="align-items:center">
          <div style="width:100%;display:flex;justify-content:center;height:150px;align-items:center"><div style="aspect-ratio:${ar};height:${f === '16:9' ? 'auto' : '100%'};width:${f === '16:9' ? '100%' : 'auto'};max-height:150px;background:#CBD1DA url('/midia/projetos/${pid}/capa') center/cover;border-radius:8px"></div></div><b>${f}</b></button>`).join('')}</div>
        <div class="row"><span class="kicker">Qualidade</span><div class="seg light">${[['alta', 'Alta'], ['rapida', 'Rápida']].map(([k, v]) => `<button data-xq="${k}" class="${X.quality === k ? 'on' : ''}">${v}</button>`).join('')}</div></div>
        <div class="col" style="gap:8px"><label class="ck"><input type="checkbox" id="x-burn" ${X.burn ? 'checked' : ''}> Legendas no vídeo</label>
          <label class="ck"><input type="checkbox" id="x-srt" ${X.srt ? 'checked' : ''}> Arquivo de legenda (.srt)</label>
          <label class="ck"><input type="checkbox" id="x-cover" ${X.cover ? 'checked' : ''}> Capa (.jpg)</label></div>
        ${ST.drive ? `<div class="card col" style="background:var(--white);border:1.5px solid var(--accent);gap:6px"><label class="ck" style="font-weight:600"><input type="checkbox" id="x-drive" ${X.drive ? 'checked' : ''}> Salvar também no Google Drive</label>
          <span class="small" style="display:flex;gap:8px;align-items:center"><i class="dot"></i>${esc(ST.drive)}${ST.drive.includes('\\') ? '\\' : '/'}${esc(E.project.name)}</span>
          <span class="muted small">Vídeos, capa e texto do post. O Google Drive do seu PC envia para a nuvem sozinho.</span></div>`
          : `<p class="muted small" style="margin:0">Google Drive não encontrado neste PC (veja em Configurações).</p>`}
        <p class="muted small">Os arquivos vão para a pasta do projeto e baixam no fim. Exportar é feito no seu PC: 0 tokens.</p>
        <div class="row"><button class="btn" id="x-tpl">Salvar o estilo como modelo</button><span class="grow"></span><button class="btn primary" id="x-go">Exportar ${X.formats.size} formato(s)</button></div>`;
      $('#x-close').onclick = m.close;
      $$('[data-xf]').forEach(b => b.onclick = () => { const f = b.dataset.xf; if (X.formats.has(f) && X.formats.size > 1) X.formats.delete(f); else X.formats.add(f); dr(); });
      $$('[data-xq]').forEach(b => b.onclick = () => { X.quality = b.dataset.xq; dr(); });
      $('#x-burn').onchange = e => X.burn = e.target.checked; $('#x-srt').onchange = e => X.srt = e.target.checked; $('#x-cover').onchange = e => X.cover = e.target.checked; if ($('#x-drive')) $('#x-drive').onchange = e => X.drive = e.target.checked;
      $('#x-tpl').onclick = () => saveTemplateFrom(null);
      $('#x-go').onclick = async () => {
        m.close();
        try {
          await saveWords();
          if (X.burn !== (P().captions.on !== false)) { P().captions.on = X.burn; await api(`/api/projetos/${pid}/plano`, { method: 'PUT', body: P() }); }
          const before = (E.project.exports || []).length;
          const rr = await api(`/api/projetos/${pid}/exportar`, { method: 'POST', body: { formats: [...X.formats], quality: X.quality, srt: X.srt, cover: X.cover, drive: X.drive } });
          await runJob(rr.job, 'Exportando');
          (E.project.exports || []).slice(before).forEach((n, k) => setTimeout(() => { const a = document.createElement('a'); a.href = `/midia/projetos/${pid}/exportado?f=${encodeURIComponent(n)}`; a.download = n; document.body.appendChild(a); a.click(); a.remove(); }, k * 600));
          toast(X.drive ? 'Pronto. Os arquivos estão baixando e foram para o Google Drive.' : 'Pronto. Os arquivos estão baixando.');
        } catch (e) { toast(e.message, 6000); }
      };
    };
    dr();
  }

  shell(); draw();
}

// ---------------------------------------------------------------- modelos
async function pageTemplates() {
  const T = await api('/api/modelos');
  APP.innerHTML = layout('modelos', `<h1>Modelos</h1>
    <p class="muted" style="margin:0">Um modelo guarda ritmo, títulos, legendas, cor e som. Com modelo, o Claude responde mais curto (menos tokens).</p>
    <section class="card col"><h2>Criar a partir de um vídeo de referência</h2>
      <p class="muted small" style="margin:0">O Corte. mede no seu PC os cortes, o ritmo e o volume e tira quadros do vídeo. Depois uma chamada curta ao Claude descreve o estilo.</p>
      <div class="row"><input type="text" id="rn" placeholder="Nome do modelo, ex.: Bloqueio sem dó" style="flex:1"><label class="btn"><input type="file" id="rf" accept="video/*" hidden>Escolher vídeo</label></div>
      <span class="muted small" id="rfn"></span>
      <div class="row"><span class="grow"></span><button class="btn primary" id="rgo" disabled>Analisar referência</button></div></section>
    <div class="grid" style="grid-template-columns:repeat(auto-fill,minmax(280px,1fr))">${T.map(t => `<section class="card col" style="gap:8px">
      <div class="row"><b class="grow">${esc(t.name)}</b><button class="link" data-del="${esc(t.id)}">Apagar</button></div>
      <span class="muted small">${esc(t.summary || '')}</span>
      ${t.spec ? `<details><summary class="small">Ver detalhes</summary><pre class="prompt">${esc(JSON.stringify(t.spec, null, 1))}</pre></details>` : ''}</section>`).join('') || '<div class="muted">Nenhum modelo ainda.</div>'}</div>`);
  let file = null;
  $('#rf').onchange = e => { file = e.target.files[0]; $('#rfn').textContent = file ? file.name : ''; $('#rgo').disabled = !file; };
  $('#rgo').onclick = async () => {
    const fd = new FormData(); fd.append('file', file); fd.append('name', $('#rn').value || file.name.replace(/\.[^.]+$/, ''));
    try { const r = await api('/api/modelos/referencia', { method: 'POST', body: fd }); const j = await jobModal(r.job, 'Analisando a referência');
      if (j.status === 'error') toast(j.msg, 6000); else toast('Modelo criado'); route(); } catch (e) { toast(e.message, 6000); }
  };
  $$('[data-del]').forEach(b => b.onclick = async () => { if (!confirm('Apagar este modelo?')) return; await api('/api/modelos/' + b.dataset.del, { method: 'DELETE' }); route(); });
}

// ---------------------------------------------------------------- biblioteca
const LIBK = [['broll', 'B-roll', 'video/*', 'Vídeos de apoio. Escreva o que aparece: o Claude usa a descrição para escolher.'],
  ['music', 'Músicas', 'audio/*', 'Trilhas para usar de fundo.'], ['sfx', 'Efeitos', 'audio/*', 'Sons curtos (whoosh, pop…).'],
  ['luts', 'LUTs', '.cube', 'Arquivos .cube de cor.'], ['fonts', 'Fontes', '.ttf,.otf', 'Fontes para títulos e legendas.']];
function pageLibrary() {
  const tab = (location.hash.split('/')[2]) || 'broll';
  const [k, nm, acc, help] = LIBK.find(x => x[0] === tab) || LIBK[0];
  const items = ST.library[k];
  APP.innerHTML = layout('biblioteca', `<h1>Biblioteca</h1>
    <div class="seg light" role="tablist">${LIBK.map(([kk, n]) => `<button role="tab" aria-selected="${kk === k}" class="${kk === k ? 'on' : ''}" data-lt="${kk}">${n}</button>`).join('')}</div>
    <section class="card col"><span class="muted">${help}</span>
      <div class="row">${k === 'broll' ? '<input type="text" id="ld" placeholder="O que aparece nesses vídeos? (opcional)" style="flex:1">' : ''}<label class="btn primary"><input type="file" id="lf" accept="${acc}" multiple hidden>Adicionar</label></div></section>
    <div class="col" style="gap:8px">${items.map(x => `<div class="card row" style="padding:10px 14px">
      ${k === 'broll' ? `<img src="/midia/biblioteca/broll/.${encodeURIComponent(x.file)}.jpg" alt="" style="width:54px;height:54px;object-fit:cover;border-radius:8px" onerror="this.style.visibility='hidden'">` : ''}
      <b style="min-width:160px">${esc(x.file)}</b>${k === 'broll' ? `<input type="text" data-desc="${esc(x.file)}" value="${esc(x.desc)}" placeholder="Descrição" style="flex:1">` : '<span class="grow"></span>'}
      <button class="link" data-ldel="${esc(x.file)}">Apagar</button></div>`).join('') || '<div class="muted">Vazio.</div>'}</div>`);
  $$('[data-lt]').forEach(b => b.onclick = () => location.hash = '#/biblioteca/' + b.dataset.lt);
  $('#lf').onchange = async e => { const fd = new FormData(); [...e.target.files].forEach(f => fd.append('files', f)); const d = $('#ld'); fd.append('desc', d ? d.value : '');
    try { await api('/api/biblioteca/' + k, { method: 'POST', body: fd }); toast('Adicionado'); route(); } catch (x) { toast(x.message); } };
  $$('[data-desc]').forEach(i => i.onchange = () => api(`/api/biblioteca/${k}/${encodeURIComponent(i.dataset.desc)}/descricao`, { method: 'POST', body: { desc: i.value } }).then(() => toast('Descrição salva')));
  $$('[data-ldel]').forEach(b => b.onclick = async () => { if (!confirm('Apagar ' + b.dataset.ldel + '?')) return; await api(`/api/biblioteca/${k}/${encodeURIComponent(b.dataset.ldel)}`, { method: 'DELETE' }); route(); });
}

// ---------------------------------------------------------------- marca
function pageBrand() {
  const I = ST.identities;
  APP.innerHTML = layout('marca', `<h1>Marca</h1><p class="muted" style="margin:0">Cores e fontes que entram em todo vídeo.</p>
    <div class="grid" style="grid-template-columns:repeat(auto-fill,minmax(320px,1fr))">${I.map(i => `<section class="card col" data-iid="${esc(i.id)}">
      <label class="f">Nome<input type="text" data-k="name" value="${esc(i.name)}"></label>
      <div class="row"><label class="f">Destaque<input type="color" data-k="accent" value="${esc(i.accent)}"></label><label class="f">Cor clara<input type="color" data-k="cream" value="${esc(i.cream)}"></label></div>
      <label class="f">Fonte de impacto<select data-k="display_font">${fontOpts(i.display_font)}</select></label>
      <label class="f">Fonte elegante<select data-k="serif_font">${fontOpts(i.serif_font)}</select></label>
      <label class="f">Fonte das legendas<select data-k="bold_font">${fontOpts(i.bold_font)}</select></label>
      <label class="f">Cor do vídeo<select data-k="grade">${Object.entries(GRADE_TXT).map(([k, v]) => `<option value="${k}" ${i.grade === k ? 'selected' : ''}>${v[0]}</option>`).join('')}</select></label>
      <div class="row"><button class="btn primary" data-save>Salvar</button>${I.length > 1 ? '<button class="btn danger" data-idel>Apagar</button>' : ''}</div></section>`).join('')}</div>
    <div><button class="btn" id="newi">+ Nova marca</button></div>`);
  $$('[data-iid]').forEach(c => {
    const get = () => { const o = { ...I.find(i => i.id === c.dataset.iid) }; $$('[data-k]', c).forEach(e => o[e.dataset.k] = e.value); return o; };
    $('[data-save]', c).onclick = async () => { await api('/api/identidades', { method: 'POST', body: get() }); toast('Marca salva'); };
    const d = $('[data-idel]', c); if (d) d.onclick = async () => { if (!confirm('Apagar esta marca?')) return; await api('/api/identidades/' + c.dataset.iid, { method: 'DELETE' }); route(); };
  });
  $('#newi').onclick = async () => { await api('/api/identidades', { method: 'POST', body: { ...I[0], id: undefined, name: 'Nova marca' } }); route(); };
}

// ---------------------------------------------------------------- restaurar do Drive
function restoreDialog(D) {
  const m = modal('');
  const have = new Set((ST.projects || []).map(p => p.id));
  m.el.innerHTML = `<div class="row"><h2 class="grow">Restaurar do Drive</h2><button class="btn ghost sm" id="rx">Fechar</button></div>
    ${(D.copies || []).length ? `<div class="col" style="gap:8px">${D.copies.map(c => `<div class="card row" style="background:var(--white);padding:10px 12px"><div class="grow"><b>${esc(c.name)}</b><div class="muted small">${c.t ? 'cópia de ' + dayhm(c.t) : ''} · ${c.videos ? 'com os vídeos' : 'só a edição'}</div></div>
      <button class="btn sm ${have.has(c.id) ? '' : 'primary'}" data-rs="${esc(c.id)}">${have.has(c.id) ? 'Trazer de novo' : 'Restaurar'}</button></div>`).join('')}</div>` : '<p class="muted">Nenhuma cópia no Drive ainda.</p>'}`;
  $('#rx').onclick = m.close;
  $$('[data-rs]', m.el).forEach(b => b.onclick = async () => {
    if (have.has(b.dataset.rs) && !confirm('Este projeto já está aqui. Trocar pela cópia do Drive?')) return;
    const r = await api('/api/drive/restaurar', { method: 'POST', body: { id: b.dataset.rs } }); m.close();
    toast(r.missing.length ? 'Projeto restaurado. Falta repor os vídeos originais.' : 'Projeto restaurado'); location.hash = '#/p/' + r.id;
  });
}

// ---------------------------------------------------------------- configurações
async function pageSettings() {
  const s = ST.settings, u = ST.usage, G = await api('/api/gosto');
  let C = { available: ST.claude_cli, path: ST.claude_path, version: null };
  const D = await api('/api/drive').catch(() => ({ found: false }));
  const seg = (x) => `<div class="meter two" role="meter" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${x.pct}"><i class="out" style="width:${Math.min(100, x.outside_pct)}%"></i><i style="width:${Math.min(100 - Math.min(100, x.outside_pct), x.corte_pct)}%"></i></div>`;
  const legend = (x, outLbl) => `<div class="row small" style="gap:6px 14px"><span class="lg"><i class="sw out"></i>${outLbl}: ${pctTxt(x.outside_pct)}</span><span class="lg"><i class="sw"></i>Corte.: ${pctTxt(x.corte_pct)}</span></div>`;
  const card = (title, resetTxt, x, outLbl, sub, extra) => `<div class="card col" style="background:var(--white);gap:10px"><div class="row"><b>${title}</b><span class="grow"></span><span style="color:var(--accent-t2);font-weight:600">${resetTxt}</span></div>
      <div class="row" style="align-items:baseline;gap:8px"><span style="font-family:var(--display);font-size:30px;font-weight:800" class="num">${pctTxt(x.pct)}</span><span class="muted">usado${extra || ''}</span></div>
      ${seg(x)}${legend(x, outLbl)}<span class="muted small" style="line-height:1.45">${sub}</span></div>`;
  const win = u.window, wk = u.week;
  const left = win.active ? Math.max(0, Math.round((win.resets * 1000 - Date.now()) / 60000)) : 0;
  const srcTxt = { conta: 'acertado com a sua conta', claude_code: 'achada no histórico do Claude Code deste PC', corte: 'no primeiro pedido do Corte.', aviso: 'pelo aviso do Claude' }[win.source] || '';
  const calAgo = u.calibrated_at ? hm(u.calibrated_at) : null;
  const perEdit = toPct(8000);
  const warn = win.active && win.pct + perEdit > (u.stop_5h_pct || 90);
  const DIAS_C = DIAS;
  APP.innerHTML = layout('config', `<h1>Configurações</h1>
    <section class="card row" id="cc"><i class="dot ${C.available ? '' : 'off'}"></i><div class="grow"><b style="font-size:15px">${C.available ? 'Claude Code conectado' : 'Claude Code não encontrado'}</b>
      <div class="muted small" id="ccinfo">${C.available ? 'Usa a sua assinatura · ' + esc(C.path || '') : 'Instale pelo PowerShell: irm https://claude.ai/install.ps1 | iex — depois rode claude uma vez para entrar.'}</div></div>
      <button class="btn" id="test">Testar conexão</button></section>
    <section class="card col" style="gap:16px"><div class="row" style="align-items:baseline"><h2>Uso do Claude</h2><span class="muted">a mesma janela de 5 horas e a mesma semana da sua conta</span><span class="grow"></span>
        ${calAgo ? `<span class="tag ok">Acertado com a sua conta às ${calAgo}</span>` : `<span class="tag warn">Aproximado · acerte com a sua conta abaixo</span>`}</div>
      ${u.blocked ? `<div class="banner bad"><b>O Claude avisou que o limite acabou.</b><span class="grow"></span>Libera ${dayhm(u.blocked.until)}</div>` : ''}
      <div class="grid" style="grid-template-columns:repeat(auto-fit,minmax(300px,1fr))">
        ${card('Janela de 5 horas', win.active ? 'reinicia às ' + hm(win.resets) : 'sem janela aberta', win, 'Chat e Claude Code',
          win.active ? `Começou às <b style="color:var(--text)">${hm(win.start)}</b>${srcTxt ? ', ' + srcTxt : ''}.` : 'A janela abre na sua próxima mensagem ao Claude (aqui ou no chat).',
          win.active ? ` · faltam ${left >= 60 ? Math.floor(left / 60) + 'h' + String(left % 60).padStart(2, '0') : left + ' min'}` : '')}
        ${card('Semana', 'reinicia ' + dayhm(wk.resets), wk, 'Fora do Corte.', `${wk.edits} edições e ${wk.adjusts} ajustes nesta semana`)}
      </div>
      <div class="row" style="gap:14px 22px;padding-top:12px;border-top:1px solid var(--line4)">
        <label class="row" style="gap:8px"><b>O Corte. para em</b><input type="number" id="p5" min="5" max="100" value="${s.stop_5h_pct}" style="width:64px">% da janela de 5h</label>
        <label class="row" style="gap:8px"><b>e em</b><input type="number" id="pw" min="5" max="100" value="${s.stop_week_pct}" style="width:64px">% da semana</label>
        <span class="muted small">Deixa uma folga para você usar o chat.</span><span class="grow"></span><button class="btn primary" id="saveu">Salvar</button></div>
      ${warn ? `<div class="banner warn"><b>Pouco espaço na janela.</b><span class="grow">Uma edição nova usa ~${pctTxt(perEdit)} da janela. Os próximos vídeos entram na fila e começam às ${hm(win.resets)}.</span></div>` : ''}
      <div class="row" style="gap:16px"><label class="ck"><input type="checkbox" id="ce" ${s.confirm_estimate ? 'checked' : ''}> Mostrar a estimativa antes de cada pedido</label>
        <label class="ck"><input type="checkbox" id="qw" ${s.queue_wait_window ? 'checked' : ''}> Fila espera a próxima janela quando chegar no limite</label>
        <label class="ck"><input type="checkbox" id="rc" ${s.read_claude_code !== false ? 'checked' : ''}> Ler o histórico do Claude Code deste PC</label></div></section>
    <section class="card col" style="gap:14px"><div class="row" style="align-items:baseline"><h2>Acertar com a sua conta</h2><span class="muted">copie de claude.ai → Configurações → Uso (ou /usage no Claude Code)</span></div>
      <div class="grid" style="grid-template-columns:repeat(auto-fit,minmax(300px,1fr))">
        <div class="card row" style="background:var(--white);gap:10px"><b style="flex:1 0 100%">Sessão atual</b>
          <label class="row" style="gap:6px">usado <input type="number" id="cs" min="0" max="100" value="${win.active ? Math.round(win.pct) : ''}" style="width:64px">%</label>
          <label class="row" style="gap:6px">reinicia às <input id="cr" placeholder="15:00" value="${win.active ? hm(win.resets) : ''}" style="width:74px"></label></div>
        <div class="card row" style="background:var(--white);gap:10px"><b style="flex:1 0 100%">Semana (todos os modelos)</b>
          <label class="row" style="gap:6px">usado <input type="number" id="cw" min="0" max="100" value="${Math.round(wk.pct)}" style="width:64px">%</label>
          <label class="row" style="gap:6px">reinicia <select id="wd">${DIAS_C.map((d, k) => `<option value="${k}" ${+s.week_reset_day === k ? 'selected' : ''}>${d}</option>`).join('')}</select><input id="wt" value="${esc(s.week_reset_time)}" style="width:70px"></label></div>
      </div>
      <div class="row"><span class="muted grow" style="line-height:1.45;min-width:260px">Leva 10 segundos. Com isso o Corte. sabe quando a janela começou e quanto você já gastou no chat. A cada acerto ele fica mais preciso.</span><button class="btn primary" id="cal">Acertar</button></div></section>
    <section class="card col" style="gap:14px"><div class="row"><h2>Google Drive</h2><span class="muted">pelo Google Drive instalado no seu PC</span><span class="grow"></span>
        ${D.found ? `<span class="tag ok">Encontrado: ${esc(D.path)}</span>` : `<span class="tag warn">Não encontrado</span>`}</div>
      ${D.found ? '' : `<p class="muted" style="margin:0">Instale o "Google Drive para computador" e entre na sua conta. Se a pasta Meu Drive ficar em outro lugar, escreva o caminho abaixo.</p>`}
      <div class="grid" style="grid-template-columns:repeat(auto-fit,minmax(300px,1fr))">
        <div class="card col" style="background:var(--white);gap:8px"><label class="ck" style="font-weight:600"><input type="checkbox" id="de" ${D.exports ? 'checked' : ''}> Vídeos exportados</label>
          <span class="muted small">Já vem marcado no Exportar. Vai para <b style="color:var(--text)">Meu Drive\\Corte\\&lt;projeto&gt;</b>.</span></div>
        <div class="card col" style="background:var(--white);gap:8px"><label class="ck" style="font-weight:600"><input type="checkbox" id="db" ${D.backup ? 'checked' : ''}> Cópia de segurança dos projetos</label>
          <label class="ck"><input type="radio" name="bk" value="0" ${D.backup_full ? '' : 'checked'}> Só a edição <span class="muted small">· leve, poucos MB</span></label>
          <label class="ck"><input type="radio" name="bk" value="1" ${D.backup_full ? 'checked' : ''}> Edição + vídeos originais <span class="muted small">· ocupa o espaço dos vídeos</span></label>
          <span class="muted small">Copia ao fechar o Corte. e a cada exportação${(D.copies || []).length ? ' · última: ' + dayhm(Math.max(...D.copies.map(c => c.t || 0))) : ''}</span></div>
      </div>
      <label class="f">Pasta do Meu Drive <span class="h">Deixe vazio para achar sozinho${D.auto ? ' (' + esc(D.auto) + ')' : ''}.</span><input type="text" id="dd" value="${esc(D.dir || '')}" placeholder="G:\\Meu Drive"></label>
      <div class="row"><span class="muted grow" style="min-width:260px">Trocou de PC? Instale o Corte. e use <b style="color:var(--text)">Restaurar do Drive</b>: os projetos voltam com a edição como estava.</span>
        <button class="btn" id="dcopy" ${D.found ? '' : 'disabled'}>Copiar agora</button><button class="btn" id="drest" ${D.found ? '' : 'disabled'}>Restaurar do Drive</button><button class="btn primary" id="dsave">Salvar</button></div></section>
    <section class="card col"><div class="row"><h2>Seu gosto</h2><span class="muted">regras que o Claude segue em toda edição</span><span class="grow"></span><button class="btn" id="addr">+ Nova regra</button></div>
      <div class="col" style="gap:8px" id="rules">${G.rules.map((r, k) => `<div class="row" style="background:var(--white);border:1px solid var(--line);border-radius:10px;padding:8px 12px"><input type="text" data-r="${k}" value="${esc(r)}" style="flex:1;border:0;padding:4px"><button class="link" data-rd="${k}">Apagar</button></div>`).join('') || '<span class="muted">Nenhuma regra ainda.</span>'}</div>
      ${G.suggestions.map(sg => `<div class="banner"><span class="grow"><b>Sugestão do Claude:</b> ${esc(sg)}</span><button class="btn sm" data-sn="${esc(sg)}">Não</button><button class="btn primary sm" data-sy="${esc(sg)}">Aprovar</button></div>`).join('')}</section>
    <section class="card col"><h2>Como falar com o Claude</h2>
      <div class="seg light" role="group">${[['auto', 'Automático'], ['cli', 'Claude Code'], ['api', 'Chave da API'], ['manual', 'Manual']].map(([k, v]) => `<button data-am="${k}" class="${s.ai_mode === k ? 'on' : ''}">${v}</button>`).join('')}</div>
      <div id="apibox" style="${s.ai_mode === 'api' ? '' : 'display:none'}" class="col"><label class="f">Chave da API<input type="text" id="key" value="${esc(s.api_key)}" placeholder="sk-ant-…"></label></div>
      <label class="f">Transcrição <span class="h">Modelos maiores erram menos, mas demoram mais.</span><select id="wh">${['base', 'small', 'medium'].map(m => `<option ${s.whisper === m ? 'selected' : ''}>${m}</option>`).join('')}</select></label>
      <label class="f">Remover ruído da voz <span class="h">Vale para todo vídeo novo (e já entra nas 3 prévias). Cada vídeo pode mudar no editor, aba Áudio.</span>
        <select id="dn">${DN.map(([k, t]) => `<option value="${k}" ${(s.denoise_auto === false ? 'off' : (s.denoise || 'medio')) === k ? 'selected' : ''}>${t}</option>`).join('')}</select></label>
      <label class="f">Seu nome<input type="text" id="un" value="${esc(s.user_name || 'Gusta')}"></label>
      <div class="row"><span class="grow"></span><button class="btn primary" id="saves">Salvar</button></div></section>
    <section class="card row"><div class="grow"><b>Atualizações</b><div class="muted small">Versão ${esc(ST.version || '')} · procura novas versões no GitHub uma vez por dia</div>
      <input type="text" id="repo" placeholder="usuario/corte (repositório no GitHub)" value="${esc(s.update_repo || '')}" style="margin-top:8px;max-width:340px"></div><button class="btn" id="chk">Procurar agora</button></section>`);
  let mode = s.ai_mode;
  $$('[data-am]').forEach(b => b.onclick = () => { mode = b.dataset.am; $$('[data-am]').forEach(x => x.classList.toggle('on', x === b)); $('#apibox').style.display = mode === 'api' ? '' : 'none'; });
  $('#test').onclick = async () => { $('#ccinfo').textContent = 'Testando…'; C = await api('/api/claude'); $('#ccinfo').textContent = C.available ? `Encontrado · versão ${C.version || '?'} · ${C.path}` : 'Não encontrei o Claude Code neste PC.'; };
  $('#saveu').onclick = async () => { await api('/api/configuracoes', { method: 'POST', body: { stop_5h_pct: +$('#p5').value, stop_week_pct: +$('#pw').value, confirm_estimate: $('#ce').checked, queue_wait_window: $('#qw').checked, read_claude_code: $('#rc').checked } }); toast('Salvo'); route(); };
  $('#cal').onclick = async () => { try { await api('/api/uso/acertar', { method: 'POST', body: { s_pct: $('#cs').value, s_reset: $('#cr').value.trim(), w_pct: $('#cw').value, w_day: +$('#wd').value, w_time: $('#wt').value.trim() } }); toast('Acertado com a sua conta'); route(); } catch (e) { toast(e.message); } };
  $('#dsave').onclick = async () => { await api('/api/configuracoes', { method: 'POST', body: { drive_exports: $('#de').checked, drive_backup: $('#db').checked, drive_backup_full: $('[name=bk]:checked').value === '1', drive_dir: $('#dd').value } }); toast('Salvo'); route(); };
  $('#dcopy').onclick = async () => { const r = await api('/api/drive/copiar', { method: 'POST' }); toast(r.copied ? `${r.copied} projeto(s) copiado(s) para o Drive` : 'Tudo já estava copiado'); route(); };
  $('#drest').onclick = () => restoreDialog(D);
  $('#saves').onclick = async () => { await api('/api/configuracoes', { method: 'POST', body: { ai_mode: mode, api_key: $('#key').value, whisper: $('#wh').value, user_name: $('#un').value, denoise_auto: $('#dn').value !== 'off', denoise: $('#dn').value === 'off' ? 'medio' : $('#dn').value } }); toast('Salvo'); route(); };
  const saveRules = async rules => { await api('/api/gosto', { method: 'PUT', body: { rules } }); route(); };
  $('#addr').onclick = () => { const t = prompt('Nova regra (ex.: Cor natural, sem filtro quente)'); if (t) saveRules([...G.rules, t]); };
  $$('[data-r]').forEach(i => i.onchange = () => { const R = [...G.rules]; R[+i.dataset.r] = i.value; saveRules(R); });
  $$('[data-rd]').forEach(b => b.onclick = () => saveRules(G.rules.filter((_, k) => k !== +b.dataset.rd)));
  $$('[data-sy]').forEach(b => b.onclick = async () => { await api('/api/gosto/sugestao', { method: 'POST', body: { text: b.dataset.sy, approve: true } }); route(); });
  $$('[data-sn]').forEach(b => b.onclick = async () => { await api('/api/gosto/sugestao', { method: 'POST', body: { text: b.dataset.sn, approve: false } }); route(); });
  $('#repo').onchange = async e => { await api('/api/configuracoes', { method: 'POST', body: { update_repo: e.target.value.trim() } }); toast('Repositório salvo'); };
  $('#chk').onclick = async () => { try { const r = await api('/api/atualizacao'); toast(r.available ? `Versão ${r.version} disponível` : 'Você já está na versão mais nova'); if (r.available) { ST.update = r; doUpdate(); } } catch (e) { toast(e.message); } };
}

route();
