    /* ================================================================
       LAYOUT
       ================================================================ */

    const nav = (k, l, i) => {

      const paginaAtiva =
        {
          reservation: "reservations",
          room: "rooms",
          new: "reservations"
        }[S.page] || S.page;

      const ativo = paginaAtiva === k;

      return `
        <a
          href="${href(k)}"
          class="relative flex w-full items-center gap-3 rounded-xl px-4 py-2.5 text-sm font-semibold transition ${ativo
          ? "bg-white text-[#C8102E] shadow-sm"
          : "text-white hover:bg-white/10"
        }"
        >

          ${ativo
          ? `<span class="absolute bottom-2 left-0 top-2 w-1 rounded-r bg-[#C8102E]"></span>`
          : ""
        }

          ${ic(i, "w-[18px] h-[18px]")}

          ${l}

        </a>
      `;
    };


    const modal = () =>
      S.ui.modal
        ? `
          <div
            class="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4"
            data-a="modal"
            data-v="0"
          >

            <div class="${CARD} w-full max-w-md p-6">

              <h3 class="mb-2 font-bold">
                Cancelar esta reserva?
              </h3>

              <p class="text-sm text-[#6B7280]">
                Depois de cancelada, a reserva não poderá ser recuperada.
              </p>

              <div class="mt-5 flex justify-end gap-2">

                ${btn("Voltar", {
          a: "modal",
          v: "0",
          k: "ghost"
        })}

                ${btn("Cancelar reserva", {
          a: "cancelarReserva"
        })}

              </div>

            </div>

          </div>
        `
        : "";


    /* ================= CALENDÁRIO DA TURMA =================
       Abre pelo botão "Ver dias de aula" do cartão: mostra o MÊS em
       grade semanal (seg → dom) com todos os dias em que a turma tem
       aula com o docente — os dias da semana marcados no cadastro
       (0=Segunda … 6=Domingo) dentro do período do curso. Navega entre
       os meses sem sair da tela (fluidez: é um modal, não uma página). */

    // Converte um ISO "2027-01-11" no índice do dia da semana na
    // MESMA convenção do servidor (0=Segunda … 6=Domingo).
    const isoDiaSemana = (iso) =>
      (new Date(`${iso}T12:00:00`).getDay() + 6) % 7;

    // Um dia tem aula com a turma quando o dia da semana está nos
    // dias cadastrados E a data está dentro do período do curso.
    const turmaTemAula = (t, iso) =>
      (t.dias || []).includes(isoDiaSemana(iso))
      && (!t.dataInicio || iso >= t.dataInicio)
      && (!t.dataFim || iso <= t.dataFim);

    const modalTurmaCal = () => {

      const c = S.ui.turmaCal;
      if (!c) return "";

      const t = (S.myTurmas || []).find(
        (x) => String(x.id) === String(c.id)
      );

      if (!t) {
        S.ui.turmaCal = null;
        return "";
      }

      const y = c.y;
      const m = c.m;
      const qtdDias = new Date(y, m + 1, 0).getDate();
      const inicio = (new Date(y, m, 1).getDay() + 6) % 7;
      const hojeISO = dataHojeISO();

      let celulas = "";

      for (let i = 0; i < inicio; i++) {
        celulas += `<div class="h-16 rounded-lg bg-[#F8F9FA]"></div>`;
      }

      let total = 0;

      for (let dia = 1; dia <= qtdDias; dia++) {

        const iso =
          `${y}-${String(m + 1).padStart(2, "0")}-${String(dia).padStart(2, "0")}`;

        const temAula = turmaTemAula(t, iso);
        if (temAula) total++;

        const hoje = iso === hojeISO;

        const dica = temAula
          ? ` title="Aula de ${esc(t.nome)}${t.turno ? ` (${esc(t.turno)})` : ""}${t.salaNome ? ` na ${esc(t.salaNome)}` : ""}"`
          : "";

        celulas += `
          <div
            class="flex h-16 flex-col items-center justify-center rounded-lg border text-sm ${temAula
            ? "border-[#C8102E] bg-red-50"
            : "border-[#F3F4F6] bg-white"
          } ${hoje ? "ring-2 ring-[#C8102E]" : ""}"
            ${dica}
          >
            <span class="font-semibold ${temAula ? "text-[#C8102E]" : "text-[#9CA3AF]"}">
              ${dia}
            </span>
            ${temAula
            ? `<span class="text-[9px] font-bold uppercase text-[#C8102E]">Aula</span>`
            : ""
          }
          </div>
        `;
      }

      const onde = [
        t.salaNome && `${t.salaNome}${t.salaBloco ? ` · ${t.salaBloco}` : ""}`,
        t.turno
      ].filter(Boolean).join(" · ");

      return `
        <div
          class="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4"
          data-a="turmaFecha"
        >

          <div
            class="${CARD} max-h-[92vh] w-full max-w-md overflow-y-auto p-6"
            role="dialog" aria-modal="true" aria-label="Calendário da turma ${esc(t.nome)}"
            data-a="turmaNada"
          >

            <div class="flex items-start justify-between gap-3">

              <div>
                <p class="text-xs font-semibold uppercase tracking-wide text-[#6B7280]">
                  Dias de aula
                </p>
                <h3 class="font-bold text-[#A80D25]">${esc(t.nome)}</h3>
              </div>

              <button
                type="button"
                data-a="turmaFecha"
                aria-label="Fechar"
                class="rounded-lg p-1 text-[#6B7280] hover:bg-gray-100"
              >
                ${ic("x", "w-5 h-5")}
              </button>

            </div>

            ${onde ? `<p class="mt-1 text-xs text-[#6B7280]">${esc(onde)}</p>` : ""}

            <div class="mt-4 flex items-center justify-between">

              <button
                type="button"
                data-a="turmaCalMes"
                data-v="-1"
                aria-label="Mês anterior"
                class="rounded-lg p-2 text-[#6B7280] transition hover:bg-gray-100"
              >
                ${ic("chevron-left", "w-4 h-4")}
              </button>

              <p class="text-sm font-bold text-[#111827]">
                ${MESES_COMPLETOS[m]} ${y}
              </p>

              <button
                type="button"
                data-a="turmaCalMes"
                data-v="1"
                aria-label="Próximo mês"
                class="rounded-lg p-2 text-[#6B7280] transition hover:bg-gray-100"
              >
                ${ic("chevron-right", "w-4 h-4")}
              </button>

            </div>

            <div class="mt-3 grid grid-cols-7 gap-1">
              ${DIAS_CURTOS.map((d) => `
                <div class="py-1 text-center text-[10px] font-bold uppercase text-[#6B7280]">
                  ${d}
                </div>
              `).join("")}
            </div>

            <div class="grid grid-cols-7 gap-1">
              ${celulas}
            </div>

            <div class="mt-4 border-t border-[#F3F4F6] pt-3 text-xs text-[#6B7280]">
              <p>
                <b class="text-[#C8102E]">${total} dia(s) de aula</b> em
                ${MESES_COMPLETOS[m]}${t.dataInicio && t.dataFim
            ? ` · período ${fmtDataBR(t.dataInicio)} – ${fmtDataBR(t.dataFim)}`
            : t.dataInicio ? ` · início em ${fmtDataBR(t.dataInicio)}` : ""}
              </p>
              <p class="mt-1">
                Dias marcados são os da semana com aula
                (${(t.dias || []).map((d) => DIAS_CURTOS[d]).filter(Boolean).join(", ") || "—"}),
                dentro do período do curso.
              </p>
            </div>

          </div>

        </div>
      `;
    };

    const layout = (c) => {

      const unread =
        S.notifications.filter(
          (n) => !n.lida
        ).length;

      return `
        <div class="min-h-screen">

          ${S.menu
          ? `
                <div
                  class="fixed inset-0 z-30 bg-black/40 lg:hidden"
                  data-a="menu"
                  data-v="0"
                ></div>
              `
          : ""
        }

          <aside
            class="fixed inset-y-0 left-0 z-40 flex w-64 flex-col bg-[#C8102E] p-4 transition-transform lg:translate-x-0 ${S.menu
          ? "translate-x-0"
          : "-translate-x-full"
        }"
          >

            <div class="mb-6 px-2">

              ${logo}

              <p class="mt-2 text-sm font-semibold text-white">
                Reserva de Espaços
              </p>

            </div>

            <nav class="flex-1 space-y-1">
              ${NAV.map((n) => nav(...n)).join("")}
            </nav>

            <div class="space-y-1 border-t border-white/30 pt-3">

              ${nav(
          "notifications",
          "Notificações",
          "bell"
        )}

              ${nav(
          "login",
          "Sair",
          "log-out"
        )}

            </div>

          </aside>


          <div class="lg:pl-64">

            <header class="flex items-center justify-between px-4 py-4 lg:px-8">

              <div class="flex items-center gap-3">

                <button
                  type="button"
                  class="lg:hidden"
                  data-a="menu"
                  data-v="1"
                  aria-label="Abrir menu"
                >
                  ${ic("menu", "w-6 h-6")}
                </button>

                <h1 class="text-xl font-bold">
                  ${TITULOS[S.page] || "SENAI"}
                </h1>

              </div>


              <div class="flex items-center gap-3">

                <button
                  type="button"
                  data-a="go"
                  data-v="notifications"
                  class="relative rounded-full p-2 text-[#C8102E] transition hover:bg-red-50"
                >

                  ${ic("bell", "w-5 h-5")}

                  ${unread
          ? `<span class="absolute -right-0.5 -top-0.5 flex h-5 min-w-[1.25rem] items-center justify-center rounded-full bg-[#C8102E] px-1 text-[11px] font-bold leading-none text-white" aria-label="${unread} notifica${unread > 1 ? "ções" : "ção"} não lida${unread > 1 ? "s" : ""}">${unread > 9 ? "9+" : unread}</span>`
          : ""
        }

                </button>


                <button
                  type="button"
                  data-a="go"
                  data-v="profile"
                  class="flex items-center gap-2"
                >

                  ${avatar(S.user?.nome, 40, S.ui.fotoPerfil || S.user?.foto)}

                  <span class="hidden text-left text-sm sm:block">

                    <b class="block">
                      ${esc(S.user?.nome || "Usuário")}
                    </b>

                    <span class="text-xs text-[#6B7280]">
                      ${esc(S.user?.tipo || "Perfil")}
                    </span>

                  </span>

                </button>

              </div>

            </header>

            ${c}

          </div>

          ${modal()}

          ${modalTurmaCal()}

        </div>
      `;
    };


    const authShell = (left, body) => `
      <div class="grid min-h-screen lg:grid-cols-2">

        <div class="relative hidden flex-col overflow-hidden bg-[#C8102E] p-12 text-white lg:flex">
          <img src="${(IN_PAGES ? "../" : "") + "assets/imagens/senai-fachada.jpg"}" alt="" aria-hidden="true" class="absolute inset-0 h-full w-full object-cover">
          <div class="absolute inset-0 bg-gradient-to-b from-[#C8102E]/90 via-[#C8102E]/75 to-[#8F0B21]/95"></div>
          <div class="relative z-10 flex flex-1 flex-col justify-between">
            ${left}
          </div>
        </div>

        <div class="relative flex flex-col items-center justify-center gap-5 p-6">

          <div class="${CARD} w-full max-w-md p-8">

            <img src="${(IN_PAGES ? "../" : "") + "assets/imagens/senai-logo.png"}" alt="SENAI · Reserva de Espaços" width="140" height="36" class="mb-5 h-auto w-32 rounded-md lg:hidden">

            ${body}

          </div>

          <!-- Acesso do administrador: botão GRANDE e visível logo
               abaixo do formulário (era um linkzinho escondido no
               canto da tela e quase ninguém encontrava). -->
          <a
            href="${href("adminLogin")}"
            class="flex w-full max-w-md items-center justify-center gap-2.5 rounded-xl border-2 border-[#1E2A78] bg-white px-5 py-3.5 text-base font-semibold text-[#1E2A78] shadow-sm transition hover:bg-[#1E2A78] hover:text-white active:scale-[.98]"
          >
            ${ic("shield-check", "w-5 h-5")}
            Entrar como Administrador
          </a>

        </div>

      </div>
    `;


    const perk = (i, t) => `
      <div class="flex max-w-[10rem] items-center gap-3">

        <span class="rounded-xl bg-white/20 p-3">
          ${ic(i, "w-[22px] h-[22px]")}
        </span>

        <span class="text-sm font-semibold">
          ${t}
        </span>

      </div>
    `;
