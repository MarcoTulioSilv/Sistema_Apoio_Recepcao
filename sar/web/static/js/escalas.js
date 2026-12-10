/* SAR — distribuição dos pacientes nas escalas (enfermagem, RF-405). Sem script nem estilo inline (DD-09).
 * O seletor "Turno" de cada paciente é o campo do formulário; o servidor grava só ao clicar em "Salvar alocações".
 * Este script só põe a peça onde o seletor diz (linha na lista "Sem alocação", cartão no quadro do turno), leva o
 * arraste e o autocompletar até o mesmo seletor e marca o que ainda não foi salvo. Na lista, as linhas marcadas se
 * movem juntas, arrastando qualquer uma delas ou pelo "Mover para" (DD-130). Durante o arraste, a página rola sozinha
 * perto da borda de cima e da de baixo, para chegar aos quadros fora da tela. O que não foi salvo fica num rascunho só
 * desta aba (sessionStorage), com ids e turnos, nunca nomes; volta ao reabrir a tela e sai ao salvar ou descartar.
 */
(function () {
  "use strict";

  const form = document.getElementById("distribuicao");
  if (!form || form.dataset.travado) return;
  const anuncio = form.querySelector("[data-anuncio]");
  const pendentes = form.querySelector("[data-pendentes]");
  const listaSem = form.querySelector('[data-zona="sem"]');
  const lote = form.querySelector("[data-lote]");
  const marcarTodos = form.querySelector("[data-marcar-todos]");
  const selecionados = form.querySelector("[data-selecionados]");
  const destinoLote = form.querySelector("[data-destino-lote]");
  const moverLote = form.querySelector("[data-mover-lote]");
  const fantasma = form.querySelector("[data-fantasma]");
  const recuperado = form.querySelector("[data-recuperado]");
  const CHAVE = form.dataset.rascunho;
  const MARGEM = 90; // px perto da borda em que a página rola durante o arraste
  const PASSO = 18; // px por quadro de animação, no máximo (cerca de 1000 px por segundo)
  let arrastados = [];
  let enviando = false;

  const zonaDe = (valor) => form.querySelector(valor ? `[data-lista="${valor}"]` : '[data-zona="sem"]');
  const nomeDe = (peca) => peca.querySelector("[data-nome]").textContent;
  const seletorDe = (peca) => peca.querySelector("select[data-turno]");
  const rotuloDe = (peca) => seletorDe(peca).selectedOptions[0].textContent;
  const caixaDe = (peca) => peca.querySelector("[data-marcar]");
  const marcadas = () => Array.from(listaSem.querySelectorAll(".cartao-escala[data-selecionado]"));
  const pacientes = (n) => `${n} ${n === 1 ? "paciente" : "pacientes"}`;

  // ------------------------------------------------------------------ rascunho desta aba
  function lerRascunho() {
    if (!CHAVE) return null;
    try { return JSON.parse(window.sessionStorage.getItem(CHAVE) || "null"); } catch (e) { return null; }
  }

  function gravarRascunho() {
    if (!CHAVE || enviando) return;
    const turnos = {};
    form.querySelectorAll(".cartao-escala[data-mudou]").forEach((p) => { turnos[p.dataset.paciente] = seletorDe(p).value; });
    try {
      if (Object.keys(turnos).length) {
        window.sessionStorage.setItem(CHAVE, JSON.stringify({ turnos }));
      } else {
        window.sessionStorage.removeItem(CHAVE);
      }
    } catch (e) { /* sem armazenamento: o rascunho só não sobrevive à saída da tela */ }
  }

  // ------------------------------------------------------------------ contagens e seleção
  function atualizarSelecao() {
    const n = marcadas().length;
    if (selecionados) {
      selecionados.textContent = n ? `${n} ${n === 1 ? "selecionado" : "selecionados"}` : "Nenhum selecionado";
      if (n) selecionados.dataset.algum = ""; else delete selecionados.dataset.algum;
    }
    if (destinoLote) destinoLote.disabled = n === 0;
    if (moverLote) {
      moverLote.disabled = n === 0 || !destinoLote.value;
      moverLote.textContent = n ? `Mover ${pacientes(n)}` : "Mover";
    }
    const linhas = listaSem.querySelectorAll(".cartao-escala").length;
    if (marcarTodos) {
      marcarTodos.checked = linhas > 0 && n === linhas;
      marcarTodos.indeterminate = n > 0 && n < linhas;
    }
    if (lote) lote.hidden = linhas === 0;
  }

  function marcar(peca, sim) {
    const caixa = caixaDe(peca);
    if (caixa) caixa.checked = sim;
    if (sim) peca.dataset.selecionado = ""; else delete peca.dataset.selecionado;
  }

  function atualizarContagens() {
    form.querySelectorAll("[data-contagem]").forEach((contador) => {
      const chave = contador.dataset.contagem;
      const lista = zonaDe(chave === "sem" ? "" : chave);
      const quantos = lista.querySelectorAll(".cartao-escala").length;
      contador.textContent = quantos;
      const vazio = form.querySelector(`[data-vazio="${chave}"]`);
      if (vazio) vazio.hidden = quantos > 0;
    });
    const mudados = form.querySelectorAll(".cartao-escala[data-mudou]").length;
    if (pendentes) pendentes.textContent = mudados ? `${mudados} ${mudados === 1 ? "mudança não salva" : "mudanças não salvas"}` : "";
    atualizarSelecao();
  }

  // Põe a peça onde o seletor diz e marca se difere do que está gravado. Quem sai da lista deixa de estar marcado.
  function posicionar(peca) {
    const valor = seletorDe(peca).value;
    zonaDe(valor).appendChild(peca);
    if (valor) marcar(peca, false);
    if (valor !== peca.dataset.atual) peca.dataset.mudou = ""; else delete peca.dataset.mudou;
  }

  function mover(pecas, valor) {
    const movidas = pecas.filter((peca) => seletorDe(peca).value !== valor);
    movidas.forEach((peca) => { seletorDe(peca).value = valor; posicionar(peca); });
    if (!movidas.length) return;
    atualizarContagens();
    gravarRascunho();
    if (anuncio) {
      const quem = movidas.length === 1 ? nomeDe(movidas[0]) : pacientes(movidas.length);
      anuncio.textContent = `${quem}: ${rotuloDe(movidas[0])}, ainda não salvo.`;
    }
  }

  form.addEventListener("change", (e) => {
    const alvo = e.target;
    if (alvo.matches("select[data-turno]")) {
      const peca = alvo.closest(".cartao-escala");
      posicionar(peca);
      atualizarContagens();
      gravarRascunho();
      if (anuncio) anuncio.textContent = `${nomeDe(peca)}: ${rotuloDe(peca)}, ainda não salvo.`;
      alvo.focus();
    } else if (alvo.matches("[data-marcar]")) {
      marcar(alvo.closest(".cartao-escala"), alvo.checked);
      atualizarSelecao();
    } else if (alvo === marcarTodos) {
      listaSem.querySelectorAll(".cartao-escala").forEach((peca) => marcar(peca, alvo.checked));
      atualizarSelecao();
    } else if (alvo === destinoLote) {
      atualizarSelecao();
    }
  });

  if (moverLote) {
    moverLote.addEventListener("click", () => {
      const pecas = marcadas();
      if (!pecas.length || !destinoLote.value) return;
      mover(pecas, destinoLote.value);
      destinoLote.value = "";
      atualizarSelecao();
      (marcarTodos || destinoLote).focus();
    });
  }

  // Autocompletar de cada turno: a lista de nomes da própria página, sem ir ao servidor.
  form.addEventListener("input", (e) => {
    const campo = e.target;
    if (!campo.matches("[data-acrescentar]")) return;
    const opcao = Array.from(document.querySelectorAll("#pacientes-escalas option")).find((o) => o.value === campo.value);
    if (!opcao) return;
    const peca = form.querySelector(`.cartao-escala[data-paciente="${opcao.dataset.paciente}"]`);
    campo.value = "";
    if (peca) mover([peca], campo.dataset.acrescentar);
  });
  // Enter no campo de busca não envia o formulário: só "Salvar alocações" envia.
  form.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && e.target.matches("[data-acrescentar]")) e.preventDefault();
  });

  // ------------------------------------------------------------------ arraste, sozinho ou em grupo
  form.addEventListener("dragstart", (e) => {
    const peca = e.target.closest && e.target.closest(".cartao-escala");
    if (!peca) return;
    // A linha marcada leva todas as marcadas; a não marcada, só ela.
    arrastados = peca.hasAttribute("data-selecionado") ? marcadas() : [peca];
    arrastados.forEach((p) => { p.dataset.arrastando = "true"; });
    if (e.dataTransfer) {
      e.dataTransfer.effectAllowed = "move";
      e.dataTransfer.setData("text/plain", peca.dataset.paciente);
      if (arrastados.length > 1 && fantasma) {
        fantasma.textContent = pacientes(arrastados.length);
        e.dataTransfer.setDragImage(fantasma, 16, 16);
      }
    }
  });
  function terminarArraste() {
    arrastados.forEach((p) => delete p.dataset.arrastando);
    form.querySelectorAll("[data-sobre]").forEach((z) => delete z.dataset.sobre);
    arrastados = [];
  }
  form.addEventListener("dragend", terminarArraste);
  const alvoDe = (e) => (arrastados.length && e.target.closest ? e.target.closest("[data-zona]") : null);
  form.addEventListener("dragover", (e) => {
    const zona = alvoDe(e);
    if (!zona) return;
    e.preventDefault();
    zona.dataset.sobre = "true";
  });
  form.addEventListener("dragleave", (e) => {
    const zona = e.target.closest && e.target.closest("[data-zona]");
    if (zona && !zona.contains(e.relatedTarget)) delete zona.dataset.sobre;
  });
  form.addEventListener("drop", (e) => {
    const zona = alvoDe(e);
    if (!zona) return;
    e.preventDefault();
    const pecas = arrastados.slice();
    terminarArraste();
    mover(pecas, zona.dataset.zona === "sem" ? "" : zona.dataset.zona);
  });

  // Rolagem durante o arraste: o navegador não rola a página com a roda nem perto da barra superior presa no alto, e
  // repete pouco o evento com o cursor parado. O dragover só anota onde está o cursor; um laço a cada quadro rola
  // enquanto ele estiver perto de uma das bordas, mais rápido quanto mais perto.
  let cursorY = null;
  let rolando = false;
  function passoDaRolagem() {
    if (cursorY === null) return 0;
    const barra = document.querySelector(".barra-superior");
    const topo = barra ? barra.getBoundingClientRect().bottom : 0;
    if (cursorY < topo + MARGEM) return -PASSO * Math.min(1, (topo + MARGEM - cursorY) / MARGEM);
    if (cursorY > window.innerHeight - MARGEM) return PASSO * Math.min(1, (cursorY - window.innerHeight + MARGEM) / MARGEM);
    return 0;
  }
  function rolar() {
    if (!arrastados.length) { rolando = false; cursorY = null; return; }
    const passo = Math.round(passoDaRolagem());
    if (passo) window.scrollBy(0, passo);
    window.requestAnimationFrame(rolar);
  }
  document.addEventListener("dragover", (e) => {
    if (!arrastados.length) return;
    cursorY = e.clientY;
    if (!rolando) { rolando = true; window.requestAnimationFrame(rolar); }
  });

  // ------------------------------------------------------------------ envio e rascunho recuperado
  form.addEventListener("submit", () => {
    enviando = true;
    try { if (CHAVE) window.sessionStorage.removeItem(CHAVE); } catch (e) { /* nada a liberar */ }
  });

  function recuperar() {
    const rascunho = lerRascunho();
    if (!rascunho || !rascunho.turnos) return;
    let quantos = 0;
    Object.entries(rascunho.turnos).forEach(([pid, valor]) => {
      const peca = form.querySelector(`.cartao-escala[data-paciente="${CSS.escape(pid)}"]`);
      const seletor = peca && seletorDe(peca);
      if (!seletor || !Array.from(seletor.options).some((o) => o.value === valor)) return;
      seletor.value = valor;
      posicionar(peca);
      if (peca.hasAttribute("data-mudou")) quantos += 1;
    });
    if (quantos && recuperado) {
      recuperado.querySelector("[data-recuperado-texto]").textContent =
        `${quantos} ${quantos === 1 ? "mudança não salva recuperada" : "mudanças não salvas recuperadas"} desta aba.`;
      recuperado.hidden = false;
    }
  }

  if (recuperado) {
    recuperado.querySelector("[data-descartar]").addEventListener("click", () => {
      form.querySelectorAll(".cartao-escala[data-mudou]").forEach((peca) => {
        seletorDe(peca).value = peca.dataset.atual;
        posicionar(peca);
      });
      try { if (CHAVE) window.sessionStorage.removeItem(CHAVE); } catch (e) { /* nada a liberar */ }
      recuperado.hidden = true;
      atualizarContagens();
      if (anuncio) anuncio.textContent = "Mudanças não salvas descartadas.";
      (marcarTodos || form.querySelector("[data-acrescentar]")).focus();
    });
  }

  recuperar();
  atualizarContagens();
  gravarRascunho();
})();
