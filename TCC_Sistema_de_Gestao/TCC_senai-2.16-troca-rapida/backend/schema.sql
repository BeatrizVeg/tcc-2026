-- Cria a base de dados
CREATE DATABASE IF NOT EXISTS senai_reservas  -- IF NOT EXIXTS: condição de segurança. 
  CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;

USE senai_reservas;

-- Tabela de USUARIOS
CREATE TABLE IF NOT EXISTS usuarios (
  id          INT AUTO_INCREMENT PRIMARY KEY,
  nome        VARCHAR(120) NOT NULL,
  usuario     VARCHAR(30) NOT NULL UNIQUE,   -- nome de usuário: login alternativo ao e-mail
  email       VARCHAR(160) NOT NULL UNIQUE,
  cpf         VARCHAR(14),
  nascimento  DATE,
  telefone    VARCHAR(20),
  matricula   VARCHAR(30),  -- não é mais pedido no cadastro (mantido por compatibilidade)
  cargo       VARCHAR(60) DEFAULT 'Professor',
  perfil      ENUM('professor','admin') NOT NULL DEFAULT 'professor',
  foto        MEDIUMTEXT,
  ativo       TINYINT(1) NOT NULL DEFAULT 1,
  -- Aprovação de cadastro pelo administrador:
  --   'pendente'  = aguardando o admin aceitar (a conta nasce assim)
  --   'aprovado'  = admin aceitou (a conta pode entrar)
  --   'recusado'  = admin recusou (a conta não entra)
  -- NULL = conta antiga (antes desta versão) — vale como aprovada.
  status_cadastro VARCHAR(10) DEFAULT NULL,
  senha_hash  VARCHAR(255) NOT NULL,
  criado_em   DATETIME DEFAULT CURRENT_TIMESTAMP
);

-- tabela de SALAS
CREATE TABLE IF NOT EXISTS salas (
  id          INT AUTO_INCREMENT PRIMARY KEY,
  nome        VARCHAR(100) NOT NULL,
  numero      VARCHAR(20),
  bloco       ENUM('A','B','C') NOT NULL,
  piso        VARCHAR(20),
  tipo        ENUM('Salas de aula','Laboratórios','Espaços de convivência','Auditório','Outros') NOT NULL,
  capacidade  INT,
  descricao   TEXT,
  imagem      MEDIUMTEXT,   -- foto da sala (texto longo: aceita imagem base64)
  disponivel  TINYINT(1) NOT NULL DEFAULT 1
);

-- tabela de SALA_EQUIPAMENTOS
CREATE TABLE IF NOT EXISTS sala_equipamentos (
  id       INT AUTO_INCREMENT PRIMARY KEY,
  sala_id  INT NOT NULL,
  nome     VARCHAR(80) NOT NULL,
  FOREIGN KEY (sala_id) REFERENCES salas(id) ON DELETE CASCADE
);

-- tabela de RESERVAS
CREATE TABLE IF NOT EXISTS reservas (
  id              INT AUTO_INCREMENT PRIMARY KEY,
  usuario_id      INT NOT NULL,
  sala_id         INT NOT NULL,
  data            DATE NOT NULL,
  -- DATA FINAL de reservas de longa duração (cursos técnicos e afins
  -- que ocupam a sala por meses, ex.: jan/2027 a dez/2028).
  -- NULL = reserva comum de um dia só (vale a própria coluna data).
  data_fim        DATE NULL DEFAULT NULL,
  inicio          TIME NOT NULL,
  fim             TIME NOT NULL,
  turma           VARCHAR(60),
  finalidade      VARCHAR(200),
  pessoas         INT,
  observacoes     TEXT,
  foto_professor  MEDIUMTEXT NOT NULL,
  status          ENUM('Em análise','Aprovada','Confirmada','Recusada','Cancelada')
                  NOT NULL DEFAULT 'Em análise',
  motivo_recusa   TEXT,
  motivo_cancelamento TEXT,
  criada_em       DATETIME DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY (usuario_id) REFERENCES usuarios(id),
  FOREIGN KEY (sala_id) REFERENCES salas(id),
  INDEX idx_sala_data (sala_id, data)
);

-- tabela de NOTIFICACOES
CREATE TABLE IF NOT EXISTS notificacoes (
  id          INT AUTO_INCREMENT PRIMARY KEY,
  usuario_id  INT NOT NULL,
  titulo      VARCHAR(120) NOT NULL,
  mensagem    TEXT,
  categoria   VARCHAR(40) DEFAULT 'sistema',
  -- Notificações de NOVO CADASTRO: id do professor que aguarda a
  -- aprovação. É o que liga os botões Aprovar / Recusar do painel
  -- do admin à conta certa (NULL nas demais notificações).
  ref_usuario_id INT NULL DEFAULT NULL,
  lida        TINYINT(1) NOT NULL DEFAULT 0,
  criada_em   DATETIME DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY (usuario_id) REFERENCES usuarios(id) ON DELETE CASCADE
);

-- tabela de HISTORICO (ações do administrador) 
CREATE TABLE IF NOT EXISTS historico (
  id          INT AUTO_INCREMENT PRIMARY KEY,
  tipo        ENUM('Aprovação','Recusa','Cancelamento','Alteração') NOT NULL,
  descricao   TEXT,
  autor       VARCHAR(120),
  criado_em   DATETIME DEFAULT CURRENT_TIMESTAMP
);

