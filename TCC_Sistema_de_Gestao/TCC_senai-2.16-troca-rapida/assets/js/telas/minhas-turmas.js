    /* ================================================================
       MINHAS TURMAS (docente)
       Mostra TODAS as turmas em que o professor atua — com o professor
       responsável, os co-docentes, a sala do curso, os dias da semana
       em que ela usa a sala e a quantidade de alunos. Os dados vêm da
       rota /api/minhas-turmas e são buscados na PRIMEIRA abertura da
       tela (depois ficam no estado, sem repetir a chamada).
       ================================================================ */

    // Cartão de UMA turma do docente.
    const turmaCard = (t) => {

      const periodo = t.dataInicio
        ? (t.dataFim
            ? `${fmtDataBR(t.dataInicio)} – ${fmtDataBR(t.dataFim)}`
            : fmtDataBR(t.dataInicio))
        : "Sem período definido";

      const dias = (t.dias || [])
        .map((d) => DIAS_CURTOS[d])
        .filter(Boolean)
        .join(" · ") || "Sem dias definidos";

      const sala = t.salaNome
        ? `${t.salaNome}${t.salaBloco ? ` · ${t.salaBloco}` : ""}`
        : "Sem sala definida";

      const docentes = t.docentes || [];
      const colegas = docentes
        .map((d) =>
          String(d.id) === String(S.user?.id) ? "Você" : d.nome
        )
        .join(", ");

      const linha = (icone, texto) => `
        <div class="flex items-center gap-2 text-sm text-[#374151]">
          ${ic(icone, "w-4 h-4 text-[#C8102E]")}
          <span>${texto}</span>
        </div>`;

      return `
        <div class="${CARD} p-5 space-y-3">

          <div class="flex items-start justify-between gap-3">
            <div>
              <h3 class="text-lg font-semibold text-[#111827]">${t.nome}</h3>
              <p class="text-xs text-[#6B7280]">
                ${t.curso || "Curso não informado"}${t.turno ? ` · ${t.turno}` : ""}
              </p>
              ${t.reservaId
          ? `<span class="mt-1 inline-flex items-center gap-1 rounded-full bg-[#1E2A78]/10 px-2 py-0.5 text-[11px] font-semibold text-[#1E2A78]">
                    ${ic("calendar-range", "w-3 h-3")} Reserva de longa duração
                  </span>`
          : ""
        }
            </div>
            <span class="whitespace-nowrap rounded-full bg-red-50 px-3 py-1 text-xs font-medium text-[#C8102E]">
              ${t.alunos ? `${t.alunos} alunos` : "—"}
            </span>
          </div>

          ${linha("calendar-days", periodo)}
          ${linha("building-2", sala)}
          ${linha("calendar-check", dias)}
          ${linha("user", t.professor
            ? `Responsável: ${t.professor.nome}`
            : "Sem professor responsável definido")}

          ${docentes.length ? `
            <div class="border-t border-[#F3F4F6] pt-3 text-xs text-[#6B7280]">
              Docentes: ${colegas}
            </div>` : ""}

          <div class="border-t border-[#F3F4F6] pt-3">
            ${btn("Ver dias de aula", {
      a: "turmaCal",
      v: t.id,
      i: "calendar",
      k: "outline",
      c: "w-full justify-center"
    })}
          </div>

        </div>
      `;
    };

    Object.assign(views, {

      /* ================= MINHAS TURMAS ================= */

      myturmas: () => {

        // Primeira abertura: busca as turmas do docente e renderiza de
        // novo quando chegam. Até lá mostra um "carregando" simples.
        if (S.myTurmas === null) {
          api.minhasTurmas().then((ts) => {
            S.myTurmas = Array.isArray(ts) ? ts : [];
            render();
          });
        }

        if (S.myTurmas === null) {
          return pg(`
            <div class="${CARD} p-8 text-center text-sm text-[#6B7280]">
              Carregando suas turmas…
            </div>
          `);
        }

        const turmas = S.myTurmas;

        return pg(`

          <div class="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">

            ${stat(
          "graduation-cap",
          "Turmas",
          turmas.length,
          "em que você atua"
        )}

            ${stat(
          "calendar-days",
          "Próximas reservas",
          S.reservations
            .filter((r) => r.status !== "Cancelada")
            .length,
          "cadastradas",
          "reservations"
        )}

            ${stat(
          "bell",
          "Notificações",
          S.notifications.filter((n) => !n.lida).length,
          "não lidas",
          "notifications"
        )}

            ${stat(
          "building-2",
          "Salas disponíveis",
          S.rooms.filter((r) => r.disponivel).length,
          "para reservar",
          "rooms"
        )}

          </div>


          <div class="mt-6">

            ${ttl(
          "graduation-cap",
          "Minhas turmas",
          `<span class="text-xs text-[#6B7280]">Total: ${turmas.length}</span>`
        )}

            <div class="mt-3 grid gap-4 md:grid-cols-2">

              ${turmas.length
            ? turmas.map(turmaCard).join("")
            : `
                    <div class="${CARD} md:col-span-2">
                      ${empty(
              "graduation-cap",
              "Nenhuma turma ainda",
              "Você ainda não foi vinculado como docente de nenhuma turma. Fale com a coordenação para ser adicionado.",
              btn("Voltar ao início", {
                a: "go",
                v: "home",
                i: "home",
                k: "outline"
              })
            )}
                    </div>
                  `
          }

            </div>

          </div>
        `);
      },

});
