import json

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import authenticate, get_user_model, login, logout
from django.db import transaction
from django.db.models import Q
from django.http import Http404, HttpResponseForbidden, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.text import slugify
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_POST
from google.auth.exceptions import GoogleAuthError

from .access import get_or_create_profile, is_developer, is_mentor
from .authentication import verify_google_credential
from .decorators import aluna_required, developer_required, mentor_required
from .forms import AlunaForm, LocalLoginForm, FaseForm, PerguntaForm
from .models import Alternativa, Fase, PerfilUsuario, Pergunta, Quiz, Tentativa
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

    return render(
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
    if not settings.QUIX_DEVELOPER_EMAILS:
        return JsonResponse({"error": "developer_access_not_configured"}, status=503)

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
    if (
        not isinstance(email, str)
        or claims.get("email_verified") is not True
        or email.casefold() not in settings.QUIX_DEVELOPER_EMAILS
    ):
        return JsonResponse({"error": "developer_access_required"}, status=403)

    matches = list(User.objects.filter(email__iexact=email).order_by("pk")[:2])
    if len(matches) != 1 or not matches[0].is_active:
        return JsonResponse({"error": "account_not_registered"}, status=403)

    user = matches[0]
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
    return render(request, "core/perfil.html", {"perfil": perfil})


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
    return User.objects.filter(
        perfil__tipo=PerfilUsuario.Tipo.ALUNA,
        is_active=True,
        is_staff=False,
        is_superuser=False,
    )


def _username_for_email(email):
    base = slugify(email)[:130] or "aluna"
    username = base
    suffix = 2
    while User.objects.filter(username__iexact=username).exists():
        username = f"{base}-{suffix}"
        suffix += 1
    return username


@mentor_required
def admin_alunas(request):
    form = AlunaForm(request.POST or None)
    if request.method == "POST":
        if form.is_valid():
            nome = form.cleaned_data["nome"].strip()
            nomes = nome.split(maxsplit=1)
            with transaction.atomic():
                user = User.objects.create_user(
                    username=_username_for_email(form.cleaned_data["email"]),
                    email=form.cleaned_data["email"],
                    first_name=nomes[0],
                    last_name=nomes[1] if len(nomes) > 1 else "",
                    password=None,
                )
                PerfilUsuario.objects.filter(usuario=user).update(
                    tipo=PerfilUsuario.Tipo.ALUNA
                )
            messages.success(request, "Aluna cadastrada com sucesso.")
            return redirect("admin_alunas")

    consulta = request.GET.get("q", "").strip()
    alunas = _alunas_ativas()
    if consulta:
        alunas = alunas.filter(
            Q(first_name__icontains=consulta)
            | Q(last_name__icontains=consulta)
            | Q(email__icontains=consulta)
        )
    return render(
        request,
        "core/admin/alunas.html",
        {"form": form, "alunas": alunas, "consulta": consulta},
    )


@mentor_required
def editar_aluna(request, user_id):
    aluna = get_object_or_404(_alunas_ativas(), pk=user_id)
    form = AlunaForm(
        request.POST or None,
        usuario=aluna,
        initial={
            "nome": aluna.get_full_name(),
            "email": aluna.email,
        },
    )
    if request.method == "POST" and form.is_valid():
        nome = form.cleaned_data["nome"].strip().split(maxsplit=1)
        aluna.first_name = nome[0]
        aluna.last_name = nome[1] if len(nome) > 1 else ""
        aluna.email = form.cleaned_data["email"]
        aluna.save(update_fields=["first_name", "last_name", "email"])
        messages.success(request, "Cadastro da aluna atualizado.")
        return redirect("admin_alunas")
    return render(
        request,
        "core/admin/editar_aluna.html",
        {"form": form, "aluna": aluna},
    )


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
    fase_id = request.GET.get("fase") or None
    quiz_id = request.GET.get("quiz") or None
    aluna_id = request.GET.get("aluna") or None

    resultados = consultar_resultados_mentora(
        fase_id=fase_id,
        quiz_id=quiz_id,
        aluna_id=aluna_id,
    )

    media_geral = (
        round(sum(r["nota_percentual"] for r in resultados) / len(resultados))
        if resultados
        else 0
    )

    return render(
        request,
        "core/admin/resultados.html",
        {
            "resultados": resultados,
            "media_geral": media_geral,
            "fases": Fase.objects.all(),
            "quizzes": Quiz.objects.select_related("fase").all(),
            "alunas": _alunas_ativas().order_by("first_name", "email"),
            "filtros": {
                "fase": str(fase_id or ""),
                "quiz": str(quiz_id or ""),
                "aluna": str(aluna_id or ""),
            },
        },
    )


@mentor_required
def api_resultados(request):
    fase_id = request.GET.get("fase") or None
    quiz_id = request.GET.get("quiz") or None
    aluna_id = request.GET.get("aluna") or None

    resultados = consultar_resultados_mentora(
        fase_id=fase_id,
        quiz_id=quiz_id,
        aluna_id=aluna_id,
    )
    for r in resultados:
        r["criada_em"] = r["criada_em"].isoformat()

    return JsonResponse({"resultados": resultados})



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