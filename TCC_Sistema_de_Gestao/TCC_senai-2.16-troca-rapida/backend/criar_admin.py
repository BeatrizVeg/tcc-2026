"""Cria (ou atualiza) a conta do administrador no banco de dados.

Uso:
  python criar_admin.py <email> <senha> [nome] [usuario]

Exemplo:
  python criar_admin.py admin@senai.br Senai@2024 "Administrador Geral" admin

  - Se [nome] for omitido, vira "Administrador".
  - Se [usuario] for omitido, vira a parte do e-mail antes do @
    (ex.: admin@senai.br  →  usuário "admin"). Com esse nome de
    usuário também é possível entrar no login, além do e-mail.

A senha é gravada criptografada (hash), nunca em texto puro, e precisa
ser FORTE: no mínimo 8 caracteres com maiúscula, minúscula, número e
caractere especial (mesma regra do cadastro do site).
"""
import sys

from werkzeug.security import generate_password_hash

from db import consultar, executar
from senhas import erro_usuario, mensagem_senha, regras_faltando


def main():
    if len(sys.argv) < 3:
        print("Uso: python criar_admin.py <email> <senha> [nome] [usuario]")
        print("Exemplo: python criar_admin.py admin@senai.br Senai@2024 Administrador admin")
        sys.exit(1)

    email, senha = sys.argv[1], sys.argv[2]
    nome = sys.argv[3] if len(sys.argv) > 3 else "Administrador"
    usuario = (sys.argv[4] if len(sys.argv) > 4 else email.split("@")[0]).strip()

    # A senha do admin segue a mesma política forte do site.
    faltando = regras_faltando(senha)
    if faltando:
        print("ERRO: " + mensagem_senha(faltando))
        print("Exemplo de senha forte: Senai@2024")
        sys.exit(1)

    msg = erro_usuario(usuario)
    if msg:
        print("ERRO: " + msg)
        sys.exit(1)

    existente = consultar("SELECT id FROM usuarios WHERE email = %s", (email,), um=True)
    if existente:
        executar(
            """UPDATE usuarios SET perfil = 'admin', senha_hash = %s, ativo = 1,
               usuario = %s WHERE id = %s""",
            (generate_password_hash(senha), usuario, existente["id"]))
        print(f"Conta {email} atualizada como administradora (usuário: {usuario}).")
    else:
        dono = consultar("SELECT id FROM usuarios WHERE usuario = %s", (usuario,), um=True)
        if dono:
            print(f"ERRO: o nome de usuário '{usuario}' já está em uso. Escolha outro.")
            sys.exit(1)
        executar(
            """INSERT INTO usuarios (nome, usuario, email, perfil, cargo, senha_hash)
               VALUES (%s, %s, %s, 'admin', 'Administrador', %s)""",
            (nome, usuario, email, generate_password_hash(senha)))
        print(f"Administrador {email} criado com sucesso (usuário: {usuario}).")


if __name__ == "__main__":
    main()
