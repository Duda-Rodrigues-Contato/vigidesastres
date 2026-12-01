// ============================================================================
// Tela: mapa/mapa.html
//
//  - Distritos: cada um com sua cor (ou cor pela situação), rótulo no mapa e
//    um card com tudo o que se sabe dele ao clicar.
//  - Busca única: distritos, bairros, abrigos, escolas, CRAS e unidades de saúde.
//  - Camadas temáticas (chuva, risco, comunidades, vulnerabilidade, perfis,
//    dengue) e pontos (unidades de saúde, rede de apoio).
// Cada parte roda isolada: se uma API falhar, o resto do mapa continua.
// ============================================================================
(function () {
  'use strict';

  // ─── Utilitários ──────────────────────────────────────────────────────────
  const $ = (id) => document.getElementById(id);
  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const vazio = (v) => v === null || v === undefined || Number.isNaN(v);
  const fmt1 = (v) => Number(v).toLocaleString('pt-BR', { minimumFractionDigits: 1, maximumFractionDigits: 1 });
  const fmtInt = (v) => (vazio(v) ? '—' : Math.round(v).toLocaleString('pt-BR'));
  const formatarMm = (v) => (vazio(v) ? 'sem dado' : `${fmt1(v)} mm`);
  // sem acento e minúsculo, para a busca achar "sao jose" em "São José"
  const normalizar = (s) => String(s ?? '').normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase().trim();
  const icones = () => { try { if (window.lucide) window.lucide.createIcons(); } catch (_) { /* ícones são enfeite */ } };
  const memoria = {
    ler(k) { try { return localStorage.getItem(k); } catch (_) { return null; } },
    gravar(k, v) { try { localStorage.setItem(k, v); } catch (_) { /* sem memória, segue */ } },
  };
  function seguro(nome, fn) {
    const registrar = (e) => console.error(`[mapa] falha em "${nome}":`, e);
    try {
      const r = fn();
      if (r && typeof r.catch === 'function') r.catch(registrar); // funções async
      return r;
    } catch (e) { registrar(e); return undefined; }
  }

  let timerAviso = null;
  function aviso(texto, ms = 3500) {
    const el = $('aviso-mapa');
    if (!el) return;
    el.textContent = texto;
    el.classList.remove('hidden');
    clearTimeout(timerAviso);
    if (ms) timerAviso = setTimeout(() => el.classList.add('hidden'), ms);
  }

  // fetch que entende erro do servidor (503 = banco fora do ar) em vez de quebrar em silêncio
  let avisouBanco = false;
  async function buscarJson(url, nome) {
    try {
      const r = await fetch(url, { headers: { Accept: 'application/json' } });
      if (!r.ok) throw new Error(`HTTP ${r.status}`);
      return await r.json();
    } catch (e) {
      console.error(`[mapa] não foi possível carregar ${nome}:`, e);
      if (!avisouBanco) { avisouBanco = true; aviso(`Não foi possível carregar ${nome}. Parte do mapa pode ficar vazia.`, 6000); }
      return null;
    }
  }

  if (!window.L) {
    aviso('Não foi possível carregar o mapa (verifique a conexão com a internet).', 0);
    return;
  }

  // ─── Mapa base ────────────────────────────────────────────────────────────
  const map = L.map('map', { zoomControl: false, preferCanvas: false }).setView([-8.05, -34.92], 12);
  const baseRuas = L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}', {
    attribution: 'Mapa &copy; Esri', maxZoom: 19,
  });
  const baseSatelite = L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}', {
    attribution: 'Imagem &copy; Esri', maxZoom: 19,
  });
  baseRuas.addTo(map);
  L.control.zoom({ position: 'bottomright' }).addTo(map);

  const linhaPop = (rotulo, valor) => `<li><span>${esc(rotulo)}</span><span>${esc(valor)}</span></li>`;
  const comoChegar = (lat, lon) => `<a href="https://www.google.com/maps/dir/?api=1&destination=${lat},${lon}" target="_blank" rel="noopener">Como chegar</a>`;

  // ─── Geometria: em que distrito/bairro cai um ponto ──────────────────────
  function noAnel(x, y, anel) {
    let dentro = false;
    for (let i = 0, j = anel.length - 1; i < anel.length; j = i++) {
      const [xi, yi] = anel[i], [xj, yj] = anel[j];
      if ((yi > y) !== (yj > y) && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) dentro = !dentro;
    }
    return dentro;
  }
  function noPoligono(x, y, aneis) {
    if (!aneis.length || !noAnel(x, y, aneis[0])) return false;
    for (let k = 1; k < aneis.length; k++) if (noAnel(x, y, aneis[k])) return false; // buraco
    return true;
  }
  function pontoNaGeometria(lon, lat, g) {
    if (!g) return false;
    if (g.type === 'Polygon') return noPoligono(lon, lat, g.coordinates);
    if (g.type === 'MultiPolygon') return g.coordinates.some((p) => noPoligono(lon, lat, p));
    return false;
  }

  // ─── Distritos ────────────────────────────────────────────────────────────
  // Uma cor por distrito, na ordem fixa da paleta validada para daltonismo.
  // A cor IDENTIFICA o distrito; não indica risco (para isso há "cor por situação").
  const CORES_DISTRITO = { 1: '#257de0', 2: '#f47230', 3: '#00b894', 4: '#f2a600', 5: '#ee7fac', 6: '#008a17', 7: '#6a4ce2', 8: '#ec4647' };
  const NIVEIS = {
    'ALTO':     { rotulo: 'Risco alto', cor: '#dc3c3d', chip: 'bg-red-100 text-red-800',       icone: 'siren' },
    'MÉDIO':    { rotulo: 'Atenção',    cor: '#f18a59', chip: 'bg-orange-100 text-orange-800', icone: 'alert-triangle' },
    'NORMAL':   { rotulo: 'Normal',     cor: '#0aac23', chip: 'bg-green-100 text-green-800',   icone: 'check-circle-2' },
    'SEM DADO': { rotulo: 'Sem dado',   cor: '#94a3b8', chip: 'bg-slate-100 text-slate-600',   icone: 'help-circle' },
  };
  const ROMANOS = ['I', 'II', 'III', 'IV', 'V', 'VI', 'VII', 'VIII'];

  const situacao = {};          // nome -> dados de /api/situacao-distritos/
  const distritos = [];         // { codigo, nome, cor, feature, layer, rotulo }
  const bairros = [];           // features de /api/bairros/
  const pontos = [];            // { tipo, nome, bairro, lat, lon, marcador }
  let camadaDistritos = null;
  const camadaRotulos = L.layerGroup().addTo(map);
  let destaqueBairro = null;
  let selecionado = null;       // nome do distrito selecionado
  let modoCor = memoria.ler('mapaModoCor') === 'situacao' ? 'situacao' : 'distrito';

  const corDoDistrito = (codigo) => CORES_DISTRITO[codigo] || '#64748b';
  const nivelDe = (nome) => (situacao[nome] && situacao[nome].nivel) || 'SEM DADO';

  // camadas temáticas por cima: os distritos viram só contorno (na cor de cada um)
  const TEMATICAS = ['camada-chuva', 'camada-risco', 'camada-arbo', 'camada-com', 'camada-vul', 'camada-perfil'];
  const ligada = (id) => !!($(id) && $(id).checked);
  const distritosEmContorno = () => TEMATICAS.some(ligada);

  function estiloDistrito(feature) {
    const codigo = feature.properties.cdistscodi;
    const nome = feature.properties.nome;
    const sel = nome === selecionado;
    if (distritosEmContorno()) {
      return { fill: true, fillColor: corDoDistrito(codigo), fillOpacity: sel ? 0.12 : 0, color: corDoDistrito(codigo),
               weight: sel ? 5 : 2.5, opacity: 0.95, dashArray: null };
    }
    const preenchimento = modoCor === 'situacao' ? NIVEIS[nivelDe(nome)].cor : corDoDistrito(codigo);
    return { fill: true, fillColor: preenchimento, fillOpacity: sel ? 0.5 : (modoCor === 'situacao' ? 0.42 : 0.32),
             color: sel ? '#0f172a' : '#ffffff', weight: sel ? 4 : 2.5, opacity: 1, dashArray: null };
  }

  function redesenharDistritos() {
    if (camadaDistritos) camadaDistritos.setStyle(estiloDistrito);
    desenharRotulos();
    desenharLegenda();
  }

  function desenharRotulos() {
    camadaRotulos.clearLayers();
    if (ligada('camada-chuva')) return; // a camada de chuva já traz o nome do distrito no rótulo
    distritos.forEach((d) => {
      const p = d.feature.properties.ponto_rotulo;
      const ponto = p ? [p[1], p[0]] : d.layer.getBounds().getCenter();
      const extra = modoCor === 'situacao' && situacao[d.nome] ? ` · ${NIVEIS[nivelDe(d.nome)].rotulo}` : '';
      const cor = modoCor === 'situacao' ? NIVEIS[nivelDe(d.nome)].cor : d.cor;
      L.marker(ponto, {
        interactive: false, keyboard: false,
        icon: L.divIcon({ className: '', iconSize: null, html: `<div class="rotulo-distrito" style="--cor:${cor}">${esc(d.nome)}${esc(extra)}</div>` }),
      }).addTo(camadaRotulos);
    });
  }

  function desenharLegenda() {
    const itens = $('legenda-itens'), titulo = $('legenda-titulo'), nota = $('legenda-nota');
    if (!itens) return;
    if (modoCor === 'situacao' && !distritosEmContorno()) {
      titulo.textContent = 'Situação de cada distrito';
      const contagem = {};
      distritos.forEach((d) => { const n = nivelDe(d.nome); contagem[n] = (contagem[n] || 0) + 1; });
      itens.innerHTML = Object.entries(NIVEIS).map(([n, cfg]) =>
        `<span class="inline-flex items-center gap-1.5 rounded-md bg-slate-50 px-2 py-1 text-xs font-semibold text-slate-700">
          <span class="size-3 rounded-sm" style="background:${cfg.cor}"></span>${cfg.rotulo} <span class="text-slate-400">${contagem[n] || 0}</span></span>`).join('');
      nota.innerHTML = 'Pelos limites de chuva medida, chuva prevista e maré. <span class="font-semibold">Fonte:</span> CEMADEN e Open-Meteo.';
    } else {
      titulo.textContent = 'Distritos sanitários';
      itens.innerHTML = distritos.map((d) =>
        `<button type="button" data-distrito="${esc(d.nome)}" class="inline-flex items-center gap-1.5 rounded-md px-2 py-1 text-xs font-bold text-slate-700 hover:bg-slate-100 ${d.nome === selecionado ? 'bg-slate-100 ring-1 ring-slate-300' : 'bg-slate-50'}">
          <span class="size-3 rounded-sm" style="background:${d.cor}"></span>${esc(d.nome)}</button>`).join('');
      nota.textContent = distritosEmContorno()
        ? 'Contorno colorido = limite de cada distrito.'
        : 'Cada cor identifica um distrito, não indica risco. Clique para ver detalhes.';
      itens.querySelectorAll('[data-distrito]').forEach((b) =>
        b.addEventListener('click', () => selecionarDistrito(b.dataset.distrito, { zoom: true })));
    }
  }

  function tooltipDistrito(d) {
    const s = situacao[d.nome];
    const zona = ligada('camada-chuva') && zonaDoDistrito[d.nome];
    let linha2 = '';
    if (zona) linha2 = `${formatarMm(zona.chuva_24h_mm)} em 24h`;
    else if (s) linha2 = NIVEIS[nivelDe(d.nome)].rotulo;
    return `<strong>${esc(d.nome)}</strong>${linha2 ? `<br>${esc(linha2)}` : ''}<br><span style="color:#64748b">clique para detalhes</span>`;
  }

  // Dados do distrito calculados a partir dos bairros e pontos já carregados
  function bairrosDoDistrito(codigo) { return bairros.filter((b) => b.properties.distrito_codigo === codigo); }
  function pontosNaGeometria(geom) {
    const contagem = { abrigo: [], escola: [], cras: [], unidade: [] };
    pontos.forEach((p) => { if (contagem[p.tipo] && pontoNaGeometria(p.lon, p.lat, geom)) contagem[p.tipo].push(p); });
    return contagem;
  }
  const bairroEm = (lon, lat) => bairros.find((b) => pontoNaGeometria(lon, lat, b.geometry)) || null;
  const distritoEm = (lon, lat) => distritos.find((d) => pontoNaGeometria(lon, lat, d.feature.geometry)) || null;

  // Enquadra uma área deixando livre o espaço do card (à direita no desktop, embaixo no celular)
  function enquadrar(bounds, maxZoom = 15) {
    if (!bounds || !bounds.isValid()) return;
    const desktop = window.matchMedia('(min-width: 768px)').matches;
    const altura = $('area-mapa').clientHeight;
    map.flyToBounds(bounds, {
      paddingTopLeft: [30, desktop ? 30 : 120],
      paddingBottomRight: desktop ? [400, 30] : [30, Math.round(altura * 0.62) + 10],
      maxZoom, duration: 0.6,
    });
  }

  // ─── Card de detalhe ──────────────────────────────────────────────────────
  const card = $('card-detalhe');
  function abrirCard({ tipo, cor, titulo, subtitulo, corpo }) {
    $('card-tipo').innerHTML = `${cor ? `<span class="size-2.5 rounded-sm" style="background:${cor}"></span>` : ''}${tipo}`;
    $('card-titulo').textContent = titulo;
    $('card-subtitulo').innerHTML = subtitulo || '';
    $('card-corpo').innerHTML = corpo;
    $('card-corpo').scrollTop = 0;
    card.classList.remove('fechado');
    $('area-mapa').classList.add('card-aberto');
    icones();
    ligarAcoesDoCard();
  }
  function fecharCard() {
    card.classList.add('fechado');
    $('area-mapa').classList.remove('card-aberto');
    if (destaqueBairro) { map.removeLayer(destaqueBairro); destaqueBairro = null; }
    if (selecionado) { selecionado = null; redesenharDistritos(); }
  }
  $('card-fechar')?.addEventListener('click', fecharCard);
  document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && !card.classList.contains('fechado') && document.activeElement !== $('busca')) fecharCard(); });

  const caixa = (rotulo, valor, detalhe) => `<div class="rounded-xl border border-slate-200 p-2.5">
    <p class="text-[11px] text-slate-500">${esc(rotulo)}</p><p class="text-base font-extrabold text-slate-900">${esc(valor)}</p>
    ${detalhe ? `<p class="truncate text-[11px] text-slate-500" title="${esc(detalhe)}">${esc(detalhe)}</p>` : ''}</div>`;

  const ROTULOS_PONTO = { abrigo: ['Abrigos', 'camada-abrigo', 'house'], escola: ['Escolas', 'camada-escola', 'school'],
                          cras: ['CRAS', 'camada-cras', 'hand-heart'], unidade: ['Unidades de saúde', 'camada-unidades', 'hospital'] };
  function blocoRede(contagem) {
    const botoes = Object.entries(ROTULOS_PONTO).map(([tipo, [rotulo, camada, icone]]) => {
      const n = contagem[tipo].length;
      return `<button type="button" data-ligar="${camada}" ${n ? '' : 'disabled'}
        class="flex items-center gap-2 rounded-lg border border-slate-200 px-2.5 py-2 text-left text-xs hover:border-brand-teal hover:bg-brand-tealsoft disabled:cursor-default disabled:opacity-50 disabled:hover:border-slate-200 disabled:hover:bg-transparent">
        <i data-lucide="${icone}" class="h-4 w-4 text-slate-500"></i><span class="flex-1">${rotulo}</span><strong class="text-slate-900">${n}</strong></button>`;
    }).join('');
    const abrigos = contagem.abrigo.slice(0, 6).map((p, i) =>
      `<li><button type="button" data-ponto="abrigo:${i}" class="w-full truncate rounded px-1.5 py-1 text-left text-xs text-brand-navy hover:bg-brand-tealsoft">${esc(p.nome)}</button></li>`).join('');
    return `<div><p class="mb-2 text-xs font-bold uppercase tracking-wider text-slate-500">Rede de apoio aqui</p>
      <div class="grid grid-cols-2 gap-2">${botoes}</div>
      ${abrigos ? `<p class="mb-1 mt-3 text-xs font-semibold text-slate-600">Abrigos cadastrados</p><ul>${abrigos}</ul>${contagem.abrigo.length > 6 ? `<p class="px-1.5 text-[11px] text-slate-400">e mais ${contagem.abrigo.length - 6}…</p>` : ''}` : ''}
    </div>`;
  }

  let contagemAtual = null; // pontos do card aberto (para os botões de abrigo)
  function ligarAcoesDoCard() {
    const corpo = $('card-corpo');
    corpo.querySelectorAll('[data-ligar]').forEach((b) => b.addEventListener('click', () => {
      const caixaCamada = $(b.dataset.ligar);
      if (caixaCamada && !caixaCamada.checked && !caixaCamada.disabled) { caixaCamada.checked = true; caixaCamada.dispatchEvent(new Event('change')); }
      aviso(`${b.querySelector('span').textContent} ligados no mapa`);
    }));
    corpo.querySelectorAll('[data-ponto]').forEach((b) => b.addEventListener('click', () => {
      const [tipo, i] = b.dataset.ponto.split(':');
      const p = contagemAtual && contagemAtual[tipo] && contagemAtual[tipo][Number(i)];
      if (p) irParaPonto(p);
    }));
    corpo.querySelectorAll('[data-bairro]').forEach((b) => b.addEventListener('click', () => {
      const f = bairros.find((x) => x.properties.nome === b.dataset.bairro);
      if (f) mostrarBairro(f);
    }));
    corpo.querySelectorAll('[data-distrito]').forEach((b) => b.addEventListener('click', () => selecionarDistrito(b.dataset.distrito, { zoom: true })));
    corpo.querySelectorAll('[data-zoom]').forEach((b) => b.addEventListener('click', () => {
      const d = distritos.find((x) => x.nome === b.dataset.zoom);
      if (d) enquadrar(d.layer.getBounds(), 15);
    }));
  }

  function selecionarDistrito(nome, { zoom = false, bairroClicado = null } = {}) {
    const d = distritos.find((x) => x.nome === nome);
    if (!d) return;
    selecionado = nome;
    if (destaqueBairro) { map.removeLayer(destaqueBairro); destaqueBairro = null; }
    redesenharDistritos();
    if (zoom) enquadrar(d.layer.getBounds(), 14);

    const s = situacao[nome];
    const n = NIVEIS[nivelDe(nome)];
    const lista = bairrosDoDistrito(d.codigo);
    const populacao = lista.reduce((t, b) => t + (b.properties.populacao || 0), 0);
    contagemAtual = pontosNaGeometria(d.feature.geometry);

    const motivos = s
      ? ((s.motivos || []).length
        ? s.motivos.map((m) => `<li class="rounded-lg bg-slate-50 p-2.5 text-xs leading-relaxed text-slate-700">${esc(m)}</li>`).join('')
        : `<li class="rounded-lg bg-slate-50 p-2.5 text-xs text-slate-600">${s.nivel === 'SEM DADO' ? 'Não chegou leitura de chuva nem previsão para este distrito.' : 'Nenhum limite ultrapassado: chuva e maré dentro do esperado.'}</li>`)
      : '<li class="rounded-lg bg-slate-50 p-2.5 text-xs text-slate-500">Carregando a situação…</li>';

    const corpo = `
      ${bairroClicado ? `<button type="button" data-bairro="${esc(bairroClicado.properties.nome)}" class="flex w-full items-center justify-between rounded-lg bg-brand-tealsoft px-3 py-2 text-xs font-semibold text-brand-navy hover:ring-1 hover:ring-brand-teal">
        <span><i data-lucide="map-pin" class="mr-1 inline h-3.5 w-3.5"></i>Você clicou no bairro <strong>${esc(bairroClicado.properties.nome)}</strong></span><span>ver →</span></button>` : ''}
      <div><p class="mb-2 text-xs font-bold uppercase tracking-wider text-slate-500">Por que esta situação?</p><ul class="space-y-1.5">${motivos}</ul></div>
      <div class="grid grid-cols-2 gap-2">
        ${caixa('Choveu (24h)', s ? formatarMm(s.chuva_24h_mm) : '…', s && s.estacao_24h ? `pluviômetro ${s.estacao_24h}` : '')}
        ${caixa('Vai chover (24h)', s ? formatarMm(s.previsao_24h_mm) : '…', 'previsão')}
        ${caixa('Últimos 3 dias', s ? formatarMm(s.chuva_72h_mm) : '…', s && !vazio(s.chuva_72h_mm) && s.chuva_72h_mm >= 30 ? 'solo encharcado' : '')}
        ${caixa('Alertas abertos', s ? String(s.alertas_abertos ?? 0) : '…', '')}
      </div>
      ${lista.length ? `<div class="flex items-center justify-between rounded-lg bg-slate-50 px-3 py-2 text-xs text-slate-600">
        <span><strong class="text-slate-900">${lista.length}</strong> bairros</span><span><strong class="text-slate-900">${fmtInt(populacao)}</strong> habitantes</span></div>` : ''}
      ${blocoRede(contagemAtual)}
      ${lista.length ? `<div><p class="mb-2 text-xs font-bold uppercase tracking-wider text-slate-500">Bairros do distrito</p>
        <div class="flex flex-wrap gap-1.5">${lista.map((b) => `<button type="button" data-bairro="${esc(b.properties.nome)}" class="rounded-full border border-slate-200 px-2.5 py-1 text-xs text-slate-700 hover:border-brand-teal hover:bg-brand-tealsoft">${esc(b.properties.nome)}</button>`).join('')}</div></div>` : ''}
      <div class="flex gap-2">
        <button type="button" data-zoom="${esc(nome)}" class="flex-1 rounded-lg bg-brand-navy px-3 py-2 text-xs font-semibold text-white hover:bg-brand-navy/90"><i data-lucide="zoom-in" class="mr-1 inline h-3.5 w-3.5"></i>Aproximar</button>
        <a href="/dashboard/#distritos" class="flex-1 rounded-lg bg-slate-100 px-3 py-2 text-center text-xs font-semibold text-brand-navy hover:bg-slate-200">Ver no painel</a>
      </div>
      <p class="fonte-linha border-t border-slate-100 pt-3"><a href="https://www.gov.br/cemaden/" target="_blank" rel="noopener">CEMADEN</a> (chuva medida),
        <a href="https://open-meteo.com" target="_blank" rel="noopener">Open-Meteo</a> (previsão e maré), limites e bairros da
        <a href="http://dados.recife.pe.gov.br" target="_blank" rel="noopener">Prefeitura do Recife</a>, população do IBGE (Censo 2022)</p>`;

    abrirCard({
      tipo: 'Distrito sanitário', cor: d.cor, titulo: nome,
      subtitulo: s ? `<span class="inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-bold ${n.chip}"><i data-lucide="${n.icone}" class="h-3.5 w-3.5"></i>${n.rotulo}</span>` : '',
      corpo,
    });
  }

  function mostrarBairro(f) {
    const p = f.properties;
    const d = distritos.find((x) => x.codigo === p.distrito_codigo);
    selecionado = null;
    redesenharDistritos();
    if (destaqueBairro) map.removeLayer(destaqueBairro);
    destaqueBairro = L.geoJSON(f, { interactive: false, style: { color: '#0f172a', weight: 3.5, fillColor: '#0f172a', fillOpacity: 0.08, dashArray: '6 4' } }).addTo(map);
    enquadrar(destaqueBairro.getBounds(), 16);
    contagemAtual = pontosNaGeometria(f.geometry);
    const densidade = p.area_km2 ? p.populacao / p.area_km2 : null;
    const s = d && situacao[d.nome];
    const n = d ? NIVEIS[nivelDe(d.nome)] : null;

    abrirCard({
      tipo: 'Bairro', cor: d ? d.cor : null, titulo: p.nome,
      subtitulo: d ? `<button type="button" id="card-ir-distrito" class="inline-flex items-center gap-1.5 rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-bold text-slate-700 hover:bg-slate-200">
          <span class="size-2.5 rounded-sm" style="background:${d.cor}"></span>${esc(d.nome)}${s ? ` · ${n.rotulo}` : ''} →</button>` : '',
      corpo: `
        <div class="grid grid-cols-3 gap-2">
          ${caixa('Habitantes', fmtInt(p.populacao), '')}
          ${caixa('Área', vazio(p.area_km2) ? '—' : `${fmt1(p.area_km2)} km²`, '')}
          ${caixa('Hab./km²', fmtInt(densidade), '')}
        </div>
        ${s && (s.motivos || []).length ? `<div class="rounded-lg bg-orange-50 p-2.5 text-xs text-orange-800"><strong>Situação do ${esc(d.nome)}:</strong> ${esc(s.motivos[0])}</div>` : ''}
        ${blocoRede(contagemAtual)}
        <p class="fonte-linha border-t border-slate-100 pt-3">limites: <a href="http://dados.recife.pe.gov.br" target="_blank" rel="noopener">Prefeitura do Recife</a> · população e área: IBGE, Censo 2022</p>`,
    });
    $('card-ir-distrito')?.addEventListener('click', () => selecionarDistrito(d.nome, { zoom: true }));
  }

  // Carrega distritos + situação
  seguro('distritos', async () => {
    const [geo, sit] = await Promise.all([buscarJson('/api/distritos/', 'os distritos'), buscarJson('/api/situacao-distritos/', 'a situação dos distritos')]);
    (sit && sit.distritos || []).forEach((s) => { situacao[s.nome] = s; });
    if (!geo || !geo.features) return;

    camadaDistritos = L.geoJSON(geo, {
      style: estiloDistrito,
      onEachFeature(feature, layer) {
        const codigo = feature.properties.cdistscodi;
        const nome = feature.properties.nome || `DS ${ROMANOS[codigo - 1]}`;
        feature.properties.nome = nome;
        const d = { codigo, nome, cor: corDoDistrito(codigo), feature, layer };
        distritos.push(d);
        layer.bindTooltip(() => tooltipDistrito(d), { sticky: true, direction: 'top', offset: [0, -6] });
        layer.on('mouseover', () => {
          layer.setStyle({ weight: 4, fillOpacity: distritosEmContorno() ? 0.1 : 0.55 });
          if (!distritosEmContorno()) layer.bringToFront();
        });
        layer.on('mouseout', () => camadaDistritos.resetStyle(layer));
        layer.on('click', (e) => {
          const b = bairroEm(e.latlng.lng, e.latlng.lat);
          selecionarDistrito(nome, { bairroClicado: b });
        });
      },
    }).addTo(map);
    distritos.sort((a, b) => a.codigo - b.codigo);

    if (camadaDistritos.getBounds().isValid()) map.fitBounds(camadaDistritos.getBounds(), { padding: [20, 20] });
    redesenharDistritos();
    indexarBusca();

    const alvo = new URLSearchParams(location.search).get('distrito');
    if (alvo && distritos.some((x) => x.nome === alvo)) selecionarDistrito(alvo, { zoom: true });
  });

  seguro('bairros', async () => {
    const dados = await buscarJson('/api/bairros/', 'os bairros');
    if (!dados || !dados.features) return;
    bairros.push(...dados.features);
    indexarBusca();
    // se um distrito já está aberto, reabre para mostrar os bairros
    if (selecionado && !card.classList.contains('fechado')) selecionarDistrito(selecionado);
  });

  // Modo de cor
  function aplicarModo() {
    document.querySelectorAll('.modo-cor').forEach((b) => {
      const ativo = b.dataset.modo === modoCor;
      b.classList.toggle('bg-brand-navy', ativo);
      b.classList.toggle('text-white', ativo);
      b.setAttribute('aria-checked', ativo ? 'true' : 'false');
    });
    redesenharDistritos();
  }
  document.querySelectorAll('.modo-cor').forEach((b) => b.addEventListener('click', () => {
    modoCor = b.dataset.modo;
    memoria.gravar('mapaModoCor', modoCor);
    aplicarModo();
  }));
  aplicarModo();

  // ─── Botões do mapa ───────────────────────────────────────────────────────
  $('btn-base')?.addEventListener('click', () => {
    if (map.hasLayer(baseRuas)) { map.removeLayer(baseRuas); baseSatelite.addTo(map); aviso('Imagem de satélite'); }
    else { map.removeLayer(baseSatelite); baseRuas.addTo(map); aviso('Mapa de ruas'); }
  });
  $('btn-recentrar')?.addEventListener('click', () => {
    if (camadaDistritos && camadaDistritos.getBounds().isValid()) map.flyToBounds(camadaDistritos.getBounds(), { padding: [20, 20], duration: 0.6 });
  });

  const area = $('area-mapa');
  const btnTela = $('btn-tela-cheia');
  if (btnTela && area && area.requestFullscreen) {
    btnTela.addEventListener('click', () => {
      if (document.fullscreenElement) document.exitFullscreen(); else area.requestFullscreen().catch(() => aviso('Tela cheia indisponível neste navegador'));
    });
    document.addEventListener('fullscreenchange', () => setTimeout(() => map.invalidateSize(), 150));
  } else if (btnTela) btnTela.remove();

  let marcadorLocal = null;
  $('btn-localizar')?.addEventListener('click', () => {
    if (!navigator.geolocation) { aviso('Este navegador não informa a localização.'); return; }
    aviso('Procurando sua localização…', 0);
    navigator.geolocation.getCurrentPosition((pos) => {
      const { latitude: lat, longitude: lon, accuracy } = pos.coords;
      if (marcadorLocal) map.removeLayer(marcadorLocal);
      marcadorLocal = L.layerGroup([
        L.circle([lat, lon], { radius: Math.min(accuracy, 500), color: '#257de0', weight: 1, fillOpacity: 0.1 }),
        L.circleMarker([lat, lon], { radius: 8, color: '#fff', weight: 3, fillColor: '#257de0', fillOpacity: 1 }),
      ]).addTo(map);
      const b = bairroEm(lon, lat);
      if (b) { mostrarBairro(b); aviso(`Você está em ${b.properties.nome} (${b.properties.distrito})`); }
      else { map.flyTo([lat, lon], 15); aviso('Você está fora dos limites do Recife.'); }
    }, (erro) => {
      aviso(erro.code === 1 ? 'Permissão de localização negada.' : 'Não foi possível obter sua localização.');
    }, { enableHighAccuracy: true, timeout: 10000 });
  });

  // ─── Busca ────────────────────────────────────────────────────────────────
  const TIPOS_BUSCA = {
    distrito: { rotulo: 'Distrito', icone: 'map', ordem: 0 },
    bairro:   { rotulo: 'Bairro', icone: 'map-pin', ordem: 1 },
    abrigo:   { rotulo: 'Abrigo', icone: 'house', ordem: 2 },
    unidade:  { rotulo: 'Unidade de saúde', icone: 'hospital', ordem: 3 },
    escola:   { rotulo: 'Escola', icone: 'school', ordem: 4 },
    cras:     { rotulo: 'CRAS', icone: 'hand-heart', ordem: 5 },
  };
  let indice = [];
  function indexarBusca() {
    indice = [];
    distritos.forEach((d) => indice.push({ tipo: 'distrito', nome: d.nome, sub: `Distrito sanitário ${d.codigo}`,
      chaves: [normalizar(d.nome), normalizar(`distrito ${d.codigo}`), normalizar(`distrito sanitario ${ROMANOS[d.codigo - 1]}`)], cor: d.cor,
      ir: () => selecionarDistrito(d.nome, { zoom: true }) }));
    bairros.forEach((b) => indice.push({ tipo: 'bairro', nome: b.properties.nome, sub: b.properties.distrito,
      chaves: [normalizar(b.properties.nome)], cor: corDoDistrito(b.properties.distrito_codigo), ir: () => mostrarBairro(b) }));
    pontos.forEach((p) => indice.push({ tipo: p.tipo, nome: p.nome, sub: [p.bairro, p.distrito].filter(Boolean).join(' · '),
      chaves: [normalizar(p.nome), normalizar(p.bairro)], ir: () => irParaPonto(p) }));
  }

  function irParaPonto(p) {
    const caixaCamada = $(ROTULOS_PONTO[p.tipo][1]);
    if (caixaCamada && !caixaCamada.checked) { caixaCamada.checked = true; caixaCamada.dispatchEvent(new Event('change')); }
    map.flyTo([p.lat, p.lon], 17, { duration: 0.7 });
    map.once('moveend', () => p.marcador && p.marcador.openPopup());
  }

  function pontuar(item, q) {
    let melhor = -1;
    item.chaves.forEach((k, i) => {
      if (!k) return;
      let s = -1;
      if (k === q) s = 100;
      else if (k.startsWith(q)) s = 80;
      else if (k.split(/[\s\-/]+/).some((w) => w.startsWith(q))) s = 60;
      else if (k.includes(q)) s = 40;
      if (s >= 0 && i > 0) s -= 15; // bateu no bairro, não no nome
      melhor = Math.max(melhor, s);
    });
    return melhor;
  }

  function realcar(texto, q) {
    const n = normalizar(texto);
    const i = n.indexOf(q);
    if (i < 0 || n.length !== texto.length) return esc(texto);
    return esc(texto.slice(0, i)) + '<mark>' + esc(texto.slice(i, i + q.length)) + '</mark>' + esc(texto.slice(i + q.length));
  }

  const campo = $('busca'), caixaResultados = $('busca-resultados'), btnLimpar = $('busca-limpar');
  let resultados = [], foco = -1;

  function mostrarResultados() {
    const q = normalizar(campo.value);
    btnLimpar.classList.toggle('hidden', !campo.value);
    if (!q) {
      resultados = indice.filter((i) => i.tipo === 'distrito');
    } else {
      resultados = indice.map((i) => ({ i, s: pontuar(i, q) })).filter((x) => x.s >= 0)
        .sort((a, b) => b.s - a.s || TIPOS_BUSCA[a.i.tipo].ordem - TIPOS_BUSCA[b.i.tipo].ordem || a.i.nome.localeCompare(b.i.nome, 'pt-BR'))
        .slice(0, 12).map((x) => x.i);
    }
    foco = resultados.length ? 0 : -1;
    if (!resultados.length) {
      caixaResultados.innerHTML = `<p class="px-4 py-3 text-sm text-slate-500">Nada encontrado para “${esc(campo.value)}”.<br><span class="text-xs">Tente o nome do bairro, da escola ou do abrigo.</span></p>`;
    } else {
      caixaResultados.innerHTML = (q ? '' : '<p class="px-3 pb-1 pt-2 text-[11px] font-bold uppercase tracking-wider text-slate-400">Distritos</p>')
        + resultados.map((r, k) => {
          const t = TIPOS_BUSCA[r.tipo];
          return `<button type="button" role="option" data-k="${k}" class="resultado ${k === foco ? 'foco' : ''}">
            <span class="grid size-8 shrink-0 place-items-center rounded-lg bg-slate-100 text-slate-500" ${r.cor ? `style="background:${r.cor}22;color:${r.cor}"` : ''}><i data-lucide="${t.icone}" class="h-4 w-4"></i></span>
            <span class="min-w-0 flex-1"><span class="block truncate font-semibold text-slate-900">${realcar(r.nome, q)}</span>
            <span class="block truncate text-xs text-slate-500">${t.rotulo}${r.sub ? ` · ${esc(r.sub)}` : ''}</span></span></button>`;
        }).join('');
      if (q && !bairros.length) caixaResultados.innerHTML += '<p class="px-4 py-2 text-[11px] text-slate-400">Ainda carregando os bairros…</p>';
    }
    caixaResultados.classList.remove('hidden');
    campo.setAttribute('aria-expanded', 'true');
    caixaResultados.querySelectorAll('[data-k]').forEach((b) => {
      b.addEventListener('mousedown', (e) => e.preventDefault()); // não perde o foco antes do clique
      b.addEventListener('click', () => escolher(Number(b.dataset.k)));
    });
    icones();
  }
  function esconderResultados() { caixaResultados.classList.add('hidden'); campo.setAttribute('aria-expanded', 'false'); }
  function escolher(k) {
    const r = resultados[k];
    if (!r) return;
    campo.value = r.nome;
    btnLimpar.classList.remove('hidden');
    esconderResultados();
    campo.blur();
    seguro('ir para resultado', r.ir);
  }
  function moverFoco(delta) {
    if (!resultados.length) return;
    foco = (foco + delta + resultados.length) % resultados.length;
    caixaResultados.querySelectorAll('[data-k]').forEach((b) => b.classList.toggle('foco', Number(b.dataset.k) === foco));
    caixaResultados.querySelector(`[data-k="${foco}"]`)?.scrollIntoView({ block: 'nearest' });
  }
  if (campo) {
    campo.addEventListener('input', mostrarResultados);
    campo.addEventListener('focus', mostrarResultados);
    campo.addEventListener('blur', () => setTimeout(esconderResultados, 120));
    campo.addEventListener('keydown', (e) => {
      if (e.key === 'ArrowDown') { e.preventDefault(); moverFoco(1); }
      else if (e.key === 'ArrowUp') { e.preventDefault(); moverFoco(-1); }
      else if (e.key === 'Enter') { e.preventDefault(); escolher(foco); }
      else if (e.key === 'Escape') { esconderResultados(); campo.blur(); }
    });
    btnLimpar.addEventListener('click', () => { campo.value = ''; btnLimpar.classList.add('hidden'); campo.focus(); });
    // atalho: "/" foca a busca
    document.addEventListener('keydown', (e) => {
      if (e.key === '/' && !/input|select|textarea/i.test(document.activeElement.tagName)) { e.preventDefault(); campo.focus(); }
    });
  }

  // ─── Painel de camadas: linha destacada, resumo e "Limpar" ────────────────
  const NOMES_CAMADAS = { 'camada-chuva': 'Chuva', 'camada-risco': 'Áreas de risco', 'camada-com': 'Comunidades',
    'camada-vul': 'Vulnerabilidade', 'camada-perfil': 'Perfis', 'camada-arbo': 'Dengue' };
  function sincronizarLinhas() {
    document.querySelectorAll('.linha-camada').forEach((l) => {
      const c = l.querySelector('input');
      if (!c) return;
      l.classList.toggle('ativa', c.checked);
      l.classList.toggle('desabilitada', c.disabled);
    });
    const ativas = TEMATICAS.filter(ligada).map((id) => NOMES_CAMADAS[id]);
    $('resumo-camadas').textContent = ativas.length ? `Ligado: ${ativas.join(' + ')}` : 'Só os distritos';
    $('limpar-camadas').classList.toggle('hidden', !ativas.length);
  }
  document.querySelectorAll('.linha-camada input').forEach((c) => c.addEventListener('change', sincronizarLinhas));
  $('limpar-camadas')?.addEventListener('click', () => TEMATICAS.forEach(desligar));

  function desligar(id) {
    const c = $(id);
    if (c && c.checked) { c.checked = false; c.dispatchEvent(new Event('change')); }
  }
  // as camadas por bairro pintam os mesmos polígonos: ligar uma desliga as outras
  const EXCLUSIVAS = ['camada-risco', 'camada-arbo', 'camada-com', 'camada-vul', 'camada-perfil'];
  const desligarOutras = (id) => EXCLUSIVAS.filter((x) => x !== id).forEach(desligar);
  const pontosPorCima = () => {
    if (map.hasLayer(camadaUnidades)) camadaUnidades.eachLayer((g) => g.eachLayer ? g.eachLayer((l) => l.bringToFront && l.bringToFront()) : g.bringToFront && g.bringToFront());
  };
  function aoMudarTematica() { sincronizarLinhas(); redesenharDistritos(); }

  // ─── Unidades de saúde (CNES) ─────────────────────────────────────────────
  const CORES_TIPO = { 2: '#2563eb', 5: '#dc2626', 7: '#dc2626', 4: '#7c3aed', 20: '#ea580c', 21: '#ea580c', 73: '#ea580c', 42: '#0d9488', 40: '#0d9488', 50: '#ca8a04' };
  const camadaUnidades = L.layerGroup();

  function popupPonto({ tag, cor, titulo, meta, linhas, aviso: avisoTxt, fonte, lat, lon, distrito }) {
    return `<div class="pop">
      <div class="pop-topo"><span class="pop-tag">${cor ? `<i class="pop-chip" style="background:${cor}"></i>` : ''}${esc(tag)}</span>
      <div class="pop-titulo">${esc(titulo)}</div></div>
      ${meta ? `<p class="pop-meta">${esc(meta)}</p>` : ''}
      ${linhas ? `<ul class="pop-linhas">${linhas}</ul>` : ''}
      ${avisoTxt ? `<p class="pop-aviso">${esc(avisoTxt)}</p>` : ''}
      <div class="pop-acoes">${comoChegar(lat, lon)}${distrito ? `<a href="#" class="sec" data-abrir-distrito="${esc(distrito)}">Ver ${esc(distrito)}</a>` : ''}</div>
      ${fonte ? `<p class="pop-fonte">${esc(fonte)}</p>` : ''}</div>`;
  }
  // link "Ver DS X" dentro dos popups
  map.on('popupopen', (e) => {
    const el = e.popup.getElement();
    el && el.querySelectorAll('[data-abrir-distrito]').forEach((a) => a.addEventListener('click', (ev) => {
      ev.preventDefault(); map.closePopup(); selecionarDistrito(a.dataset.abrirDistrito, { zoom: true });
    }));
  });
  const distritoDoPonto = (lon, lat) => { const d = distritoEm(lon, lat); return d ? d.nome : null; };

  seguro('unidades', async () => {
    const dados = await buscarJson('/api/unidades/', 'as unidades de saúde');
    const total = dados && dados.features ? dados.features.length : 0;
    if (total) {
      L.geoJSON(dados, {
        pointToLayer: (f, latlng) => L.circleMarker(latlng, { radius: 6, fillColor: CORES_TIPO[f.properties.codigo_tipo] || '#64748b', color: '#fff', weight: 1.5, fillOpacity: 0.95 }),
        onEachFeature: (f, layer) => {
          const p = f.properties;
          const [lon, lat] = f.geometry.coordinates;
          const ponto = { tipo: 'unidade', nome: p.nome || 'Unidade de saúde', bairro: p.bairro && p.bairro !== 'SN' ? p.bairro : '', lat, lon, marcador: layer };
          pontos.push(ponto);
          layer.bindTooltip(esc(ponto.nome));
          layer.bindPopup(() => {
            ponto.distrito = ponto.distrito || distritoDoPonto(lon, lat);
            return popupPonto({ tag: p.tipo || 'Unidade de saúde', cor: CORES_TIPO[p.codigo_tipo] || '#64748b', titulo: ponto.nome,
              linhas: (ponto.bairro ? linhaPop('Bairro', ponto.bairro) : '') + (p.turno ? linhaPop('Atendimento', p.turno) : ''),
              fonte: 'CNES, Ministério da Saúde', lat, lon, distrito: ponto.distrito });
          });
        },
      }).addTo(camadaUnidades);
      if (ligada('camada-unidades')) camadaUnidades.addTo(map);
      indexarBusca();
    }
    $('contador-unidades').textContent = total ? total : 'indisponível';
    if (!total) { $('camada-unidades').checked = false; $('camada-unidades').disabled = true; }
    sincronizarLinhas();
  });
  $('camada-unidades')?.addEventListener('change', (e) => { if (e.target.checked) camadaUnidades.addTo(map); else map.removeLayer(camadaUnidades); });

  // ─── Rede de apoio: abrigos, escolas e CRAS ───────────────────────────────
  const REDE = {
    abrigo: { rotulo: 'Abrigo', cor: '#15803d', html: '<div style="width:20px;height:20px;border-radius:4px;background:#15803d;border:2px solid #fff;box-shadow:0 1px 4px rgba(0,0,0,.4);color:#fff;font:700 11px/16px sans-serif;text-align:center">A</div>', tamanho: 20 },
    escola: { rotulo: 'Escola municipal', cor: '#1e40af', html: '<div style="width:12px;height:12px;border-radius:50%;background:#1e40af;border:2px solid #fff;box-shadow:0 1px 3px rgba(0,0,0,.4)"></div>', tamanho: 12 },
    cras:   { rotulo: 'CRAS', cor: '#ea580c', html: '<div style="width:11px;height:11px;transform:rotate(45deg);background:#ea580c;border:2px solid #fff;box-shadow:0 1px 3px rgba(0,0,0,.4)"></div>', tamanho: 12 },
  };
  const camadasRede = { abrigo: L.layerGroup(), escola: L.layerGroup(), cras: L.layerGroup() };

  seguro('rede de apoio', async () => {
    const dados = await buscarJson('/api/rede-apoio/', 'a rede de apoio');
    const contagem = { abrigo: 0, escola: 0, cras: 0 };
    (dados && dados.features || []).forEach((f) => seguro('ponto da rede', () => {
      const p = f.properties, cfg = REDE[p.tipo];
      if (!cfg || !f.geometry) return;
      const [lon, lat] = f.geometry.coordinates;
      const ponto = { tipo: p.tipo, nome: p.nome || cfg.rotulo, bairro: p.bairro || '', lat, lon };
      const linhas = Object.entries(p.detalhe || {}).filter(([k, v]) => !['CODESCOLA', 'CEP'].includes(k) && v !== null && v !== '')
        .map(([k, v]) => linhaPop(k.replace(/_/g, ' ').toLowerCase(), v)).join('');
      ponto.marcador = L.marker([lat, lon], {
        icon: L.divIcon({ className: '', html: cfg.html, iconSize: [cfg.tamanho, cfg.tamanho], iconAnchor: [cfg.tamanho / 2, cfg.tamanho / 2] }),
        title: ponto.nome, alt: ponto.nome, zIndexOffset: p.tipo === 'abrigo' ? 1000 : 0,
      }).bindPopup(() => {
        ponto.distrito = ponto.distrito || distritoDoPonto(lon, lat);
        return popupPonto({ tag: cfg.rotulo, cor: cfg.cor, titulo: ponto.nome, meta: [p.endereco, p.bairro].filter(Boolean).join(' · '),
          linhas, aviso: p.tipo === 'abrigo' ? 'O cadastro não informa se o abrigo está aberto nem a capacidade.' : '',
          fonte: `${p.fonte || 'Prefeitura do Recife'} — Portal de Dados Abertos do Recife`, lat, lon, distrito: ponto.distrito });
      }).addTo(camadasRede[p.tipo]);
      pontos.push(ponto);
      contagem[p.tipo]++;
    }));
    Object.entries(contagem).forEach(([tipo, n]) => {
      $(`contador-${tipo}`).textContent = n ? n : 'indisponível';
      const c = $(`camada-${tipo}`);
      if (!n) { c.checked = false; c.disabled = true; }
      if (c.checked) camadasRede[tipo].addTo(map);
    });
    indexarBusca();
    sincronizarLinhas();
  });
  Object.keys(camadasRede).forEach((tipo) => $(`camada-${tipo}`)?.addEventListener('change', (e) => {
    if (e.target.checked) camadasRede[tipo].addTo(map); else map.removeLayer(camadasRede[tipo]);
  }));

  // ─── Chuva medida (CEMADEN) ───────────────────────────────────────────────
  function corChuva(mm) {
    if (mm < 1) return '#dbeafe';
    if (mm < 10) return '#93c5fd';
    if (mm < 30) return '#3b82f6';
    if (mm < 50) return '#1d4ed8';
    return '#1e3a8a';
  }
  const camadaChuva = L.layerGroup();
  const zonaDoDistrito = {};
  let chuvaCarregada = false;
  const legendaChuva = L.control({ position: 'bottomright' });
  legendaChuva.onAdd = () => {
    const div = L.DomUtil.create('div');
    div.style.cssText = 'background:#fff;padding:10px 12px;border-radius:10px;font-size:11px;line-height:1.7;box-shadow:0 2px 10px rgba(13,59,102,.2)';
    const faixas = [[0, 'menos de 1'], [1, '1 a 10'], [10, '10 a 30'], [30, '30 a 50'], [50, '50 ou mais']];
    div.innerHTML = '<strong>Chuva em 24h (mm)</strong><br>' + faixas.map(([v, r]) =>
      `<i style="display:inline-block;width:12px;height:12px;margin-right:6px;vertical-align:middle;border-radius:2px;background:${corChuva(v + 0.1)}"></i>${r}`).join('<br>')
      + '<br><span style="color:#64748b"><b>Fonte:</b> pluviômetros do CEMADEN</span>';
    return div;
  };

  async function carregarChuva() {
    if (chuvaCarregada) return;
    chuvaCarregada = true;
    aviso('Carregando a chuva…', 0);
    const [zonas, estacoes] = await Promise.all([buscarJson('/api/chuva-distritos/', 'a chuva por distrito'), buscarJson('/api/estacoes-chuva/', 'os pluviômetros')]);
    if (zonas) L.geoJSON(zonas, {
      interactive: false,
      style: (f) => ({ fillColor: vazio(f.properties.chuva_24h_mm) ? '#e2e8f0' : corChuva(f.properties.chuva_24h_mm), fillOpacity: 0.5, color: '#1e3a8a', weight: 1 }),
      onEachFeature: (f, layer) => {
        const p = f.properties;
        (p.distritos || []).forEach((d) => { zonaDoDistrito[d.nome] = p; });
        const ponto = p.ponto_rotulo ? [p.ponto_rotulo[1], p.ponto_rotulo[0]] : layer.getBounds().getCenter();
        L.marker(ponto, { interactive: false, keyboard: false, icon: L.divIcon({ className: '', iconSize: null,
          html: `<div style="transform:translate(-50%,-50%);background:#1e3a8a;color:#fff;padding:3px 9px;border-radius:8px;text-align:center;white-space:nowrap;box-shadow:0 1px 4px rgba(0,0,0,.3)">
            <div style="font-size:13px;font-weight:800">${esc(formatarMm(p.chuva_24h_mm))}</div><div style="font-size:10px;opacity:.85">${esc(p.nome)}</div></div>` }) }).addTo(camadaChuva);
      },
    }).addTo(camadaChuva);
    if (estacoes) L.geoJSON(estacoes, {
      pointToLayer: (f, latlng) => L.circleMarker(latlng, { radius: 6, weight: 2, color: '#fff', fillOpacity: 1,
        fillColor: vazio(f.properties.chuva_24h_mm) ? '#94a3b8' : corChuva(f.properties.chuva_24h_mm) }),
      onEachFeature: (f, layer) => {
        const p = f.properties;
        layer.bindTooltip(`<strong>${esc(p.nome)}</strong> (${esc(p.distrito)})<br>${esc(formatarMm(p.chuva_24h_mm))} em 24h<br><span style="color:#64748b">Fonte: pluviômetro CEMADEN</span>`);
      },
    }).addTo(camadaChuva);
    $('aviso-mapa').classList.add('hidden');
    if (ligada('camada-chuva')) camadaChuva.eachLayer((l) => l.bringToBack && l.bringToBack());
  }
  $('camada-chuva')?.addEventListener('change', async (e) => {
    if (e.target.checked) {
      camadaChuva.addTo(map);
      legendaChuva.addTo(map);
      await carregarChuva();
      camadaChuva.eachLayer((l) => l.bringToBack && l.bringToBack());
    } else { map.removeLayer(camadaChuva); legendaChuva.remove(); }
    aoMudarTematica();
  });

  // ─── Áreas de risco (Plano de Contingência 2024) ──────────────────────────
  const CORES_RISCO_AREA = { alagamento: '#0891b2', deslizamento: '#b45309', ambos: '#be123c' };
  const corRisco = (tipos) => (tipos.length > 1 ? CORES_RISCO_AREA.ambos : CORES_RISCO_AREA[tipos[0]] || '#64748b');
  const listaHtml = (titulo, itens) => (!itens || !itens.length ? '' :
    `<p class="pop-secao">${esc(titulo)} <span class="pop-badge">${itens.length}</span></p><ul class="pop-lista">${itens.map((i) => `<li>${esc(i)}</li>`).join('')}</ul>`);
  const camadaRisco = L.layerGroup();
  let riscoCarregado = false;
  async function carregarRisco() {
    if (riscoCarregado) return;
    riscoCarregado = true;
    const dados = await buscarJson('/api/areas-risco/', 'as áreas de risco');
    if (!dados) { riscoCarregado = false; return; }
    L.geoJSON(dados, {
      style: (f) => ({ fillColor: corRisco(f.properties.tipos), color: corRisco(f.properties.tipos), weight: 1.5, fillOpacity: 0.38 }),
      onEachFeature: (f, layer) => {
        const p = f.properties;
        layer.bindTooltip(`<strong>${esc(p.bairro)}</strong><br>${p.total_areas} ${p.total_areas === 1 ? 'área' : 'áreas'} de risco alto ou muito alto`, { sticky: true });
        layer.bindPopup(`<div class="pop"><div class="pop-topo"><span class="pop-tag"><i class="pop-chip" style="background:${corRisco(p.tipos)}"></i>Área de risco</span>
          <div class="pop-titulo">${esc(p.bairro)}</div></div>
          <p class="pop-meta">Tem áreas de risco alto ou muito alto (R3/R4). O risco está nas localidades listadas, não no bairro inteiro.</p>
          ${listaHtml('Deslizamento', p.deslizamento)}${listaHtml('Alagamento', p.alagamento)}
          <p class="pop-fonte">${esc(p.fonte || 'Plano de Contingência 2024, Defesa Civil do Recife')}</p></div>`);
      },
    }).addTo(camadaRisco);
  }
  $('camada-risco')?.addEventListener('change', async (e) => {
    if (e.target.checked) {
      desligarOutras('camada-risco');
      camadaRisco.addTo(map);
      await carregarRisco();
      camadaRisco.eachLayer((l) => l.bringToFront && l.bringToFront());
      pontosPorCima();
    } else map.removeLayer(camadaRisco);
    $('legenda-risco').classList.toggle('hidden', !e.target.checked);
    aoMudarTematica();
  });

  // ─── Quebras por quantis (usadas por dengue e comunidades) ────────────────
  function calcularQuebras(valores) {
    const v = valores.filter((x) => !vazio(x)).sort((a, b) => a - b);
    if (!v.length || v[0] === v[v.length - 1]) return [];
    return [...new Set([0.2, 0.4, 0.6, 0.8].map((p) => v[Math.floor(p * (v.length - 1))]))];
  }
  const legendaFaixas = (cores, limites) => limites.slice(0, -1).map((ini, i) =>
    `<div class="flex items-center gap-2"><i class="inline-block size-3 rounded-sm" style="background:${cores[i]}"></i> ${fmt1(ini)} a ${fmt1(limites[i + 1])}</div>`).join('');

  // ─── Dengue e similares por bairro (SINAN) ────────────────────────────────
  const CORES_ARBO = ['#ffffb2', '#fecc5c', '#fd8d3c', '#f03b20', '#bd0026'];
  const camadaArbo = L.layerGroup();
  let quebrasArbo = [];
  function corArbo(v) {
    if (vazio(v)) return '#e2e8f0';
    let i = 0;
    while (i < quebrasArbo.length && v > quebrasArbo[i]) i++;
    return CORES_ARBO[Math.min(i, CORES_ARBO.length - 1)];
  }
  async function carregarArbo() {
    const params = new URLSearchParams({ doenca: $('arbo-doenca').value });
    if ($('arbo-ano').value) params.set('ano', $('arbo-ano').value);
    const dados = await buscarJson(`/api/arboviroses-bairros/?${params}`, 'os casos de dengue por bairro');
    if (!dados) return;
    const seletor = $('arbo-ano');
    if (!seletor.options.length && dados.anos) {
      dados.anos.slice().reverse().forEach((a) => seletor.add(new Option(a, a)));
      seletor.value = dados.ano;
    }
    const valores = dados.features.map((f) => f.properties.incidencia_10k);
    quebrasArbo = calcularQuebras(valores);
    const maximo = Math.max(0, ...valores.filter((x) => !vazio(x)));
    $('legenda-arbo').innerHTML = maximo ? legendaFaixas(CORES_ARBO, [0, ...quebrasArbo, maximo]) : '<p>Nenhum caso provável no período.</p>';
    const nomes = { dengue: 'Dengue', chikungunya: 'Chikungunya', zika: 'Zika' };
    camadaArbo.clearLayers();
    L.geoJSON(dados, {
      style: (f) => ({ fillColor: corArbo(f.properties.incidencia_10k), color: '#7c2d12', weight: 0.8, fillOpacity: 0.72 }),
      onEachFeature: (f, layer) => {
        const p = f.properties;
        const linhas = Object.entries(p.por_doenca || {}).map(([d, n]) => linhaPop(nomes[d] || d, Number(n).toLocaleString('pt-BR'))).join('');
        layer.bindTooltip(`<strong>${esc(p.bairro)}</strong><br>${vazio(p.incidencia_10k) ? 'sem dado' : `${fmt1(p.incidencia_10k)} por 10 mil hab.`}`, { sticky: true });
        layer.bindPopup(`<div class="pop"><div class="pop-topo"><span class="pop-tag"><i class="pop-chip" style="background:${corArbo(p.incidencia_10k)}"></i>Dengue e similares · ${esc(dados.ano)}</span>
          <div class="pop-titulo">${esc(p.bairro)}</div></div>
          <div class="pop-destaque"><span class="pop-num">${vazio(p.incidencia_10k) ? '--' : fmt1(p.incidencia_10k)}</span><span class="pop-un">casos por 10 mil hab.</span></div>
          <p class="pop-meta">${fmtInt(p.provaveis)} casos prováveis · ${fmtInt(p.populacao)} habitantes</p>
          <ul class="pop-linhas">${linhas}</ul>
          <p class="pop-fonte">${esc(dados.fonte)}. Casos prováveis = notificados exceto descartados, por bairro de residência.</p></div>`);
      },
    }).addTo(camadaArbo);
    if (map.hasLayer(camadaArbo)) { camadaArbo.eachLayer((l) => l.bringToFront && l.bringToFront()); pontosPorCima(); }
  }
  $('camada-arbo')?.addEventListener('change', (e) => {
    if (e.target.checked) { desligarOutras('camada-arbo'); camadaArbo.addTo(map); carregarArbo(); } else map.removeLayer(camadaArbo);
    $('controles-arbo').classList.toggle('hidden', !e.target.checked);
    aoMudarTematica();
  });
  $('arbo-ano')?.addEventListener('change', carregarArbo);
  $('arbo-doenca')?.addEventListener('change', carregarArbo);

  // Card InfoDengue (cidade, semana atual)
  seguro('infodengue', async () => {
    const dados = await buscarJson('/api/arboviroses-resumo/', 'o resumo do InfoDengue');
    const resumo = dados && dados.resumo;
    if (!resumo) return;
    const CORES_NIVEL = { 1: ['#dcfce7', '#166534'], 2: ['#fef9c3', '#854d0e'], 3: ['#ffedd5', '#9a3412'], 4: ['#fee2e2', '#991b1b'] };
    const dm = (s) => `${String(s).slice(8, 10)}/${String(s).slice(5, 7)}`;
    $('info-estimados').textContent = fmtInt(resumo.estimados);
    $('info-faixa').textContent = `entre ${resumo.estimados_min} e ${resumo.estimados_max} · ${resumo.notificados} já notificados`;
    const nivel = $('info-nivel');
    const [fundo, texto] = CORES_NIVEL[resumo.nivel] || ['#f1f5f9', '#334155'];
    nivel.textContent = resumo.nivel_nome;
    nivel.style.background = fundo; nivel.style.color = texto;
    nivel.title = resumo.nivel_texto || '';
    $('info-semana').textContent = `Semana ${resumo.semana} · ${dm(resumo.inicio)} a ${dm(resumo.fim)}`;
    $('card-infodengue').classList.remove('hidden');
  });

  // ─── Comunidades de interesse social (2014) ───────────────────────────────
  const CORES_COM = ['#fff7bc', '#fee391', '#fec44f', '#ec7014', '#993404'];
  const NOMES_IND = { IND_ALAGAM: 'alagamento', DENS_ESCOR: 'deslizamento', DRENAGEM: 'drenagem (deficiência)',
    PAVIMENTAC: 'pavimentação (deficiência)', ESGOTAMENT: 'esgotamento', COLETA_LIX: 'coleta de lixo', Indice_COM: 'índice composto' };
  const camadaCom = L.layerGroup();
  let quebrasCom = [];
  function corCom(v) {
    if (vazio(v)) return '#e2e8f0';
    if (v <= 0) return '#f8fafc';
    let i = 0;
    while (i < quebrasCom.length && v > quebrasCom[i]) i++;
    return CORES_COM[Math.min(i, CORES_COM.length - 1)];
  }
  async function carregarCom() {
    const dados = await buscarJson(`/api/comunidades/?indicador=${encodeURIComponent($('com-indicador').value)}`, 'as comunidades');
    if (!dados) return;
    const positivos = dados.features.map((f) => f.properties.valor).filter((v) => v > 0);
    quebrasCom = calcularQuebras(positivos);
    $('legenda-com').innerHTML = '<div class="flex items-center gap-2"><i class="inline-block size-3 rounded-sm border border-slate-300" style="background:#f8fafc"></i> 0 (sem indicação)</div>'
      + legendaFaixas(CORES_COM, [0, ...quebrasCom, Math.max(0, ...positivos)]);
    camadaCom.clearLayers();
    L.geoJSON(dados, {
      style: (f) => ({ fillColor: corCom(f.properties.valor), color: '#78350f', weight: 0.6, fillOpacity: 0.75 }),
      onEachFeature: (f, layer) => {
        const p = f.properties;
        const linhas = Object.entries(NOMES_IND).filter(([k]) => !vazio(p.indicadores && p.indicadores[k])).map(([k, n]) => linhaPop(n, fmt1(p.indicadores[k]))).join('');
        layer.bindTooltip(`<strong>${esc(p.nome)}</strong><br>${vazio(p.valor) ? 'sem dado' : `${fmt1(p.valor)} de 10`}`, { sticky: true });
        layer.bindPopup(`<div class="pop"><div class="pop-topo"><span class="pop-tag"><i class="pop-chip" style="background:${corCom(p.valor)}"></i>Comunidade</span>
          <div class="pop-titulo">${esc(p.nome)}</div></div>
          <p class="pop-meta">${esc(p.bairro)}${p.populacao_2014 ? ` · ${fmtInt(p.populacao_2014)} hab. (2014)` : ''}</p>
          ${p.precariedade ? `<p class="pop-meta">${esc(p.precariedade)}</p>` : ''}
          <ul class="pop-linhas">${linhas}</ul>
          <p class="pop-fonte">Prefeitura do Recife, levantamento de 2014 (Portal de Dados Abertos). Notas de 0 a 10, maior = pior.</p></div>`);
      },
    }).addTo(camadaCom);
    pontosPorCima();
  }
  $('camada-com')?.addEventListener('change', (e) => {
    if (e.target.checked) { desligarOutras('camada-com'); camadaCom.addTo(map); carregarCom(); } else map.removeLayer(camadaCom);
    $('controles-com').classList.toggle('hidden', !e.target.checked);
    aoMudarTematica();
  });
  $('com-indicador')?.addEventListener('change', carregarCom);

  // ─── Vulnerabilidade por bairro ───────────────────────────────────────────
  const camadaVul = L.layerGroup();
  const CORES_VUL = ['#f1eef6', '#d7b5d8', '#df65b0', '#dd1c77', '#980043'];
  const NOMES_VUL = { indice: 'Geral', indice_estrutural: 'Estrutural', indice_historico: 'Histórico' };
  const corVul = (v) => (vazio(v) ? '#e2e8f0' : CORES_VUL[Math.min(Math.floor(v * CORES_VUL.length), CORES_VUL.length - 1)]);
  async function carregarVul() {
    const campoVul = $('vul-indice').value;
    const dados = await buscarJson('/api/vulnerabilidade/', 'a vulnerabilidade');
    if (!dados) return;
    $('legenda-vul').innerHTML = CORES_VUL.map((c, i) => `<div class="flex items-center gap-2"><i class="inline-block size-3 rounded-sm" style="background:${c}"></i> ${fmt1(i / CORES_VUL.length)} a ${fmt1((i + 1) / CORES_VUL.length)}</div>`).join('')
      + '<p class="leading-tight text-slate-400">0 = menos vulnerável, 1 = mais, comparando os 94 bairros.</p>';
    camadaVul.clearLayers();
    L.geoJSON(dados, {
      style: (f) => ({ fillColor: corVul(f.properties[campoVul]), color: '#701a75', weight: 0.6, fillOpacity: 0.75 }),
      onEachFeature: (f, layer) => {
        const p = f.properties, v = p[campoVul];
        layer.bindTooltip(`<strong>${esc(p.nome)}</strong><br>${NOMES_VUL[campoVul]}: ${vazio(v) ? 'sem dado' : fmt1(v)}${p.posicao ? ` · ${p.posicao}º de 94` : ''}`, { sticky: true });
        layer.bindPopup(`<div class="pop"><div class="pop-topo"><span class="pop-tag"><i class="pop-chip" style="background:${corVul(v)}"></i>Vulnerabilidade</span>
          <div class="pop-titulo">${esc(p.nome)}</div></div>
          <div class="pop-destaque"><span class="pop-num">${vazio(v) ? '--' : fmt1(v)}</span><span class="pop-un">de 0 a 1 (${NOMES_VUL[campoVul].toLowerCase()})</span></div>
          <p class="pop-meta">${p.posicao ? `${p.posicao}º mais vulnerável de 94 · classe ${esc(p.classe)}` : 'sem índice'}</p>
          <ul class="pop-linhas">
            ${linhaPop('População em comunidades', vazio(p.pct_pop_comunidades) ? 'sem dado' : `${Math.round(p.pct_pop_comunidades * 100)}%`)}
            ${linhaPop('Risco médio das comunidades', vazio(p.risco_comunidades) ? 'sem dado' : `${fmt1(p.risco_comunidades)} de 10`)}
            ${linhaPop('Áreas de risco (Plano 2024)', p.areas_risco ?? '—')}
            ${linhaPop('Atendimentos por 10 mil hab. em dia de chuva forte', vazio(p.atendimentos_10k_por_dia_forte) ? 'sem dado' : fmt1(p.atendimentos_10k_por_dia_forte))}
          </ul>
          <p class="pop-fonte">${esc(dados.fonte || 'Comunidades (2014), Plano de Contingência 2024, Defesa Civil 2015-2024, IBGE 2022')}</p></div>`);
      },
    }).addTo(camadaVul);
    pontosPorCima();
  }
  $('camada-vul')?.addEventListener('change', (e) => {
    if (e.target.checked) { desligarOutras('camada-vul'); camadaVul.addTo(map); carregarVul(); } else map.removeLayer(camadaVul);
    $('controles-vul').classList.toggle('hidden', !e.target.checked);
    aoMudarTematica();
  });
  $('vul-indice')?.addEventListener('change', carregarVul);

  // ─── Perfis de risco (agrupamento K-means) ────────────────────────────────
  const camadaPerfil = L.layerGroup();
  const CORES_PERFIL = ['#b45309', '#0369a1', '#7c3aed', '#be123c', '#15803d', '#64748b'];
  async function carregarPerfil() {
    const dados = await buscarJson('/api/perfis/', 'os perfis de risco');
    if (!dados) return;
    const nomes = [...new Set(dados.features.map((f) => f.properties.perfil))].sort();
    const cor = (n) => (String(n).startsWith('baixo risco') ? '#cbd5e1' : CORES_PERFIL[nomes.indexOf(n) % CORES_PERFIL.length]);
    $('legenda-perfil').innerHTML = nomes.map((n) => `<div class="flex items-center gap-2"><i class="inline-block size-3 rounded-sm" style="background:${cor(n)}"></i> ${esc(n)} (${dados.features.filter((f) => f.properties.perfil === n).length})</div>`).join('')
      + '<p class="leading-tight text-slate-400">Bairros agrupados pelo tipo de risco. Fonte: modelo do Sentinela com dados da Defesa Civil e cadastros da Prefeitura.</p>';
    camadaPerfil.clearLayers();
    L.geoJSON(dados, {
      style: (f) => ({ fillColor: cor(f.properties.perfil), color: '#334155', weight: 0.6, fillOpacity: 0.7 }),
      onEachFeature: (f, layer) => layer.bindTooltip(`<strong>${esc(f.properties.nome)}</strong><br>${esc(f.properties.perfil)}`, { sticky: true }),
    }).addTo(camadaPerfil);
    pontosPorCima();
  }
  $('camada-perfil')?.addEventListener('change', (e) => {
    if (e.target.checked) { desligarOutras('camada-perfil'); camadaPerfil.addTo(map); carregarPerfil(); } else map.removeLayer(camadaPerfil);
    $('legenda-perfil').classList.toggle('hidden', !e.target.checked);
    aoMudarTematica();
  });

  sincronizarLinhas();
  icones();
})();
