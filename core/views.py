import csv
import json

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import authenticate, get_user_model, login, logout
from django.db import transaction
from django.db.models import Count, Q
from django.db.models.deletion import ProtectedError
from django.http import (
    Http404,
    HttpResponse,
    HttpResponseBadRequest,
    HttpResponseForbidden,
    JsonResponse,
)
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.text import slugify
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_POST
from google.auth.exceptions import GoogleAuthError

from .access import get_or_create_profile, is_approved_account, is_developer, is_mentor
from .authentication import verify_google_credential
from .decorators import aluna_required, developer_required, mentor_required
from .forms import (
    AlunaForm,
    CadastroForm,
    FotoPerfilForm,
    LocalLoginForm,
    FaseForm,
    DataLiberacaoForm,
    LiberacaoForm,
    PerguntaForm,
    TurmaForm,
)
from .models import (
    Alternativa,
    Fase,
    Liberacao,
    PerfilUsuario,
    Pergunta,
    Quiz,
    Tentativa,
    Turma,
)
from .quiz_aluna import (
    RespostasInvalidas,
    fases_da_aluna,
    nota_percentual,
    quizzes_visiveis,
    registrar_tentativa,
)
from .resultados import (
    consultar_resultados_mentora,
    historico_aluna,
    resumo_desempenho_aluna,
    resumo_pendencias_mentora,
)
from .turmas import (
    adicionar_alunas,
    alunas_ativas,
    alunas_da_turma,
    alunas_para_adicionar,
    cronograma_da_turma,
    remover_aluna_da_turma,
)

User = get_user_model()


def home(request):
    if request.user.is_authenticated:
        if not is_developer(request.user):
            return HttpResponseForbidden("Acesso restrito à equipe de desenvolvimento.")
        if is_mentor(request.user):
            return redirect("admin_alunas")
        return redirect("aluna_dashboard")
    return render(request, "home/index.html")


@ensure_csrf_cookie
def login_page(request):
    if request.user.is_authenticated:
        return redirect("home")
    form = LocalLoginForm(request.POST or None)
    if request.method == "POST":
        if not settings.QUIX_LOCAL_PASSWORD_LOGIN:
            return HttpResponseForbidden("Login local disponível apenas em desenvolvimento.")
        if form.is_valid():
            email = form.cleaned_data["email"].casefold()
            matches = list(User.objects.filter(email__iexact=email).order_by("pk")[:2])
            user = None
            if len(matches) == 1 and matches[0].is_active:
                user = authenticate(
                    request,
                    username=matches[0].get_username(),
                    password=form.cleaned_data["password"],
                )
            if user is not None and is_developer(user):
                login(request, user)
                return redirect("admin_alunas" if is_mentor(user) else "aluna_dashboard")
            form.add_error(None, "E-mail ou senha inválidos.")

    response = render(
        request,
        "auth/login.html",
        {
            "form": form,
            "google_client_id": settings.GOOGLE_OAUTH_CLIENT_ID,
            "login_enabled": bool(
                settings.GOOGLE_OAUTH_CLIENT_ID and settings.QUIX_DEVELOPER_EMAILS
            ),
            "local_password_login_enabled": settings.QUIX_LOCAL_PASSWORD_LOGIN,
        },
    )
    response.headers["Cross-Origin-Opener-Policy"] = "same-origin-allow-popups"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return response


def _read_google_credential(request):
    if request.content_type == "application/json":
        try:
            data = json.loads(request.body)
        except (json.JSONDecodeError, UnicodeDecodeError):
            return None
        if not isinstance(data, dict):
            return None
        return data.get("credential")
    return request.POST.get("credential")


