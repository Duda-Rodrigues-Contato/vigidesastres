// ============================================================================
// MÓDULO DE RELATÓRIOS: Utilitários de Data
// ============================================================================

/**
 * Retorna a data de hoje no formato "AAAA-MM-DD" (Local, não UTC).
 */
function getToday() {
  const hoje = new Date();
  const ano = hoje.getFullYear();
  const mes = String(hoje.getMonth() + 1).padStart(2, '0'); // Mês começa em 0
  const dia = String(hoje.getDate()).padStart(2, '0');

  return `${ano}-${mes}-${dia}`;
}

/**
 * Converte uma data "AAAA-MM-DD" para o formato brasileiro "DD/MM/AAAA".
 * (Separar a string evita o bug clássico de fuso horário do JS).
 */
function formatDate(isoDate) {
  const [ano, mes, dia] = isoDate.split('-');
  return `${dia}/${mes}/${ano}`;
}


// ============================================================================
// MÓDULO DE RELATÓRIOS: Geração e Pré-visualização
// ============================================================================

// ============================================================================
// Montagem do relatório com os dados reais (API /api/relatorio/)
// ============================================================================

const num = (v) => (v == null ? '--' : Number(v).toLocaleString('pt-BR', { maximumFractionDigits: 1 }));

function escapar(texto) {
  const div = document.createElement('div');
  div.textContent = texto ?? '';
  return div.innerHTML;
}

function kpi(rotulo, valor, detalhe) {
  return `<div class="bloco-rel rounded-lg border border-slate-200 p-3">
      <p class="text-[11px] font-semibold uppercase tracking-wide text-slate-500">${rotulo}</p>
      <p class="mt-1 text-2xl font-extrabold text-brand-navy">${valor}</p>
      ${detalhe ? `<p class="text-[11px] text-slate-500">${detalhe}</p>` : ''}
    </div>`;
}

function secao(titulo, conteudo) {
  return `<section class="bloco-rel mt-8">
      <h3 class="border-b border-slate-200 pb-2 font-bold text-brand-navy">${titulo}</h3>${conteudo}</section>`;
}

function semDado(texto) {
  return `<p class="mt-3 rounded-md bg-slate-50 p-3 text-sm text-slate-500">${texto}</p>`;
}

const plural = (n, um, varios) => (n === 1 ? um : varios);

// Barras horizontais por distrito (o PDF reproduz igual, sem depender de canvas)
function barras(porDistrito, unidade, cor) {
  const maior = Math.max(...Object.values(porDistrito), 0) || 1;
  return `<div class="mt-3 space-y-1.5">${Object.entries(porDistrito).map(([d, v]) => `
      <div class="grid grid-cols-[4rem_1fr_4.5rem] items-center gap-2 text-xs">
        <span class="font-semibold text-slate-700">${escapar(d)}</span>
        <div class="h-3 rounded-sm bg-slate-100"><div class="h-full rounded-sm" style="width:${(100 * v) / maior}%;background:${cor}"></div></div>
        <span class="text-right font-semibold text-slate-700">${num(v)}${unidade ? ' ' + unidade : ''}</span>
      </div>`).join('')}</div>`;
}

function tabela(cabecalho, linhas) {
  return `<table class="mt-3 w-full text-left text-xs">
      <thead class="border-b border-slate-200 text-slate-500"><tr>${cabecalho.map((c) => `<th class="py-1.5 pr-2 font-semibold">${c}</th>`).join('')}</tr></thead>
      <tbody class="divide-y divide-slate-100">${linhas.map((l) => `<tr>${l.map((c) => `<td class="py-1.5 pr-2 text-slate-700">${escapar(c)}</td>`).join('')}</tr>`).join('')}</tbody>
    </table>`;
}