-- tabela de CONFIGURACOES (horários e regras de reserva) -----FAZER----
CREATE TABLE IF NOT EXISTS configuracoes (
  id                    INT AUTO_INCREMENT PRIMARY KEY,
  dias                  VARCHAR(20) DEFAULT '1,2,3,4,5',
  abertura              TIME DEFAULT '07:00',
  fechamento            TIME DEFAULT '22:00',
  duracao_max_horas     INT DEFAULT 4,
  antecedencia_min_horas INT DEFAULT 24,
  antecedencia_max_dias INT DEFAULT 60
);

INSERT INTO configuracoes (id) VALUES (1) ON DUPLICATE KEY UPDATE id = 1;

-- tabela de TURMAS (criadas pelo administrador no painel)
CREATE TABLE IF NOT EXISTS turmas (
  id        INT AUTO_INCREMENT PRIMARY KEY,
  nome      VARCHAR(80) NOT NULL UNIQUE,
  turno     VARCHAR(20) NULL,   -- Manhã, Tarde, Noite, Integral (ou vazio)
  curso     VARCHAR(80) NULL,   -- ex.: Desenvolvimento de Sistemas
  -- CAMPOS DO CURSO DA TURMA (versão 2.5):
  professor_id INT NULL,        -- docente responsável pela turma
  data_inicio  DATE NULL,       -- primeiro dia do curso
  data_fim     DATE NULL,       -- último dia (NULL = em andamento)
  alunos       INT NULL,        -- quantidade de alunos da turma
  sala_id      INT NULL,        -- sala onde o curso acontece
  dias         VARCHAR(30) NULL,-- dias da semana que a sala fica ocupada (0=Segunda…6=Domingo, ex.: 0,2,4)
  -- v2.18: reserva de LONGA DURAÇÃO que criou esta turma automaticamente.
  -- NULL = turma criada pelo administrador na seção Turmas.
  reserva_id   INT NULL DEFAULT NULL,
  criado_em DATETIME DEFAULT CURRENT_TIMESTAMP
);

-- vínculo DOCENTE ↔ TURMA: uma turma pode ter vários docentes e um
-- docente pode dar aula em várias turmas.
CREATE TABLE IF NOT EXISTS turma_docentes (
  turma_id   INT NOT NULL,
  usuario_id INT NOT NULL,
  PRIMARY KEY (turma_id, usuario_id),
  FOREIGN KEY (turma_id)   REFERENCES turmas(id)    ON DELETE CASCADE,
  FOREIGN KEY (usuario_id) REFERENCES usuarios(id) ON DELETE CASCADE
);

-- dados das salas  ----ARRUMAR COM DADOS CORRETOS----
INSERT INTO salas (nome, bloco, piso, capacidade, descricao) VALUES
 ('Biblioteca', 'A', 'Superior', 40, 'Espaço para aprender e lazer'),
 ('Auditório', 'A', 'Superior', 150, 'Auditório com som e palco.');

-- Equipamentos das salas acima (o primeiro número é o id da sala:
-- 1 = Sala 101, 2 = Laboratório, 3 = Auditório).    ----- ARRUMAR COM DADOS CORRETOS ------
INSERT INTO sala_equipamentos (sala_id, nome) VALUES
 (1,'Computadores'),(1,'Projetor'),(2,'Tripé'),
 (2,'Computador'),(2,'Projetor'),(2,'Caixa de som'),(2,'Ar condicionado'),(2,'Ventilador');

-- ===========================================================================
-- MIGRAÇÃO PARA BANCOS ANTIGOS (criados antes desta versão)
-- ---------------------------------------------------------------------------
-- Se o seu banco já existia antes desta versão, a tabela reservas não tem a
-- coluna "data_fim" (reserva de longa duração) — mas VOCÊ NÃO PRECISA FAZER
-- NADA: ao ligar o servidor (python app.py) ele cria a coluna sozinho.
--
-- Se quiser fazer à mão (phpMyAdmin → SQL, ou terminal mysql -u root -p):
--
--   ALTER TABLE reservas ADD COLUMN data_fim DATE NULL DEFAULT NULL AFTER data;
--
-- Reservas antigas ficam com data_fim = NULL e continuam valendo como
-- reserva de um dia só.
--
-- (Versões anteriores também criavam a coluna "usuario" de usuarios —
--  o servidor cuida disso do mesmo jeito, sem nenhum comando manual.)
--
-- Esta versão (2.4) também precisa das tabelas "turmas" e
-- "turma_docentes" — ao ligar o servidor (python app.py) elas são
-- criadas sozinhas em bancos antigos, sem nenhum comando manual.
-- A versão 2.5 ainda acrescenta colunas à tabela "turmas"
-- (professor_id, data_inicio, data_fim, alunos, sala_id) — também
-- criadas automaticamente ao ligar o servidor.
-- A versão 2.18 acrescenta "dias" e "reserva_id" à tabela "turmas"
-- (dias da semana da turma e a reserva longa que criou a turma).
-- Também é automático: nada a fazer no MySQL.
-- ===========================================================================
