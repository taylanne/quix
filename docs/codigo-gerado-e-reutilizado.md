# Código gerado e componentes reutilizados

Este documento registra o que no repositório **não foi escrito do zero pela equipe**: arquivos gerados por ferramentas, código de frameworks e serviços externos usados como componentes. Serve para quem avalia o trabalho saber o que é autoral e para quem mantém saber o que não deve ser editado à mão.

## Gerado por ferramentas do Django

| Arquivo(s) | Origem | Pode editar? |
| --- | --- | --- |
| `manage.py`, `quix/wsgi.py`, `quix/asgi.py` | `django-admin startproject` | Raramente |
| `quix/settings.py` | `startproject` (Django 6.1.2), depois adaptado pela equipe: banco por variável de ambiente, e-mail, Google OAuth, allowlist e conta local | Sim |
| `core/apps.py`, estrutura inicial de `core/` | `python manage.py startapp core` | Sim |
| `core/migrations/0001` a `0006` | `python manage.py makemigrations` | **Não** — gere uma nova migração |

## Componentes do Django reutilizados

| Componente | Onde é usado |
| --- | --- |
| Autenticação (`django.contrib.auth`, `User`, `authenticate`, `login`, `logout`, validadores de senha) | Login local, cadastro, sessões |
| Views de redefinição de senha (`PasswordResetView` e afins) | Rotas `/senha/*`, com templates próprios em `templates/auth/` |
| Django Admin (`AdminSite`, `ModelAdmin`, inlines, `UserAdmin`) | `/django-admin/`, personalizado em `core/admin.py` e `core/admin_site.py` |
| Mensagens, CSRF, sinais (`post_save`, `post_migrate`) | Feedback das telas, proteção de formulários, criação de perfis |
| `TestCase`, `override_settings`, `SimpleUploadedFile` | `core/tests.py` |

## Bibliotecas e serviços externos

| Item | Uso | Onde |
| --- | --- | --- |
| `google-auth` (`google.oauth2.id_token`) | Valida o ID token do login Google | `core/authentication.py` |
| Google Identity Services (`accounts.google.com/gsi/client`) | Botão "Entrar com Google" no navegador | `templates/auth/login.html` |
| Tailwind CSS via CDN (`cdn.tailwindcss.com`) | Estilo de todas as páginas | `templates/base.html` |
| Google Fonts (Inter e Cardo) | Tipografia | `templates/base.html` |
| `Pillow` | Validação e armazenamento de imagens | `ImageField`, testes |
| `psycopg` | Driver PostgreSQL | Produção |

## Automação do repositório

| Arquivo | Origem |
| --- | --- |
| `.github/workflows/ci.yml` | Partiu do modelo "Python application" do GitHub Actions (comentário no topo do arquivo) e foi reescrito para validar commits e título de PR |
| `scripts/check_commit_msg.py`, `.githooks/commit-msg` | Escritos pela equipe, seguindo a especificação [Conventional Commits](https://www.conventionalcommits.org/pt-br/v1.0.0/) |

## Ferramentas de IA e geradores de código

Registre aqui qualquer trecho produzido ou substancialmente sugerido por assistentes de IA (ChatGPT, Copilot, Claude etc.) ou copiado de tutoriais, para manter a transparência exigida pelo trabalho.

| Arquivo / trecho | Ferramenta ou fonte | O que foi gerado | Revisado por |
| --- | --- | --- | --- |
| `docs/` (esta documentação) | Claude (Anthropic) | Rascunho da documentação a partir do código | _a preencher_ |
| _a preencher_ | | | |

**Combinado da equipe:** ao commitar código gerado, cite a ferramenta no corpo do commit (por exemplo, `Gerado com auxílio do Copilot e revisado por <nome>`) e adicione uma linha nesta tabela.
