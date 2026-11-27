/* ================================================================
   OCUPAÇÃO DA SALA (v2.18)
   Antes de preencher a reserva, a pessoa vê os dias e horários que já
   estão tomados na sala escolhida — reservas ativas e turmas que usam
   a sala em dias fixos. O servidor continua conferindo no envio.
   ================================================================ */

const ocupacaoPainel = (sala) => {

  if (!sala) return "";

  const oc =
    S.ui.ocupacao && String(S.ui.ocupacao.salaId) === String(sala.id)
      ? S.ui.ocupacao
      : null;

  if (!oc || !oc.dados) {
    return `
      <div class="mb-4 rounded-xl border border-[#E5E7EB] bg-[#F8F9FA] px-3 py-2.5 text-xs text-[#6B7280]">
        Carregando os dias e horários ocupados de ${esc(sala.nome)}…
      </div>`;
  }

  if (oc.dados.erro) {
    return `
      <div class="mb-4 rounded-xl border border-amber-200 bg-amber-50 px-3 py-2.5 text-xs text-amber-900">
        Não foi possível carregar a ocupação desta sala agora. O servidor
        confere o dia e o horário mesmo assim ao enviar a solicitação.
      </div>`;
  }

  const itens = [];

  (oc.dados.reservas || []).forEach((r) => {
    itens.push(`
      ${ic("clock", "w-3.5 h-3.5 shrink-0")}
      <span>
        <b>${esc(textoPeriodo(r))}</b> · ${esc(r.inicio)}–${esc(r.fim)}
        ${r.turma ? ` · ${esc(r.turma)}` : ""}
        ${r.status === "Em análise" ? " · em análise" : ""}
      </span>`);
  });

  (oc.dados.turmas || []).forEach((t) => {
    const dias = (t.dias || [])
      .map((d) => DIAS_CURTOS[d])
      .filter(Boolean)
      .join(" · ");
    const periodo = t.dataInicio
      ? `${fmtDataBR(t.dataInicio)}${t.dataFim ? ` – ${fmtDataBR(t.dataFim)}` : " em diante"}`
      : "dia inteiro";
    itens.push(`
      ${ic("graduation-cap", "w-3.5 h-3.5 shrink-0")}
      <span>
        Turma <b>${esc(t.nome)}</b>
        ${dias ? ` · ${esc(dias)}` : ""} · ${esc(periodo)} (dia inteiro)
      </span>`);
  });

  if (!itens.length) {
    return `
      <div class="mb-4 flex items-center gap-2 rounded-xl bg-green-50 px-3 py-2.5 text-xs font-semibold text-green-800">
        ${ic("check-circle-2", "w-4 h-4 shrink-0")}
        Nenhum dia ou horário ocupado nesta sala. Pode escolher o período
        que precisar.
      </div>`;
  }

  // Dias que a sala passa inteira tomada (turma em dia fixo ou reserva de
  // dia inteiro): nesses dias não sobra nenhum horário para oferecer.
  const semVaga = diasSemHorarioLivre(oc.dados, dataHojeISO(), 90);

  return `
    <div class="mb-4 rounded-xl border border-amber-200 bg-amber-50 px-3 py-2.5">
      <p class="flex items-center gap-2 text-xs font-bold uppercase tracking-wide text-amber-900">
        ${ic("calendar-clock", "w-4 h-4")}
        Dias e horários já ocupados nesta sala
      </p>
      <ul class="mt-2 space-y-1 text-xs text-amber-900">
        ${itens
      .slice(0, 6)
      .map((i) => `<li class="flex items-start gap-2">${i}</li>`)
      .join("")}
      </ul>
      ${itens.length > 6
      ? `<p class="mt-1.5 text-[11px] font-semibold text-amber-900">
            + ${itens.length - 6} outro(s) período(s) ocupado(s).
          </p>`
      : ""}
      ${semVaga.length
      ? `<div class="mt-2 border-t border-amber-200 pt-2">
            <p class="text-[11px] font-bold uppercase tracking-wide text-amber-900">
              Dias sem nenhum horário livre
            </p>
            <div class="mt-1 flex flex-wrap gap-1.5">
              ${semVaga
        .slice(0, 8)
        .map(
          (d) =>
            `<span title="${esc(d.rotulo)}" class="rounded-lg bg-rose-100 px-2 py-0.5 text-[11px] font-semibold text-rose-800">
                    ${esc(fmtDataBR(d.dia))}
                  </span>`
        )
        .join("")}
              ${semVaga.length > 8
        ? `<span class="text-[11px] font-semibold text-amber-900">
                    + ${semVaga.length - 8} dia(s)
                  </span>`
        : ""}
            </div>
          </div>`
      : ""}
    </div>`;
};

