/* SAR — idade e responsável legal no formulário do cadastro (RF-105, RNF-803, DD-126). Sem script inline (DD-09).
 * Calcula a idade assim que a data de nascimento é preenchida e a mostra no rótulo. No novo cadastro, com o
 * paciente menor de idade (menos de 18 anos), anuncia que o primeiro contato é o responsável legal e marca o
 * primeiro bloco de contato com a etiqueta. Quem decide é o servidor: na ficha, o aviso vem dele.
 */
(function () {
  "use strict";

  const MAIORIDADE = 18;
  const rotulo = document.querySelector("[data-idade]");
  if (!rotulo) return;
  const formulario = rotulo.closest("form");
  const aviso = document.querySelector("[data-aviso-menor]");
  const lista = document.querySelector("[data-lista-contatos]");

  function idade() {
    // Pelo name: o calendário (DD-108) deixa o campo visível com o id "nascimento" e põe o valor ISO num campo
    // escondido com o name; elements.nascimento juntaria os dois numa lista.
    const campo = formulario.querySelector('input[name="nascimento"]');
    const valor = campo ? campo.value : "";
    const partes = /^(\d{4})-(\d{2})-(\d{2})$/.exec(valor);
    if (!partes) return null;
    const [ano, mes, dia] = partes.slice(1).map(Number);
    const hoje = new Date();
    let anos = hoje.getFullYear() - ano;
    if (hoje.getMonth() + 1 < mes || (hoje.getMonth() + 1 === mes && hoje.getDate() < dia)) anos -= 1;
    return anos >= 0 ? anos : null;
  }

  function marcarResponsavel(menor) {
    if (!lista) return;
    lista.querySelectorAll("[data-etiqueta-responsavel]").forEach((e) => e.remove());
    lista.querySelectorAll("[data-responsavel]").forEach((b) => b.removeAttribute("data-responsavel"));
    // Bloco vazio não é gravado: o responsável é o primeiro contato com nome; sem nenhum, o primeiro bloco.
    const blocos = [...lista.querySelectorAll("[data-contato]")];
    const primeiro = blocos.find((b) => b.querySelector('input[name$="-nome"]')?.value.trim()) || blocos[0];
    if (!menor || !primeiro) return;
    // A aba de fichário, como na ficha (DD-126): o estado vem do atributo no bloco.
    const aba = document.createElement("span");
    aba.className = "aba-responsavel";
    aba.dataset.etiquetaResponsavel = "";
    aba.textContent = "Responsável legal";
    primeiro.dataset.responsavel = "";
    primeiro.prepend(aba);
  }

  function atualizar() {
    const anos = idade();
    rotulo.hidden = anos === null;
    rotulo.textContent = anos === null ? "" : ` · ${anos} ${anos === 1 ? "ano" : "anos"}`;
    const menor = anos !== null && anos < MAIORIDADE;
    if (aviso) {
      aviso.hidden = !menor;
      const temContato = Boolean(lista && lista.querySelector("[data-contato]"));
      aviso.replaceChildren();
      if (menor) {
        const destaque = document.createElement("strong");
        destaque.textContent = `Paciente menor de idade (${anos} ${anos === 1 ? "ano" : "anos"}).`;
        aviso.append(destaque, temContato ? " O primeiro contato é o responsável legal."
          : " Cadastre o responsável legal como primeiro contato.");
      }
    }
    marcarResponsavel(menor);
  }

  formulario.addEventListener("input", atualizar);
  formulario.addEventListener("change", atualizar);
  if (lista) new MutationObserver(atualizar).observe(lista, { childList: true });
  atualizar();
})();
