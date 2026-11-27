    /* ================================================================
       FORMULÁRIOS
       ================================================================ */

    const forms = {

      login: async () => {

        try {
          await api.login(S.f.email, S.f.senha);
          go("home");
        } catch (e) {
          S.ui.msg = ["err", e.message];
          render();
        }

      },


      cadastro: async () => {

        if (!S.f.nome || !S.f.email || !S.f.usuario || !S.f.senha) {
          S.ui.msg = ["err", "Preencha nome, nome de usuário, e-mail e senha."];
          render();
          return;
        }

        if (!usuarioOk(S.f.usuario)) {
          S.ui.msg = [
            "err",
            "Nome de usuário inválido: use de 3 a 30 caracteres, apenas letras, números, ponto (.), hífen (-) ou underline (_), sem espaços."
          ];
          render();
          return;
        }

        // CPF: a máscara já formata; aqui conferimos os 11 números.
        if (soDigitos(S.f.cpf).length !== 11) {
          S.ui.msg = ["err", "CPF inválido: digite os 11 números do CPF."];
          render();
          return;
        }

        // Telefone: opcional, mas se preenchido precisa de DDD + número.
        const telNums = soDigitos(S.f.tel);
        if (telNums && telNums.length < 10) {
          S.ui.msg = ["err", "Telefone incompleto: informe o DDD + número (10 ou 11 dígitos)."];
          render();
          return;
        }

        // Tipo de usuário: só Docente ou Coordenador.
        if (!S.f.tipo) {
          S.ui.msg = ["err", "Escolha o seu tipo de usuário: Docente ou Coordenador."];
          render();
          return;
        }

        if (S.f.senha !== S.f.conf) {
          S.ui.msg = ["err", "As senhas não coincidem."];
          render();
          return;
        }

        // Senha forte: bloqueia antes de enviar se faltar alguma regra.
        const faltando = senhaFaltando(S.f.senha);
        if (faltando.length) {
          S.ui.msg = ["err", "Senha fraca. Falta: " + faltando.join("; ") + "."];
          render();
          return;
        }

        try {
          const r = await api.cadastro({
            nome: S.f.nome,
            usuario: (S.f.usuario || "").trim(),
            email: S.f.email,
            cpf: S.f.cpf,
            nascimento: S.f.nasc,
            telefone: S.f.tel,
            cargo: S.f.tipo,
            senha: S.f.senha
          });
          // A conta nasce PENDENTE: em vez de ficar na mesma tela, leva
          // o professor para a TELA DE ESPERA, que pergunta ao servidor
          // a cada poucos segundos e avisa na hora em que o administrador
          // aprovar (ou recusar) o cadastro.
          if (r && r.pendente && r.id !== undefined) {
            go("aguardando", { cad: r.id });
            return;
          }

          S.ui.msg = ["ok", "Conta criada! Agora é só fazer login com e-mail ou nome de usuário."];
        } catch (e) {
          S.ui.msg = ["err", e.message];
        }

        render();

      },


      nova: async () => {

        if (
          !S.f.fotoProfessor
        ) {

          S.ui.msg = [
            "err",
            "É obrigatório tirar uma foto do rosto antes de solicitar a reserva."
          ];

          render();

          return;
        }


        if (!S.ui.sala) {

          S.ui.msg = [
            "err",
            "Selecione uma sala antes de continuar."
          ];

          render();

          return;
        }


        /*
          CAPACIDADE: o número de pessoas não pode passar da capacidade
          da sala escolhida. Confere antes de enviar — o servidor também
          cobre, por segurança.
        */
        if (S.f.pes && S.ui.sala.capacidade) {
          if (Number(S.f.pes) > Number(S.ui.sala.capacidade)) {
            S.ui.msg = [
              "err",
              `Confira a quantidade de pessoas: a sala ${S.ui.sala.nome} suporta no máximo ${S.ui.sala.capacidade} pessoas e você indicou ${S.f.pes}.`
            ];
            render();
            return;
          }
        }


        if (!S.f.data) {

          S.ui.msg = [
            "err",
            "Informe a data da reserva."
          ];

          render();

          return;
        }


        /*
          BLOQUEIO DE DATA PASSADA: não aceita dia/mês/ano
          anteriores a hoje. O campo já limita pelo calendário
          (min = hoje), mas aqui garantimos antes de enviar.
        */
        if (dataEhPassada(S.f.data)) {

          S.ui.msg = [
            "err",
            "Não é possível solicitar reserva para uma data anterior a hoje. Escolha hoje ou uma data futura."
          ];

          render();

          return;
        }


        /*
          DATA FINAL (CURSOS DE LONGA DURAÇÃO): campo opcional. Se
          preenchido, não pode ser passada nem vir antes da data de
          início — a mesma regra que o servidor aplica depois.
        */
        if (S.f.dataFim) {

          if (dataEhPassada(S.f.dataFim)) {

            S.ui.msg = [
              "err",
              "A data final não pode ser anterior a hoje."
            ];

            render();

            return;
          }

          if (S.f.dataFim < S.f.data) {

            S.ui.msg = [
              "err",
              "A data final deve ser igual ou posterior à data de início."
            ];

            render();

            return;
          }

        }


        if (
          !S.f.ini ||
          !S.f.fim
        ) {

          // Se a sala não tem NENHUM horário livre no período escolhido,
          // a lista de horários vem vazia — explica o motivo em vez de
          // pedir um campo que não tem o que escolher.
          const oc =
            S.ui.ocupacao &&
              S.ui.sala &&
              String(S.ui.ocupacao.salaId) === String(S.ui.sala.id)
              ? S.ui.ocupacao.dados
              : null;

          const disp = disponibilidadeNaSala(oc, S.f.data, S.f.dataFim);

          S.ui.msg = [
            "err",
            disp.diaInteiro
              ? `A sala ${S.ui.sala.nome} está sem horário livre em ` +
                `${fmtDataBR(disp.diaInteiro.dia)}: ${disp.diaInteiro.rotulo} ` +
                "ocupa a sala o dia inteiro. Escolha outro dia ou outra sala."
              : "Informe o horário inicial e final."
          ];

          render();

          return;
        }


        if (
          S.f.fim <=
          S.f.ini
        ) {

          S.ui.msg = [
            "err",
            "O horário final deve ser depois do inicial."
          ];

          render();

          return;
        }


        /*
          RESERVA DE LONGA DURAÇÃO = CURSO: o nome da turma é
          obrigatório, porque é ele que aparece em "Minhas turmas" e
          na seção Turmas do painel do administrador.
        */
        if (S.f.dataFim && !String(S.f.turma || "").trim()) {

          S.ui.msg = [
            "err",
            "Informe o nome da turma (ou do curso): em reservas de longa " +
            "duração ela aparece em \"Minhas turmas\" e no painel do administrador."
          ];

          render();

          return;
        }


        /*
          OCUPAÇÃO DA SALA: antes de enviar, confere os dias e horários
          que já estão ocupados (mesmas regras do servidor). Assim a
          pessoa descobre o conflito na hora e não perde o formulário
          preenchido com um erro depois do envio.
        */
        const ocupacao =
          S.ui.ocupacao &&
          S.ui.sala &&
          String(S.ui.ocupacao.salaId) === String(S.ui.sala.id)
            ? S.ui.ocupacao.dados
            : null;

        const conflito = conflitoNaSala(
          ocupacao,
          S.f.data,
          S.f.dataFim,
          S.f.ini,
          S.f.fim
        );

        if (conflito) {

          S.ui.msg = ["err", mensagemConflito(conflito)];

          render();

          return;
        }


        /*
          BACKEND:

          POST /reservas

          {
            salaId: S.ui.sala.id,
            data: S.f.data,
            dataFim: S.f.dataFim (opcional — cursos de longa duração),
            ini: S.f.ini,
            fim: S.f.fim,
            turma: S.f.turma,
            fin: S.f.fin,
            pes: S.f.pes,
            obs: S.f.obs,
            fotoProfessor: S.f.fotoProfessor
          }
        */

        try {
          const nova = await api.novaReserva({
            salaId: S.ui.sala.id,
            data: S.f.data,
            dataFim: S.f.dataFim || undefined,
            ini: S.f.ini,
            fim: S.f.fim,
            turma: S.f.turma,
            fin: S.f.fin,
            pes: S.f.pes,
            obs: S.f.obs,
            fotoProfessor: S.f.fotoProfessor
          });
          S.reservations.unshift(nova);
          S.ui.msg = [
            "ok",
            S.f.dataFim
              ? "Solicitação enviada! Ela está em análise e cobre todo o período informado. " +
                `A turma ${String(S.f.turma || "").trim()} já aparece em "Minhas turmas".`
              : "Solicitação enviada! Ela está em análise."
          ];
          // A lista de turmas do docente muda ao reservar um período
          // longo: limpa o cache da tela para buscar de novo ao abrir
          // "Minhas turmas". A ocupação da sala também é recarregada,
          // já com a reserva que acabou de ser enviada.
          S.myTurmas = null;
          S.ui.ocupacao = null;
        } catch (e) {
          S.ui.msg = ["err", e.message];
        }

        render();
      },


      esqueci: async () => {

        // Identificação: e-mail OU nome de usuário (mesma regra do login).
        if (!S.f.ident) {

          S.ui.msg = [
            "err",
            "Informe o e-mail ou o nome de usuário da conta."
          ];

          render();

          return;
        }

        // CPF: precisa dos 11 números (a máscara já formata).
        if (soDigitos(S.f.cpf).length !== 11) {

          S.ui.msg = [
            "err",
            "CPF inválido: digite os 11 números do CPF cadastrado na conta."
          ];

          render();

          return;
        }

        if (!S.f.n || !S.f.c) {

          S.ui.msg = [
            "err",
            "Crie a nova senha e confirme."
          ];

          render();

          return;
        }

        if (S.f.n !== S.f.c) {

          S.ui.msg = [
            "err",
            "As senhas não coincidem."
          ];

          render();

          return;
        }

        // Senha forte: mesma política do cadastro, conferida antes de enviar.
        const faltando = senhaFaltando(S.f.n);
        if (faltando.length) {
          S.ui.msg = ["err", "Senha fraca. Falta: " + faltando.join("; ") + "."];
          render();
          return;
        }

        try {
          await api.recuperarSenha({
            email: S.f.ident,
            cpf: S.f.cpf,
            nova: S.f.n
          });

          S.ui.msg = [
            "ok",
            "Senha redefinida com sucesso! Clique em \"Voltar para o login\" e entre com a senha nova."
          ];

          // Limpa só os campos de senha (mensagem continua na tela).
          S.f.n = "";
          S.f.c = "";
        } catch (e) {
          S.ui.msg = ["err", e.message];
        }

        render();
      },


      senha: async () => {

        if (S.f.n !== S.f.c) {
          S.ui.msg = ["err", "As senhas não coincidem."];
          render();
          return;
        }

        // A nova senha também precisa cumprir a política de senha forte.
        const faltando = senhaFaltando(S.f.n);
        if (faltando.length) {
          S.ui.msg = ["err", "Senha fraca. Falta: " + faltando.join("; ") + "."];
          render();
          return;
        }

        try {
          await api.trocarSenha(S.f.a, S.f.n);
          S.ui.msg = ["ok", "Senha alterada com sucesso."];
        } catch (e) {
          S.ui.msg = ["err", e.message];
        }

        render();
      }

    };


    document.addEventListener(
      "submit",
      (e) => {

        const f =
          forms[
          e.target.dataset.form
          ];

        if (f) {

          e.preventDefault();

          /* FLUIDEZ: trava anti duplo-envio + feedback na hora.
             O botão fica desligado e mostra "Enviando…" enquanto a
             requisição roda — segunda clique é ignorado (nada de
             reserva enviada duas vezes) e o usuário SABE que o
             sistema respondeu. No fim, o rótulo original volta. */
          const botao =
            e.target.querySelector('[type="submit"]');

          if (botao && botao.disabled) {
            return;
          }

          if (botao) {

            botao.disabled = true;
            botao.dataset.rotulo = botao.innerHTML;
            botao.innerHTML =
              `<i data-lucide="loader-circle" class="h-4 w-4 animate-spin"></i> Enviando…`;

            if (
              window.lucide &&
              typeof lucide.createIcons === "function"
            ) {
              lucide.createIcons();
            }

          }

          Promise.resolve(f()).finally(() => {

            if (botao && botao.isConnected) {

              botao.disabled = false;
              botao.innerHTML = botao.dataset.rotulo;

              if (
                window.lucide &&
                typeof lucide.createIcons === "function"
              ) {
                lucide.createIcons();
              }

            }

          });

        }

      }
    );