@require_POST
def google_login(request):
    if not settings.GOOGLE_OAUTH_CLIENT_ID:
        return JsonResponse({"error": "google_login_not_configured"}, status=503)

    credential = _read_google_credential(request)
    if not isinstance(credential, str) or not credential:
        return JsonResponse({"error": "invalid_request"}, status=400)

    try:
        claims = verify_google_credential(credential)
    except GoogleAuthError:
        return JsonResponse({"error": "google_verification_unavailable"}, status=503)
    if not claims:
        return JsonResponse({"error": "invalid_google_credential"}, status=401)

    email = claims.get("email")
    if not isinstance(email, str) or claims.get("email_verified") is not True:
        return JsonResponse({"error": "developer_access_required"}, status=403)

    matches = list(User.objects.filter(email__iexact=email).order_by("pk")[:2])
    allowlisted = email.casefold() in settings.QUIX_DEVELOPER_EMAILS
    if len(matches) != 1 or not matches[0].is_active:
        error = "account_not_registered" if allowlisted else "developer_access_required"
        return JsonResponse({"error": error}, status=403)

    user = matches[0]
    if not allowlisted and not is_approved_account(user):
        return JsonResponse({"error": "developer_access_required"}, status=403)
    perfil, _ = get_or_create_profile(user)
    login(request, user, backend="django.contrib.auth.backends.ModelBackend")
    redirect_url = (
        "/admin/alunas"
        if user.is_superuser or perfil.tipo == PerfilUsuario.Tipo.MENTORA
        else "/aluna"
    )
    return JsonResponse({"redirect_url": redirect_url})


@require_POST
def logout_view(request):
    logout(request)
    if "application/json" in request.headers.get("Accept", ""):
        return JsonResponse({"success": True})
    return redirect("home")


def api_me(request):
    if not request.user.is_authenticated:
        return JsonResponse({"error": "authentication_required"}, status=401)
    if not is_developer(request.user):
        return JsonResponse({"error": "developer_access_required"}, status=403)
    perfil, _ = get_or_create_profile(request.user)
    return JsonResponse(
        {
            "id": request.user.pk,
            "name": request.user.get_full_name() or request.user.email,
            "email": request.user.email,
            "role": perfil.tipo,
        }
    )


@developer_required
def profile(request):
    perfil, _ = get_or_create_profile(request.user)
    foto_form = FotoPerfilForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and foto_form.is_valid():
        foto_anterior = perfil.foto
        perfil.foto = foto_form.cleaned_data["foto"]
        perfil.save(update_fields=["foto"])
        if foto_anterior and foto_anterior.name != perfil.foto.name:
            foto_anterior.delete(save=False)
        messages.success(request, "Foto de perfil atualizada.")
        return redirect("perfil")
    return render(
        request,
        "core/perfil.html",
        {"perfil": perfil, "foto_form": foto_form},
    )


@developer_required
def aluna_dashboard(request):
    if is_mentor(request.user):
        return redirect("admin_alunas")
    resumo = resumo_desempenho_aluna(request.user)
    return render(
        request,
        "core/aluna.html",
        {"resumo": resumo, "fases": fases_da_aluna(request.user)},
    )

@developer_required
def aluna_historico(request):
    if is_mentor(request.user):
        return redirect("admin_alunas")
    resumo = resumo_desempenho_aluna(request.user)
    historico = historico_aluna(request.user)
    return render(
        request,
        "core/historico.html",
        {"resumo": resumo, "historico": historico},
    )


def _alunas_ativas():
    return alunas_ativas()


def _username_for_email(email):
    base = slugify(email)[:130] or "aluna"
    username = base
    suffix = 2
    while User.objects.filter(username__iexact=username).exists():
        username = f"{base}-{suffix}"
        suffix += 1
    return username


def _mentoras_disponiveis():
    permitidas = Q(cadastro_pendente=False, usuario__is_superuser=False)
    for email in settings.QUIX_DEVELOPER_EMAILS:
        permitidas |= Q(usuario__email__iexact=email)
    return (
        PerfilUsuario.objects.filter(
            tipo=PerfilUsuario.Tipo.MENTORA,
            usuario__is_active=True,
            usuario__is_staff=True,
        )
        .filter(permitidas)
        .select_related("usuario")
        .order_by("usuario__first_name", "usuario__email")
    )


def _is_configured_admin_approver(user):
    return (
        user.is_authenticated
        and user.is_active
        and user.is_superuser
        and user.email.casefold() == settings.QUIX_ADMIN_APPROVER_EMAIL
    )


