from django.conf import settings
from django.conf.urls.static import static
from django.urls import path

from core import views
from core.admin_site import site

urlpatterns = [
    path("django-admin/", site.urls),
    path("login", views.login_page, name="login"),
    path("api/auth/google", views.google_login, name="google_login"),
    path("api/auth/logout", views.logout_view, name="logout"),
    path("api/me", views.api_me, name="api_me"),
    path("perfil", views.profile, name="perfil"),
    path("aluna", views.aluna_dashboard, name="aluna_dashboard"),
    path("admin", views.admin_alunas, name="admin_home"),
    path("admin/alunas", views.admin_alunas, name="admin_alunas"),
    path("admin/alunas/<int:user_id>/editar", views.editar_aluna, name="editar_aluna"),
    path("admin/alunas/<int:user_id>/remover", views.remover_aluna, name="remover_aluna"),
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