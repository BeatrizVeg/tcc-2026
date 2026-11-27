    /* ================================================================
       INPUTS
       ================================================================ */

    /* FLUIDEZ — debounce do re-render por digitação: reconstruir a
       página inteira a CADA tecla travava a digitação em telas com
       muitas reservas/salas. O valor (S.f[k]) continua sendo guardado
       NA HORA — só o redesenho espera a pessoa parar de digitar.
       Campos de escolha rápida (select, date, time, checkbox) seguem
       imediatos, porque a resposta deles já é um "clique". */
    let tempoRender = null;

    const agendarRender = () => {
      clearTimeout(tempoRender);
      tempoRender = setTimeout(render, 150);
    };

    const ehDigitacao = (el) =>
      el.tagName === "TEXTAREA" ||
      (
        el.tagName === "INPUT" &&
        ["text", "search", "email", "password", "tel", "number", "url"].includes(el.type)
      );

    document.addEventListener(
      "input",
      (e) => {

        const el =
          e.target;

        /* Máscaras de CPF e telefone: enquanto a pessoa digita, o
           campo já fica no formato certo (e só aceita números). */
        const mascara =
          el.dataset.mask;

        if (mascara === "cpf" || mascara === "tel") {

          el.value =
            mascara === "cpf"
              ? mascararCPF(el.value)
              : mascararTel(el.value);

          if (el.dataset.k) {
            S.f[el.dataset.k] =
              el.value;
          }

          return;

        }

        const k =
          el.dataset.k;

        if (!k) return;

        S.f[k] =
          el.value;

        if (
          el.dataset.r
        ) {
          ehDigitacao(el)
            ? agendarRender()
            : render();
        }

      }
    );

    /* FLUIDEZ/CORREÇÃO: alguns navegadores (Edge antigo, webviews) só
       disparam "change" ao trocar select ou data — e os filtros das
       telas escutavam só "input", parecendo mortos (o mesmo defeito
       que o painel do admin tinha no Gantt). Ouvimos os dois eventos:
       quem dispara ambos grava o mesmo valor duas vezes, sem efeito. */
    document.addEventListener(
      "change",
      (e) => {

        const el =
          e.target;

        if (!el || !el.dataset || !el.dataset.k) return;
        if (el.tagName !== "SELECT" && el.type !== "date") return;

        S.f[el.dataset.k] =
          el.value;

        if (
          el.dataset.r
        ) {
          render();
        }

      }
    );