def _admin_approver_profile():
    if not settings.QUIX_ADMIN_APPROVER_EMAIL:
        return None
    return (
        PerfilUsuario.objects.filter(
            usuario__email__iexact=settings.QUIX_ADMIN_APPROVER_EMAIL,
            usuario__is_active=True,
            usuario__is_superuser=True,
            tipo=PerfilUsuario.Tipo.MENTORA,
        )
        .select_related("usuario")
        .first()
    )


def cadastro(request):
    if request.user.is_authenticated:
        return redirect("home")
    mentoras = _mentoras_disponiveis()
    admin_aprovador = _admin_approver_profile()
    form = CadastroForm(request.POST or None, mentoras=mentoras)
    if request.method == "POST" and form.is_valid():
        tipo_solicitado = form.cleaned_data["tipo_solicitado"]
        if tipo_solicitado == PerfilUsuario.Tipo.MENTORA and admin_aprovador is None:
            form.add_error(
                None,
                "Não foi possível enviar o cadastro de mentora: "
                "a conta administradora responsável não está configurada.",
            )
        else:
            nome = form.cleaned_data["nome"].strip().split(maxsplit=1)
            responsavel = (
                form.cleaned_data["mentora_responsavel"]
                if tipo_solicitado == PerfilUsuario.Tipo.ALUNA
                else admin_aprovador
            )
            with transaction.atomic():
                user = User.objects.create_user(
                    username=_username_for_email(form.cleaned_data["email"]),
                    email=form.cleaned_data["email"],
                    first_name=nome[0],
                    last_name=nome[1] if len(nome) > 1 else "",
                    password=form.cleaned_data["password"],
                    is_active=False,
                )
                perfil, _ = get_or_create_profile(user)
                perfil.tipo = tipo_solicitado
                perfil.cadastro_pendente = True
                perfil.mentora_responsavel = responsavel
                perfil.save(
                    update_fields=["tipo", "cadastro_pendente", "mentora_responsavel"]
                )
            return render(
                request,
                "auth/cadastro_enviado.html",
                {
                    "mentora_responsavel": perfil.mentora_responsavel,
                    "tipo_solicitado": perfil.tipo,
                },
            )
    return render(
        request,
        "auth/cadastro.html",
        {
            "form": form,
            "mentoras_disponiveis": mentoras.exists(),
            "admin_aprovador": admin_aprovador,
        },
    )


@mentor_required
@require_GET
def admin_alunas(request):
    consulta = request.GET.get("q", "").strip()
    alunas = _alunas_ativas().select_related("perfil__turma")
    if consulta:
        alunas = alunas.filter(
            Q(first_name__icontains=consulta)
            | Q(last_name__icontains=consulta)
            | Q(email__icontains=consulta)
        )
    cadastros_pendentes = PerfilUsuario.objects.filter(
        cadastro_pendente=True,
        usuario__is_active=False,
    ).select_related("usuario")
    if _is_configured_admin_approver(request.user):
        cadastros_pendentes = cadastros_pendentes.filter(
            Q(
                tipo=PerfilUsuario.Tipo.ALUNA,
                mentora_responsavel__usuario=request.user,
            )
            | Q(tipo=PerfilUsuario.Tipo.MENTORA)
        )
    else:
        cadastros_pendentes = cadastros_pendentes.filter(
            tipo=PerfilUsuario.Tipo.ALUNA,
            mentora_responsavel__usuario=request.user,
        )
    return render(
        request,
        "core/admin/alunas.html",
        {
            "alunas": alunas,
            "consulta": consulta,
            "cadastros_pendentes": cadastros_pendentes.order_by(
                "usuario__date_joined"
            ),
        },
    )