/* ================================================================
   HORÁRIOS DISPONÍVEIS (v2.19)
   Os horários que já têm reserva/turma aparecem DESABILITADOS na lista
   — não dá para escolher um horário ocupado.
   ================================================================ */

const selectHorario = (rotulo, chave, ocupadas, { inicio = -1, fim = false } = {}) => {

  const atual = fim ? S.f.fim : S.f.ini;
  const ultimo = SLOTS_HORARIOS.length - 1;
  const opcoes = [];

  SLOTS_HORARIOS.forEach((hora, i) => {
    // O início não pode ser o último horário da grade (não sobraria
    // tempo depois) e o fim não pode ser o primeiro.
    if (!fim && i === ultimo) return;
    if (fim && i === 0) return;

    const tomado = ocupadas.has(fim ? i - 1 : i);
    const cedo = fim && inicio >= 0 && i <= inicio;
    let cruza = false;
    if (fim && !tomado && !cedo && inicio >= 0)
      for (let s = inicio; s < i; s++) if (ocupadas.has(s)) cruza = true;

    opcoes.push(`
      <option value="${hora}" ${atual === hora ? "selected" : ""} ${tomado || cedo || cruza ? "disabled" : ""}>
        ${hora}${tomado ? " · ocupado" : ""}
      </option>`);
  });

  return field(
    rotulo,
    `
      <div class="relative">
        <select data-k="${chave}" data-r="1" class="${FLD}">
          <option value="">Selecione</option>
          ${opcoes.join("")}
        </select>
      </div>`
  );
};

