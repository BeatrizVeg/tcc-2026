"""Back-end do sistema de reservas de salas do SENAI.

Servidor Flask que atende o site (páginas HTML em ../ e ../pages)
e expõe a API em /api. Banco de dados: MySQL (ver schema.sql).

Segurança da conta:
  - No cadastro e na troca de senha só são aceitas senhas FORTES
    (mínimo 8 caracteres com maiúscula, minúscula, número e
    caractere especial — regras em backend/senhas.py).
  - O login aceita E-MAIL ou NOME DE USUÁRIO (campo "usuario" da
    tabela usuarios).

Como rodar:
  1. Coloque a senha do seu MySQL em backend/db.py (CONFIG["password"])
  2. pip install -r requirements.txt
  3. mysql -u root -p < schema.sql   (ou apenas: python verificar_banco.py)
  4. Crie o PRIMEIRO administrador de UM dos dois jeitos (só serve
     enquanto ainda não existe nenhum admin no sistema):
       - pela tela: abra pages/admin_login.html e clique em "Criar conta";
       - ou no terminal: python criar_admin.py admin@senai.br Senai@2024
     Depois disso, o painel SÓ abre com login. Para criar OUTROS admins,
     use o terminal: python criar_admin.py email senha
  5. python app.py

Dúvidas de conexão? Rode antes:  python verificar_banco.py
"""
import base64
import gzip
import hashlib
import os
import threading
import time
import traceback

from datetime import date, datetime, timedelta
from functools import wraps

from flask import Flask, g, jsonify, request, session
from werkzeug.exceptions import HTTPException
from werkzeug.security import check_password_hash, generate_password_hash

from db import (CONFIG as CONFIG_BANCO, ErroBanco, conectar, consultar,
                executar as _executar, garantir_coluna_data_fim, garantir_coluna_imagem,
                garantir_coluna_status_cadastro, garantir_coluna_usuario,
                garantir_colunas_turmas, garantir_tabelas_turmas,
                garantir_colunas_salas, garantir_colunas_notificacoes,
                garantir_indices, devolver_conexao, testar_conexao)
from senhas import erro_usuario, mensagem_senha, regras_faltando

app = Flask(__name__, static_folder="..", static_url_path="")
app.secret_key = "troque-esta-chave-por-uma-secreta"  # TODO: usar variável de ambiente


# ---------------------------------------------------------------------------
# DESEMPENHO
# ---------------------------------------------------------------------------
# 1) O navegador guarda js/css/imagens por 12 h: navegar entre as telas
#    fica instantâneo em vez de baixar tudo de novo a cada página.
app.config["SEND_FILE_MAX_AGE_DEFAULT"] = 12 * 3600


# 0) CACHE EM MEMÓRIA (v2.15 — DESEMPENHO DO PAINEL)
#    O painel do admin costumava repetir as MESMAS consultas ao banco a
#    cada tela aberta (salas, reservas, usuários, turmas, histórico...).
#    Agora o resultado fica guardado aqui por alguns segundos e a leitura
#    seguinte responde sem tocar no MySQL. QUALQUER escrita (aprovar
#    reserva, criar sala, salvar configuração...) limpa o cache na hora —
#    nada de dado velho: o próprio banco é a fonte da verdade.
#
#    Thread-safe: o Flask atende vários computadores da escola ao mesmo
#    tempo, e o cache é consultado por todas as threads.
_cache_trava = threading.Lock()
_cache_dados = {}          # chave -> (valido_ate, valor)
CACHE_SEGUNDOS = 2.0       # rede de segurança: mesmo sem escrita, expira


def _cache_get(chave):
    with _cache_trava:
        item = _cache_dados.get(chave)
        if item and item[0] > time.monotonic():
            return item[1]
    return None


def _cache_set(chave, valor):
    with _cache_trava:
        agora = time.monotonic()
        # Limpeza simples: quando o cache cresce demais, remove as entradas
        # vencidas (o cache é só de leituras de painel, nunca fica grande).
        if len(_cache_dados) > 100:
            for k in [k for k, v in _cache_dados.items() if v[0] <= agora]:
                del _cache_dados[k]
        _cache_dados[chave] = (agora + CACHE_SEGUNDOS, valor)
    return valor


def _invalidar_cache():
    """Apaga o cache de leitura: chamada depois de TODA escrita no banco."""
    with _cache_trava:
        _cache_dados.clear()


def executar(sql, params=()):
    """INSERT/UPDATE/DELETE com invalidação automática do cache.

    Todas as escritas do sistema passam por aqui: depois de gravar, o
    cache de leitura é limpo para a próxima tela abrir com o dado NOVO.
    """
    resultado = _executar(sql, params)
    _invalidar_cache()
    return resultado


# 0.1) CRONÔMETRO: marca em cada resposta quanto tempo o servidor levou
#      (cabeçalho X-Tempo-Servidor). É o número que prova a melhoria —
#      abra o painel, F12 → Rede → veja "X-Tempo-Servidor: 3.2ms".
@app.before_request
def cronometro_iniciar():
    g.t0 = time.perf_counter()


@app.after_request
def cronometro_marcar(resposta):
    try:
        resposta.headers["X-Tempo-Servidor"] = \
            f"{(time.perf_counter() - g.t0) * 1000:.1f} ms"
    except Exception:
        pass
    return resposta


@app.teardown_appcontext
def fechar_conexao(exc):
    """Devolve a conexão do MySQL ao estoque ao terminar a requisição —
    a próxima página a abre de novo em vez de criar outra (pool)."""
    devolver_conexao(g.pop("conn_banco", None))


# 2) Respostas JSON grandes (listas com fotos em base64) vão comprimidas
#    com gzip: a página carrega com uma fração dos bytes.
#
#    FLUIDEZ (v2.13): agora comprime TAMBÉM os arquivos estáticos —
#    o tailwind.js (450 KB) e o lucide.js (330 KB) iam crus pela rede
#    a cada primeiro acesso e eram o principal motivo das páginas
#    "demorarem para carregar" nos computadores da escola. Com gzip
#    eles descem com ~1/5 do tamanho. Cacheados por 12 h + revalidados
#    por 304, então o custo é só no primeiro acesso.
COMPACTAVEIS = {
    "application/json",
    "application/javascript",
    "text/javascript",
    "text/css",
    "text/html",
    "image/svg+xml",
}

# v2.15: o tailwind.js (450 KB) e o lucide.js (330 KB) eram RECOMPRIMIDOS
# pelo processador a CADA pedido — em uma carga de painel isso somava
# dezenas de milissegundos só de gzip. Agora os arquivos estáticos são
# comprimidos UMA vez e o resultado fica guardado aqui (invalidado pela
# data de modificação do arquivo: editar o .js recria o cache sozinho).
# Respostas JSON (dinâmicas) usam compressão RÁPIDA (nível 1), que custa
# uma fração do CPU e muda pouco o tamanho final.
_gzip_trava = threading.Lock()
_gzip_estaticos = {}       # caminho -> (mtime_ns, bytes comprimidos)
_GZIP_MAX_ITENS = 40


def _arquivo_estatico():
    """Caminho no disco do arquivo estático desta requisição (ou None
    quando a resposta é dinâmica, ex. /api/...)."""
    rel = request.path.lstrip("/")
    if not rel:
        return None
    raiz = os.path.abspath(app.static_folder)
    caminho = os.path.abspath(os.path.join(raiz, rel.replace("/", os.sep)))
    if not caminho.startswith(raiz + os.sep):
        return None                    # fora da pasta do site: não é estático
    return caminho if os.path.isfile(caminho) else None


def _gzip_de_estatico(caminho):
    """Bytes comprimidos do arquivo, do cache (recomprime só se o arquivo
    mudou desde a última compressão)."""
    try:
        mtime = os.stat(caminho).st_mtime_ns
    except OSError:
        mtime = None
    with _gzip_trava:
        item = _gzip_estaticos.get(request.path)
        if item and item[0] == mtime:
            return item[1]
    return None                        # não tem (ou o arquivo mudou)


def _gzip_guardar(caminho, comprimido):
    try:
        mtime = os.stat(caminho).st_mtime_ns
    except OSError:
        return
    with _gzip_trava:
        if len(_gzip_estaticos) >= _GZIP_MAX_ITENS:
            _gzip_estaticos.clear()
        _gzip_estaticos[request.path] = (mtime, comprimido)


@app.after_request
def comprimir_gzip(resposta):
    try:
        if (resposta.mimetype not in COMPACTAVEIS
                or resposta.status_code >= 500
                or resposta.status_code in (204, 304)
                or resposta.headers.get("Content-Encoding")
                or "gzip" not in request.headers.get("Accept-Encoding", "").lower()):
            return resposta
        # Arquivos estáticos chegam como stream (send_from_directory):
        # desativamos o passthrough para poder ler e comprimir o corpo.
        estatico = None
        if resposta.direct_passthrough:
            resposta.direct_passthrough = False
            estatico = _arquivo_estatico()
        dados = resposta.get_data()
        if len(dados) >= 1000:
            if estatico:
                comprimido = _gzip_de_estatico(estatico)
                if comprimido is None:
                    comprimido = gzip.compress(dados, 6)
                    _gzip_guardar(estatico, comprimido)
            else:
                comprimido = gzip.compress(dados, 1)
            resposta.set_data(comprimido)
            resposta.headers["Content-Encoding"] = "gzip"
            resposta.vary.add("Accept-Encoding")
    except Exception:
        pass
    return resposta


# 3) As páginas HTML não ficam presas no cache (para editar e ver a hora),
#    mas o navegador revalida com 304 sem baixar de novo.
@app.after_request
def cache_das_paginas(resposta):
    if resposta.mimetype == "text/html":
        resposta.headers["Cache-Control"] = "no-cache"
    return resposta


# 4) ERRO INESPERADO: qualquer exceção que escapar de uma rota é logada
#    no arquivo backend/erro.log (com data, rota e traceback completo) e
#    devolvida ao painel com o MOTIVO REAL — nunca mais um "erro no
#    servidor" sem explicação (era o que travava o diagnóstico do
#    cadastro de turmas). O painel mostra essa mensagem no aviso.
@app.errorhandler(HTTPException)
def erro_http(e):
    return jsonify({"erro": e.description}), e.code


@app.errorhandler(Exception)
def erro_inesperado(e):
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                               "erro.log"), "a", encoding="utf-8") as arq:
            arq.write(
                f"\n=== {datetime.now():%d/%m/%Y %H:%M:%S} — "
                f"{request.method} {request.path} ===\n{traceback.format_exc()}")
    except OSError:
        pass    # sem permissão de escrita: segue devolvendo o erro na tela
    return jsonify({"erro":
                    f"Erro inesperado no servidor: {e}. "
                    "O detalhe técnico foi salvo no arquivo backend/erro.log "
                    "(envie esse arquivo junto com a dúvida)."}), 500


# ---------------------------------------------------------------------------
# Tratamento global de erros (devolve JSON amigável para o site)
# ---------------------------------------------------------------------------

@app.errorhandler(ErroBanco)
def erro_banco(e):
    """Falha de conexão/consulta ao MySQL: mostra instruções claras."""
    print("\n[ERRO NO BANCO DE DADOS]\n" + str(e) + "\n")
    return jsonify({
        "erro": "Banco de dados indisponível. "
                "Veja as instruções no terminal onde o servidor está rodando "
                "(ou rode: python verificar_banco.py)."
    }), 503


@app.errorhandler(Exception)
def erro_inesperado(e):
    """Qualquer outro erro: registra no terminal e devolve JSON simples."""
    import traceback
    traceback.print_exc()
    return jsonify({"erro": "Erro interno no servidor. Tente novamente."}), 500


# ---------------------------------------------------------------------------
# Ajuda
# ---------------------------------------------------------------------------

def erro(msg, codigo=400):
    return jsonify({"erro": msg}), codigo


def usuario_logado():
    uid = session.get("usuario_id")
    if not uid:
        return None
    # v2.15: UMA consulta por requisição. Antes, rotas como aprovar reserva
    # consultavam o usuário 2-3 vezes na MESMA requisição (no exigir admin,
    # no corpo da rota e no histórico) — agora o resultado fica guardado no
    # contexto do Flask e as chamadas seguintes reutilizam.
    if "usuario_atual" not in g:
        g.usuario_atual = consultar(
            "SELECT * FROM usuarios WHERE id = %s AND ativo = 1", (uid,), um=True)
    return g.usuario_atual


def exige_login(f):
    @wraps(f)
    def wrapper(*a, **kw):
        if not usuario_logado():
            return erro("Não autenticado.", 401)
        return f(*a, **kw)
    return wrapper


