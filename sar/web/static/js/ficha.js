/* SAR — abas da ficha do paciente (DD-134). Sem script nem estilo inline (DD-09).
 * As abas são links para as partes da página e funcionam sem script. Aqui, só marcar com aria-current a parte que está
 * à vista enquanto a pessoa rola, e trazer a aba marcada para dentro da faixa quando ela rola de lado (telas estreitas).
 */
(function () {
  "use strict";

  document.addEventListener("DOMContentLoaded", () => {
    const abas = document.querySelector("[data-abas-ficha]");
    if (!abas) return;
    const links = Array.from(abas.querySelectorAll('a[href^="#"]'));
    const partes = links.map((a) => document.getElementById(a.getAttribute("href").slice(1))).filter(Boolean);
    if (!partes.length) return;

    function marcar(parte) {
      links.forEach((a) => {
        const atual = a.getAttribute("href") === `#${parte.id}`;
        if (atual) a.setAttribute("aria-current", "location"); else a.removeAttribute("aria-current");
        if (atual && abas.scrollWidth > abas.clientWidth) a.scrollIntoView({ block: "nearest", inline: "nearest" });
      });
    }

    // A parte atual é a última cujo topo já passou da linha logo abaixo das abas presas; no fim da página, a última.
    let pendente = false;
    function atualizar() {
      pendente = false;
      const linha = abas.getBoundingClientRect().bottom + 24;
      let atual = partes[0];
      partes.forEach((p) => { if (p.getBoundingClientRect().top <= linha) atual = p; });
      if (window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - 2) atual = partes[partes.length - 1];
      marcar(atual);
    }
    window.addEventListener("scroll", () => {
      if (!pendente) { pendente = true; window.requestAnimationFrame(atualizar); }
    }, { passive: true });
    atualizar();
  });
})();
