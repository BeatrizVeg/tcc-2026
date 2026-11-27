"""Conexão com o banco de dados MySQL.

=====================================================================
  CONFIGURE AQUI OS DADOS DO SEU MySQL (é o único lugar do projeto)
=====================================================================

O erro "Access denied for user 'root'@'localhost'" acontece quando o
usuário/senha abaixo NÃO batem com o seu MySQL.

  1. Abra o dicionário CONFIG abaixo.
  2. Em "password", coloque a senha do root do SEU MySQL
     (a senha que você usa para entrar no phpMyAdmin / Workbench).
  3. Se o seu root não tem senha nenhuma (XAMPP padrão), deixe "".

Você também pode configurar por variáveis de ambiente (opcional):
  DB_HOST, DB_USER, DB_PASS, DB_NAME
As variáveis de ambiente têm prioridade sobre os valores do CONFIG.
"""
import os

import mysql.connector

# ---------------------------------------------------------------------------
# CONFIGURAÇÃO DO BANCO — ALTERE SOMENTE AQUI
# ---------------------------------------------------------------------------
CONFIG = {
    # 127.0.0.1 em vez de "localhost": no Windows, "localhost" primeiro
    # tenta o IPv6 (::1) e só depois cai no IPv4 — cada conexão nova
    # chegava a perder 1 a 3 segundos com isso (LENTIDÃO no painel).
    # 127.0.0.1 vai direto ao ponto. Só mude se o MySQL estiver em
    # outro computador.
    "host":     os.environ.get("DB_HOST", "127.0.0.1"),
    "user":     os.environ.get("DB_USER", "root"),
    "password": os.environ.get("DB_PASS", "Senai@118"),   # ← COLOQUE AQUI A SENHA DO SEU MYSQL
    "database": os.environ.get("DB_NAME", "senai_reservas"),
}


# ---------------------------------------------------------------------------
# Erro amigável do banco
# ---------------------------------------------------------------------------
class ErroBanco(Exception):
    """Erro de conexão/consulta ao MySQL, com mensagem clara em português."""


def _mensagem_amigavel(e):
    """Traduz os erros mais comuns do MySQL para instruções práticas."""
    codigo = getattr(e, "errno", None)
    texto = str(e)
    if codigo == 1146:
        return (
            "Falta uma TABELA no banco (ex.: turmas ou turma_docentes) —\n"
            "        provavelmente ela nunca conseguiu ser criada neste MySQL.\n"
            "        CORREÇÃO: pare o servidor e ligue de novo (python app.py) —\n"
            "        ele cria as tabelas sozinho. Se preferir, rode:\n"
            "        python verificar_banco.py"
        )

    if codigo == 1045 or "Access denied" in texto:
        return (
            "Acesso negado: usuário ou senha do MySQL estão incorretos.\n"
            f"        O sistema tentou entrar com user='{CONFIG['user']}' em '{CONFIG['host']}'.\n"
            "        CORREÇÃO: abra backend/db.py e coloque em \"password\" a senha\n"
            "        do seu MySQL (a mesma do phpMyAdmin/Workbench).\n"
            "        Se o seu root não tem senha (XAMPP padrão), deixe \"\"."
        )
    if codigo == 1049 or "Unknown database" in texto:
        return (
            f"O banco de dados '{CONFIG['database']}' ainda não existe.\n"
            "        CORREÇÃO: importe o arquivo backend/schema.sql no MySQL\n"
            "        (pelo phpMyAdmin: Importar → escolha schema.sql, ou no terminal:\n"
            "        mysql -u root -p < schema.sql)."
        )
    if codigo in (2002, 2003) or "Can't connect" in texto or "Canceled" in texto:
        return (
            "Não foi possível conectar ao servidor MySQL.\n"
            "        CORREÇÃO: verifique se o MySQL está rodando\n"
            "        (XAMPP/WAMP: botão Start no MySQL; Windows: serviços do sistema)."
        )
    if codigo == 1146 or "doesn't exist" in texto:
        return (
            "Falta uma tabela do sistema no banco de dados.\n"
            "        CORREÇÃO: importe o arquivo backend/schema.sql no MySQL\n"
            "        (phpMyAdmin: Importar → schema.sql, ou no terminal:\n"
            "        mysql -u root -p < schema.sql) ou rode: python verificar_banco.py"
        )
    if codigo == 1054 or "Unknown column" in texto:
        return (
            "A tabela do banco está com a estrutura antiga (desatualizada).\n"
            "        CORREÇÃO: pare o servidor e ligue de novo (python app.py) —\n"
            "        ele atualiza a tabela sozinho. Se preferir, rode:\n"
            "        python verificar_banco.py"
        )
    if codigo in (1265, 1406) or "Data truncated" in texto or "Data too long" in texto:
        return (
            "A tabela do banco está com a estrutura antiga e recusou um valor\n"
            "        novo do painel (ex.: Bloco C, Auditório ou foto da sala).\n"
            "        CORREÇÃO: pare o servidor e ligue de novo (python app.py) —\n"
            "        ele atualiza a tabela sozinho. Se preferir, rode:\n"
            "        python verificar_banco.py"
        )
    return texto


