/* SAR — tela de Escalas (DD-140). Sem script nem estilo inline (DD-09).
 * - Janela do paciente: o nome (num cartão de turno, na faixa "sem escala" ou nos achados da busca) é um link para a
 *   própria tela com a janela aberta; com script, o conteúdo vem do servidor e abre por cima da tela (<dialog>), sem
 *   recarregar a página nem perder a rolagem dos cartões. Esc e o "Fechar" fecham.
 * - Busca geral: os achados ficam numa lista abaixo do campo; Esc ou um clique fora a fecham.
 * - Faixa "sem escala": as caixas marcadas vão juntas pelo "Mover para", também as que a busca da faixa escondeu (os
 *   ids ficam guardados aqui, em memória, e voltam ao formulário no envio). A data de "a partir de" vale também para
 *   a escolha de cada linha.
 * O servidor decide tudo; sem script, os links abrem a tela com a janela e os formulários enviam do jeito comum.
 */
(function () {
  "use strict";

  const janela = document.getElementById("janela-paciente");
  const conteudo = janela && janela.querySelector("[data-conteudo-janela]");
  let quemAbriu = null;

  // ------------------------------------------------------------------ janela do paciente
  // Abre como modal. Aberta sem ser modal (vinda do servidor), tira o "open" sem fechar, que esvaziaria o conteúdo.
  // Com o pedido de autorização, o foco vai direto ao motivo.
  function mostrar() {
    if (janela.open) janela.removeAttribute("open");
    janela.showModal();
    const motivo = janela.querySelector('input[name="motivo"]');
    if (motivo) motivo.focus();
  }

  function abrir(link) {
    quemAbriu = link;
    fetch(link.dataset.janela, { credentials: "same-origin" })
      .then((r) => (r.ok && !r.redirected ? r.text() : null))
      .then((html) => {
        if (html === null) { window.location.href = link.href; return; }
        conteudo.innerHTML = html;
        conteudo.dispatchEvent(new CustomEvent("sar:conteudo-novo", { bubbles: true }));
        mostrar();
      })
      .catch(() => { window.location.href = link.href; });
  }

  if (janela) {
    document.addEventListener("click", (e) => {
      const link = e.target.closest && e.target.closest("a[data-janela]");
      if (link && !e.ctrlKey && !e.metaKey && !e.shiftKey && e.button === 0) {
        e.preventDefault();
        fecharAchados();
        abrir(link);
        return;
      }
      const fechar = e.target.closest && e.target.closest("[data-fechar]");
      if (fechar && janela.contains(fechar)) {
        e.preventDefault();
        janela.close();
      }
    });
    // Clique no fundo escurecido (fora da caixa) também fecha.
    janela.addEventListener("click", (e) => { if (e.target === janela) janela.close(); });
    janela.addEventListener("close", () => {
      conteudo.innerHTML = "";
      if (quemAbriu && document.contains(quemAbriu)) quemAbriu.focus();
      quemAbriu = null;
      // A tela aberta com a janela (?paciente=) volta ao endereço simples, para recarregar não reabri-la.
      const url = new URL(window.location.href);
      if (url.searchParams.has("paciente")) {
        url.searchParams.delete("paciente");
        window.history.replaceState(null, "", url.toString());
      }
    });
    // Entregue já aberta pelo servidor (sem script ou de volta de um erro): passa a modal, com o foco preso nela.
    if (janela.hasAttribute("data-reabrir")) {
      janela.removeAttribute("data-reabrir");
      mostrar();
    }
  }

  // ------------------------------------------------------------------ busca geral
  const busca = document.getElementById("busca-escalas");
  const achados = document.getElementById("achados-escalas");
  function fecharAchados() { if (achados) achados.innerHTML = ""; }
  if (busca && achados) {
    const semScript = busca.querySelector("[data-sem-script]");
    if (semScript) semScript.hidden = true;  // com script, a lista aparece enquanto se digita
    busca.addEventListener("submit", (e) => { e.preventDefault(); });
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && achados.firstElementChild && !(janela && janela.open)) {
        fecharAchados();
        document.getElementById("termo-escalas").focus();
      }
    });
    document.addEventListener("click", (e) => { if (!busca.contains(e.target)) fecharAchados(); });
  }

  // ------------------------------------------------------------------ faixa "sem escala"
  const mover = document.getElementById("mover-sem");
  const lista = document.getElementById("lista-sem");
  if (mover && lista) {
    const marcados = new Set();
    const contagem = mover.querySelector("[data-marcados]");
    const botao = mover.querySelector("[data-mover]");
    const inicio = () => {
      const campo = mover.querySelector('input[name="inicio"]');  // o calendário põe o valor ISO num campo escondido
      return campo ? campo.value : "";
    };

    function atualizar() {
      const n = marcados.size;
      contagem.textContent = n ? `${n} ${n === 1 ? "marcado" : "marcados"}` : "Nenhum marcado";
      botao.textContent = n ? `Mover ${n}` : "Mover";
      botao.disabled = n === 0;
    }
    // A busca da faixa troca a lista: as caixas dos já marcados voltam marcadas.
    function remarcar() {
      lista.querySelectorAll("input[data-marcar]").forEach((caixa) => { caixa.checked = marcados.has(caixa.value); });
    }
    new MutationObserver(remarcar).observe(lista, { childList: true, subtree: true });

    lista.addEventListener("change", (e) => {
      const caixa = e.target;
      if (!caixa.matches("input[data-marcar]")) return;
      if (caixa.checked) marcados.add(caixa.value); else marcados.delete(caixa.value);
      atualizar();
    });
    // No envio, vão os ids guardados, inclusive os que a busca escondeu; as caixas à vista não repetem.
    mover.addEventListener("submit", () => {
      mover.querySelectorAll("input[data-guardado]").forEach((c) => c.remove());
      lista.querySelectorAll("input[data-marcar]").forEach((caixa) => { caixa.disabled = true; });
      marcados.forEach((id) => {
        const campo = document.createElement("input");
        Object.assign(campo, { type: "hidden", name: "paciente_id", value: id });
        campo.dataset.guardado = "";
        mover.append(campo);
      });
    });
    // A escolha de uma linha usa a mesma data do "a partir de".
    lista.addEventListener("submit", (e) => {
      const linha = e.target.closest && e.target.closest("form.alocar-um");
      const data = inicio();
      if (linha && data) linha.querySelector("[data-inicio-linha]").value = data;
    });
    atualizar();
  }
})();
