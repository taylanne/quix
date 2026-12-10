# Arquitetura

## Stack

| Camada | Tecnologia |
| --- | --- |
| Back-end | Python 3.12 + Django (projeto gerado com Django 6.1) |
| Front-end | Templates do Django, HTML5, Tailwind CSS (via CDN) e fontes Inter/Cardo (Google Fonts) |
| Banco de dados | SQLite em desenvolvimento, PostgreSQL em produção (`psycopg` 3) |
| Imagens | `Pillow` + `ImageField` (fotos de perfil e imagens das perguntas) |
| Login Google | Google Identity Services no navegador + `google-auth` no back-end |
| CI | GitHub Actions (validação de Conventional Commits) |

Dependências declaradas em `requirements.txt`: `django`, `pillow`, `psycopg[binary]`, `google-auth[requests]`.

## Estrutura de pastas

```
quix/
├── manage.py                 # utilitário de linha de comando do Django
├── requirements.txt
├── quix/                     # configuração do projeto Django
│   ├── settings.py           # configurações (lê variáveis de ambiente)
│   ├── urls.py               # todas as rotas do sistema
│   ├── wsgi.py / asgi.py     # pontos de entrada para servidores
├── core/                     # app único com toda a regra de negócio
│   ├── models.py             # Turma, PerfilUsuario, Fase, Quiz, Pergunta, Alternativa, Tentativa, Resposta
│   ├── views.py              # views das páginas e endpoints JSON
│   ├── forms.py              # formulários (login local, cadastro, aluna, turma, fase, pergunta, foto)
│   ├── access.py             # regras de quem é desenvolvedora, mentora ou conta aprovada
│   ├── decorators.py         # @developer_required, @mentor_required, @aluna_required
│   ├── middleware.py         # DeveloperAccessMiddleware (derruba sessões sem acesso)
│   ├── authentication.py     # validação do token do Google
│   ├── quiz_aluna.py         # quizzes visíveis para a aluna e correção de tentativas
│   ├── resultados.py         # pontuação, histórico da aluna e resultados da mentora
│   ├── signals.py            # cria o perfil de cada usuário e a conta local de demonstração
│   ├── admin.py / admin_site.py  # Django Admin restrito a mentoras (/django-admin/)
│   ├── management/commands/seed_demo_data.py  # gera dados fictícios
│   ├── migrations/           # migrações geradas pelo Django
│   └── tests.py              # testes automatizados
├── templates/
│   ├── base.html             # layout, navbar e tema Tailwind (cores brand/accent)
│   ├── home/                 # página inicial pública
│   ├── auth/                 # login, cadastro e redefinição de senha
│   └── core/
│       ├── aluna.html, historico.html, perfil.html
│       ├── aluna/            # fase, responder quiz, resultado
│       └── admin/            # alunas, turmas, fases, editor de quiz, resultados
├── media/                    # uploads (fotos de perfil, imagens das perguntas)
├── scripts/check_commit_msg.py   # validador de mensagens de commit
├── .githooks/commit-msg      # hook local que chama o validador
└── .github/workflows/ci.yml  # validação de commits e título dos PRs
```

## Organização do código no app `core`

O código segue uma separação simples em camadas:

```mermaid
flowchart TD
    U[Navegador] --> URL[quix/urls.py]
    URL --> MW[DeveloperAccessMiddleware]
    MW --> DEC[Decorators de acesso]
    DEC --> V[views.py]
    V --> F[forms.py<br/>validação de entrada]
    V --> S[quiz_aluna.py / resultados.py<br/>regras de negócio]
    S --> M[models.py]
    F --> M
    V --> T[templates/*.html]
    V --> J[JsonResponse<br/>endpoints /api/...]
```

- **Views** ficam finas: leem a requisição, chamam um form ou uma função de serviço e renderizam um template (ou devolvem JSON).
- **Regras de negócio** que são reaproveitadas ficam fora das views:
  - `quiz_aluna.py`: `quizzes_visiveis`, `fases_da_aluna`, `registrar_tentativa` (correção automática em transação), `nota_percentual`.
  - `resultados.py`: `resumo_desempenho_aluna`, `historico_aluna`, `consultar_resultados_mentora`.
- **Regras de acesso** ficam centralizadas em `access.py` e são aplicadas por decorators e pelo middleware.
- **Regras de integridade** ficam nos models (por exemplo, a fase cria seus dois quizzes e a tentativa define sozinha se é oficial).

## Fluxo da aluna respondendo um quiz

```mermaid
sequenceDiagram
    actor A as Aluna
    participant V as views.quiz_responder
    participant API as views.api_tentativas
    participant S as quiz_aluna.registrar_tentativa
    participant DB as Banco
    A->>V: GET /quiz/<id>
    V-->>A: perguntas e alternativas
    A->>API: POST /api/quizzes/<id>/tentativas
    API->>S: respostas {pergunta_id: alternativa_id}
    S->>S: valida se todas as perguntas foram respondidas
    S->>DB: cria Tentativa (oficial se for a 1ª) + Respostas
    API-->>A: redireciona para /quiz/<id>/resultado?tentativa=<id>
```

O mesmo endpoint aceita formulário HTML (`pergunta_<id>=<alternativa_id>`) ou JSON (`{"respostas": {...}}`), conforme o `Content-Type`.

## Front-end

- `templates/base.html` carrega o Tailwind pela CDN e define no `tailwind.config` as cores do projeto (`brand`, `accent`) e as fontes (`Inter` para texto, `Cardo` para títulos).
- Os forms em `forms.py` já trazem as classes Tailwind nos widgets (constantes `ESTILO_CAMPO` e `ESTILO_TEXTO`).
- As imagens enviadas são servidas pelo próprio Django apenas com `DEBUG=True` (ver final de `quix/urls.py`). Em produção, `media/` precisa ser servida pelo servidor web.