# ESTOQUE de conexões (pool): as conexões que terminaram de ser usadas
# ficam guardadas aqui (até TAMANHO_DO_POOL) para a próxima requisição
# reaproveitar, em vez de abrir uma nova e pagar de novo o "aperto de
# mão" com o MySQL — no XAMPP isso custava de 1 a 3 segundos POR PÁGINA.
#
# Feito à mão em vez do MySQLConnectionPool de propósito: o pool oficial
# abre as 5 conexões de uma vez no início e NÃO confere se elas continuam
# vivas na hora de entregar — uma conexão que morreu (timeout do servidor,
# XAMPP reiniciado) voltava como "MySQL Connection not available" para o
# usuário (era o [AVISO] que aparecia ao ligar o servidor). Aqui cada
# conexão é testada com ping (e reconecta sozinha se estiver caída) antes
# de ser usada.
import threading as _threading

TAMANHO_DO_POOL = 5
_conexoes_livres = []                       # conexões abertas à espera de uso
_trava_do_estoque = _threading.Lock()       # 1 página por vez mexe no estoque


def _nova_conexao():
    """Pega do estoque uma conexão TESTADA (viva); se não houver, abre uma
    nova. Conexão morta no estoque é descartada, nunca entregue."""
    while True:
        with _trava_do_estoque:
            conn = _conexoes_livres.pop() if _conexoes_livres else None
        if conn is None:
            break
        try:
            conn.ping(reconnect=True, attempts=2, delay=0)  # reviva se caiu
            return conn                                     # viva: pode usar
        except mysql.connector.Error:
            try:
                conn.close()                                # morta de vez: fora
            except mysql.connector.Error:
                pass
    try:
        return mysql.connector.connect(**CONFIG)
    except mysql.connector.Error as e:
        raise ErroBanco(_mensagem_amigavel(e)) from e


def devolver_conexao(conn):
    """Devolve a conexão ao estoque para a próxima requisição reutilizar
    (quem passar do limite TAMANHO_DO_POOL é fechada de verdade)."""
    if conn is None:
        return
    try:
        conn.rollback()     # encerra transação esquecida (SELECT a meio etc.)
    except mysql.connector.Error:
        pass
    with _trava_do_estoque:
        if len(_conexoes_livres) < TAMANHO_DO_POOL:
            _conexoes_livres.append(conn)
            return
    try:
        conn.close()
    except mysql.connector.Error:
        pass


def _conexao_morta(e):
    """True quando o erro indica que a conexão morreu no meio (servidor
    caiu, timeout) — vale trocar por outra e repetir a consulta."""
    texto = str(e)
    return ("not available" in texto
            or "Lost connection" in texto
            or "gone away" in texto
            or getattr(e, "errno", None) in (2006, 2013, 2055))


def _conexao_recente(vieja):
    """Troca uma conexão morta por outra viva (fechando a velha de vez,
    sem devolvê-la ao estoque; atualiza também a conexão do Flask)."""
    try:
        vieja.close()
    except mysql.connector.Error:
        pass
    nova = _nova_conexao()
    try:
        from flask import g, has_app_context
        if has_app_context():
            g.conn_banco = nova
    except ImportError:
        pass
    return nova


