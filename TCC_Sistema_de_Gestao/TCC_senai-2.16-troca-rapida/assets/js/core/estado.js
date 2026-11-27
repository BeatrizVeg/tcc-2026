    /* ================================================================
       ESTADO
       ================================================================ */

    const now = new Date();

    const S = {
      page: "login",
      menu: false,
      user: null,

      rooms: [],
      reservations: [],
      requests: [],
      notifications: [],
      myTurmas: null,        // turmas do docente (carrega ao abrir a tela)

      sel: {},
      ui: {},
      f: {},

      cal: {
        y: now.getFullYear(),
        m: now.getMonth()
      }
    };
