// Calendário de risco: ajuda, alternância do mapa de calor, cartão de detalhe e o gráfico do ano.
(function () {
  const MESES = ['jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez'];
  const dados = (id) => { const el = document.getElementById(id); return el ? JSON.parse(el.textContent) : null; };
  const fmt = (v) => (v == null ? '--' : Math.round(v).toLocaleString('pt-BR'));

  // "Como ler": abre e fecha o painel de ajuda
  const btnAjuda = document.getElementById('btn-ajuda-cal');
  const ajuda = document.getElementById('ajuda-cal');
  if (btnAjuda && ajuda) {
    btnAjuda.addEventListener('click', () => {
      const aberto = ajuda.classList.toggle('hidden') === false;
      btnAjuda.setAttribute('aria-expanded', aberto);
    });
  }

  // Mapa de calor: atendimentos/dia <-> comparado à média
  const tabela = document.getElementById('calor');
  document.querySelectorAll('[data-modo]').forEach((botao) => {
    botao.addEventListener('click', () => {
      tabela.classList.toggle('modo-indice', botao.dataset.modo === 'indice');
      document.querySelectorAll('[data-modo]').forEach((b) => {
        const ativo = b === botao;
        b.classList.toggle('chip-ativo', ativo);
        b.classList.toggle('text-slate-600', !ativo);
      });
    });
  });

  // Cartão de detalhe ao passar o mouse numa célula
  const tip = document.getElementById('calor-tip');
  const COR = { muito_alto: '#dc2626', alto: '#fb923c', acima: '#fde68a', abaixo: '#e0f2fe', baixo: '#f1f5f9' };
  if (tabela && tip) {
    tabela.querySelectorAll('td[data-celula]').forEach((td) => {
      td.addEventListener('mouseenter', () => {
        const d = td.dataset;
        tip.innerHTML = `
          <div class="flex items-center gap-2">
            <span class="size-3 rounded" style="background:${COR[d.tom]}"></span>
            <strong class="text-slate-900">${d.distrito}</strong><span class="text-slate-400">· ${d.mes}</span>
          </div>
          <div class="mt-2 text-2xl font-extrabold text-slate-900">${d.media}<span class="ml-1 text-xs font-semibold text-slate-400">atendimentos/dia</span></div>
          <div class="text-sm font-bold ${parseFloat(d.indice.replace(',', '.')) >= 1 ? 'text-orange-600' : 'text-teal-700'}">${d.descricao.charAt(0).toUpperCase() + d.descricao.slice(1)} (${d.indice}×)</div>
          ${d.critico ? '<div class="mt-2 inline-flex rounded-full bg-red-50 px-2 py-0.5 text-[11px] font-bold text-red-700">mês do período crítico</div>' : ''}
          <dl class="mt-2.5 space-y-1 border-t border-slate-100 pt-2 text-xs">
            <div class="flex justify-between"><dt class="text-slate-500">Ano mais calmo</dt><dd class="font-semibold text-slate-700">${d.calmo}</dd></div>
            <div class="flex justify-between"><dt class="text-slate-500">Ano mais intenso</dt><dd class="font-semibold text-slate-700">${d.intenso}</dd></div>
          </dl>`;
        tip.classList.remove('hidden');
        const r = td.getBoundingClientRect();
        const largura = tip.offsetWidth, altura = tip.offsetHeight;
        let x = r.left + r.width / 2 - largura / 2;
        x = Math.max(8, Math.min(x, window.innerWidth - largura - 8));
        let y = r.top - altura - 10;
        if (y < 8) y = r.bottom + 10;
        tip.style.left = x + 'px';
        tip.style.top = y + 'px';
      });
      td.addEventListener('mouseleave', () => tip.classList.add('hidden'));
    });
    window.addEventListener('scroll', () => tip.classList.add('hidden'), { passive: true });
  }

  if (!window.Chart) return;
  Chart.defaults.font.family = "'DM Sans', system-ui, sans-serif";
  Chart.defaults.font.size = 12;
  Chart.defaults.color = '#64748b';
  Chart.defaults.maintainAspectRatio = false;
  const TOOLTIP = { backgroundColor: '#0f172a', padding: 10, cornerRadius: 8, boxPadding: 4 };

  // Previsto × real × média
  const cmp = dados('d-comparacao');
  if (cmp) {
    const COR = { normal: '#cbd5e1', previsto: '#F46036', real: '#0D3B66' };
    const distritos = cmp.series.slice(1);
    const dataBr = (iso) => iso.slice(8, 10) + '/' + iso.slice(5, 7) + '/' + iso.slice(0, 4);
    const slider = document.getElementById('cmp-semana');
    const rotulo = document.getElementById('cmp-semana-rotulo');
    const frase = document.getElementById('cmp-semana-frase');

    const graficoSemana = new Chart(document.getElementById('cmp-grafico-semana'), {
      type: 'bar',
      data: { labels: distritos.map((d) => d.nome), datasets: [
        { label: 'Média histórica', data: [], backgroundColor: COR.normal, borderRadius: 3 },
        { label: 'Previsão', data: [], backgroundColor: COR.previsto, borderRadius: 3 },
        { label: 'Real', data: [], backgroundColor: COR.real, borderRadius: 3 },
      ] },
      options: {
        interaction: { mode: 'index', intersect: false },
        plugins: { legend: { display: false },
          tooltip: { ...TOOLTIP, callbacks: { label: (i) => ` ${i.dataset.label}: ${fmt(i.raw)} atendimentos` } } },
        scales: { y: { beginAtZero: true, grid: { color: '#f1f5f9' }, border: { display: false },
                       title: { display: true, text: 'atendimentos na semana' } },
                  x: { grid: { display: false } } },
      },
    });

    function mostrarSemana(i) {
      i = Math.max(0, Math.min(cmp.semanas.length - 1, i));
      slider.value = i;
      graficoSemana.data.datasets[0].data = distritos.map((d) => d.normal[i]);
      graficoSemana.data.datasets[1].data = distritos.map((d) => d.previsto[i]);
      graficoSemana.data.datasets[2].data = distritos.map((d) => d.real[i]);
      graficoSemana.update();
      rotulo.textContent = 'Semana de ' + dataBr(cmp.semanas[i]);
      // frase: quem chegou mais perto do real nesta semana, a previsão ou a média
      let previsao = 0, media = 0;
      distritos.forEach((d) => {
        if (d.real[i] == null || d.previsto[i] == null || d.normal[i] == null) return;
        Math.abs(d.previsto[i] - d.real[i]) <= Math.abs(d.normal[i] - d.real[i]) ? previsao++ : media++;
      });
      const c = cmp.series[0];
      frase.innerHTML = `Na cidade: previstos <strong>${fmt(c.previsto[i])}</strong>, aconteceram <strong>${fmt(c.real[i])}</strong>`
        + ` (média histórica: ${fmt(c.normal[i])}). A previsão chegou mais perto do real em <strong>${previsao} de ${previsao + media}</strong> distritos.`;
    }
    slider.addEventListener('input', () => mostrarSemana(+slider.value));
    document.getElementById('cmp-anterior').addEventListener('click', () => mostrarSemana(+slider.value - 1));
    document.getElementById('cmp-proxima').addEventListener('click', () => mostrarSemana(+slider.value + 1));

    const graficoSerie = new Chart(document.getElementById('cmp-grafico-serie'), {
      type: 'line',
      data: { labels: cmp.rotulos, datasets: [
        { label: 'Média histórica', data: [], borderColor: '#94a3b8', borderDash: [5, 4], borderWidth: 1.5, pointRadius: 0, tension: 0.3 },
        { label: 'Previsão', data: [], borderColor: COR.previsto, borderWidth: 2, pointRadius: 0, pointHoverRadius: 4, tension: 0.3 },
        { label: 'Real', data: [], borderColor: COR.real, backgroundColor: 'rgba(13,59,102,.06)', fill: true,
          borderWidth: 2, pointRadius: 0, pointHoverRadius: 4, tension: 0.3 },
      ] },
      options: {
        interaction: { mode: 'index', intersect: false },
        onClick: (_, itens) => { if (itens.length) mostrarSemana(itens[0].index); },
        plugins: { legend: { display: false },
          tooltip: { ...TOOLTIP, callbacks: {
            title: (itens) => 'Semana de ' + dataBr(cmp.semanas[itens[0].dataIndex]),
            label: (i) => ` ${i.dataset.label}: ${fmt(i.raw)} atendimentos` } } },
        scales: { y: { beginAtZero: true, grid: { color: '#f1f5f9' }, border: { display: false } },
                  x: { grid: { display: false }, ticks: { maxTicksLimit: 10, maxRotation: 0 } } },
      },
    });

    function mostrarSerie(n) {
      const s = cmp.series[n];
      graficoSerie.data.datasets[0].data = s.normal;
      graficoSerie.data.datasets[1].data = s.previsto;
      graficoSerie.data.datasets[2].data = s.real;
      graficoSerie.update();
      document.querySelectorAll('[data-cmp-serie]').forEach((b) => {
        const ativo = +b.dataset.cmpSerie === n;
        b.classList.toggle('chip-ativo', ativo);
        b.classList.toggle('text-slate-600', !ativo);
      });
    }
    document.querySelectorAll('[data-cmp-serie]').forEach((b) =>
      b.addEventListener('click', () => mostrarSerie(+b.dataset.cmpSerie)));

    mostrarSemana(cmp.semanas.length - 1);
    mostrarSerie(0);
  }

  // Gráfico "Onde estamos no ano"
  const ano = dados('d-demanda-ano');
  if (!ano) return;

  const mesDe = ano.mes_da_semana || ano.rotulos.map((_, i) => Math.min(12, Math.floor((i * 12) / 52) + 1));
  const rotulos = ano.rotulos.map((_, i) => MESES[mesDe[i] - 1]);
  const ponto = ano.rotulos.map((_, i) => (i + 1 === ano.semana_atual ? ano.previsto : null));
  const hoje = (ano.semana_hoje || ano.semana_atual) - 1;

  // linha vertical tracejada em "hoje"
  const marcaHoje = {
    id: 'marcaHoje',
    afterDatasetsDraw(chart) {
      const x = chart.scales.x.getPixelForValue(hoje);
      const { top, bottom } = chart.chartArea;
      const ctx = chart.ctx;
      ctx.save();
      ctx.strokeStyle = '#0D3B66'; ctx.lineWidth = 1.5; ctx.setLineDash([4, 4]);
      ctx.beginPath(); ctx.moveTo(x, top + 14); ctx.lineTo(x, bottom); ctx.stroke();
      ctx.setLineDash([]); ctx.fillStyle = '#0D3B66'; ctx.font = "700 11px 'DM Sans', sans-serif";
      ctx.textAlign = 'center'; ctx.fillText('hoje', x, top + 9);
      ctx.restore();
    },
  };

  new Chart(document.getElementById('demanda-ano'), {
    data: {
      labels: rotulos,
      datasets: [
        { type: 'line', label: 'Ano mais intenso', data: ano.maximo, borderColor: 'transparent', pointRadius: 0,
          backgroundColor: 'rgba(148,163,184,0.28)', fill: '+1', tension: 0.35 },
        { type: 'line', label: 'Ano mais calmo', data: ano.minimo, borderColor: 'transparent', pointRadius: 0, fill: false, tension: 0.35 },
        { type: 'line', label: 'Média', data: ano.media, borderColor: '#334155', borderWidth: 2.5, pointRadius: 0,
          pointHoverRadius: 4, tension: 0.35 },
        { type: 'line', label: 'Previsão desta semana', data: ponto, backgroundColor: '#F46036', borderColor: '#fff',
          borderWidth: 2, pointRadius: 7, pointHoverRadius: 9, showLine: false },
      ],
    },
    options: {
      interaction: { mode: 'index', intersect: false },
      plugins: {
        legend: { display: false },
        tooltip: {
          backgroundColor: '#0f172a', padding: 10, cornerRadius: 8, displayColors: false,
          filter: (item) => item.raw != null,
          callbacks: {
            title: (itens) => `Semana ${itens[0].dataIndex + 1} · ${MESES[mesDe[itens[0].dataIndex] - 1]}`,
            label: (item) => `${item.dataset.label}: ${fmt(item.raw)} atendimentos`,
          },
        },
      },
      scales: {
        y: { beginAtZero: true, grid: { color: '#f1f5f9' }, border: { display: false },
             title: { display: true, text: 'atendimentos por semana' } },
        x: { grid: { display: false },
             ticks: { autoSkip: false, maxRotation: 0,
                      // só o nome do mês na primeira semana de cada mês
                      callback: (_, i) => (i === 0 || mesDe[i] !== mesDe[i - 1] ? MESES[mesDe[i] - 1] : '') } },
      },
    },
    plugins: [marcaHoje],
  });
})();
