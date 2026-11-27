# Sistema de Reservas SENAI

Sistema web para reserva de salas e espaços do SENAI. Professores (docentes e coordenadores) solicitam o uso de salas, acompanham o status das solicitações e gerenciam suas turmas. A administração aprova ou recusa as solicitações, cadastra salas e usuários e acompanha a ocupação de tudo num painel com calendário e Gantt.

Este projeto foi desenvolvido como Trabalho de Conclusão de Curso (TCC).

---

## Funcionalidades

### Área do professor (docente / coordenador)
- Cadastro de conta (fica pendente até a aprovação do administrador) e login
- Recuperação de senha
- Tela inicial com as salas e os próximos compromissos
- Lista de salas e espaços com detalhes, fotos e equipamentos
- Nova reserva, com horários disponíveis conforme a ocupação da sala
- Reservas de **longa duração** (cursos com data de início e fim), que criam automaticamente uma turma
- "Minhas reservas" e "Minhas turmas"
- Notificações (aprovações, recusas e alterações)
- Perfil, com foto e troca de senha

### Painel do administrador
- Dashboard com resumo de salas, solicitações e usuários
- Cadastro, edição e exclusão de salas (bloco, piso, tipo, capacidade, equipamentos, foto)
- Solicitações: aprovar ou recusar, com motivo
- Reservas e cancelamentos
- Calendário (mês, semana e dia), com filtro por sala
- **Gantt · Uso das salas**: linha do tempo de ocupação, com uma cor por sala, zoom (Ajustar, Ano, Trimestre, Mês, Semana), tela cheia e detalhes ao passar o mouse
- Usuários: aprovação de cadastros, criação de docentes, ativação e desativação de contas
- Turmas
- Notificações e histórico de ações
- Configurações de reserva: dias e horários de funcionamento, duração máxima, antecedência mínima e máxima

---

## Tecnologias

| Camada | Tecnologia |
|---|---|
| Back-end | Python, Flask 3.0.3, Flask-Cors, Werkzeug |
| Banco de dados | MySQL (ex.: XAMPP / phpMyAdmin) com `mysql-connector-python` |
| Front-end | HTML, JavaScript puro (sem framework), Tailwind CSS compilado |
| Ícones | Lucide |

---

## Estrutura do projeto

```
TCC_senai-2.16-troca-rapida/
├── index.html                  # Login dos professores
├── pages/                      # Telas (home, salas, nova_reserva, admin, admin_login...)
├── assets/
│   ├── css/                    # style.css, admin.css e os CSS compilados do Tailwind
│   ├── js/
│   │   ├── admin.js            # Painel do administrador (inclui o Gantt)
│   │   ├── admin_api.js        # Chamadas da API usadas pelo painel do admin
│   │   ├── admin_login.js
│   │   ├── core/               # Configuração, estado, render, navegação
│   │   ├── telas/              # Uma tela do professor por arquivo
│   │   ├── componentes/        # Calendário, cards, filtros, layout...
│   │   ├── autenticacao/       # Login, cadastro, senha
│   │   └── eventos/            # Cliques, formulários, inputs, upload de foto
│   ├── imagens/
│   └── vendor/                 # lucide.js, tailwind.js
└── backend/
    ├── app.py                  # Servidor Flask: rotas da API e arquivos estáticos
    ├── db.py                   # Conexão com o MySQL (configuração do banco)
    ├── schema.sql              # Estrutura das tabelas
    ├── senhas.py               # Regras de senha forte
    ├── verificar_banco.py      # Cria o banco e confere/corrige as tabelas
    ├── criar_admin.py          # Cria uma conta de administrador pelo terminal
    ├── requirements.txt
    └── LEIA-ME.txt             # Histórico detalhado de versões e solução de problemas
```

O tailwind.config.js gera o CSS do painel do professor. O painel do admin usa `admin.compilado.css` já pronto, por isso não precisa de recompilação.

---

## Como rodar

### Pré-requisitos
- Python 3.10 ou superior
- MySQL em execução (por exemplo, pelo XAMPP: botão **Start** no MySQL)

### Passo a passo

1. **Configure a conexão com o banco.** Edite `backend/db.py` e ajuste o usuário e a senha, ou defina as variáveis de ambiente:

   | Variável | Padrão | Descrição |
   |---|---|---|
   | `DB_HOST` | `127.0.0.1` | Endereço do MySQL |
   | `DB_USER` | `root` | Usuário do MySQL |
   | `DB_PASS` | (definido em `db.py`) | Senha do usuário |
   | `DB_NAME` | `senai_reservas` | Nome do banco |

