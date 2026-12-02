/* SAR — digitalização pelo scanner da rede (DDS §8.5, DD-122). Sem script nem estilo inline (DD-09).
 * 1. "Procurar" pede ao servidor a busca na rede e troca só as opções de scanner.
 * 2. Na primeira escolha de um aparelho novo, grava o apelido e passa a usar o id dele.
 * 3. Abre a ingestão (id e token de uso único) e pede ao servidor a digitalização; o servidor aciona o scanner e
 *    entrega as páginas à ingestão. Enquanto isso, acompanha a ingestão, a cada 2 s, até a conferência ou a recusa.
 * As funções de abrir e acompanhar ficam em window.SARCaptura, para o módulo da câmera (camera.js).
 */
(function () {
  "use strict";

  const INTERVALO = 2000;
  const FALHOU = "Não foi possível digitalizar. Clique em Digitalizar de novo.";

  async function abrir(form, extra) {
    const dados = new FormData(form);
    Object.entries(extra || {}).forEach(([chave, valor]) => dados.set(chave, valor));
    const resposta = await fetch(form.action, { method: "POST", body: dados, credentials: "same-origin" });
    const corpo = await resposta.json().catch(() => ({}));
    if (!resposta.ok) throw new Error(corpo.erro || "Não foi possível começar a digitalização.");
    return corpo;
  }

  function acompanhar(regiao, url) {
    let parado = false;
    async function atualizar() {
      if (parado) return;
      const resposta = await fetch(url, { headers: { "X-SAR-Automatica": "1" }, credentials: "same-origin" });
      if (parado) return; // desistiu enquanto a resposta vinha
      if (resposta.ok) {
        regiao.innerHTML = await resposta.text();
        ligarCancelar(regiao);
        if (regiao.querySelector("[data-final]")) {
          parado = true;
          return;
        }
      }
      setTimeout(atualizar, INTERVALO);
    }
    atualizar();
    return () => {
      parado = true;
    };
  }

  function ligarCancelar(regiao) {
    const form = regiao.querySelector("form[data-cancelar]");
    if (!form || form.dataset.ligado) return;
    form.dataset.ligado = "1";
    form.addEventListener("submit", async (evento) => {
      evento.preventDefault();
      const resposta = await fetch(form.action, { method: "POST", credentials: "same-origin" });
      if (resposta.ok) regiao.innerHTML = await resposta.text();
    });
  }

  async function enviar(url, dados) {
    const resposta = await fetch(url, { method: "POST", body: dados, credentials: "same-origin" });
    const corpo = await resposta.json().catch(() => ({}));
    if (!resposta.ok) throw new Error(corpo.erro || FALHOU);
    return corpo;
  }

  window.SARCaptura = { abrir, acompanhar };

  const form = document.getElementById("captura");
  if (!form || !form.dataset.procurar) return;
  const mensagem = form.querySelector("[data-mensagem]");
  const botao = form.querySelector("[data-digitalizar]");
  const opcoes = form.querySelector("[data-opcoes]");
  const procurar = form.querySelector("[data-procurar]");
  const busca = form.querySelector("[data-busca]");
  const blocoApelido = form.querySelector("[data-apelido]");
  const apelido = blocoApelido.querySelector("input");
  const regiao = document.getElementById("situacao");
  let parar = null;

  const escolhido = () => form.querySelector("input[name=scanner]:checked");

  function mostrarApelido() {
    const atual = escolhido();
    const novo = Boolean(atual && atual.hasAttribute("data-novo"));
    blocoApelido.hidden = !novo;
    apelido.disabled = !novo;
  }

  opcoes.addEventListener("change", mostrarApelido);
  mostrarApelido();

  procurar.addEventListener("click", async () => {
    procurar.disabled = true;
    procurar.textContent = "Procurando…";
    busca.textContent = "Procurando scanners na rede da recepção. Leva uns 10 segundos.";
    const dados = new FormData();
    const atual = escolhido();
    if (atual) dados.set("scanner", atual.value);
    try {
      const resposta = await fetch(form.dataset.procurar, { method: "POST", body: dados, credentials: "same-origin" });
      if (!resposta.ok) throw new Error();
      opcoes.innerHTML = await resposta.text();
      busca.textContent = "";
    } catch {
      busca.textContent = "Não foi possível procurar. Tente de novo.";
    } finally {
      procurar.disabled = false;
      procurar.textContent = "Procurar de novo";
      mostrarApelido();
    }
  });

  // Depois de gravado o apelido, a opção passa a ser a do scanner conhecido.
  function virarConhecido(opcao, gravado) {
    opcao.value = String(gravado.id);
    opcao.removeAttribute("data-novo");
    const rotulo = opcao.closest("label");
    const nome = rotulo.querySelector("strong");
    const modelo = nome.textContent;
    nome.textContent = gravado.apelido;
    const detalhe = document.createElement("span");
    detalhe.className = "text-sm font-normal text-suave";
    detalhe.textContent = modelo;
    nome.after(" ", detalhe);
    rotulo.querySelectorAll(".etiqueta-n").forEach((e) => e.remove());
    apelido.value = "";
    mostrarApelido();
  }

  form.addEventListener("submit", async (evento) => {
    evento.preventDefault();
    if (!form.reportValidity()) return;
    mensagem.textContent = "";
    botao.disabled = true;
    if (parar) parar();
    regiao.innerHTML = "";
    try {
      const opcao = escolhido();
      if (opcao.hasAttribute("data-novo")) {
        const dados = new FormData();
        dados.set("identidade", opcao.value);
        dados.set("apelido", apelido.value);
        virarConhecido(opcao, await enviar(form.dataset.apelidar, dados));
      }
      const ingestao = await abrir(form);
      parar = acompanhar(regiao, ingestao.situacao);
      const pedido = new FormData();
      pedido.set("scanner", opcao.value);
      pedido.set("papel", form.elements.papel.value);
      pedido.set("token", ingestao.token);
      await enviar(ingestao.digitalizar, pedido);
    } catch (erro) {
      // A ingestão que falhou foi cancelada no servidor; a próxima tentativa abre outra.
      if (parar) parar();
      parar = null;
      regiao.innerHTML = "";
      mensagem.textContent = erro.message;
    } finally {
      botao.disabled = false;
    }
  });
})();