def conectar():
    """Abre (ou reaproveita) a conexão com o MySQL.

    No site (Flask): UMA conexão por requisição, reutilizada por todas as
    consultas da página — muito mais rápido do que abrir uma para cada
    consulta. O app.py fecha a conexão no fim da requisição.

    Fora do Flask (scripts como criar_admin.py): conexão nova a cada chamada.
    Em caso de falha levanta ErroBanco, com instruções claras.
    """
    try:
        from flask import g, has_app_context
        if has_app_context():
            if "conn_banco" not in g:
                g.conn_banco = _nova_conexao()
            return g.conn_banco
    except ImportError:
        pass
    return _nova_conexao()


def testar_conexao():
    """Testa a conexão no início do programa e devolve (ok, mensagem)."""
    try:
        devolver_conexao(conectar())   # fica no estoque para as próximas
        return True, None
    except ErroBanco as e:
        return False, str(e)


# ---------------------------------------------------------------------------
# Atualização automática de bancos antigos (coluna "usuario")
# ---------------------------------------------------------------------------
def _coluna_faltando(e):
    """True quando o erro 1054 indica que uma coluna conhecida não existe.

    Acontece quando o banco foi criado numa versão anterior do sistema
    e a tabela ficou com a estrutura antiga.
    """
    return getattr(e, "errno", None) == 1054


def _consertar_coluna(e, conn):
    """Se a coluna que faltou é uma que sabemos criar, cria agora e
    devolve True (a consulta pode ser repetida logo em seguida).

    Colunas que o sistema já atualiza sozinho em bancos antigos:
      - usuarios.usuario        (login por nome de usuário)
      - usuarios.status_cadastro (aprovação de cadastros pelo admin)
      - notificacoes.ref_usuario_id (ligar a notificação ao cadastro novo)
      - notificacoes.categoria / lida (notificações por tipo e não lidas)
      - reservas.data_fim       (reserva de longa duração: data final)

    Além das colunas, um erro 1146 (TABELA faltando, ex.: turma_docentes
    que não conseguiu ser criada) também é consertado aqui.
    """
    if getattr(e, "errno", None) == 1146:
        return garantir_tabelas_turmas(conn)   # cria turmas/turma_docentes agora
    if not _coluna_faltando(e):
        return False
    texto = str(e)
    # 1º: conserto específico da coluna que faltou (rápido e cirúrgico)…
    if "'usuario'" in texto:
        return garantir_coluna_usuario(conn)
    if "'status_cadastro'" in texto:
        return garantir_coluna_status_cadastro(conn)
    if "'ref_usuario_id'" in texto:
        return garantir_coluna_ref_usuario(conn)
    if "'categoria'" in texto or "'lida'" in texto:
        return garantir_colunas_notificacoes(conn)
    if "'data_fim'" in texto:
        return garantir_coluna_data_fim(conn)
    # 2º: coluna desconhecida — roda TODOS os consertos (são baratos:
    # cada um confere SHOW COLUMNS antes de alterar; e são todos à prova
    # de repetição). É o que conserta qualquer tabela antiga de uma vez,
    # sem precisar descobrir qual coluna faltou.
    mudou = False
    for consertar in (garantir_coluna_usuario, garantir_coluna_status_cadastro,
                      garantir_coluna_ref_usuario, garantir_colunas_notificacoes,
                      garantir_coluna_data_fim, garantir_colunas_salas,
                      garantir_colunas_turmas):
        try:
            if consertar(conn):
                mudou = True
        except mysql.connector.Error:
            pass    # esse conserto não se aplica: segue para o próximo
    return mudou


def _coluna_usuario_faltando(e):
    """True quando o erro indica que a coluna 'usuario' não existe.

    Acontece quando o banco foi criado numa versão anterior do sistema
    (sem login por nome de usuário) e a tabela usuarios ficou antiga.
    """
    return _coluna_faltando(e) and "'usuario'" in str(e)