@mentor_required
@require_POST
def aprovar_cadastro(request, user_id):
    pendente = PerfilUsuario.objects.select_related("usuario").filter(
        usuario_id=user_id,
        cadastro_pendente=True,
        usuario__is_active=False,
    )
    if _is_configured_admin_approver(request.user):
        pendente = pendente.filter(
            Q(
                tipo=PerfilUsuario.Tipo.ALUNA,
                mentora_responsavel__usuario=request.user,
            )
            | Q(tipo=PerfilUsuario.Tipo.MENTORA)
        )
    else:
        pendente = pendente.filter(
            tipo=PerfilUsuario.Tipo.ALUNA,
            mentora_responsavel__usuario=request.user,
        )
    perfil = get_object_or_404(pendente)
    with transaction.atomic():
        perfil.cadastro_pendente = False
        perfil.save(update_fields=["cadastro_pendente"])
        perfil.usuario.is_active = True
        perfil.usuario.is_staff = perfil.tipo == PerfilUsuario.Tipo.MENTORA
        perfil.usuario.save(update_fields=["is_active", "is_staff"])
    messages.success(
        request,
        f"Cadastro de {perfil.get_tipo_display().lower()} aprovado.",
    )
    return redirect("admin_alunas")


@mentor_required
def editar_aluna(request, user_id):
    aluna = get_object_or_404(_alunas_ativas(), pk=user_id)
    form = AlunaForm(
        request.POST or None,
        usuario=aluna,
        initial={
            "nome": aluna.get_full_name(),
            "email": aluna.email,
            "turma": aluna.perfil.turma_id,
        },
    )
    if request.method == "POST" and form.is_valid():
        nome = form.cleaned_data["nome"].strip().split(maxsplit=1)
        with transaction.atomic():
            aluna.first_name = nome[0]
            aluna.last_name = nome[1] if len(nome) > 1 else ""
            aluna.email = form.cleaned_data["email"]
            aluna.save(update_fields=["first_name", "last_name", "email"])
            aluna.perfil.turma = form.cleaned_data["turma"]
            aluna.perfil.save(update_fields=["turma"])
        messages.success(request, "Cadastro da aluna atualizado.")
        return redirect("admin_alunas")
    return render(
        request,
        "core/admin/editar_aluna.html",
        {"form": form, "aluna": aluna},
    )


@mentor_required
def turma_lista(request):
    turmas = Turma.objects.annotate(alunas_count=Count("perfis"))
    return render(request, "core/admin/turmas.html", {"turmas": turmas})


@mentor_required
def turma_nova(request):
    form = TurmaForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Turma cadastrada.")
        return redirect("turma_lista")
    return render(
        request,
        "core/admin/turma_form.html",
        {"form": form, "titulo": "Nova turma"},
    )


@mentor_required
def turma_editar(request, turma_id):
    turma = get_object_or_404(Turma, pk=turma_id)
    form = TurmaForm(request.POST or None, instance=turma)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Turma atualizada.")
        return redirect("turma_lista")
    return render(
        request,
        "core/admin/turma_form.html",
        {"form": form, "titulo": "Editar turma"},
    )


@mentor_required
@require_POST
def turma_remover(request, turma_id):
    turma = get_object_or_404(Turma, pk=turma_id)
    try:
        turma.delete()
    except ProtectedError:
        messages.error(
            request,
            "Não é possível remover uma turma que ainda tenha alunas vinculadas.",
        )
    else:
        messages.success(request, "Turma removida.")
    return redirect("turma_lista")


def _voltar_para_turma(turma, ancora=""):
    return redirect(f"{reverse('turma_detalhe', args=[turma.pk])}{ancora}")


def _erros_do_form(form):
    return " ".join(erro for erros in form.errors.values() for erro in erros)


@mentor_required
@require_GET
def turma_detalhe(request, turma_id):
    turma = get_object_or_404(Turma, pk=turma_id)
    return render(
        request,
        "core/admin/turma_detalhe.html",
        {
            "turma": turma,
            "alunas": alunas_da_turma(turma),
            "candidatas": alunas_para_adicionar(turma),
            "cronograma": cronograma_da_turma(turma),
        },
    )