def exige_admin(f):
    @wraps(f)
    def wrapper(*a, **kw):
        u = usuario_logado()
        if not u:
            return erro("Não autenticado.", 401)
        if u["perfil"] != "admin":
            return erro("Acesso restrito ao administrador.", 403)
        return f(*a, **kw)
    return wrapper


def fmt_hora(valor):
    """TIME do MySQL chega como timedelta; devolve 'HH:MM'."""
    if valor is None:
        return None
    total = int(valor.total_seconds()) if hasattr(valor, "total_seconds") else 0
    return f"{total // 3600:02d}:{(total % 3600) // 60:02d}"


# Tipos de usuário aceitos no cadastro (a lista do site tem só estes
# dois — Funcionário e Administrador foram retirados a pedido da
# escola, e contas de administrador NASCEM pelo terminal/painel,
# nunca pelo cadastro comum).
CARGOS_PERMITIDOS = ("Docente", "Coordenador")


def _digitos(v):
    """Só os números de um texto: '123.456.789-00' -> '12345678900'."""
    return "".join(c for c in str(v or "") if c.isdigit())


def erro_cpf_telefone(cpf, telefone, cpf_obrigatorio=False):
    """Confere o FORMATO do CPF e do telefone e devolve a mensagem de
    erro (ou None quando estão bem).

    CPF: exatamente 11 números (a pontuação do site entra sozinha).
    Telefone: opcional, mas se preenchido precisa de DDD + número
    (10 ou 11 dígitos, ex.: (11) 3456-7890 ou (11) 91234-5678).
    """
    d_cpf = _digitos(cpf)
    if (cpf_obrigatorio or d_cpf) and len(d_cpf) != 11:
        return "CPF inválido: digite os 11 números do CPF."
    d_tel = _digitos(telefone)
    if d_tel and len(d_tel) not in (10, 11):
        return "Telefone inválido: informe o DDD + número (10 ou 11 dígitos)."
    return None


def sala_json(s, equipamentos=None, imagem_url=False):
    """Dados da sala para o site.

    imagem_url=True troca a foto (base64 gigante) pela URL do endpoint
    que serve o arquivo — usado no /api/inicio, que é chamado a cada
    troca de página. O admin continua recebendo o base64, porque a tela
    de edição reenvia esse valor ao salvar.
    """
    imagem = s["imagem"]
    if imagem_url and imagem:
        imagem = f"/api/salas/{s['id']}/imagem"
    return {
        "id": s["id"],
        "nome": s["nome"],
        "numero": s["numero"],
        "bloco": s["bloco"],
        "piso": s["piso"],
        "tipo": s["tipo"],
        "capacidade": s["capacidade"],
        "descricao": s["descricao"],
        "imagem": imagem,
        "disponivel": bool(s["disponivel"]),
        "equipamentos": equipamentos if equipamentos is not None else [
            e["nome"] for e in consultar(
                "SELECT nome FROM sala_equipamentos WHERE sala_id = %s", (s["id"],))
        ],
    }


def equipamentos_por_sala():
    """Lê TODOS os equipamentos em UMA consulta, agrupados por sala.

    Antes cada sala fazia sua própria consulta ao banco (se houvessem
    20 salas, eram 20 consultas só de equipamentos) — agora é 1.
    """
    mapa = {}
    for linha in consultar("SELECT sala_id, nome FROM sala_equipamentos"):
        mapa.setdefault(linha["sala_id"], []).append(linha["nome"])
    return mapa


def reserva_json(r, foto_url=False):
    # foto_url=True: a foto sai do JSON e vira URL servida pelo endpoint
    # /api/reservas/<id>/foto (mesmo motivo das fotos de sala no /inicio).
    foto_professor = r["foto_professor"]
    if foto_url and foto_professor:
        foto_professor = f"/api/reservas/{r['id']}/foto"
    return {
        "id": r["id"],
        "numero": r["id"],
        "salaId": r["sala_id"],
        "espaco": r["sala_nome"],
        "bloco": r["bloco"],
        "piso": r["piso"],
        "data": r["data"].isoformat() if r["data"] else None,
        # Data FINAL de reservas de longa duração (cursos que ocupam a
        # sala por meses). NULL = reserva comum de um dia só. .get()
        # porque bancos antigos ainda sem a coluna não a devolvem.
        "dataFim": r["data_fim"].isoformat() if r.get("data_fim") else None,
        "inicio": fmt_hora(r["inicio"]),
        "fim": fmt_hora(r["fim"]),
        "turma": r["turma"],
        "finalidade": r["finalidade"],
        "pessoas": r["pessoas"],
        "descricao": r["observacoes"],
        "responsavel": r["responsavel"],
        "fotoProfessor": foto_professor,
        "status": r["status"],
        "motivoRecusa": r["motivo_recusa"],
        "motivoCancelamento": r["motivo_cancelamento"],
        "criadaEm": r["criada_em"].isoformat() if r["criada_em"] else None,
    }


def usuario_json(u):
    # "matricula" saiu do sistema (cadastro/perfil/painel) e não volta
    # mais na API; o dado antigo continua guardado no banco.
    return {
        "id": u["id"],
        "nome": u["nome"],
        "usuario": u.get("usuario"),
        "email": u["email"],
        "cpf": u["cpf"],
        "nascimento": u["nascimento"].isoformat() if u["nascimento"] else None,
        "telefone": u["telefone"],
        "cargo": u["cargo"],
        "perfil": u["perfil"],
        "foto": u["foto"],
        "ativo": bool(u["ativo"]),
        # Situação do cadastro: pendente (aguardando o admin), aprovado
        # ou recusado. Contas antigas (NULL) valem como aprovadas.
        "statusCadastro": u.get("status_cadastro") or "aprovado",
    }


def _notificacoes_json(rows):
    """Converte as notificações do banco para o formato que o site usa."""
    return [{
        "id": n["id"], "tipo": n["categoria"], "titulo": n["titulo"],
        "mensagem": n["mensagem"], "lida": bool(n["lida"]),
        "criadaEm": n["criada_em"].isoformat() if n["criada_em"] else None,
        # Para notificações de NOVO CADASTRO: id do usuário que aguarda
        # aprovação — é o que liga os botões Aprovar/Recusar do painel
        # à conta certa (reservas usam reservaId; cadastros usam usuarioId).
        "usuarioId": n.get("ref_usuario_id"),
    } for n in rows]


def avisar_admins(titulo, mensagem, categoria="sistema", ref_usuario=None):
    """Grava uma notificação para CADA administrador ativo do sistema.

    É assim que o painel do admin fica sabendo, na hora, do que
    acontece na área dos professores: novos cadastros e novas
    solicitações de reserva chegam no sino de notificações dele.

    Em ref_usuario vai o id do usuário relacionado (por exemplo, o
    professor que acabou de se cadastrar): com ele o painel mostra
    os botões Aprovar / Recusar direto na notificação.
    """
    for a in consultar("SELECT id FROM usuarios WHERE perfil = 'admin' AND ativo = 1"):
        executar(
            "INSERT INTO notificacoes (usuario_id, titulo, mensagem, categoria, ref_usuario_id) "
            "VALUES (%s,%s,%s,%s,%s)",
            (a["id"], titulo, mensagem, categoria, ref_usuario))


SQL_RESERVAS = """
    SELECT r.*, s.nome AS sala_nome, s.bloco, s.piso, u.nome AS responsavel
    FROM reservas r
    JOIN salas s ON s.id = r.sala_id
    JOIN usuarios u ON u.id = r.usuario_id
"""


# ---------------------------------------------------------------------------
# Autenticação (professores e admin usam o mesmo login)
# ---------------------------------------------------------------------------

@app.post("/api/cadastro")
def cadastro():
    d = request.get_json(force=True)
    if not d.get("nome") or not d.get("email") or not d.get("senha"):
        return erro("Nome, e-mail e senha são obrigatórios.")

    def valor(v):
        """Texto vazio vira NULL (evita erro do MySQL em colunas de data etc.)."""
        return v.strip() if isinstance(v, str) and v.strip() else (None if isinstance(v, str) else v)

    # 1) Nome de usuário: obrigatório, formato válido e único.
    usuario = (d.get("usuario") or "").strip()
    msg = erro_usuario(usuario)
    if msg:
        return erro(msg)
    if consultar("SELECT id FROM usuarios WHERE usuario = %s", (usuario,), um=True):
        return erro("Este nome de usuário já está em uso. Escolha outro.", 409)

    # 2) E-mail único.
    if consultar("SELECT id FROM usuarios WHERE email = %s", (d["email"],), um=True):
        return erro("E-mail já cadastrado.", 409)

    # 3) Senha forte: só aceita se cumprir TODAS as regras de segurança.
    faltando = regras_faltando(d["senha"])
    if faltando:
        return erro(mensagem_senha(faltando))

    # 4) Tipo de usuário: só Docente ou Coordenador (o site nem mostra
    #    mais Funcionário/Administrador — aqui garantimos também pela API).
    cargo = (d.get("cargo") or "").strip() or "Docente"
    if cargo not in CARGOS_PERMITIDOS:
        return erro("Tipo de usuário inválido: escolha Docente ou Coordenador.")

    # 5) CPF (11 números) e telefone (DDD + número) no formato certo.
    msg = erro_cpf_telefone(d.get("cpf"), d.get("telefone"), cpf_obrigatorio=True)
    if msg:
        return erro(msg)

    # A conta nasce INATIVA e PENDENTE: o administrador precisa ACEITAR
    # o cadastro (no painel, em Usuários) antes dela poder entrar.
    # O campo matrícula NÃO é mais pedido no cadastro (coluna continua
    # no banco para não quebrar dados antigos; entra NULL).
    uid = executar(
        """INSERT INTO usuarios (nome, usuario, email, cpf, nascimento, telefone,
                                 cargo, foto, senha_hash,
                                 status_cadastro, ativo)
           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,'pendente',0)""",
        (d["nome"], usuario, d["email"], valor(d.get("cpf")), valor(d.get("nascimento")),
         valor(d.get("telefone")), cargo,
         d.get("foto"), generate_password_hash(d["senha"])),
    )
    # Avisar os administradores: o painel do admin mostra o pedido de
    # cadastro no sino de notificações (com os botões Aprovar / Recusar
    # direto na notificação) e na lista de Usuários.
    avisar_admins(
        "Novo cadastro aguardando aprovação",
        f"{d['nome']} ({d['email']}) criou uma conta e aguarda a sua "
        "aprovação.",
        "cadastro", ref_usuario=uid)

    return jsonify({"ok": True, "id": uid, "pendente": True}), 201


@app.get("/api/cadastro/status")
def cadastro_status():
    """Situação de um cadastro, consultada pela TELA DE ESPERA.

    Depois que o professor cria a conta, a página 'aguardando.html'
    pergunta ao servidor a cada poucos segundos se o administrador já
    aprovou (ou recusou) o cadastro — é assim que a pessoa sabe, na
    hora, quando já pode usar o sistema.

    Rota pública, mas só devolve a SITUAÇÃO do cadastro (e o motivo da
    recusa, se houver) de uma conta recém-criada — nada de dados
    pessoais nem senha.
    """
    bruto = request.args.get("id", "")
    try:
        uid = int(bruto)
    except (TypeError, ValueError):
        return erro("Cadastro não informado.", 400)
    u = consultar("SELECT id, status_cadastro FROM usuarios WHERE id = %s",
                  (uid,), um=True)
    if not u:
        return erro("Cadastro não encontrado.", 404)
    status = u.get("status_cadastro") or "aprovado"
    resp = {"ok": True, "status": status}
    if status == "recusado":
        n = consultar(
            "SELECT mensagem FROM notificacoes "
            "WHERE usuario_id = %s AND titulo = 'Cadastro recusado' "
            "ORDER BY id DESC LIMIT 1", (uid,), um=True)
        resp["motivo"] = n["mensagem"] if n else None
    return jsonify(resp)