def garantir_coluna_usuario(conn=None):
    """Cria a coluna 'usuario' da tabela usuarios se ela não existir.

    É o que permite o login por NOME DE USUÁRIO (além do e-mail).
    Bancos criados antes desta versão não têm a coluna — aqui a tabela
    é atualizada sozinha, sem precisar importar nada à mão.

    Devolve True se a coluna foi criada agora (False se já existia).
    """
    propria = conn is None          # conexão própria? então fechamos no fim
    if propria:
        conn = conectar()
    try:
        cur = conn.cursor()
        try:
            cur.execute("SHOW COLUMNS FROM usuarios LIKE 'usuario'")
            ja_tem = cur.fetchone() is not None
        except mysql.connector.Error as e:
            if getattr(e, "errno", None) == 1146:   # a tabela usuarios nem existe
                return False
            raise
        if ja_tem:
            return False

        # Mesma migração do verificar_banco.py, em 3 passos:
        cur.execute("ALTER TABLE usuarios ADD COLUMN usuario VARCHAR(30) UNIQUE AFTER email")
        # 1) usuários antigos ganham o login igual à parte do e-mail antes do @
        cur.execute("UPDATE usuarios SET usuario = SUBSTRING_INDEX(email, '@', 1) "
                    "WHERE usuario IS NULL")
        # 2) se dois e-mails gerarem o mesmo usuário, o mais recente ganha um sufixo
        cur.execute("UPDATE usuarios u1 JOIN usuarios u2 "
                    "ON u1.usuario = u2.usuario AND u1.id < u2.id "
                    "SET u2.usuario = CONCAT(u2.usuario, '_', u2.id)")
        conn.commit()
        return True
    finally:
        if propria:
            conn.close()


def garantir_coluna_status_cadastro(conn=None):
    """Cria a coluna 'status_cadastro' da tabela usuarios se faltar.

    Guarda a situação do cadastro de cada professor:
      NULL / 'aprovado' → conta liberada (entrar normalmente);
      'pendente'        → aguardando o administrador aceitar;
      'recusado'        → cadastro recusado pelo administrador.

    Bancos antigos não têm essa coluna — aqui ela é criada sozinha.
    As contas ANTIGAS ficam com NULL, que vale como aprovado: ninguém
    perde o acesso por causa da atualização.

    Devolve True se a coluna foi criada agora (False se já existia).
    """
    propria = conn is None
    if propria:
        conn = conectar()
    try:
        cur = conn.cursor()
        try:
            cur.execute("SHOW COLUMNS FROM usuarios LIKE 'status_cadastro'")
            ja_tem = cur.fetchone() is not None
        except mysql.connector.Error as e:
            if getattr(e, "errno", None) == 1146:   # a tabela nem existe
                return False
            raise
        if ja_tem:
            return False
        cur.execute("ALTER TABLE usuarios ADD COLUMN status_cadastro VARCHAR(10) NULL DEFAULT NULL")
        conn.commit()
        return True
    finally:
        if propria:
            conn.close()


def garantir_coluna_ref_usuario(conn=None):
    """Cria a coluna 'ref_usuario_id' da tabela notificacoes se faltar.

    Guarda, na notificação de NOVO CADASTRO, o id do professor que
    aguarda aprovação — é o que permite ao painel do administrador
    mostrar os botões Aprovar / Recusar direto na notificação.

    Bancos antigos não têm essa coluna — aqui ela é criada sozinha
    (as notificações antigas ficam com NULL e continuam valendo).

    Devolve True se a coluna foi criada agora (False se já existia).
    """
    propria = conn is None
    if propria:
        conn = conectar()
    try:
        cur = conn.cursor()
        try:
            cur.execute("SHOW COLUMNS FROM notificacoes LIKE 'ref_usuario_id'")
            ja_tem = cur.fetchone() is not None
        except mysql.connector.Error as e:
            if getattr(e, "errno", None) == 1146:   # a tabela nem existe
                return False
            raise
        if ja_tem:
            return False
        cur.execute("ALTER TABLE notificacoes ADD COLUMN ref_usuario_id INT NULL DEFAULT NULL")
        conn.commit()
        return True
    finally:
        if propria:
            conn.close()


# Colunas que a tabela "notificacoes" precisa (além das originais
# usuario_id/titulo/mensagem/criada_em). Bancos criados em versões
# antigas podem estar sem elas — e aí TODA notificação falhava: as de
# aprovação/recusa de reserva nunca chegavam ao docente e o CADASTRO
# DE TURMAS dava erro no servidor logo depois de gravar a turma (a
# notificação aos docentes era a última etapa do cadastro).
COLUNAS_NOTIFICACOES = (
    # (coluna, definição SQL para ADD COLUMN)
    ("categoria", "VARCHAR(40) NULL DEFAULT 'sistema'"),
    ("lida", "TINYINT(1) NOT NULL DEFAULT 0"),
    ("ref_usuario_id", "INT NULL DEFAULT NULL"),
)


