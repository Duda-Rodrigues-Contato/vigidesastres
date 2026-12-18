// Tela: alertas/alertas.html
// Dados do servidor chegam pelo json_script do template (o Django escapa o conteúdo).

const alertsData = JSON.parse(document.getElementById('dados-alertas').textContent);

// Texto que vem do banco é escapado antes de ir para o HTML.
function escapar(texto) {
  const div = document.createElement('div');
  div.textContent = texto ?? '';
  return div.innerHTML;
}

function renderTable(items) {
  const tbody = document.getElementById('alerts-table-body');
  const noResults = document.getElementById('no-results');
  tbody.innerHTML = '';

  if (items.length === 0) {
    noResults.classList.remove('hidden');
    return;
  }
  noResults.classList.add('hidden');

  items.forEach(alert => {
    const tr = document.createElement('tr');
    tr.className = "hover:bg-slate-50 transition-colors";

    const sevBadge = alert.severity === 'ALTO' ? 'bg-red-50 text-red-700 ring-red-200' : alert.severity === 'MÉDIO' ? 'bg-orange-50 text-orange-700 ring-orange-200' : 'bg-teal-50 text-teal-700 ring-teal-200';
    const stBadge = alert.status === 'Em aberto' ? 'bg-red-50 text-red-700 ring-red-200' : alert.status === 'Monitorando' ? 'bg-orange-50 text-orange-700 ring-orange-200' : 'bg-slate-100 text-slate-600 ring-slate-200';

    tr.innerHTML = `
      <td class="px-5 py-4"><span class="inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-semibold ring-1 ${sevBadge}">${escapar(alert.severity)}</span></td>
      <td class="px-5 py-4 font-semibold text-slate-900">${escapar(alert.title)}</td>
      <td class="px-5 py-4 text-slate-500">${escapar(alert.type)}</td>
      <td class="px-5 py-4"><span class="rounded-md bg-slate-100 px-2 py-0.5 text-xs font-bold text-slate-700">${escapar(alert.area)}</span></td>
      <td class="px-5 py-4 text-slate-500">${escapar(alert.date)}</td>
      <td class="px-5 py-4 text-slate-500">${escapar(alert.time)}</td>
      <td class="px-5 py-4"><span class="inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-semibold ring-1 ${stBadge}">${escapar(alert.status)}</span></td>
      <td class="px-5 py-4">
        <select onchange="mudarStatus(${Number(alert.id)}, this.value)" class="rounded-lg border border-slate-300 bg-white px-2 py-1 text-xs focus:border-brand-teal focus:outline-none">
          <option value="">Mudar status…</option>
          <option value="aberto">Em aberto</option>
          <option value="monitorando">Monitorando</option>
          <option value="encerrado">Encerrado</option>
        </select>
      </td>
    `;
    tbody.appendChild(tr);
  });
}

function filterAlerts() {
  const search = document.getElementById('search-input').value.toLowerCase();
  const type = document.getElementById('type-filter').value;
  const district = document.getElementById('district-filter').value;

  const filtered = alertsData.filter(a => {
    const matchesSearch = `${a.title} ${a.area}`.toLowerCase().includes(search);
    const matchesType = type === 'Todos' || a.type === type;
    const matchesDistrict = district === 'Todos' || a.area === district;
    return matchesSearch && matchesType && matchesDistrict;
  });

  renderTable(filtered);
}

function csrf() {
  return document.cookie.split('; ').find(c => c.startsWith('csrftoken='))?.split('=')[1] || '';
}

async function mudarStatus(id, status) {
  if (!status) return;
  const r = await fetch(`/api/alertas/${id}/status/`, {
    method: 'POST', headers: {'Content-Type': 'application/json', 'X-CSRFToken': csrf()},
    body: JSON.stringify({status})
  });
  if (r.ok) location.reload();
  else alert((await r.json().catch(() => ({}))).erro || 'Não foi possível mudar o status.');
}

lucide.createIcons();
renderTable(alertsData);
