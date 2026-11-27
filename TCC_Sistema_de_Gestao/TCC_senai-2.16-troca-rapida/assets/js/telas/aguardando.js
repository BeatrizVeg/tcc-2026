    /* ================================================================
       AGUARDANDO APROVAÇÃO DO CADASTRO
       ----------------------------------------------------------------
       Tela de espera mostrada logo depois de criar a conta. Enquanto
       o administrador não aceita o cadastro, esta tela pergunta ao
       servidor a cada 5 segundos (GET /api/cadastro/status) e avisa
       na hora em que a conta é liberada — ou mostra o motivo, se ela
       for recusada. É o que garante que a pessoa SAIBA quando já pode
       usar o sistema, sem precisar ficar tentando o login às cegas.
       ================================================================ */

    let timerAguardando = null;

    const pararVerificacao = () => {
      if (timerAguardando) {
        clearInterval(timerAguardando);
        timerAguardando = null;
      }
    };

    // Consulta o servidor: o cadastro já foi aprovado / recusado?
    const verificarAguardando = async () => {

      const id = S.ui.cadAguardando;
      if (!id) return;

      S.ui.aguardando = S.ui.aguardando || {};

      try {
        const r = await api.cadastroStatus(id);
        S.ui.aguardando.status = r.status;
        S.ui.aguardando.motivo = r.motivo || "";
        S.ui.aguardando.erro = false;
        // Deixou de ser pendente? Não precisa mais perguntar.
        if (r.status !== "pendente") pararVerificacao();
      } catch (e) {
        // Servidor fora do ar agora: continua tentando no próximo ciclo.
        S.ui.aguardando.erro = true;
      } finally {
        S.ui.aguardando.verificando = false;
        S.ui.aguardando.quando = new Date();
        render();
      }
    };

    // Chamada pela carga-inicial quando a página é aguardando.html:
    // faz UMA verificação agora e repete a cada 5 segundos.
    const iniciarAguardando = () => {
      pararVerificacao();
      S.ui.aguardando = S.ui.aguardando || { verificando: true };
      verificarAguardando();
      timerAguardando = setInterval(verificarAguardando, 5000);
    };

    const aguardando = () => {

      const est = S.ui.aguardando || {};
      const status = est.status || "pendente";
      const hora = est.quando
        ? est.quando.toLocaleTimeString("pt-BR")
        : "";

      const esquerda = `
        <div>
          ${logo}

          <p class="mt-2 text-sm">
            Reserva de Espaços
          </p>
        </div>

        <div>
          <h1 class="text-4xl font-bold leading-tight">
            Falta só um passo!
          </h1>

          <p class="mt-3 max-w-md text-white/85">
            A sua conta foi criada. Agora o administrador precisa aceitar
            o seu cadastro — e esta tela avisa na hora em que isso acontecer.
          </p>
        </div>
      `;

      let corpo = "";

      if (!S.ui.cadAguardando) {
        // Página aberta sem cadastro na URL (ex.: digitou o endereço à mão)
        corpo = `
          <h2 class="text-2xl font-bold text-[#C8102E]">
            Nenhum cadastro para acompanhar
          </h2>

          <p class="mt-3 text-sm text-[#6B2828]">
            Esta tela acompanha a aprovação de uma conta recém-criada.
            Se você acabou de se cadastrar, volte para a tela de cadastro
            ou entre com a sua conta — se ela já foi aprovada, você entra
            normalmente.
          </p>

          <div class="mt-6 flex flex-col gap-2">
            ${btn("Ir para o login", { a: "go", v: "login", c: "w-full" })}
            ${btn("Criar uma conta", { a: "go", v: "register", k: "outline", c: "w-full" })}
          </div>
        `;
      } else if (status === "aprovado") {
        // APROVADO: a pessoa fica sabendo que JÁ PODE USAR O SISTEMA.
        corpo = `
          <div class="mb-4 flex items-center justify-center">
            <span class="flex h-16 w-16 items-center justify-center rounded-full bg-green-100 text-green-700">
              ${ic("check-circle-2", "w-9 h-9")}
            </span>
          </div>

          <h2 class="text-center text-2xl font-bold text-green-700">
            Conta aprovada!
          </h2>

          <p class="mt-3 text-center text-sm text-[#374151]">
            O administrador aceitou o seu cadastro: <b>você já pode usar
            o sistema</b>. Entre com o seu e-mail (ou nome de usuário) e
            a senha que você criou.
          </p>

          <div class="mt-6">
            ${btn("Entrar agora", { a: "go", v: "login", i: "log-in", c: "w-full" })}
          </div>
        `;
      } else if (status === "recusado") {
        // RECUSADO: explicação clara, com o motivo quando houver.
        corpo = `
          <div class="mb-4 flex items-center justify-center">
            <span class="flex h-16 w-16 items-center justify-center rounded-full bg-rose-100 text-rose-700">
              ${ic("x-circle", "w-9 h-9")}
            </span>
          </div>

          <h2 class="text-center text-2xl font-bold text-rose-700">
            Cadastro recusado
          </h2>

          <p class="mt-3 text-center text-sm text-[#374151]">
            O administrador recusou este cadastro, então a conta não pode
            ser usada.${est.motivo ? ` Motivo: <b>${esc(est.motivo)}</b>` : ""}
          </p>

          <p class="mt-2 text-center text-sm text-[#6B7280]">
            Se tiver dúvidas, fale com a coordenação da escola.
          </p>

          <div class="mt-6">
            ${btn("Voltar para o login", { a: "go", v: "login", k: "outline", c: "w-full" })}
          </div>
        `;
      } else {
        // PENDENTE: espera com verificação automática a cada 5 segundos.
        corpo = `
          <div class="mb-4 flex items-center justify-center">
            <span class="flex h-16 w-16 animate-pulse items-center justify-center rounded-full bg-yellow-100 text-yellow-700">
              ${ic("clock", "w-9 h-9")}
            </span>
          </div>

          <h2 class="text-center text-2xl font-bold text-[#C8102E]">
            Aguardando a aprovação
          </h2>

          <p class="mt-3 text-center text-sm text-[#374151]">
            A sua conta foi criada, mas ainda está <b>pendente</b>:
            o administrador precisa aceitar o seu cadastro antes de
            você poder entrar.
          </p>

          <div class="mt-4 rounded-xl border border-[#E5E7EB] bg-[#F8F9FA] px-3 py-2.5 text-center text-xs text-[#6B7280]">
            Esta tela verifica sozinha a cada 5 segundos e avisa aqui
            na hora em que a conta for liberada.
            ${hora
              ? `<br>Última verificação: ${esc(hora)}${est.verificando ? " · verificando…" : ""}`
              : ""
            }
            ${est.erro
              ? `<br><span class="text-rose-700">Não foi possível verificar agora — vamos tentar de novo.</span>`
              : ""
            }
          </div>

          <div class="mt-5 flex flex-col gap-2">
            ${btn("Verificar agora", { a: "verificarAgora", i: "refresh-cw", k: "navy", c: "w-full", dis: est.verificando })}
            ${btn("Ir para o login", { a: "go", v: "login", k: "outline", c: "w-full" })}
          </div>

          <p class="mt-4 text-center text-xs text-[#6B7280]">
            Pode fechar esta página com segurança: quando tentar entrar,
            se a conta já tiver sido aprovada, o login funciona na hora.
          </p>
        `;
      }

      return authShell(esquerda, corpo);
    };