@mentor_required
@require_POST
def turma_alunas_adicionar(request, turma_id):
    turma = get_object_or_404(Turma, pk=turma_id)
    ids = request.POST.getlist("alunas")
    if not ids or not all(valor.isdecimal() for valor in ids):
        messages.error(request, "Selecione ao menos uma aluna para adicionar.")
        return _voltar_para_turma(turma, "#alunas")
    alunas, invalidos = adicionar_alunas(turma, [int(valor) for valor in ids])
    if invalidos:
        messages.error(request, "Não foi possível adicionar: uma das alunas não está mais disponível.")
    else:
        messages.success(
            request,
            "Aluna adicionada à turma." if len(alunas) == 1 else f"{len(alunas)} alunas adicionadas à turma.",
        )
    return _voltar_para_turma(turma, "#alunas")


@mentor_required
@require_POST
def turma_aluna_remover(request, turma_id, user_id):
    turma = get_object_or_404(Turma, pk=turma_id)
    if remover_aluna_da_turma(turma, user_id):
        messages.success(request, "Aluna removida da turma.")
    else:
        messages.error(request, "Essa aluna não faz parte da turma.")
    return _voltar_para_turma(turma, "#alunas")


@mentor_required
@require_POST
def turma_liberar(request, turma_id):
    turma = get_object_or_404(Turma, pk=turma_id)
    form = LiberacaoForm(request.POST)
    if not form.is_valid():
        messages.error(request, _erros_do_form(form))
        return _voltar_para_turma(turma, "#cronograma")
    _, criada = Liberacao.objects.get_or_create(
        turma=turma,
        quiz=form.cleaned_data["quiz"],
        defaults={"data": form.cleaned_data["data"]},
    )
    if criada:
        messages.success(request, "Quiz liberado para a turma.")
    else:
        messages.error(request, "Esse quiz já está liberado para a turma. Altere a data na lista.")
    return _voltar_para_turma(turma, "#cronograma")


@mentor_required
@require_POST
def turma_liberacao_editar(request, turma_id, quiz_id):
    turma = get_object_or_404(Turma, pk=turma_id)
    liberacao = get_object_or_404(Liberacao, turma=turma, quiz_id=quiz_id)
    form = DataLiberacaoForm(request.POST)
    if form.is_valid():
        liberacao.data = form.cleaned_data["data"]
        liberacao.save(update_fields=["data"])
        messages.success(request, "Data de liberação atualizada.")
    else:
        messages.error(request, _erros_do_form(form))
    return _voltar_para_turma(turma, "#cronograma")


@mentor_required
@require_POST
def turma_liberacao_remover(request, turma_id, quiz_id):
    turma = get_object_or_404(Turma, pk=turma_id)
    liberacao = get_object_or_404(Liberacao, turma=turma, quiz_id=quiz_id)
    liberacao.delete()
    messages.success(request, "Liberação retirada: o quiz deixou de aparecer para a turma.")
    return _voltar_para_turma(turma, "#cronograma")


@mentor_required
@require_POST
def remover_aluna(request, user_id):
    aluna = get_object_or_404(_alunas_ativas(), pk=user_id)
    aluna.is_active = False
    aluna.save(update_fields=["is_active"])
    messages.success(request, "Acesso da aluna removido.")
    return redirect("admin_alunas")

