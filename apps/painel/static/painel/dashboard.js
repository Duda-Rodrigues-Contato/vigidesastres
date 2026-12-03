// ============================================================================
// Dashboard — interação e gráficos
//
// Os dados vêm de um único JSON (#dados-painel), montado em painel/views.py.
// Cada parte roda isolada (seguro): se uma falhar, as outras continuam.
// Regras: nunca dois eixos Y no mesmo gráfico; cor de situação sempre com texto;
// todo gráfico tem "Ver tabela".
// ============================================================================
(function () {
  'use strict';

  function seguro(nome, fn) {
    try { fn(); } catch (e) { console.error(`[dashboard] falha em "${nome}":`, e); }
  }

  // localStorage pode ser bloqueado pelo navegador (modo privado, prevenção de rastreamento)
  const memoria = {
    ler(k) { try { return localStorage.getItem(k); } catch (_) { return null; } },
    gravar(k, v) { try { localStorage.setItem(k, v); } catch (_) { /* sem memória, segue */ } },
  };

  let P = {};
  seguro('ler dados', () => {
    const el = document.getElementById('dados-painel');
    if (el) P = JSON.parse(el.textContent) || {};
  });

  const COR = {
    chuva: '#257de0', pior: '#f47230', mare: '#00b894', cinza: '#cbd5e1', destaque: '#0D3B66',
    grade: '#eef2f6', tinta: '#64748b', moderada: '#d9a400', forte: '#f18a59', muitoForte: '#dc3c3d', solo: '#b45309',
  };
  const NIVEIS = {
    'ALTO':     { rotulo: 'Risco alto', icone: 'siren',          ordem: 0, borda: 'border-l-red-500',    fundo: 'bg-red-50',    texto: 'text-red-700',    chip: 'bg-red-100 text-red-800' },
    'MÉDIO':    { rotulo: 'Atenção',    icone: 'alert-triangle', ordem: 1, borda: 'border-l-orange-400', fundo: 'bg-orange-50', texto: 'text-orange-700', chip: 'bg-orange-100 text-orange-800' },
    'NORMAL':   { rotulo: 'Normal',     icone: 'check-circle-2', ordem: 2, borda: 'border-l-green-500',  fundo: 'bg-white',     texto: 'text-green-700',  chip: 'bg-green-100 text-green-800' },
    'SEM DADO': { rotulo: 'Sem dado',   icone: 'help-circle',    ordem: 3, borda: 'border-l-slate-300',  fundo: 'bg-slate-50',  texto: 'text-slate-500',  chip: 'bg-slate-100 text-slate-600' },
  };

  const vazio = (v) => v === null || v === undefined || Number.isNaN(v);
  const num = (v, casas = 1) => (vazio(v) ? '—'
    : Number(v).toLocaleString('pt-BR', { minimumFractionDigits: casas, maximumFractionDigits: casas }));
  const mm = (v) => (vazio(v) ? '—' : `${num(v)} mm`);
  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const icones = () => seguro('ícones', () => window.lucide && window.lucide.createIcons());
  function classeChuva(v) {
    if (vazio(v)) return null;
    if (v < 2.2) return 'Seco';
    if (v < 4.2) return 'Chuva muito fraca';
    if (v < 8.4) return 'Chuva fraca';
    if (v < 18.6) return 'Chuva moderada';
    if (v < 55.3) return 'Chuva forte';
    return 'Chuva muito forte';
  }
  const distritos = Array.isArray(P.distritos) ? P.distritos : [];

  // ─── Botões do topo e guia ────────────────────────────────────────────────
  const modal = document.getElementById('modal-ajuda');
  const abrirModal = () => { if (modal) { modal.classList.remove('hidden'); modal.classList.add('flex'); } };
  const fecharModal = () => { if (modal) { modal.classList.add('hidden'); modal.classList.remove('flex'); } };
  seguro('guia', () => {
    document.getElementById('btn-ajuda')?.addEventListener('click', abrirModal);
    modal?.querySelectorAll('.fechar-ajuda').forEach((b) => b.addEventListener('click', fecharModal));
    modal?.addEventListener('click', (e) => { if (e.target === modal) fecharModal(); });
    document.getElementById('btn-atualizar')?.addEventListener('click', () => location.reload());
  });

  // ─── Balões de ajuda (ⓘ) ──────────────────────────────────────────────────
  seguro('balões', () => {
    const balao = document.getElementById('ajuda-flutuante');
    if (!balao) return;
    let fixo = null;
    function mostrar(el) {
      balao.textContent = el.dataset.ajuda;
      balao.classList.remove('hidden');
      const r = el.getBoundingClientRect();
      const b = balao.getBoundingClientRect();
      const left = Math.min(Math.max(8, r.left + r.width / 2 - b.width / 2), window.innerWidth - b.width - 8);
      let top = r.bottom + 8;
      if (top + b.height > window.innerHeight - 8) top = r.top - b.height - 8;
      balao.style.left = `${left}px`;
      balao.style.top = `${top}px`;
    }
    const esconder = () => { balao.classList.add('hidden'); fixo = null; };
    document.querySelectorAll('[data-ajuda]').forEach((el) => {
      el.addEventListener('mouseenter', () => mostrar(el));
      el.addEventListener('mouseleave', () => { if (fixo !== el) balao.classList.add('hidden'); });
      el.addEventListener('focus', () => mostrar(el));
      el.addEventListener('blur', esconder);
      el.addEventListener('click', (e) => { e.stopPropagation(); fixo = el; mostrar(el); }); // toque no celular
    });
    document.addEventListener('click', esconder);
    window.addEventListener('scroll', esconder, { passive: true });
  });

  // ─── Gaveta do distrito ───────────────────────────────────────────────────
  const gaveta = document.getElementById('gaveta-distrito');
  const fundo = document.getElementById('gaveta-fundo');

  function caixa(titulo, valor, detalhe) {
    return `<div class="rounded-xl border border-slate-200 p-3">
      <p class="text-xs text-slate-500">${esc(titulo)}</p>
      <p class="text-xl font-extrabold text-slate-900">${esc(valor)}</p>
      ${detalhe ? `<p class="text-xs text-slate-500">${esc(detalhe)}</p>` : ''}</div>`;
  }

  function abrirDistrito(codigo) {
    seguro('abrir distrito', () => {
      const d = distritos.find((x) => String(x.codigo) === String(codigo));
      if (!d || !gaveta) return;
      const n = NIVEIS[d.nivel] || NIVEIS['SEM DADO'];
      document.getElementById('gaveta-titulo').textContent = d.nome;
      document.getElementById('gaveta-nivel').innerHTML =
        `<span class="inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-sm font-bold ${n.chip}"><i data-lucide="${n.icone}" class="h-4 w-4"></i>${n.rotulo}</span>`;
      document.getElementById('gaveta-topo').className = `flex items-start justify-between gap-3 border-b border-slate-200 p-5 ${n.fundo}`;
      document.getElementById('gaveta-mapa').href = `/mapa/?distrito=${encodeURIComponent(d.nome)}`;

      const motivos = (d.motivos || []).length
        ? d.motivos.map((m) => `<li class="rounded-lg bg-slate-50 p-3 text-sm text-slate-700">${esc(m)}</li>`).join('')
        : `<li class="rounded-lg bg-slate-50 p-3 text-sm text-slate-600">${d.nivel === 'SEM DADO'
            ? 'Não chegou leitura de chuva nem previsão para este distrito.'
            : 'Nenhum limite foi ultrapassado: chuva e maré dentro do esperado.'}</li>`;
      const solo = P.limiares?.solo_encharcado ?? 30;

      let extra = '';
      if (!vazio(d.demanda_prevista)) {
        const v = d.demanda_variacao_pct;
        extra += caixa('Atendimentos previstos na semana', num(d.demanda_prevista, 0),
          vazio(v) ? `normal: ${num(d.demanda_normal, 0)}` : `${v > 0 ? '+' : ''}${v}% em relação ao normal (${num(d.demanda_normal, 0)})`);
      }
      if (d.sazonal_indice) {
        extra += caixa('Nesta época do ano', `${num(d.sazonal_indice, 1)}× a média`,
          d.sazonal_indice >= 1.5 ? 'um dos meses mais movimentados' : d.sazonal_indice >= 1 ? 'um pouco acima da média' : 'mês mais calmo que a média');
      }

      document.getElementById('gaveta-corpo').innerHTML = `
        <div><p class="mb-2 text-sm font-bold text-slate-900">Por que esta cor?</p><ul class="space-y-2">${motivos}</ul></div>
        <div class="grid grid-cols-2 gap-2">
          ${caixa('Choveu (24h)', mm(d.chuva_24h_mm), classeChuva(d.chuva_24h_mm))}
          ${caixa('Vai chover (24h)', mm(d.previsao_24h_mm), classeChuva(d.previsao_24h_mm))}
          ${caixa('Chuva dos últimos 3 dias', mm(d.chuva_72h_mm), vazio(d.chuva_72h_mm) ? '' : d.chuva_72h_mm >= solo ? 'solo encharcado' : 'solo ok')}
          ${caixa('Alertas abertos', String(d.alertas_abertos ?? 0), '')}
        </div>
        ${extra ? `<div class="grid gap-2">${extra}</div>` : ''}`;
      icones();
      fundo.classList.remove('hidden');
      gaveta.classList.remove('translate-x-full');
      document.getElementById('gaveta-fechar').focus();
    });
  }
  function fecharDistrito() {
    gaveta?.classList.add('translate-x-full');
    fundo?.classList.add('hidden');
  }
  seguro('gaveta', () => {
    document.getElementById('gaveta-fechar')?.addEventListener('click', fecharDistrito);
    fundo?.addEventListener('click', fecharDistrito);
    document.addEventListener('keydown', (e) => { if (e.key === 'Escape') { fecharDistrito(); fecharModal(); } });
  });

  // ─── Cartões dos distritos ────────────────────────────────────────────────
  seguro('cartões', () => {
    const grade = document.getElementById('grade-distritos');
    if (!grade) return;
    const lista = distritos.slice().sort((a, b) =>
      (NIVEIS[a.nivel]?.ordem ?? 9) - (NIVEIS[b.nivel]?.ordem ?? 9) || (b.previsao_24h_mm ?? -1) - (a.previsao_24h_mm ?? -1));
    grade.innerHTML = lista.map((d) => {
      const n = NIVEIS[d.nivel] || NIVEIS['SEM DADO'];
      return `<button type="button" data-codigo="${esc(d.codigo)}"
          class="dash-card flex flex-col rounded-xl border border-slate-200 border-l-4 ${n.borda} ${n.fundo} p-4 text-left hover:-translate-y-0.5 focus:outline-none focus-visible:ring-2 focus-visible:ring-brand-teal">
        <span class="flex w-full items-center justify-between gap-2">
          <span class="text-lg font-extrabold text-slate-900">${esc(d.nome)}</span>
          <span class="inline-flex items-center gap-1 text-xs font-bold ${n.texto}"><i data-lucide="${n.icone}" class="h-3.5 w-3.5"></i>${n.rotulo}</span>
        </span>
        <span class="mt-2 text-sm text-slate-600">Vai chover: <strong class="text-slate-900">${mm(d.previsao_24h_mm)}</strong></span>
        <span class="text-sm text-slate-600">Choveu: <strong class="text-slate-900">${mm(d.chuva_24h_mm)}</strong></span>
      </button>`;
    }).join('');
    grade.querySelectorAll('[data-codigo]').forEach((b) => b.addEventListener('click', () => abrirDistrito(b.dataset.codigo)));
    icones();
  });

  // ─── Gráficos: um por aba ─────────────────────────────────────────────────
  if (!window.Chart) {
    const exp = document.getElementById('grafico-explicacao');
    if (exp) exp.textContent = 'Não foi possível carregar a biblioteca de gráficos (verifique a internet).';
    icones();
    return;
  }

  seguro('config Chart.js', () => {
    Chart.defaults.font.family = '"DM Sans", system-ui, sans-serif';
    Chart.defaults.font.size = 11;
    Chart.defaults.color = COR.tinta;
    Chart.defaults.maintainAspectRatio = false;
    Chart.defaults.plugins.legend.display = false;
    Chart.defaults.plugins.tooltip.backgroundColor = '#0f172a';
    Chart.defaults.plugins.tooltip.padding = 10;
    Chart.defaults.plugins.tooltip.cornerRadius = 8;
    // linhas de limite (tracejadas, com rótulo), sem aparecer na legenda nem no tooltip
    Chart.register({
      id: 'referencias',
      afterDatasetsDraw(chart, _a, opts) {
        const linhas = (opts && opts.linhas) || [];
        if (!linhas.length) return;
        const { ctx, chartArea: a } = chart;
        const horizontal = chart.options.indexAxis === 'y';
        const escala = chart.scales[horizontal ? 'x' : 'y'];
        if (!escala) return;
        ctx.save();
        linhas.forEach((l) => {
          if (vazio(l.valor)) return;
          const p = escala.getPixelForValue(l.valor);
          if (horizontal ? (p < a.left || p > a.right) : (p < a.top || p > a.bottom)) return;
          ctx.strokeStyle = l.cor; ctx.lineWidth = 1.5; ctx.setLineDash([6, 4]);
          ctx.beginPath();
          if (horizontal) { ctx.moveTo(p, a.top); ctx.lineTo(p, a.bottom); } else { ctx.moveTo(a.left, p); ctx.lineTo(a.right, p); }
          ctx.stroke(); ctx.setLineDash([]);
          if (l.rotulo) {
            ctx.font = '600 10px "DM Sans", sans-serif'; ctx.fillStyle = l.cor;
            if (horizontal) { ctx.textAlign = 'left'; ctx.fillText(l.rotulo, p + 4, a.top + 10); }
            else { ctx.textAlign = 'right'; ctx.fillText(l.rotulo, a.right - 4, p - 4); }
          }
        });
        ctx.restore();
      },
    });
  });

  const legendaQuadrado = (cor, texto) => `<span class="inline-flex items-center gap-1.5"><span class="size-2.5 rounded-sm" style="background:${cor}"></span>${esc(texto)}</span>`;
  const legendaLinha = (cor, texto) => `<span class="inline-flex items-center gap-1.5"><span class="w-4 border-t-2 border-dashed" style="border-color:${cor}"></span>${esc(texto)}</span>`;
  const eixoMm = { beginAtZero: true, grid: { color: COR.grade }, border: { display: false }, ticks: { callback: (v) => `${v} mm` } };

  // De onde vem cada dado (mostrado em "Fonte:" abaixo do gráfico)
  const link = (url, nome) => `<a href="${url}" target="_blank" rel="noopener">${nome}</a>`;
  const FONTE = {
    cemaden: link('https://www.gov.br/cemaden/', 'CEMADEN') + ' — pluviômetros',
    openmeteo: link('https://open-meteo.com', 'Open-Meteo') + ' — modelo de previsão',
    mare: link('https://open-meteo.com/en/docs/marine-weather-api', 'Open-Meteo Marine') + ' — modelo de maré',
    infodengue: link('https://info.dengue.mat.br', 'InfoDengue') + ' — Fiocruz/FGV',
    defesaCivil: link('http://dados.recife.pe.gov.br', 'Defesa Civil do Recife') + ' (Portal de Dados Abertos), atendimentos 2014–2024',
    ufpe: 'limites de chuva: estudo da UFPE (Souza et al., 2012)',
  };

  // Cada aba: explicação, controles (opcionais), gráfico, tabela e fonte.
  const ABAS = {};

  const d48 = P.proximas_48h;
  if (d48 && Array.isArray(d48.rotulos)) {
    const limiar = d48.limiar_mare;
    const noites = {
      id: 'noites',
      beforeDatasetsDraw(chart) {
        const { ctx, chartArea: a, scales: { x } } = chart;
        const passo = (x.getPixelForValue(1) - x.getPixelForValue(0)) || 0;
        ctx.save();
        d48.rotulos.forEach((r, i) => {
          const h = parseInt(String(r).split(' ')[1], 10);
          const px = x.getPixelForValue(i);
          if (h >= 18 || h < 6) { ctx.fillStyle = 'rgba(100,116,139,0.08)'; ctx.fillRect(px - passo / 2, a.top, passo, a.bottom - a.top); }
          if (h === 0) {
            ctx.fillStyle = '#475569'; ctx.font = '700 10px "DM Sans", sans-serif'; ctx.textAlign = 'left';
            ctx.fillText(String(r).split(' ')[0], px - passo / 2 + 4, a.top + 11);
          }
        });
        ctx.restore();
      },
    };
    const eixoHoras = { grid: { display: false }, ticks: { maxRotation: 0, autoSkip: true, maxTicksLimit: 10, callback: (v) => String(d48.rotulos[v] || '').split(' ')[1] || '' } };
    ABAS['48h'] = {
      explicacao: `Previsão hora a hora${d48.zona ? ` em ${d48.zona} (distrito com mais chuva prevista)` : ''}. Faixas cinza = noite.`,
      controles: [{ valor: 'chuva', rotulo: 'Chuva' }, { valor: 'mare', rotulo: 'Maré' }],
      fonte: (c) => (c === 'mare' ? FONTE.mare : FONTE.openmeteo),
      legenda: (c) => (c === 'mare'
        ? legendaQuadrado(COR.mare, 'Altura da maré (m)') + (vazio(limiar) ? '' : legendaLinha('#d97706', `maré alta a partir de ${num(limiar, 2)} m`))
        : legendaQuadrado(COR.chuva, 'Chuva prevista em cada hora (mm)')),
      criar: (c) => (c === 'mare' ? {
        type: 'line', plugins: [noites],
        data: { labels: d48.rotulos, datasets: [{ data: d48.mare, borderColor: COR.mare, borderWidth: 2, pointRadius: 0, pointHoverRadius: 5, tension: 0.35, spanGaps: true,
          fill: vazio(limiar) ? false : { target: { value: limiar }, above: 'rgba(217,119,6,0.18)', below: 'rgba(0,184,148,0.06)' } }] },
        options: { interaction: { mode: 'index', intersect: false },
          plugins: { referencias: { linhas: vazio(limiar) ? [] : [{ valor: limiar, cor: '#d97706', rotulo: 'maré alta' }] },
            tooltip: { callbacks: { label: (x) => (vazio(x.parsed.y) ? 'sem dado' : `Maré: ${num(x.parsed.y, 2)} m${!vazio(limiar) && x.parsed.y >= limiar ? ' (alta)' : ''}`) } } },
          scales: { x: eixoHoras, y: { grid: { color: COR.grade }, border: { display: false }, ticks: { callback: (v) => `${num(v, 1)} m` } } } },
      } : {
        type: 'bar', plugins: [noites],
        data: { labels: d48.rotulos, datasets: [{ data: d48.chuva, backgroundColor: COR.chuva, borderRadius: 3, categoryPercentage: 0.95 }] },
        options: { interaction: { mode: 'index', intersect: false },
          plugins: { tooltip: { callbacks: { label: (x) => (vazio(x.parsed.y) ? 'sem previsão' : `${num(x.parsed.y)} mm nesta hora`) } } },
          scales: { x: eixoHoras, y: { ...eixoMm, suggestedMax: 2 } } },
      }),
      tabela: () => ({ cabecalho: ['Hora', 'Chuva prevista', 'Maré'],
        linhas: d48.rotulos.map((r, i) => [r, mm(d48.chuva?.[i]), vazio(d48.mare?.[i]) ? '—' : `${num(d48.mare[i], 2)} m`]) }),
    };
  }

  const hist = P.chuva_diaria;
  if (hist && Array.isArray(hist.series) && hist.series.length) {
    const media = hist.series.find((s) => s.tipo === 'bar') || hist.series[0];
    const pior = hist.series.find((s) => s.tipo === 'line');
    const L = P.limiares || {};
    const fatia = (arr, c) => (arr || []).slice(-Number(c));
    ABAS.historico = {
      explicacao: 'Quanto choveu por dia. Barras: média da cidade. Linha: o ponto da cidade que mais choveu.',
      controles: [{ valor: '14', rotulo: '14 dias' }, { valor: '7', rotulo: '7 dias' }],
      fonte: () => `${FONTE.cemaden} · ${FONTE.ufpe}`,
      legenda: () => legendaQuadrado(COR.chuva, 'Média da cidade') + (pior ? legendaQuadrado(COR.pior, 'Ponto que mais choveu') : '')
        + legendaLinha(COR.forte, 'chuva forte (18,6 mm)') + legendaQuadrado('#cfe3fb', '“hoje” ainda não terminou'),
      criar: (c) => {
        const rot = fatia(hist.rotulos, c);
        const ult = rot.length - 1;
        const m = fatia(media.valores, c);
        const ds = [{ type: 'bar', data: m, order: 2, backgroundColor: m.map((_, i) => (i === ult ? '#cfe3fb' : COR.chuva)), borderRadius: 4, maxBarThickness: 40, label: 'Média da cidade' }];
        if (pior) ds.push({ type: 'line', data: fatia(pior.valores, c), order: 1, label: 'Ponto que mais choveu', borderColor: COR.pior, backgroundColor: COR.pior,
          borderWidth: 2, pointRadius: 4, pointBorderColor: '#fff', pointBorderWidth: 2, spanGaps: false });
        return { type: 'bar', data: { labels: rot, datasets: ds },
          options: { interaction: { mode: 'index', intersect: false },
            plugins: { referencias: { linhas: [{ valor: L.forte, cor: COR.forte, rotulo: 'chuva forte' }, { valor: L.muito_forte, cor: COR.muitoForte, rotulo: 'muito forte' }] },
              tooltip: { callbacks: { label: (x) => `${x.dataset.label}: ${mm(x.parsed.y)}` } } },
            scales: { x: { grid: { display: false } }, y: { ...eixoMm, suggestedMax: 22 } } } };
      },
      tabela: (c) => ({ cabecalho: ['Dia', 'Média da cidade', 'Ponto que mais choveu'],
        linhas: fatia(hist.rotulos, c).map((r, i) => [r, mm(fatia(media.valores, c)[i]), pior ? mm(fatia(pior.valores, c)[i]) : '—']) }),
    };
  }

  if (distritos.length) {
    const L = P.limiares || {};
    const NOMES = { previsao_24h_mm: 'Vai chover (24h)', chuva_24h_mm: 'Choveu (24h)', chuva_72h_mm: 'Últimos 3 dias' };
    const ordenar = (c) => distritos.slice().sort((a, b) => (b[c] ?? -1) - (a[c] ?? -1));
    const refs = (c) => (c === 'chuva_72h_mm'
      ? [{ valor: L.solo_encharcado, cor: COR.solo, rotulo: 'solo encharcado' }]
      : [{ valor: L.forte, cor: COR.forte, rotulo: 'forte' }, { valor: L.muito_forte, cor: COR.muitoForte, rotulo: 'muito forte' }]);
    ABAS.distritos = {
      explicacao: 'Compare os distritos. A linha tracejada é o limite a partir do qual a chuva vira risco. Clique numa barra para ver detalhes.',
      controles: Object.entries(NOMES).map(([valor, rotulo]) => ({ valor, rotulo })),
      fonte: (c) => `${c === 'previsao_24h_mm' ? FONTE.openmeteo : FONTE.cemaden} · ${FONTE.ufpe}`,
      legenda: (c) => legendaQuadrado(COR.chuva, NOMES[c]) + refs(c).map((r) => legendaLinha(r.cor, `${r.rotulo} (${num(r.valor)} mm)`)).join(''),
      criar: (c) => {
        const lista = ordenar(c);
        const max = Math.max(0, ...lista.map((d) => d[c] ?? 0));
        const proximo = refs(c).map((r) => r.valor).find((v) => v > max) ?? max;
        return { type: 'bar',
          data: { labels: lista.map((d) => d.nome), datasets: [{ data: lista.map((d) => d[c]), backgroundColor: COR.chuva, borderRadius: 4, barThickness: 20 }] },
          options: { indexAxis: 'y',
            onClick: (_e, els) => { if (els.length) abrirDistrito(lista[els[0].index].codigo); },
            onHover: (e, els) => { if (e.native) e.native.target.style.cursor = els.length ? 'pointer' : 'default'; },
            plugins: { referencias: { linhas: refs(c) },
              tooltip: { callbacks: { label: (x) => (vazio(x.parsed.x) ? 'sem dado' : `${mm(x.parsed.x)} — ${classeChuva(x.parsed.x)}`) } } },
            scales: { x: { ...eixoMm, suggestedMax: proximo * 1.08 }, y: { grid: { display: false }, ticks: { font: { weight: '700', size: 12 }, color: '#0f172a' } } } } };
      },
      tabela: (c) => ({ cabecalho: ['Distrito', NOMES[c]], linhas: ordenar(c).map((d) => [d.nome, mm(d[c])]) }),
    };
  }

  const semanas = P.arbo_semanas;
  if (Array.isArray(semanas) && semanas.length) {
    ABAS.arbo = {
      explicacao: 'Casos estimados de dengue, chikungunya e zika por semana no Recife. A linha está subindo ou descendo?',
      legenda: () => legendaQuadrado(COR.chuva, 'Casos estimados na semana'),
      fonte: () => `${FONTE.infodengue}, a partir das notificações do SINAN`,
      criar: () => ({ type: 'line',
        data: { labels: semanas.map((s) => `Sem. ${s.semana}`), datasets: [{ data: semanas.map((s) => s.estimados), borderColor: COR.chuva, borderWidth: 2,
          tension: 0.3, fill: true, backgroundColor: 'rgba(37,125,224,0.08)', pointRadius: 3, pointBackgroundColor: COR.chuva }] },
        options: { interaction: { mode: 'index', intersect: false },
          plugins: { tooltip: { callbacks: { label: (x) => `${num(x.parsed.y, 0)} casos estimados` } } },
          scales: { x: { grid: { display: false }, ticks: { maxRotation: 0, autoSkip: true, maxTicksLimit: 8 } },
                    y: { beginAtZero: true, grid: { color: COR.grade }, border: { display: false } } } } }),
      tabela: () => ({ cabecalho: ['Semana', 'Casos estimados', 'Notificados'],
        linhas: semanas.slice().reverse().map((s) => [`${s.semana}/${s.ano}`, num(s.estimados, 0), vazio(s.notificados) ? '—' : num(s.notificados, 0)]) }),
    };
  }

  const dem = P.demanda;
  if (dem && Array.isArray(dem.distritos) && dem.distritos.length) {
    const ds = dem.distritos;
    ABAS.demanda = {
      explicacao: `Atendimentos que o modelo espera em cada distrito nesta semana (${dem.inicio} a ${dem.fim}), comparados ao normal.${dem.demonstracao ? ' Dados de demonstração.' : ''}`,
      legenda: () => legendaQuadrado(COR.cinza, 'Normal para a época') + legendaQuadrado(COR.chuva, 'Previsto nesta semana'),
      fonte: () => `modelo de previsão do Sentinela, treinado com o histórico da ${FONTE.defesaCivil}`,
      criar: () => ({ type: 'bar',
        data: { labels: ds.map((d) => d.nome), datasets: [
          { label: 'Normal', data: ds.map((d) => d.normal), backgroundColor: COR.cinza, borderRadius: 4, categoryPercentage: 0.7 },
          { label: 'Previsto', data: ds.map((d) => d.previsto), backgroundColor: COR.chuva, borderRadius: 4, categoryPercentage: 0.7 }] },
        options: { interaction: { mode: 'index', intersect: false },
          plugins: { tooltip: { callbacks: { label: (x) => `${x.dataset.label}: ${num(x.parsed.y, 0)}`,
            footer: (x) => { const v = ds[x[0].dataIndex].variacao_pct; return vazio(v) ? '' : `${v > 0 ? '+' : ''}${v}% em relação ao normal`; } } } },
          scales: { x: { grid: { display: false } }, y: { beginAtZero: true, grid: { color: COR.grade }, border: { display: false } } } } }),
      tabela: () => ({ cabecalho: ['Distrito', 'Previsto', 'Normal', 'Diferença'],
        linhas: ds.map((d) => [d.nome, num(d.previsto, 0), num(d.normal, 0), vazio(d.variacao_pct) ? '—' : `${d.variacao_pct > 0 ? '+' : ''}${d.variacao_pct}%`]) }),
    };
  }

  const saz = P.sazonalidade;
  if (saz && Array.isArray(saz.valores)) {
    const atual = saz.mes_atual - 1;
    const mediaAno = saz.valores.reduce((s, v) => s + (v || 0), 0) / 12 || 1;
    ABAS.sazonal = {
      explicacao: 'Em que meses há mais ocorrências na cidade (média de 2014 a 2024). O mês atual está em azul escuro.',
      fonte: () => FONTE.defesaCivil,
      legenda: () => legendaQuadrado(COR.destaque, 'Mês atual') + legendaQuadrado('#9dc8f7', 'Outros meses') + legendaLinha(COR.tinta, 'média do ano'),
      criar: () => ({ type: 'bar',
        data: { labels: saz.meses, datasets: [{ data: saz.valores, backgroundColor: saz.valores.map((_, i) => (i === atual ? COR.destaque : '#9dc8f7')), borderRadius: 4, maxBarThickness: 48 }] },
        options: { plugins: { referencias: { linhas: [{ valor: mediaAno, cor: COR.tinta, rotulo: 'média do ano' }] },
          tooltip: { callbacks: { label: (x) => `${num(x.parsed.y, 1)} atendimentos por dia (${num(x.parsed.y / mediaAno, 1)}× a média)` } } },
          scales: { x: { grid: { display: false } }, y: { beginAtZero: true, grid: { color: COR.grade }, border: { display: false } } } } }),
      tabela: () => ({ cabecalho: ['Mês', 'Atendimentos por dia'], linhas: saz.meses.map((m, i) => [m + (i === atual ? ' (atual)' : ''), num(saz.valores[i], 1)]) }),
    };
  }

  // ─── Troca de abas, controles e tabela ────────────────────────────────────
  let grafico = null;
  let abaAtual = null;
  let controleAtual = null;
  let modoTabela = false;
  const elExp = document.getElementById('grafico-explicacao');
  const elCtrl = document.getElementById('grafico-controles');
  const elLeg = document.getElementById('grafico-legenda');
  const elFonte = document.getElementById('grafico-fonte');
  const elArea = document.getElementById('area-grafico');
  const elTab = document.getElementById('area-tabela');
  const btnTabela = document.getElementById('btn-tabela');

  function htmlTabela({ cabecalho, linhas }) {
    return `<table class="tabela-grafico w-full text-left text-sm">
      <thead class="sticky top-0 bg-white text-xs uppercase text-slate-500"><tr>${cabecalho.map((c, i) =>
        `<th class="border-b border-slate-200 py-2 pr-3 ${i ? 'text-right' : ''}">${esc(c)}</th>`).join('')}</tr></thead>
      <tbody class="divide-y divide-slate-100">${linhas.map((l) => `<tr>${l.map((c, i) =>
        `<td class="py-1.5 pr-3 ${i ? 'text-right' : 'font-semibold text-slate-900'}">${esc(c)}</td>`).join('')}</tr>`).join('')}</tbody></table>`;
  }

  function desenhar() {
    const aba = ABAS[abaAtual];
    if (!aba) return;
    seguro(`gráfico ${abaAtual}`, () => {
      if (elExp) elExp.textContent = aba.explicacao;
      if (elLeg) elLeg.innerHTML = aba.legenda ? aba.legenda(controleAtual) : '';
      if (elFonte) {
        elFonte.innerHTML = aba.fonte ? aba.fonte(controleAtual) : '';
        elFonte.classList.toggle('hidden', !aba.fonte);
      }
      if (elCtrl) {
        elCtrl.innerHTML = (aba.controles || []).map((c) =>
          `<button type="button" data-controle="${esc(c.valor)}" class="rounded-full border border-slate-300 px-3 py-1 font-semibold ${c.valor === controleAtual ? 'chip-ativo' : 'text-slate-600 hover:bg-slate-50'}">${esc(c.rotulo)}</button>`).join('');
        elCtrl.classList.toggle('hidden', !(aba.controles || []).length);
        elCtrl.querySelectorAll('[data-controle]').forEach((b) => b.addEventListener('click', () => { controleAtual = b.dataset.controle; desenhar(); }));
      }
      elArea.classList.toggle('hidden', modoTabela);
      elTab.classList.toggle('hidden', !modoTabela);
      if (btnTabela) btnTabela.querySelector('span').textContent = modoTabela ? 'Ver gráfico' : 'Ver tabela';
      if (modoTabela) { elTab.innerHTML = htmlTabela(aba.tabela(controleAtual)); return; }
      if (grafico) { grafico.destroy(); grafico = null; }
      grafico = new Chart(document.getElementById('grafico-principal'), aba.criar(controleAtual));
    });
  }

  function trocarAba(nome) {
    if (!ABAS[nome]) return;
    abaAtual = nome;
    controleAtual = ABAS[nome].controles ? ABAS[nome].controles[0].valor : null;
    document.querySelectorAll('.aba-grafico').forEach((b) => {
      const ativa = b.dataset.aba === nome;
      b.classList.toggle('aba-ativa', ativa);
      b.setAttribute('aria-selected', ativa ? 'true' : 'false');
    });
    desenhar();
  }

  seguro('abas', () => {
    document.querySelectorAll('.aba-grafico').forEach((b) => {
      if (!ABAS[b.dataset.aba]) { b.remove(); return; }
      b.addEventListener('click', () => trocarAba(b.dataset.aba));
    });
    btnTabela?.addEventListener('click', () => { modoTabela = !modoTabela; desenhar(); });
    const primeira = document.querySelector('.aba-grafico');
    if (primeira) trocarAba(primeira.dataset.aba);
    else btnTabela?.classList.add('hidden');
  });

  icones();
})();
