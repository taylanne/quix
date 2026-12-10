# Modelo de dados

Todos os models ficam em `core/models.py`. O usuário é o `User` padrão do Django (`django.contrib.auth`), estendido por `PerfilUsuario`.

## Diagrama

```mermaid
erDiagram
    USER ||--|| PERFIL_USUARIO : "tem"
    TURMA ||--o{ PERFIL_USUARIO : "agrupa"
    PERFIL_USUARIO |o--o{ PERFIL_USUARIO : "mentora responsável"
    FASE ||--|{ QUIZ : "tem 2 (teórico e prático)"
    QUIZ ||--o{ PERGUNTA : "contém"
    PERGUNTA ||--|{ ALTERNATIVA : "tem 2 a 4"
    USER ||--o{ TENTATIVA : "faz"
    QUIZ ||--o{ TENTATIVA : "recebe"
    TENTATIVA ||--|{ RESPOSTA : "registra"
    RESPOSTA }o--|| PERGUNTA : "responde"
    RESPOSTA }o--|| ALTERNATIVA : "escolhe"
```

## Entidades

### Turma
| Campo | Tipo | Observação |
| --- | --- | --- |
| `nome` | `CharField(100)` | Único. Ordenação por nome |

Uma turma com alunas vinculadas não pode ser removida (`on_delete=PROTECT` em `PerfilUsuario.turma`).

### PerfilUsuario
Extensão 1:1 do `User` (`user.perfil`).

| Campo | Tipo | Observação |
| --- | --- | --- |
| `usuario` | `OneToOne(User)` | Removido junto com o usuário |
| `foto` | `ImageField` | Salva em `media/perfis/` |
| `tipo` | `aluna` \| `mentora` | Padrão `aluna` |
| `cadastro_pendente` | `bool` | `True` até a mentora aprovar o cadastro |
| `mentora_responsavel` | `FK(PerfilUsuario)` | Quem aprova a solicitação de cadastro |
| `turma` | `FK(Turma)` | Opcional; `PROTECT` |

O perfil é criado automaticamente pelo sinal `post_save` do `User` (`core/signals.py`): usuários `is_staff`/`is_superuser` nascem como mentora, os demais como aluna.

### Fase
| Campo | Tipo | Observação |
| --- | --- | --- |
| `numero` | `PositiveInteger` | Único; define a ordem |
| `nome` | `CharField(100)` | |
| `descricao` | `TextField` | Opcional |

**Regra embutida:** ao salvar uma fase nova, `Fase.save()` cria automaticamente dois quizzes vazios, um teórico e um prático.

### Quiz
| Campo | Tipo | Observação |
| --- | --- | --- |
| `fase` | `FK(Fase)` | Removido junto com a fase |
| `tipo` | `teorico` \| `pratico` | |

Restrição `um_quiz_de_cada_tipo_por_fase`: no máximo um quiz de cada tipo por fase.

### Pergunta e Alternativa
| Model | Campos |
| --- | --- |
| `Pergunta` | `quiz`, `enunciado`, `imagem` (opcional, em `media/perguntas/`), `ordem` |
| `Alternativa` | `pergunta`, `texto` (até 255), `correta` |

O editor (`PerguntaForm`) aceita de 2 a 4 alternativas (A–D) e exige que a marcada como correta esteja preenchida.

### Tentativa e Resposta
| Model | Campos |
| --- | --- |
| `Tentativa` | `aluna` (User), `quiz`, `acertos`, `total`, `oficial` (não editável), `criada_em` |
| `Resposta` | `tentativa`, `pergunta`, `alternativa`; propriedade `correta` |

**Regra embutida:** ao criar uma tentativa, `Tentativa.save()` marca `oficial=True` somente se for a primeira da aluna naquele quiz. As seguintes são treino e não entram na pontuação nem nos resultados da mentora.

## Como as notas são calculadas (`core/resultados.py`)

- **Nota de uma tentativa:** `round(acertos / total * 100)`.
- **Pontuação da aluna:** soma de `acertos` e de `total` das tentativas oficiais.
- **Progresso:** quizzes respondidos (oficiais) ÷ total de quizzes cadastrados.
- **Aproveitamento:** pontos obtidos ÷ pontos possíveis.
- **Resultados da mentora:** só tentativas oficiais, filtráveis por fase, quiz e aluna, com o número total de tentativas (oficial + treinos).

## Migrações

| Migração | O que adiciona |
| --- | --- |
| `0001_initial` | Fase, Quiz, Pergunta, Alternativa, Tentativa, Resposta |
| `0002_perfilusuario` | PerfilUsuario |
| `0003_..._cadastro_pendente` | Aprovação de cadastro |
| `0004_..._mentora_responsavel` | Mentora responsável |
| `0005_..._foto` | Foto de perfil |
| `0006_turma_perfilusuario_turma` | Turma e vínculo da aluna |

Depois de alterar `models.py`, gere a migração com `python manage.py makemigrations core` e commite-a junto.
