/* Jornal Bem Baiano: índice das publicações dos portais do IF Baiano.
 * O jornal não republica matérias: mostra título, resumo e imagem e leva o leitor
 * ao portal de origem. Dados em data/indice.json, data/recentes.json e
 * data/noticias/AAAA/AAAA-MM.json, gerados pelo coletor no GitHub Actions. */
'use strict';

const POR_LOTE = 12;
const ATRASO_BUSCA_MS = 250;
const MARCA_REDE = { horizontal: 'assets/marcas/reitoria-horizontal.png', horizontal_branca: 'assets/marcas/reitoria-horizontal-branca.png' };

const estado = {
    indice: null,
    unidades: new Map(),        // slug -> { nome, portal, marcas }
    materias: new Map(),        // id -> matéria
    mesesCarregados: new Set(), // 'AAAA-MM'
    unidade: 'todas',
    editoria: 'todas',
    termo: '',
    soSalvas: false,
    visiveis: POR_LOTE,
    destaqueId: null,
};

const el = id => document.getElementById(id);

const escaparHTML = s => String(s == null ? '' : s).replace(/[&<>"']/g,
    c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

function formatarData(iso) {
    const [ano, mes, dia] = String(iso || '').slice(0, 10).split('-');
    return dia ? `${dia}/${mes}/${ano}` : '';
}

function altoContraste() {
    return document.documentElement.getAttribute('data-mode') === 'alto-contraste';
}

function maisRecentePrimeiro(a, b) {
    if (a.data === b.data) return 0;
    return a.data < b.data ? 1 : -1;
}

// --- Unidades, marcas e textos de origem ---
function unidadeDe(materia) {
    return estado.unidades.get(materia.unidade) || { nome: materia.unidade, marcas: MARCA_REDE };
}

/* Fundo claro dos cartões: marca colorida (texto 17,1:1, símbolo 3,7:1).
 * Alto contraste: marca branca (17,4:1); a colorida teria texto preto sobre preto. */
function marcaDe(materia) {
    const marcas = unidadeDe(materia).marcas || MARCA_REDE;
    return altoContraste() ? marcas.horizontal_branca : marcas.horizontal;
}

function nomePortal(slug) {
    if (slug === 'reitoria') return 'portal do IF Baiano';
    const unidade = estado.unidades.get(slug);
    return `portal do Campus ${unidade ? unidade.nome : slug}`;
}

// --- Editorias por palavras do título ---
const EDITORIAS = [
    ['Editais e Seleções', /(edital|seleção|selecao|inscrições|inscricoes|vagas|processo seletivo|chamada)/],
    ['Eventos', /(simpósio|simposio|workshop|seminário|seminario|festival|famif|cepex|jeif|jaif|evento|palestra)/],
    ['Resultados', /(resultado|homologação|homologacao|convocação|convocacao)/],
];

function editoriaDe(titulo) {
    const t = String(titulo).toLowerCase();
    const achada = EDITORIAS.find(([, regra]) => regra.test(t));
    return achada ? achada[0] : 'Institucional';
}

// --- Matérias salvas (guardadas pelo link, como na versão anterior) ---
function linksSalvos() {
    try {
        return JSON.parse(localStorage.getItem('saved_news_links') || '[]');
    } catch (erro) {
        if (erro instanceof SyntaxError) return [];
        throw erro;
    }
}

function alternarSalva(link) {
    const salvos = linksSalvos();
    const nova = salvos.includes(link) ? salvos.filter(l => l !== link) : [...salvos, link];
    localStorage.setItem('saved_news_links', JSON.stringify(nova));
    renderizarLista();
}

// --- Dados ---
async function buscarJSON(caminho) {
    const resposta = await fetch(caminho, { cache: 'no-cache' });
    if (!resposta.ok) throw new Error(`HTTP ${resposta.status} em ${caminho}`);
    return resposta.json();
}

function guardar(lista) {
    for (const materia of lista) {
        materia.editoria = editoriaDe(materia.titulo);
        estado.materias.set(materia.id, materia);
    }
}

async function carregarMes(mes) {
    if (estado.mesesCarregados.has(mes.mes)) return;
    guardar(await buscarJSON(`data/${mes.arquivo}`));
    estado.mesesCarregados.add(mes.mes);
}

function mesesPendentes() {
    const slug = estado.unidade;
    return estado.indice.meses.filter(m => !estado.mesesCarregados.has(m.mes)
        && (slug === 'todas' || (m.por_unidade[slug] || 0) > 0));
}

/* Carrega meses, do mais recente para o mais antigo, até haver matérias
 * suficientes para o filtro atual ou acabarem os meses. */
async function garantirMaterias(minimo) {
    for (const mes of mesesPendentes()) {
        if (filtrar().length >= minimo) return;
        await carregarMes(mes);
    }
}

// --- Filtros ---
function replicasPorOriginal() {
    const mapa = new Map();
    for (const materia of estado.materias.values()) {
        if (!materia.replica_de) continue;
        if (!mapa.has(materia.replica_de)) mapa.set(materia.replica_de, []);
        mapa.get(materia.replica_de).push(materia);
    }
    return mapa;
}

function filtrar() {
    const salvos = estado.soSalvas ? linksSalvos() : null;
    const termo = estado.termo;
    return [...estado.materias.values()]
        .filter(m => {
            if (estado.unidade === 'todas') {
                // Na rede inteira, a réplica some quando a original já está carregada.
                if (m.replica_de && estado.materias.has(m.replica_de)) return false;
                if (m.id === estado.destaqueId) return false;
            } else if (m.unidade !== estado.unidade) {
                return false;
            }
            if (estado.editoria !== 'todas' && m.editoria !== estado.editoria) return false;
            if (salvos && !salvos.includes(m.link)) return false;
            if (termo && !`${m.titulo} ${m.resumo} ${unidadeDe(m).nome}`.toLowerCase().includes(termo)) return false;
            return true;
        })
        .sort(maisRecentePrimeiro);
}

// --- URL ---
function lerURL() {
    const p = new URLSearchParams(location.search);
    estado.unidade = p.get('unidade') || 'todas';
    estado.editoria = p.get('editoria') || 'todas';
    estado.termo = (p.get('busca') || '').toLowerCase();
}

function gravarURL() {
    const p = new URLSearchParams();
    if (estado.unidade !== 'todas') p.set('unidade', estado.unidade);
    if (estado.editoria !== 'todas') p.set('editoria', estado.editoria);
    if (estado.termo) p.set('busca', estado.termo);
    const consulta = p.toString();
    history.replaceState(null, '', consulta ? `?${consulta}` : location.pathname);
}

// --- Apresentação ---
function fotoHTML(materia) {
    if (!materia.imagem) {
        return `<div class="foto sem-foto"><img src="${escaparHTML(marcaDe(materia))}" alt="" loading="lazy" data-marca="${escaparHTML(materia.unidade)}"></div>`;
    }
    return `<div class="foto"><img src="${escaparHTML(materia.imagem)}" alt="" loading="lazy" data-unidade="${escaparHTML(materia.unidade)}"></div>`;
}

/* Imagem destacada que falhar troca pela marca da unidade. */
function tratarFalhaImagem(evento) {
    const img = evento.target;
    if (!(img instanceof HTMLImageElement) || !img.dataset.unidade || img.dataset.marca) return;
    img.dataset.marca = img.dataset.unidade;
    img.src = marcaDe({ unidade: img.dataset.unidade });
    img.parentElement.classList.add('sem-foto');
}

function atualizarMarcas() {
    document.querySelectorAll('img[data-marca]').forEach(img => {
        img.src = marcaDe({ unidade: img.dataset.marca });
    });
}

function linkOrigemHTML(materia, rotulo) {
    return `<a href="${escaparHTML(materia.link)}" target="_blank" rel="noopener">${rotulo}` +
        `<span class="visually-hidden"> (abre o ${escaparHTML(nomePortal(materia.unidade))} em nova aba)</span></a>`;
}

function tambemHTML(materia, replicas) {
    const lista = replicas.get(materia.id);
    if (!lista || !lista.length) return '';
    const links = [...lista]
        .sort((a, b) => unidadeDe(a).nome.localeCompare(unidadeDe(b).nome, 'pt-BR'))
        .map(r => linkOrigemHTML(r, escaparHTML(unidadeDe(r).nome)))
        .join(', ');
    return `<p class="tambem">Também publicada por: ${links}</p>`;
}

function chapeuHTML(materia) {
    return `<p class="chapeu"><span>${escaparHTML(unidadeDe(materia).nome)}</span><span>${escaparHTML(materia.editoria)}</span></p>`;
}

function chamadaHTML(materia) {
    return `<a class="leia-mais" href="${escaparHTML(materia.link)}" target="_blank" rel="noopener">` +
        `Leia a matéria completa no ${escaparHTML(nomePortal(materia.unidade))}` +
        `<span class="visually-hidden"> (abre em nova aba)</span></a>`;
}

function renderizarDestaque(replicas) {
    const secao = el('hero-section');
    const capa = estado.unidade === 'todas' && !estado.termo && estado.editoria === 'todas' && !estado.soSalvas;
    const originais = [...estado.materias.values()].filter(m => !m.replica_de).sort(maisRecentePrimeiro);
    const destaque = capa ? (originais.find(m => m.unidade === 'reitoria') || originais[0]) : null;
    estado.destaqueId = destaque ? destaque.id : null;
    if (!destaque) {
        secao.innerHTML = '';
        return;
    }
    secao.innerHTML = `
        <article class="manchete">
            ${fotoHTML(destaque)}
            <div class="manchete-texto">
                ${chapeuHTML(destaque)}
                <h2>${linkOrigemHTML(destaque, escaparHTML(destaque.titulo))}</h2>
                <p class="resumo">${escaparHTML(destaque.resumo)}</p>
                <p class="quando">${formatarData(destaque.data)}, leitura de ${destaque.leitura_min} min</p>
                ${tambemHTML(destaque, replicas)}
                ${chamadaHTML(destaque)}
            </div>
        </article>`;
}

function renderizarPlantao() {
    const lista = [...estado.materias.values()].filter(m => !m.replica_de).sort(maisRecentePrimeiro).slice(0, 4);
    if (!lista.length) return;
    el('breaking-news-ticker').innerHTML = lista.map(m =>
        `<li>${linkOrigemHTML(m, `<strong>${escaparHTML(unidadeDe(m).nome)}:</strong> ${escaparHTML(m.titulo)}`)}</li>`
    ).join('');
}

function cartaoHTML(materia, salvos, replicas) {
    const salva = salvos.includes(materia.link);
    return `
        <article class="materia">
            ${fotoHTML(materia)}
            ${chapeuHTML(materia)}
            <h3>${linkOrigemHTML(materia, escaparHTML(materia.titulo))}</h3>
            <p class="resumo">${escaparHTML(materia.resumo)}</p>
            <p class="quando">${formatarData(materia.data)}, leitura de ${materia.leitura_min} min</p>
            ${tambemHTML(materia, replicas)}
            ${chamadaHTML(materia)}
            <div class="acoes">
                <button type="button" class="btn" data-acao="compartilhar" data-id="${escaparHTML(materia.id)}">Compartilhar</button>
                <button type="button" class="btn" data-acao="salvar" data-id="${escaparHTML(materia.id)}" aria-pressed="${salva}">${salva ? 'Salva' : 'Salvar'}</button>
            </div>
        </article>`;
}

function anunciar(texto) {
    el('estado-lista').textContent = texto;
}

function renderizarLista() {
    const grade = el('news-grid');
    const botaoMais = el('btn-mais');
    const replicas = replicasPorOriginal();
    renderizarDestaque(replicas);

    const lista = filtrar();
    const exibidas = lista.slice(0, estado.visiveis);
    const salvos = linksSalvos();
    const haMais = lista.length > exibidas.length || mesesPendentes().length > 0;

    grade.removeAttribute('aria-busy');
    if (!exibidas.length) {
        grade.innerHTML = `<p class="aviso-vazio">${estado.soSalvas
            ? 'Você ainda não salvou nenhuma matéria.'
            : 'Nenhuma matéria encontrada com os filtros escolhidos.'}</p>`;
    } else {
        grade.innerHTML = exibidas.map(m => cartaoHTML(m, salvos, replicas)).join('');
    }
    botaoMais.hidden = !haMais;
    botaoMais.disabled = false;
    botaoMais.textContent = 'Carregar mais matérias';
    anunciar(exibidas.length ? `Mostrando ${exibidas.length} matérias.` : 'Nenhuma matéria para mostrar.');
}

function mostrarErro(erro) {
    console.error('Jornal Bem Baiano:', erro);
    const grade = el('news-grid');
    grade.removeAttribute('aria-busy');
    grade.innerHTML = '<p class="aviso-vazio">Não foi possível carregar as matérias agora. Tente de novo em alguns minutos.</p>';
    el('btn-mais').hidden = true;
    anunciar('Erro ao carregar as matérias.');
}

async function aplicarFiltros() {
    estado.visiveis = POR_LOTE;
    gravarURL();
    el('news-grid').setAttribute('aria-busy', 'true');
    try {
        await garantirMaterias(estado.visiveis + 1);
        renderizarLista();
    } catch (erro) {
        mostrarErro(erro);
    }
}

async function carregarMais() {
    const botao = el('btn-mais');
    botao.disabled = true;
    botao.textContent = 'Carregando';
    estado.visiveis += POR_LOTE;
    try {
        await garantirMaterias(estado.visiveis + 1);
        renderizarLista();
    } catch (erro) {
        mostrarErro(erro);
    }
}

// --- Compartilhar ---
async function compartilhar(materia) {
    if (navigator.share) {
        try {
            await navigator.share({ title: materia.titulo, text: `${materia.titulo}, no Jornal Bem Baiano`, url: materia.link });
        } catch (erro) {
            if (erro.name !== 'AbortError') anunciar('Não foi possível compartilhar a matéria.');
        }
        return;
    }
    try {
        await navigator.clipboard.writeText(materia.link);
        anunciar('Link da matéria copiado.');
    } catch (erro) {
        anunciar('Não foi possível copiar o link. Abra a matéria e copie o endereço no navegador.');
    }
}

// --- Montagem da tela ---
function montarFiltros() {
    const seletor = el('campus-select');
    for (const unidade of estado.indice.unidades) {
        if (!unidade.total) continue;
        const opcao = document.createElement('option');
        opcao.value = unidade.slug;
        opcao.textContent = unidade.nome;
        seletor.appendChild(opcao);
    }
    seletor.value = estado.unidades.has(estado.unidade) ? estado.unidade : 'todas';
    estado.unidade = seletor.value;
    seletor.addEventListener('change', () => { estado.unidade = seletor.value; aplicarFiltros(); });

    const busca = el('search-input');
    busca.value = estado.termo;
    let espera = 0;
    busca.addEventListener('input', () => {
        clearTimeout(espera);
        espera = setTimeout(() => { estado.termo = busca.value.trim().toLowerCase(); aplicarFiltros(); }, ATRASO_BUSCA_MS);
    });

    const abas = document.querySelectorAll('.cat-link');
    const marcarAba = () => abas.forEach(aba => {
        const ativa = aba.dataset.cat === estado.editoria;
        aba.classList.toggle('active', ativa);
        aba.setAttribute('aria-pressed', String(ativa));
    });
    marcarAba();
    abas.forEach(aba => aba.addEventListener('click', () => {
        estado.editoria = aba.dataset.cat;
        estado.soSalvas = false;
        el('btn-show-saved').setAttribute('aria-pressed', 'false');
        marcarAba();
        aplicarFiltros();
    }));

    el('btn-show-saved').addEventListener('click', evento => {
        estado.soSalvas = !estado.soSalvas;
        evento.currentTarget.setAttribute('aria-pressed', String(estado.soSalvas));
        aplicarFiltros();
    });

    el('btn-mais').addEventListener('click', carregarMais);

    el('news-grid').addEventListener('click', evento => {
        const botao = evento.target.closest('button[data-acao]');
        if (!botao) return;
        const materia = estado.materias.get(botao.dataset.id);
        if (!materia) return;
        if (botao.dataset.acao === 'salvar') alternarSalva(materia.link);
        else compartilhar(materia);
    });
}

function mostrarAtualizacao() {
    const alvo = el('current-date-str');
    const quando = new Date(estado.indice.atualizado_em);
    if (!alvo || Number.isNaN(quando.getTime())) return;
    const portais = estado.indice.unidades.filter(u => u.total).length;
    alvo.textContent = `Atualizado em ${quando.toLocaleDateString('pt-BR')} às ` +
        `${quando.toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' })}, ` +
        `${estado.indice.total.toLocaleString('pt-BR')} matérias de ${portais} portais.`;
}

function iniciarLGPD() {
    const aviso = el('cookie-banner');
    if (!localStorage.getItem('lgpd_consent')) aviso.hidden = false;
    el('btn-accept-cookies').addEventListener('click', () => {
        localStorage.setItem('lgpd_consent', 'true');
        aviso.hidden = true;
    });
}

async function iniciar() {
    iniciarLGPD();
    lerURL();
    document.addEventListener('error', tratarFalhaImagem, true);
    document.addEventListener('contraste-alterado', atualizarMarcas);
    el('news-grid').setAttribute('aria-busy', 'true');
    try {
        estado.indice = await buscarJSON('data/indice.json');
        for (const unidade of estado.indice.unidades) estado.unidades.set(unidade.slug, unidade);
        guardar(await buscarJSON('data/recentes.json'));
        mostrarAtualizacao();
        montarFiltros();
        renderizarPlantao();
        await garantirMaterias(estado.visiveis + 1);
        renderizarLista();
    } catch (erro) {
        mostrarErro(erro);
    }
}

document.addEventListener('DOMContentLoaded', iniciar);