def garantir_colunas_notificacoes(conn=None):
    """Cria sozinho as colunas novas da tabela "notificacoes" em bancos
    antigos: categoria (reserva/sistema/avisos), lida (controle de não
    lidas) e ref_usuario_id (aprovar/recusar cadastro pela notificação).

    É o que mantém as NOTIFICAÇÕES funcionando em bancos criados em
    versões anteriores, sem mexer no MySQL à mão.

    Devolve True se alguma coluna foi criada agora (False se já estavam
    todas lá).
    """
    propria = conn is None
    if propria:
        conn = conectar()
    try:
        cur = conn.cursor()
        try:
            cur.execute("SELECT 1 FROM notificacoes LIMIT 1")
        except mysql.connector.Error as e:
            if getattr(e, "errno", None) == 1146:   # a tabela nem existe ainda
                return False
            raise
        mudou = False
        for coluna, definicao in COLUNAS_NOTIFICACOES:
            cur.execute("SHOW COLUMNS FROM notificacoes LIKE %s", (coluna,))
            if cur.fetchone() is None:
                cur.execute(f"ALTER TABLE notificacoes ADD COLUMN {coluna} {definicao}")
                mudou = True
        if mudou:
            conn.commit()
        return mudou
    finally:
        if propria:
            conn.close()


def garantir_coluna_data_fim(conn=None):
    """Cria a coluna 'data_fim' da tabela reservas se ela não existir.

    Guarda a DATA FINAL de reservas de longa duração (cursos técnicos
    e afins que ocupam a sala por meses, ex.: jan/2027 a dez/2028).
    Reservas comuns (um dia só) continuam com NULL — todo o resto do
    sistema funciona igual usando COALESCE(data_fim, data).

    Bancos antigos não têm essa coluna — aqui ela é criada sozinha.

    Devolve True se a coluna foi criada agora (False se já existia).
    """
    propria = conn is None
    if propria:
        conn = conectar()
    try:
        cur = conn.cursor()
        try:
            cur.execute("SHOW COLUMNS FROM reservas LIKE 'data_fim'")
            ja_tem = cur.fetchone() is not None
        except mysql.connector.Error as e:
            if getattr(e, "errno", None) == 1146:   # a tabela reservas nem existe
                return False
            raise
        if ja_tem:
            return False
        cur.execute("ALTER TABLE reservas ADD COLUMN data_fim DATE NULL DEFAULT NULL AFTER data")
        conn.commit()
        return True
    finally:
        if propria:
            conn.close()


def garantir_coluna_imagem(conn=None):
    """Amplia a coluna 'imagem' da tabela salas para caber fotos.

    A foto da sala é enviada pelo painel do admin como base64 (um texto
    longo). Bancos antigos têm essa coluna como VARCHAR(500), pequena
    demais — aqui ela passa a ser MEDIUMTEXT, sem mexer no MySQL à mão.

    Devolve True se a coluna foi alterada agora (False se já estava OK).
    """
    propria = conn is None          # conexão própria? então fechamos no fim
    if propria:
        conn = conectar()
    try:
        cur = conn.cursor()
        try:
            cur.execute("SHOW COLUMNS FROM salas LIKE 'imagem'")
            linha = cur.fetchone()
        except mysql.connector.Error as e:
            if getattr(e, "errno", None) == 1146:   # a tabela salas nem existe
                return False
            raise
        if linha is None:
            return False
        tipo = linha[1] if not isinstance(linha, dict) else (linha.get("Type") or "")
        if "mediumtext" in str(tipo).lower():
            return False
        cur.execute("ALTER TABLE salas MODIFY imagem MEDIUMTEXT")
        conn.commit()
        return True
    finally:
        if propria:
            conn.close()


