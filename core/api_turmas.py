"""API JSON de turmas, alunas da turma e liberações de quizzes (mentoras).

Autenticação por sessão: as chamadas POST, PUT e DELETE precisam do cabeçalho X-CSRFToken.
"""

import json

from django.db.models import Count
from django.db.models.deletion import ProtectedError
from django.http import HttpResponse, JsonResponse
from django.views.decorators.http import require_http_methods

from .decorators import api_mentor_required
from .forms import DataLiberacaoForm, LiberacaoForm, TurmaForm
from .models import Liberacao, Turma
from .turmas import adicionar_alunas, alunas_da_turma, remover_aluna_da_turma


def _erro(codigo, status, **extra):
    return JsonResponse({"error": codigo, **extra}, status=status)


def _sem_conteudo():
    return HttpResponse(status=204)


def _ler_json(request):
    try:
        dados = json.loads(request.body or b"{}")
    except (json.JSONDecodeError, UnicodeDecodeError):
        return None
    return dados if isinstance(dados, dict) else None


def _dados_invalidos(form):
    campos = {campo: [str(erro) for erro in erros] for campo, erros in form.errors.items()}
    return _erro("dados_invalidos", 400, campos=campos)


def _turma_json(turma):
    contagem = getattr(turma, "alunas_count", None)
    return {
        "id": turma.pk,
        "nome": turma.nome,
        "alunas_count": turma.perfis.count() if contagem is None else contagem,
    }


def _aluna_json(aluna):
    return {"id": aluna.pk, "nome": aluna.get_full_name() or aluna.email, "email": aluna.email}


def _liberacao_json(liberacao):
    quiz = liberacao.quiz
    return {
        "turma_id": liberacao.turma_id,
        "quiz_id": quiz.pk,
        "fase_id": quiz.fase_id,
        "fase_numero": quiz.fase.numero,
        "fase_nome": quiz.fase.nome,
        "quiz_tipo": quiz.tipo,
        "quiz_tipo_label": quiz.get_tipo_display(),
        "data": liberacao.data.isoformat(),
        "disponivel": liberacao.disponivel,
    }


def _liberacoes(turma):
    return turma.liberacoes.select_related("quiz__fase")


@api_mentor_required
@require_http_methods(["GET", "POST"])
def api_turmas(request):
    if request.method == "GET":
        turmas = Turma.objects.annotate(alunas_count=Count("perfis"))
        return JsonResponse({"turmas": [_turma_json(turma) for turma in turmas]})

    dados = _ler_json(request)
    if dados is None:
        return _erro("json_invalido", 400)
    form = TurmaForm(dados)
    if not form.is_valid():
        return _dados_invalidos(form)
    turma = form.save()
    return JsonResponse(_turma_json(turma), status=201)


@api_mentor_required
@require_http_methods(["GET", "PUT", "DELETE"])
def api_turma(request, turma_id):
    turma = Turma.objects.filter(pk=turma_id).first()
    if turma is None:
        return _erro("turma_nao_encontrada", 404)

    if request.method == "GET":
        return JsonResponse(_turma_json(turma))

    if request.method == "PUT":
        dados = _ler_json(request)
        if dados is None:
            return _erro("json_invalido", 400)
        form = TurmaForm(dados, instance=turma)
        if not form.is_valid():
            return _dados_invalidos(form)
        return JsonResponse(_turma_json(form.save()))

    try:
        turma.delete()
    except ProtectedError:
        return _erro("turma_com_alunas", 409)
    return _sem_conteudo()


@api_mentor_required
@require_http_methods(["GET", "POST"])
def api_turma_alunas(request, turma_id):
    turma = Turma.objects.filter(pk=turma_id).first()
    if turma is None:
        return _erro("turma_nao_encontrada", 404)

    if request.method == "GET":
        return JsonResponse({"alunas": [_aluna_json(aluna) for aluna in alunas_da_turma(turma)]})

    dados = _ler_json(request)
    if dados is None:
        return _erro("json_invalido", 400)
    ids = dados.get("alunas")
    if (
        not isinstance(ids, list)
        or not ids
        or not all(isinstance(valor, int) and not isinstance(valor, bool) for valor in ids)
    ):
        return _erro(
            "dados_invalidos",
            400,
            campos={"alunas": ["Envie uma lista com os ids das alunas."]},
        )
    alunas, invalidos = adicionar_alunas(turma, ids)
    if invalidos:
        return _erro("aluna_invalida", 400, ids=invalidos)
    return JsonResponse({"alunas": [_aluna_json(aluna) for aluna in alunas]}, status=201)


@api_mentor_required
@require_http_methods(["DELETE"])
def api_turma_aluna(request, turma_id, aluna_id):
    turma = Turma.objects.filter(pk=turma_id).first()
    if turma is None:
        return _erro("turma_nao_encontrada", 404)
    if not remover_aluna_da_turma(turma, aluna_id):
        return _erro("aluna_nao_encontrada_na_turma", 404)
    return _sem_conteudo()


@api_mentor_required
@require_http_methods(["GET", "POST"])
def api_turma_liberacoes(request, turma_id):
    turma = Turma.objects.filter(pk=turma_id).first()
    if turma is None:
        return _erro("turma_nao_encontrada", 404)

    if request.method == "GET":
        return JsonResponse(
            {"liberacoes": [_liberacao_json(liberacao) for liberacao in _liberacoes(turma)]}
        )

    dados = _ler_json(request)
    if dados is None:
        return _erro("json_invalido", 400)
    form = LiberacaoForm(dados)
    if not form.is_valid():
        return _dados_invalidos(form)
    liberacao, criada = Liberacao.objects.get_or_create(
        turma=turma,
        quiz=form.cleaned_data["quiz"],
        defaults={"data": form.cleaned_data["data"]},
    )
    if not criada:
        return _erro("quiz_ja_liberado", 409)
    return JsonResponse(_liberacao_json(liberacao), status=201)


@api_mentor_required
@require_http_methods(["PUT", "DELETE"])
def api_turma_liberacao(request, turma_id, quiz_id):
    liberacao = (
        Liberacao.objects.select_related("quiz__fase")
        .filter(turma_id=turma_id, quiz_id=quiz_id)
        .first()
    )
    if liberacao is None:
        return _erro("liberacao_nao_encontrada", 404)

    if request.method == "DELETE":
        liberacao.delete()
        return _sem_conteudo()

    dados = _ler_json(request)
    if dados is None:
        return _erro("json_invalido", 400)
    form = DataLiberacaoForm(dados)
    if not form.is_valid():
        return _dados_invalidos(form)
    liberacao.data = form.cleaned_data["data"]
    liberacao.save(update_fields=["data"])
    return JsonResponse(_liberacao_json(liberacao))
