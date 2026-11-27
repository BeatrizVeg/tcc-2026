    /* ================================================================
       AÇÕES
       ================================================================ */

    const act = {

      /* CAMERA */

      abrirCamera: async () => {

        try {

          const video =
            document.querySelector(
              "#cameraVideo"
            );

          const status =
            document.querySelector(
              "#cameraStatus"
            );

          const tirar =
            document.querySelector(
              '[data-a="tirarFoto"]'
            );

          if (
            !navigator.mediaDevices ||
            !navigator.mediaDevices
              .getUserMedia
          ) {

            if (status) {

              status.textContent =
                "Seu navegador não permite acesso à câmera. Use HTTPS ou localhost.";

              status.className =
                "text-center text-xs text-rose-700";
            }

            return;
          }

          const stream =
            await navigator.mediaDevices.getUserMedia(
              {
                video: {
                  facingMode: "user",
                  width: {
                    ideal: 720
                  },
                  height: {
                    ideal: 720
                  }
                },
                audio: false
              }
            );

          S.ui.cameraStream =
            stream;

          if (!video) return;

          video.srcObject =
            stream;

          video.classList.remove(
            "hidden"
          );

          if (tirar) {
            tirar.disabled = false;
          }

          if (status) {

            status.textContent =
              "Posicione o rosto dentro da câmera e tire a foto.";

            status.className =
              "text-center text-xs text-green-700";
          }

        } catch (err) {

          console.error(
            "Erro ao abrir câmera:",
            err
          );

          const status =
            document.querySelector(
              "#cameraStatus"
            );

          if (status) {

            status.textContent =
              "Não foi possível acessar a câmera. Verifique a permissão do navegador.";

            status.className =
              "text-center text-xs text-rose-700";
          }

        }
      },


      tirarFoto: () => {

        const video =
          document.querySelector(
            "#cameraVideo"
          );

        const canvas =
          document.querySelector(
            "#cameraCanvas"
          );

        if (
          !video ||
          !canvas ||
          !video.srcObject
        ) {
          return;
        }

        canvas.width =
          video.videoWidth || 720;

        canvas.height =
          video.videoHeight || 720;

        const ctx =
          canvas.getContext("2d");

        ctx.drawImage(
          video,
          0,
          0,
          canvas.width,
          canvas.height
        );

        S.f.fotoProfessor =
          canvas.toDataURL(
            "image/jpeg",
            0.85
          );

        if (S.ui.cameraStream) {

          S.ui.cameraStream
            .getTracks()
            .forEach(
              (track) =>
                track.stop()
            );

          S.ui.cameraStream =
            null;
        }

        video.srcObject = null;

        render();
      },


      refazerFoto: () => {

        if (S.ui.cameraStream) {

          S.ui.cameraStream
            .getTracks()
            .forEach(
              (track) =>
                track.stop()
            );

          S.ui.cameraStream =
            null;
        }

        S.f.fotoProfessor =
          "";

        render();

        setTimeout(() => {

          document
            .querySelector(
              '[data-a="abrirCamera"]'
            )
            ?.click();

        }, 100);

      },


      /* AGUARDANDO APROVAÇÃO DO CADASTRO */

      // Botão "Verificar agora" da tela de espera: checa na hora,
      // sem esperar os 5 segundos do ciclo automático.
      verificarAgora: () => {

        if (
          typeof verificarAguardando ===
          "function"
        ) {

          S.ui.aguardando =
            S.ui.aguardando || {};

          S.ui.aguardando.verificando =
            true;

          render();

          verificarAguardando();
        }
      },


      /* NAVEGAÇÃO */

      go: (v) => {

        /*
          Proteção extra para garantir
          que Minhas Reservas sempre abra.
        */

        go(v);
      },


      menu: (v) => {

        S.menu =
          v === "1";

        render();
      },


      modal: (v) => {

        S.ui.modal =
          v === "1";

        render();
      },


      /* CALENDÁRIO DA TURMA (Minhas turmas): abre o modal do mês com
         os dias em que a turma tem aula. Navega entre meses e fecha
         sem sair da tela — nada de recarregar página. */
      turmaCal: (v) => {

        const t = (S.myTurmas || []).find(
          (x) => String(x.id) === String(v)
        );

        if (!t) return;

        // FLUIDEZ DE LEITURA: abre já num mês com aula — se o mês atual
        // não tem nenhum dia de aula (curso no futuro ou já terminado),
        // cai direto no início (ou no fim) do período do curso.
        let y = S.cal.y;
        let m = S.cal.m;

        const temAulaNoMes = (ty, tm) => {
          const qtd = new Date(ty, tm + 1, 0).getDate();
          for (let d = 1; d <= qtd; d++) {
            const iso =
              `${ty}-${String(tm + 1).padStart(2, "0")}-${String(d).padStart(2, "0")}`;
            if (turmaTemAula(t, iso)) return true;
          }
          return false;
        };

        if (!temAulaNoMes(y, m)) {
          const alvo = t.dataInicio && t.dataInicio > dataHojeISO()
            ? t.dataInicio
            : (t.dataFim || t.dataInicio);
          if (alvo) {
            const [ay, am] = alvo.split("-").map(Number);
            y = ay;
            m = am - 1;
          }
        }

        S.ui.turmaCal = { id: t.id, y, m };

        render();
      },


      turmaCalMes: (v) => {

        const c = S.ui.turmaCal;

        if (!c) return;

        let m = c.m + Number(v);
        let y = c.y;

        if (m < 0) {
          m = 11;
          y -= 1;
        }

        if (m > 11) {
          m = 0;
          y += 1;
        }

        S.ui.turmaCal = { ...c, y, m };

        render();
      },


      turmaFecha: () => {

        S.ui.turmaCal = null;

        render();
      },


      // Cliques no corpo do modal (texto, grade do calendário) caem
      // aqui em vez de fecharem no fundo escuro — só o fundo, o X ou
      // o clique fora do quadro fecham mesmo.
      turmaNada: () => { },


      bloco: (v) => {

        S.ui.bloco =
          v;

        S.ui.sala =
          null;

        render();
      },


      sala: (v) => {

        S.ui.sala =
          find(
            S.rooms,
            v
          );

        render();
      },


      verSala: (v) => {

        go("room", {
          room: find(
            S.rooms,
            v
          )
        });

      },


      verReserva: (v) => {

        go("reservation", {
          reservation:
            find(
              S.reservations,
              v
            )
        });

      },


      reservarSala: () => {

        go("new", {
          sala:
            S.sel.room
        });

      },


      tipo: (v) => {

        S.ui.tipo =
          v;

        render();
      },


      ntab: (v) => {

        S.ui.ntab =
          v;

        render();
      },


      ptab: (v) => {

        S.ui.ptab =
          v;

        S.ui.msg =
          null;

        render();
      },


      diaCalendario: (v) => {

        /*
          Clicar em qualquer dia abre a nova reserva já com a data
          preenchida — MAS apenas em data de hoje ou futura.
          Dias/meses/anos anteriores ficam bloqueados (no calendário
          eles nem são clicáveis; esta é a proteção extra).
        */
        if (dataEhPassada(v)) {
          return;
        }

        go("new", { data: v });

      },


      mes: (v) => {

        const d =
          new Date(
            S.cal.y,
            S.cal.m +
            Number(v),
            1
          );

        /*
          BLOQUEIO: não volta para meses/anos anteriores ao atual.
          O calendário só navega para hoje em diante.
        */
        const hj = new Date();

        const limite =
          new Date(
            hj.getFullYear(),
            hj.getMonth(),
            1
          );

        if (d < limite) {
          return;
        }

        S.cal = {
          y:
            d.getFullYear(),
          m:
            d.getMonth()
        };

        render();
      },


      mesHoje: () => {

        S.cal = {
          y:
            now.getFullYear(),
          m:
            now.getMonth()
        };

        render();
      },


      limpar: () => {

        S.f = {};

        render();
      },


      pw: (v, b) => {

        const i =
          b.parentElement.querySelector(
            "input"
          );

        if (!i) return;

        i.type =
          i.type ===
            "password"
            ? "text"
            : "password";
      },


      /* FOTO DE PERFIL */

      abrirSeletorFoto: () => {

        document
          .querySelector(
            "[data-foto-input]"
          )
          ?.click();

      },


      removerFotoPerfil: () => {

        S.ui.fotoPerfil = "";

        if (S.user) {
          S.user.foto = "";
        }

        S.ui.fotoMsg = null;

        render();
      },


      editar: () => {

        /*
          Preenche os campos com os dados atuais do usuário ANTES de
          abrir a edição — era aqui que o "Editar perfil" abria com
          tudo vazio, porque só o botão Cancelar preenchia os campos.
        */
        preencherPerfil();

        S.ui.edit =
          true;

        render();
      },


      cancelarEd: () => {

        // Volta aos dados salvos (mesma rotina do abrir a edição).
        preencherPerfil();

        S.ui.edit =
          false;

        render();
      },


      salvar: async () => {

        const dados = {};
        CAMPOS.forEach(([k]) => {
          if (S.f["p_" + k] !== undefined) dados[k] = S.f["p_" + k];
        });
        dados.foto = S.user?.foto || "";

        try {
          S.user = await api.salvarPerfil(dados);

          // Sincroniza os campos do formulário com o que o servidor
          // acabou de salvar (evita ver dado antigo ou campo vazio).
          preencherPerfil();

          S.ui.edit = false;
          S.ui.msg = ["ok", "Perfil atualizado."];
        } catch (e) {
          S.ui.msg = ["err", e.message];
        }

        render();
      },


      cancelarReserva: async () => {

        const r = S.sel.reservation;

        try {
          if (r) {
            await api.cancelarReserva(r.id);
            r.status = "Cancelada";
          }
        } catch (e) {
          alert(e.message);
        }

        S.ui.modal =
          false;

        render();
      },


      lidas: () => {

        api.marcarLidas().catch(console.error);

        S.notifications.forEach(
          (n) => {
            n.lida = true;
          }
        );

        render();
      }

    };