@mentor_required
def admin_resultados(request):
    filtros = _filtros_resultados(request)
    if filtros is None:
        return HttpResponseBadRequest("Filtro de resultados inválido.")

    resultados = consultar_resultados_mentora(
        **filtros,
    )
    if request.GET.get("formato") == "csv":
        return _exportar_resultados_csv(resultados)

    acertos_gerais = sum(resultado["acertos"] for resultado in resultados)
    total_questoes_geral = sum(resultado["total"] for resultado in resultados)
    media_geral = (
        round(acertos_gerais / total_questoes_geral * 100)
        if total_questoes_geral
        else 0
    )

    alunas_queryset = _alunas_ativas()
    if filtros["turma_id"] == "sem-turma":
        alunas_queryset = alunas_queryset.filter(perfil__turma__isnull=True)
    elif filtros["turma_id"]:
        alunas_queryset = alunas_queryset.filter(perfil__turma_id=filtros["turma_id"])
    if filtros["aluna_id"]:
        alunas_queryset = alunas_queryset.filter(pk=filtros["aluna_id"])
    alunas = list(alunas_queryset.order_by("first_name", "email"))

    quizzes_queryset = (
        Quiz.objects.filter(perguntas__isnull=False)
        .select_related("fase")
        .distinct()
    )
    if filtros["fase_id"]:
        quizzes_queryset = quizzes_queryset.filter(fase_id=filtros["fase_id"])
    if filtros["quiz_id"]:
        quizzes_queryset = quizzes_queryset.filter(pk=filtros["quiz_id"])
    quizzes = list(quizzes_queryset)
    resumo_pendencias = resumo_pendencias_mentora(alunas, quizzes)

    return render(
        request,
        "core/admin/resultados.html",
        {
            "resultados": resultados,
            "media_geral": media_geral,
            "acertos_gerais": acertos_gerais,
            "total_questoes_geral": total_questoes_geral,
            "resumo_pendencias": resumo_pendencias,
            "fases": Fase.objects.all(),
            "quizzes": Quiz.objects.select_related("fase").all(),
            "alunas": alunas,
            "turmas": Turma.objects.all(),
            "filtros": {
                "fase": str(filtros["fase_id"] or ""),
                "quiz": str(filtros["quiz_id"] or ""),
                "aluna": str(filtros["aluna_id"] or ""),
                "turma": str(filtros["turma_id"] or ""),
            },
        },
    )


@mentor_required
def api_resultados(request):
    filtros = _filtros_resultados(request)
    if filtros is None:
        return HttpResponseBadRequest("Filtro de resultados inválido.")

    resultados = consultar_resultados_mentora(**filtros)
    for r in resultados:
        r["criada_em"] = r["criada_em"].isoformat()

    return JsonResponse({"resultados": resultados})


def _filtros_resultados(request):
    filtros = {
        "fase_id": request.GET.get("fase") or None,
        "quiz_id": request.GET.get("quiz") or None,
        "aluna_id": request.GET.get("aluna") or None,
        "turma_id": request.GET.get("turma") or None,
    }
    for campo, valor in filtros.items():
        if (
            valor
            and not (campo == "turma_id" and valor == "sem-turma")
            and not valor.isdecimal()
        ):
            return None
    return filtros


def _valor_csv_seguro(valor):
    valor = str(valor)
    valor_sem_espacos = valor.lstrip()
    if valor.startswith(("\t", "\r")) or valor_sem_espacos.startswith(
        ("=", "+", "-", "@")
    ):
        return "'" + valor
    return valor


def _exportar_resultados_csv(resultados):
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = 'attachment; filename="resultados-quix.csv"'
    response.write("\ufeff")
    writer = csv.writer(response, delimiter=";")
    writer.writerow(
        [
            "Turma",
            "Aluna",
            "E-mail",
            "Fase",
            "Quiz",
            "Acertos",
            "Questões",
            "Nota (%)",
            "Tentativas",
            "Data oficial",
        ]
    )
    for resultado in resultados:
        writer.writerow(
            [
                _valor_csv_seguro(resultado["turma_nome"]),
                _valor_csv_seguro(resultado["aluna_nome"]),
                _valor_csv_seguro(resultado["aluna_email"]),
                _valor_csv_seguro(
                    f'Fase {resultado["fase_numero"]} - {resultado["fase_nome"]}'
                ),
                _valor_csv_seguro(resultado["quiz_tipo_label"]),
                resultado["acertos"],
                resultado["total"],
                resultado["nota_percentual"],
                resultado["tentativas_total"],
                timezone.localtime(resultado["criada_em"]).strftime("%d/%m/%Y %H:%M"),
            ]
        )
    return response



@mentor_required
def fase_lista(request):
    fases = Fase.objects.prefetch_related("quizzes")
    return render(request, "core/admin/fases/lista.html", {"fases": fases})