@app.post("/api/recuperar-senha")
def recuperar_senha():
    """'Esqueci minha senha': redefinição SEM estar logado.

    Passos: a pessoa informa o E-MAIL (ou nome de usuário) e o CPF que
    usa na conta; se os dois conferem, já define uma senha nova (com a
    mesma política de senha forte do cadastro).

    Sem e-mail/smtp na escola, este é o caminho que funciona de ponta a
    ponta: a identidade é confirmada pelos DOIS dados que só a pessoa
    cadastrada tem. Todo reajuste também avisa os administradores —
    se alguém tentar roubar uma conta, os admins ficam sabendo.
    """
    d = request.get_json(force=True)

    ident = (d.get("email") or "").strip()
    cpf = _digitos(d.get("cpf"))
    nova = d.get("nova") or ""

    if not ident or not cpf or not nova:
        return erro("Informe e-mail (ou usuário), CPF e a nova senha.")

    # A conta pode ser encontrada pelo e-mail OU pelo nome de usuário
    # (mesma regra do login).
    u = consultar(
        "SELECT * FROM usuarios WHERE email = %s OR usuario = %s",
        (ident, ident), um=True)

    # Mensagem GENÉRICA quando não confere: não revela se a conta
    # existe ou não (boa prática de segurança).
    if not u or _digitos(u["cpf"]) != cpf:
        return erro("Dados não conferem. Verifique o e-mail/usuário e o CPF cadastrados na conta.")

    # A nova senha precisa cumprir a política de senha forte.
    faltando = regras_faltando(nova)
    if faltando:
        return erro(mensagem_senha(faltando))

    # A nova não pode ser igual à senha atual.
    if check_password_hash(u["senha_hash"], nova):
        return erro("A nova senha não pode ser igual à senha atual.")

    executar("UPDATE usuarios SET senha_hash = %s WHERE id = %s",
             (generate_password_hash(nova), u["id"]))

    # Trilha de auditoria: os administradores ficam sabendo da troca.
    avisar_admins(
        "Senha redefinida",
        f"{u['nome']} ({u['email']}) redefiniu a própria senha pelo "
        "'Esqueci minha senha'.",
        "sistema")

    return jsonify({"ok": True})


@app.post("/api/login")
def login():
    d = request.get_json(force=True)
    # O campo aceita E-MAIL ou NOME DE USUÁRIO: procuramos pelos dois.
    identificador = (d.get("email") or "").strip()
    u = consultar(
        "SELECT * FROM usuarios WHERE (email = %s OR usuario = %s)",
        (identificador, identificador), um=True)
    if not u or not check_password_hash(u["senha_hash"], d.get("senha", "")):
        return erro("E-mail/usuário ou senha incorretos.", 401)

    # A conta precisa estar APROVADA pelo administrador para entrar.
    status = u.get("status_cadastro") or "aprovado"
    if status == "pendente":
        return erro("Sua conta ainda está pendente: o administrador precisa "
                    "aprovar o seu cadastro antes de você entrar. A tela de "
                    "espera (que apareceu quando você se cadastrou) avisa "
                    "sozinha quando a conta for liberada — ou tente entrar "
                    "de novo em alguns instantes.", 403)
    if status == "recusado":
        return erro("Seu cadastro foi recusado pelo administrador. "
                    "Fale com a coordenação se tiver dúvidas.", 403)
    if u["ativo"] != 1:
        return erro("Sua conta foi desativada pelo administrador. "
                    "Fale com o administrador da escola para saber mais.", 403)

    session["usuario_id"] = u["id"]
    return jsonify(usuario_json(u))


@app.post("/api/logout")
def logout():
    session.clear()
    return jsonify({"ok": True})


@app.get("/api/perfil")
@exige_login
def perfil():
    return jsonify(usuario_json(usuario_logado()))


@app.put("/api/perfil")
@exige_login
def salvar_perfil():
    u = usuario_logado()
    d = request.get_json(force=True)

    # Texto vazio vira NULL: evita que o MySQL recuse data/campo vazio
    # (ex.: nascimento = "" numa coluna DATE quebra o UPDATE).
    def valor(v):
        return v.strip() if isinstance(v, str) and v.strip() else \
            (None if isinstance(v, str) else v)

    # CPF/telefone opcionais aqui, mas se vierem têm de estar no formato certo.
    msg = erro_cpf_telefone(d.get("cpf"), d.get("telefone"))
    if msg:
        return erro(msg)
    executar(
        """UPDATE usuarios SET nome=%s, cpf=%s, nascimento=%s, telefone=%s,
           cargo=%s, foto=COALESCE(%s, foto) WHERE id=%s""",
        (valor(d.get("nome")) or u["nome"], valor(d.get("cpf")),
         valor(d.get("nascimento")), valor(d.get("telefone")),
         valor(d.get("cargo")) or u["cargo"], d.get("foto"), u["id"]),
    )
    return jsonify(usuario_json(usuario_logado()))


@app.put("/api/senha")
@exige_login
def trocar_senha():
    u = usuario_logado()
    d = request.get_json(force=True)
    if not check_password_hash(u["senha_hash"], d.get("atual", "")):
        return erro("Senha atual incorreta.", 403)
    # A nova senha também precisa ser forte.
    faltando = regras_faltando(d.get("nova", ""))
    if faltando:
        return erro(mensagem_senha(faltando))
    executar("UPDATE usuarios SET senha_hash = %s WHERE id = %s",
             (generate_password_hash(d.get("nova", "")), u["id"]))
    return jsonify({"ok": True})


# ---------------------------------------------------------------------------
# Área dos professores
# ---------------------------------------------------------------------------

@app.get("/api/usuarios")
@exige_login
def usuarios():
    return jsonify([usuario_json(u) for u in consultar("SELECT * FROM usuarios ORDER BY nome")])


@app.get("/api/salas")
def salas():
    eqs = equipamentos_por_sala()   # 1 consulta para todas as salas
    return jsonify([
        sala_json(s, eqs.get(s["id"], []))
        for s in consultar("SELECT * FROM salas ORDER BY nome")
    ])


@app.get("/api/salas/<int:sid>/ocupacao")
@exige_login
def ocupacao_da_sala(sid):
    """Horários JÁ OCUPADOS de uma sala (v2.18).

    Usado pela tela de Nova Reserva do docente: antes de enviar, ele vê
    os dias/horários que já estão tomados — reservas ativas (em análise
    ou aprovadas) e as turmas do administrador que usam a sala em dias
    fixos (nos dias marcados, a sala inteira já está reservada para a
    turma). O servidor continua conferindo o conflito ao gravar, então
    esta rota é só para evitar o pedido fadado a erro.

    Devolve os períodos, não os dados pessoais de quem reservou.
    """
    if not consultar("SELECT id FROM salas WHERE id = %s", (sid,), um=True):
        return erro("Sala não encontrada.", 404)
    hoje = date.today()
    reservas = consultar(
        """SELECT id, data, data_fim, inicio, fim, turma, status
           FROM reservas
           WHERE sala_id = %s AND status IN ('Em análise','Aprovada','Confirmada')
             AND COALESCE(data_fim, data) >= %s
           ORDER BY data, inicio""", (sid, hoje))
    turmas = consultar(
        """SELECT id, nome, data_inicio, data_fim, dias FROM turmas
           WHERE sala_id = %s AND dias IS NOT NULL AND dias != ''
             AND reserva_id IS NULL
             AND (data_fim IS NULL OR data_fim >= %s)
           ORDER BY nome""", (sid, hoje))
    return jsonify({
        "reservas": [{
            "id": r["id"],
            "data": r["data"].isoformat() if r["data"] else None,
            "dataFim": r["data_fim"].isoformat() if r["data_fim"] else None,
            "inicio": fmt_hora(r["inicio"]),
            "fim": fmt_hora(r["fim"]),
            "turma": r["turma"],
            "status": r["status"],
        } for r in reservas],
        "turmas": [{
            "id": t["id"],
            "nome": t["nome"],
            "dataInicio": t["data_inicio"].isoformat() if t["data_inicio"] else None,
            "dataFim": t["data_fim"].isoformat() if t["data_fim"] else None,
            "dias": [int(x) for x in str(t["dias"] or "").split(",")
                     if x.strip().isdigit()],
        } for t in turmas],
    })


@app.get("/api/reservas")
@exige_login
def minhas_reservas():
    u = usuario_logado()
    where = "" if u["perfil"] == "admin" else "WHERE r.usuario_id = %s"
    params = () if u["perfil"] == "admin" else (u["id"],)
    rows = consultar(SQL_RESERVAS + where + " ORDER BY r.data DESC, r.inicio DESC", params)
    return jsonify([reserva_json(r) for r in rows])


@app.get("/api/solicitacoes")
@exige_login
def solicitacoes():
    u = usuario_logado()
    where = "WHERE r.status = 'Em análise'" if u["perfil"] == "admin" \
        else "WHERE r.usuario_id = %s AND r.status = 'Em análise'"
    params = () if u["perfil"] == "admin" else (u["id"],)
    rows = consultar(SQL_RESERVAS + where + " ORDER BY r.data, r.inicio", params)
    return jsonify([reserva_json(r) for r in rows])


