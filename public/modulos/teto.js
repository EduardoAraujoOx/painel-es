(() => {
  'use strict';
  // Módulo "Simulação do teto" (painel Pessoal): quanto custaria e quem seria beneficiado pela PEC que eleva o teto constitucional do Executivo
  // (hoje o subsídio do governador) ao subsídio de desembargador do TJES (90,25% do subsídio de ministro do STF). A folha traz, por vínculo, a rubrica
  // "ABATE TETO EC 41": o valor retido por exceder o teto. Quem sofre abate tem, hoje, exatamente o teto como remuneração sujeita ao teto; com um teto
  // maior em D reais, o abate cai em min(abate, D). O custo bruto é a soma desse ganho (sem descontar o IRRF, que é receita do próprio Estado).
  const { el, nInt, nBRL, brlCompacto, soma, titulo, norm, rotuloMes } = PF;

  let ctx = null;
  let raiz = null;
  const $ = (s) => raiz.querySelector(s);
  let dados = null;
  let pessoas = null;
  const est = { teto: 0, sit: '', carreira: '', busca: '', ordem: { col: 'ganho', dir: -1 }, mais: 25 };

  const brl = (v) => nBRL.format(v);
  const brlNum = (v) => v.toLocaleString('pt-BR', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  const pct = (x) => (x * 100).toLocaleString('pt-BR', { maximumFractionDigits: x < 0.1 ? 1 : 0 }) + '%';
  const ROT_SIT = { ATIVO: 'Ativo', INATIVO: 'Inativo', PENSIONISTA: 'Pensionista' };
  const kpi = (rotulo, valor, nota, tom) => el('div', { class: 'kpi' + (tom ? ' ' + tom : '') }, el('div', { class: 'rotulo' }, rotulo), el('div', { class: 'valor' }, valor), nota ? el('div', { class: 'nota' }, nota) : null);

  const delta = () => Math.max(0, est.teto - dados.tetoAtual);
  const ganhoMes = (p) => Math.min(p.abate, delta());
  const ganho13 = (p) => Math.min(p.abate13, delta());
  const custoAnual = (p) => ganhoMes(p) * 12 + ganho13(p);
  const nomeExibido = (p) => titulo(p.nome) + (p.sit === 'PENSIONISTA' && p.instituidor ? ` (pensão de ${titulo(p.instituidor)})` : '');

  // ---------- síntese por carreira ----------
  function sintese() {
    const m = new Map();
    for (const p of pessoas.pessoas) {
      if (ganhoMes(p) <= 0) continue;
      const g = m.get(p.carreira) || { carreira: p.carreira, n: 0, ATIVO: 0, INATIVO: 0, PENSIONISTA: 0, abate: 0, mes: 0, d13: 0, ano: 0 };
      g.n++; g[p.sit]++; g.abate += p.abate; g.mes += ganhoMes(p); g.d13 += ganho13(p); g.ano += custoAnual(p);
      m.set(p.carreira, g);
    }
    return [...m.values()].sort((a, b) => b.ano - a.ano);
  }

  function cartaoSintese(lista) {
    const tot = lista.reduce((t, g) => { for (const k of ['n', 'ATIVO', 'INATIVO', 'PENSIONISTA', 'abate', 'mes', 'd13', 'ano']) t[k] += g[k]; return t; }, { n: 0, ATIVO: 0, INATIVO: 0, PENSIONISTA: 0, abate: 0, mes: 0, d13: 0, ano: 0 });
    const linha = (g, forte) => el('tr', forte ? { class: 'total' } : {},
      el('td', {}, forte ? el('strong', {}, g.carreira) : g.carreira), el('td', { class: 'num' }, nInt.format(g.n), el('small', {}, `${g.ATIVO} at. · ${g.INATIVO} inat. · ${g.PENSIONISTA} pens.`)),
      el('td', { class: 'num' }, brl(g.abate / g.n)), el('td', { class: 'num' }, brl(g.mes / g.n)), el('td', { class: 'num' }, brl(g.mes)), el('td', { class: 'num' }, brl(g.d13)),
      el('td', { class: 'num' }, forte ? el('strong', {}, brl(g.ano)) : brl(g.ano)), el('td', { class: 'num' }, tot.ano ? pct(g.ano / tot.ano) : '—'));
    const cab = ['Carreira', 'Pessoas', 'Abate médio hoje', 'Ganho médio/mês', 'Custo mensal', 'Custo do 13º', 'Custo anual bruto', '% do custo'];
    const tabela = el('div', { class: 'rolagem' }, el('table', {}, el('thead', {}, el('tr', {}, cab.map((c, i) => el('th', { class: i ? 'num' : '' }, c)))),
      el('tbody', {}, lista.map((g) => linha(g)), linha({ ...tot, carreira: 'Total' }, true))));
    return el('div', { class: 'cartao' }, el('div', { class: 'cartao-topo' }, el('div', {}, el('h2', {}, 'Síntese por carreira'),
      el('p', {}, `Custo bruto anual com o teto em ${brl(est.teto)}: doze meses do ganho de ${rotuloMes(dados.ate, true)} mais o 13º. Inativos e pensionistas são pagos pelo ES-Previdência, mas contados na carreira de origem quando o cargo informado permite.`))),
      tabela, PF.barraCompartilhar(() => compartilharSintese(lista, tot)));
  }

  function compartilharSintese(lista, tot) {
    const lin = (g) => [g.carreira, nInt.format(g.n), brl(g.abate / g.n), brl(g.mes / g.n), brl(g.mes), brl(g.d13), brl(g.ano), tot.ano ? pct(g.ano / tot.ano) : '-'];
    return { titulo: 'Simulacao do teto: custo bruto por carreira', arquivo: `teto-sintese-${dados.ate}`, paisagem: true,
      filtros: [`Teto atual ${brl(dados.tetoAtual)} (subsidio do governador); teto simulado ${brl(est.teto)}; folha de ${rotuloMes(dados.ate, true)} (Portal da Transparencia)`, 'Custo bruto, sem descontar IRRF; 13o pela soma das parcelas de abril e dezembro, convertida ao teto atual.', 'Estimativa estatica sobre a folha do Executivo e do regime previdenciario; nao inclui ativos do Legislativo, Judiciario, TCE, MP e DPE.'],
      colunas: [{ t: 'Carreira', w: 3.6 }, { t: 'Pessoas', w: 1, n: 1 }, { t: 'Abate medio', w: 1.4, n: 1 }, { t: 'Ganho medio/mes', w: 1.4, n: 1 }, { t: 'Custo mensal', w: 1.4, n: 1 }, { t: 'Custo do 13o', w: 1.3, n: 1 }, { t: 'Custo anual', w: 1.5, n: 1 }, { t: '% do custo', w: 1, n: 1 }],
      linhas: lista.map(lin).concat([lin({ ...tot, carreira: 'Total' })]),
      texto: [`Custo bruto anual de ${brl(tot.ano)} para ${nInt.format(tot.n)} pessoas, com o teto em ${brl(est.teto)}.`] };
  }

  // ---------- lista de beneficiados ----------
  const COLS = [['nome', 'Pessoa'], ['carreira', 'Carreira e cargo'], ['abate', 'Abate hoje/mês', 1], ['ganho', 'Ganho/mês', 1], ['resta', 'Abate que resta', 1], ['ano', 'Custo anual', 1]];
  const valorOrdem = (p, col) => ({ nome: p.nome, carreira: p.carreira, abate: p.abate, ganho: ganhoMes(p), resta: p.abate - ganhoMes(p), ano: custoAnual(p) })[col];

  function listaFiltrada() {
    const q = norm(est.busca);
    const { col, dir } = est.ordem;
    return pessoas.pessoas.filter((p) => ganhoMes(p) > 0 && (!est.sit || p.sit === est.sit) && (!est.carreira || p.carreira === est.carreira)
      && (!q || norm(p.nome).includes(q) || norm(p.cargo).includes(q) || norm(p.org).includes(q))).sort((a, b) => {
      const x = valorOrdem(a, col), y = valorOrdem(b, col);
      return (typeof x === 'number' ? x - y : String(x).localeCompare(String(y), 'pt-BR')) * dir || a.nome.localeCompare(b.nome, 'pt-BR');
    });
  }

  function cartaoPessoas() {
    const lista = listaFiltrada();
    const refresh = () => render();
    const linhas = lista.slice(0, est.mais).map((p) => el('tr', {},
      el('td', {}, el('strong', {}, nomeExibido(p)), el('small', {}, `${ROT_SIT[p.sit]} · ${titulo(p.org)}`)),
      el('td', {}, p.carreira, el('small', {}, titulo(p.cargo.replace(/^\(|\)$/g, '')) || 'cargo não informado')),
      el('td', { class: 'num' }, brl(p.abate)), el('td', { class: 'num' }, brl(ganhoMes(p))),
      el('td', { class: 'num' }, p.abate - ganhoMes(p) > 0.005 ? brl(p.abate - ganhoMes(p)) : 'zera'), el('td', { class: 'num' }, brl(custoAnual(p)))));
    const cab = el('tr', {}, COLS.map(([k, r, n]) => el('th', { class: n ? 'num' : '', 'aria-sort': est.ordem.col === k ? (est.ordem.dir > 0 ? 'ascending' : 'descending') : 'none' },
      el('button', { type: 'button', onclick: () => { est.ordem = { col: k, dir: est.ordem.col === k ? -est.ordem.dir : (k === 'nome' || k === 'carreira' ? 1 : -1) }; est.mais = 25; refresh(); } }, r + (est.ordem.col === k ? (est.ordem.dir > 0 ? ' ▲' : ' ▼') : '')))));
    const tabela = lista.length ? el('div', { class: 'rolagem' }, el('table', {}, el('thead', {}, cab), el('tbody', {}, linhas))) : el('p', { class: 'vazio' }, 'Ninguém neste filtro.');
    const busca = el('input', { type: 'search', placeholder: 'Buscar por nome, cargo ou órgão', value: est.busca, autocomplete: 'off', 'aria-label': 'Buscar' });
    let t;
    busca.addEventListener('input', () => { clearTimeout(t); t = setTimeout(() => { est.busca = busca.value.trim(); est.mais = 25; refresh(); }, 200); });
    const carreiras = [...new Set(pessoas.pessoas.map((p) => p.carreira))].sort((a, b) => a.localeCompare(b, 'pt-BR'));
    const selSit = el('select', { 'aria-label': 'Situação', onchange: (ev) => { est.sit = ev.target.value; est.mais = 25; refresh(); } },
      [['', 'Todas as situações'], ['ATIVO', 'Ativos'], ['INATIVO', 'Inativos'], ['PENSIONISTA', 'Pensionistas']].map(([v, r]) => el('option', { value: v, selected: v === est.sit }, r)));
    const selCar = el('select', { 'aria-label': 'Carreira', onchange: (ev) => { est.carreira = ev.target.value; est.mais = 25; refresh(); } },
      [el('option', { value: '' }, 'Todas as carreiras'), ...carreiras.map((c) => el('option', { value: c, selected: c === est.carreira }, c))]);
    return el('div', { class: 'cartao' }, el('div', { class: 'cartao-topo' }, el('div', {}, el('h2', {}, `Quem seria beneficiado (${nInt.format(lista.length)})`),
      el('p', {}, `Pessoas com abate do teto na folha de ${rotuloMes(dados.ate, true)}. Ganho = quanto do abate deixaria de ser retido com o teto em ${brl(est.teto)}; "zera" indica que o abate deixa de existir. Vínculos da mesma pessoa foram somados pelo nome.`))),
      el('div', { class: 'filtros' }, el('label', { class: 'busca' }, 'Buscar', busca), selSit, selCar), tabela,
      lista.length > est.mais ? el('div', { class: 'rodape-tabela' }, el('span', {}, `Mostrando ${nInt.format(Math.min(est.mais, lista.length))} de ${nInt.format(lista.length)}`), el('button', { type: 'button', class: 'botao', onclick: () => { est.mais += 50; refresh(); } }, 'Mostrar mais')) : null,
      lista.length ? PF.barraCompartilhar(() => compartilharLista(lista)) : null);
  }

  function compartilharLista(lista) {
    return { titulo: 'Simulacao do teto: quem seria beneficiado', arquivo: `teto-beneficiados-${dados.ate}`, paisagem: true,
      filtros: [`Teto atual ${brl(dados.tetoAtual)}; teto simulado ${brl(est.teto)}; folha de ${rotuloMes(dados.ate, true)} (Portal da Transparencia)`, `${nInt.format(lista.length)} pessoas${est.sit ? ' - ' + ROT_SIT[est.sit] : ''}${est.carreira ? ' - ' + est.carreira : ''}`,
        'Dado pessoal de agente publico, de fonte publica (Portal da Transparencia): uso restrito a equipe de transicao.'],
      colunas: [{ t: 'Pessoa', w: 3 }, { t: 'Situacao', w: 1.2 }, { t: 'Orgao', w: 1.6 }, { t: 'Carreira / cargo', w: 3.4 }, { t: 'Abate hoje', w: 1.3, n: 1 }, { t: 'Ganho/mes', w: 1.3, n: 1 }, { t: 'Custo anual', w: 1.4, n: 1 }],
      linhas: lista.map((p) => [nomeExibido(p), ROT_SIT[p.sit], titulo(p.org), `${p.carreira} - ${titulo(p.cargo.replace(/^\(|\)$/g, ''))}`, brl(p.abate), brl(ganhoMes(p)), brl(custoAnual(p))]),
      texto: lista.slice(0, 10).map((p, i) => `${i + 1}. ${nomeExibido(p)} - ganho de ${brl(ganhoMes(p))}/mes`).concat(lista.length > 10 ? [`... e mais ${lista.length - 10}. O PDF traz a lista completa.`] : []) };
  }

  // ---------- série e texto ----------
  function cartaoSerie() {
    const s = dados.serie;
    const c = el('div', { class: 'cartao' }, el('div', { class: 'cartao-topo' }, el('div', {}, el('h2', {}, 'O abate do teto mês a mês'),
      el('p', {}, `Valor retido por exceder o teto e custo da PEC com o teto de ${brl(dados.tetoNovo)}, mês a mês. Até junho/2026 o teto era ${brl(s[0].teto)}; de julho em diante, ${brl(dados.tetoAtual)}: por isso o ganho cai e o abate sobe em julho. Dezembro traz o 13º.`))));
    PF.graficoBarras(c, { meses: s.map((x) => x.mes), series: [{ nome: 'Abate retido', cor: 'var(--serie-1)', vals: s.map((x) => x.abate) }, { nome: 'Custo da PEC', cor: 'var(--serie-2)', vals: s.map((x) => x.ganho) }], fmt: brlCompacto, eixo: brlCompacto });
    return c;
  }

  function cartaoProjeto() {
    return el('div', { class: 'cartao' }, el('h2', {}, 'O que propõe a PEC'),
      el('p', { class: 'fm-intro' }, 'A proposta, enviada pelo governador à Assembleia em 14/12/2026, muda o inciso XII do art. 32 da Constituição Estadual para que o teto único passe a ser o subsídio mensal dos desembargadores do TJES, limitado a 90,25% do subsídio dos ministros do STF, o que dá R$ 41.845,49. Hoje o teto do Executivo é o subsídio do governador, R$ 36.165,63 desde julho/2026. O texto exclui os subsídios dos deputados estaduais da conta e retira a menção aos Municípios. O governo afirma que não haverá aumento de despesa; a imprensa registra que não houve estimativa formal de impacto.'),
      el('p', { class: 'fm-nota' }, 'Texto vigente do art. 32, XII, da Constituição do Espírito Santo (redação da EC nº 23/1999, conforme o PDF atualizado da PGE-ES, de out/2023): "a remuneração e o subsídio dos ocupantes de cargos, funções e empregos públicos da administração direta, autárquica e fundacional, dos membros de qualquer dos Poderes do Estado e dos Municípios, dos detentores de mandato eletivo e dos demais agentes políticos e os proventos, pensões ou outra espécie remuneratória, percebidos cumulativamente ou não, incluídas as vantagens pessoais ou de qualquer outra natureza, não poderão exceder o subsídio mensal, em espécie, dos Ministros do Supremo Tribunal Federal". O texto literal é o do STF; na prática, o teto do Executivo é o subsídio do governador, conforme o art. 37, XI, da Constituição Federal.'),
      el('p', { class: 'fm-nota' }, 'Base federal invocada: o art. 37, § 12, da Constituição Federal (EC 47/2005) permite aos Estados fixar, como teto único, o subsídio dos desembargadores do Tribunal de Justiça, limitado a 90,25% do subsídio mensal dos ministros do STF, sem aplicação aos subsídios dos deputados estaduais. Esse resumo não foi conferido no texto oficial nesta sessão.'),
      el('p', { class: 'fm-nota' }, 'O que não foi possível obter na fonte original: o texto da PEC, seu número e a justificativa, porque o site da Assembleia (al.es.gov.br) estava fora do ar; o texto oficial da Constituição Federal, que o Planalto não entregou de forma legível; e as leis que fixam os subsídios do governador e dos desembargadores. O teto novo vem da imprensa (A Gazeta, coluna de Vitor Vogas, 15/12/2026) e o do STF (R$ 46.366,19) confere com 90,25%.'));
  }

  function cartaoMetodo() {
    return el('div', { class: 'cartao' }, el('h2', {}, 'Como o custo foi calculado e o que ele não cobre'),
      el('p', { class: 'fm-nota' }, `Fonte: ${dados.fonte}. A folha tem uma linha por rubrica e inclui ativos, inativos e pensionistas do Executivo. A rubrica "ABATE TETO EC 41" é o valor retido por exceder o teto; confere com a conta: remuneração sujeita ao teto menos o abate é igual ao teto (exemplo: AFRE com R$ 45.188,70, menos R$ 800,00 de auxílio-alimentação, menos R$ 8.223,07 de abate, dá R$ 36.165,63). Com o teto novo, o abate cai em min(abate; teto novo − teto atual). A rubrica "ABATE TETO RGPS", que é do limite do regime geral, foi excluída.`),
      el('p', { class: 'fm-nota' }, 'O 13º tem o teto aplicado em duas parcelas (abril e dezembro): somam-se as duas por pessoa, converte-se ao teto atual (o abate feito sob o teto antigo, de R$ 34.774,64, continha a diferença entre os dois tetos) e aplica-se o mesmo limite. É a parcela menos precisa da estimativa.'),
      el('p', { class: 'fm-nota' }, 'Limites: o custo é bruto, ou seja, não desconta o IRRF, que é receita do próprio Estado, nem a contribuição previdenciária dos ativos; é estático, ignorando mudanças de pessoal, novas promoções e reajustes; usa só a folha do Poder Executivo e do regime previdenciário, de modo que servidores ativos do Legislativo, do Judiciário, do TCE, do Ministério Público e da Defensoria não estão medidos (o teto novo é igual ao do Judiciário, então o efeito sobre ele é nulo, mas não sobre os demais); e o repasse a cada Poder muda se a PEC unificar os tetos. Pessoas com mais de um vínculo foram somadas pelo nome, sem CPF.'));
  }

  // ---------- controles ----------
  function controles() {
    const campo = el('input', { type: 'text', inputmode: 'decimal', value: brlNum(est.teto), 'aria-label': 'Teto simulado em reais', class: 'campo-teto' });
    const aplicar = () => {
      const v = parseFloat(campo.value.replace(/\./g, '').replace(',', '.'));
      if (isFinite(v) && v > 0) { est.teto = v; est.mais = 25; render(); }
    };
    campo.addEventListener('change', aplicar);
    campo.addEventListener('keydown', (ev) => { if (ev.key === 'Enter') aplicar(); });
    const predefs = [[dados.tetoNovo, 'Proposta (desembargador, 90,25% do STF)'], [dados.tetoAtual + 1000, `Teto atual + R$ 1.000`], [dados.stf, 'Subsídio de ministro do STF']];
    return el('div', { class: 'cartao' }, el('div', { class: 'cartao-topo' }, el('div', {}, el('h2', {}, 'Teto simulado'),
      el('p', {}, `Teto atual do Executivo: ${brl(dados.tetoAtual)} (subsídio do governador). Altere o valor para ver o custo e a lista se ajustarem.`))),
      el('div', { class: 'filtros' }, el('label', { class: 'busca' }, 'Novo teto (R$)', campo),
        el('div', { class: 'abas', role: 'group' }, predefs.map(([v, r]) => el('button', { type: 'button', 'aria-pressed': String(Math.abs(est.teto - v) < 0.005), onclick: () => { est.teto = v; est.mais = 25; render(); } }, r)))));
  }

  // ---------- tela ----------
  function render() {
    if (!raiz || !$('#conteudo')) return;
    PF.esconderDica();
    const c = $('#conteudo');
    const benef = pessoas.pessoas.filter((p) => ganhoMes(p) > 0);
    const mes = soma(benef, ganhoMes), d13 = soma(benef, ganho13), ano = mes * 12 + d13;
    const zeram = benef.filter((p) => p.abate - ganhoMes(p) < 0.005).length;
    const atv = benef.filter((p) => p.sit === 'ATIVO').length;
    const anoAtv = soma(benef.filter((p) => p.sit === 'ATIVO'), custoAnual);
    const kp = [kpi('Custo bruto em 12 meses', brlCompacto(ano), `${brlCompacto(mes)} por mês × 12 + ${brlCompacto(d13)} de 13º`, 'alerta'),
      kpi('Pessoas beneficiadas', nInt.format(benef.length), `${nInt.format(atv)} ativas, ${nInt.format(benef.length - atv)} inativas ou pensionistas; ${nInt.format(zeram)} deixam de sofrer abate`),
      kpi('Ganho médio por pessoa', benef.length ? brl(mes / benef.length) : '—', 'por mês, bruto'),
      kpi('Só ativos', brlCompacto(anoAtv), `${pct(ano ? anoAtv / ano : 0)} do custo: o restante é inativos e pensionistas`)];
    c.replaceChildren(el('div', { class: 'filtro-cond' }), cartaoProjeto(), controles(), el('div', { class: 'kpis' }, kp), cartaoSintese(sintese()), cartaoPessoas(), cartaoSerie(), cartaoMetodo());
  }
  function aoNavegar() { render(); }

  const ESQUELETO = `
    <section>
      <div class="modulo-topo">
        <div>
          <h2 class="modulo-titulo">Simulação do teto constitucional</h2>
          <p class="sub">Quem ganharia e quanto custaria a PEC que eleva o teto do Executivo ao subsídio de desembargador.</p>
        </div>
        <span id="mesref" class="mesref"></span>
      </div>
      <div id="conteudo"></div>
    </section>`;

  async function montar(contexto) {
    ctx = contexto;
    raiz = ctx.container;
    raiz.innerHTML = ESQUELETO;
    try { dados = await ctx.api('index'); pessoas = await ctx.api('pessoas'); } catch (e) {
      if (e.sessao) { PF.mostrarLogin(); return false; }
      $('#conteudo').replaceChildren(el('p', { class: 'vazio' }, 'Não foi possível carregar os dados.'));
      return false;
    }
    est.teto = dados.tetoNovo;
    $('#mesref').textContent = 'Folha de ' + rotuloMes(dados.ate, true);
    return true;
  }
  function desmontar() { dados = null; pessoas = null; }
  PF.registrar({ id: 'teto', titulo: 'Simulação do teto', montar, aoNavegar, desmontar });
})();
