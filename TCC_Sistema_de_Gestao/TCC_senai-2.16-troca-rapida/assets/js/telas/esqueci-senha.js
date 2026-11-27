    /* ================================================================
       ESQUECI A SENHA (recuperação de acesso)
       Tela pública: a pessoa informa o e-mail (ou nome de usuário) e o
       CPF cadastrados na conta; se conferirem, define uma senha nova.
       As regras de senha forte são as mesmas do cadastro.
       Igual ao login/cadastro: função global usada pelo render.js.
       ================================================================ */

    const esqueci = () =>
        authShell(
          `
            <div>
              ${logo}

              <p class="mt-2 text-sm">
                Reserva de Espaços
              </p>
            </div>

            <div>

              <h1 class="text-4xl font-bold leading-tight">
                Recuperar o acesso à sua conta
              </h1>

              <p class="mt-3 max-w-md text-white/85">
                Confirme os dados da sua conta e crie uma nova senha para voltar a usar o sistema.
              </p>

            </div>

            <div class="flex gap-8">

              ${perk(
            "shield-check",
            "Confirmação pelos dados da conta"
          )}

              ${perk(
            "lock",
            "Nova senha com segurança"
          )}

            </div>
          `,
          `
            <h2 class="text-2xl font-bold text-[#C8102E]">
              Esqueci minha senha
            </h2>

            <p class="mb-5 text-sm text-[#6B7280]">
              Informe o e-mail (ou nome de usuário) e o CPF cadastrados. Se os dois conferirem, você define a nova senha na hora.
            </p>

            <form data-form="esqueci" class="space-y-4">

              ${input(
            "E-mail ou nome de usuário",
            "ident",
            {
              icon: "user",
              ph: "ex.: maria.silva ou exemplo@senai.br",
              req: false
            }
          )}

              <div>

                ${input(
            "CPF da conta",
            "cpf",
            {
              ph: "000.000.000-00",
              req: false,
              extra: 'data-mask="cpf" maxlength="14" inputmode="numeric" autocomplete="off"'
            }
          )}

                <p class="mt-1 text-xs text-[#6B7280]">
                  Digite os 11 números — os pontos e o hífen entram sozinhos.
                </p>

              </div>

              ${input(
            "Nova senha",
            "n",
            {
              type: "password",
              icon: "lock",
              ph: "Crie uma senha forte",
              r: true
            }
          )}

              ${S.f.n
            ? regrasHtml(S.f.n)
            : ""
          }

              ${input(
            "Confirmar nova senha",
            "c",
            {
              type: "password",
              icon: "lock",
              ph: "Repita a senha"
            }
          )}

              ${msgHtml()}

              ${btn("Redefinir senha", {
              type: "submit",
              i: "key-round",
              c: "w-full"
            })}

              ${btn("Voltar para o login", {
              a: "go",
              v: "login",
              i: "arrow-left",
              k: "outline",
              c: "w-full"
            })}

            </form>
          `
        );
