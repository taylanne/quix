# Como contribuir com o QuiX

## 1. Preparar o ambiente

Siga o passo a passo do [README](README.md#como-rodar) e ative o hook de commits **uma vez** depois de clonar:

```bash
git config core.hooksPath .githooks
```

## 2. Fluxo de trabalho

1. Pegue (ou crie) um card no [Kanban](https://github.com/users/taylanne/projects/2).
2. Crie uma branch a partir da `main` com o tipo da mudança: `feat/editor-quiz`, `fix/nota-oficial`, `docs/rotas`.
3. Faça commits pequenos no padrão abaixo.
4. Rode os testes: `python manage.py test core`.
5. Abra um Pull Request para a `main` com título no mesmo padrão dos commits.
6. Peça revisão de pelo menos uma pessoa da equipe antes do merge.

## 3. Padrão de commits (Conventional Commits)

```
tipo(escopo opcional): descrição
```

- A descrição começa com letra minúscula e **não** termina com ponto.
- O título tem no máximo 100 caracteres.
- Use `!` depois do tipo/escopo para mudança que quebra compatibilidade: `feat(quiz)!: muda formato das respostas`.
- Use o corpo do commit (linhas abaixo do título) para explicar o porquê, quando não for óbvio.

| Tipo | Quando usar | Exemplo |
| --- | --- | --- |
| `feat` | Funcionalidade nova | `feat(quiz): adiciona barra de progresso` |
| `fix` | Correção de bug | `fix(auth): bloqueia e-mail fora da ONG` |
| `docs` | Documentação | `docs: atualiza o README` |
| `style` | Formatação, sem mudar comportamento | `style: ajusta indentação` |
| `refactor` | Reorganização do código | `refactor(fases): separa funções` |
| `perf` | Desempenho | `perf: reduz consultas no banco` |
| `test` | Testes | `test(quiz): testa nota oficial` |
| `build` | Dependências | `build: adiciona django-allauth` |
| `ci` | GitHub Actions e hooks | `ci: valida commits nos PRs` |
| `chore` | Manutenção geral | `chore: atualiza .gitignore` |
| `revert` | Desfaz um commit | `revert: desfaz login com Google` |

Escopos sugeridos: `auth`, `turmas`, `alunas`, `fases`, `quiz`, `resultados`, `admin`, `core`, `templates`, `docs`.

Mensagens que começam com `Merge `, `Revert "`, `fixup! ` e `squash! ` são aceitas automaticamente.

## 4. Como a verificação funciona

| Onde | Arquivo | O que faz |
| --- | --- | --- |
| Na sua máquina | `.githooks/commit-msg` → `scripts/check_commit_msg.py` | Recusa o commit e mostra o formato esperado |
| No GitHub | `.github/workflows/ci.yml` | Em todo PR (aberto, editado ou atualizado), valida o título e cada commit não-merge entre a base e a branch |

Exemplo de commit recusado:

```
$ git commit -m "Arrumei o login."
Commit recusado: 'Arrumei o login.'
Use: tipo(escopo opcional): descrição em minúscula, sem ponto final
```

Se o PR falhar na verificação, corrija com `git commit --amend` (último commit) ou `git rebase -i` (commits anteriores) e faça `git push --force-with-lease`.

## 5. Código gerado por ferramentas

Se usar IA ou copiar código de tutoriais, cite a fonte no corpo do commit e registre em [docs/codigo-gerado-e-reutilizado.md](docs/codigo-gerado-e-reutilizado.md).

## 6. Documentação

Mudou comportamento, rota, model ou configuração? Atualize a pasta [`docs/`](docs/README.md) no mesmo PR.