@mentor_required
def fase_nova(request):
    if request.method == "POST":
        form = FaseForm(request.POST)
        if form.is_valid():
            form.save()
            return redirect("fase_lista")
    else:
        form = FaseForm()
    return render(request, "core/admin/fases/form.html", {"form": form, "titulo": "Nova fase"})


@mentor_required
def fase_detalhe(request, fase_id):
    fase = get_object_or_404(Fase.objects.prefetch_related("quizzes__perguntas"), pk=fase_id)
    return render(request, "core/admin/fases/detalhe.html", {"fase": fase})


@mentor_required
def fase_editar(request, fase_id):
    fase = get_object_or_404(Fase, pk=fase_id)
    if request.method == "POST":
        form = FaseForm(request.POST, instance=fase)
        if form.is_valid():
            form.save()
            return redirect("fase_detalhe", fase_id=fase.id)
    else:
        form = FaseForm(instance=fase)
    return render(request, "core/admin/fases/form.html", {"form": form, "fase": fase, "titulo": "Editar fase"})


@mentor_required
@require_POST
def fase_remover(request, fase_id):
    fase = get_object_or_404(Fase, pk=fase_id)
    fase.delete()  # os dois quizzes e as perguntas saem junto (on_delete=CASCADE)
    return redirect("fase_lista")



def _salvar_pergunta(form, quiz, pergunta=None):
    """Cria ou atualiza a pergunta e troca as alternativas pelas do formulário."""
    with transaction.atomic():
        if pergunta is None:
            pergunta = Pergunta(quiz=quiz, ordem=quiz.perguntas.count() + 1)
        pergunta.enunciado = form.cleaned_data["enunciado"]
        if form.cleaned_data.get("imagem"):
            pergunta.imagem = form.cleaned_data["imagem"]
        elif form.cleaned_data.get("remover_imagem"):
            pergunta.imagem = None
        pergunta.save()

        pergunta.alternativas.all().delete()
        Alternativa.objects.bulk_create(
            Alternativa(pergunta=pergunta, texto=texto, correta=correta)
            for texto, correta in form.alternativas()
        )
    return pergunta


@mentor_required
def quiz_editar(request, quiz_id):
    quiz = get_object_or_404(
        Quiz.objects.select_related("fase").prefetch_related("perguntas__alternativas"),
        pk=quiz_id,
    )
    if request.method == "POST":
        form = PerguntaForm(request.POST, request.FILES)
        if form.is_valid():
            _salvar_pergunta(form, quiz)
            messages.success(request, "Pergunta adicionada.")
            return redirect("quiz_editar", quiz_id=quiz.id)
    else:
        form = PerguntaForm()
    return render(request, "core/admin/quizzes/editar.html", {"quiz": quiz, "form": form})


@mentor_required
def pergunta_editar(request, pergunta_id):
    pergunta = get_object_or_404(
        Pergunta.objects.select_related("quiz__fase").prefetch_related("alternativas"),
        pk=pergunta_id,
    )
    if request.method == "POST":
        form = PerguntaForm(request.POST, request.FILES)
        if form.is_valid():
            _salvar_pergunta(form, pergunta.quiz, pergunta)
            messages.success(request, "Pergunta atualizada.")
            return redirect("quiz_editar", quiz_id=pergunta.quiz_id)
    else:
        form = PerguntaForm(initial=PerguntaForm.dados_iniciais(pergunta))
    return render(
        request,
        "core/admin/quizzes/pergunta_form.html",
        {"pergunta": pergunta, "quiz": pergunta.quiz, "form": form},
    )


@mentor_required
@require_POST
def pergunta_remover(request, pergunta_id):
    pergunta = get_object_or_404(Pergunta, pk=pergunta_id)
    quiz_id = pergunta.quiz_id
    pergunta.delete()  
    messages.success(request, "Pergunta removida.")
    return redirect("quiz_editar", quiz_id=quiz_id)


#area da aluna daqui pra baixo

@aluna_required
def fase_aluna(request, fase_id):
    fases = [item for item in fases_da_aluna(request.user) if item["fase"].id == fase_id]
    if not fases:
        raise Http404("Fase não encontrada.")
    return render(request, "core/aluna/fase.html", {"item": fases[0]})