@app.post("/api/reservas")
@exige_login
def nova_reserva():
    u = usuario_logado()
    d = request.get_json(force=True)

    # O site do professor envia os campos com nomes curtos (ini, fin,
    # pes, obs); aceitamos também os nomes completos (inicio, finalidade,
    # pessoas, descricao). Era aqui que a reserva dava "erro no servidor":
    # o back-end esperava os nomes completos e o site mandava os curtos.
    def campo(*nomes):
        for n in nomes:
            v = d.get(n)
            if v not in (None, ""):
                return v
        return None

    sala_id = campo("salaId", "sala_id", "sala")
    data = campo("data")
    # DATA FINAL (opcional): reservas de longa duração — cursos técnicos
    # e afins que ocupam a sala por meses (ex.: jan/2027 a dez/2028).
    data_fim = campo("dataFim", "data_fim")
    inicio = campo("inicio", "ini")
    fim = campo("fim")
    turma = campo("turma")
    finalidade = campo("finalidade", "fin")
    pessoas = campo("pessoas", "pes")
    observacoes = campo("descricao", "obs")
    foto = d.get("fotoProfessor") or u["foto"] or ""

    if not sala_id or not data or not inicio or not fim:
        return erro("Informe a sala, a data e os horários da reserva.")

    # BLOQUEIO DE DATA PASSADA: a reserva só é aceita para hoje ou
    # para o futuro. Dias, meses e anos anteriores são recusados aqui
    # no servidor — mesmo que alguém consiga burlar o site.
    try:
        data_reserva = datetime.strptime(data, "%Y-%m-%d").date()
    except ValueError:
        return erro("Data inválida. Use o formato AAAA-MM-DD.")
    if data_reserva < date.today():
        return erro("Não é possível solicitar reserva para uma data anterior a hoje.")

    # Validação da DATA FINAL do curso longo: precisa ter formato
    # válido, não pode ser anterior a hoje e não pode vir ANTES da
    # data de início. Se veio vazia, a reserva é de um dia só (NULL).
    if data_fim:
        try:
            data_fim_reserva = datetime.strptime(data_fim, "%Y-%m-%d").date()
        except ValueError:
            return erro("Data final inválida. Use o formato AAAA-MM-DD.")
        if data_fim_reserva < date.today():
            return erro("Não é possível solicitar reserva para uma data anterior a hoje.")
        if data_fim_reserva < data_reserva:
            return erro("A data final deve ser igual ou posterior à data de início.")
    else:
        data_fim_reserva = None

    # RESERVA DE LONGA DURAÇÃO = CURSO/TURMA: o nome da turma é
    # obrigatório porque é ele que aparece em "Minhas turmas" (docente)
    # e na seção Turmas do painel do administrador (versão 2.18).
    if data_fim_reserva and not (turma or "").strip():
        return erro(
            "Informe o nome da turma (ou do curso): nas reservas de longa "
            "duração ela aparece em \"Minhas turmas\" e no painel do administrador.")

    # Quantidade de pessoas: número simples; texto vazio/inválido vira None.
    if isinstance(pessoas, str) and pessoas.strip().isdigit():
        pessoas = int(pessoas)
    elif isinstance(pessoas, str):
        pessoas = None

    # CAPACIDADE DA SALA: se a sala tem capacidade, a quantidade de
    # pessoas não pode passar disso. O site também só deixa ao enviar,
    # mas aqui garantimos qualquer cliente (inclusive POST direto).
    if pessoas is not None:
        sala_info = consultar(
            "SELECT capacidade FROM salas WHERE id = %s", (sala_id,), um=True)
        if sala_info and sala_info["capacidade"] is not None:
            cap = int(sala_info["capacidade"])
            if cap < 1 or pessoas > cap:
                return erro(
                    f"Confira a quantidade de pessoas: a sala suporta "
                    f"no máximo {cap} pessoa(s) e você indicou {pessoas}.", 400)

    # CONFLITO DE PERÍODO: duas reservas da mesma sala se chocam quando
    # os seus intervalos de datas se cruzam E os horários se sobrepõem.
    # COALESCE(data_fim, data) = último dia de cada reserva existente
    # (reserva antiga, de um dia, termina no próprio dia). A comparação
    # vale também para reservas de longa duração gravadas antes.
    conflito = consultar(
        """SELECT r.id, r.data, r.data_fim, r.inicio, r.fim, r.turma,
                  s.nome AS sala_nome
           FROM reservas r JOIN salas s ON s.id = r.sala_id
           WHERE r.sala_id = %s
           AND r.status IN ('Em análise','Aprovada','Confirmada')
           AND COALESCE(r.data_fim, r.data) >= %s
           AND r.data <= %s
           AND r.inicio < %s AND r.fim > %s
           ORDER BY r.data, r.inicio LIMIT 1""",
        (sala_id, data, data_fim_reserva or data, fim, inicio), um=True)
    if conflito:
        return erro(_mensagem_de_conflito(conflito), 409)

    # OCUPAÇÃO PELA TURMA: nos dias da semana em que uma turma usa a
    # sala (dentro do período do curso), a sala não pode ser pedida.
    # Nos demais dias ela segue livre para outro curso.
    ocupante, dia_ocupado = _turma_ocupante_no_periodo(
        sala_id, data_reserva, data_fim_reserva or data_reserva)
    if ocupante:
        return erro(
            f"A sala está ocupada pela turma {ocupante['nome']} no dia "
            f"{dia_ocupado.strftime('%d/%m/%Y')} ({NOME_DIAS[dia_ocupado.weekday()]}), "
            "um dos dias de aula da turma. Escolha outro dia ou outra sala.", 409)

    rid = executar(
        """INSERT INTO reservas (usuario_id, sala_id, data, data_fim, inicio, fim,
           turma, finalidade, pessoas, observacoes, foto_professor)
           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
        (u["id"], sala_id, data, data_fim_reserva, inicio, fim, turma,
         finalidade, pessoas, observacoes, foto),
    )
    # RESERVA DE LONGA DURAÇÃO = CURSO: a turma nasce JUNTO com a
    # reserva (v2.18). Assim o curso aparece na hora em "Minhas turmas"
    # do docente — e na seção Turmas do painel do administrador — sem
    # depender de o admin criar a turma à mão.
    turma_criada = _criar_turma_da_reserva(
        rid, u["id"], sala_id, data_reserva, data_fim_reserva,
        inicio, fim, turma, finalidade, pessoas)
    # Avisar os administradores: a solicitação entra no painel do admin
    # (Solicitações) e no sino de notificações dele.
    sala = consultar("SELECT nome FROM salas WHERE id = %s", (sala_id,), um=True)
    periodo = (f"em {data}" if not data_fim_reserva
               else f"de {data} a {data_fim_reserva}")
    avisar_admins(
        "Nova solicitação de reserva",
        f"{u['nome']} solicitou a sala {sala['nome'] if sala else sala_id} "
        f"{periodo} das {inicio} às {fim}."
        + (" A turma do curso já foi criada na seção Turmas."
           if turma_criada else ""),
        "reserva")
    # Devolve a reserva pronta no formato do site (com número, sala,
    # status etc.), para o professor ver a solicitação na hora.
    r = consultar(SQL_RESERVAS + " WHERE r.id = %s", (rid,), um=True)
    return jsonify(reserva_json(r) if r else {"ok": True, "id": rid}), 201


@app.patch("/api/reservas/<int:rid>/cancelar")
@exige_login
def cancelar_reserva(rid):
    u = usuario_logado()
    r = consultar("SELECT * FROM reservas WHERE id = %s", (rid,), um=True)
    if not r or (r["usuario_id"] != u["id"] and u["perfil"] != "admin"):
        return erro("Reserva não encontrada.", 404)
    executar("UPDATE reservas SET status = 'Cancelada' WHERE id = %s", (rid,))
    # Reserva longa cancelada não é mais um curso: a turma que nasceu
    # dela sai de "Minhas turmas" e da seção Turmas do admin (v2.18).
    _excluir_turma_da_reserva(rid)
    return jsonify({"ok": True})


@app.patch("/api/reservas/<int:rid>/status")
@exige_admin
def status_reserva(rid):
    d = request.get_json(force=True)
    return _mudar_status(rid, d.get("status"), d)


@app.get("/api/notificacoes")
@exige_login
def notificacoes():
    u = usuario_logado()
    rows = consultar(
        "SELECT * FROM notificacoes WHERE usuario_id = %s ORDER BY criada_em DESC", (u["id"],))
    return jsonify(_notificacoes_json(rows))


@app.get("/api/inicio")
def inicio():
    """Tudo que a página precisa ao abrir, em UMA chamada ao servidor.

    Antes o site fazia 5 chamadas separadas (perfil, salas, reservas,
    solicitações e notificações), cada uma abrindo consultas próprias —
    agora é 1 chamada rápida. Sem login: devolve tudo vazio e a tela
    de login aparece normalmente.

    "sessaoInativa" conta ao site POR QUE a pessoa não está usando o
    sistema: "desativada" (o admin desativou a conta), "recusado"
    (cadastro recusado) ou "pendente". Com isso a TELA DE LOGIN mostra
    o aviso na hora — quem foi desativado não fica sem saber o motivo.
    """
    vazio = {
        "perfil": None, "salas": [], "reservas": [],
        "solicitacoes": [], "notificacoes": [], "sessaoInativa": None,
    }

    uid = session.get("usuario_id")
    u = consultar("SELECT * FROM usuarios WHERE id = %s", (uid,), um=True) if uid else None

    if not u:
        # Sem sessão (normal) OU a conta da sessão sumiu/desativaram
        # enquanto ela estava aberta: o aviso só faz sentido no 2º caso.
        if uid:
            vazio["sessaoInativa"] = "desativada"
        return jsonify(vazio)

    status = u.get("status_cadastro") or "aprovado"
    if u["ativo"] != 1 or status != "aprovado":
        # A conta existia, mas foi RECUSADA ou DESATIVADA com a sessão
        # aberta (ou está pendente de aprovação). Avisamos o motivo.
        vazio["sessaoInativa"] = status if status in ("pendente", "recusado") else "desativada"
        return jsonify(vazio)

    eh_admin = u["perfil"] == "admin"
    eqs = equipamentos_por_sala()

    return jsonify({
        "perfil": usuario_json(u),
        "sessaoInativa": None,
        "salas": [
            sala_json(s, eqs.get(s["id"], []), imagem_url=True)
            for s in consultar("SELECT * FROM salas ORDER BY nome")
        ],
        "reservas": [
            reserva_json(r, foto_url=True) for r in consultar(
                SQL_RESERVAS + ("" if eh_admin else "WHERE r.usuario_id = %s")
                + " ORDER BY r.data DESC, r.inicio DESC",
                () if eh_admin else (u["id"],))
        ],
        "solicitacoes": [
            reserva_json(r, foto_url=True) for r in consultar(
                SQL_RESERVAS
                + ("WHERE r.status = 'Em análise'" if eh_admin
                   else "WHERE r.usuario_id = %s AND r.status = 'Em análise'")
                + " ORDER BY r.data, r.inicio",
                () if eh_admin else (u["id"],))
        ],
        "notificacoes": _notificacoes_json(consultar(
            "SELECT * FROM notificacoes WHERE usuario_id = %s ORDER BY criada_em DESC",
            (u["id"],))),
    })


def _imagem_decodificada(valor):
    """Transforma o texto de salas.imagem (data URL ou base64 puro) em
    (bytes, mimetype). Devolve None quando não há imagem válida."""
    if not valor:
        return None
    mime = "image/jpeg"
    b64 = valor
    if valor.startswith("data:"):
        cabecalho, sep, b64 = valor.partition(",")
        if not sep:
            return None
        tipo = cabecalho[5:].split(";")[0].strip().lower()
        if tipo.startswith("image/"):
            mime = tipo
    try:
        dados = base64.b64decode(b64)
    except Exception:
        return None
    return (dados, mime) if dados else None


def _resposta_de_imagem(dados, mime, cache="public"):
    """Resposta de imagem com ETag + cache do navegador (evita rebaixar
    a mesma foto em cada troca de página)."""
    etag = hashlib.md5(dados).hexdigest()
    if request.headers.get("If-None-Match", "").strip('"') == etag:
        resposta = app.response_class(status=304)
    else:
        resposta = app.response_class(dados, mimetype=mime)
    resposta.set_etag(etag)
    resposta.headers["Cache-Control"] = f"{cache}, max-age=3600"
    return resposta


@app.get("/api/salas/<int:sid>/imagem")
def imagem_da_sala(sid):
    """Foto da sala servida como ARQUIVO, não dentro do JSON.

    Antes, o /api/inicio devolvia as fotos em base64 (data URL): eram
    ~5,8 MB baixados de novo a CADA troca de página, o que travava o
    painel do docente na escola. Agora o JSON traz apenas esta URL e o
    navegador guarda a imagem (ETag + cache), então as próximas telas
    abrem sem baixar foto nenhuma.
    """
    linha = consultar("SELECT imagem FROM salas WHERE id = %s", (sid,), um=True)
    imagem = _imagem_decodificada(linha["imagem"] if linha else None)
    if not imagem:
        return erro("Imagem não encontrada.", 404)
    dados, mime = imagem
    return _resposta_de_imagem(dados, mime)


@app.get("/api/reservas/<int:rid>/foto")
@exige_login
def foto_da_reserva(rid):
    """Foto de quem fez a reserva, servida fora do JSON (ver reserva_json).

    Só o dono da reserva ou um admin pode ver a foto — antes ela vinha
    embutida nos dados de qualquer reserva que a pessoa já podia abrir.
    """
    u = usuario_logado()
    linha = consultar(
        "SELECT usuario_id, foto_professor FROM reservas WHERE id = %s",
        (rid,), um=True)
    if not linha or (u["perfil"] != "admin" and linha["usuario_id"] != u["id"]):
        return erro("Foto não encontrada.", 404)
    imagem = _imagem_decodificada(linha["foto_professor"])
    if not imagem:
        return erro("Foto não encontrada.", 404)
    dados, mime = imagem
    return _resposta_de_imagem(dados, mime, cache="private")


@app.patch("/api/notificacoes/lidas")
@exige_login
def marcar_lidas():
    executar("UPDATE notificacoes SET lida = 1 WHERE usuario_id = %s",
             (usuario_logado()["id"],))
    return jsonify({"ok": True})


# ---------------------------------------------------------------------------
# Área do administrador
# ---------------------------------------------------------------------------

@app.post("/api/admin/login")
def admin_login():
    d = request.get_json(force=True)
    # Aceita e-mail OU nome de usuário, como no login comum.
    identificador = (d.get("email") or "").strip()
    u = consultar(
        "SELECT * FROM usuarios WHERE (email = %s OR usuario = %s) "
        "AND perfil = 'admin' AND ativo = 1",
        (identificador, identificador), um=True)
    if not u or not check_password_hash(u["senha_hash"], d.get("senha", "")):
        return erro("E-mail/usuário ou senha incorretos.", 401)
    session["usuario_id"] = u["id"]
    return jsonify(usuario_json(u))


@app.get("/api/admin/sessao")
def admin_sessao():
    u = usuario_logado()
    if not u or u["perfil"] != "admin":
        return jsonify(None)
    return jsonify({**usuario_json(u), "papel": "admin"})


@app.post("/api/admin/logout")
def admin_logout():
    session.clear()
    return jsonify({"ok": True})


@app.get("/api/admin/primeiro-acesso")
def admin_primeiro_acesso():
    """Diz à tela de login se ainda falta criar o primeiro administrador.

    Enquanto adminExiste for False, o link "Criar conta" aparece na tela
    de login do admin. Depois que o primeiro admin é criado, o link some
    e o próprio servidor recusa novas tentativas de auto-cadastro (403) —
    ninguém entra no painel sem ter conta e fazer login.
    """
    existe = consultar(
        "SELECT id FROM usuarios WHERE perfil = 'admin' AND ativo = 1 LIMIT 1",
        um=True) is not None
    return jsonify({"adminExiste": existe})


@app.post("/api/admin/cadastro")
def admin_cadastro():
    """Cria a conta do PRIMEIRO administrador pela tela de login do admin.

    Funciona APENAS enquanto o sistema não tem nenhum administrador ativo
    (primeiro acesso) — assim ninguém consegue "entrar sem conta" criando
    administradores por conta própria depois que o sistema já tem um.
    Depois disso, novas contas de admin só pelo terminal (criar_admin.py).
    Valem as MESMAS regras do cadastro comum: nome de usuário válido e
    senha FORTE. Ao criar, a conta já entra logada no painel.
    """
    # REGRA DE SEGURANÇA: já existe administrador? Então não se cria
    # conta nenhuma por aqui — é preciso ter conta e FAZER LOGIN.
    if consultar(
            "SELECT id FROM usuarios WHERE perfil = 'admin' AND ativo = 1 LIMIT 1",
            um=True):
        return erro(
            "Este sistema já tem um administrador. Use a tela de login "
            "com a sua conta. (Para criar outro admin, rode no terminal: "
            "python criar_admin.py)", 403)

    d = request.get_json(force=True)
    if not d.get("nome") or not d.get("email") or not d.get("senha"):
        return erro("Nome, e-mail e senha são obrigatórios.")

    usuario = (d.get("usuario") or "").strip()
    msg = erro_usuario(usuario)
    if msg:
        return erro(msg)
    if consultar("SELECT id FROM usuarios WHERE usuario = %s", (usuario,), um=True):
        return erro("Este nome de usuário já está em uso. Escolha outro.", 409)
    if consultar("SELECT id FROM usuarios WHERE email = %s", (d["email"],), um=True):
        return erro("E-mail já cadastrado.", 409)

    faltando = regras_faltando(d["senha"])
    if faltando:
        return erro(mensagem_senha(faltando))

    uid = executar(
        """INSERT INTO usuarios (nome, usuario, email, cargo, perfil, senha_hash)
           VALUES (%s,%s,%s,'Administrador','admin',%s)""",
        (d["nome"], usuario, d["email"], generate_password_hash(d["senha"])),
    )
    session["usuario_id"] = uid
    return jsonify({"ok": True, "id": uid}), 201


@app.get("/api/admin/reservas")
@exige_admin
def admin_reservas():
    rows = consultar(SQL_RESERVAS + " ORDER BY r.data DESC, r.inicio DESC")
    return jsonify([reserva_json(r) for r in rows])


@app.get("/api/admin/bootstrap")
@exige_admin
def admin_bootstrap():
    """TUDO que o painel precisa em UMA chamada (v2.15 — DESEMPENHO).

    Antes o painel fazia 8 requisições ao abrir (sessão, salas, reservas,
    usuários, turmas, notificações, histórico e configurações), cada uma
    com suas consultas ao banco. Agora é 1 ida ao servidor só — e, com o
    cache em memória, abrir o painel de novo responde SEM repetir as
    consultas. O painel continua chamando as rotas antigas normalmente
    (elas continuam existindo para as outras telas e para compatibilidade).
    """
    u = usuario_logado()
    chave = ("admin_bootstrap", u["id"])
    dado = _cache_get(chave)
    if dado is None:
        eqs = equipamentos_por_sala()
        turmas = consultar("SELECT * FROM turmas ORDER BY nome")
        vinculos = consultar(
            """SELECT td.turma_id, u.id, u.nome, u.foto, u.cargo
               FROM turma_docentes td
               JOIN usuarios u ON u.id = td.usuario_id
               ORDER BY u.nome""")
        por_turma = {}
        for v in vinculos:
            por_turma.setdefault(v["turma_id"], []).append({
                "id": v["id"], "nome": v["nome"], "foto": v["foto"], "cargo": v["cargo"]})
        professores = {x["id"]: x for x in consultar("SELECT id, nome, foto, cargo FROM usuarios")}
        salas = {x["id"]: x for x in consultar("SELECT id, nome, bloco FROM salas")}

        # Usuários com as turmas de cada um (mesma regra de /admin/usuarios).
        lista_usuarios = [usuario_json(x) for x in consultar("SELECT * FROM usuarios ORDER BY nome")]
        por_usuario = {}
        for v in consultar("SELECT usuario_id, turma_id FROM turma_docentes"):
            por_usuario.setdefault(v["usuario_id"], []).append(v["turma_id"])
        for item in lista_usuarios:
            item["turmas"] = por_usuario.get(item["id"], [])

        c = consultar("SELECT * FROM configuracoes WHERE id = 1", um=True)
        config = None
        if c:
            config = {
                "dias": [int(x) for x in (c["dias"] or "").split(",") if x != ""],
                "abertura": fmt_hora(c["abertura"]),
                "fechamento": fmt_hora(c["fechamento"]),
                "duracaoMaxHoras": c["duracao_max_horas"],
                "antecedenciaMinHoras": c["antecedencia_min_horas"],
                "antecedenciaMaxDias": c["antecedencia_max_dias"],
            }

        dado = _cache_set(chave, {
            "sessao": {**usuario_json(u), "papel": "admin"},
            "salas": [sala_json(s, eqs.get(s["id"], []))
                      for s in consultar("SELECT * FROM salas ORDER BY nome")],
            "reservas": [reserva_json(r) for r in consultar(
                SQL_RESERVAS + " ORDER BY r.data DESC, r.inicio DESC")],
            "usuarios": lista_usuarios,
            "turmas": [turma_json(t, por_turma.get(t["id"], []), professores, salas)
                       for t in turmas],
            "notificacoes": _notificacoes_json(consultar(
                "SELECT * FROM notificacoes WHERE usuario_id = %s ORDER BY criada_em DESC",
                (u["id"],))),
            "historico": [{
                "id": h["id"], "tipo": h["tipo"], "descricao": h["descricao"],
                "autor": h["autor"],
                "quando": h["criado_em"].isoformat() if h["criado_em"] else None,
            } for h in consultar("SELECT * FROM historico ORDER BY criado_em DESC")],
            "config": config,
        })
    return jsonify(dado)


def _mudar_status(rid, status, d):
    permitidos = {"Aprovada": "Aprovação", "Recusada": "Recusa", "Cancelada": "Cancelamento"}
    if status not in permitidos:
        return erro("Status inválido.")
    r0 = consultar("SELECT * FROM reservas WHERE id = %s", (rid,), um=True)
    # Ao APROVAR, a sala não pode cair num dia de aula de uma turma
    # (a solicitação pode ter sido feita antes da turma existir).
    if status == "Aprovada" and r0:
        ocupante, dia_ocupado = _turma_ocupante_no_periodo(
            r0["sala_id"], r0["data"], r0["data_fim"] or r0["data"])
        if ocupante:
            return erro(
                f"Não é possível aprovar: a sala está ocupada pela turma "
                f"{ocupante['nome']} no dia {dia_ocupado.strftime('%d/%m/%Y')} "
                f"({NOME_DIAS[dia_ocupado.weekday()]}), um dos dias de aula da turma.",
                409)
    executar(
        "UPDATE reservas SET status = %s, motivo_recusa = %s, motivo_cancelamento = %s WHERE id = %s",
        (status, d.get("motivoRecusa"), d.get("motivoCancelamento"), rid))
    # Turma da reserva de longa duração (v2.18): sai do sistema junto com
    # a reserva recusada/cancelada e é garantida quando a reserva é
    # aprovada (inclusive as reservas longas gravadas antes desta versão).
    if r0:
        if status in ("Recusada", "Cancelada"):
            _excluir_turma_da_reserva(rid)
        elif status == "Aprovada" and r0.get("data_fim"):
            _criar_turma_da_reserva(
                rid, r0["usuario_id"], r0["sala_id"], r0["data"], r0["data_fim"],
                r0["inicio"], r0["fim"], r0["turma"], r0["finalidade"],
                r0["pessoas"])
    r = consultar(SQL_RESERVAS + " WHERE r.id = %s", (rid,), um=True)
    if r:
        fim_txt = r["data_fim"].isoformat() if r.get("data_fim") else None
        periodo = (f"em {r['data']}" if not fim_txt
                   else f"no período de {r['data']} a {fim_txt}")
        executar(
            "INSERT INTO notificacoes (usuario_id, titulo, mensagem, categoria) VALUES (%s,%s,%s,'reserva')",
            (r["usuario_id"], f"Reserva {status.lower()}",
             f"Sua reserva da sala {r['sala_nome']} {periodo} foi {status.lower()}."))
        executar(
            "INSERT INTO historico (tipo, descricao, autor) VALUES (%s,%s,%s)",
            (permitidos[status], f"Reserva #{rid} ({r['sala_nome']}) {status.lower()}.",
             usuario_logado()["nome"]))
    return jsonify({"ok": True})


@app.patch("/api/admin/reservas/<int:rid>/status")
@exige_admin
def admin_status_reserva(rid):
    d = request.get_json(force=True)
    return _mudar_status(rid, d.get("status"), d)


@app.get("/api/admin/usuarios")
@exige_admin
def admin_usuarios():
    lista = [usuario_json(u) for u in consultar("SELECT * FROM usuarios ORDER BY nome")]
    # Turmas de cada usuário (uma consulta só; vai como lista de ids no JSON).
    vinculos = consultar("SELECT usuario_id, turma_id FROM turma_docentes")
    por_usuario = {}
    for v in vinculos:
        por_usuario.setdefault(v["usuario_id"], []).append(v["turma_id"])
    for item in lista:
        item["turmas"] = por_usuario.get(item["id"], [])
    return jsonify(lista)


@app.put("/api/admin/usuarios/<int:uid>")
@exige_admin
def admin_editar_usuario(uid):
    d = request.get_json(force=True)
    # O admin também não edita mais matrícula; CPF/telefone conferidos.
    msg = erro_cpf_telefone(d.get("cpf"), d.get("telefone"))
    if msg:
        return erro(msg)
    executar(
        """UPDATE usuarios SET nome=%s, cpf=%s, email=%s, nascimento=%s,
           telefone=%s, cargo=%s WHERE id=%s""",
        (d.get("nome"), d.get("cpf"), d.get("email"), d.get("nascimento"),
         d.get("telefone"), d.get("cargo"), uid))
    # Turmas: se o painel mandou a lista (checkboxes), substitui o vínculo.
    # Sem a chave, nada muda (compatível com telas antigas do painel).
    if "turmas" in d:
        executar("DELETE FROM turma_docentes WHERE usuario_id = %s", (uid,))
        for tid in (d.get("turmas") or []):
            try:
                tid = int(tid)
            except (TypeError, ValueError):
                continue
            executar(
                "INSERT IGNORE INTO turma_docentes (turma_id, usuario_id) VALUES (%s,%s)",
                (tid, uid))
    return jsonify({"ok": True})


@app.patch("/api/admin/usuarios/<int:uid>")
@exige_admin
def admin_ativo_usuario(uid):
    d = request.get_json(force=True)
    if d.get("ativo"):
        # Ativar também APROVA o cadastro (por exemplo, um cadastro
        # pendente ativado por aqui entra no sistema normalmente).
        executar("UPDATE usuarios SET ativo = 1, status_cadastro = 'aprovado' WHERE id = %s", (uid,))
    else:
        # Desativar NÃO marca como recusado: a conta só fica desativada.
        executar("UPDATE usuarios SET ativo = 0 WHERE id = %s", (uid,))
    return jsonify({"ok": True})


@app.patch("/api/admin/usuarios/<int:uid>/aprovar")
@exige_admin
def admin_aprovar_cadastro(uid):
    """Admin ACEITA um cadastro: a conta é ativada e pode entrar.

    É o que atende a regra: o novo usuário só consegue acessar o
    sistema depois que o administrador aprova o cadastro dele.
    """
    u = consultar("SELECT * FROM usuarios WHERE id = %s", (uid,), um=True)
    if not u:
        return erro("Usuário não encontrado.", 404)
    executar("UPDATE usuarios SET ativo = 1, status_cadastro = 'aprovado' WHERE id = %s", (uid,))
    executar(
        "INSERT INTO notificacoes (usuario_id, titulo, mensagem, categoria) VALUES (%s,%s,%s,'sistema')",
        (uid, "Cadastro aprovado",
         "O administrador aprovou o seu cadastro. Já pode entrar no sistema "
         "com o seu e-mail ou nome de usuário."))
    executar(
        "INSERT INTO historico (tipo, descricao, autor) VALUES ('Aprovação',%s,%s)",
        (f"Cadastro aprovado: {u['nome']} ({u['email']}).", usuario_logado()["nome"]))
    return jsonify({"ok": True})


@app.patch("/api/admin/usuarios/<int:uid>/recusar")
@exige_admin
def admin_recusar_cadastro(uid):
    """Admin RECUSA um cadastro: a conta continua sem acesso."""
    u = consultar("SELECT * FROM usuarios WHERE id = %s", (uid,), um=True)
    if not u:
        return erro("Usuário não encontrado.", 404)
    d = request.get_json(silent=True) or {}
    motivo = (d.get("motivo") or "").strip()
    executar("UPDATE usuarios SET ativo = 0, status_cadastro = 'recusado' WHERE id = %s", (uid,))
    mensagem = "O administrador recusou o seu cadastro."
    if motivo:
        mensagem += f" Motivo: {motivo}"
    executar(
        "INSERT INTO notificacoes (usuario_id, titulo, mensagem, categoria) VALUES (%s,%s,%s,'sistema')",
        (uid, "Cadastro recusado", mensagem))
    executar(
        "INSERT INTO historico (tipo, descricao, autor) VALUES ('Recusa',%s,%s)",
        (f"Cadastro recusado: {u['nome']} ({u['email']}).", usuario_logado()["nome"]))
    return jsonify({"ok": True})


# ---------------------------------------------------------------------------
# CADASTRO DE USUÁRIOS PELO ADMINISTRADOR (docentes e coordenadores)
# ---------------------------------------------------------------------------
# Diferente do cadastro público (/api/cadastro), aqui a conta nasce
# APROVADA e ATIVA: o administrador que está criando já é a aprovação.

@app.post("/api/admin/usuarios")
@exige_admin
def admin_criar_usuario():
    d = request.get_json(force=True)

    nome = (d.get("nome") or "").strip()
    email = (d.get("email") or "").strip()
    if not nome or not email or not d.get("senha"):
        return erro("Nome, e-mail e senha são obrigatórios.")

    # 1) Nome de usuário (login alternativo): formato válido e único.
    usuario = (d.get("usuario") or "").strip()
    msg = erro_usuario(usuario)
    if msg:
        return erro(msg)
    if consultar("SELECT id FROM usuarios WHERE usuario = %s", (usuario,), um=True):
        return erro("Este nome de usuário já está em uso. Escolha outro.", 409)

    # 2) E-mail único.
    if consultar("SELECT id FROM usuarios WHERE email = %s", (email,), um=True):
        return erro("E-mail já cadastrado.", 409)

    # 3) Senha forte (mesmas regras do cadastro público).
    faltando = regras_faltando(d["senha"])
    if faltando:
        return erro(mensagem_senha(faltando))

    # 4) Cargo: Docente ou Coordenador.
    cargo = (d.get("cargo") or "").strip() or "Docente"
    if cargo not in CARGOS_PERMITIDOS:
        return erro("Tipo de usuário inválido: escolha Docente ou Coordenador.")

    # 5) Perfil da conta: professor comum ou outro administrador.
    perfil = d.get("perfil") or "professor"
    if perfil not in ("professor", "admin"):
        return erro("Perfil inválido.")

    # 6) CPF (11 números) e telefone (DDD + número) no formato certo.
    msg = erro_cpf_telefone(d.get("cpf"), d.get("telefone"), cpf_obrigatorio=True)
    if msg:
        return erro(msg)

    def valor(v):
        """Texto vazio vira NULL (evita erro do MySQL em colunas de data etc.)."""
        return v.strip() if isinstance(v, str) and v.strip() else (None if isinstance(v, str) else v)

    uid = executar(
        """INSERT INTO usuarios (nome, usuario, email, cpf, nascimento, telefone,
                                 cargo, perfil, foto, senha_hash,
                                 status_cadastro, ativo)
           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'aprovado',1)""",
        (nome, usuario, email, valor(d.get("cpf")), valor(d.get("nascimento")),
         valor(d.get("telefone")), cargo, perfil, valor(d.get("foto")),
         generate_password_hash(d["senha"])))

    # Turmas em que o novo docente já entra (ids enviados pelo painel).
    _vincular_turmas_do_usuario(uid, d.get("turmas"))

    # A conta já entra no sistema; avisamos a pessoa dentro do próprio
    # sistema (a notificação aparece no primeiro login).
    executar(
        "INSERT INTO notificacoes (usuario_id, titulo, mensagem, categoria) VALUES (%s,%s,%s,'sistema')",
        (uid, "Bem-vindo(a) ao sistema!",
         "O administrador criou a sua conta. Entre com o e-mail ou nome de "
         "usuário e a senha definidos no cadastro."))

    executar(
        "INSERT INTO historico (tipo, descricao, autor) VALUES ('Alteração',%s,%s)",
        (f"Usuário criado pelo administrador: {nome} ({email})"
         + ("." if perfil == "professor" else " — perfil ADMINISTRADOR."),
         usuario_logado()["nome"]))

    return jsonify({"ok": True, "id": uid}), 201


def _vincular_turmas_do_usuario(uid, ids_turmas):
    """Grava o vínculo do usuário com as turmas escolhidas (ignora ids
    inválidos — turma excluída por outra aba, por exemplo)."""
    for tid in (ids_turmas or []):
        try:
            tid = int(tid)
        except (TypeError, ValueError):
            continue
        if not consultar("SELECT id FROM turmas WHERE id = %s", (tid,), um=True):
            continue
        executar(
            "INSERT IGNORE INTO turma_docentes (turma_id, usuario_id) VALUES (%s,%s)",
            (tid, uid))


# ---------------------------------------------------------------------------
# TURMAS (painel do administrador)
# ---------------------------------------------------------------------------

def turma_json(t, docentes=None, professores=None, salas=None):
    prof = (professores or {}).get(t.get("professor_id"))
    sala = (salas or {}).get(t.get("sala_id"))
    return {
        "id": t["id"],
        "nome": t["nome"],
        "turno": t.get("turno"),
        "curso": t.get("curso"),
        # CAMPOS DO CURSO (versão 2.5): professor responsável, período,
        # quantidade de alunos e a sala onde o curso acontece.
        "professor": ({"id": prof["id"], "nome": prof["nome"],
                       "foto": prof["foto"], "cargo": prof["cargo"]} if prof else None),
        "dataInicio": t.get("data_inicio").isoformat() if t.get("data_inicio") else None,
        "dataFim": t.get("data_fim").isoformat() if t.get("data_fim") else None,
        "alunos": t.get("alunos"),
        "salaId": t.get("sala_id"),
        "salaNome": sala["nome"] if sala else None,
        "salaBloco": sala["bloco"] if sala else None,
        # Dias da semana em que a turma usa a sala (0=Segunda … 6=Domingo).
        "dias": [int(x) for x in str(t.get("dias") or "").split(",") if x.strip().isdigit()],
        # reservaId: a turma nasceu de uma RESERVA DE LONGA DURAÇÃO do
        # docente (NULL = turma criada pelo administrador) — v2.18.
        "reservaId": t.get("reserva_id"),
        "criadaEm": t["criado_em"].isoformat() if t.get("criado_em") else None,
        "docentes": docentes or [],
    }


@app.get("/api/admin/turmas")
@exige_admin
def admin_turmas():
    turmas = consultar("SELECT * FROM turmas ORDER BY nome")
    vinculos = consultar(
        """SELECT td.turma_id, u.id, u.nome, u.foto, u.cargo
           FROM turma_docentes td
           JOIN usuarios u ON u.id = td.usuario_id
           ORDER BY u.nome""")
    por_turma = {}
    for v in vinculos:
        por_turma.setdefault(v["turma_id"], []).append({
            "id": v["id"], "nome": v["nome"], "foto": v["foto"], "cargo": v["cargo"]})
    professores = {u["id"]: u for u in consultar("SELECT id, nome, foto, cargo FROM usuarios")}
    salas = {s["id"]: s for s in consultar("SELECT id, nome, bloco FROM salas")}
    return jsonify([turma_json(t, por_turma.get(t["id"], []), professores, salas) for t in turmas])


@app.get("/api/minhas-turmas")
@exige_login
def minhas_turmas():
    """Todas as turmas em que o usuário logado atua como docente.

    O painel do docente ganhou a tela "Minhas turmas": em vez de depender
    do painel do admin, o professor vê de uma vez as turmas em que leciona
    — com o professor responsável, os co-docentes, a sala do curso, os
    dias da semana e a quantidade de alunos. Sem vínculo, devolve lista
    vazia e a tela mostra o aviso de "nenhuma turma".
    """
    uid = session.get("usuario_id")
    turmas = consultar(
        """SELECT t.* FROM turmas t
           JOIN turma_docentes td ON td.turma_id = t.id
           WHERE td.usuario_id = %s
           ORDER BY t.nome""", (uid,))
    if not turmas:
        return jsonify([])
    # docentes de cada turma + dados de professor responsável e sala
    vinculos = consultar(
        """SELECT td.turma_id, u.id, u.nome, u.foto, u.cargo
           FROM turma_docentes td
           JOIN usuarios u ON u.id = td.usuario_id
           ORDER BY u.nome""")
    por_turma = {}
    for v in vinculos:
        por_turma.setdefault(v["turma_id"], []).append({
            "id": v["id"], "nome": v["nome"], "foto": v["foto"], "cargo": v["cargo"]})
    professores = {u["id"]: u for u in consultar("SELECT id, nome, foto, cargo FROM usuarios")}
    salas = {s["id"]: s for s in consultar("SELECT id, nome, bloco FROM salas")}
    return jsonify([turma_json(t, por_turma.get(t["id"], []), professores, salas)
                    for t in turmas])


# ---------------------------------------------------------------------------
# Campos do CURSO da turma (versão 2.5): professor responsável, período
# (data inicial/final), quantidade de alunos e a sala do curso.
# Na versão 2.6 a turma também guarda os DIAS DA SEMANA em que usa a
# sala (0=Segunda … 6=Domingo, mesma convenção do weekday() do Python).
# ---------------------------------------------------------------------------

NOME_DIAS = ["Segunda", "Terça", "Quarta", "Quinta", "Sexta", "Sábado", "Domingo"]


def _dias_do_curso(valor):
    """Lê os dias da semana em que a turma usa a sala. Aceita lista
    [1,3] ou texto "1,3". Devolve (lista_ordenada, None) ou
    (None, mensagem_de_erro). Vazio → (None, None)."""
    if valor in ("", None):
        return None, None
    if isinstance(valor, str):
        bruto = [p.strip() for p in valor.split(",") if p.strip()]
    elif isinstance(valor, (list, tuple)):
        bruto = list(valor)
    else:
        return None, "Dias da semana inválidos."
    dias = []
    for x in bruto:
        try:
            x = int(x)
        except (TypeError, ValueError):
            return None, "Dias da semana inválidos."
        if not 0 <= x <= 6:
            return None, "Cada dia da semana deve ser de 0 (segunda) a 6 (domingo)."
        if x not in dias:
            dias.append(x)
    if not dias:
        return None, "Selecione pelo menos um dia da semana para a turma usar a sala."
    return sorted(dias), None


def _dias_texto(dias):
    """Lista [1,3] → "Segunda e Quarta" (para mensagens e histórico)."""
    nomes = [NOME_DIAS[x] for x in (dias or [])]
    if not nomes:
        return ""
    if len(nomes) == 1:
        return nomes[0]
    return ", ".join(nomes[:-1]) + " e " + nomes[-1]


def _data_do_curso(valor, nome_campo):
    """Converte 'AAAA-MM-DD' em date (mesmo padrão das reservas).
    Devolve (data, None) ou (None, mensagem_de_erro). Vazio → None."""
    if not valor:
        return None, None
    try:
        return datetime.strptime(str(valor), "%Y-%m-%d").date(), None
    except ValueError:
        return None, f"Data {nome_campo} inválida. Use o formato AAAA-MM-DD."


def _campos_do_curso_turma(d):
    """Lê e valida os campos do curso vindos do painel.
    Devolve (dicionário_de_valores, None) ou (None, mensagem_de_erro)."""
    professor_id = d.get("professor")
    if professor_id in ("", None):
        professor_id = None
    else:
        try:
            professor_id = int(professor_id)
        except (TypeError, ValueError):
            return None, "Professor responsável inválido."
        if not consultar("SELECT id FROM usuarios WHERE id = %s", (professor_id,), um=True):
            return None, "O professor responsável escolhido não existe mais. Atualize a página."

    data_inicio, msg = _data_do_curso(d.get("dataInicio"), "inicial")
    if msg:
        return None, msg
    data_fim, msg = _data_do_curso(d.get("dataFim"), "final")
    if msg:
        return None, msg
    if data_inicio and data_fim and data_fim < data_inicio:
        return None, "A data final do curso deve ser igual ou posterior à data inicial."

    alunos = d.get("alunos")
    if alunos in ("", None):
        alunos = None
    else:
        try:
            alunos = int(alunos)
        except (TypeError, ValueError):
            return None, "A quantidade de alunos deve ser um número."
        if alunos < 1:
            return None, "A quantidade de alunos deve ser pelo menos 1."

    sala_id = d.get("salaId")
    if sala_id in ("", None):
        sala_id = None
    else:
        try:
            sala_id = int(sala_id)
        except (TypeError, ValueError):
            return None, "Sala do curso inválida."
        if not consultar("SELECT id FROM salas WHERE id = %s", (sala_id,), um=True):
            return None, "A sala escolhida não existe mais. Atualize a página."

    # DIAS DA SEMANA em que a turma usa a sala: nos demais dias a sala
    # fica livre para outros cursos (a checagem é nas reservas).
    dias, msg = _dias_do_curso(d.get("dias"))
    if msg:
        return None, msg

    return {
        "professor_id": professor_id,
        "data_inicio": data_inicio,
        "data_fim": data_fim,
        "alunos": alunos,
        "sala_id": sala_id,
        "dias": dias,
    }, None


def _docentes_da_turma(d, professor_id):
    """Lista final de docentes da turma = professor responsável + os
    extras marcados (sem duplicar)."""
    ids = []
    for uid in [professor_id] + list(d.get("docentes") or []):
        try:
            uid = int(uid)
        except (TypeError, ValueError):
            continue
        if uid not in ids:
            ids.append(uid)
    return ids


def _avisar_docentes_nova_turma(nome_turma, campos, ids, anteriores=()):
    """Notifica os docentes ADICIONADOS à turma (na criação, todos; na
    edição, só quem entrou agora — quem já era vinculado não recebe de
    novo). O professor responsável recebe os detalhes completos do
    curso: período, sala e quantidade de alunos."""
    novos = [i for i in ids if i not in set(anteriores or ())]
    if not novos:
        return

    detalhes = ""
    if campos.get("data_inicio"):
        periodo = f"Período do curso: {campos['data_inicio'].strftime('%d/%m/%Y')}"
        periodo += (f" a {campos['data_fim'].strftime('%d/%m/%Y')}."
                    if campos.get("data_fim") else " em diante.")
        detalhes += " " + periodo
    if campos.get("sala_id"):
        s = consultar("SELECT nome FROM salas WHERE id = %s", (campos["sala_id"],), um=True)
        if s:
            detalhes += f" Sala: {s['nome']}."
    if campos.get("alunos"):
        detalhes += f" Quantidade de alunos: {campos['alunos']}."
    if campos.get("dias"):
        detalhes += (" Dias de aula na sala: " if campos.get("sala_id") else " Dias de aula: ") \
            + _dias_texto(campos["dias"]) + "."

    for uid in novos:
        if not consultar("SELECT id FROM usuarios WHERE id = %s", (uid,), um=True):
            continue   # docente inválido/excluído: sem vínculo, sem notificação
        responsavel = campos.get("professor_id") == uid
        titulo = "Você é o professor responsável por uma nova turma" if responsavel \
            else "Você foi adicionado a uma nova turma"
        mensagem = (f"O administrador adicionou você à turma \"{nome_turma}\""
                    + (" como professor responsável." if responsavel else ".")
                    + detalhes)
        executar(
            "INSERT INTO notificacoes (usuario_id, titulo, mensagem, categoria) VALUES (%s,%s,%s,'avisos')",
            (uid, titulo, mensagem))


# ---------------------------------------------------------------------------
# TURMA CRIADA POR UMA RESERVA DE LONGA DURAÇÃO (v2.18)
# ---------------------------------------------------------------------------
# Quando o DOCENTE pede uma sala por um período longo (data final
# preenchida), a reserva também cria uma turma: é assim que o curso
# aparece na hora em "Minhas turmas" do docente e na seção Turmas do
# painel do administrador. A coluna turmas.reserva_id guarda a reserva
# de origem.

def _nome_de_turma_livre(base):
    """Nome único para a turma (a coluna turmas.nome é UNIQUE)."""
    base = " ".join(str(base or "").split())[:80] or "Curso"
    nome, n = base, 1
    while consultar("SELECT id FROM turmas WHERE nome = %s", (nome,), um=True):
        n += 1
        sufixo = f" ({n})"
        nome = base[:80 - len(sufixo)] + sufixo
    return nome


def _turno_pelo_horario(inicio):
    """Manhã / Tarde / Noite a partir do horário inicial (HH:MM)."""
    try:
        hora = int(str(inicio).split(":")[0])
    except (TypeError, ValueError):
        return None
    if hora < 12:
        return "Manhã"
    if hora < 18:
        return "Tarde"
    return "Noite"


def _dias_no_periodo(data_ini, data_fim):
    """Dias da semana (0=Segunda … 6=Domingo) que existem no período."""
    dias = set()
    d = data_ini
    while d <= data_fim:
        dias.add(d.weekday())
        d += timedelta(days=1)
    return sorted(dias)


def _criar_turma_da_reserva(rid, usuario_id, sala_id, data_ini, data_fim,
                            inicio, fim, nome, finalidade, pessoas):
    """Cria a turma de uma reserva de longa duração (ou devolve a existente).

    A turma recebe o professor (o docente que reservou), o período, a
    sala, a quantidade de alunos e os dias da semana que o período cobre.
    Devolve o id da turma — None quando a reserva é de um dia só.
    """
    if not data_fim:
        return None
    existente = consultar(
        "SELECT id FROM turmas WHERE reserva_id = %s", (rid,), um=True)
    if existente:
        return existente["id"]

    inicio_txt = inicio if isinstance(inicio, str) else fmt_hora(inicio)
    curso = " ".join(str(finalidade or "").split())[:80] or None
    tid = executar(
        """INSERT INTO turmas (nome, turno, curso, professor_id, data_inicio,
                               data_fim, alunos, sala_id, dias, reserva_id)
           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
        (_nome_de_turma_livre(nome), _turno_pelo_horario(inicio_txt), curso,
         usuario_id, data_ini, data_fim, pessoas, sala_id,
         ",".join(str(x) for x in _dias_no_periodo(data_ini, data_fim)), rid))
    executar(
        "INSERT IGNORE INTO turma_docentes (turma_id, usuario_id) VALUES (%s,%s)",
        (tid, usuario_id))
    return tid


