    /* ================================================================
       HELPERS
       ================================================================ */

    const $ = (s) => document.querySelector(s);

    const esc = (s) =>
      String(s ?? "").replace(
        /[&<>"']/g,
        (c) => ({
          "&": "&amp;",
          "<": "&lt;",
          ">": "&gt;",
          '"': "&quot;",
          "'": "&#39;"
        })[c]
      );

    const ic = (n, c = "w-4 h-4") =>
      `<i data-lucide="${n}" class="${c}"></i>`;

    const CARD =
      "bg-white rounded-2xl border border-[#E5E7EB] shadow-sm";

    const FLD =
      "w-full rounded-xl border border-[#E5E7EB] bg-white px-3 py-2.5 text-sm placeholder:text-[#9CA3AF] transition focus:outline-none focus:border-[#C8102E] focus:ring-2 focus:ring-[#C8102E]/20 disabled:bg-[#F8F9FA] disabled:text-[#9CA3AF]";

    const BLOCOS = ["A", "B", "C"];

    const TIPOS = [
      "Salas de aula",
      "Laboratórios",
      "Espaços de convivência",
      "Auditório",
      "Outros"
    ];

    const MESES = [
      "JAN",
      "FEV",
      "MAR",
      "ABR",
      "MAI",
      "JUN",
      "JUL",
      "AGO",
      "SET",
      "OUT",
      "NOV",
      "DEZ"
    ];

    // Nomes curtos para os dias da semana (0=Segunda … 6=Domingo,
    // mesma convenção do weekday() do Python, que o servidor guarda).
    const DIAS_CURTOS = ["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom"];


    const MESES_COMPLETOS = [
      "Janeiro",
      "Fevereiro",
      "Março",
      "Abril",
      "Maio",
      "Junho",
      "Julho",
      "Agosto",
      "Setembro",
      "Outubro",
      "Novembro",
      "Dezembro"
    ];

    const STATUS = {
      Disponível: "bg-green-100 text-green-800",
      Aprovada: "bg-green-100 text-green-800",
      Confirmada: "bg-green-100 text-green-800",
      "Em análise": "bg-yellow-100 text-yellow-800",
      Ocupado: "bg-rose-100 text-rose-800",
      Recusada: "bg-rose-100 text-rose-800",
      Cancelada: "bg-rose-100 text-rose-800"
    };

    const EQUIP = {
      "Wi-Fi": "wifi",
      Projetor: "projector",
      Computadores: "monitor",
      Ventiladores: "fan",
      "Ar-condicionado": "snowflake",
      Tomadas: "plug",
      "Quadro branco": "presentation"
    };

    const TITULOS = {
      home: "Início",
      reservations: "Minhas Reservas",
      reservation: "Detalhes da Reserva",
      rooms: "Salas e Espaços",
      room: "Detalhes do Espaço",
      new: "Nova Reserva",
      requests: "Solicitações",
      myturmas: "Minhas Turmas",
      profile: "Meu Perfil",
      notifications: "Notificações"
    };

    const NAV = [
      ["home", "Início", "home"],
      ["reservations", "Minhas Reservas", "clock"],
      ["myturmas", "Minhas Turmas", "graduation-cap"],
      ["rooms", "Salas e Espaços", "building-2"],
      ["requests", "Solicitações", "clipboard-list"],
      ["profile", "Meu Perfil", "user"]
    ];

    // Campos do perfil que o usuário vê e edita. A matrícula saiu do
    // sistema (não é mais pedida no cadastro nem mostrada no perfil).
    const CAMPOS = [
      ["nome", "Nome completo"],
      ["cpf", "CPF"],
      ["email", "E-mail institucional"],
      ["nascimento", "Data de nascimento"],
      ["telefone", "Telefone"],
      ["cargo", "Cargo"]
    ];

    /* ================================================================
       PREENCHER PERFIL
       Copia os dados do usuário logado para os campos "p_*" do
       formulário do perfil. É chamada ao abrir a tela, ao clicar em
       "Editar perfil" e depois de salvar — assim os campos NUNCA
       aparecem vazios (era o bug: só o "Cancelar" preenchia).
       ================================================================ */

    const preencherPerfil = () => {

      if (!S.user) return;

      CAMPOS.forEach(([k]) => {

        const v = S.user[k];

        S.f["p_" + k] =
          v === null || v === undefined
            ? ""
            : String(v);

      });

    };

    /* ================================================================
       MÁSCARAS DE CPF E TELEFONE
       Formam o texto enquanto a pessoa digita; o servidor confere de
       novo (backend/app.py) para nunca salvar um formato errado.
       ================================================================ */

    const soDigitos = (v) => String(v || "").replace(/\D/g, "");

    // 11 números → 000.000.000-00
    const mascararCPF = (v) => {
      const d = soDigitos(v).slice(0, 11);
      let out = d.slice(0, 3);
      if (d.length > 3) out += "." + d.slice(3, 6);
      if (d.length > 6) out += "." + d.slice(6, 9);
      if (d.length > 9) out += "-" + d.slice(9, 11);
      return out;
    };

    // 10 números → (00) 0000-0000 · 11 números → (00) 00000-0000
    const mascararTel = (v) => {
      const d = soDigitos(v).slice(0, 11);
      if (!d) return "";
      const celular = d.length > 10;
      let out = "(" + d.slice(0, 2);
      if (d.length > 2) out += ") " + d.slice(2, celular ? 7 : 6);
      if (d.length > (celular ? 7 : 6)) out += "-" + d.slice(celular ? 7 : 6);
      return out;
    };

    const forca = (p) =>
      [
        p.length >= 8,
        /[A-Z]/.test(p),
        /\d/.test(p),
        /[^A-Za-z0-9]/.test(p)
      ].filter(Boolean).length;

    /* ================================================================
       POLÍTICA DE SENHA FORTE
       (as mesmas regras do back-end, em backend/senhas.py —
        a validação que vale é a do servidor, esta ajuda o usuário)
       ================================================================ */

    const TAM_SENHA = 8;

    const REGRAS_SENHA = [
      ["Pelo menos 8 caracteres", (p) => (p || "").length >= TAM_SENHA],
      ["Uma letra maiúscula (A-Z)", (p) => /[A-Z]/.test(p || "")],
      ["Uma letra minúscula (a-z)", (p) => /[a-z]/.test(p || "")],
      ["Um número (0-9)", (p) => /[0-9]/.test(p || "")],
      ["Um caractere especial (! @ # $ % ...)", (p) => /[^A-Za-z0-9]/.test(p || "")]
    ];

    // Devolve [[descrição, atendida?], ...]
    const regrasSenha = (p) =>
      REGRAS_SENHA.map(
        ([t, ok]) => [
          t,
          ok(p)
        ]
      );

    // True só quando TODAS as regras são atendidas
    const senhaForte = (p) =>
      regrasSenha(p).every(([, ok]) => ok);

    // Lista do que ainda falta (para a mensagem de erro)
    const senhaFaltando = (p) =>
      regrasSenha(p).filter(([, ok]) => !ok).map(([t]) => t);

    /* ================================================================
       DATA DE HOJE (AAAA-MM-DD)
       Sempre recalculada na hora da chamada — assim, se o sistema
       ficar aberto virando a meia-noite, a data continua correta.
       Como a data vem no formato ISO, comparar texto já funciona:
       "2025-05-10" < "2025-05-20" vale true na comparação de strings.
       ================================================================ */

    const dataHojeISO = () => {

      const d = new Date();

      return (
        `${d.getFullYear()}-` +
        `${String(d.getMonth() + 1).padStart(2, "0")}-` +
        `${String(d.getDate()).padStart(2, "0")}`
      );

    };

    // True quando a data informada é ANTERIOR a hoje
    // (dia/mês/ano já passaram — não pode reservar).
    const dataEhPassada = (iso) =>
      Boolean(iso) && iso < dataHojeISO();

    /* ================================================================
       RESERVAS DE LONGA DURAÇÃO (CURSOS)
       Uma reserva pode ter uma DATA FINAL (ex.: curso técnico de
       jan/2027 a dez/2028). Quando não tem, ela vale só para o dia
       inicial — o resto do sistema nem precisa saber da diferença,
       porque sempre usa estas funções.
       ================================================================ */

    // Último dia em que a reserva ocupa a sala (a própria data quando
    // não há data final).
    const fimDe = (r) => r.dataFim || r.data;

    // True quando a reserva cobre o dia ISO informado
    // (comparação de texto ISO: funciona como comparação de datas).
    const cobreDia = (r, iso) =>
      Boolean(r && r.data) && r.data <= iso && iso <= fimDe(r);

    // True quando a reserva cruza o mês (y, m) — mês 0-based como em Date.
    const cobreMes = (r, y, m) => {
      if (!r || !r.data) return false;
      const mm = String(m + 1).padStart(2, "0");
      const primeiro = `${y}-${mm}-01`;
      const ultimo =
        `${y}-${mm}-` +
        String(new Date(y, m + 1, 0).getDate()).padStart(2, "0");
      return r.data <= ultimo && primeiro <= fimDe(r);
    };

    // Data ISO → dia/mês/ano brasileiro (para mostrar na tela).
    const fmtDataBR = (iso) => {
      if (!iso || !/^\d{4}-\d{2}-\d{2}$/.test(String(iso)))
        return String(iso || "");
      const [a, m, d] = String(iso).split("-");
      return `${d}/${m}/${a}`;
    };

    // Texto do período da reserva: uma data só (reserva comum) ou o
    // intervalo completo (reserva de curso longo).
    const textoPeriodo = (r) => {
      if (!r || !r.data) return "";
      if (!r.dataFim) return fmtDataBR(r.data);
      return `${fmtDataBR(r.data)} – ${fmtDataBR(r.dataFim)}`;
    };

    /* ================================================================
       CONFLITO DE HORÁRIO NA MESMA SALA
       As regras são as mesmas do servidor (backend/app.py): duas
       reservas se chocam quando os períodos de datas se cruzam E os
       horários se sobrepõem. Turmas (dias fixos) ocupam a sala o dia
       inteiro nos dias da semana marcados.
       ================================================================ */

    const horariosSobrepostos = (iniA, fimA, iniB, fimB) =>
      Boolean(iniA && fimA && iniB && fimB) && iniA < fimB && fimA > iniB;

    const periodosSobrepostos = (iniA, fimA, iniB, fimB) =>
      Boolean(iniA && iniB) &&
      iniA <= (fimB || iniB) && iniB <= (fimA || iniA);

    // Dia da semana de uma data ISO na convenção do servidor
    // (0=Segunda … 6=Domingo). O getDay() do JavaScript usa
    // 0=Domingo, por isso a conversão (day + 6) % 7.
    const diaSemanaISO = (iso) => {
      const d = new Date(`${iso}T00:00:00`);
      return Number.isNaN(d.getTime()) ? null : (d.getDay() + 6) % 7;
    };

    const somarDiaISO = (iso) => {
      const d = new Date(`${iso}T00:00:00`);
      d.setDate(d.getDate() + 1);
      return (
        `${d.getFullYear()}-` +
        `${String(d.getMonth() + 1).padStart(2, "0")}-` +
        `${String(d.getDate()).padStart(2, "0")}`
      );
    };

    /**
     * Primeiro conflito da reserva pretendida com a ocupação da sala.
     * ocupacao = { reservas: [...], turmas: [...] } (rota
     * /api/salas/<id>/ocupacao). Devolve null quando o horário está livre.
     */
    const conflitoNaSala = (ocupacao, data, dataFim, ini, fim) => {
      if (!ocupacao || !data || !ini || !fim) return null;
      const fimPeriodo = dataFim || data;

      const reserva = (ocupacao.reservas || []).find(
        (r) =>
          periodosSobrepostos(data, fimPeriodo, r.data, r.dataFim) &&
          horariosSobrepostos(ini, fim, r.inicio, r.fim)
      );
      if (reserva) return { tipo: "reserva", ...reserva };

      for (const t of ocupacao.turmas || []) {
        const inicio = t.dataInicio && t.dataInicio > data ? t.dataInicio : data;
        const termino = t.dataFim && t.dataFim < fimPeriodo ? t.dataFim : fimPeriodo;
        let dia = inicio;
        while (dia <= termino) {
          if ((t.dias || []).includes(diaSemanaISO(dia)))
            return { tipo: "turma", turma: t, dia };
          dia = somarDiaISO(dia);
        }
      }
      return null;
    };

    /* ================================================================
       HORÁRIOS LIVRES DA SALA
       A tela de Nova Reserva só oferece horários que estão livres: o que
       já tem reserva (ou turma) aparece DESABILITADO na lista, em vez de
       deixar a pessoa escolher e receber o erro só ao enviar.
       ================================================================ */

    // Grade de horários em intervalos de 30 minutos, das 06:00 às 23:30.
    const SLOTS_HORARIOS = (() => {
      const lista = [];
      for (let m = 6 * 60; m <= 23 * 60 + 30; m += 30)
        lista.push(
          `${String(Math.floor(m / 60)).padStart(2, "0")}:` +
          `${String(m % 60).padStart(2, "0")}`
        );
      return lista;
    })();

    /**
     * O que já ocupa a sala num dia: reservas ativas que cobrem a data
     * (com horário) e turmas que usam a sala naquele dia da semana —
     * estas ocupam o DIA INTEIRO.
     */
    const bloqueiosDoDia = (ocupacao, iso) => {
      const bloqueios = [];
      if (!ocupacao || !iso) return bloqueios;
      (ocupacao.reservas || []).forEach((r) => {
        if (!r.data || !(r.data <= iso && iso <= (r.dataFim || r.data))) return;
        bloqueios.push({
          inicio: r.inicio,
          fim: r.fim,
          rotulo: r.turma ? `a turma ${r.turma}` : "outra reserva"
        });
      });
      const dia = diaSemanaISO(iso);
      (ocupacao.turmas || []).forEach((t) => {
        if (!(t.dias || []).includes(dia)) return;
        if (t.dataInicio && iso < t.dataInicio) return;
        if (t.dataFim && iso > t.dataFim) return;
        bloqueios.push({
          inicio: "00:00",
          fim: "23:59",
          rotulo: `a turma ${t.nome || "do curso"}`,
          inteiro: true
        });
      });
      return bloqueios;
    };

    const horarioOcupado = (bloqueios, inicio, fim) =>
      (bloqueios || []).some((b) => b.inicio < fim && b.fim > inicio);

    /**
     * Disponibilidade dos horários no período pedido.
     *
     * Reserva de longa duração ocupa TODOS os dias entre as datas, então
     * um horário só é oferecido quando está livre em todos os dias do
     * período. Devolve:
     *   ocupadas     → índices da grade que já estão tomados;
     *   diasInteiros → dias do período sem nenhum horário livre;
     *   diaInteiro   → { dia, rotulo } do primeiro deles (para a mensagem).
     */
    const disponibilidadeNaSala = (ocupacao, data, dataFim) => {
      const res = { ocupadas: new Set(), diasInteiros: [], diaInteiro: null };
      if (!ocupacao || !data) return res;
      const fimPeriodo = dataFim && dataFim >= data ? dataFim : data;
      const ultimo = SLOTS_HORARIOS.length - 1;
      let dia = data;
      let voltas = 0;
      while (dia <= fimPeriodo && voltas < 1500) {
        voltas += 1;
        const bloqueios = bloqueiosDoDia(ocupacao, dia);
        // Turma em dia fixo (ou reserva de dia inteiro) toma o dia todo.
        const diaTodo = bloqueios.some((b) => b.inteiro);
        let tomadasNoDia = 0;
        for (let i = 0; i < ultimo; i++) {
          if (diaTodo || horarioOcupado(bloqueios, SLOTS_HORARIOS[i], SLOTS_HORARIOS[i + 1])) {
            tomadasNoDia += 1;
            res.ocupadas.add(i);
          }
        }
        if (tomadasNoDia === ultimo) {
          res.diasInteiros.push(dia);
          if (!res.diaInteiro)
            res.diaInteiro = {
              dia,
              rotulo: bloqueios[0] ? bloqueios[0].rotulo : "outra reserva"
            };
          // Todos os horários já estão tomados: os outros dias do período
          // não mudam mais a grade oferecida.
          break;
        }
        dia = somarDiaISO(dia);
      }
      return res;
    };

    /** Dias (a partir de `de`, pelos próximos `quantos`) sem horário livre. */
    const diasSemHorarioLivre = (ocupacao, de, quantos = 90) => {
      const lista = [];
      if (!ocupacao || !de) return lista;
      let dia = de;
      for (let i = 0; i < quantos; i++) {
        const d = disponibilidadeNaSala(ocupacao, dia, dia);
        if (d.diaInteiro) lista.push(d.diaInteiro);
        dia = somarDiaISO(dia);
      }
      return lista;
    };

    // Mensagem amigável do conflito (usada antes de enviar a reserva).
    const mensagemConflito = (c) => {
      if (!c) return "";
      if (c.tipo === "turma") {
        const t = c.turma || {};
        return (
          `A sala já está ocupada pela turma ${t.nome || "do curso"} no dia ` +
          `${fmtDataBR(c.dia)} (${DIAS_CURTOS[diaSemanaISO(c.dia)] || ""}), ` +
          "um dos dias de aula da turma. Escolha outro dia ou outra sala."
        );
      }
      const turma = c.turma ? ` (turma ${c.turma})` : "";
      return (
        `Já existe uma reserva nesta sala em ${textoPeriodo(c)}, das ` +
        `${c.inicio} às ${c.fim}${turma}. Escolha outro dia, outro horário ` +
        "ou outra sala."
      );
    };

    /* Nome de usuário: 3 a 30 caracteres, apenas letras, números,
       ponto (.), hífen (-) e underline (_). Sem espaços. */
    const usuarioOk = (u) =>
      /^[A-Za-z0-9._-]{3,30}$/.test(
        (u || "").trim()
      );

    /* Aviso flutuante (toast) do professor: mensagem curta na parte de
       baixo da tela, some sozinha depois de alguns segundos. Usado,
       por exemplo, para avisar de notificações não lidas AO ENTRAR. */
    const toastProf = (titulo, texto, ms = 6000) => {
      let raiz = document.getElementById("toast-prof-root");
      if (!raiz) {
        raiz = document.createElement("div");
        raiz.id = "toast-prof-root";
        raiz.className =
          "fixed bottom-4 left-1/2 z-[60] w-[92%] max-w-md -translate-x-1/2 space-y-2";
        document.body.appendChild(raiz);
      }
      const t = document.createElement("div");
      t.setAttribute("role", "status");
      t.className =
        "flex items-start gap-3 rounded-2xl border border-[#E5E7EB] bg-white p-4 shadow-lg";
      t.innerHTML = `
        <i data-lucide="bell" class="mt-0.5 h-5 w-5 shrink-0 text-[#C8102E]"></i>
        <div class="min-w-0">
          <p class="text-sm font-bold text-[#1E2A78]">${esc(titulo)}</p>
          <p class="mt-0.5 text-sm text-[#4B5563]">${esc(texto)}</p>
        </div>
        <button type="button" aria-label="Fechar aviso"
          class="ml-auto rounded-lg p-1 text-[#6B7280] hover:bg-gray-100">
          ${ic("x", "h-4 w-4")}
        </button>`;
      t.querySelector("button").addEventListener("click", () => t.remove());
      raiz.appendChild(t);
      if (window.lucide && typeof window.lucide.createIcons === "function")
        window.lucide.createIcons();
      setTimeout(() => t.remove(), ms);
    };
