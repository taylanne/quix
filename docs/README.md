# Documentação do QuiX

Documentação técnica do QuiX, o aplicativo de quizzes da ONG Código X. O [README principal](../README.md) traz a visão do produto, as histórias de usuária e o passo a passo para rodar o projeto. Aqui fica o que é preciso para **entender e mexer no código**.

| Documento | Conteúdo |
| --- | --- |
| [Relatório do projeto (PDF)](relatorio.pdf) · [Fonte LaTeX](relatorio.tex) | Relato do desenvolvimento, contribuições individuais e capturas das telas |
| [Arquitetura](arquitetura.md) | Stack, estrutura de pastas, papel de cada módulo e fluxo de uma requisição |
| [Modelo de dados](modelo-de-dados.md) | Entidades, relacionamentos (diagrama ER) e regras embutidas nos models |
| [Autenticação e controle de acesso](autenticacao-e-acesso.md) | Login Google, login local, cadastro com aprovação, perfis e decorators |
| [Rotas e API](rotas-e-api.md) | Todas as rotas implementadas hoje, com acesso e respostas da API JSON |
| [Configuração](configuracao.md) | Variáveis de ambiente, banco, e-mail, dados de demonstração e testes |
| [Código gerado e reutilizado](codigo-gerado-e-reutilizado.md) | O que veio de geradores, frameworks, templates e ferramentas |
| [Estado atual e próximos passos](estado-atual.md) | O que já funciona, o que ainda difere do planejado e pendências |
| [Guia de contribuição](../CONTRIBUTING.md) | Padrão de commits, hooks, CI e fluxo de branches/PRs |

> Mantenha esta pasta atualizada no mesmo PR da mudança de código. Use commits do tipo `docs:` (por exemplo, `docs(quiz): documenta correção automática`).
