"""Diagnóstico do banco de dados — rode este script se o cadastro/login falhar.

Uso:
  python verificar_banco.py

O script testa, na ordem:
  1. Dependências Python instaladas
  2. Servidor MySQL ligado e acessível
  3. Usuário/senha corretos
  4. Banco 'senai_reservas' criado (oferece criar automaticamente)
  5. Tabelas importadas   (oferece importar schema.sql automaticamente)
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from db import (CONFIG, _mensagem_amigavel, garantir_coluna_data_fim,  # noqa: E402
                garantir_coluna_imagem, garantir_coluna_status_cadastro,
                garantir_coluna_usuario, garantir_colunas_notificacoes,
                garantir_colunas_salas, garantir_colunas_turmas,
                garantir_tabelas_turmas)

LARG = 64


def linha():
    print("=" * LARG)


def titulo(n, texto):
    linha()
    print(f"ETAPA {n}/5 — {texto}")
    linha()


def perguntar(texto):
    r = input(f"\n{texto} [S/N]: ").strip().lower()
    return r in ("s", "sim", "y", "yes")


def main():
    print("\nDIAGNÓSTICO DO BANCO DE DADOS — Sistema de Reservas SENAI\n")

    # ------------------------------------------------------------------ 1
    titulo(1, "Dependências Python")
    try:
        import mysql.connector  # noqa: F401
        print("OK — mysql-connector e Flask instalados.")
    except ImportError:
        print("ERRO — faltam dependências. Rode no terminal, dentro da pasta backend:")
        print("         pip install -r requirements.txt")
        sys.exit(1)

    # ------------------------------------------------------------------ 2
    titulo(2, f"Conexão ao MySQL (host: {CONFIG['host']}, usuário: {CONFIG['user']})")
    import mysql.connector

    sem_banco = {k: v for k, v in CONFIG.items() if k != "database"}
    try:
        conn = mysql.connector.connect(**sem_banco)
        print("OK — servidor MySQL acessível e usuário/senha corretos.")
    except mysql.connector.Error as e:
        print("FALHOU:\n")
        print(_mensagem_amigavel(e))
        linha()
        sys.exit(1)

    # ------------------------------------------------------------------ 3
    banco = CONFIG["database"]
    titulo(3, f"Banco de dados '{banco}'")
    cur = conn.cursor()
    cur.execute("SHOW DATABASES LIKE %s", (banco,))
    existe = cur.fetchone() is not None
    if existe:
        print(f"OK — banco '{banco}' já existe.")
    else:
        print(f"FALTOU — o banco '{banco}' ainda não existe.")
        if perguntar("        Criar o banco agora automaticamente?"):
            cur.execute(f"CREATE DATABASE IF NOT EXISTS {banco} "
                        "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci")
            conn.commit()
            print(f"OK — banco '{banco}' criado.")
        else:
            print("→ Crie manualmente importando o arquivo backend/schema.sql.")
            conn.close()
            sys.exit(1)

    # ------------------------------------------------------------------ 4
    titulo(4, "Tabelas do sistema")
    cur.execute(f"USE {banco}")
    cur.execute("SHOW TABLES")
    tabelas = {t[0] for t in cur.fetchall()}
    esperadas = {"usuarios", "salas", "sala_equipamentos", "reservas",
                 "notificacoes", "historico", "configuracoes",
                 "turmas", "turma_docentes"}
    faltando = esperadas - tabelas
    if not faltando:
        print("OK — todas as tabelas existem.")
    else:
        print("FALTOU — tabelas ausentes: " + ", ".join(sorted(faltando)))
        if perguntar("        Importar o schema.sql agora automaticamente?"):
            caminho = os.path.join(os.path.dirname(os.path.abspath(__file__)), "schema.sql")
            with open(caminho, "r", encoding="utf-8") as f:
                conteudo = f.read()
            # Remove comentários e separa os comandos por ponto-e-vírgula
            comandos = [c.strip() for c in conteudo.split(";")]
            criados = 0
            for c in comandos:
                sem_comentario = "\n".join(
                    ln for ln in c.splitlines() if not ln.strip().startswith("--")
                ).strip()
                if sem_comentario:
                    cur.execute(sem_comentario)
                    criados += 1
            conn.commit()
            print(f"OK — schema.sql importado ({criados} comandos executados).")
        else:
            print("→ Importe manualmente pelo phpMyAdmin ou com:")
            print("        mysql -u root -p < schema.sql")
            conn.close()
            sys.exit(1)

    # ------------------------------------------------------------- 4b
    # Coluna "usuario": permite o login por NOME DE USUÁRIO (além do e-mail).
    # Bancos criados antes desta versão não têm a coluna — adicionamos aqui.
    # (O app.py também cria a coluna sozinho ao ligar; esta etapa é só para
    #  conferir/avisar.)
    cur.execute("SHOW COLUMNS FROM usuarios LIKE 'usuario'")
    if cur.fetchone() is not None:
        print("OK — coluna 'usuario' (login por nome de usuário) existe.")
    else:
        print("ATUALIZAÇÃO — a coluna 'usuario' (login por nome de usuário) não existe.")
        if perguntar("        Adicionar a coluna agora automaticamente?"):
            criar = garantir_coluna_usuario(conn)
            if not criar:
                print("        (a coluna já existe — nada a fazer)")
            print("OK — coluna 'usuario' criada.")
            print("        Usuários antigos ficam com o login igual à parte do e-mail")
            print("        antes do @ (confira no phpMyAdmin e ajuste se quiser).")
        else:
            print("→ Sem problema: ao ligar o servidor (python app.py) ele cria a")
            print("        coluna sozinho. Ou rode manualmente no MySQL:")
            print("        ALTER TABLE usuarios ADD COLUMN usuario VARCHAR(30) UNIQUE AFTER email;")
            print("        UPDATE usuarios SET usuario = SUBSTRING_INDEX(email,'@',1) WHERE usuario IS NULL;")

    # ------------------------------------------------------------- 4c
    # Coluna "status_cadastro": aprovação de cadastros pelo administrador.
    # Novas contas ficam PENDENTES até o admin aceitar em Usuários.
    try:
        cur.execute("SHOW COLUMNS FROM usuarios LIKE 'status_cadastro'")
        tem_status = cur.fetchone() is not None
    except mysql.connector.Error:
        tem_status = False
    if tem_status:
        print("OK — coluna 'status_cadastro' (aprovação de cadastros) existe.")
    else:
        print("ATUALIZAÇÃO — a coluna 'status_cadastro' (aprovação de cadastros) não existe.")
        if perguntar("        Adicionar a coluna agora automaticamente?"):
            criar = garantir_coluna_status_cadastro(conn)
            if not criar:
                print("        (a coluna já existe — nada a fazer)")
            print("OK — coluna 'status_cadastro' criada.")
            print("        As contas ANTIGAS continuam podendo entrar normalmente")
            print("        (NULL vale como aprovada); só cadastros NOVOS ficam pendentes.")
        else:
            print("→ Sem problema: ao ligar o servidor (python app.py) ele cria a")
            print("        coluna sozinho. Ou rode manualmente no MySQL:")
            print("        ALTER TABLE usuarios ADD COLUMN status_cadastro VARCHAR(10) NULL DEFAULT NULL;")

    # ------------------------------------------------------------- 4d
    # Colunas da tabela notificacoes: categoria (reserva/sistema/avisos),
    # lida (controle de não lidas) e ref_usuario_id (aprovar/recusar o
    # cadastro direto pela notificação). Sem elas, em bancos antigos
    # TODA notificação falhava: as de aprovação/recusa de reserva nunca
    # chegavam ao docente e o CADASTRO DE TURMAS dava erro no servidor
    # (a notificação aos docentes é a última etapa do cadastro).
    try:
        cur.execute("SHOW COLUMNS FROM notificacoes")
        colunas_notif = {linha[0] if not isinstance(linha, dict) else linha.get("Field")
                         for linha in cur.fetchall()}
    except mysql.connector.Error:
        colunas_notif = set()
    faltando_notif = [c for c in ("categoria", "lida", "ref_usuario_id")
                      if c not in colunas_notif]
    if not faltando_notif:
        print("OK — colunas da tabela notificações (categoria, lida,")
        print("        ref_usuario_id) existem.")
    else:
        print(f"ATUALIZAÇÃO — faltam colunas na tabela notificações: {', '.join(faltando_notif)}.")
        print("        É ISSO que faz as notificações não chegarem ao docente e o")
        print("        CADASTRO DE TURMAS dar erro no servidor.")
        if perguntar("        Adicionar as colunas agora automaticamente?"):
            if garantir_colunas_notificacoes(conn):
                print("OK — colunas da tabela notificações adicionadas.")
                print("        As notificações de aprovação/recusa já devem chegar")
                print("        normalmente, e o cadastro de turmas volta a funcionar.")
            else:
                print("        (nada faltou — nada foi alterado)")
        else:
            print("→ Sem problema: ao ligar o servidor (python app.py) ele cria as")
            print("        colunas sozinho. Ou rode no MySQL, uma por coluna:")
            for c in faltando_notif:
                print(f"        ALTER TABLE notificacoes ADD COLUMN {c} NULL;")

    # ------------------------------------------------------------- 4e
    # Coluna "imagem" da tabela salas: guarda a foto da sala (texto longo,
    # base64). Bancos antigos tinham VARCHAR(500), pequeno demais.
    try:
        cur.execute("SHOW COLUMNS FROM salas LIKE 'imagem'")
        linha = cur.fetchone()
    except mysql.connector.Error:
        linha = None
    if linha is None:
        print("AVISO — a tabela 'salas' não existe ou não tem a coluna 'imagem'.")
        print("        Ao ligar o servidor (python app.py) a tabela é conferida de novo.")
    else:
        tipo = str((linha[1] if not isinstance(linha, dict) else linha.get("Type", "")) or "").lower()
        if "mediumtext" in tipo:
            print("OK — coluna 'imagem' da tabela salas aceita fotos.")
        else:
            print("ATUALIZAÇÃO — a coluna 'imagem' das salas está pequena demais para fotos.")
            if perguntar("        Ampliar a coluna agora automaticamente?"):
                garantir_coluna_imagem(conn)
                print("OK — coluna 'imagem' ampliada (agora aceita fotos).")
            else:
                print("→ Sem problema: ao ligar o servidor (python app.py) ele amplia a")
                print("        coluna sozinho. Ou rode manualmente no MySQL:")
                print("        ALTER TABLE salas MODIFY imagem MEDIUMTEXT;")

    # ------------------------------------------------------------- 4f
    # Coluna "data_fim" da tabela reservas: guarda a DATA FINAL das
    # reservas de longa duração (cursos que ocupam a sala por meses,
    # ex.: jan/2027 a dez/2028). Reservas antigas ficam com NULL e
    # continuam valendo como reserva de um dia só.
    try:
        cur.execute("SHOW COLUMNS FROM reservas LIKE 'data_fim'")
        tem_fim = cur.fetchone() is not None
    except mysql.connector.Error:
        tem_fim = False
    if tem_fim:
        print("OK — coluna 'data_fim' (reserva de longa duração) existe.")
    else:
        print("ATUALIZAÇÃO — a coluna 'data_fim' das reservas não existe.")
        if perguntar("        Adicionar a coluna agora automaticamente?"):
            criar = garantir_coluna_data_fim(conn)
            if not criar:
                print("        (a coluna já existe — nada a fazer)")
            print("OK — coluna 'data_fim' criada.")
            print("        Reservas antigas continuam valendo como reserva de um dia só.")
        else:
            print("→ Sem problema: ao ligar o servidor (python app.py) ele cria a")
            print("        coluna sozinho. Ou rode manualmente no MySQL:")
            print("        ALTER TABLE reservas ADD COLUMN data_fim DATE NULL DEFAULT NULL AFTER data;")

    # ------------------------------------------------------------- 4g
    # TABELAS DE TURMAS + colunas do cadastro de turmas (versões 2.4 a 2.6):
    # professor responsável, período do curso, alunos, sala e dias da
    # semana. Sem elas, CRIAR TURMA no painel dá erro no servidor.
    try:
        cur.execute("SHOW TABLES")
        tabelas_agora = {t[0] for t in cur.fetchall()}
        tem_turmas = "turmas" in tabelas_agora
        tem_docentes = "turma_docentes" in tabelas_agora
    except mysql.connector.Error:
        tem_turmas = tem_docentes = False
    if tem_turmas and tem_docentes:
        print("OK — tabelas de turmas (turmas, turma_docentes) existem.")
    else:
        faltam = [nome for nome, ok in (("turmas", tem_turmas),
                                        ("turma_docentes", tem_docentes)) if not ok]
        print(f"FALTOU — tabela(s) de turmas ausente(s): {', '.join(faltam)}.")
        if perguntar("        Criar as tabelas de turmas agora automaticamente?"):
            if garantir_tabelas_turmas(conn):
                print("OK — tabelas de turmas criadas.")
            else:
                print("        (as tabelas já existem — nada a fazer)")
            tem_turmas = tem_docentes = True
        else:
            print("→ Sem problema: ao ligar o servidor (python app.py) ele cria as")
            print("        tabelas sozinho.")

    colunas_turmas = set()
    if tem_turmas:
        try:
            cur.execute("SHOW COLUMNS FROM turmas")
            colunas_turmas = {linha[0] if not isinstance(linha, dict) else linha.get("Field")
                              for linha in cur.fetchall()}
        except mysql.connector.Error:
            colunas_turmas = set()
        faltando_turmas = [c for c in ("professor_id", "data_inicio", "data_fim",
                                       "alunos", "sala_id", "dias")
                           if c not in colunas_turmas]
        if not faltando_turmas:
            print("OK — colunas do cadastro de turmas (professor, datas, alunos,")
            print("        sala e dias da semana) existem.")
        else:
            print(f"ATUALIZAÇÃO — faltam colunas na tabela turmas: {', '.join(faltando_turmas)}.")
            print("        É ISSO que faz o CADASTRO DE TURMA dar erro no servidor.")
            if perguntar("        Adicionar as colunas agora automaticamente?"):
                garantir_colunas_turmas(conn)
                print("OK — colunas da tabela turmas adicionadas.")
                print("        O CADASTRO DE TURMAS já deve voltar a funcionar.")
            else:
                print("→ Sem problema: ao ligar o servidor (python app.py) ele cria as")
                print("        colunas sozinho. Ou rode no MySQL, uma por coluna:")
                for c in faltando_turmas:
                    print(f"        ALTER TABLE turmas ADD COLUMN {c} NULL;")

    # ------------------------------------------------------------- 4h
    # Colunas da tabela SALAS (versão 2.7): numero, piso, capacidade,
    # descricao, imagem, disponivel + Bloco A/B/C e todos os tipos de
    # espaço. Sem elas, CRIAR SALA no painel dá erro no servidor.
    colunas_salas = set()
    try:
        cur.execute("SHOW COLUMNS FROM salas")
        colunas_salas = {linha[0] if not isinstance(linha, dict) else linha.get("Field")
                         for linha in cur.fetchall()}
    except mysql.connector.Error:
        colunas_salas = set()
    faltando_salas = [c for c in ("numero", "piso", "capacidade", "descricao",
                                  "imagem", "disponivel", "bloco", "tipo")
                      if c not in colunas_salas]
    if colunas_salas and not faltando_salas:
        print("OK — colunas do cadastro de salas existem (Bloco/Tipo conferidos")
        print("        ao ligar o servidor).")
    elif colunas_salas:
        print(f"ATUALIZAÇÃO — faltam colunas na tabela salas: {', '.join(faltando_salas)}.")
        print("        É ISSO que faz o CADASTRO DE SALAS dar erro no servidor.")
        if perguntar("        Adicionar as colunas agora automaticamente?"):
            if garantir_colunas_salas(conn):
                print("OK — colunas da tabela salas adicionadas (e Bloco/Tipo ampliados).")
                print("        O CADASTRO DE SALAS já deve voltar a funcionar.")
            else:
                print("        (nada faltou — nada foi alterado)")
        else:
            print("→ Sem problema: ao ligar o servidor (python app.py) ele cria as")
            print("        colunas sozinho. Ou rode: python verificar_banco.py de novo.")
    else:
        print("AVISO — a tabela 'salas' não existe (confira a etapa 4).")

    # ------------------------------------------------------------------ 5
    titulo(5, "Resumo")
    print("Tudo certo! O cadastro e o login já devem funcionar.")
    print("\nPróximos passos:")
    print("  1. python app.py   (ligar o servidor)")
    print("  2. Crie o administrador de UM dos dois jeitos:")
    print("       - pela tela: http://localhost:5000/pages/admin_login.html → 'Criar conta'")
    print("       - ou no terminal: python criar_admin.py admin@senai.br Senai@2024")
    print("  3. Abra o site em  http://localhost:5000")
    print("     (painel do admin: http://localhost:5000/pages/admin_login.html)")
    print("\nLembretes:")
    print("  - Senhas só são aceitas se forem FORTES: 8+ caracteres com maiúscula,")
    print("    minúscula, número e caractere especial (ex.: Senai@2024).")
    print("  - O login (do professor e do admin) aceita E-MAIL ou NOME DE USUÁRIO.\n")
    conn.close()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\nDiagnóstico interrompido.")