# Colunas que a tabela "salas" precisa para o cadastro/edição do painel
# (a "nome" já nasce com a tabela). Bancos criados em versões antigas
# podem estar sem alguma delas — o cadastro de salas falhava com
# "Unknown column" sem uma correção automática.
COLUNAS_SALAS = (
    # (coluna, definição SQL para ADD COLUMN)
    ("numero",     "VARCHAR(20) NULL"),
    ("piso",       "VARCHAR(20) NULL"),
    ("capacidade", "INT NULL"),
    ("descricao",  "TEXT NULL"),
    ("imagem",     "MEDIUMTEXT NULL"),
    ("disponivel", "TINYINT(1) NOT NULL DEFAULT 1"),
    ("bloco",      "ENUM('A','B','C') NOT NULL DEFAULT 'A'"),
    ("tipo",       "ENUM('Salas de aula','Laboratórios','Espaços de convivência',"
                   "'Auditório','Outros') NOT NULL DEFAULT 'Outros'"),
)

# Valores que o painel oferece nos selects de Bloco e Tipo de espaço:
# se o ENUM da tabela antiga não tiver algum deles (ex.: Bloco C,
# Auditório), salvar a sala falhava com "Data truncated for column".
BLOCOS_SALAS = ("A", "B", "C")
TIPOS_SALAS = ("Salas de aula", "Laboratórios", "Espaços de convivência",
               "Auditório", "Outros")


def garantir_colunas_salas(conn=None):
    """Conserta sozinho a tabela "salas" de bancos antigos.

    Cria as colunas que faltam (numero, piso, capacidade, descricao,
    imagem, disponivel, bloco, tipo) e amplia os ENUMs de bloco/tipo
    para aceitar TODOS os valores que o painel oferece hoje. É o que
    mantém o CADASTRO DE SALAS funcionando em bancos criados em
    versões anteriores, sem mexer no MySQL à mão.

    Devolve True se algo foi corrigido agora (False se já estava OK).
    """
    propria = conn is None
    if propria:
        conn = conectar()
    try:
        cur = conn.cursor()
        try:
            cur.execute("SELECT 1 FROM salas LIMIT 1")
        except mysql.connector.Error as e:
            if getattr(e, "errno", None) == 1146:   # a tabela nem existe ainda
                return False
            raise
        mudou = False
        # 1) colunas que faltam
        for coluna, definicao in COLUNAS_SALAS:
            cur.execute("SHOW COLUMNS FROM salas LIKE %s", (coluna,))
            if cur.fetchone() is None:
                cur.execute(f"ALTER TABLE salas ADD COLUMN {coluna} {definicao}")
                mudou = True
        # 2) ENUM de bloco/tipo precisa conter todos os valores do painel
        cur.execute("SHOW COLUMNS FROM salas LIKE 'bloco'")
        linha = cur.fetchone()
        if linha is not None:
            tipo_atual = str(linha[1] if not isinstance(linha, dict)
                             else (linha.get("Type") or "")).lower()
            if not all(b.lower() in tipo_atual for b in BLOCOS_SALAS):
                cur.execute("ALTER TABLE salas MODIFY bloco "
                            "ENUM('A','B','C') NOT NULL")
                mudou = True
        cur.execute("SHOW COLUMNS FROM salas LIKE 'tipo'")
        linha = cur.fetchone()
        if linha is not None:
            tipo_atual = str(linha[1] if not isinstance(linha, dict)
                             else (linha.get("Type") or "")).lower()
            if not all(t.lower() in tipo_atual for t in TIPOS_SALAS):
                cur.execute("ALTER TABLE salas MODIFY tipo ENUM("
                            "'Salas de aula','Laboratórios','Espaços de convivência',"
                            "'Auditório','Outros') NOT NULL")
                mudou = True
        # 3) equipamentos por sala (a criação das salas usa esta tabela)
        cur.execute(
            """CREATE TABLE IF NOT EXISTS sala_equipamentos (
                 id       INT AUTO_INCREMENT PRIMARY KEY,
                 sala_id  INT NOT NULL,
                 nome     VARCHAR(80) NOT NULL,
                 FOREIGN KEY (sala_id) REFERENCES salas(id) ON DELETE CASCADE)""")
        conn.commit()
        return mudou
    finally:
        if propria:
            conn.close()


