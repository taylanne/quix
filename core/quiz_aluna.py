"""Regras da área da aluna: quais quizzes ela vê e como uma tentativa é corrigida."""

from django.db import transaction
from django.db.models import Count, Prefetch

from .models import Alternativa, Fase, Liberacao, Quiz, Resposta, Tentativa


def quizzes_visiveis(aluna):
    """Quizzes que a aluna pode ver: liberados para a turma dela, com data já chegada.

    Aluna sem turma não vê nenhum quiz. Quiz sem perguntas também não aparece.
    """
    perfil = getattr(aluna, "perfil", None)
    turma_id = perfil.turma_id if perfil else None
    if turma_id is None:
        return Quiz.objects.none()

    liberados = Liberacao.objects.disponiveis().filter(turma_id=turma_id).values("quiz_id")
    return (
        Quiz.objects.filter(pk__in=liberados)
        .annotate(qtd_perguntas=Count("perguntas"))
        .filter(qtd_perguntas__gt=0)
    )


def fases_da_aluna(aluna):

    visiveis = quizzes_visiveis(aluna)
    fases = (
        Fase.objects.filter(quizzes__in=visiveis)
        .distinct()
        .prefetch_related(Prefetch("quizzes", queryset=visiveis.order_by("-tipo"), to_attr="quizzes_visiveis"))
    )
    oficiais = {t.quiz_id: t for t in Tentativa.objects.filter(aluna=aluna, oficial=True)}
    contagem = dict(
        Tentativa.objects.filter(aluna=aluna).values("quiz_id").annotate(qtd=Count("id")).values_list("quiz_id", "qtd")
    )
    return [
        {
            "fase": fase,
            "quizzes": [
                {
                    "quiz": quiz,
                    "nota_oficial": oficiais.get(quiz.id),
                    "tentativas": contagem.get(quiz.id, 0),
                }
                for quiz in fase.quizzes_visiveis
            ],
        }
        for fase in fases
    ]


class RespostasInvalidas(ValueError):
    pass


def registrar_tentativa(aluna, quiz, respostas):

    perguntas = list(quiz.perguntas.all())
    alternativas = {
        a.id: a for a in Alternativa.objects.filter(pergunta__in=perguntas)
    }

    escolhidas = []
    for pergunta in perguntas:
        alternativa = alternativas.get(respostas.get(pergunta.id))
        if alternativa is None or alternativa.pergunta_id != pergunta.id:
            raise RespostasInvalidas(f"Responda a pergunta {pergunta.ordem or pergunta.id}.")
        escolhidas.append((pergunta, alternativa))

    with transaction.atomic():
        tentativa = Tentativa.objects.create(
            aluna=aluna,
            quiz=quiz,
            acertos=sum(1 for _, alternativa in escolhidas if alternativa.correta),
            total=len(escolhidas),
        )
        Resposta.objects.bulk_create(
            Resposta(tentativa=tentativa, pergunta=pergunta, alternativa=alternativa)
            for pergunta, alternativa in escolhidas
        )
    return tentativa


def nota_percentual(tentativa):
    return round(tentativa.acertos / tentativa.total * 100) if tentativa and tentativa.total else 0