function renderRelatorio(r, itens) {
  const todos = r.distrito === 'Todos os distritos';
  const kpis = [], corpo = [], fontes = [];

  if (itens.has('alertas')) {
    const a = r.alertas;
    kpis.push(kpi('Alertas', a ? num(a.total) : '--', a ? `${a.alto} alto · ${a.medio} médio` : 'indisponível'));
    const html = !a ? semDado('Não foi possível ler os alertas agora.')
      : !a.total ? semDado('Nenhum alerta emitido no período.')
      : `<p class="mt-3 text-sm text-slate-700"><strong>${a.total}</strong> ${plural(a.total, 'alerta', 'alertas')} no período:
           ${a.alto} de nível alto e ${a.medio} médio. ${a.abertos} ainda em aberto ou em monitoramento,
           ${a.encerrados} ${plural(a.encerrados, 'encerrado', 'encerrados')}.</p>`
        + (todos ? barras(a.por_distrito, '', '#0D3B66') : '')
        + tabela(['Data', 'Distrito', 'Nível', 'Alerta', 'Status'], a.recentes.map((x) => [x.data, x.distrito, x.nivel, x.titulo, x.status]));
    corpo.push(secao('Alertas emitidos', html));
    fontes.push('alertas e ações: registros do Sentinela');
  }

  if (itens.has('casos')) {
    const c = r.casos;
    kpis.push(kpi('Casos notificados', c ? num(c.notificados) : '--', c ? 'arboviroses · cidade' : 'sem semana no período'));
    const html = !c ? semDado('Nenhuma semana epidemiológica do InfoDengue cobre este período.')
      : `<p class="mt-3 text-sm text-slate-700"><strong>${num(c.notificados)}</strong> casos notificados de arboviroses em ${c.semanas}
           ${plural(c.semanas, 'semana epidemiológica', 'semanas epidemiológicas')} (${c.de} a ${c.ate}); estimativa corrigida pelo
           atraso de notificação: <strong>${num(c.estimados)}</strong>.${c.nivel_ultima ? ` Nível de alerta na última semana: <strong>${escapar(c.nivel_ultima)}</strong>.` : ''}</p>`
        + (Object.keys(c.por_doenca).length ? tabela(['Doença', 'Casos estimados'], Object.entries(c.por_doenca).map(([d, n]) => [d.charAt(0).toUpperCase() + d.slice(1), num(n)])) : '')
        + (!todos ? '<p class="mt-2 text-[11px] text-amber-700">Dado da cidade inteira: o InfoDengue não separa por distrito sanitário.</p>' : '');
    corpo.push(secao('Casos de arboviroses', html));
    fontes.push('casos: InfoDengue (semanas epidemiológicas, Recife)');
  }

  if (itens.has('acoes')) {
    const a = r.acoes;
    kpis.push(kpi('Ações', a ? num(a.total) : '--', a ? `${a.concluidas} concluídas · ${a.andamento} em andamento` : 'indisponível'));
    const html = !a ? semDado('Não foi possível ler as ações agora.')
      : !a.total ? semDado('Nenhuma ação registrada no período.')
      : `<p class="mt-3 text-sm text-slate-700"><strong>${a.total}</strong> ${plural(a.total, 'ação', 'ações')} de ${a.equipes}
           ${plural(a.equipes, 'equipe', 'equipes')}: ${a.concluidas} ${plural(a.concluidas, 'concluída', 'concluídas')} e ${a.andamento} em andamento.</p>`
        + (todos ? barras(a.por_distrito, '', '#00A896') : '')
        + tabela(['Data', 'Distrito', 'Ação', 'Equipe', 'Status'], a.recentes.map((x) => [x.data, x.distrito, x.nome, x.equipe, x.status]));
    corpo.push(secao('Ações realizadas', html));
  }

  if (itens.has('chuva')) {
    const c = r.chuva;
    const valor = c ? (todos ? c.media : c.do_distrito) : null;
    kpis.push(kpi('Chuva acumulada', c ? `${num(valor)} mm` : '--', c ? (todos ? 'média dos distritos' : escapar(r.distrito)) : 'sem leitura no período'));
    const html = !c ? semDado('Não há leituras de chuva para este período (CEMADEN a partir de out/2026; histórico por distrito até 2024).')
      : `<p class="mt-3 text-sm text-slate-700">${todos
          ? `Média de <strong>${num(c.media)} mm</strong> entre os distritos; o mais chuvoso foi o <strong>${escapar(c.maior_distrito)}</strong>, com ${num(c.maior_mm)} mm.`
          : `<strong>${escapar(r.distrito)}</strong>: ${num(c.do_distrito)} mm acumulados (média da cidade: ${num(c.media)} mm).`}</p>`
        + barras(c.por_distrito, 'mm', '#3b82f6');
    corpo.push(secao('Chuva acumulada no período', html));
    if (c) fontes.push(`chuva: ${escapar(c.fonte)}`);
  }

  const caixaKpis = document.getElementById('report-kpis');
  caixaKpis.innerHTML = kpis.join('');
  caixaKpis.className = `grid gap-3 grid-cols-2 ${kpis.length >= 4 ? 'sm:grid-cols-4' : kpis.length === 3 ? 'sm:grid-cols-3' : ''}`;
  document.getElementById('report-corpo').innerHTML = corpo.join('');
  document.getElementById('report-rodape').innerHTML =
    `Gerado em ${escapar(r.gerado_em)} pelo Sentinela. Fontes: ${fontes.join('; ') || 'nenhum item selecionado'}.`;
}