2. **Instale as dependências:**

   ```bash
   cd backend
   pip install -r requirements.txt
   ```

3. **Crie o banco e as tabelas:**

   ```bash
   python verificar_banco.py
   ```

4. **Inicie o servidor:**

   ```bash
   python app.py
   ```

5. **Acesse no navegador:** http://localhost:5000

   Para o modo de depuração, defina `FLASK_DEBUG=1` antes de rodar `python app.py`.

### Criando o primeiro administrador

Faça uma única vez, enquanto o sistema ainda não tem nenhum administrador. Use um dos dois caminhos:

- **Pela tela:** abra http://localhost:5000/pages/admin_login.html e clique em **Criar conta**.
- **Pelo terminal:**

  ```bash
  python criar_admin.py admin@senai.br "Senha@Forte1" "Administrador Geral" admin
  ```

  Os campos nome e usuário são opcionais.

A senha precisa ser forte: no mínimo 8 caracteres, com letra maiúscula, minúscula, número e caractere especial.

Depois que existe um administrador, o painel só abre com login. Para criar outro, use o `criar_admin.py`.

---

## Principais rotas da API

| Método | Rota | Uso |
|---|---|---|
| POST | `/api/login`, `/api/logout` | Login e saída do professor |
| POST | `/api/cadastro` | Cadastro de professor (fica pendente) |
| GET | `/api/salas`, `/api/salas/<id>/ocupacao` | Salas e ocupação |
| GET / POST | `/api/reservas` | Listar e criar reservas |
| PATCH | `/api/reservas/<id>/cancelar` | Cancelar reserva |
| GET | `/api/minhas-turmas` | Turmas do professor |
| POST | `/api/admin/login` | Login do administrador |
| GET | `/api/admin/bootstrap` | Carga inicial do painel do admin (uma chamada) |
| PATCH | `/api/admin/reservas/<id>/status` | Aprovar ou recusar solicitação |
| PATCH | `/api/admin/usuarios/<id>/aprovar` / `recusar` | Aprovar ou recusar cadastro |
| POST / PUT / DELETE | `/api/admin/turmas` | Gerenciar turmas |

---

## Banco de dados

Tabelas principais (definidas em `backend/schema.sql`):

- `usuarios`: docentes, coordenadores e administradores
- `salas`, `sala_equipamentos`: espaços e seus equipamentos
- `reservas`: solicitações e reservas, com `data` e `data_fim` para cursos de longa duração
- `turmas`, `turma_docentes`: turmas e os docentes ligados a elas
- `notificacoes`, `historico`, `configuracoes`

Colunas novas são criadas automaticamente ao iniciar o servidor (`python app.py`), e `verificar_banco.py` confere a estrutura completa.

---

## Solução de problemas

- **"Access denied for user 'root'@'localhost'"**: usuário ou senha do MySQL não batem. Corrija em `backend/db.py` ou nas variáveis `DB_USER` / `DB_PASS`.
- **"Não foi possível conectar ao servidor MySQL"**: o MySQL não está em execução. Inicie-o no XAMPP.
- **"ModuleNotFoundError: No module named 'flask'"** (ou `mysql`): rode `pip install -r requirements.txt` dentro da pasta `backend`.
- **"A porta 5000 já está em uso"**: o servidor já está ligado em outra janela. Feche-a ou encerre o processo que usa a porta.
- **Tela antiga depois de atualizar**: pressione Ctrl+F5. Os arquivos carregam com número de versão (`?v=2.20`) para forçar o navegador a baixar a versão nova.

O `backend/LEIA-ME.txt` traz o histórico detalhado de cada versão e mais casos de solução.

---

## Observações de segurança

- A senha padrão do MySQL está escrita em `backend/db.py`. Em qualquer ambiente que não seja uma máquina de desenvolvimento, prefira as variáveis de ambiente `DB_PASS` etc., e não versione a senha real.
- As senhas de usuários são guardadas como hash, nunca em texto puro.
- Contas de administrador são criadas pelo terminal ou no primeiro acesso ao painel. O cadastro público só cria docentes e coordenadores.

---

## Licença

Projeto acadêmico, desenvolvido como TCC. Defina a licença antes de publicar.
