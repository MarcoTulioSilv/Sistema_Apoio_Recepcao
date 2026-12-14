/* SAR — lista de relatórios: "Marcar todos" e "Desmarcar todos" na caixa de seleção dos dados de cadastro (DD-109).
 * Sem script nem estilo inline (DD-09). Sem este script, os atalhos ficam escondidos e cada caixa se marca à mão.
 */
(function () {
  "use strict";

  document.querySelectorAll("[data-cadastrais]").forEach((form) => {
    const atalhos = form.querySelector("[data-atalhos-selecao]");
    if (!atalhos) return;
    atalhos.hidden = false;
    atalhos.addEventListener("click", (evento) => {
      const botao = evento.target.closest("[data-marcar]");
      if (!botao) return;
      const marcar = botao.dataset.marcar === "todos";
      form.querySelectorAll('input[name="incluir"]').forEach((caixa) => { caixa.checked = marcar; });
    });
  });
})();

/* Painel de indicadores (RF-923, DD-133): um clique em qualquer ponto do cartão de gráfico abre e fecha a tabela dele
 * (o "Ver tabela" continua valendo sem script); o cartão das ausências abre o detalhe num pop-up (<dialog> modal: Esc
 * fecha, o resto da tela fica inerte), e o foco volta ao botão que o abriu.
 */
(function () {
  "use strict";

  const painel = document.querySelector(".painel-indicadores");
  if (!painel) return;
  const interativo = "a, button, summary, input, select, label, table, dialog";

  painel.addEventListener("click", (evento) => {
    const alvo = evento.target;
    const abre = alvo.closest("[data-abrir-dialogo], [data-abre-dialogo]");
    if (abre && !alvo.closest("dialog")) {
      const dialogo = document.getElementById(abre.dataset.abrirDialogo || abre.dataset.abreDialogo);
      if (dialogo && !dialogo.open) {
        dialogo.showModal();
      }
      return;
    }
    if (alvo.closest("[data-fechar-dialogo]")) {
      alvo.closest("dialog").close();
      return;
    }
    if (alvo.closest(interativo)) return;
    const cartao = alvo.closest(".cartao-grafico");
    const tabela = cartao && cartao.querySelector(":scope > .tabela-grafico");
    if (tabela) tabela.open = !tabela.open;
  });

  painel.querySelectorAll("dialog").forEach((dialogo) => {
    dialogo.addEventListener("close", () => {
      const botao = painel.querySelector(`[data-abrir-dialogo="${dialogo.id}"]`);
      if (botao) botao.focus();
    });
  });
})();
