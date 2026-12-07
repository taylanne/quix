from django.conf import settings
from django.conf.urls.static import static
from django.contrib.auth import views as auth_views
from django.urls import path, reverse_lazy

from core import api_turmas, views
from core.admin_site import site

urlpatterns = [
    path("django-admin/", site.urls),
    path("login", views.login_page, name="login"),
    path("cadastro", views.cadastro, name="cadastro"),
    path(
        "senha/esquecida",
        auth_views.PasswordResetView.as_view(
            template_name="auth/password_reset_form.html",
            email_template_name="auth/password_reset_email.html",
            subject_template_name="auth/password_reset_subject.txt",
            success_url=reverse_lazy("password_reset_done"),
        ),
        name="password_reset",
    ),
    path(
        "senha/enviada",
        auth_views.PasswordResetDoneView.as_view(
            template_name="auth/password_reset_done.html",
        ),
        name="password_reset_done",
    ),
    path(
        "senha/redefinir/<uidb64>/<token>",
        auth_views.PasswordResetConfirmView.as_view(
            template_name="auth/password_reset_confirm.html",
            success_url=reverse_lazy("password_reset_complete"),
        ),
        name="password_reset_confirm",
    ),
    path(
        "senha/alterada",
        auth_views.PasswordResetCompleteView.as_view(
            template_name="auth/password_reset_complete.html",
        ),
        name="password_reset_complete",
    ),
    path("api/auth/google", views.google_login, name="google_login"),
    path("api/auth/logout", views.logout_view, name="logout"),
    path("api/me", views.api_me, name="api_me"),
    path("perfil", views.profile, name="perfil"),
    path("aluna", views.aluna_dashboard, name="aluna_dashboard"),
    path("admin", views.admin_alunas, name="admin_home"),
    path("admin/alunas", views.admin_alunas, name="admin_alunas"),
    path(
        "admin/cadastros/<int:user_id>/aprovar",
        views.aprovar_cadastro,
        name="aprovar_cadastro",
    ),
    path("admin/alunas/<int:user_id>/editar", views.editar_aluna, name="editar_aluna"),
    path("admin/alunas/<int:user_id>/remover", views.remover_aluna, name="remover_aluna"),
    path("admin/turmas", views.turma_lista, name="turma_lista"),
    path("admin/turmas/nova", views.turma_nova, name="turma_nova"),
    path("admin/turmas/<int:turma_id>", views.turma_detalhe, name="turma_detalhe"),
    path("admin/turmas/<int:turma_id>/editar", views.turma_editar, name="turma_editar"),
    path("admin/turmas/<int:turma_id>/remover", views.turma_remover, name="turma_remover"),
    path(
        "admin/turmas/<int:turma_id>/alunas",
        views.turma_alunas_adicionar,
        name="turma_alunas_adicionar",
    ),
    path(
        "admin/turmas/<int:turma_id>/alunas/<int:user_id>/remover",
        views.turma_aluna_remover,
        name="turma_aluna_remover",
    ),
    path("admin/turmas/<int:turma_id>/liberacoes", views.turma_liberar, name="turma_liberar"),
    path(
        "admin/turmas/<int:turma_id>/liberacoes/<int:quiz_id>/editar",
        views.turma_liberacao_editar,
        name="turma_liberacao_editar",
    ),
    path(
        "admin/turmas/<int:turma_id>/liberacoes/<int:quiz_id>/remover",
        views.turma_liberacao_remover,
        name="turma_liberacao_remover",
    ),
    path("api/turmas", api_turmas.api_turmas, name="api_turmas"),
    path("api/turmas/<int:turma_id>", api_turmas.api_turma, name="api_turma"),
    path("api/turmas/<int:turma_id>/alunas", api_turmas.api_turma_alunas, name="api_turma_alunas"),
    path(
        "api/turmas/<int:turma_id>/alunas/<int:aluna_id>",
        api_turmas.api_turma_aluna,
        name="api_turma_aluna",
    ),
    path(
        "api/turmas/<int:turma_id>/liberacoes",
        api_turmas.api_turma_liberacoes,
        name="api_turma_liberacoes",
    ),
    path(
        "api/turmas/<int:turma_id>/liberacoes/<int:quiz_id>",
        api_turmas.api_turma_liberacao,
        name="api_turma_liberacao",
    ),
    path("aluna", views.aluna_dashboard, name="aluna_dashboard"),
    path("historico", views.aluna_historico, name="historico"),
    path("admin/resultados", views.admin_resultados, name="admin_resultados"),
    path("admin/fases", views.fase_lista, name="fase_lista"),
    path("admin/fases/nova", views.fase_nova, name="fase_nova"),
    path("admin/fases/<int:fase_id>", views.fase_detalhe, name="fase_detalhe"),
    path("admin/fases/<int:fase_id>/editar", views.fase_editar, name="fase_editar"),
    path("admin/fases/<int:fase_id>/remover", views.fase_remover, name="fase_remover"),
    path("admin/quizzes/<int:quiz_id>/editar", views.quiz_editar, name="quiz_editar"),
    path("admin/perguntas/<int:pergunta_id>/editar", views.pergunta_editar, name="pergunta_editar"),
    path("admin/perguntas/<int:pergunta_id>/remover", views.pergunta_remover, name="pergunta_remover"),
    path("api/resultados", views.api_resultados, name="api_resultados"),
    path("fases/<int:fase_id>", views.fase_aluna, name="fase_aluna"),
    path("quiz/<int:quiz_id>", views.quiz_responder, name="quiz_responder"),
    path("quiz/<int:quiz_id>/resultado", views.quiz_resultado, name="quiz_resultado"),
    path("api/quizzes/<int:quiz_id>/tentativas", views.api_tentativas, name="api_tentativas"),
    path("", views.home, name="home"),
]

# Em desenvolvimento, o próprio Django serve as imagens enviadas nas perguntas
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)