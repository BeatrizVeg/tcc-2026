    /* ================================================================
       FILTRO DE PERÍODO
       Uma reserva entra no mês escolhido quando ela CRUZA esse mês —
       vale para reservas de longa duração (ex.: um curso de jan/2027
       a dez/2028 aparece em todos os meses do seu período).
       ================================================================ */

    const noPeriodo = (r, p) => {

      if (!p) return true;

      // Mês alvo: deslocamento em meses a partir do mês atual
      // ("Este mês" = 0, "Próximo mês" = 1).
      const alvo = p === "Este mês" ? 0 : 1;

      const base = new Date(now.getFullYear(), now.getMonth() + alvo, 1);

      return cobreMes(r, base.getFullYear(), base.getMonth());
    };
