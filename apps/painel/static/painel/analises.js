// Análises: gráficos simples, só com dados atualizados. Cada um lê o seu JSON (json_script "d-<id>").
// Os que têm troca de distrito trazem {opcoes, series}: o <select data-grafico="<id>"> redesenha sem recarregar.
(function () {
  if (!window.Chart) return;
  Chart.defaults.font.family = "'DM Sans', system-ui, sans-serif";
  Chart.defaults.font.size = 11;
  Chart.defaults.maintainAspectRatio = false;
  Chart.defaults.plugins.legend.display = false;

  // Plugin "extras": faixas de fundo, linhas verticais, rótulos e valores nas barras (sem bibliotecas extras)
  Chart.register({
    id: 'extras',
    beforeDatasetsDraw(chart, _, o) {
      const { ctx, chartArea: a, scales } = chart;
      ctx.save();
      (o.faixas || []).forEach((f) => {           // faixas horizontais pelo eixo y
        const y1 = scales.y.getPixelForValue(f.ate ?? scales.y.max), y2 = scales.y.getPixelForValue(f.de);
        ctx.fillStyle = f.cor;
        ctx.fillRect(a.left, Math.max(a.top, y1), a.right - a.left, Math.min(a.bottom, y2) - Math.max(a.top, y1));
        if (f.rotulo) { ctx.fillStyle = f.corTexto || '#64748b'; ctx.font = '600 10px DM Sans, sans-serif';
          ctx.textAlign = 'right'; ctx.fillText(f.rotulo, a.right - 4, Math.max(a.top, y1) + 12); }
      });
      (o.verticais || []).forEach((v) => {        // separadores de dia (índice no eixo x)
        const x = scales.x.getPixelForValue(v.i) - (scales.x.getPixelForValue(1) - scales.x.getPixelForValue(0)) / 2;
        ctx.strokeStyle = '#cbd5e1'; ctx.setLineDash([3, 3]); ctx.beginPath();
        ctx.moveTo(x, a.top); ctx.lineTo(x, a.bottom); ctx.stroke(); ctx.setLineDash([]);
      });
      (o.limiaresX || []).forEach((l) => {        // limiares verticais em barras horizontais
        const x = scales.x.getPixelForValue(l.valor);
        if (x < a.left || x > a.right) return;
        ctx.strokeStyle = l.cor; ctx.setLineDash([5, 4]); ctx.beginPath();
        ctx.moveTo(x, a.top); ctx.lineTo(x, a.bottom); ctx.stroke(); ctx.setLineDash([]);
        ctx.fillStyle = l.cor; ctx.font = '600 10px DM Sans, sans-serif'; ctx.textAlign = 'center';
        ctx.fillText(l.rotulo, x, a.top - 4);
      });
      ctx.restore();
    },
    afterDatasetsDraw(chart, _, o) {
      const { ctx } = chart;
      ctx.save();
      if (o.pico) {                                // rótulo no ponto de pico
        const p = chart.getDatasetMeta(0).data[o.pico.i];
        if (p) { ctx.fillStyle = '#7f1d1d'; ctx.font = '700 11px DM Sans, sans-serif'; ctx.textAlign = 'center';
          ctx.fillText(o.pico.texto, p.x, p.y - 10); ctx.beginPath(); ctx.arc(p.x, p.y, 4, 0, 7); ctx.fill(); }
      }
      if (o.valores) {                             // valor escrito na ponta das barras
        chart.data.datasets.forEach((ds, k) => chart.getDatasetMeta(k).type === 'line' ? null : chart.getDatasetMeta(k).data.forEach((b, i) => {
          const v = ds.data[i]; if (v === null || v === undefined || (o.valores.ocultarZero && !v)) return;
          ctx.fillStyle = '#334155'; ctx.font = '600 10px DM Sans, sans-serif';
          const texto = o.valores.texto ? o.valores.texto(v, i) : String(v);
          if (chart.options.indexAxis === 'y') { ctx.textAlign = 'left'; ctx.fillText(texto, b.x + 6, b.y + 3); }
          else { ctx.textAlign = 'center'; ctx.fillText(texto, b.x, b.y - 4); }
        }));
      }
      ctx.restore();
    },
  });

  const dados = (id) => { const el = document.getElementById('d-' + id); return el ? JSON.parse(el.textContent) : null; };
  const escrever = (id, texto) => { const el = document.getElementById('resumo-' + id); if (el) el.textContent = texto; };
  const graficos = {};

  function comDistrito(id, desenhar) {
    const d = dados(id);
    if (!d) return;
    const select = document.querySelector(`select[data-grafico="${id}"]`);
    const mostrar = (opcao) => {
      if (graficos[id]) graficos[id].destroy();
      graficos[id] = desenhar(d.series[opcao], opcao, d);
    };
    if (select) {
      select.innerHTML = d.opcoes.map((o) => `<option>${o}</option>`).join('');
      select.addEventListener('change', () => mostrar(select.value));
    }
    mostrar(d.opcoes[0]);
  }

  // Calor nas próximas 48 h
  comDistrito('calor', (s, opcao, d) => {
    if (s.pico) escrever('calor', `Pico: ${s.pico.valor.toFixed(0)} °C ${s.pico.rotulo}` +
      (opcao === 'Todos' ? ` no ${s.pico.distrito}` : '') + ` · ${s.pico.faixa.toLowerCase()}`);
    return new Chart(document.getElementById('calor'), {
      type: 'line',
      data: { labels: s.rotulos, datasets: [{ data: s.indice, borderColor: '#dc2626', borderWidth: 2.5,
                                              pointRadius: 0, tension: 0.35 }] },
      options: {
        interaction: { mode: 'index', intersect: false },
        scales: { y: { suggestedMin: 24, suggestedMax: 44, ticks: { callback: (v) => v + ' °C' } },
                  x: { ticks: { maxTicksLimit: 12 } } },
        plugins: {
          tooltip: { callbacks: { label: (c) => [
            `Sensação térmica: ${c.raw} °C`, `Temperatura: ${s.temperatura[c.dataIndex]} °C`,
            `Umidade: ${s.umidade[c.dataIndex] ?? '—'}%`].concat(opcao === 'Todos' ? [`Distrito: ${s.distrito[c.dataIndex]}`] : []) } },
          extras: {
            faixas: [{ de: d.faixas.cautela_extrema, ate: d.faixas.perigo, cor: 'rgba(245,158,11,0.15)',
                       rotulo: 'cautela extrema', corTexto: '#b45309' },
                     { de: d.faixas.perigo, cor: 'rgba(220,38,38,0.15)', rotulo: 'perigo', corTexto: '#991b1b' }],
            verticais: s.quebras_dia.map((i) => ({ i })),
            pico: s.pico ? { i: s.pico.pos, texto: `${s.pico.valor.toFixed(0)} °C` } : null,
          },
        },
      },
    });
  });

  // Noites quentes
  comDistrito('noites', (s, _o, d) => new Chart(document.getElementById('noites'), {
    type: 'bar',
    data: { labels: s.rotulos, datasets: [{ data: s.minima,
      backgroundColor: s.minima.map((v) => (v !== null && v >= d.limiar ? '#dc2626' : '#fdba74')) }] },
    options: { scales: { y: { suggestedMin: 20, suggestedMax: 30, ticks: { callback: (v) => v + ' °C' } } },
               plugins: { extras: { faixas: [{ de: d.limiar, cor: 'rgba(220,38,38,0.08)', rotulo: `noite quente (≥ ${d.limiar} °C)`, corTexto: '#991b1b' }],
                                    valores: { texto: (v) => v.toFixed(1) + ' °C' } } } },
  }));

  // Chuva prevista nas próximas 24 h: barras horizontais, da maior para a menor
  const prevista = dados('chuva-prevista');
  if (prevista) {
    new Chart(document.getElementById('chuva-prevista'), {
      type: 'bar',
      data: { labels: prevista.distritos, datasets: [{ data: prevista.mm, backgroundColor: prevista.cores }] },
      options: { indexAxis: 'y', layout: { padding: { top: 14 } },
                 scales: { x: { beginAtZero: true, grace: '45%', suggestedMax: prevista.limiares.forte * 1.2,
                                ticks: { callback: (v) => v + ' mm' } } },
                 plugins: { tooltip: { enabled: false },
                            extras: { valores: { texto: (v, i) => `${v} mm · ${prevista.classes[i].toLowerCase()}` },
                                      limiaresX: [{ valor: prevista.limiares.forte, cor: '#f97316', rotulo: 'forte' },
                                                  { valor: prevista.limiares.muito_forte, cor: '#dc2626', rotulo: 'muito forte' }] } } },
    });
  }

  // Chuva prevista para os próximos 3 dias
  const CORES_DIAS = ['#1d4ed8', '#60a5fa', '#bfdbfe'];
  comDistrito('chuva-3-dias', (s, opcao) => new Chart(document.getElementById('chuva-3-dias'), {
    type: 'bar',
    data: { labels: s.rotulos, datasets: s.datasets.map((ds, k) => ({ label: ds.nome, data: ds.valores,
      backgroundColor: opcao === 'Todos' ? CORES_DIAS[k] : CORES_DIAS[0] })) },
    options: { plugins: { legend: { display: opcao === 'Todos', position: 'bottom' },
                          extras: { valores: { ocultarZero: true } } },
               scales: { y: { beginAtZero: true, ticks: { callback: (v) => v + ' mm' } } } },
  }));

  // Chuva dos últimos 30 dias: acumulada x normal acumulada
  comDistrito('chuva-30', (s) => {
    if (s.razao !== null) {
      const dif = Math.round((s.razao - 1) * 100);
      escrever('chuva-30', `${s.total} mm em 30 dias · ${Math.abs(dif)}% ${dif >= 0 ? 'acima' : 'abaixo'} do normal (${s.total_normal} mm)`);
    }
    return new Chart(document.getElementById('chuva-30'), {
      type: 'line',
      data: { labels: s.rotulos, datasets: [
        { data: s.acumulado, borderColor: '#2563eb', borderWidth: 3, pointRadius: 0, tension: 0.2,
          backgroundColor: 'rgba(37,99,235,0.08)', fill: true },
        { data: s.normal, borderColor: '#94a3b8', borderWidth: 2, borderDash: [6, 4], pointRadius: 0 },
        { data: s.fortes, borderColor: '#dc2626', backgroundColor: '#dc2626', pointRadius: 5, showLine: false },
      ] },
      options: { interaction: { mode: 'index', intersect: false },
                 scales: { y: { beginAtZero: true, ticks: { callback: (v) => v + ' mm' } }, x: { ticks: { maxTicksLimit: 8 } } },
                 plugins: { tooltip: { callbacks: { label: (c) => (c.datasetIndex === 0
                   ? [`Acumulado: ${c.raw} mm`, `No dia: ${s.diario[c.dataIndex] ?? '—'} mm`]
                   : c.datasetIndex === 1 ? `Normal acumulado: ${c.raw} mm` : 'Dia de chuva forte') } } } },
    });
  });

  // Arboviroses: canal endêmico (zonas empilhadas entre Q1, mediana e Q3)
  const arbo = dados('arbo');
  if (arbo) {
    const zona = (dados, cor, fill) => ({ data: dados, borderColor: 'transparent', pointRadius: 0, backgroundColor: cor, fill, tension: 0.3 });
    const teto = arbo.q3.map((v, i) => (v === null ? null : Math.max(v * 1.6, (arbo.atual[i] || 0) * 1.1)));
    new Chart(document.getElementById('arbo'), {
      type: 'line',
      data: { labels: arbo.rotulos, datasets: [
        { data: arbo.atual, borderColor: '#4c1d95', borderWidth: 3, pointRadius: 0, tension: 0.3, order: 0 },
        zona(arbo.q1, 'rgba(34,197,94,0.25)', 'origin'),
        zona(arbo.mediana, 'rgba(250,204,21,0.30)', '-1'),
        zona(arbo.q3, 'rgba(249,115,22,0.30)', '-1'),
        zona(teto, 'rgba(220,38,38,0.18)', '-1'),
      ] },
      options: { interaction: { mode: 'index', intersect: false },
                 scales: { y: { beginAtZero: true }, x: { ticks: { maxTicksLimit: 13 } } },
                 plugins: { tooltip: { filter: (i) => i.datasetIndex === 0,
                   callbacks: { label: (c) => `${arbo.ano}: ${c.raw} casos · esperado até ${arbo.mediana[c.dataIndex]} (mediana)` } } } },
    });
  }

  // Alertas dos últimos 30 dias, por tipo, e as ações registradas
  const CORES_TIPO = { Chuva: '#2563eb', Calor: '#dc2626', INMET: '#f59e0b', Outros: '#94a3b8' };
  comDistrito('alertas', (s) => {
    escrever('alertas', `${s.total} alerta${s.total === 1 ? '' : 's'} em 30 dias`);
    return new Chart(document.getElementById('alertas'), {
      data: { labels: s.rotulos, datasets: s.datasets.map((ds) => ({ type: 'bar', label: ds.nome, data: ds.valores,
                backgroundColor: CORES_TIPO[ds.nome], stack: 'a' })).concat([{ type: 'line', label: 'Ações registradas',
                data: s.acoes, borderColor: '#0f172a', borderWidth: 2, pointRadius: 0, cubicInterpolationMode: 'monotone' }]) },
      options: { plugins: { legend: { display: true, position: 'bottom' } },
                 scales: { x: { stacked: true, ticks: { maxTicksLimit: 8 } }, y: { stacked: true, beginAtZero: true, ticks: { precision: 0 } } } },
    });
  });

  // Tempo de resposta
  comDistrito('resposta', (s) => new Chart(document.getElementById('resposta'), {
    data: { labels: s.rotulos, datasets: [
      { type: 'bar', label: 'Horas até a primeira ação (mediana)', data: s.mediana_h, backgroundColor: '#0d9488', yAxisID: 'y' },
      { type: 'line', label: 'Alertas sem nenhuma ação', data: s.sem_acao, borderColor: '#dc2626', backgroundColor: '#dc2626',
        pointRadius: 4, yAxisID: 'y2' },
    ] },
    options: { plugins: { legend: { display: true, position: 'bottom' }, extras: { valores: { texto: (v) => v + ' h' } } },
               scales: { y: { beginAtZero: true, ticks: { callback: (v) => v + ' h' } },
                         y2: { position: 'right', beginAtZero: true, grid: { drawOnChartArea: false }, ticks: { precision: 0 } } } },
  }));
})();
