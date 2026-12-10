# Autenticação e controle de acesso

## Formas de entrar

| Forma | Quando está disponível | Onde |
| --- | --- | --- |
| **Entrar com Google** | Quando `GOOGLE_OAUTH_CLIENT_ID` e `QUIX_DEVELOPER_EMAILS` estão configurados | Botão na página `/login` → `POST /api/auth/google` |
| **E-mail e senha (login local)** | Só com `DEBUG=True` **e** SQLite (`QUIX_LOCAL_PASSWORD_LOGIN`) | Formulário em `/login` |
| **Redefinição de senha** | Sempre (por e-mail; em desenvolvimento o link sai no console) | `/senha/esquecida` |

### Login com Google (`views.google_login`)

1. O navegador usa o Google Identity Services e envia o `credential` (ID token) por POST, em JSON ou formulário, com CSRF.
2. `authentication.verify_google_credential` valida o token com o Client ID configurado.
3. O e-mail precisa estar verificado pelo Google.
4. O e-mail precisa corresponder a **exatamente um** usuário ativo.
5. A pessoa entra se o e-mail estiver na allowlist `QUIX_DEVELOPER_EMAILS` **ou** se a conta foi aprovada por uma mentora.
6. A resposta traz `redirect_url`: `/admin/alunas` para mentoras e `/aluna` para alunas.

Erros possíveis: `google_login_not_configured` (503), `invalid_request` (400), `google_verification_unavailable` (503), `invalid_google_credential` (401), `account_not_registered` e `developer_access_required` (403).

## Cadastro com aprovação

```mermaid
flowchart LR
    A[Pessoa preenche /cadastro<br/>aluna ou mentora + mentora responsável] --> B[Usuário criado inativo<br/>perfil com cadastro_pendente=True]
    B --> C[Mentora responsável vê a solicitação<br/>em /admin/alunas]
    C -->|Aprovar| D[Usuário ativo<br/>is_staff=True se mentora]
    D --> E[Pode entrar no QuiX]
```

Só a mentora escolhida na solicitação consegue aprovar (`views.aprovar_cadastro`).

## Regras de acesso (`core/access.py`)

| Função | Retorna `True` quando |
| --- | --- |
| `is_developer(user)` | Usuário autenticado e (e-mail na allowlist **ou** `is_approved_account`) |
| `is_approved_account(user)` | Ativo, não superusuário, perfil sem cadastro pendente e coerente: aluna sem `is_staff`, mentora com `is_staff` |
| `is_mentor(user)` | Superusuário ou perfil do tipo mentora |

O nome `is_developer` vem da fase em que só a equipe acessava o sistema; hoje significa "pode usar o QuiX".

## Onde as regras são aplicadas

| Mecanismo | Arquivo | Efeito |
| --- | --- | --- |
| `DeveloperAccessMiddleware` | `core/middleware.py` | Em toda requisição, desloga quem está autenticado mas perdeu acesso. Páginas vão para `/login`; `/api/*` recebe 403 JSON |
| `@developer_required` | `core/decorators.py` | Exige login e `is_developer`; sem login redireciona para `/login` |
| `@mentor_required` | `core/decorators.py` | Além do anterior, exige `is_mentor` (403 caso contrário) |
| `@aluna_required` | `core/decorators.py` | Exige acesso; mentoras são redirecionadas para `/admin/alunas` |
| `QuiXAdminSite` | `core/admin_site.py` | Django Admin em `/django-admin/` só para mentoras ativas com `is_staff`; o login dele redireciona para `/login` |

## Conta local de demonstração

Com `DEBUG=True` e SQLite, o sinal `post_migrate` (`core/signals.py`) cria um superusuário com `QUIX_LOCAL_DEMO_EMAIL` / `QUIX_LOCAL_DEMO_PASSWORD` **apenas se o banco não tiver nenhum usuário**. Esse e-mail é adicionado à allowlist automaticamente. Não use essas credenciais fora do ambiente local.
