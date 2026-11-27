/* ================================================================
   LOGIN ADMINISTRATIVO — autenticação REAL no servidor (Flask).
   ----------------------------------------------------------------
   - ENTRAR: POST /api/admin/login (e-mail OU nome de usuário + senha).
     O servidor confere a senha criptografada no MySQL e cria a sessão.
     É a ÚNICA forma de abrir o painel: sem conta e sem login, a
     página admin.html volta para cá automaticamente.
   - CRIAR CONTA: POST /api/admin/cadastro — SÓ funciona enquanto
     ainda não existe nenhum administrador no sistema (primeiro
     acesso). Depois que existe um admin, o link "Criar conta" some
     da tela e o servidor recusa novas tentativas (403); contas de
     admin novas só pelo terminal (python criar_admin.py).
     Valem as mesmas regras do site: nome de usuário válido e senha
     FORTE. A conta já entra no painel ao ser criada.
   As mensagens de erro vêm do servidor, em português.
   ================================================================ */
(() => {
  "use strict";

  const $ = (s) => document.querySelector(s);

  // O antigo "modo de demonstração" foi aposentado: limpa marcas que
  // tenham sobrado no navegador de versões anteriores do projeto.
  sessionStorage.removeItem("admin_demo_mode");
  sessionStorage.removeItem("admin_demo_nome");

  if (window.lucide) lucide.createIcons();

  const mostrar = (el, texto, ok = false) => {
    el.textContent = texto;
    el.classList.remove("hidden");
    el.classList.toggle("bg-rose-50", !ok);
    el.classList.toggle("text-rose-700", !ok);
    el.classList.toggle("bg-green-50", ok);
    el.classList.toggle("text-green-700", ok);
  };

  /* ---------- alternância entre ENTRAR e CRIAR CONTA ---------- */
  const alternar = (verCadastro) => {
    $("#wrap-login").classList.toggle("hidden", verCadastro);
    $("#wrap-cadastro").classList.toggle("hidden", !verCadastro);
    if (window.lucide) lucide.createIcons();
    ($(verCadastro ? "#novo-nome" : "#admin-email") || {}).focus?.();
  };

  $("#link-criar").addEventListener("click", (e) => { e.preventDefault(); alternar(true); });
  $("#link-voltar").addEventListener("click", (e) => { e.preventDefault(); alternar(false); });

  /* ---------- primeiro acesso ----------
     O link "Criar conta" só existe enquanto o sistema NÃO tem nenhum
     administrador. Assim que existe um, o link é trocado por um aviso:
     para entrar é OBRIGATÓRIO ter conta e fazer login. */
  let adminExiste = false;
  const bloquearCriacao = () => {
    adminExiste = true;
    const area = $("#area-criar");
    if (area) {
      area.textContent = "Este sistema já tem um administrador. "
        + "Entre com a sua conta no formulário acima.";
    }
  };
  adminApi.primeiroAcesso()
    .then((r) => { if (r && r.adminExiste) bloquearCriacao(); })
    .catch(() => {});   // sem servidor: o próprio login vai mostrar o erro

  /* ---------- mostrar/ocultar senha ---------- */
  const olho = (btn, input) =>
    $(btn).addEventListener("click", () => {
      const i = $(input);
      i.type = i.type === "password" ? "text" : "password";
    });
  olho("#admin-pw", "#admin-senha");
  olho("#novo-pw", "#novo-senha");

  /* ============================ ENTRAR ============================ */
  $("#form-admin").addEventListener("submit", async (e) => {
    e.preventDefault();
    const msg = $("#admin-msg"), botao = $("#admin-entrar");
    msg.classList.add("hidden");
    botao.disabled = true;
    try {
      await adminApi.login({
        email: $("#admin-email").value.trim(),
        senha: $("#admin-senha").value
      });
      window.location.href = "admin.html";   // sessão criada pelo servidor
    } catch (err) {
      mostrar(msg, err.message || "Não foi possível entrar. Tente novamente.");
      botao.disabled = false;
    }
  });

  /* ========================= CRIAR CONTA ========================= */
  // Mesmas regras do back-end (backend/senhas.py) — aqui é só uma ajuda
  // a mais; a validação final é sempre no servidor.
  const REGRA_SENHA = [
    ["pelo menos 8 caracteres", (s) => s.length >= 8],
    ["uma letra maiúscula (A-Z)", (s) => /[A-Z]/.test(s)],
    ["uma letra minúscula (a-z)", (s) => /[a-z]/.test(s)],
    ["um número (0-9)", (s) => /[0-9]/.test(s)],
    ["um caractere especial (! @ # ...)", (s) => /[^A-Za-z0-9]/.test(s)]
  ];

  $("#form-admin-cadastro").addEventListener("submit", async (e) => {
    e.preventDefault();
    const msg = $("#cadastro-msg"), botao = $("#cadastro-criar");
    msg.classList.add("hidden");

    const nome = $("#novo-nome").value.trim();
    const usuario = $("#novo-usuario").value.trim();
    const email = $("#novo-email").value.trim();
    const senha = $("#novo-senha").value;
    const senha2 = $("#novo-senha2").value;

    if (!nome || !email) return mostrar(msg, "Informe o nome completo e o e-mail.");
    if (adminExiste)
      return mostrar(msg, "Este sistema já tem um administrador. Use a tela de "
        + "login. (Para criar outro admin, rode no terminal: python criar_admin.py)");
    if (!/^\S+@\S+\.\S+$/.test(email)) return mostrar(msg, "Informe um e-mail válido.");
    if (!/^[A-Za-z0-9._-]{3,30}$/.test(usuario))
      return mostrar(msg, "Nome de usuário inválido: use de 3 a 30 caracteres, apenas letras, números, ponto (.), hífen (-) e underline (_), sem espaços.");
    const faltando = REGRA_SENHA.filter(([, teste]) => !teste(senha)).map(([regra]) => regra);
    if (faltando.length)
      return mostrar(msg, "A senha não atende aos requisitos de segurança: precisa de " + faltando.join(", ") + ".");
    if (senha !== senha2) return mostrar(msg, "As duas senhas não são iguais.");

    botao.disabled = true;
    try {
      await adminApi.criarConta({ nome, usuario, email, senha });
      window.location.href = "admin.html";   // conta criada e já logada
    } catch (err) {
      mostrar(msg, err.message || "Não foi possível criar a conta. Tente novamente.");
      botao.disabled = false;
    }
  });
})();
