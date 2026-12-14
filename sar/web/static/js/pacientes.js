/* SAR — lista de pacientes: voltar onde parou (DD-134). Sem script nem estilo inline (DD-09).
 * Ao sair da lista, guarda nesta aba (sessionStorage) o texto da busca, a ordem, quantas linhas estavam carregadas e a
 * rolagem. Ao voltar pela barra, pela trilha ou pelo "Voltar", a lista vem como estava. Fica só nesta aba e o Sair
 * apaga (menu.js). Busca enviada pelo formulário (a tela que já chega filtrada) não é desfeita: só a abertura simples.
 */
(function () {
  "use strict";

  const CHAVE = "sar.pacientes.lista";

  function ler() {
    try { return JSON.parse(window.sessionStorage.getItem(CHAVE) || "null"); } catch (e) { return null; }
  }

  let saindo = false;  // o Sair apaga o que as telas guardam; a lista não grava de novo na saída

  function guardar() {
    if (saindo) return;
    const termo = document.getElementById("termo");
    const ordem = document.getElementById("ordem");
    const linhas = document.querySelectorAll("#linhas tr[data-paciente]").length;
    try {
      window.sessionStorage.setItem(CHAVE, JSON.stringify({
        termo: termo ? termo.value : "", ordem: ordem ? ordem.value : "nome", linhas, rolagem: window.scrollY,
      }));
    } catch (e) { /* sem armazenamento: a lista volta do começo */ }
  }

  function restaurar(estado) {
    const termo = document.getElementById("termo");
    const tabela = document.getElementById("tabela-pacientes");
    const form = document.getElementById("busca");
    if (!termo || !tabela || !form) return;
    const simples = !estado.termo && estado.ordem === "nome" && estado.linhas <= 30;
    if (simples) { window.scrollTo(0, estado.rolagem || 0); return; }
    termo.value = estado.termo || "";
    const dados = new FormData();
    dados.append("termo", termo.value);
    const url = `/pacientes/tabela?ordem=${encodeURIComponent(estado.ordem || "nome")}&ate=${Number(estado.linhas) || 30}`;
    fetch(url, { method: "POST", body: dados, credentials: "same-origin" })
      .then((r) => (r.ok && !r.redirected ? r.text() : null))
      .then((html) => {
        if (html === null) return;
        const molde = document.createElement("template");
        molde.innerHTML = html.trim();
        const nova = molde.content.firstElementChild;
        if (!nova) return;
        tabela.replaceWith(nova);
        if (window.htmx) window.htmx.process(nova);
        window.scrollTo(0, estado.rolagem || 0);
      })
      .catch(() => { /* sem rede: fica a lista do começo */ });
  }

  document.addEventListener("DOMContentLoaded", () => {
    if (!document.getElementById("busca")) return;
    if ("scrollRestoration" in window.history) window.history.scrollRestoration = "manual";
    const estado = ler();
    if (estado && document.querySelector("form[data-restaurar]")) restaurar(estado);
    document.addEventListener("sar:sair", () => { saindo = true; });
    window.addEventListener("pagehide", guardar);
  });
})();
