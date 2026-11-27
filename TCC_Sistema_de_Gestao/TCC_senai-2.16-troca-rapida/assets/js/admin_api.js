/* ================================================================
   ADMIN · CAMADA DE INTEGRAÇÃO COM O BACK-END
   ----------------------------------------------------------------
   Fala com o servidor Python (Flask) em /api. O servidor valida a
   sessão e o papel de administrador em TODA rota /api/admin/*
   (401/403), então conhecer o endereço da página não dá acesso:
   sem login o painel volta para admin_login.html.

   Contrato dos dados (mesmo da área dos professores):

   SALA        { id, nome, bloco: "A"|"B"|"C", piso, capacidade, tipo,
                 equipamentos: [], descricao, disponivel, imagem? }
   RESERVA     { id, numero, salaId, espaco, bloco, piso, data: "AAAA-MM-DD",
                 dataFim?: "AAAA-MM-DD" (reserva de longa duração — cursos),
                 inicio: "HH:MM", fim: "HH:MM", turma, finalidade, pessoas,
                 descricao, responsavel, fotoProfessor, criadaEm,
                 status: "Em análise"|"Aprovada"|"Recusada"|"Cancelada",
                 motivoRecusa?, motivoCancelamento? }
   USUARIO     { id, nome, cpf, email, nascimento, telefone,
                 cargo, foto?, ativo: true|false, statusCadastro?,
                 turmas: [id...] (turmas em que o docente dá aula) }
   TURMA       { id, nome, turno?, curso?, criadaEm,
                 professor?: { id, nome, foto, cargo }  (responsável),
                 dataInicio?, dataFim?  (período do curso),
                 alunos?, salaId?, salaNome?, salaBloco?,
                 dias: [0..6] (dias da semana que a sala fica ocupada,
                 0=Segunda … 6=Domingo),
                 reservaId? (id da reserva de LONGA DURAÇÃO que criou a
                 turma automaticamente; null = criada pelo admin),
                 docentes: [{ id, nome, foto, cargo }] }
   NOTIFICACAO { id, tipo, titulo, mensagem, criadaEm, lida, reservaId? }
                 (categoria "avisos" = mensagens do admin, ex. nova turma)
   HISTORICO   { id, tipo: "Aprovação"|"Recusa"|"Cancelamento"|"Alteração",
                 descricao, quando, autor }
   CONFIG      { dias: [0..6], abertura, fechamento, duracaoMaxHoras,
                 antecedenciaMinHoras, antecedenciaMaxDias }
   ================================================================ */

