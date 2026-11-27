"""Política de senhas fortes e de nomes de usuário do sistema.

Usada pelo cadastro (app.py), pela troca de senha e pelo criar_admin.py
para garantir que só entrem no banco senhas fortes e usuários válidos.

Regras de uma senha forte:
  - pelo menos 8 caracteres;
  - pelo menos uma letra maiúscula (A-Z);
  - pelo menos uma letra minúscula (a-z);
  - pelo menos um número (0-9);
  - pelo menos um caractere especial (! @ # $ % & * . etc.).

As mesmas regras são mostradas na tela de cadastro (assets/js/core/helpers.js),
mas a validação AQUI é a que vale — o front-end é só uma ajuda a mais.
"""
import re

TAM_MINIMO = 8

# (descrição da regra, teste que devolve True quando a regra é atendida)
REGRAS_SENHA = [
    ("Pelo menos 8 caracteres",
     lambda s: len(s or "") >= TAM_MINIMO),
    ("Uma letra maiúscula (A-Z)",
     lambda s: re.search(r"[A-Z]", s or "") is not None),
    ("Uma letra minúscula (a-z)",
     lambda s: re.search(r"[a-z]", s or "") is not None),
    ("Um número (0-9)",
     lambda s: re.search(r"[0-9]", s or "") is not None),
    ("Um caractere especial (! @ # $ % ...)",
     lambda s: re.search(r"[^A-Za-z0-9]", s or "") is not None),
]


def regras_senha(senha):
    """Devolve [(descrição, atendida?), ...] — bom para exibir na tela."""
    return [(texto, teste(senha)) for texto, teste in REGRAS_SENHA]


def regras_faltando(senha):
    """Devolve a lista das regras NÃO atendidas. Lista vazia = senha forte."""
    return [texto for texto, teste in regras_senha(senha) if not teste]


def mensagem_senha(faltando):
    """Monta a mensagem de erro com o que falta na senha."""
    return "A senha não atende aos requisitos de segurança: " + "; ".join(faltando) + "."


def senha_forte(senha):
    """True quando a senha cumpre TODAS as regras."""
    return not regras_faltando(senha)


# ---------------------------------------------------------------------------
# Nome de usuário (login alternativo ao e-mail)
# ---------------------------------------------------------------------------
USUARIO_MIN = 3
USUARIO_MAX = 30

# Letras, números, ponto, hífen e underline; sem espaços nem acentos.
USUARIO_PADRAO = re.compile(
    r"^[A-Za-z0-9._-]{%d,%d}$" % (USUARIO_MIN, USUARIO_MAX)
)


def erro_usuario(usuario):
    """Devolve a mensagem de erro se o usuário for inválido; None se estiver OK."""
    u = (usuario or "").strip()
    if not u:
        return "O nome de usuário é obrigatório."
    if not USUARIO_PADRAO.match(u):
        return (
            "Nome de usuário inválido. Use de %d a %d caracteres, apenas letras, "
            "números, ponto (.), hífen (-) e underline (_), sem espaços."
            % (USUARIO_MIN, USUARIO_MAX)
        )
    return None