def _quiz_da_aluna(request, quiz_id):
    return get_object_or_404(
        quizzes_visiveis(request.user)
        .select_related("fase")
        .prefetch_related("perguntas__alternativas"),
        pk=quiz_id,
    )


@aluna_required
def quiz_responder(request, quiz_id):
    quiz = _quiz_da_aluna(request, quiz_id)
    ja_respondeu = Tentativa.objects.filter(aluna=request.user, quiz=quiz).exists()
    return render(
        request,
        "core/aluna/responder.html",
        {"quiz": quiz, "perguntas": quiz.perguntas.all(), "ja_respondeu": ja_respondeu},
    )


@aluna_required
def api_tentativas(request, quiz_id):
    quiz = _quiz_da_aluna(request, quiz_id)
    eh_json = request.content_type == "application/json"

    if request.method == "GET":
        tentativas = Tentativa.objects.filter(aluna=request.user, quiz=quiz)
        return JsonResponse(
            {
                "tentativas": [
                    {
                        "id": t.id,
                        "acertos": t.acertos,
                        "total": t.total,
                        "nota_percentual": nota_percentual(t),
                        "oficial": t.oficial,
                        "criada_em": t.criada_em.isoformat(),
                    }
                    for t in tentativas
                ]
            }
        )
    if request.method != "POST":
        return JsonResponse({"error": "method_not_allowed"}, status=405)

    try:
        if eh_json:
            dados = json.loads(request.body).get("respostas", {})
            respostas = {int(p): int(a) for p, a in dados.items()}
        else:
            respostas = {
                int(campo.removeprefix("pergunta_")): int(valor)
                for campo, valor in request.POST.items()
                if campo.startswith("pergunta_") and valor.isdigit()
            }
        tentativa = registrar_tentativa(request.user, quiz, respostas)
    except (json.JSONDecodeError, AttributeError, TypeError, ValueError) as erro:
        mensagem = str(erro) if isinstance(erro, RespostasInvalidas) else "Respostas inválidas."
        if eh_json:
            return JsonResponse({"error": "respostas_invalidas", "detalhe": mensagem}, status=400)
        messages.error(request, mensagem)
        return redirect("quiz_responder", quiz_id=quiz.id)

    if eh_json:
        return JsonResponse(
            {
                "id": tentativa.id,
                "acertos": tentativa.acertos,
                "total": tentativa.total,
                "nota_percentual": nota_percentual(tentativa),
                "oficial": tentativa.oficial,
            },
            status=201,
        )
    return redirect(f"{reverse('quiz_resultado', args=[quiz.id])}?tentativa={tentativa.id}")


@aluna_required
def quiz_resultado(request, quiz_id):
    quiz = _quiz_da_aluna(request, quiz_id)
    tentativas = Tentativa.objects.filter(aluna=request.user, quiz=quiz)
    tentativa_id = request.GET.get("tentativa")
    tentativa = (
        get_object_or_404(tentativas, pk=tentativa_id)
        if tentativa_id and tentativa_id.isdigit()
        else tentativas.first()
    )
    if tentativa is None:
        return redirect("quiz_responder", quiz_id=quiz.id)

    escolhidas = {r.pergunta_id: r.alternativa_id for r in tentativa.respostas.all()}
    correcao = [
        {
            "pergunta": pergunta,
            "escolhida_id": escolhidas.get(pergunta.id),
            "acertou": any(
                a.correta and a.id == escolhidas.get(pergunta.id) for a in pergunta.alternativas.all()
            ),
        }
        for pergunta in quiz.perguntas.all()
    ]
    oficial = tentativas.filter(oficial=True).first()
    return render(
        request,
        "core/aluna/resultado.html",
        {
            "quiz": quiz,
            "tentativa": tentativa,
            "nota": nota_percentual(tentativa),
            "oficial": oficial,
            "nota_oficial": nota_percentual(oficial),
            "total_tentativas": tentativas.count(),
            "correcao": correcao,
        },
    )