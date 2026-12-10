# QuiX — BCC401 Programação Web

## Integrantes

- Bárbara Rodrigues Mateus
- Jéssica C. Machado de Souza
- Taylanne Patricia Mendes
- Gabriel Carlos Silva
- Vinícius Nunes dos Anjos

## Sobre o QuiX

Aplicação web de quizzes para que as alunas da ONG Código X pratiquem os conteúdos da Jornada e acompanhem seu desempenho.

## Motivação

Hoje as atividades de perguntas e respostas são feitas em uma plataforma externa que traz algumas dificuldades:

- **Plataforma não intuitiva:** a navegação é confusa para a organização dos quizzes.
- **Pouca personalização:** não dá para adaptar o formato dos quizzes, por exemplo com perguntas sobre blocos de código, nem o visual à identidade do Código X.
- **Custo:** funcionalidades básicas, como a lista de alunas cadastradas em cada turma, só estão disponíveis na versão paga.

O QuiX é uma alternativa própria, gratuita, simples de usar e adaptada às necessidades da ONG.

## Funcionalidades disponíveis

- Quizzes organizados por fase, com partes teórica e prática
- Pontuação e acompanhamento de progresso das alunas
- Cadastro e gerenciamento de turmas e alunas
- Criação e edição de perguntas pelas mentoras
- Visualização do desempenho por aluna e por turma
- Resultados com filtro por turma, acompanhamento de quizzes pendentes, média ponderada e exportação CSV
- Foto de perfil editável para alunas e mentoras

## Tecnologias

- Python 3.12 (versão usada na integração contínua)
- Django
- Templates HTML, CSS e Tailwind CSS carregado por CDN
- SQLite no desenvolvimento local e PostgreSQL quando `DEBUG=False`
- Autenticação Google por OAuth
- Git e GitHub

## Kanban do projeto

