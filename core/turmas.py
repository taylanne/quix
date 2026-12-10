"""Regras das turmas: quem são as alunas de cada uma e o cronograma de liberação dos quizzes."""

from django.contrib.auth import get_user_model
from django.utils import timezone

from .models import Fase, PerfilUsuario

User = get_user_model()


def alunas_ativas():
    return User.objects.filter(
        perfil__tipo=PerfilUsuario.Tipo.ALUNA,
        is_active=True,
        is_staff=False,
        is_superuser=False,
    )


def alunas_da_turma(turma):
    return (
        alunas_ativas()
        .filter(perfil__turma=turma)
        .order_by("first_name", "last_name", "email")
    )


def alunas_para_adicionar(turma):
    """Alunas ativas que ainda não estão nesta turma (as de outra turma mudam para esta)."""
    return (
        alunas_ativas()
        .exclude(perfil__turma=turma)
        .select_related("perfil__turma")
        .order_by("first_name", "last_name", "email")
    )


def adicionar_alunas(turma, aluna_ids):
    """Coloca as alunas na turma. Cada aluna tem uma turma só: quem estava em outra é transferida.

    Retorna (alunas, ids_invalidos). Se algum id não for de uma aluna ativa, nada é alterado.
    """
    aluna_ids = set(aluna_ids)
    alunas = list(alunas_ativas().filter(pk__in=aluna_ids))
    invalidos = sorted(aluna_ids - {aluna.pk for aluna in alunas})
    if invalidos:
        return [], invalidos
    PerfilUsuario.objects.filter(usuario_id__in=[aluna.pk for aluna in alunas]).update(turma=turma)
    return alunas, []


def remover_aluna_da_turma(turma, aluna_id):
    """Tira a aluna da turma (ela fica sem turma). Retorna False se ela não estava nela."""
    return PerfilUsuario.objects.filter(usuario_id=aluna_id, turma=turma).update(turma=None) > 0


def cronograma_da_turma(turma):
    """Cronograma de liberação organizado por fase.

    Cada fase traz seus dois quizzes (teórico primeiro), cada um com a liberação da turma,
    se houver, para a mentora poder agendar um independentemente do outro.
    """
    liberacoes = {liberacao.quiz_id: liberacao for liberacao in turma.liberacoes.all()}
    hoje = timezone.localdate()
    cronograma = []
    for fase in Fase.objects.prefetch_related("quizzes__perguntas"):
        itens = []
        for quiz in fase.quizzes.all():
            liberacao = liberacoes.get(quiz.pk)
            itens.append(
                {
                    "quiz": quiz,
                    "liberacao": liberacao,
                    "disponivel": liberacao is not None and liberacao.data <= hoje,
                    "total_perguntas": len(quiz.perguntas.all()),
                }
            )
        cronograma.append({"fase": fase, "quizzes": itens})
    return cronograma
