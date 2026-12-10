# Configuração, dados de demonstração e testes

O passo a passo de instalação está no [README principal](../README.md#como-rodar). Aqui ficam as referências.

## Variáveis de ambiente (`quix/settings.py`)

| Variável | Padrão | Para que serve |
| --- | --- | --- |
| `DJANGO_DEBUG` | `True` | Modo de desenvolvimento. Use `False` em produção |
| `DB_ENGINE` | `sqlite` com DEBUG, senão `postgresql` | Banco usado |
| `DB_NAME` | `db.sqlite3` / `quix` | Nome (ou caminho) do banco |
| `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT` | `postgres`, vazio, `localhost`, `5432` | Conexão PostgreSQL |
| `GOOGLE_OAUTH_CLIENT_ID` | Client ID do projeto | Validação do login Google |
| `QUIX_DEVELOPER_EMAILS` | vazio | E-mails separados por vírgula com acesso garantido (allowlist) |
| `QUIX_LOCAL_DEMO_EMAIL` / `QUIX_LOCAL_DEMO_PASSWORD` | `jessica@teste.com.br` / `teste123@` | Conta local e senha das contas de demonstração |
| `EMAIL_BACKEND` | console com DEBUG, SMTP sem DEBUG | Envio de e-mail |
| `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `EMAIL_USE_TLS`, `DEFAULT_FROM_EMAIL` | — | SMTP para redefinição de senha |

Exemplo no PowerShell:

```powershell
$env:DJANGO_DEBUG = "False"
$env:DB_ENGINE = "postgresql"
$env:QUIX_DEVELOPER_EMAILS = "pessoa1@codigox.org,pessoa2@codigox.org"
```

## Dados de demonstração

```bash
python manage.py seed_demo_data
```

Cria (sem duplicar se rodar de novo) uma "Turma de demonstração", a mentora `mentora.demo@example.com`, a aluna `aluna.demo@example.com`, fases com quizzes e perguntas, e tentativas de exemplo. Só roda com `DEBUG=True` e SQLite; a senha é `QUIX_LOCAL_DEMO_PASSWORD`.

## Testes

```bash
python manage.py test core
```

`core/tests.py` tem 37 testes, agrupados em:

| Classe | Cobre |
| --- | --- |
| `AuthenticationTests` | Login Google (token inválido, e-mail não verificado, fora da allowlist, não cadastrado, CSRF), `/api/me`, logout |
| `LocalPasswordLoginTests` | Login local e bloqueio fora do modo local |
| `PublicAccountFlowTests` | Cadastro com aprovação, senhas diferentes, redefinição de senha |
| `StudentAdministrationTests` | Permissões de aluna/mentora, turmas, busca/edição/remoção de alunas, Django Admin |
| `ProfilePhotoTests` | Envio e troca de foto de perfil |
| `DemoSeedCommandTests` | `seed_demo_data` idempotente e bloqueado fora do DEBUG |

O login Google é simulado com `unittest.mock.patch` em `verify_google_credential`, então os testes não chamam o Google.

## Checklist para produção

- [ ] `DJANGO_DEBUG=False`
- [ ] Ler `SECRET_KEY` de variável de ambiente (hoje está fixa em `settings.py`)
- [ ] Preencher `ALLOWED_HOSTS` (hoje está vazio)
- [ ] PostgreSQL configurado e `python manage.py migrate`
- [ ] SMTP configurado
- [ ] `QUIX_DEVELOPER_EMAILS` definido conforme a política de acesso
- [ ] Servir `static/` e `media/` pelo servidor web