Object.assign(views, {

  /* ================= NOVA RESERVA ================= */

  new: () => {

    const sala = S.ui.sala;

    /* Ocupação da sala escolhida: carrega UMA vez (some quando troca de
       sala). Enquanto chega, o painel mostra "Carregando…". */
    if (
      sala &&
      (!S.ui.ocupacao ||
        String(S.ui.ocupacao.salaId) !== String(sala.id))
    ) {
      const idSala = sala.id;
      S.ui.ocupacao = { salaId: idSala, dados: null };
      api
        .ocupacaoSala(idSala)
        .then((dados) => {
          // Resposta de uma sala que já não está selecionada: descarta.
          if (!S.ui.sala || String(S.ui.sala.id) !== String(idSala)) return;
          S.ui.ocupacao = { salaId: idSala, dados };
          render();
        })
        .catch(() => {
          if (!S.ui.sala || String(S.ui.sala.id) !== String(idSala)) return;
          S.ui.ocupacao = { salaId: idSala, dados: { erro: true } };
          render();
        });
    }

    /* OCUPAÇÃO JÁ CARREGADA: a partir dela os horários oferecidos abaixo
       só incluem o que está livre na sala. */
    const oc =
      sala &&
        S.ui.ocupacao &&
        String(S.ui.ocupacao.salaId) === String(sala.id)
        ? S.ui.ocupacao.dados
        : null;

    const gradeOk = Boolean(oc) && !oc.erro;

    const disp = disponibilidadeNaSala(oc, S.f.data, S.f.dataFim);

    /* Guarda: quando a ocupação carrega (ou a data muda), um horário
       escolhido antes pode ter caído num intervalo já tomado. Zera o
       campo para a pessoa escolher só entre os horários oferecidos. */
    if (gradeOk) {
      const iIni = SLOTS_HORARIOS.indexOf(S.f.ini);
      if (iIni >= 0 && disp.ocupadas.has(iIni)) S.f.ini = "";

      const jFim = SLOTS_HORARIOS.indexOf(S.f.fim);
      if (jFim > 0) {
        const iAtual = SLOTS_HORARIOS.indexOf(S.f.ini);
        let livre = iAtual < 0 ? !disp.ocupadas.has(jFim - 1) : jFim > iAtual;
        for (let s = Math.max(iAtual, 0); livre && s < jFim; s++)
          if (disp.ocupadas.has(s)) livre = false;
        if (!livre) S.f.fim = "";
      }
    }

    const salasDoBloco = S.ui.bloco
      ? S.rooms.filter(
        (r) => r.bloco === S.ui.bloco
      )
      : [];

    return pg(`

      ${back("rooms")}

      <form
        data-form="nova"
        class="grid items-start gap-6 lg:grid-cols-[1fr_320px]"
      >

        <div class="space-y-6">

          <div class="${CARD} p-5">

            ${step(1, "Escolha o bloco e a sala")}

            ${blockSelector(S.ui.bloco)}

            ${S.ui.bloco
        ? `
                  <div class="mt-4 grid gap-3 sm:grid-cols-2">

                    ${salasDoBloco.length
          ? salasDoBloco
            .map((r) => roomCard(r, "sala", sala?.id === r.id))
            .join("")
          : `<p class="text-sm text-[#6B7280] sm:col-span-2">
                          Nenhuma sala cadastrada neste bloco.
                        </p>`
        }

                  </div>
                `
        : `
                  <p class="mt-4 text-sm text-[#6B7280]">
                    Selecione um bloco para ver as salas disponíveis.
                  </p>
                `
      }

            ${sala
        ? `
                  <p class="mt-3 rounded-xl bg-red-50 px-3 py-2 text-sm font-semibold text-[#A80D25]">

                    Sala selecionada: ${esc(sala.nome)} ·
                    Bloco ${esc(sala.bloco)} · ${esc(sala.piso)} ·
                    capacidade de ${esc(sala.capacidade)} pessoas

                  </p>
                `
        : ""
      }

          </div>


          <div class="${CARD} p-5">

            ${step(2, "Dados da reserva")}

            ${ocupacaoPainel(sala)}

            <div class="grid gap-4 sm:grid-cols-2">

              ${input(
        "Data de início",
        "data",
        {
          type: "date",
          icon: "calendar-days",
          extra: `min="${dataHojeISO()}"`
        }
      )}

              ${input(
        "Data final (opcional)",
        "dataFim",
        {
          type: "date",
          icon: "calendar-range",
          req: false,
          extra: `min="${dataHojeISO()}"`
        }
      )}

              ${selectHorario("Horário inicial", "ini", disp.ocupadas)}

              ${selectHorario("Horário final", "fim", disp.ocupadas, {
        inicio: SLOTS_HORARIOS.indexOf(S.f.ini),
        fim: true
      })}

              ${disp.diaInteiro
        ? `<div class="rounded-xl border border-rose-200 bg-rose-50 px-3 py-2.5 text-xs text-rose-800 sm:col-span-2">
                    <b class="font-bold">Sem horário livre:</b>
                    a sala ${esc(sala?.nome) || "escolhida"} está tomada por
                    ${esc(disp.diaInteiro.rotulo)} no dia
                    ${esc(fmtDataBR(disp.diaInteiro.dia))}, o dia inteiro.
                    Escolha outro dia ou outra sala.
                  </div>`
        : gradeOk
          ? `<p class="text-[11px] text-[#6B7280] sm:col-span-2">
                    Os horários marcados como <b>ocupado</b> já têm reserva ou turma nesta
                    sala e não podem ser escolhidos.
                  </p>`
          : ""}

              ${input(
        "Turma",
        "turma",
        {
          icon: "graduation-cap",
          ph: "Ex.: 2º Ano — Técnico em Informática"
        }
      )}

              ${input(
        "Finalidade",
        "fin",
        {
          icon: "clipboard-list",
          ph: "Ex.: Aula prática, reunião"
        }
      )}

              ${input(
        "Quantidade de pessoas",
        "pes",
        {
          type: "number",
          icon: "users",
          ph: sala
            ? `Máximo: ${sala.capacidade}`
            : "Ex.: 30",
          extra: `min="1" step="1"`
        }
      )}

              <label class="block sm:col-span-2">

                <span class="mb-1 block text-xs font-semibold">
                  Observações
                </span>

                <textarea
                  data-k="obs"
                  rows="3"
                  placeholder="Informações extras sobre a reserva"
                  class="${FLD}"
                >${esc(S.f.obs)}</textarea>

              </label>

              <div class="rounded-xl border border-[#E5E7EB] bg-[#F8F9FA] px-3 py-2.5 text-xs text-[#6B7280] sm:col-span-2">

                ${sala
        ? `A sala ${esc(sala.nome)} suporta no máximo <b class="text-[#A80D25]">${esc(sala.capacidade)} pessoas</b>. Confira a quantidade informada antes de enviar.`
        : "Selecione uma sala para conferir a capacidade máxima de pessoas."
      }

              </div>

              <div class="rounded-xl border border-[#E5E7EB] bg-[#F8F9FA] px-3 py-2.5 text-xs text-[#6B7280] sm:col-span-2">

                Com <b>data final</b> preenchida a reserva vira um curso de longa duração:
                o nome da <b>turma</b> é obrigatório e o curso aparece em
                <b>Minhas turmas</b> (docente) e em <b>Turmas</b> (administrador).

              </div>

              ${cameraFoto()}

            </div>

          </div>

        </div>


        <div class="space-y-4">

          <div class="${CARD} p-5">

            ${ttl("clipboard-check", "Resumo")}

            <dl class="mt-3 space-y-2 text-sm">

              <div class="flex justify-between gap-3">
                <dt class="text-[#6B7280]">Sala</dt>
                <dd class="text-right font-semibold text-[#1E2A78]">
                  ${esc(sala?.nome) || "--"}
                </dd>
              </div>

              <div class="flex justify-between gap-3">
                <dt class="text-[#6B7280]">Bloco</dt>
                <dd class="text-right font-semibold text-[#1E2A78]">
                  ${esc(sala?.bloco) || esc(S.ui.bloco) || "--"}
                </dd>
              </div>

              <div class="flex justify-between gap-3">
                <dt class="text-[#6B7280]">Data</dt>
                <dd class="text-right font-semibold text-[#1E2A78]">
                  ${esc(fmtDataBR(S.f.data)) || "--"}
                </dd>
              </div>

              <div class="flex justify-between gap-3">
                <dt class="text-[#6B7280]">Data final</dt>
                <dd class="text-right font-semibold text-[#1E2A78]">
                  ${esc(fmtDataBR(S.f.dataFim)) || "--"}
                </dd>
              </div>

              <div class="flex justify-between gap-3">
                <dt class="text-[#6B7280]">Horário</dt>
                <dd class="text-right font-semibold text-[#1E2A78]">
                  ${S.f.ini && S.f.fim
        ? `${esc(S.f.ini)} – ${esc(S.f.fim)}`
        : "--"
      }
                </dd>
              </div>

              <div class="flex justify-between gap-3">
                <dt class="text-[#6B7280]">Pessoas</dt>
                <dd class="text-right font-semibold text-[#1E2A78]">
                  ${esc(S.f.pes) || "--"}
                  ${sala?.capacidade
        ? `<span class="block text-xs font-normal text-[#6B7280]">máx. ${esc(sala.capacidade)}</span>`
        : ""
      }
                </dd>
              </div>

            </dl>

          </div>

          ${S.ui.msg
        ? `<div class="${CARD} p-4">${msgHtml()}</div>`
        : ""
      }

          ${btn("Enviar solicitação", {
        type: "submit",
        i: "send",
        c: "w-full"
      })}

          ${btn("Limpar campos", {
        a: "limpar",
        i: "eraser",
        k: "outline",
        c: "w-full"
      })}

          <p class="text-xs text-[#6B7280]">
            A solicitação fica em análise até a aprovação do administrador.
          </p>

        </div>

      </form>

    `);
  },

});