def sincronizar_turmas_das_reservas():
    """Garante a turma de TODA reserva de longa duração ativa (v2.18).

    Roda ao ligar o servidor: as reservas longas gravadas ANTES desta
    versão (ou aprovadas depois) passam a aparecer em "Minhas turmas"
    do docente e na seção Turmas do painel do administrador. É seguro
    rodar quantas vezes quiser: a turma só é criada se ainda não existir
    para aquela reserva. Devolve quantas turmas foram criadas.
    """
    criadas = 0
    for r in consultar(
            """SELECT r.* FROM reservas r
               WHERE r.data_fim IS NOT NULL
                 AND r.status IN ('Em análise','Aprovada','Confirmada')
                 AND NOT EXISTS (SELECT 1 FROM turmas t
                                 WHERE t.reserva_id = r.id)"""):
        _criar_turma_da_reserva(
            r["id"], r["usuario_id"], r["sala_id"], r["data"], r["data_fim"],
            r["inicio"], r["fim"], r["turma"], r["finalidade"], r["pessoas"])
        criadas += 1
    return criadas


def _excluir_turma_da_reserva(rid):
    """Remove a turma que nasceu de uma reserva recusada/cancelada."""
    t = consultar("SELECT id FROM turmas WHERE reserva_id = %s", (rid,), um=True)
    if not t:
        return
    executar("DELETE FROM turma_docentes WHERE turma_id = %s", (t["id"],))
    executar("DELETE FROM turmas WHERE id = %s", (t["id"],))