[GitHub Projects](https://github.com/users/taylanne/projects/2)

## Como rodar localmente

### 1. Pré-requisitos

# Documentação
A documentação técnica (arquitetura, modelo de dados, rotas, autenticação, configuração e estado atual) está em [`docs/`](docs/README.md). Para contribuir, leia o [CONTRIBUTING.md](CONTRIBUTING.md).

# Como rodar
- Git
- Python 3.12 instalado e disponível no terminal

O fluxo de integração contínua usa Python 3.12. No Windows, os exemplos abaixo usam o launcher `py`.

### 2. Clonar o repositório

```bash
git clone https://github.com/taylanne/quix.git
cd quix
```

### 3. Criar o ambiente virtual

Windows (PowerShell):

```powershell
py -3.12 -m venv venv
```

Linux/macOS:

```bash
python3 -m venv venv
```

### 4. Ativar o ambiente virtual

Windows (PowerShell):

```powershell
.\venv\Scripts\Activate.ps1
```

Linux/macOS:

```bash
source venv/bin/activate
```

#### Se o PowerShell bloquear a ativação

O PowerShell pode bloquear a execução do `Activate.ps1` pela política de execução de scripts. Para permitir scripts locais apenas para sua conta do Windows, execute:

```powershell
Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser
```

Se aparecer uma confirmação, responda `S` (PowerShell em português) ou `Y` (em inglês) e pressione **Enter**. Esse comando não pede senha de administrador; altera a política apenas para o usuário atual. Depois, tente ativar novamente:

```powershell
.\venv\Scripts\Activate.ps1
```

Com a ativação bem-sucedida, `(venv)` aparece no início do prompt. Se o computador for gerenciado pela universidade ou organização e a política estiver bloqueada, não tente contorná-la: use o interpretador do ambiente virtual diretamente, sem ativar:

```powershell
.\venv\Scripts\python.exe -m pip install -r requirements.txt
.\venv\Scripts\python.exe manage.py migrate
.\venv\Scripts\python.exe manage.py runserver
```

### 5. Instalar as dependências

```bash
python -m pip install -r requirements.txt
```

### 6. Aplicar as migrações e criar a conta local

O desenvolvimento local usa SQLite por padrão, sem precisar instalar ou configurar PostgreSQL:

```bash
python manage.py migrate
```

No modo de desenvolvimento, uma base de dados vazia recebe automaticamente a conta local de demonstração:

- E-mail: `jessica@teste.com.br`
- Senha: `teste123@`

A conta de demonstração não é recriada se o banco já tiver outros usuários.

Para criar dados fictícios de demonstração (duas turmas, mentoras, alunas, fases, quizzes e resultados), rode:

```bash
python manage.py seed_demo_data
```

O comando é idempotente e só funciona com `DEBUG=True` e SQLite. Ele cria ou atualiza seis contas sintéticas e associa as alunas às turmas e mentoras responsáveis abaixo. As mentoras não pertencem a uma turma; o vínculo indicado é o das alunas que elas acompanham. Todas as contas usam `QUIX_LOCAL_DEMO_PASSWORD` (por padrão, `teste123@`).

| Nome | Perfil | E-mail | Senha local | Turma das alunas relacionadas |
| --- | --- | --- | --- | --- |
| Maya Santos | Mentora | `mentora.demo@example.com` | `teste123@` | Turma de demonstração |
| Nina Costa | Mentora | `mentora2.demo@example.com` | `teste123@` | Turma Horizonte (demonstração) |
| Lia Martins | Aluna | `aluna.demo@example.com` | `teste123@` | Turma de demonstração · Maya |
| Bia Oliveira | Aluna | `bia.demo@example.com` | `teste123@` | Turma de demonstração · Maya |
| Clara Ribeiro | Aluna | `clara.demo@example.com` | `teste123@` | Turma Horizonte (demonstração) · Nina |
| Duda Ferreira | Aluna | `duda.demo@example.com` | `teste123@` | Turma Horizonte (demonstração) · Nina |

O seed cria duas fases — **Introdução à programação (demonstração)** e **Lógica e decisões (demonstração)** — cada uma com quizzes teórico e prático. Os resultados oficiais de cada quiz são:

| Aluna | Introdução · Teórico | Introdução · Prático | Lógica · Teórico | Lógica · Prático |
| --- | ---: | ---: | ---: | ---: |
| Lia Martins | 2/2 (100%) | 2/2 (100%) | 2/2 (100%) | 2/2 (100%) |
| Bia Oliveira | 1/2 (50%) | 2/2 (100%) | 1/2 (50%) | 1/2 (50%) |
| Clara Ribeiro | 1/2 (50%) | 0/2 (0%) | 1/2 (50%) | 1/2 (50%) |
| Duda Ferreira | 0/2 (0%) | 1/2 (50%) | 0/2 (0%) | 0/2 (0%) |

Também há uma tentativa de treino para Lia no quiz teórico da primeira fase (1/2); ela não altera a nota oficial (2/2).

Esses dados são exemplos fictícios, gerados pelo comando — não são copiados do seu banco. O arquivo `db.sqlite3` é ignorado pelo Git, então não precisa ser enviado: após clonar e rodar as migrações, cada pessoa pode executar `python manage.py seed_demo_data` para recriar a massa local. As contas e a senha acima são apenas para desenvolvimento e demonstração; não as use em produção. Se `QUIX_LOCAL_DEMO_PASSWORD` for definida no ambiente, ela substitui a senha padrão para todas as contas do seed.

### 7. Rodar o servidor

```bash
python manage.py runserver
```

Acesse [http://127.0.0.1:8000/login](http://127.0.0.1:8000/login) e entre com a conta local descrita acima. O banco SQLite fica no arquivo `db.sqlite3` na pasta do projeto.

### 8. Executar os testes

```bash
python manage.py test
```

#### Observação importante sobre produção

`DJANGO_DEBUG` é `True` por padrão. Defini-lo como `False` troca o banco padrão para PostgreSQL e o envio de e-mail para SMTP, mas **não deixa a aplicação pronta para produção**. No estado atual, `SECRET_KEY` ainda é um valor de desenvolvimento fixo em `quix/settings.py` e `ALLOWED_HOSTS` está vazio; essas configurações precisam ser corrigidas antes de publicar o site. Imagens enviadas ficam no diretório local `media/` e não há armazenamento de mídia configurado para produção. Não use a senha demo nem credenciais reais em código ou no Git.

Para usar PostgreSQL localmente, defina `DB_ENGINE=postgresql` e configure `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST` e `DB_PORT` antes de executar as migrações.

### Variáveis de ambiente principais

| Variável | Uso |
| --- | --- |
| `DJANGO_DEBUG` | Liga ou desliga o modo de desenvolvimento; o padrão é `True`. |
| `DB_ENGINE` | `sqlite` ou `postgresql`; por padrão, SQLite com `DEBUG=True` e PostgreSQL com `DEBUG=False`. |
| `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT` | Configuração do PostgreSQL. |
| `GOOGLE_OAUTH_CLIENT_ID` | Client ID OAuth do Google; há um valor padrão de desenvolvimento em `quix/settings.py`. |
| `QUIX_DEVELOPER_EMAILS` | Lista de e-mails autorizados, separados por vírgula. Inclua apenas contas que devem ter acesso. |
| `QUIX_LOCAL_DEMO_EMAIL`, `QUIX_LOCAL_DEMO_PASSWORD` | E-mail e senha da conta local de demonstração; usados apenas com `DEBUG=True` e SQLite. |
| `QUIX_ADMIN_APPROVER_EMAIL` | E-mail da conta superusuária ativa que aprova cadastros de mentora; o padrão é `QUIX_LOCAL_DEMO_EMAIL`. |
| `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `EMAIL_USE_TLS`, `DEFAULT_FROM_EMAIL` | Configuração SMTP para envio de redefinição de senha fora do desenvolvimento. |

Novas pessoas podem solicitar cadastro como aluna ou mentora pela página `/cadastro`. A aluna escolhe uma mentora ativa para receber a solicitação; o cadastro de mentora é encaminhado exclusivamente à conta superusuária definida por `QUIX_ADMIN_APPROVER_EMAIL`. Até a aprovação, a conta fica inativa. A redefinição de senha usa e-mail: no desenvolvimento, o link aparece no console do servidor; em produção, configure as variáveis SMTP da tabela.

### 9. Ativar a verificação de commits

Rode uma vez, depois de clonar:

```bash
git config core.hooksPath .githooks
```

A partir daí, o Git recusa commits fora do padrão [Conventional Commits](https://www.conventionalcommits.org/pt-br/v1.0.0/). Os títulos de Pull Request também são verificados no GitHub.

## Padrão de commits

As mensagens de commit e os títulos de PR seguem o formato:

```
tipo(escopo opcional): descrição
```

A descrição começa com letra minúscula, não termina com ponto final e o título tem no máximo 100 caracteres.

| Tipo | Quando usar | Exemplo |
| --- | --- | --- |
| `feat` | Funcionalidade nova | `feat(quiz): adiciona barra de progresso` |
| `fix` | Correção de bug | `fix(auth): bloqueia e-mail fora da ONG` |
| `docs` | Documentação | `docs: atualiza o README` |
| `style` | Formatação do código, sem mudar comportamento | `style: ajusta indentação` |
| `refactor` | Reorganização do código | `refactor(fases): separa funções` |
| `perf` | Desempenho | `perf: reduz consultas no banco` |
| `test` | Testes | `test(quiz): testa nota oficial` |
| `build` | Dependências | `build: adiciona django-allauth` |
| `ci` | GitHub Actions e hooks | `ci: valida commits nos PRs` |
| `chore` | Manutenção geral | `chore: atualiza .gitignore` |
| `revert` | Desfaz um commit | `revert: desfaz login com Google` |

Escopos sugeridos: `auth`, `turmas`, `alunas`, `fases`, `quiz`, `resultados`, `admin`, `core`, `templates`.

Nomes de branch seguem o mesmo tipo: `feat/login-google`, `fix/nota-quiz`.

## Fases da Trilha

A Jornada é organizada em **fases**, cada uma com conteúdo conceitual e prático. No QuiX, cada fase tem **dois quizzes**:

- **Quiz teórico:** perguntas sobre os conceitos da fase.
- **Quiz prático:** perguntas sobre a atividade feita no App Inventor ou no Blockly, com imagem dos blocos ou da tela no enunciado. Exemplos: "o que acontece quando este bloco é executado?" e "qual bloco completa o programa?".

Exemplos de fases:

| Fase | Nome | Quiz teórico | Quiz prático |
| --- | --- | --- | --- |
| 3 | Interface de usuário | O que é interface de usuário | Colocar imagem e legenda em uma tela no App Inventor |
| 4 | Por trás das telas | O que é um algoritmo | Exercícios no Blockly |
| 5 | Reino das condições | Condições com `se` / `senão` | Montar os blocos que trocam de tela no App Inventor |

## Organização atual do conteúdo

```mermaid
flowchart LR
    F[Fase] --> QT[Quiz teórico]
    F --> QP[Quiz prático]
    QT --> P1[Perguntas]
    QP --> P2[Perguntas]
    T[Turma] --> A[Alunas]
    A --> TE[Tentativas]
    QT --> TE
    QP --> TE
```

- **Fase:** etapa da Trilha com número, nome e descrição. Ao criar uma fase, o sistema também cria um quiz teórico e um prático.
- **Quiz:** conjunto de perguntas de múltipla escolha. Cada pergunta pode ter uma imagem.
- **Turma:** grupo ao qual uma aluna pode ser associada. A aluna também pode ficar sem turma até que a mentora a associe.
- **Tentativa:** resposta de uma aluna a um quiz. A primeira tentativa é oficial; as seguintes são treinos.

Atualmente, todo quiz que tenha pelo menos uma pergunta fica visível para as contas de aluna ativas e autorizadas. A disponibilidade ainda não é limitada por turma ou por data.

### Funcionalidade planejada: liberação por turma

A visão do produto prevê que uma mentora possa liberar cada quiz para uma ou mais turmas em uma data específica. Essa regra ainda não está implementada: o modelo atual não armazena liberações nem agenda a publicação dos quizzes.

## Autenticação e acesso

O login principal é feito com **Entrar com Google**. O backend valida o token recebido, confere o Client ID e exige que o e-mail esteja verificado. Para entrar, também é necessário que:

1. exista uma conta ativa com aquele e-mail; e
2. o e-mail esteja em `QUIX_DEVELOPER_EMAILS` **ou** a conta já tenha sido aprovada.

O código não verifica se o e-mail pertence a um domínio específico da ONG. A allowlist e o fluxo de aprovação são os controles de acesso atuais. O formulário de cadastro também solicita uma senha QuiX, mas o login por e-mail e senha só fica disponível com `DEBUG=True` e SQLite; nos outros ambientes, o login é pelo Google. A redefinição de senha altera a senha QuiX, não a senha da conta Google.

## Perfis de usuária

| Perfil | Quem é | O que faz no sistema |
| --- | --- | --- |
| Aluna | Participante da Jornada | Responde quizzes preenchidos e acompanha pontuação e histórico; pode estar sem turma |
| Mentora | Professora ou voluntária da ONG | Gerencia alunas, turmas, fases e perguntas, e acompanha os resultados |

## Fluxo disponível

```mermaid
flowchart LR
    M[Mentora] --> T[Gerencia turmas e alunas]
    M --> F[Cria uma fase e seus quizzes]
    F --> P[Adiciona perguntas]
    A[Aluna] --> Q[Vê quizzes com perguntas]
    P --> Q
    Q --> R[Responde e recebe a correção]
    R --> O[Primeira tentativa oficial]
    O --> X[Mentora consulta e exporta resultados]
    R -.->|tenta novamente para treinar| R
```

Novas alunas e mentoras enviam uma solicitação de cadastro. A aluna escolhe uma mentora ativa; solicitações de mentora ficam reservadas à conta superusuária configurada. Depois da aprovação, a aluna pode ser associada a uma turma.

## Histórias do produto e estado atual

| ID | História | Estado |
| --- | --- | --- |
| HU01 | Entrar com Google em uma conta cadastrada e autorizada | Implementado |
| HU02 | Criar turmas e associar alunas a elas | Implementado |
| HU03 | Solicitar cadastro como aluna ou mentora e obter aprovação | Implementado; usa solicitações públicas, não criação direta pela mentora |
| HU04 | Cadastrar fases com número, nome e descrição | Implementado |
| HU05 | Criar quizzes teórico e prático para cada fase | Implementado; ambos são criados com a fase |
| HU06 | Criar perguntas de múltipla escolha com imagem opcional | Implementado |
| HU07 | Liberar cada quiz para uma turma em uma data | Planejado |
| HU08 | Ver somente quizzes liberados para a própria turma | Planejado; atualmente, todos os quizzes com perguntas ficam visíveis para contas autorizadas |
| HU09 | Responder um quiz e ver a correção | Implementado |
| HU10 | Refazer um quiz para treinar | Implementado |
| HU11 | Acompanhar pontuação e histórico | Implementado |
| HU12 | Consultar resultados oficiais por turma, fase, quiz e aluna | Implementado; inclui pendências, média ponderada e CSV |

### Regras implementadas

- Cada fase tem exatamente um quiz teórico e um prático, criados automaticamente.
- Uma aluna pode permanecer sem turma até que a mentora a associe.
- Quizzes com perguntas ficam visíveis para contas de aluna ativas e autorizadas; não há agendamento nem restrição por turma.
- A primeira tentativa de cada aluna em um quiz é oficial. Tentativas posteriores são apenas treino.
- A correção das respostas é automática.
- A área administrativa exige uma conta autorizada com perfil de mentora.
- Para solicitar cadastro como aluna, é preciso escolher uma mentora ativa. A mentora responsável pode aprovar a solicitação.
- Solicitações de cadastro como mentora só podem ser aprovadas pela conta superusuária definida em `QUIX_ADMIN_APPROVER_EMAIL`.

## Páginas

| Área | Página | O que mostra |
| --- | --- | --- |
| Pública | Login | Entrar com Google; login local por e-mail e senha somente em desenvolvimento |
| Pública | Cadastro | Solicitar uma conta de aluna ou mentora |
| Pública | Redefinição de senha | Solicitar e concluir a redefinição por e-mail |
| Aluna | Início | Pontuação, aproveitamento, progresso e quizzes com perguntas |
| Aluna | Fase | Quizzes disponíveis da fase e tentativas |
| Aluna | Responder quiz | Perguntas de múltipla escolha e envio das respostas |
| Aluna | Resultado | Acertos, erros, nota e opção de tentar novamente |
| Aluna | Histórico | Quizzes já respondidos, nota oficial e número de tentativas |
| Aluna / Mentora | Perfil | Nome, e-mail, tipo de conta e foto de perfil |
| Mentora | Alunas | Solicitações de cadastro, busca, edição, associação à turma e remoção de acesso |
| Mentora | Turmas | Lista, criação, edição e remoção de turmas |
| Mentora | Fases | Lista, criação, edição e remoção de fases |
| Mentora | Detalhe da fase | Dados da fase e seus dois quizzes |
| Mentora | Editor de quiz | Criar, editar e remover perguntas, alternativas e imagens |
| Mentora | Resultados | Filtros por turma, fase, quiz e aluna; pendências, aproveitamento ponderado e exportação CSV |

## Rotas

As rotas administrativas exigem uma conta autorizada com perfil de mentora. As rotas abaixo são as que estão registradas atualmente.

### Páginas

| Rota | Página | Acesso |
| --- | --- | --- |
| `/` | Página inicial ou redirecionamento após login | Público / conta autenticada |
| `/login` | Login com Google e, localmente, e-mail e senha | Público |
| `/cadastro` | Solicitação de cadastro | Público |
| `/senha/esquecida` | Solicitar redefinição de senha | Público |
| `/senha/enviada` | Confirmação de envio do e-mail | Público |
| `/senha/redefinir/<uidb64>/<token>` | Formulário de nova senha | Público |
| `/senha/alterada` | Confirmação da redefinição | Público |
| `/aluna` | Área da aluna | Aluna autorizada |
| `/historico` | Histórico da aluna | Aluna autorizada |
| `/perfil` | Perfil e foto | Aluna / Mentora autorizada |
| `/fases/<id>` | Fase | Aluna |
| `/quiz/<id>` | Responder quiz | Aluna |
| `/quiz/<id>/resultado` | Resultado | Aluna |
| `/admin` e `/admin/alunas` | Solicitações e gestão de alunas | Mentora |
| `/admin/cadastros/<id>/aprovar` | Aprovar solicitação (POST) | Mentora responsável / admin configurada |
| `/admin/alunas/<id>/editar` | Editar aluna e turma | Mentora |
| `/admin/alunas/<id>/remover` | Desativar acesso (POST) | Mentora |
| `/admin/turmas` | Listar turmas | Mentora |
| `/admin/turmas/nova` | Criar turma | Mentora |
| `/admin/turmas/<id>/editar` | Editar turma | Mentora |
| `/admin/turmas/<id>/remover` | Remover turma (POST) | Mentora |
| `/admin/fases` | Listar fases | Mentora |
| `/admin/fases/nova` | Criar fase | Mentora |
| `/admin/fases/<id>` | Detalhe da fase | Mentora |
| `/admin/fases/<id>/editar` | Editar fase | Mentora |
| `/admin/fases/<id>/remover` | Remover fase (POST) | Mentora |
| `/admin/quizzes/<id>/editar` | Editar perguntas do quiz | Mentora |
| `/admin/perguntas/<id>/editar` | Editar pergunta | Mentora |
| `/admin/perguntas/<id>/remover` | Remover pergunta (POST) | Mentora |
| `/admin/resultados` | Consultar e exportar resultados | Mentora |
| `/django-admin/` | Administração do Django | Mentora autorizada |

### API

| Método | Rota | Descrição |
| --- | --- | --- |
| POST | `/api/auth/google` | Entrar com Google; valida token, conta ativa e autorização |
| POST | `/api/auth/logout` | Encerrar sessão |
| GET | `/api/me` | Dados da conta autenticada |
| GET | `/api/resultados?turma=&fase=&quiz=&aluna=` | Resultados oficiais filtrados; exige perfil de mentora |
| GET | `/api/quizzes/<id>/tentativas` | Listar tentativas da aluna autenticada |
| POST | `/api/quizzes/<id>/tentativas` | Enviar respostas; a primeira tentativa fica oficial |

O gerenciamento de turmas, alunas, fases, perguntas e imagens é feito pelas páginas administrativas; não há endpoints REST de CRUD para esses recursos no momento.

## Testes

Execute a suíte Django com:

```bash
python manage.py test
```

O GitHub Actions verifica o padrão Conventional Commits do título do pull request e das mensagens de commit. O workflow atual não executa a suíte de testes.

## Próximas versões

Ficam para depois do MVP:

- Liberação de quizzes por turma e data
- Perguntas interativas com blocos, em que a aluna monta ou ordena os blocos na tela
- Ranking da turma e conquistas (medalhas, sequências de acertos)
- Outros tipos de pergunta, como verdadeiro ou falso e associação
- Importação de alunas por planilha
- Exportação dos resultados em PDF (CSV já está disponível)