def garantir_tabelas_turmas(conn=None):
    """Cria as tabelas de TURMAS em bancos que foram criados antes
    desta versão (2.4) — sem nenhum comando manual no MySQL.

    turmas          → a turma em si (nome, turno, curso)
    turma_docentes  → vínculo docente ↔ turma (uma turma pode ter
                      vários docentes e um docente várias turmas)

    Devolve True se alguma tabela foi criada agora (False se já existiam).
    """
    propria = conn is None
    if propria:
        conn = conectar()
    criou = False
    try:
        cur = conn.cursor()
        try:
            cur.execute("SHOW TABLES LIKE 'turmas'")
            tem_turmas = cur.fetchone() is not None
            cur.execute("SHOW TABLES LIKE 'turma_docentes'")
            tem_vinculo = cur.fetchone() is not None
        except mysql.connector.Error as e:
            if getattr(e, "errno", None) == 1049:   # o banco nem existe ainda
                return False
            raise
        if not tem_turmas:
            cur.execute(
                """CREATE TABLE turmas (
                     id           INT AUTO_INCREMENT PRIMARY KEY,
                     nome         VARCHAR(80) NOT NULL UNIQUE,
                     turno        VARCHAR(20) NULL,
                     curso        VARCHAR(80) NULL,
                     professor_id INT NULL,
                     data_inicio  DATE NULL,
                     data_fim     DATE NULL,
                     alunos       INT NULL,
                     sala_id      INT NULL,
                     dias         VARCHAR(30) NULL,
                     reserva_id   INT NULL DEFAULT NULL,
                     criado_em    DATETIME DEFAULT CURRENT_TIMESTAMP)""")
            criou = True
        if not tem_vinculo:
            # SEM FOREIGN KEY de propósito: em bancos criados no phpMyAdmin
            # (XAMPP) o usuarios.id costuma ser INT UNSIGNED, e o MySQL
            # RECUSA a criação da tabela por incompatibilidade de tipo
            # (erro 3780) — a tabela nunca era criada e TODA ação com
            # turmas dava "erro no servidor". Sem a FK a tabela é criada
            # em qualquer banco; o sistema apaga os vínculos por conta
            # própria ao excluir turma/docente (apagar_turmas_docentes).
            cur.execute(
                """CREATE TABLE turma_docentes (
                     turma_id   INT NOT NULL,
                     usuario_id INT NOT NULL,
                     PRIMARY KEY (turma_id, usuario_id))""")
            criou = True
        if criou:
            conn.commit()
        return criou
    finally:
        if propria:
            conn.close()


COLUNAS_TURMAS_25 = (
    # (coluna, definição SQL) — campos do curso da turma (versões 2.5/2.6)
    ("professor_id", "INT NULL"),
    ("data_inicio",  "DATE NULL"),
    ("data_fim",     "DATE NULL"),
    ("alunos",       "INT NULL"),
    ("sala_id",      "INT NULL"),
    ("dias",         "VARCHAR(30) NULL"),
    # v2.18: turma que nasceu de uma RESERVA DE LONGA DURAÇÃO do docente
    # (NULL = turma criada pelo administrador). Serve para não duplicar a
    # turma, para removê-la quando a reserva é recusada/cancelada e para
    # não bloquear a própria reserva que a criou.
    ("reserva_id",   "INT NULL DEFAULT NULL"),
)


def garantir_colunas_turmas(conn=None):
    """Acrescenta às turmas os campos do curso (professor, datas,
    quantidade de alunos, sala e a reserva que originou a turma) em
    bancos criados na versão 2.4, sem nenhum comando manual no MySQL.

    Devolve True se alguma coluna foi criada agora (False se já existiam).
    """
    propria = conn is None
    if propria:
        conn = conectar()
    criou = False
    try:
        cur = conn.cursor()
        try:
            cur.execute("SHOW COLUMNS FROM turmas")
            existentes = {linha[0] if not isinstance(linha, dict) else linha.get("Field")
                          for linha in cur.fetchall()}
        except mysql.connector.Error as e:
            if getattr(e, "errno", None) == 1146:   # a tabela turmas nem existe
                return False
            raise
        for coluna, definicao in COLUNAS_TURMAS_25:
            if coluna not in existentes:
                cur.execute(f"ALTER TABLE turmas ADD COLUMN {coluna} {definicao}")
                criou = True
        if criou:
            conn.commit()
        return criou
    finally:
        if propria:
            conn.close()