def _mensagem_de_conflito(c):
    """Mensagem clara do horário que já está ocupado nesta sala."""
    periodo = (f"de {c['data'].strftime('%d/%m/%Y')} a "
               f"{c['data_fim'].strftime('%d/%m/%Y')}"
               if c.get("data_fim") else f"em {c['data'].strftime('%d/%m/%Y')}")
    turma = f" (turma {c['turma']})" if c.get("turma") else ""
    return (f"A sala {c['sala_nome']} já está ocupada {periodo}, das "
            f"{fmt_hora(c['inicio'])} às {fmt_hora(c['fim'])}{turma}. "
            "Escolha outro dia, outro horário ou outra sala.")


def _turma_ocupante_no_periodo(sala_id, data_ini, data_fim):
    """Primeira turma que ocupa a SALA em algum dia do período pedido.

    A turma ocupa a sala nos DIAS DA SEMANA que o administrador marcou
    (turma.dias, 0=Segunda … 6=Domingo), dentro do período do curso —
    nos demais dias a sala fica livre para outros cursos. Devolve
    (turma, data_em_que_bate) ou (None, None).

    Turmas que nasceram de uma RESERVA (reserva_id preenchido) ficam de
    fora: a própria reserva já bloqueia o período inteiro, com data e
    horário. Incluí-las faria a reserva conflitar com a turma que ela
    mesma criou (e a aprovação do admin seria recusada).
    """
    linhas = consultar(
        """SELECT nome, dias, data_inicio, data_fim FROM turmas
           WHERE sala_id = %s AND dias IS NOT NULL AND dias != ''
           AND reserva_id IS NULL
           AND (data_inicio IS NULL OR data_inicio <= %s)
           AND (data_fim IS NULL OR data_fim >= %s)""",
        (sala_id, data_fim, data_ini))
    for t in linhas:
        dias = {int(x) for x in str(t["dias"]).split(",") if x.strip().isdigit()}
        ini = max(data_ini, t["data_inicio"] or data_ini)
        fim = min(data_fim, t["data_fim"] or data_fim)
        d = ini
        while d <= fim:
            if d.weekday() in dias:
                return t, d
            d += timedelta(days=1)
    return None, None


