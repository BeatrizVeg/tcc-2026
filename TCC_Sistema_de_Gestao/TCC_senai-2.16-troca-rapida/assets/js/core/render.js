    /* ================================================================
       RENDER
       ================================================================ */

    // Guarda a última página desenhada: a animação de entrada
    // acontece SÓ quando o usuário troca de tela — quando o render
    // é só para atualizar filtros/busca, nada re-anima (fluidez).
    let paginaDesenhada = null;

    function render() {

      const k =
        document.activeElement?.dataset?.k;

      const pagina =
        S.page === "login"
          ? login()
          : S.page === "register"
            ? register()
            : S.page === "esqueci"
              ? esqueci()
              : S.page === "aguardando"
                ? aguardando()
                : layout(
                  views[S.page]
                    ? views[S.page]()
                    : views.home()
                );

      const app = $("#app");

      app.innerHTML = pagina;

      if (paginaDesenhada !== S.page) {

        const raiz =
          app.firstElementChild;

        if (raiz) {
          raiz.classList.add("entra");
        }

        paginaDesenhada = S.page;

      }

      if (
        window.lucide &&
        typeof lucide.createIcons ===
        "function"
      ) {
        lucide.createIcons();
      }

      if (k) {

        const el = $(
          `[data-k="${k}"]`
        );

        if (el) {

          el.focus();

          try {
            el.setSelectionRange(
              el.value.length,
              el.value.length
            );
          } catch { }

        }
      }
    }