/**
 * Manipula a submissão do formulário: valida, busca os números reais e monta a prévia.
 */
async function generateReport(e) {
  e.preventDefault();

  const inputStart = document.getElementById('report-start').value;
  const inputEnd = document.getElementById('report-end').value;
  const inputDistrict = document.getElementById('report-district').value;

  if (!inputStart || !inputEnd) return alert('Preencha a data inicial e a data final.');
  if (inputStart > inputEnd) return alert('A data inicial não pode ser maior que a data final.');
  const hoje = getToday();
  if (inputStart > hoje || inputEnd > hoje) return alert('As datas não podem ser posteriores à data de hoje.');

  const itens = new Set(Array.from(document.querySelectorAll('.report-option:checked')).map((o) => o.value));
  if (!itens.size) return alert('Escolha pelo menos um dado para incluir no relatório.');

  const botao = e.target.querySelector('button[type="submit"]');
  const textoBotao = botao.innerHTML;
  botao.disabled = true;
  botao.innerHTML = '<i data-lucide="loader-2" class="h-4 w-4 animate-spin"></i> Buscando dados…';
  lucide.createIcons();
  try {
    const params = new URLSearchParams({ inicio: inputStart, fim: inputEnd, distrito: inputDistrict });
    const resposta = await fetch(`/api/relatorio/?${params}`);
    const dados = await resposta.json();
    if (!resposta.ok) return alert(dados.erro || 'Não foi possível gerar o relatório.');

    document.getElementById('preview-subtitle').innerText =
      `${formatDate(inputStart)} a ${formatDate(inputEnd)} (${dados.periodo.dias} dias) · ${inputDistrict}`;
    renderRelatorio(dados, itens);
    document.getElementById('empty-preview').classList.add('hidden');
    document.getElementById('generated-preview').classList.remove('hidden');
  } catch (erro) {
    console.error(erro);
    alert('Sem conexão com o servidor. Tente de novo.');
  } finally {
    botao.disabled = false;
    botao.innerHTML = textoBotao;
    lucide.createIcons();
  }
}

async function downloadPdf() {
  // O ícone fica visível desde o início; só baixa se a prévia já foi gerada
  const previa = document.getElementById('generated-preview');
  if (previa.classList.contains('hidden')) {
    return alert('Gere a prévia do relatório antes de baixar o PDF.');
  }

  const folha = document.getElementById('report-sheet');
  const botao = document.getElementById('btn-download-pdf');

  const inicio = document.getElementById('report-start').value;
  const fim = document.getElementById('report-end').value;
  const nomeArquivo = `relatorio-sentinela_${inicio}_a_${fim}.pdf`;

  botao.disabled = true;
  try {
    await html2pdf()
      .set({
        margin: 10,
        filename: nomeArquivo,
        image: { type: 'jpeg', quality: 0.98 },
        html2canvas: { scale: 2, useCORS: true, backgroundColor: '#ffffff' },
        jsPDF: { unit: 'mm', format: 'a4', orientation: 'portrait' },
        pagebreak: { mode: ['css', 'legacy'], avoid: ['.bloco-rel', 'tr'] },
      })
      .from(folha)
      .save();
  } catch (erro) {
    console.error(erro);
    alert('Não foi possível gerar o PDF. Tente novamente.');
  } finally {
    botao.disabled = false;
  }
}

// ============================================================================
// INICIALIZAÇÃO: Travas e Limites do Calendário
// ============================================================================

const startInput = document.getElementById('report-start');
const endInput = document.getElementById('report-end');
const today = getToday();

if (startInput && endInput) {
  // Impede a seleção de datas no futuro
  startInput.max = today;
  endInput.max = today;

  // Ao alterar a data inicial, a data final nunca pode ser anterior a ela
  startInput.addEventListener('change', () => {
    endInput.min = startInput.value;
  });

  // Atalhos de período: 7, 30, 90 dias ou o ano corrente, sempre terminando hoje
  document.querySelectorAll('[data-atalho]').forEach((botao) => {
    botao.addEventListener('click', () => {
      const fim = new Date();
      const inicio = botao.dataset.atalho === 'ano'
        ? new Date(fim.getFullYear(), 0, 1)
        : new Date(fim.getFullYear(), fim.getMonth(), fim.getDate() - (Number(botao.dataset.atalho) - 1));
      const iso = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
      startInput.value = iso(inicio);
      endInput.value = today;
      endInput.min = startInput.value;
    });
  });
}