@app.post("/api/admin/turmas")
@exige_admin
def criar_turma():
    d = request.get_json(force=True)
    nome = (d.get("nome") or "").strip()
    if not nome:
        return erro("O nome da turma é obrigatório.")
    if len(nome) > 80:
        return erro("O nome da turma deve ter no máximo 80 caracteres.")
    if consultar("SELECT id FROM turmas WHERE nome = %s", (nome,), um=True):
        return erro("Já existe uma turma com esse nome.", 409)
    campos, msg = _campos_do_curso_turma(d)
    if msg:
        return erro(msg)
    tid = executar(
        """INSERT INTO turmas (nome, turno, curso, professor_id, data_inicio,
                               data_fim, alunos, sala_id, dias)
           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
        (nome, (d.get("turno") or "").strip() or None, (d.get("curso") or "").strip() or None,
         campos["professor_id"], campos["data_inicio"], campos["data_fim"],
         campos["alunos"], campos["sala_id"],
         ",".join(str(x) for x in campos["dias"]) if campos["dias"] else None))
    docentes_ids = _docentes_da_turma(d, campos["professor_id"])
    for uid in docentes_ids:
        _vincular_turmas_do_usuario_padrao(tid, uid)
    # Notificação ao professor (e aos demais docentes) sobre a nova turma.
    _avisar_docentes_nova_turma(nome, campos, docentes_ids)
    executar(
        "INSERT INTO historico (tipo, descricao, autor) VALUES ('Alteração',%s,%s)",
        (f"Turma criada: {nome}.", usuario_logado()["nome"]))
    return jsonify({"ok": True, "id": tid}), 201


def _vincular_turmas_do_usuario_padrao(tid, uid):
    """Vínculo no formato turma→docente (usado na criação/edição da turma)."""
    try:
        uid = int(uid)
    except (TypeError, ValueError):
        return
    if not consultar("SELECT id FROM usuarios WHERE id = %s", (uid,), um=True):
        return
    executar(
        "INSERT IGNORE INTO turma_docentes (turma_id, usuario_id) VALUES (%s,%s)",
        (tid, uid))


@app.put("/api/admin/turmas/<int:tid>")
@exige_admin
def editar_turma(tid):
    t = consultar("SELECT * FROM turmas WHERE id = %s", (tid,), um=True)
    if not t:
        return erro("Turma não encontrada.", 404)
    d = request.get_json(force=True)
    nome = (d.get("nome") or "").strip()
    if not nome:
        return erro("O nome da turma é obrigatório.")
    if len(nome) > 80:
        return erro("O nome da turma deve ter no máximo 80 caracteres.")
    if consultar("SELECT id FROM turmas WHERE nome = %s AND id != %s", (nome, tid), um=True):
        return erro("Já existe outra turma com esse nome.", 409)
    campos, msg = _campos_do_curso_turma(d)
    if msg:
        return erro(msg)
    # Docentes vinculados ANTES da edição: quem entra agora recebe a
    # notificação de nova turma; quem já era vinculado não recebe de novo.
    anteriores = {v["usuario_id"] for v in
                  consultar("SELECT usuario_id FROM turma_docentes WHERE turma_id = %s", (tid,))}
    executar(
        """UPDATE turmas SET nome=%s, turno=%s, curso=%s, professor_id=%s,
           data_inicio=%s, data_fim=%s, alunos=%s, sala_id=%s, dias=%s WHERE id=%s""",
        (nome, (d.get("turno") or "").strip() or None, (d.get("curso") or "").strip() or None,
         campos["professor_id"], campos["data_inicio"], campos["data_fim"],
         campos["alunos"], campos["sala_id"],
         ",".join(str(x) for x in campos["dias"]) if campos["dias"] else None, tid))
    # Docentes: a lista enviada SUBSTITUI a atual (o painel manda o
    # professor responsável + os extras; quem foi desmarcado perde o vínculo).
    docentes_ids = _docentes_da_turma(d, campos["professor_id"])
    executar("DELETE FROM turma_docentes WHERE turma_id = %s", (tid,))
    for uid in docentes_ids:
        _vincular_turmas_do_usuario_padrao(tid, uid)
    _avisar_docentes_nova_turma(nome, campos, docentes_ids, anteriores=anteriores)
    executar(
        "INSERT INTO historico (tipo, descricao, autor) VALUES ('Alteração',%s,%s)",
        (f"Turma editada: {nome}.", usuario_logado()["nome"]))
    return jsonify({"ok": True})


@app.delete("/api/admin/turmas/<int:tid>")
@exige_admin
def excluir_turma(tid):
    t = consultar("SELECT * FROM turmas WHERE id = %s", (tid,), um=True)
    if not t:
        return erro("Turma não encontrada.", 404)
    # Apaga os vínculos ANTES da turma: a tabela turma_docentes é criada
    # sem FOREIGN KEY (para funcionar em bancos antigos/phpMyAdmin), então
    # não há CASCADE — apagar na mão evita vínculos órfãos.
    executar("DELETE FROM turma_docentes WHERE turma_id = %s", (tid,))
    executar("DELETE FROM turmas WHERE id = %s", (tid,))
    executar(
        "INSERT INTO historico (tipo, descricao, autor) VALUES ('Alteração',%s,%s)",
        (f"Turma excluída: {t['nome']}. Os docentes continuam com suas contas.",
         usuario_logado()["nome"]))
    return jsonify({"ok": True})


@app.post("/api/salas")
@exige_admin
def criar_sala():
    d = request.get_json(force=True)
    sid = executar(
        """INSERT INTO salas (nome, numero, bloco, piso, tipo, capacidade, descricao, imagem, disponivel)
           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
        (d["nome"], d.get("numero"), d["bloco"], d.get("piso"), d.get("tipo", "Outros"),
         d.get("capacidade"), d.get("descricao"), d.get("imagem"),
         1 if d.get("disponivel", True) else 0))
    for eq in d.get("equipamentos", []):
        executar("INSERT INTO sala_equipamentos (sala_id, nome) VALUES (%s,%s)", (sid, eq))
    return jsonify({"ok": True, "id": sid}), 201


