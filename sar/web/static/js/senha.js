/* SAR — campo de senha (DD-124; ASVS V2.1.8 e V2.1.12). Sem script nem estilo inline (DD-09).
 * O olho mostra e oculta a senha. Na senha nova, o medidor dá a força e marca as exigências cumpridas: 8 caracteres,
 * uma maiúscula e um caractere especial (o que não é letra, número nem espaço), as mesmas do servidor, que é quem
 * decide. Força: cada exigência vale um ponto; as três com 12 caracteres ou mais, "Forte".
 */
(function () {
  "use strict";

  const NOMES = ["", "Fraca", "Razoável", "Boa", "Forte"];
  const MAIUSCULA = /\p{Lu}/u;
  const ESPECIAL = /[^\p{L}\p{N}\s]/u;

  function avaliar(senha) {
    const tamanho = [...senha].length;
    const cumpridas = { tamanho: tamanho >= 8, maiuscula: MAIUSCULA.test(senha), especial: ESPECIAL.test(senha) };
    let nivel = Object.values(cumpridas).filter(Boolean).length;
    if (nivel === 3 && tamanho >= 12) nivel = 4;
    if (senha && nivel === 0) nivel = 1;
    return { cumpridas, nivel: senha ? nivel : 0 };
  }

  document.querySelectorAll("[data-olho-senha]").forEach((botao) => {
    const campo = document.getElementById(botao.getAttribute("aria-controls"));
    if (!campo) return;
    botao.hidden = false;
    botao.addEventListener("click", () => {
      const mostrar = campo.type === "password";
      campo.type = mostrar ? "text" : "password";
      botao.setAttribute("aria-pressed", String(mostrar));
      botao.querySelector("[data-rotulo-olho]").textContent = mostrar ? "Ocultar a senha" : "Mostrar a senha";
      campo.focus();
    });
    // Ao enviar, volta a ser campo de senha: o navegador não guarda a senha à mostra como texto do formulário.
    if (campo.form) campo.form.addEventListener("submit", () => { campo.type = "password"; });
  });

  document.querySelectorAll("[data-medidor]").forEach((medidor) => {
    const campo = document.getElementById(medidor.dataset.medidor);
    if (!campo) return;
    const forca = medidor.querySelector("[data-forca]");
    const barra = medidor.querySelector(".medidor-forca");
    const texto = medidor.querySelector("[data-forca-texto]");
    forca.hidden = false;
    function atualizar() {
      const { cumpridas, nivel } = avaliar(campo.value);
      barra.dataset.nivel = String(nivel);
      texto.textContent = nivel ? `Força: ${NOMES[nivel]}` : "Força";
      medidor.querySelectorAll("[data-exigencia]").forEach((item) => {
        const ok = cumpridas[item.dataset.exigencia];
        item.toggleAttribute("data-ok", ok);
        item.querySelector("[data-situacao-exigencia]").textContent = campo.value ? (ok ? ": cumprida" : ": falta") : "";
      });
    }
    campo.addEventListener("input", atualizar);
    atualizar();
  });
})();