/* Chamada genérica ao back-end (mesmo padrão do core/config.js). */
const adminRequest = async (method, path, body) => {
  const res = await fetch("/api" + path, {
    method,
    credentials: "include",
    headers: body ? { "Content-Type": "application/json" } : {},
    body: body ? JSON.stringify(body) : undefined
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    // Sessão do admin expirou (ou saiu em outra aba) DENTRO do painel:
    // volta para a tela de login, que é o único jeito de entrar.
    if (res.status === 401 && path !== "/admin/sessao"
        && window.location.pathname.endsWith("/admin.html")) {
      window.location.replace("admin_login.html");
    }
    const err = new Error(data.erro || "Erro ao falar com o servidor.");
    err.status = res.status;
    throw err;
  }
  return data;
};

const adminApi = {

  /* ---------- autenticação ---------- */

  // POST /admin/login { email, senha } → dados do admin (cookie de sessão)
  login: async ({ email, senha }) =>
    adminRequest("POST", "/admin/login", { email, senha }),

  // POST /admin/cadastro { nome, usuario, email, senha }
  // Cria a conta do PRIMEIRO administrador pela própria tela de login
  // (só funciona enquanto ainda não existe nenhum admin) e JÁ DEIXA
  // LOGADO (cookie de sessão). Depois disso o servidor recusa (403).
  criarConta: async ({ nome, usuario, email, senha }) =>
    adminRequest("POST", "/admin/cadastro", { nome, usuario, email, senha }),

  // GET /admin/primeiro-acesso → { adminExiste: true|false }
  // Diz se ainda falta criar o primeiro administrador (o link "Criar
  // conta" só aparece quando adminExiste é false).
  primeiroAcesso: async () => adminRequest("GET", "/admin/primeiro-acesso"),

  // GET /admin/sessao → { nome, papel: "admin" } ou null
  sessao: async () => {
    try {
      return await adminRequest("GET", "/admin/sessao");
    } catch {
      return null;
    }
  },

  // POST /admin/logout
  sair: async () => adminRequest("POST", "/admin/logout"),

  /* ---------- leitura inicial ---------- */

  // GET /admin/bootstrap — v2.15 (DESEMPENHO): TUDO do painel em UMA
  // chamada (sessão, salas, reservas, usuários, turmas, notificações,
  // histórico e configurações). Uma ida ao servidor em vez de oito:
  // é o que faz o painel abrir rápido. Serve de sessão também: se
  // voltar sessao.papel !== "admin", o painel volta para o login.
  bootstrap: async () => adminRequest("GET", "/admin/bootstrap"),

  // GET /salas
  salas: async () => adminRequest("GET", "/salas"),

  // GET /admin/reservas (todas as reservas de todos os professores)
  reservas: async () => adminRequest("GET", "/admin/reservas"),

  // GET /admin/usuarios
  usuarios: async () => adminRequest("GET", "/admin/usuarios"),

  // GET /admin/notificacoes
  notificacoes: async () => adminRequest("GET", "/admin/notificacoes"),

  // GET /admin/historico
  historico: async () => adminRequest("GET", "/admin/historico"),

  // GET /admin/configuracoes → CONFIG ou null
  config: async () => adminRequest("GET", "/admin/configuracoes"),

  /* ---------- escrita ---------- */

  // POST /salas
  criarSala: async (sala) => adminRequest("POST", "/salas", sala),

  // PUT /salas/:id
  editarSala: async (id, sala) => adminRequest("PUT", `/salas/${id}`, sala),

  // DELETE /salas/:id
  excluirSala: async (id) => adminRequest("DELETE", `/salas/${id}`),

  // PATCH /admin/reservas/:id/status { status: "Aprovada" }
  aprovarReserva: async (id) =>
    adminRequest("PATCH", `/admin/reservas/${id}/status`, { status: "Aprovada" }),

  // PATCH /admin/reservas/:id/status { status: "Recusada", motivoRecusa }
  recusarReserva: async (id, motivoRecusa) =>
    adminRequest("PATCH", `/admin/reservas/${id}/status`, { status: "Recusada", motivoRecusa }),

  // PATCH /admin/reservas/:id/status { status: "Cancelada", motivoCancelamento }
  cancelarReserva: async (id, motivoCancelamento) =>
    adminRequest("PATCH", `/admin/reservas/${id}/status`, { status: "Cancelada", motivoCancelamento }),

  // PUT /admin/usuarios/:id
  editarUsuario: async (id, dados) => adminRequest("PUT", `/admin/usuarios/${id}`, dados),

  // PATCH /admin/usuarios/:id { ativo }
  alterarAtivoUsuario: async (id, ativo) =>
    adminRequest("PATCH", `/admin/usuarios/${id}`, { ativo }),

  // PATCH /admin/usuarios/:id/aprovar — aceita um cadastro pendente:
  // a conta é ativada e o professor já pode entrar no sistema.
  aprovarCadastro: async (id) =>
    adminRequest("PATCH", `/admin/usuarios/${id}/aprovar`),

  // PATCH /admin/usuarios/:id/recusar { motivo? } — recusa um cadastro:
  // a conta continua sem acesso e o professor fica sabendo (notificação).
  recusarCadastro: async (id, motivo) =>
    adminRequest("PATCH", `/admin/usuarios/${id}/recusar`, { motivo }),

  // POST /admin/usuarios { nome, usuario, email, senha, cpf, nascimento,
  // telefone, cargo, perfil, turmas: [id...] } — CRIA uma conta de
  // docente/coordenador já aprovada e ativa (versão 2.4).
  criarUsuario: async (dados) => adminRequest("POST", "/admin/usuarios", dados),

  // GET /admin/turmas → [{ id, nome, turno, curso, criadaEm, docentes: [] }]
  turmas: async () => adminRequest("GET", "/admin/turmas"),

  // POST /admin/turmas { nome, turno?, curso?, professor, dataInicio,
  // dataFim?, alunos?, salaId?, dias: [0..6]?, docentes: [id...] } —
  // o professor responsável (e os extras) recebem uma notificação de
  // nova turma; nos dias marcados a sala fica ocupada para a turma.
  criarTurma: async (turma) => adminRequest("POST", "/admin/turmas", turma),

  // PUT /admin/turmas/:id — a lista de docentes substitui o vínculo atual
  editarTurma: async (id, turma) => adminRequest("PUT", `/admin/turmas/${id}`, turma),

  // DELETE /admin/turmas/:id — a turma sai do sistema; as contas dos
  // docentes continuam, só perdem esse vínculo.
  excluirTurma: async (id) => adminRequest("DELETE", `/admin/turmas/${id}`),

  // PATCH /admin/notificacoes/:id { lida: true }  (id = null → todas)
  marcarNotificacaoLida: async (id) => {
    if (id === null || id === undefined) {
      return adminRequest("PATCH", "/notificacoes/lidas");
    }
    return adminRequest("PATCH", `/admin/notificacoes/${id}`, { lida: true });
  },

  // POST /admin/historico (o back-end também registra ações sozinho)
  registrarHistorico: async (entrada) =>
    adminRequest("POST", "/admin/historico", entrada),

  // PUT /admin/configuracoes
  salvarConfig: async (config) => adminRequest("PUT", "/admin/configuracoes", config)
};
