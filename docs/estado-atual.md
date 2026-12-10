# Estado atual e próximos passos

Situação do código na branch `main` (último commit: `feat: adiciona dados demo anonimos`).

## O que já funciona

- Login com Google e login local em desenvolvimento
- Cadastro de aluna ou mentora com aprovação pela mentora responsável
- Redefinição de senha por e-mail
- Gestão de alunas (busca, edição, vínculo à turma, remoção de acesso)
- CRUD de turmas
- CRUD de fases, com criação automática dos quizzes teórico e prático
- Editor de quiz: perguntas com 2 a 4 alternativas e imagem opcional
- Área da aluna: fases, responder quiz, correção automática, refazer, histórico, pontuação e progresso
- Nota oficial = primeira tentativa
- Resultados da mentora com filtros (página e `GET /api/resultados`)
- Foto de perfil
- Django Admin restrito a mentoras
- Dados de demonstração e 37 testes automatizados
- Padrão de commits com hook local e verificação nos PRs

## Diferenças entre o planejado (README) e o implementado

| Planejado | Hoje no código |
| --- | --- |
| Liberação de cada quiz para uma turma em uma data (HU07) | Não existe model de liberação. `quiz_aluna.quizzes_visiveis` mostra **todo quiz com pelo menos uma pergunta** para qualquer aluna, sem considerar turma ou data |
| Login só com e-mail do domínio da ONG | Não há checagem de domínio: entra quem está na allowlist `QUIX_DEVELOPER_EMAILS` ou tem cadastro aprovado |
| Painel da mentora em `/admin` com resumo | `/admin` abre a lista de alunas |
| `/admin/turmas/:id` com alunas e cronograma | Só lista, criação, edição e remoção de turmas |
| API REST completa (`/api/turmas`, `/api/fases`, `/api/alunas`, `/api/imagens`...) | Existem apenas `/api/auth/google`, `/api/auth/logout`, `/api/me`, `/api/quizzes/<id>/tentativas` e `/api/resultados`. O restante é feito por páginas com formulários |
| Responder perguntas uma a uma com barra de progresso | A página de responder mostra o quiz em um formulário |

Ao implementar algum desses itens, atualize esta tabela e o README.

## Pontos de atenção no código

- **`templates/core/teste_quizz.py`**: arquivo de testes dentro de `templates/`. O Django não o executa ali e o `from .models import ...` não funciona nesse local. Mova os testes para `core/tests.py` (ou para um pacote `core/tests/`) ou remova o arquivo.
- **Rota duplicada**: `path("aluna", ...)` aparece duas vezes em `quix/urls.py`; a segunda é inofensiva, mas pode ser removida.
- **`media/perfis/*.png` versionados**: uploads de usuários não deveriam ir para o Git. Considere adicionar `media/` ao `.gitignore`.
- **Produção**: `SECRET_KEY` fixa e `ALLOWED_HOSTS` vazio em `settings.py`; Tailwind pela CDN é indicado para desenvolvimento (para produção, compilar o CSS).
- **CI**: o workflow usa `actions/setup-python@v3`; vale atualizar para a versão atual e adicionar um passo que rode `python manage.py test`.

## Próximos passos (reunião com a ONG)

Itens levantados na issue de acompanhamento do projeto:

- [x] Padrão para documentação dos commits — ver [CONTRIBUTING.md](../CONTRIBUTING.md)
- [x] Hooks no GitHub para bloquear commits fora do padrão — `.githooks/commit-msg` + `ci.yml`
- [x] Demonstração: cadastro de questões pelo painel do Django, cadastro de alunas, login de mentora e painel de acompanhamento das notas
- [ ] Execução das etapas pelas alunas do CodX (teste com usuárias reais)
- [ ] Ajustes pedidos pela ONG
- [ ] CRUD de mentoras (edição)
- [ ] Login de aluna via Google (validar o fluxo com contas reais da ONG)
- [ ] Tela de CRUD de questões (refinar o editor de quiz fora do Django Admin)
- [x] Documentar código gerado por ferramentas ou componentes reutilizados — ver [Código gerado e reutilizado](codigo-gerado-e-reutilizado.md) (falta a equipe preencher a tabela de IA)
