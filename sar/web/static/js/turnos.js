/* SAR — quadros de presentes e faltantes da tela inicial (DD-76). Sem script nem estilo inline (DD-09).
 * Quem decide é o servidor: cada cartão tem um formulário com o botão "Mover", que o htmx envia e que devolve o
 * painel atualizado. Este script só leva o arraste e o clique no cartão até esse mesmo botão, devolve o foco ao
 * cartão movido, copia a mensagem para a região que o leitor de tela anuncia e filtra os cartões pela busca de cada
 * sessão. Sem ele, o botão continua valendo.
 */
(function () {
  "use strict";

  let arrastado = null;

  function botaoDo(cartao) {
    return cartao.querySelector('[data-acao="mover"]');
  }

  function mover(cartao, destino) {
    if (!cartao || cartao.closest("[data-travado]")) return;
    const atual = cartao.dataset.situacao === "faltante" ? "faltantes" : "presentes";
    const botao = botaoDo(cartao);
    if (atual === destino || !botao) return;
    botao.click();
  }

  // Com o mouse, clicar em qualquer parte do cartão move; os botões e links dentro dele seguem o próprio caminho.
  document.addEventListener("click", (e) => {
    if (e.target.closest("button, a, input, label, summary")) return;
    const cartao = e.target.closest(".cartao-paciente[data-paciente]");
    if (!cartao) return;
    mover(cartao, cartao.dataset.situacao === "faltante" ? "presentes" : "faltantes");
  });

  document.addEventListener("dragstart", (e) => {
    const cartao = e.target.closest && e.target.closest(".cartao-paciente[data-paciente]");
    if (!cartao || cartao.closest("[data-travado]")) {
      if (cartao) e.preventDefault();
      return;
    }
    arrastado = cartao;
    cartao.dataset.arrastando = "true";
    if (e.dataTransfer) {
      e.dataTransfer.effectAllowed = "move";
      e.dataTransfer.setData("text/plain", cartao.dataset.paciente);
    }
  });

  document.addEventListener("dragend", () => {
    if (arrastado) delete arrastado.dataset.arrastando;
    document.querySelectorAll("[data-zona][data-sobre]").forEach((z) => delete z.dataset.sobre);
    arrastado = null;
  });

  function zonaDa(e) {
    const zona = e.target.closest && e.target.closest("[data-zona]");
    // Só vale soltar na mesma sessão de onde o cartão saiu.
    return zona && arrastado && zona.closest("[data-sessao]") === arrastado.closest("[data-sessao]") ? zona : null;
  }

  document.addEventListener("dragover", (e) => {
    const zona = zonaDa(e);
    if (!zona) return;
    e.preventDefault();
    zona.dataset.sobre = "true";
  });

  document.addEventListener("dragleave", (e) => {
    const zona = e.target.closest && e.target.closest("[data-zona]");
    if (zona && !zona.contains(e.relatedTarget)) delete zona.dataset.sobre;
  });

  document.addEventListener("drop", (e) => {
    const zona = zonaDa(e);
    if (!zona) return;
    e.preventDefault();
    delete zona.dataset.sobre;
    mover(arrastado, zona.dataset.zona);
  });

  // Busca em cada sessão (DD-132): esconde os cartões que não batem, pelo nome (contido, sem caixa nem acento) ou pelo
  // começo do prontuário. Só na tela; o texto de cada sessão fica guardado aqui e volta depois de cada troca do painel
  // (a atualização de cada minuto e o mover trocam tudo).
  const buscas = new Map();
  const normalizar = (texto) => texto.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().trim();

  function filtrar(campo) {
    const sessao = campo.closest("[data-sessao]");
    if (!sessao) return;
    const termo = normalizar(campo.value);
    sessao.querySelectorAll(".cartao-paciente").forEach((cartao) => {
      const nome = normalizar(cartao.querySelector("[data-nome]").textContent);
      const prontuario = normalizar(cartao.dataset.prontuario || "");
      cartao.hidden = termo !== "" && !nome.includes(termo) && !prontuario.startsWith(termo);
    });
    sessao.querySelectorAll(".quadro").forEach((quadro) => {
      const aviso = quadro.querySelector("[data-sem-resultado]");
      if (aviso) aviso.hidden = quadro.querySelector(".cartao-paciente:not([hidden])") !== null;
    });
  }

  document.addEventListener("input", (e) => {
    const campo = e.target;
    if (!campo.matches || !campo.matches("[data-busca-sessao]")) return;
    buscas.set(campo.dataset.buscaSessao, campo.value);
    filtrar(campo);
  });

  function reaplicarBuscas() {
    document.querySelectorAll("[data-busca-sessao]").forEach((campo) => {
      const texto = buscas.get(campo.dataset.buscaSessao);
      if (texto) { campo.value = texto; filtrar(campo); }
    });
  }

  // A atualização de cada minuto troca o painel inteiro: enquanto alguém digita na busca, escolhe uma ausência ou
  // escreve o motivo, ela espera o minuto seguinte, para não apagar o que está sendo feito.
  function emUso(painel) {
    const ativo = document.activeElement;
    const digitando = ativo && painel.contains(ativo) && ativo.matches("input, select, textarea");
    return digitando || painel.querySelector("details[open]") !== null;
  }

  document.addEventListener("htmx:before:request", (e) => {
    const painel = document.getElementById("turnos");
    if (e.target === painel && emUso(painel)) e.preventDefault();
  });

  // Depois de cada troca do painel: foco no cartão movido e a mensagem para o leitor de tela.
  // O bloco de pendências da tela inicial também se atualiza sozinho; a troca dele não mexe no painel.
  document.addEventListener("htmx:after:swap", (e) => {
    if (e.target && e.target.closest && e.target.closest("#pendencias-resumo")) return;
    reaplicarBuscas();
    const alvo = document.querySelector("[data-focar]");
    if (alvo) {
      const botao = document.getElementById(alvo.dataset.focar);
      if (botao) botao.focus();
    }
    const anuncio = document.getElementById("anuncio-turnos");
    const mensagem = document.querySelector("#turnos [data-mensagem]");
    if (anuncio) anuncio.textContent = mensagem ? mensagem.textContent : "";
  });
})();
