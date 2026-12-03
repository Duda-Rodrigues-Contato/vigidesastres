// Tela: alertas/acoes.html
// Dados do servidor chegam pelo json_script do template (o Django escapa o conteúdo).

function getToday() {
  const now = new Date();
  const year = now.getFullYear();
  const month = String(now.getMonth() + 1).padStart(2, '0');
  const day = String(now.getDate()).padStart(2, '0');
  return `${year}-${month}-${day}`;
}


function formatDate(isoDate) {
  const [year, month, day] = isoDate.split('-');
  return `${day}/${month}/${year}`;
}

// Concluída -> não aceita data futura | Em andamento -> sem limite
function updateDateLimit() {
  const status = document.getElementById('action-status-input').value;
  const dateInput = document.getElementById('action-date-input');

  if (status === 'Concluída') {
    dateInput.max = getToday();
  } else {
    dateInput.removeAttribute('max');
  }
}


document.getElementById('action-status-input').addEventListener('change', updateDateLimit);
updateDateLimit();


let actionsList = JSON.parse(document.getElementById('dados-acoes').textContent);

let currentFilter = 'Todos';

// O que vem do usuário (nome, equipe) é escapado antes de ir para o HTML.
function escapar(texto) {
  const div = document.createElement('div');
  div.textContent = texto ?? '';
  return div.innerHTML;
}

const STATUS = {
  'Em andamento': { classe: 'bg-orange-50 text-orange-700 ring-orange-200', icone: 'loader' },
  'Concluída': { classe: 'bg-teal-50 text-teal-700 ring-teal-200', icone: 'check' },
};

function renderActions() {
  const tbody = document.getElementById('actions-table-body');
  tbody.innerHTML = '';

  const filtered = currentFilter === 'Todos'
    ? actionsList
    : actionsList.filter(a => a.status === currentFilter);

  document.querySelectorAll('[data-contagem]').forEach(el => {
    const filtro = el.dataset.contagem;
    el.textContent = filtro === 'Todos' ? actionsList.length : actionsList.filter(a => a.status === filtro).length;
  });

  if (!filtered.length) {
    tbody.innerHTML = `
      <tr><td colspan="5" class="px-5 py-12 text-center">
        <i data-lucide="clipboard-list" class="mx-auto h-8 w-8 text-slate-300"></i>
        <p class="mt-2 font-semibold text-slate-700">Nenhuma ação ${currentFilter === 'Todos' ? 'registrada' : 'neste filtro'}</p>
        <p class="text-sm text-slate-500">Use "Registrar ação" para anotar o que a equipe está fazendo.</p>
      </td></tr>`;
    lucide.createIcons();
    return;
  }

  filtered.forEach(action => {
    const tr = document.createElement('tr');
    tr.className = 'transition-colors hover:bg-slate-50';
    const s = STATUS[action.status] || { classe: 'bg-slate-100 text-slate-600 ring-slate-200', icone: 'circle' };

    tr.innerHTML = `
          <td class="px-5 py-3.5 font-semibold text-slate-900">${escapar(action.name)}</td>
          <td class="px-5 py-3.5 text-slate-500">${escapar(action.team)}</td>
          <td class="px-5 py-3.5"><span class="rounded-md bg-slate-100 px-2 py-0.5 text-xs font-bold text-slate-700">${escapar(action.district)}</span></td>
          <td class="px-5 py-3.5 text-slate-500">${escapar(action.date)}</td>
          <td class="px-5 py-3.5"><span class="inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-semibold ring-1 ${s.classe}">
            <i data-lucide="${s.icone}" class="h-3 w-3"></i>${escapar(action.status)}</span></td>
        `;
    tbody.appendChild(tr);
  });
  lucide.createIcons();
}

function setFilter(filter) {
  currentFilter = filter;
  document.querySelectorAll('.filter-btn').forEach(btn => {
    const ativo = btn.id === `filter-${filter}`;
    btn.classList.toggle('chip-ativo', ativo);
    btn.classList.toggle('text-slate-600', !ativo);
  });

  renderActions();
}

function toggleModal(show) {
  const modal = document.getElementById('action-modal');
  if (show) modal.classList.remove('hidden');
  else modal.classList.add('hidden');
}

function submitNewAction(e) {
  e.preventDefault();
  const name = document.getElementById('action-name-input').value.trim();
  const team = document.getElementById('action-team-input').value.trim() || 'Equipe designada';
  const district = document.getElementById('action-district-input').value;
  const date = document.getElementById('action-date-input').value;
  const status = document.getElementById('action-status-input').value;

  if (!name || !date) return;

  // Validação extra: o max não barra datas digitadas à mão
  // nem o caso de trocar o status para Concluída depois de escolher uma data futura
  if (status === 'Concluída' && date > getToday()) {
    alert('Uma ação concluída não pode ter data posterior a hoje.');
    return;
  }

  const csrf = document.cookie.split('; ').find(c => c.startsWith('csrftoken='))?.split('=')[1] || '';
  const botao = e.target.querySelector('button[type="submit"]');
  botao.disabled = true;
  // Só limpa e fecha depois que o servidor aceitou: se recusar, o que foi digitado continua no formulário.
  fetch('/api/acoes/', {
    method: 'POST', headers: {'Content-Type': 'application/json', 'X-CSRFToken': csrf},
    body: JSON.stringify({name, team, district, date, status})
  }).then(async r => {
    const dados = await r.json();
    if (!r.ok) { alert(dados.erro || 'Não foi possível salvar a ação.'); return; }
    actionsList.unshift(dados);
    e.target.reset();
    updateDateLimit();
    toggleModal(false);
    renderActions();
  }).catch(() => alert('Sem conexão com o servidor. Tente de novo.'))
    .finally(() => { botao.disabled = false; });
}

lucide.createIcons();
renderActions();