# ---------------------------------------------------------------------------
# Índices de desempenho (v2.15): as listas do painel ordenam/ filtram pelas
# colunas abaixo; sem índice o MySQL varre a tabela inteira a cada tela —
# invisível com 10 reservas, mas cada vez mais lento conforme o uso cresce.
# ---------------------------------------------------------------------------
INDICES = (
    # (tabela, nome_do_indice, colunas, mensagem_de_tabela_ausente_ignorada)
    ("reservas", "idx_reservas_data", "(data, inicio)"),
    ("notificacoes", "idx_notif_usuario_data", "(usuario_id, criada_em)"),
    ("historico", "idx_historico_criado_em", "(criado_em)"),
    ("turma_docentes", "idx_vinculo_usuario", "(usuario_id)"),
    ("sala_equipamentos", "idx_equip_sala", "(sala_id)"),
)


def garantir_indices(conn=None):
    """Cria os índices de desempenho se ainda não existirem.

    À prova de repetição (confere SHOW INDEX antes de criar) e ignora
    bancos onde alguma tabela ainda não existe. Devolve True se criou
    pelo menos um índice agora.
    """
    propria = conn is None
    if propria:
        conn = conectar()
    criou = False
    try:
        cur = conn.cursor()
        for tabela, nome, colunas in INDICES:
            try:
                cur.execute(f"SHOW INDEX FROM {tabela}")
                existentes = {linha[2] if not isinstance(linha, dict)
                              else linha.get("Key_name") for linha in cur.fetchall()}
            except mysql.connector.Error:
                continue            # tabela ainda não existe: pula esta
            if nome not in existentes:
                try:
                    cur.execute(f"CREATE INDEX {nome} ON {tabela} {colunas}")
                    criou = True
                except mysql.connector.Error:
                    pass            # índice já criado por outra instância: segue
        if criou:
            conn.commit()
        return criou
    finally:
        if propria:
            conn.close()


# ---------------------------------------------------------------------------
# Funções usadas pelo app.py
# ---------------------------------------------------------------------------
def _fechar_se_fora_do_site(conn):
    """No site quem devolve a conexão ao estoque é o app.py (no fim da
    requisição); fora do Flask (scripts), devolvemos aqui mesmo."""
    try:
        from flask import has_app_context
        if has_app_context():
            return
    except ImportError:
        pass
    devolver_conexao(conn)


def consultar(sql, params=(), um=False):
    """SELECT: devolve lista de dicionários (ou um só, se um=True).

    Se o banco for antigo e faltar alguma coluna que o sistema sabe
    criar ('usuario', 'status_cadastro'), ela é criada na hora e a
    consulta é repetida — tudo funciona sem manutenção manual.
    """
    conn = conectar()
    try:
        cur = conn.cursor(dictionary=True)
        try:
            cur.execute(sql, params)
            return cur.fetchone() if um else cur.fetchall()
        except mysql.connector.Error as e:
            if _conexao_morta(e):
                # a conexão morreu no meio (servidor reiniciou, timeout):
                # troca por outra viva e repete — o usuário nem percebe
                conn = _conexao_recente(conn)
                cur = conn.cursor(dictionary=True)
                cur.execute(sql, params)
                return cur.fetchone() if um else cur.fetchall()
            if _consertar_coluna(e, conn):
                cur.execute(sql, params)   # coluna criada agora: tenta de novo
                return cur.fetchone() if um else cur.fetchall()
            raise ErroBanco(_mensagem_amigavel(e)) from e
    finally:
        _fechar_se_fora_do_site(conn)


def executar(sql, params=()):
    """INSERT/UPDATE/DELETE: devolve o id da linha inserida (ou None).

    Também conserta sozinho o banco antigo que esteja sem alguma das
    colunas que o sistema cria automaticamente.
    """
    conn = conectar()
    try:
        cur = conn.cursor()
        try:
            cur.execute(sql, params)
            conn.commit()
            return cur.lastrowid
        except mysql.connector.Error as e:
            if _conexao_morta(e):
                # conexão morta no meio: troca por outra e repete
                conn = _conexao_recente(conn)
                cur = conn.cursor()
                cur.execute(sql, params)
                conn.commit()
                return cur.lastrowid
            conn.rollback()
            if _consertar_coluna(e, conn):
                cur.execute(sql, params)
                conn.commit()
                return cur.lastrowid
            raise ErroBanco(_mensagem_amigavel(e)) from e
    finally:
        _fechar_se_fora_do_site(conn)