@app.put("/api/salas/<int:sid>")
@exige_admin
def editar_sala(sid):
    d = request.get_json(force=True)
    executar(
        """UPDATE salas SET nome=%s, numero=%s, bloco=%s, piso=%s, tipo=%s,
           capacidade=%s, descricao=%s, imagem=%s, disponivel=%s WHERE id=%s""",
        (d["nome"], d.get("numero"), d["bloco"], d.get("piso"), d.get("tipo", "Outros"),
         d.get("capacidade"), d.get("descricao"), d.get("imagem"),
         1 if d.get("disponivel", True) else 0, sid))
    if "equipamentos" in d:
        executar("DELETE FROM sala_equipamentos WHERE sala_id = %s", (sid,))
        for eq in d["equipamentos"]:
            executar("INSERT INTO sala_equipamentos (sala_id, nome) VALUES (%s,%s)", (sid, eq))
    return jsonify({"ok": True})


@app.delete("/api/salas/<int:sid>")
@exige_admin
def excluir_sala(sid):
    executar("DELETE FROM salas WHERE id = %s", (sid,))
    return jsonify({"ok": True})


@app.get("/api/admin/notificacoes")
@exige_admin
def admin_notificacoes():
    u = usuario_logado()
    rows = consultar(
        "SELECT * FROM notificacoes WHERE usuario_id = %s ORDER BY criada_em DESC", (u["id"],))
    return jsonify(_notificacoes_json(rows))


@app.patch("/api/admin/notificacoes/<int:nid>")
@exige_admin
def admin_notificacao_lida(nid):
    executar("UPDATE notificacoes SET lida = 1 WHERE id = %s AND usuario_id = %s",
             (nid, usuario_logado()["id"]))
    return jsonify({"ok": True})


@app.get("/api/admin/historico")
@exige_admin
def admin_historico():
    rows = consultar("SELECT * FROM historico ORDER BY criado_em DESC")
    return jsonify([{
        "id": h["id"], "tipo": h["tipo"], "descricao": h["descricao"],
        "autor": h["autor"],
        "quando": h["criado_em"].isoformat() if h["criado_em"] else None,
    } for h in rows])


@app.post("/api/admin/historico")
@exige_admin
def admin_registrar_historico():
    d = request.get_json(force=True)
    executar("INSERT INTO historico (tipo, descricao, autor) VALUES (%s,%s,%s)",
             (d.get("tipo", "Alteração"), d.get("descricao"), usuario_logado()["nome"]))
    return jsonify({"ok": True}), 201


@app.get("/api/admin/configuracoes")
@exige_admin
def admin_config():
    c = consultar("SELECT * FROM configuracoes WHERE id = 1", um=True)
    if not c:
        return jsonify(None)
    return jsonify({
        "dias": [int(x) for x in (c["dias"] or "").split(",") if x != ""],
        "abertura": fmt_hora(c["abertura"]),
        "fechamento": fmt_hora(c["fechamento"]),
        "duracaoMaxHoras": c["duracao_max_horas"],
        "antecedenciaMinHoras": c["antecedencia_min_horas"],
        "antecedenciaMaxDias": c["antecedencia_max_dias"],
    })


@app.put("/api/admin/configuracoes")
@exige_admin
def admin_salvar_config():
    d = request.get_json(force=True)
    executar(
        """UPDATE configuracoes SET dias=%s, abertura=%s, fechamento=%s,
           duracao_max_horas=%s, antecedencia_min_horas=%s, antecedencia_max_dias=%s
           WHERE id = 1""",
        (",".join(str(x) for x in d.get("dias", [])), d.get("abertura"), d.get("fechamento"),
         d.get("duracaoMaxHoras"), d.get("antecedenciaMinHoras"), d.get("antecedenciaMaxDias")))
    return jsonify({"ok": True})


# ---------------------------------------------------------------------------
# Páginas do site (serve os arquivos HTML)
# ---------------------------------------------------------------------------

@app.get("/")
def index():
    return app.send_static_file("index.html")


if __name__ == "__main__":
    # Teste de conexão antes de subir o servidor: se algo estiver errado,
    # mostra as instruções de correção na tela, em vez de falhar no meio do uso.
    ok, mensagem = testar_conexao()
    if ok:
        print("Conexão com o MySQL OK (banco: " + CONFIG_BANCO["database"] + ").")
        # Banco criado numa versão antiga? A coluna "usuario" (login por nome
        # de usuário) é criada aqui automaticamente, sem mexer no MySQL.
        try:
            if garantir_coluna_usuario():
                print("Tabela de usuários atualizada automaticamente: coluna 'usuario' criada.")
                print("           Os usuários antigos ficam com o login igual à parte do e-mail antes do @.")
        except Exception as e:
            print("[AVISO] Não foi possível verificar a tabela usuarios:\n" + str(e))
        try:
            if garantir_coluna_status_cadastro():
                print("Tabela de usuários atualizada automaticamente: aprovação de cadastros "
                      "(coluna 'status_cadastro') criada.")
                print("           As contas já existentes continuam podendo entrar normalmente.")
        except Exception as e:
            print("[AVISO] Não foi possível verificar a aprovação de cadastros:\n" + str(e))
        try:
            if garantir_coluna_data_fim():
                print("Tabela de reservas atualizada automaticamente: coluna 'data_fim' "
                      "(reserva de longa duração) criada.")
                print("           Reservas antigas continuam valendo: NULL significa reserva de um dia só.")
        except Exception as e:
            print("[AVISO] Não foi possível verificar a coluna data_fim das reservas:\n" + str(e))
        try:
            if garantir_colunas_notificacoes():
                print("Tabela de notificações atualizada automaticamente: agora ela aceita "
                      "todas as notificações (categoria, lida e aprovar/recusar cadastro).")
                print("           Sem isso, as notificações de aprovação/recusa de reserva")
                print("           não chegavam ao docente e criar turma dava erro no servidor.")
        except Exception as e:
            print("[AVISO] Não foi possível atualizar a tabela notificacoes:\n" + str(e))
        try:
            if garantir_coluna_imagem():
                print("Tabela de salas atualizada automaticamente: coluna 'imagem' agora aceita fotos.")
        except Exception as e:
            print("[AVISO] Não foi possível verificar a tabela salas:\n" + str(e))
        try:
            if garantir_colunas_salas():
                print("Tabela de salas atualizada automaticamente: agora ela tem todas as "
                      "colunas e valores (Bloco A/B/C, todos os tipos de espaço) que o "
                      "CADASTRO DE SALAS do painel precisa (versão 2.7).")
        except Exception as e:
            print("[AVISO] Não foi possível atualizar a tabela salas:\n" + str(e))
        try:
            if garantir_tabelas_turmas():
                print("Tabelas de turmas criadas automaticamente: agora o painel "
                      "cadastra docentes e organiza em turmas (versão 2.4).")
        except Exception as e:
            print("[AVISO] Não foi possível verificar as tabelas de turmas:\n" + str(e))
        try:
            if garantir_colunas_turmas():
                print("Tabela de turmas atualizada automaticamente: agora a turma guarda "
                      "o professor responsável, o período do curso (data inicial/final), "
                      "a quantidade de alunos, a sala, os dias da semana em que ela "
                      "fica ocupada e a reserva de longa duração que criou a turma "
                      "(versões 2.5/2.6/2.18).")
        except Exception as e:
            print("[AVISO] Não foi possível atualizar as colunas da tabela turmas:\n" + str(e))
        try:
            criadas = sincronizar_turmas_das_reservas()
            if criadas:
                print(f"Reservas de longa duração ligadas a turmas automaticamente: "
                      f"{criadas} (elas já aparecem em Minhas turmas do docente e na "
                      f"seção Turmas do painel).")
        except Exception as e:
            print("[AVISO] Não foi possível sincronizar as turmas das reservas longas:\n" + str(e))
        try:
            if garantir_indices():
                print("Índices de desempenho criados no banco (v2.15): as listas do "
                      "painel continuam rápidas conforme as reservas e notificações aumentam.")
        except Exception as e:
            print("[AVISO] Não foi possível verificar os índices do banco:\n" + str(e))
    else:
        print("\n" + "=" * 64)
        print("ATENÇÃO: NÃO FOI POSSÍVEL CONECTAR AO MYSQL")
        print("=" * 64)
        print(mensagem)
        print("=" * 64)
        print("O site vai abrir, mas o cadastro/login não funcionarão até")
        print("corrigir a conexão. Rode: python verificar_banco.py")
        print("=" * 64 + "\n")
    try:
        # DESEMPENHO (v2.15): o modo debug do Werkzeug (debug=True) coloca
        # um depurador na frente de CADA requisição e um vigia de arquivos
        # rodando o tempo todo — era parte do motivo do painel "andar devagar".
        # Agora o padrão é MODO RÁPIDO (debug=False, threaded=True para
        # atender vários computadores ao mesmo tempo).
        # Se você está PROGRAMANDO e quer que o servidor reinicie sozinho ao
        # editar os arquivos, rode com a variável de ambiente ligada:
        #     Windows (PowerShell):  $env:FLASK_DEBUG="1"; python app.py
        #     Windows (CMD):         set FLASK_DEBUG=1 && python app.py
        #     Linux/macOS:           FLASK_DEBUG=1 python app.py
        debug = os.environ.get("FLASK_DEBUG", "") == "1"
        app.run(debug=debug, port=5000)
    except OSError:
        # Erro mais comum ao rodar de novo o app.py no VS Code: a porta
        # 5000 já está ocupada por um servidor que ficou ligado antes.
        print("\n" + "=" * 64)
        print("ERRO: A PORTA 5000 JÁ ESTÁ EM USO")
        print("=" * 64)
        print("Provavelmente o servidor JÁ ESTÁ RODANDO em outra janela do")
        print("VS Code (ou em outra aba do terminal). O site continua no ar em:")
        print("        http://localhost:5000")
        print("Para reiniciar: feche a outra janela (ou aperte CTRL+C nela) e")
        print("rode python app.py de novo.")
        print("=" * 64)
