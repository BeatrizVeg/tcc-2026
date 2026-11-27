    /* ================================================================
       CARGA INICIAL
       ================================================================ */

    // Aviso mostrado na TELA DE LOGIN quando a pessoa não está com a
    // conta ativa — é assim que quem foi DESATIVADO pelo administrador
    // (ou teve o cadastro recusado) fica sabendo ao abrir o sistema.
    const AVISOS_SESSAO = {
      desativada: "Sua conta foi desativada pelo administrador. Fale com o administrador da escola para saber mais.",
      recusado: "Seu cadastro foi recusado pelo administrador. Fale com a coordenação da escola se tiver dúvidas.",
      pendente: "A sua conta ainda está aguardando a aprovação do administrador."
    };

    async function load() {

      let sessaoInativa = null;

      try {

        // Tudo em UMA chamada (perfil, salas, reservas, solicitações e
        // notificações) — em vez de 5 chamadas separadas, a página
        // abre bem mais rápido.
        const dados = await api.inicio();

        Object.assign(S, {
          user: dados.perfil,
          rooms: dados.salas,
          reservations: dados.reservas,
          requests: dados.solicitacoes,
          notifications: dados.notificacoes
        });

        // Conta desativada / cadastro recusado / pendente: o servidor
        // diz o motivo em sessaoInativa (guardamos para avisar no login).
        sessaoInativa = dados.sessaoInativa || null;

        // Preenche os campos do perfil com os dados do usuário assim
        // que o sistema carrega (a tela "Meu Perfil" nasce preenchida).
        preencherPerfil();

      } catch (err) {

        console.error(
          "Falha ao carregar dados:",
          err
        );

      }

      const fileName =
        window.location.pathname.split("/").pop() || "index.html";

      const pageByFile = {
        "index.html": "login",
        "cadastro.html": "register",
        "esqueci_senha.html": "esqueci",
        "aguardando.html": "aguardando",
        "home.html": "home",
        "minhas_reservas.html": "reservations",
        "detalhes_reserva.html": "reservation",
        "salas.html": "rooms",
        "detalhes_sala.html": "room",
        "nova_reserva.html": "new",
        "solicitacoes.html": "requests",
        "minhas_turmas.html": "myturmas",
        "perfil.html": "profile",
        "notificacoes.html": "notifications"
      };

      S.page = pageByFile[fileName] || "home";

      // Telas que funcionam SEM conta (as demais precisam de login).
      const telasPublicas = ["login", "register", "esqueci", "aguardando"];

      // Sem sessão válida (não logou, foi desativado ou o cadastro foi
      // recusado): volta para o login — que mostra o motivo, quando
      // houver, pelo aviso abaixo.
      if (!telasPublicas.includes(S.page) && !S.user) {
        window.location.replace(href("login"));
        return;
      }

      // O aviso de conta desativada/recusada/pendente aparece na TELA
      // DE LOGIN: é aqui que a pessoa fica sabendo por que não entra.
      if (S.page === "login" && sessaoInativa) {
        S.ui.msg = ["err", AVISOS_SESSAO[sessaoInativa] || AVISOS_SESSAO.desativada];
      }

      const params = new URLSearchParams(window.location.search);

      if (params.has("id")) {
        const id = params.get("id");
        S.sel.reservation = find(S.reservations, id);
        S.sel.room = find(S.rooms, id);
      }

      if (params.has("sala")) {
        S.ui.sala = find(S.rooms, params.get("sala"));
        if (S.ui.sala) {
          S.ui.bloco = S.ui.sala.bloco;
        }
      }

      if (params.has("data")) {
        // Só aceita a data da URL se for hoje ou futura;
        // dias/meses/anos anteriores são descartados.
        const dataUrl = params.get("data");
        if (!dataEhPassada(dataUrl)) {
          S.f.data = dataUrl;
        }
      }

      // Tela de espera: id do cadastro novo que está sendo acompanhado
      if (params.has("cad")) {
        S.ui.cadAguardando = params.get("cad");
      }

      render();

      // NOTIFICAÇÕES AO VIVO: de 15 em 15 segundos buscamos de novo as
      // notificações do usuário. É assim que o aviso de NOVA TURMA (e
      // demais mensagens do administrador) chega na hora, sem precisar
      // sair e entrar de novo na conta. A tela só é redesenhada na
      // Home e em Notificações para não interromper quem digita.
      if (S.user) {
        // TURMAS PRÉ-CARREGADAS (fluidez): as turmas do docente chegam
        // JUNTAS com a carga inicial, em paralelo com as notificações —
        // assim a tela "Minhas turmas" abre na hora, sem "Carregando…"
        // na frente (e sem uma chamada extra toda vez que abre).
        api.minhasTurmas().then((ts) => {
          S.myTurmas = Array.isArray(ts) ? ts : [];
          if (S.page === "myturmas") render();
        }).catch(() => { /* sem problema: a tela busca ao abrir */ });

        // AVISO AO ENTRAR: busca as notificações JÁ NA ENTRADA (não
        // espera o primeiro ciclo de 15s) e, se existirem não lidas,
        // mostra o aviso flutuante na hora. O sino do topo também
        // mostra o número de não lidas.
        api.notificacoes().then((ns) => {
          S.notifications = Array.isArray(ns) ? ns : [];
          const naoLidas = S.notifications.filter((n) => !n.lida).length;
          if (naoLidas > 0) {
            toastProf(
              "Notificações",
              naoLidas === 1
                ? "Você tem 1 notificação não lida. Toque no sino no topo da tela para ler."
                : `Você tem ${naoLidas} notificações não lidas. Toque no sino no topo da tela para ler.`);
            if (S.page === "home" || S.page === "notifications") render();
          }
        }).catch(() => { /* sem problema: o ciclo de 15s tenta de novo */ });

        setInterval(async () => {
          // FLUIDEZ: aba oculta ou minimizada não consulta o servidor —
          // economiza o banco (e a rede) para quem está usando de
          // verdade; ao voltar para a aba o próximo ciclo busca de novo.
          if (document.hidden) return;
          try {
            const ns = await api.notificacoes();
            if (JSON.stringify(ns) !== JSON.stringify(S.notifications)) {
              S.notifications = ns;
              if (S.page === "home" || S.page === "notifications")
                render();
            }
          } catch (err) { /* silencioso: tenta de novo no próximo ciclo */ }
        }, 15000);
      }

      // Tela de espera do cadastro: começa a verificar a aprovação
      // (uma vez agora, e de novo a cada 5 segundos, em iniciarAguardando).
      if (S.page === "aguardando" && typeof iniciarAguardando === "function") {
        iniciarAguardando();
      }
    }
