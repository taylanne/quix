# Rotas e API

Rotas **implementadas hoje** em `quix/urls.py`. O README principal tem também rotas e endpoints planejados que ainda não existem; veja [Estado atual](estado-atual.md).

Legenda de acesso: **Pública**, **Logada** (`@developer_required`), **Aluna** (`@aluna_required`), **Mentora** (`@mentor_required`).

## Páginas públicas e autenticação

| Rota | View | Acesso | Descrição |
| --- | --- | --- | --- |
| `/` | `home` | Pública | Página inicial; quem está logado é redirecionado para sua área |
| `/login` | `login_page` | Pública | Login com Google e, em desenvolvimento, e-mail e senha |
| `/cadastro` | `cadastro` | Pública | Solicitação de conta (aluna ou mentora) |
| `/senha/esquecida` | `PasswordResetView` | Pública | Pede o link de redefinição |
| `/senha/enviada` | `PasswordResetDoneView` | Pública | Confirmação do envio |
| `/senha/redefinir/<uidb64>/<token>` | `PasswordResetConfirmView` | Pública | Define a nova senha |
| `/senha/alterada` | `PasswordResetCompleteView` | Pública | Confirmação final |

## Área da aluna

| Rota | View | Acesso | Descrição |
| --- | --- | --- | --- |
| `/aluna` | `aluna_dashboard` | Logada (mentora é redirecionada) | Fases com quizzes disponíveis, pontuação e progresso |
| `/historico` | `aluna_historico` | Logada (mentora é redirecionada) | Quizzes respondidos, nota oficial e nº de tentativas |
| `/fases/<fase_id>` | `fase_aluna` | Aluna | Quizzes da fase |
| `/quiz/<quiz_id>` | `quiz_responder` | Aluna | Formulário para responder o quiz |
| `/quiz/<quiz_id>/resultado` | `quiz_resultado` | Aluna | Correção da tentativa (`?tentativa=<id>`, ou a mais recente) |
| `/perfil` | `profile` | Logada | Dados e foto de perfil (aluna e mentora) |

## Área da mentora

| Rota | View | Método | Descrição |
| --- | --- | --- | --- |
| `/admin` e `/admin/alunas` | `admin_alunas` | GET | Lista e busca (`?q=`) de alunas; solicitações de cadastro pendentes |
| `/admin/cadastros/<user_id>/aprovar` | `aprovar_cadastro` | POST | Aprova solicitação de cadastro |
| `/admin/alunas/<user_id>/editar` | `editar_aluna` | GET/POST | Edita nome, e-mail e turma |
| `/admin/alunas/<user_id>/remover` | `remover_aluna` | POST | Remove o acesso da aluna |
| `/admin/turmas` | `turma_lista` | GET | Lista de turmas |
| `/admin/turmas/nova` | `turma_nova` | GET/POST | Cria turma |
| `/admin/turmas/<turma_id>/editar` | `turma_editar` | GET/POST | Edita turma |
| `/admin/turmas/<turma_id>/remover` | `turma_remover` | POST | Remove turma (bloqueado se tiver alunas) |
| `/admin/fases` | `fase_lista` | GET | Lista de fases |
| `/admin/fases/nova` | `fase_nova` | GET/POST | Cria fase (e seus dois quizzes) |
| `/admin/fases/<fase_id>` | `fase_detalhe` | GET | Detalhe da fase e acesso aos quizzes |
| `/admin/fases/<fase_id>/editar` | `fase_editar` | GET/POST | Edita fase |
| `/admin/fases/<fase_id>/remover` | `fase_remover` | POST | Remove fase, quizzes e perguntas |
| `/admin/quizzes/<quiz_id>/editar` | `quiz_editar` | GET/POST | Editor: lista perguntas e adiciona nova |
| `/admin/perguntas/<pergunta_id>/editar` | `pergunta_editar` | GET/POST | Edita pergunta, alternativas e imagem |
| `/admin/perguntas/<pergunta_id>/remover` | `pergunta_remover` | POST | Remove pergunta |
| `/admin/resultados` | `admin_resultados` | GET | Resultados oficiais com filtros `fase`, `quiz`, `aluna` e média geral |
| `/django-admin/` | `QuiXAdminSite` | — | Django Admin, só para mentoras |

## API JSON

Todas as chamadas POST exigem o token CSRF (cookie `csrftoken` + cabeçalho `X-CSRFToken`).

### `POST /api/auth/google`
Corpo: `{"credential": "<ID token do Google>"}`. Resposta 200: `{"redirect_url": "/aluna"}`. Erros descritos em [Autenticação](autenticacao-e-acesso.md).

### `POST /api/auth/logout`
Encerra a sessão. Com `Accept: application/json` responde `{"success": true}`; senão redireciona para `/`.

### `GET /api/me`
```json
{"id": 3, "name": "Maya Mentora", "email": "mentora.demo@example.com", "role": "mentora"}
```
Erros: 401 `authentication_required`, 403 `developer_access_required`.

### `GET /api/quizzes/<quiz_id>/tentativas` (aluna)
```json
{"tentativas": [{"id": 7, "acertos": 2, "total": 3, "nota_percentual": 67, "oficial": true, "criada_em": "2026-12-05T21:10:00-03:00"}]}
```

### `POST /api/quizzes/<quiz_id>/tentativas` (aluna)
Corpo JSON (chaves são IDs de pergunta, valores são IDs de alternativa):
```json
{"respostas": {"12": 40, "13": 44}}
```
Resposta 201:
```json
{"id": 8, "acertos": 1, "total": 2, "nota_percentual": 50, "oficial": false}
```
Todas as perguntas precisam ser respondidas; caso contrário, 400 `{"error": "respostas_invalidas", "detalhe": "Responda a pergunta 2."}`. Enviado como formulário HTML (`pergunta_<id>=<alternativa_id>`), o endpoint redireciona para a página de resultado.

### `GET /api/resultados` (mentora)
Filtros opcionais: `?fase=<id>&quiz=<id>&aluna=<id>`. Retorna apenas tentativas oficiais:
```json
{"resultados": [{"id": 8, "aluna_id": 5, "aluna_nome": "Ana Aluna", "aluna_email": "aluna.demo@example.com",
  "fase_id": 1, "fase_numero": 1, "fase_nome": "Variáveis", "quiz_id": 1, "quiz_tipo": "teorico",
  "quiz_tipo_label": "Teórico", "acertos": 2, "total": 2, "nota_percentual": 100,
  "tentativas_total": 3, "criada_em": "2026-12-05T21:10:00-03:00"}]}
```
