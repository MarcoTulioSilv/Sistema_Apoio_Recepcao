/* SAR — barra superior (DD-127). Sem script nem estilo inline (DD-09).
 * Os três menus da barra ("Mais", o do usuário e o de três traços) são <details> e funcionam sem script. Aqui, só a
 * conveniência: um aberto por vez, fechar com Esc (o foco volta ao botão) e com o clique fora; a data e a hora em dia a
 * cada minuto; e o número de urgências do item Pendências, relido a cada minuto do mesmo resumo do quadro da tela
 * inicial, com a marca de requisição automática, que não renova a sessão (DD-57). A busca rápida abre com "/" (DD-134).
 */
(function () {
  "use strict";

  const DIAS = ["Domingo", "Segunda", "Terça", "Quarta", "Quinta", "Sexta", "Sábado"];
  const MINUTO = 60000;

  function partes(agora) {
    const f = new Intl.DateTimeFormat("pt-BR", {
      timeZone: "America/Sao_Paulo", weekday: "short", day: "2-digit", month: "2-digit", year: "numeric",
      hour: "2-digit", minute: "2-digit", hourCycle: "h23",
    });
    const p = {};
    f.formatToParts(agora).forEach((x) => { p[x.type] = x.value; });
    // O dia da semana por extenso vem da data da clínica, não do nome curto do navegador.
    const local = new Date(Date.UTC(Number(p.year), Number(p.month) - 1, Number(p.day)));
    return { dia: DIAS[local.getUTCDay()], ...p };
  }

  function atualizarRelogio(relogio) {
    const p = partes(new Date());
    const longo = relogio.querySelector("[data-longo]");
    const curto = relogio.querySelector("[data-curto]");
    if (longo) longo.textContent = `${p.dia}, ${p.day}/${p.month}/${p.year}, ${p.hour}:${p.minute}`;
    if (curto) curto.textContent = `${p.day}/${p.month}, ${p.hour}:${p.minute}`;
  }

  function atualizarUrgencias(contadores) {
    fetch("/pendencias/resumo", { headers: { "X-SAR-Automatica": "1" }, credentials: "same-origin" })
      .then((r) => (r.ok && !r.redirected ? r.text() : null))
      .then((html) => {
        if (html === null) return;
        const doc = new DOMParser().parseFromString(html, "text/html");
        const numero = doc.querySelector('[data-contagem="U"] .numero');
        if (!numero) return;
        const qtd = Number(numero.textContent.trim()) || 0;
        contadores.forEach((c) => {
          c.querySelector("[data-numero]").textContent = String(qtd);
          c.hidden = qtd === 0;
        });
      })
      .catch(() => { /* sem rede: fica o número que veio com a página */ });
  }

  document.addEventListener("DOMContentLoaded", () => {
    const menus = Array.from(document.querySelectorAll("details[data-suspenso]"));

    menus.forEach((menu) => {
      menu.addEventListener("toggle", () => {
        if (menu.open) menus.forEach((outro) => { if (outro !== menu) outro.open = false; });
      });
    });

    // Busca rápida (DD-134): ao abrir, o foco vai para o campo; a tecla "/" abre de qualquer tela, fora de um campo.
    const busca = document.querySelector('details[data-menu="busca"]');
    if (busca) {
      const campo = busca.querySelector("[data-busca-rapida]");
      busca.addEventListener("toggle", () => { if (busca.open && campo) campo.focus(); });
      document.addEventListener("keydown", (e) => {
        if (e.key !== "/" || e.ctrlKey || e.metaKey || e.altKey || e.defaultPrevented) return;
        const alvo = e.target;
        if (alvo instanceof Element && alvo.closest("input, textarea, select, [contenteditable], dialog[open]")) return;
        e.preventDefault();
        busca.open = true;
        if (campo) campo.focus();
      });
    }

    document.addEventListener("keydown", (e) => {
      if (e.key !== "Escape") return;
      const aberto = menus.find((m) => m.open);
      if (!aberto) return;
      aberto.open = false;
      aberto.querySelector("summary").focus();
    });

    document.addEventListener("click", (e) => {
      menus.forEach((m) => { if (m.open && !m.contains(e.target)) m.open = false; });
    });

    const relogio = document.querySelector("[data-relogio]");
    if (relogio) {
      // Acerta no virar do minuto e segue de minuto em minuto.
      window.setTimeout(() => {
        atualizarRelogio(relogio);
        window.setInterval(() => atualizarRelogio(relogio), MINUTO);
      }, MINUTO - (Date.now() % MINUTO));
    }

    // Sair apaga os rascunhos que as telas guardam nesta aba (sar.*, como o das escalas, DD-130).
    const sair = document.querySelector("form[data-sair]");
    if (sair) {
      sair.addEventListener("submit", () => {
        document.dispatchEvent(new CustomEvent("sar:sair"));
        try {
          Object.keys(window.sessionStorage).filter((k) => k.startsWith("sar.")).forEach((k) => window.sessionStorage.removeItem(k));
        } catch (e) { /* sem armazenamento: nada a apagar */ }
      });
    }

    const contadores = Array.from(document.querySelectorAll("[data-urgencias]"));
    if (contadores.length) window.setInterval(() => atualizarUrgencias(contadores), MINUTO);
  });
})();
