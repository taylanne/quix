import json
import re
from datetime import datetime, timedelta, timezone as dt_timezone
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.management import call_command, CommandError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from google.auth.exceptions import GoogleAuthError
from PIL import Image

from .models import Alternativa, Fase, Liberacao, PerfilUsuario, Pergunta, Tentativa, Turma
from .quiz_aluna import quizzes_visiveis

User = get_user_model()


@override_settings(
    GOOGLE_OAUTH_CLIENT_ID="google-client-id",
    QUIX_DEVELOPER_EMAILS=("dev@example.org", "mentor@example.org", "student@example.org"),
)
class AuthenticationTests(TestCase):
    def create_user(self, email, role=PerfilUsuario.Tipo.ALUNA, **kwargs):
        user = User.objects.create_user(
            username=email,
            email=email,
            password="not-used-for-login",
            **kwargs,
        )
        user.perfil.tipo = role
        user.perfil.save(update_fields=["tipo"])
        return user

    def test_login_page_allows_google_sign_in_popups(self):
        response = self.client.get(reverse("login"))

        self.assertEqual(
            response.headers["Cross-Origin-Opener-Policy"],
            "same-origin-allow-popups",
        )
        self.assertEqual(
            response.headers["Referrer-Policy"],
            "strict-origin-when-cross-origin",
        )

    @patch("core.views.verify_google_credential")
    def test_google_login_requires_verified_allowlisted_registered_user(self, verify):
        user = self.create_user("dev@example.org", first_name="Dev")
        verify.return_value = {
            "email": user.email,
            "email_verified": True,
            "sub": "google-user-id",
        }

        response = self.client.post(
            reverse("google_login"),
            data={"credential": "valid-token"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["redirect_url"], "/aluna")
        self.assertEqual(int(self.client.session["_auth_user_id"]), user.pk)

    @patch("core.views.verify_google_credential")
    def test_mentor_login_redirects_to_student_management(self, verify):
        user = self.create_user(
            "mentor@example.org",
            role=PerfilUsuario.Tipo.MENTORA,
        )
        verify.return_value = {"email": user.email, "email_verified": True}

        response = self.client.post(
            reverse("google_login"),
            data=json.dumps({"credential": "valid-token"}),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["redirect_url"], "/admin/alunas")

    @patch("core.views.verify_google_credential")
    def test_google_login_requires_csrf_protection(self, verify):
        self.create_user("dev@example.org")
        verify.return_value = {
            "email": "dev@example.org",
            "email_verified": True,
        }
        client = Client(enforce_csrf_checks=True)

        denied = client.post(
            reverse("google_login"),
            data=json.dumps({"credential": "valid-token"}),
            content_type="application/json",
        )
        self.assertEqual(denied.status_code, 403)

        client.get(reverse("login"))
        csrf_token = client.cookies["csrftoken"].value
        accepted = client.post(
            reverse("google_login"),
            data=json.dumps({"credential": "valid-token"}),
            content_type="application/json",
            HTTP_X_CSRFTOKEN=csrf_token,
        )
        self.assertEqual(accepted.status_code, 200)

    @patch("core.views.verify_google_credential")
    def test_google_login_rejects_unverified_email(self, verify):
        self.create_user("dev@example.org")
        verify.return_value = {
            "email": "dev@example.org",
            "email_verified": False,
        }

        response = self.client.post(
            reverse("google_login"),
            data={"credential": "valid-token"},
        )

        self.assertEqual(response.status_code, 403)

    @patch("core.views.verify_google_credential")
    def test_google_login_rejects_email_outside_developer_allowlist(self, verify):
        verify.return_value = {
            "email": "outsider@example.org",
            "email_verified": True,
        }

        response = self.client.post(
            reverse("google_login"),
            data={"credential": "valid-token"},
        )

        self.assertEqual(response.status_code, 403)

    @patch("core.views.verify_google_credential")
    def test_google_login_rejects_unregistered_email(self, verify):
        verify.return_value = {
            "email": "dev@example.org",
            "email_verified": True,
        }

        response = self.client.post(
            reverse("google_login"),
            data={"credential": "valid-token"},
        )

        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()["error"], "account_not_registered")

    @override_settings(QUIX_DEVELOPER_EMAILS=())
    @patch("core.views.verify_google_credential")
    def test_approved_student_can_sign_in_with_google_without_developer_allowlist(self, verify):
        user = self.create_user("approved@example.org")
        user.perfil.cadastro_pendente = False
        user.perfil.save(update_fields=["cadastro_pendente"])
        verify.return_value = {
            "email": user.email,
            "email_verified": True,
            "sub": "approved-student",
        }

        response = self.client.post(
            reverse("google_login"),
            data={"credential": "valid-token"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["redirect_url"], "/aluna")

    @patch("core.views.verify_google_credential", return_value=None)
    def test_google_login_rejects_invalid_token(self, verify):
        response = self.client.post(
            reverse("google_login"),
            data={"credential": "invalid-token"},
        )

        self.assertEqual(response.status_code, 401)

    @override_settings(QUIX_DEVELOPER_EMAILS=())
    @patch(
        "core.views.verify_google_credential",
        return_value={"email": "outside@example.org", "email_verified": True},
    )
    def test_google_login_rejects_unapproved_account_without_allowlist(self, verify):
        response = self.client.post(
            reverse("google_login"),
            data={"credential": "token"},
        )

        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()["error"], "developer_access_required")

    @override_settings(GOOGLE_OAUTH_CLIENT_ID="")
    def test_google_login_is_disabled_without_client_id(self):
        response = self.client.post(
            reverse("google_login"),
            data={"credential": "token"},
        )

        self.assertEqual(response.status_code, 503)

    @patch(
        "core.views.verify_google_credential",
        side_effect=GoogleAuthError("Google token verification is unavailable"),
    )
    def test_google_provider_errors_return_service_unavailable(self, verify):
        response = self.client.post(
            reverse("google_login"),
            data={"credential": "token"},
        )

        self.assertEqual(response.status_code, 503)
        self.assertEqual(
            response.json()["error"],
            "google_verification_unavailable",
        )

    def test_me_and_profile_require_a_signed_in_developer(self):
        user = self.create_user("dev@example.org", first_name="Dev")
        self.client.force_login(user)

        response = self.client.get(reverse("api_me"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["email"], user.email)
        self.assertEqual(response.json()["role"], PerfilUsuario.Tipo.ALUNA)
        response = self.client.get(reverse("perfil"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Voltar")

    def test_me_returns_unauthorized_json_without_a_session(self):
        response = self.client.get(reverse("api_me"))

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["error"], "authentication_required")

    def test_session_for_non_developer_is_blocked(self):
        user = self.create_user("outsider@example.org")
        self.client.force_login(user)

        response = self.client.get(reverse("perfil"))

        self.assertRedirects(response, reverse("login"))
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_logout_requires_post_and_ends_the_session(self):
        user = self.create_user("dev@example.org")
        self.client.force_login(user)

        response = self.client.post(
            reverse("logout"),
            HTTP_ACCEPT="application/json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["success"])
        self.assertNotIn("_auth_user_id", self.client.session)


@override_settings(
    QUIX_LOCAL_PASSWORD_LOGIN=True,
    QUIX_DEVELOPER_EMAILS=("jessica@teste.com.br",),
)
class LocalPasswordLoginTests(TestCase):
    def test_local_developer_can_sign_in_with_email_and_password(self):
        user = User.objects.get(email="jessica@teste.com.br")
        self.assertTrue(user.is_superuser)
        self.assertTrue(user.check_password("teste123@"))

        response = self.client.post(
            reverse("login"),
            {"email": "JESSICA@teste.com.br", "password": "teste123@"},
        )

        self.assertRedirects(response, reverse("admin_alunas"))
        self.assertEqual(self.client.get(reverse("admin_alunas")).status_code, 200)

    def test_local_sign_in_rejects_an_incorrect_password(self):
        response = self.client.post(
            reverse("login"),
            {"email": "jessica@teste.com.br", "password": "wrong-password"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "E-mail ou senha inválidos.")
        self.assertNotIn("_auth_user_id", self.client.session)

    @override_settings(QUIX_LOCAL_PASSWORD_LOGIN=False)
    def test_local_password_sign_in_is_disabled_outside_local_mode(self):
        response = self.client.post(
            reverse("login"),
            {"email": "jessica@teste.com.br", "password": "teste123@"},
        )

        self.assertEqual(response.status_code, 403)


@override_settings(
    QUIX_LOCAL_PASSWORD_LOGIN=True,
    QUIX_ADMIN_APPROVER_EMAIL="jessica@teste.com.br",
    QUIX_DEVELOPER_EMAILS=("mentor@example.org", "jessica@teste.com.br"),
)
class PublicAccountFlowTests(TestCase):
    def create_reviewer(self, email="mentor@example.org"):
        reviewer = User.objects.create_user(
            username=email,
            email=email,
            password="reviewer-password",
            is_staff=True,
            first_name="Mentora",
            last_name="Exemplo",
        )
        reviewer.perfil.tipo = PerfilUsuario.Tipo.MENTORA
        reviewer.perfil.cadastro_pendente = False
        reviewer.perfil.save(update_fields=["tipo", "cadastro_pendente"])
        return reviewer

    def create_admin_approver(self):
        admin, _ = User.objects.get_or_create(
            username="jessica@teste.com.br",
            defaults={
                "email": "jessica@teste.com.br",
                "first_name": "Jessica",
                "last_name": "Administradora",
                "is_active": True,
                "is_staff": True,
                "is_superuser": True,
            },
        )
        admin.email = "jessica@teste.com.br"
        admin.first_name = "Jessica"
        admin.last_name = "Administradora"
        admin.is_active = True
        admin.is_staff = True
        admin.is_superuser = True
        admin.set_password("admin-password")
        admin.save()
        admin.perfil.tipo = PerfilUsuario.Tipo.MENTORA
        admin.perfil.save(update_fields=["tipo"])
        return admin

    def test_login_shows_project_colors_and_authentication_links(self):
        response = self.client.get(reverse("login"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "#0BB4AA")
        if response.context["login_enabled"]:
            self.assertContains(response, 'data-text="signin_with"')
        else:
            self.assertContains(response, "Entrar com sua conta Google")
        self.assertContains(response, reverse("password_reset"))
        self.assertContains(response, reverse("cadastro"))

    def test_public_header_has_one_login_action(self):
        response = self.client.get(reverse("home"))

        self.assertContains(response, "Entrar")
        self.assertNotContains(response, "Acesso da equipe")

    def test_signup_asks_for_registration_type(self):
        response = self.client.get(reverse("cadastro"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Tipo de cadastro")
        self.assertContains(response, ">Aluna</span>")
        self.assertContains(response, ">Mentora</span>")
        self.assertContains(response, "Solicitações de mentora são analisadas")
        page = response.content.decode()
        self.assertLess(page.index("Tipo de cadastro"), page.index("Mentora responsável"))
        self.assertLess(page.index("Mentora responsável"), page.index("Nome completo"))

    def test_mentor_options_show_names_without_emails(self):
        reviewer = self.create_reviewer()
        response = self.client.get(reverse("cadastro"))
        options = " ".join(
            re.findall(r"<option\b[^>]*>.*?</option>", response.content.decode(), re.S)
        )

        self.assertIn(reviewer.get_full_name(), options)
        self.assertNotIn(reviewer.email, options)

    def test_signup_is_blocked_until_mentor_approval(self):
        reviewer = self.create_reviewer()
        data = {
            "nome": "Ana Souza",
            "email": "ana.souza@example.org",
            "tipo_solicitado": PerfilUsuario.Tipo.ALUNA,
            "mentora_responsavel": str(reviewer.perfil.pk),
            "password": "Violeta!Cometa482",
            "password_confirmation": "Violeta!Cometa482",
        }
        response = self.client.post(reverse("cadastro"), data)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Solicitação enviada")
        self.assertContains(response, reviewer.get_full_name())

        student = User.objects.get(email="ana.souza@example.org")
        self.assertFalse(student.is_active)
        self.assertTrue(student.perfil.cadastro_pendente)
        self.assertEqual(
            student.perfil.mentora_responsavel_id,
            reviewer.perfil.pk,
        )
        self.assertEqual(
            self.client.post(
                reverse("login"),
                {"email": student.email, "password": data["password"]},
            ).status_code,
            200,
        )
        self.assertNotIn("_auth_user_id", self.client.session)

        other_reviewer = self.create_reviewer("other@example.org")
        self.client.force_login(other_reviewer)
        self.assertNotContains(
            self.client.get(reverse("admin_alunas")),
            student.email,
        )
        self.assertEqual(
            self.client.post(
                reverse("aprovar_cadastro", args=[student.pk])
            ).status_code,
            404,
        )

        self.client.force_login(reviewer)
        self.assertContains(self.client.get(reverse("admin_alunas")), student.email)

        response = self.client.post(reverse("aprovar_cadastro", args=[student.pk]))
        self.assertRedirects(response, reverse("admin_alunas"))
        student.refresh_from_db()
        self.assertTrue(student.is_active)
        self.assertFalse(student.perfil.cadastro_pendente)

        self.client.logout()
        response = self.client.post(
            reverse("login"),
            {"email": student.email, "password": data["password"]},
        )
        self.assertRedirects(response, reverse("aluna_dashboard"))

    def test_student_signup_requires_a_selected_mentor(self):
        self.create_reviewer()
        response = self.client.post(
            reverse("cadastro"),
            {
                "nome": "Ana Souza",
                "email": "ana.souza@example.org",
                "tipo_solicitado": PerfilUsuario.Tipo.ALUNA,
                "password": "Violeta!Cometa482",
                "password_confirmation": "Violeta!Cometa482",
            },
        )

        self.assertContains(
            response,
            "Selecione uma mentora para receber sua solicitação.",
        )
        self.assertFalse(User.objects.filter(email="ana.souza@example.org").exists())

    def test_signup_rejects_mismatched_passwords(self):
        reviewer = self.create_reviewer()
        response = self.client.post(
            reverse("cadastro"),
            {
                "nome": "Ana Souza",
                "email": "ana.souza@example.org",
                "tipo_solicitado": PerfilUsuario.Tipo.ALUNA,
                "mentora_responsavel": str(reviewer.perfil.pk),
                "password": "Violeta!Cometa482",
                "password_confirmation": "OutraSenha!927",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "As senhas não coincidem.")
        self.assertFalse(User.objects.filter(email="ana.souza@example.org").exists())

    def test_mentor_signup_requires_approval_before_mentor_access(self):
        reviewer = self.create_reviewer()
        admin = self.create_admin_approver()
        response = self.client.post(
            reverse("cadastro"),
            {
                "nome": "Beatriz Mentora",
                "email": "beatriz.mentora@example.org",
                "tipo_solicitado": PerfilUsuario.Tipo.MENTORA,
                "password": "Mentora!Estrela854",
                "password_confirmation": "Mentora!Estrela854",
            },
        )

        self.assertContains(response, "Solicitação enviada")
        self.assertContains(response, "Jessica Administradora")
        mentor_request = User.objects.get(email="beatriz.mentora@example.org")
        self.assertFalse(mentor_request.is_active)
        self.assertFalse(mentor_request.is_staff)
        self.assertEqual(mentor_request.perfil.tipo, PerfilUsuario.Tipo.MENTORA)
        self.assertTrue(mentor_request.perfil.cadastro_pendente)
        self.assertEqual(mentor_request.perfil.mentora_responsavel, admin.perfil)

        self.client.force_login(reviewer)

        response = self.client.get(reverse("admin_alunas"))
        self.assertNotContains(response, mentor_request.email)
        response = self.client.post(
            reverse("aprovar_cadastro", args=[mentor_request.pk])
        )
        self.assertEqual(response.status_code, 404)

        self.client.force_login(admin)
        response = self.client.get(reverse("admin_alunas"))
        self.assertContains(response, mentor_request.email)
        response = self.client.post(
            reverse("aprovar_cadastro", args=[mentor_request.pk])
        )
        self.assertRedirects(response, reverse("admin_alunas"))

        mentor_request.refresh_from_db()
        self.assertTrue(mentor_request.is_active)
        self.assertTrue(mentor_request.is_staff)
        self.assertFalse(mentor_request.perfil.cadastro_pendente)

        self.client.logout()
        response = self.client.post(
            reverse("login"),
            {
                "email": mentor_request.email,
                "password": "Mentora!Estrela854",
            },
        )
        self.assertRedirects(response, reverse("admin_alunas"))

    @override_settings(QUIX_ADMIN_APPROVER_EMAIL="missing-admin@example.org")
    def test_mentor_signup_requires_the_configured_admin_account(self):
        response = self.client.post(
            reverse("cadastro"),
            {
                "nome": "Beatriz Mentora",
                "email": "beatriz.mentora@example.org",
                "tipo_solicitado": PerfilUsuario.Tipo.MENTORA,
                "password": "Mentora!Estrela854",
                "password_confirmation": "Mentora!Estrela854",
            },
        )

        self.assertContains(
            response,
            "a conta administradora responsável não está configurada.",
        )
        self.assertFalse(User.objects.filter(email="beatriz.mentora@example.org").exists())

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
    def test_password_reset_sends_a_working_reset_link(self):
        user = User.objects.create_user(
            username="recover@example.org",
            email="recover@example.org",
            password="Original!Password72",
        )
        user.perfil.cadastro_pendente = False
        user.perfil.save(update_fields=["cadastro_pendente"])

        response = self.client.post(
            reverse("password_reset"),
            {"email": user.email},
        )

        self.assertRedirects(response, reverse("password_reset_done"))
        self.assertEqual(len(mail.outbox), 1)
        reset_url = re.search(r"http://testserver(?P<url>/senha/redefinir/\S+)", mail.outbox[0].body)
        self.assertIsNotNone(reset_url)

        response = self.client.get(reset_url.group("url"))
        self.assertEqual(response.status_code, 302)
        reset_form_url = response["Location"]
        response = self.client.get(reset_form_url)
        self.assertContains(response, "Crie uma nova senha")
        response = self.client.post(
            reset_form_url,
            {
                "new_password1": "Tundra!Rocket587",
                "new_password2": "Tundra!Rocket587",
            },
        )

        self.assertRedirects(response, reverse("password_reset_complete"))
        user.refresh_from_db()
        self.assertTrue(user.check_password("Tundra!Rocket587"))


@override_settings(QUIX_DEVELOPER_EMAILS=("mentor@example.org", "student@example.org"))
class StudentAdministrationTests(TestCase):
    def create_user(self, email, role, **kwargs):
        user = User.objects.create_user(
            username=email,
            email=email,
            password="not-used-for-login",
            **kwargs,
        )
        user.perfil.tipo = role
        user.perfil.save(update_fields=["tipo"])
        return user

    def test_student_cannot_access_mentor_pages_or_django_admin(self):
        student = self.create_user("student@example.org", PerfilUsuario.Tipo.ALUNA)
        self.client.force_login(student)

        self.assertEqual(self.client.get(reverse("admin_alunas")).status_code, 403)
        self.assertEqual(self.client.get(reverse("turma_lista")).status_code, 403)
        self.assertEqual(self.client.get("/django-admin/").status_code, 302)

    def test_student_home_redirects_to_student_dashboard(self):
        student = self.create_user("student@example.org", PerfilUsuario.Tipo.ALUNA)
        self.client.force_login(student)

        self.assertRedirects(self.client.get(reverse("home")), reverse("aluna_dashboard"))
        self.assertEqual(self.client.get(reverse("aluna_dashboard")).status_code, 200)

    def test_admin_alunas_uses_signup_requests_instead_of_direct_registration(self):
        mentor = self.create_user(
            "mentor@example.org",
            PerfilUsuario.Tipo.MENTORA,
            is_staff=True,
        )
        self.client.force_login(mentor)

        response = self.client.get(reverse("admin_alunas"))
        self.assertNotContains(response, "Cadastrar aluna")
        response = self.client.post(
            reverse("admin_alunas"),
            {"nome": "Ana Souza", "email": "ana@example.org"},
        )

        self.assertEqual(response.status_code, 405)
        self.assertFalse(User.objects.filter(email="ana@example.org").exists())

    def test_mentor_can_create_a_turma_and_assign_it_to_a_student(self):
        mentor = self.create_user(
            "mentor@example.org",
            PerfilUsuario.Tipo.MENTORA,
            is_staff=True,
        )
        student = self.create_user(
            "ana@example.org",
            PerfilUsuario.Tipo.ALUNA,
            first_name="Ana",
            last_name="Souza",
        )
        self.client.force_login(mentor)

        response = self.client.post(
            reverse("turma_nova"),
            {"nome": "Turma Azul"},
        )
        self.assertRedirects(response, reverse("turma_lista"))
        turma = Turma.objects.get(nome="Turma Azul")
        self.assertContains(self.client.get(reverse("turma_lista")), "Turma Azul")

        response = self.client.post(
            reverse("turma_editar", args=[turma.pk]),
            {"nome": "Turma Verde"},
        )
        self.assertRedirects(response, reverse("turma_lista"))
        turma.refresh_from_db()
        self.assertEqual(turma.nome, "Turma Verde")

        response = self.client.post(
            reverse("editar_aluna", args=[student.pk]),
            {
                "nome": "Ana Souza",
                "email": "ana@example.org",
                "turma": turma.pk,
            },
        )
        self.assertRedirects(response, reverse("admin_alunas"))
        student.perfil.refresh_from_db()
        self.assertEqual(student.perfil.turma, turma)

        response = self.client.get(reverse("editar_aluna", args=[student.pk]))
        self.assertContains(response, "Ana Souza")
        self.assertContains(response, 'aria-label="Foto de perfil de Ana Souza"')
        self.assertContains(
            response,
            f'<option value="{turma.pk}" selected>Turma Verde</option>',
            html=True,
        )
        self.assertContains(
            self.client.get(reverse("admin_alunas")),
            "Turma Verde",
        )

    def test_turma_with_assigned_students_cannot_be_removed(self):
        mentor = self.create_user(
            "mentor@example.org",
            PerfilUsuario.Tipo.MENTORA,
            is_staff=True,
        )
        student = self.create_user(
            "ana@example.org",
            PerfilUsuario.Tipo.ALUNA,
            first_name="Ana",
        )
        turma = Turma.objects.create(nome="Turma Azul")
        student.perfil.turma = turma
        student.perfil.save(update_fields=["turma"])
        self.client.force_login(mentor)

        response = self.client.post(
            reverse("turma_remover", args=[turma.pk]),
            follow=True,
        )

        self.assertContains(response, "Não é possível remover uma turma")
        self.assertTrue(Turma.objects.filter(pk=turma.pk).exists())
        student.perfil.refresh_from_db()
        self.assertEqual(student.perfil.turma, turma)

    def test_mentor_can_remove_a_turma_without_students(self):
        mentor = self.create_user(
            "mentor@example.org",
            PerfilUsuario.Tipo.MENTORA,
            is_staff=True,
        )
        turma = Turma.objects.create(nome="Turma Azul")
        self.client.force_login(mentor)

        response = self.client.post(
            reverse("turma_remover", args=[turma.pk]),
            follow=True,
        )

        self.assertContains(response, "Turma removida.")
        self.assertFalse(Turma.objects.filter(pk=turma.pk).exists())

    def test_mentor_can_access_django_admin(self):
        mentor = self.create_user(
            "mentor@example.org",
            PerfilUsuario.Tipo.MENTORA,
            is_staff=True,
        )
        self.client.force_login(mentor)

        self.assertEqual(self.client.get("/django-admin/").status_code, 200)

    def test_mentor_can_search_edit_and_remove_students(self):
        mentor = self.create_user(
            "mentor@example.org",
            PerfilUsuario.Tipo.MENTORA,
            is_staff=True,
        )
        self.client.force_login(mentor)

        student = User.objects.create_user(
            username="ana@example.org",
            email="ana@example.org",
            first_name="Ana",
            last_name="Souza",
            password=None,
        )
        student.perfil.cadastro_pendente = False
        student.perfil.save(update_fields=["cadastro_pendente"])
        self.assertFalse(student.has_usable_password())
        self.assertEqual(student.perfil.tipo, PerfilUsuario.Tipo.ALUNA)
        self.assertEqual(
            self.client.get(reverse("admin_alunas"), {"q": "ana@example.org"}).status_code,
            200,
        )

        self.assertEqual(
            self.client.get(reverse("editar_aluna", args=[student.pk])).status_code,
            200,
        )
        response = self.client.post(
            reverse("editar_aluna", args=[student.pk]),
            {"nome": "Ana Lima", "email": "ana.lima@example.org"},
        )
        self.assertRedirects(response, reverse("admin_alunas"))
        student.refresh_from_db()
        self.assertEqual(student.get_full_name(), "Ana Lima")
        self.assertEqual(student.email, "ana.lima@example.org")

        fase = Fase.objects.create(numero=1, nome="Inicial")
        tentativa = Tentativa.objects.create(
            aluna=student,
            quiz=fase.quizzes.first(),
            acertos=1,
            total=1,
        )
        response = self.client.post(reverse("remover_aluna", args=[student.pk]))
        self.assertRedirects(response, reverse("admin_alunas"))
        student.refresh_from_db()
        self.assertFalse(student.is_active)
        self.assertTrue(Tentativa.objects.filter(pk=tentativa.pk).exists())


@override_settings(QUIX_DEVELOPER_EMAILS=("mentor@example.org",))
class ProfilePhotoTests(TestCase):
    def make_photo(self, name, color):
        image = Image.new("RGB", (4, 4), color=color)
        content = BytesIO()
        image.save(content, format="PNG")
        return SimpleUploadedFile(name, content.getvalue(), content_type="image/png")

    def test_students_and_mentors_can_upload_and_replace_profile_photos(self):
        with TemporaryDirectory() as media_root:
            with override_settings(MEDIA_ROOT=media_root):
                accounts = [
                    ("student-photo@example.org", PerfilUsuario.Tipo.ALUNA, False),
                    ("mentor@example.org", PerfilUsuario.Tipo.MENTORA, True),
                ]
                for email, role, is_staff in accounts:
                    user = User.objects.create_user(
                        username=email,
                        email=email,
                        password="photo-test-password",
                        is_staff=is_staff,
                    )
                    user.perfil.tipo = role
                    user.perfil.cadastro_pendente = False
                    user.perfil.save(
                        update_fields=["tipo", "cadastro_pendente"]
                    )
                    self.client.force_login(user)

                    self.assertEqual(self.client.get(reverse("perfil")).status_code, 200)
                    response = self.client.post(
                        reverse("perfil"),
                        {"foto": self.make_photo("primeira.png", "red")},
                    )
                    self.assertRedirects(response, reverse("perfil"))
                    user.perfil.refresh_from_db()
                    foto_anterior = Path(user.perfil.foto.path)
                    self.assertTrue(foto_anterior.is_file())

                    response = self.client.post(
                        reverse("perfil"),
                        {"foto": self.make_photo("segunda.png", "blue")},
                    )
                    self.assertRedirects(response, reverse("perfil"))
                    user.perfil.refresh_from_db()

                    self.assertFalse(foto_anterior.exists())
                    self.assertTrue(Path(user.perfil.foto.path).is_file())
                    self.client.logout()


class DemoSeedCommandTests(TestCase):
    @override_settings(DEBUG=True, QUIX_LOCAL_DEMO_PASSWORD="demo-password")
    def test_seed_command_creates_anonymous_data_idempotently(self):
        call_command("seed_demo_data")
        call_command("seed_demo_data")

        mentora = User.objects.get(email="mentora.demo@example.com")
        mentora2 = User.objects.get(email="mentora2.demo@example.com")
        aluna = User.objects.get(email="aluna.demo@example.com")
        self.assertTrue(mentora.check_password("demo-password"))
        self.assertTrue(mentora2.check_password("demo-password"))
        self.assertTrue(aluna.check_password("demo-password"))
        self.assertTrue(mentora.is_staff)
        self.assertTrue(mentora2.is_staff)
        self.assertFalse(mentora.is_superuser)
        self.assertFalse(aluna.is_staff)
        self.assertFalse(aluna.is_superuser)
        self.assertFalse(mentora.perfil.cadastro_pendente)
        self.assertFalse(mentora2.perfil.cadastro_pendente)
        self.assertFalse(aluna.perfil.cadastro_pendente)
        self.assertEqual(aluna.perfil.turma.nome, "Turma de demonstração")
        self.assertEqual(aluna.perfil.mentora_responsavel, mentora.perfil)

        alunas = User.objects.filter(
            email__in=(
                "aluna.demo@example.com",
                "bia.demo@example.com",
                "clara.demo@example.com",
                "duda.demo@example.com",
            )
        )
        self.assertEqual(alunas.count(), 4)
        self.assertEqual(
            User.objects.filter(
                email__in=(
                    "mentora.demo@example.com",
                    "mentora2.demo@example.com",
                    "aluna.demo@example.com",
                    "bia.demo@example.com",
                    "clara.demo@example.com",
                    "duda.demo@example.com",
                )
            ).count(),
            6,
        )
        self.assertEqual(
            User.objects.get(email="clara.demo@example.com")
            .perfil.mentora_responsavel,
            mentora2.perfil,
        )

        fase = Fase.objects.get(
            nome="Introdução à programação (demonstração)"
        )
        self.assertEqual(fase.quizzes.count(), 2)
        self.assertEqual(
            sum(quiz.perguntas.count() for quiz in fase.quizzes.all()),
            4,
        )
        self.assertEqual(
            Fase.objects.get(nome="Lógica e decisões (demonstração)")
            .quizzes.count(),
            2,
        )
        self.assertEqual(
            Tentativa.objects.filter(aluna=aluna, oficial=True).count(),
            4,
        )
        self.assertEqual(
            Tentativa.objects.filter(aluna=aluna, respostas__isnull=False)
            .distinct()
            .count(),
            5,
        )
        self.assertEqual(
            Tentativa.objects.filter(oficial=True).count(),
            16,
        )
        self.assertEqual(
            Tentativa.objects.filter(aluna=aluna, oficial=False).count(),
            1,
        )
        notas = {
            tentativa.acertos / tentativa.total
            for tentativa in Tentativa.objects.filter(oficial=True)
        }
        self.assertGreater(len(notas), 1)

    @override_settings(DEBUG=False)
    def test_seed_command_refuses_to_run_outside_debug_mode(self):
        with self.assertRaises(CommandError):
            call_command("seed_demo_data")

        self.assertFalse(
            User.objects.filter(email="aluna.demo@example.com").exists()
        )


@override_settings(QUIX_DEVELOPER_EMAILS=("mentor@example.org",))
class ResultadosMentoraTests(TestCase):
    def setUp(self):
        self.mentor = self.criar_usuario(
            "mentor@example.org",
            PerfilUsuario.Tipo.MENTORA,
            is_staff=True,
        )
        self.client.force_login(self.mentor)

    def criar_usuario(self, email, tipo, **kwargs):
        usuario = User.objects.create_user(
            username=email,
            email=email,
            password="not-used-for-login",
            **kwargs,
        )
        usuario.perfil.tipo = tipo
        usuario.perfil.cadastro_pendente = False
        usuario.perfil.save(update_fields=["tipo", "cadastro_pendente"])
        return usuario

    def criar_aluna(self, email, nome, turma):
        aluna = self.criar_usuario(
            email,
            PerfilUsuario.Tipo.ALUNA,
            first_name=nome,
        )
        aluna.perfil.turma = turma
        aluna.perfil.save(update_fields=["turma"])
        return aluna

    def criar_quiz(self, nome_fase, quantidade_perguntas=1):
        fase = Fase.objects.create(
            numero=Fase.objects.count() + 1,
            nome=nome_fase,
        )
        quiz = fase.quizzes.get(tipo="teorico")
        for ordem in range(quantidade_perguntas):
            Pergunta.objects.create(
                quiz=quiz,
                enunciado=f"Pergunta {ordem + 1}",
                ordem=ordem + 1,
            )
        return quiz

    def criar_tentativa_oficial(self, aluna, quiz, acertos, total):
        return Tentativa.objects.create(
            aluna=aluna,
            quiz=quiz,
            acertos=acertos,
            total=total,
        )

    def test_turma_filter_limits_results_and_lists_unanswered_quizzes(self):
        turma = Turma.objects.create(nome="Turma Azul")
        outra_turma = Turma.objects.create(nome="Turma Verde")
        ana = self.criar_aluna("ana@example.org", "Ana", turma)
        bia = self.criar_aluna("bia@example.org", "Bia", turma)
        clara = self.criar_aluna("clara@example.org", "Clara", outra_turma)
        quiz = self.criar_quiz("Lógica")
        self.criar_tentativa_oficial(ana, quiz, acertos=1, total=1)
        self.criar_tentativa_oficial(clara, quiz, acertos=0, total=1)

        response = self.client.get(
            reverse("admin_resultados"),
            {"turma": turma.pk},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [resultado["aluna_nome"] for resultado in response.context["resultados"]],
            ["Ana"],
        )
        self.assertEqual(response.context["resumo_pendencias"]["respostas_previstas"], 2)
        self.assertEqual(response.context["resumo_pendencias"]["respostas_realizadas"], 1)
        self.assertEqual(
            response.context["resumo_pendencias"]["alunas_pendentes"][0]["nome"],
            "Bia",
        )
        self.assertNotContains(response, "Clara")

        api_response = self.client.get(
            reverse("api_resultados"),
            {"turma": turma.pk},
        )
        self.assertEqual(
            [resultado["aluna_nome"] for resultado in api_response.json()["resultados"]],
            ["Ana"],
        )

    def test_average_is_weighted_by_number_of_questions(self):
        turma = Turma.objects.create(nome="Turma Azul")
        ana = self.criar_aluna("ana@example.org", "Ana", turma)
        quiz_curto = self.criar_quiz("Quiz curto", quantidade_perguntas=1)
        quiz_longo = self.criar_quiz("Quiz longo", quantidade_perguntas=9)
        self.criar_tentativa_oficial(ana, quiz_curto, acertos=1, total=1)
        self.criar_tentativa_oficial(ana, quiz_longo, acertos=0, total=9)

        response = self.client.get(
            reverse("admin_resultados"),
            {"turma": turma.pk},
        )

        self.assertEqual(response.context["media_geral"], 10)
        self.assertEqual(response.context["acertos_gerais"], 1)
        self.assertEqual(response.context["total_questoes_geral"], 10)

    def test_csv_export_uses_filters_and_escapes_spreadsheet_formulas(self):
        turma = Turma.objects.create(nome="Turma Azul")
        outra_turma = Turma.objects.create(nome="Turma Verde")
        aluna = self.criar_aluna(
            "ana@example.org",
            '=HYPERLINK("https://example.org","Ana")',
            turma,
        )
        outra_aluna = self.criar_aluna("bia@example.org", "Bia", outra_turma)
        quiz = self.criar_quiz("Lógica")
        self.criar_tentativa_oficial(aluna, quiz, acertos=1, total=1)
        self.criar_tentativa_oficial(outra_aluna, quiz, acertos=0, total=1)

        response = self.client.get(
            reverse("admin_resultados"),
            {"turma": turma.pk, "formato": "csv"},
        )

        self.assertEqual(response["Content-Type"], "text/csv; charset=utf-8")
        self.assertIn("attachment; filename=", response["Content-Disposition"])
        conteudo = response.content.decode("utf-8-sig")
        linhas = conteudo.splitlines()
        self.assertEqual(len(linhas), 2)
        self.assertIn("Turma Azul", linhas[1])
        self.assertIn("'=HYPERLINK", linhas[1])
        self.assertNotIn("Turma Verde", conteudo)


@override_settings(QUIX_DEVELOPER_EMAILS=("mentor@example.org",))
class TurmasBaseTests(TestCase):
    """Apoio dos testes de turmas e liberações: mentora logada e atalhos para montar o cenário."""

    def setUp(self):
        self.mentor = self.criar_usuario(
            "mentor@example.org",
            PerfilUsuario.Tipo.MENTORA,
            is_staff=True,
        )
        self.client.force_login(self.mentor)
        self.hoje = timezone.localdate()
        self.amanha = self.hoje + timedelta(days=1)

    def criar_usuario(self, email, tipo, **kwargs):
        usuario = User.objects.create_user(
            username=email,
            email=email,
            password="not-used-for-login",
            **kwargs,
        )
        usuario.perfil.tipo = tipo
        usuario.perfil.cadastro_pendente = False
        usuario.perfil.save(update_fields=["tipo", "cadastro_pendente"])
        return usuario

    def criar_aluna(self, email, nome, turma=None):
        aluna = self.criar_usuario(email, PerfilUsuario.Tipo.ALUNA, first_name=nome)
        if turma is not None:
            aluna.perfil.turma = turma
            aluna.perfil.save(update_fields=["turma"])
        return aluna

    def criar_fase(self, nome="Interface de usuário", com_perguntas=True):
        fase = Fase.objects.create(numero=Fase.objects.count() + 1, nome=nome)
        teorico = fase.quizzes.get(tipo="teorico")
        pratico = fase.quizzes.get(tipo="pratico")
        if com_perguntas:
            for quiz in (teorico, pratico):
                pergunta = Pergunta.objects.create(quiz=quiz, enunciado="Pergunta?", ordem=1)
                Alternativa.objects.create(pergunta=pergunta, texto="Certa", correta=True)
                Alternativa.objects.create(pergunta=pergunta, texto="Errada")
        return fase, teorico, pratico


class TurmaDetalheTests(TurmasBaseTests):
    def test_student_cannot_access_turma_pages(self):
        turma = Turma.objects.create(nome="Turma Azul")
        aluna = self.criar_aluna("ana@example.org", "Ana", turma)
        self.client.force_login(aluna)

        self.assertEqual(self.client.get(reverse("turma_detalhe", args=[turma.pk])).status_code, 403)
        response = self.client.post(reverse("turma_alunas_adicionar", args=[turma.pk]), {"alunas": [aluna.pk]})
        self.assertEqual(response.status_code, 403)

    def test_detail_shows_students_and_schedule_grouped_by_phase(self):
        turma = Turma.objects.create(nome="Turma Azul")
        self.criar_aluna("ana@example.org", "Ana", turma)
        self.criar_aluna("bia@example.org", "Bia")
        self.criar_fase("Interface de usuário")
        self.criar_fase("Reino das condições")

        response = self.client.get(reverse("turma_detalhe", args=[turma.pk]))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Turma Azul")
        self.assertContains(response, "ana@example.org")
        self.assertContains(response, "Interface de usuário")
        self.assertContains(response, "Reino das condições")
        self.assertContains(response, "Quiz teórico", count=2)
        self.assertContains(response, "Quiz prático", count=2)
        self.assertEqual([a.email for a in response.context["candidatas"]], ["bia@example.org"])

    def test_detail_of_missing_turma_returns_404(self):
        self.assertEqual(self.client.get(reverse("turma_detalhe", args=[999])).status_code, 404)

    def test_turma_list_links_to_detail(self):
        turma = Turma.objects.create(nome="Turma Azul")

        response = self.client.get(reverse("turma_lista"))

        self.assertContains(response, reverse("turma_detalhe", args=[turma.pk]))

    def test_mentor_builds_a_turma_by_adding_students(self):
        turma = Turma.objects.create(nome="Turma Azul")
        ana = self.criar_aluna("ana@example.org", "Ana")
        bia = self.criar_aluna("bia@example.org", "Bia")

        response = self.client.post(
            reverse("turma_alunas_adicionar", args=[turma.pk]),
            {"alunas": [ana.pk, bia.pk]},
            follow=True,
        )

        self.assertContains(response, "2 alunas adicionadas à turma.")
        ana.perfil.refresh_from_db()
        bia.perfil.refresh_from_db()
        self.assertEqual(ana.perfil.turma, turma)
        self.assertEqual(bia.perfil.turma, turma)

    def test_adding_a_student_from_another_turma_moves_her(self):
        azul = Turma.objects.create(nome="Turma Azul")
        verde = Turma.objects.create(nome="Turma Verde")
        ana = self.criar_aluna("ana@example.org", "Ana", verde)

        self.client.post(reverse("turma_alunas_adicionar", args=[azul.pk]), {"alunas": [ana.pk]})

        ana.perfil.refresh_from_db()
        self.assertEqual(ana.perfil.turma, azul)

    def test_adding_without_selection_changes_nothing(self):
        turma = Turma.objects.create(nome="Turma Azul")

        response = self.client.post(reverse("turma_alunas_adicionar", args=[turma.pk]), follow=True)

        self.assertContains(response, "Selecione ao menos uma aluna")

    def test_adding_mentor_or_inactive_account_is_refused(self):
        turma = Turma.objects.create(nome="Turma Azul")
        inativa = self.criar_aluna("ana@example.org", "Ana")
        inativa.is_active = False
        inativa.save(update_fields=["is_active"])

        response = self.client.post(
            reverse("turma_alunas_adicionar", args=[turma.pk]),
            {"alunas": [inativa.pk, self.mentor.pk]},
            follow=True,
        )

        self.assertContains(response, "não está mais disponível")
        inativa.perfil.refresh_from_db()
        self.mentor.perfil.refresh_from_db()
        self.assertIsNone(inativa.perfil.turma)
        self.assertIsNone(self.mentor.perfil.turma)

    def test_mentor_removes_a_student_from_the_turma(self):
        turma = Turma.objects.create(nome="Turma Azul")
        ana = self.criar_aluna("ana@example.org", "Ana", turma)

        response = self.client.post(
            reverse("turma_aluna_remover", args=[turma.pk, ana.pk]),
            follow=True,
        )

        self.assertContains(response, "Aluna removida da turma.")
        ana.perfil.refresh_from_db()
        self.assertIsNone(ana.perfil.turma)
        self.assertTrue(User.objects.filter(pk=ana.pk, is_active=True).exists())

    def test_removing_from_the_wrong_turma_keeps_the_student(self):
        azul = Turma.objects.create(nome="Turma Azul")
        verde = Turma.objects.create(nome="Turma Verde")
        ana = self.criar_aluna("ana@example.org", "Ana", verde)

        response = self.client.post(
            reverse("turma_aluna_remover", args=[azul.pk, ana.pk]),
            follow=True,
        )

        self.assertContains(response, "não faz parte da turma")
        ana.perfil.refresh_from_db()
        self.assertEqual(ana.perfil.turma, verde)

    def test_removal_pages_only_accept_post(self):
        turma = Turma.objects.create(nome="Turma Azul")
        ana = self.criar_aluna("ana@example.org", "Ana", turma)

        self.assertEqual(
            self.client.get(reverse("turma_aluna_remover", args=[turma.pk, ana.pk])).status_code,
            405,
        )


class LiberacaoTests(TurmasBaseTests):
    def test_mentor_releases_a_quiz_changes_the_date_and_withdraws_it(self):
        turma = Turma.objects.create(nome="Turma Azul")
        _, teorico, _ = self.criar_fase()

        response = self.client.post(
            reverse("turma_liberar", args=[turma.pk]),
            {"quiz": teorico.pk, "data": self.amanha.isoformat()},
            follow=True,
        )
        self.assertContains(response, "Quiz liberado para a turma.")
        self.assertEqual(Liberacao.objects.get(turma=turma, quiz=teorico).data, self.amanha)
        self.assertContains(response, "Agendado")

        response = self.client.post(
            reverse("turma_liberacao_editar", args=[turma.pk, teorico.pk]),
            {"data": self.hoje.isoformat()},
            follow=True,
        )
        self.assertContains(response, "Data de liberação atualizada.")
        self.assertEqual(Liberacao.objects.get(turma=turma, quiz=teorico).data, self.hoje)
        self.assertContains(response, "Liberado")

        response = self.client.post(
            reverse("turma_liberacao_remover", args=[turma.pk, teorico.pk]),
            follow=True,
        )
        self.assertContains(response, "Liberação retirada")
        self.assertFalse(Liberacao.objects.filter(turma=turma, quiz=teorico).exists())

    def test_releasing_the_same_quiz_twice_keeps_the_first_date(self):
        turma = Turma.objects.create(nome="Turma Azul")
        _, teorico, _ = self.criar_fase()
        Liberacao.objects.create(turma=turma, quiz=teorico, data=self.hoje)

        response = self.client.post(
            reverse("turma_liberar", args=[turma.pk]),
            {"quiz": teorico.pk, "data": self.amanha.isoformat()},
            follow=True,
        )

        self.assertContains(response, "já está liberado")
        self.assertEqual(Liberacao.objects.filter(turma=turma, quiz=teorico).count(), 1)
        self.assertEqual(Liberacao.objects.get(turma=turma, quiz=teorico).data, self.hoje)

    def test_invalid_date_or_quiz_is_refused(self):
        turma = Turma.objects.create(nome="Turma Azul")
        _, teorico, _ = self.criar_fase()

        self.client.post(reverse("turma_liberar", args=[turma.pk]), {"quiz": teorico.pk, "data": "31/02/2026"})
        self.client.post(reverse("turma_liberar", args=[turma.pk]), {"quiz": 999, "data": self.hoje.isoformat()})

        self.assertFalse(Liberacao.objects.exists())

    def test_editing_or_withdrawing_a_release_that_does_not_exist_returns_404(self):
        turma = Turma.objects.create(nome="Turma Azul")
        _, teorico, _ = self.criar_fase()

        editar = self.client.post(
            reverse("turma_liberacao_editar", args=[turma.pk, teorico.pk]),
            {"data": self.hoje.isoformat()},
        )
        remover = self.client.post(reverse("turma_liberacao_remover", args=[turma.pk, teorico.pk]))

        self.assertEqual(editar.status_code, 404)
        self.assertEqual(remover.status_code, 404)

    def test_quiz_released_for_tomorrow_is_hidden_from_students_today(self):
        turma = Turma.objects.create(nome="Turma Azul")
        ana = self.criar_aluna("ana@example.org", "Ana", turma)
        fase, teorico, _ = self.criar_fase("Interface de usuário")
        Liberacao.objects.create(turma=turma, quiz=teorico, data=self.amanha)
        self.client.force_login(ana)

        self.assertNotContains(self.client.get(reverse("aluna_dashboard")), "Interface de usuário")
        self.assertEqual(self.client.get(reverse("fase_aluna", args=[fase.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse("quiz_responder", args=[teorico.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse("api_tentativas", args=[teorico.pk])).status_code, 404)

    def test_quiz_released_for_today_is_visible_to_students(self):
        turma = Turma.objects.create(nome="Turma Azul")
        ana = self.criar_aluna("ana@example.org", "Ana", turma)
        fase, teorico, _ = self.criar_fase("Interface de usuário")
        Liberacao.objects.create(turma=turma, quiz=teorico, data=self.hoje)
        self.client.force_login(ana)

        self.assertContains(self.client.get(reverse("aluna_dashboard")), "Interface de usuário")
        self.assertEqual(self.client.get(reverse("fase_aluna", args=[fase.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse("quiz_responder", args=[teorico.pk])).status_code, 200)

    def test_theoretical_and_practical_quizzes_of_a_phase_are_released_on_different_days(self):
        turma = Turma.objects.create(nome="Turma Azul")
        ana = self.criar_aluna("ana@example.org", "Ana", turma)
        fase, teorico, pratico = self.criar_fase()
        Liberacao.objects.create(turma=turma, quiz=teorico, data=self.hoje)
        Liberacao.objects.create(turma=turma, quiz=pratico, data=self.amanha)

        self.assertEqual(list(quizzes_visiveis(ana)), [teorico])
        # A fase já aparece, mas só com o quiz liberado
        self.client.force_login(ana)
        response = self.client.get(reverse("fase_aluna", args=[fase.pk]))
        self.assertContains(response, "teórico")
        self.assertNotContains(response, "prático")

        Liberacao.objects.filter(quiz=pratico).update(data=self.hoje)
        self.assertEqual(set(quizzes_visiveis(ana)), {teorico, pratico})

    def test_same_quiz_can_be_released_to_several_turmas_with_different_dates(self):
        azul = Turma.objects.create(nome="Turma Azul")
        verde = Turma.objects.create(nome="Turma Verde")
        ana = self.criar_aluna("ana@example.org", "Ana", azul)
        clara = self.criar_aluna("clara@example.org", "Clara", verde)
        _, teorico, _ = self.criar_fase()
        Liberacao.objects.create(turma=azul, quiz=teorico, data=self.hoje)
        Liberacao.objects.create(turma=verde, quiz=teorico, data=self.amanha)

        self.assertEqual(list(quizzes_visiveis(ana)), [teorico])
        self.assertEqual(list(quizzes_visiveis(clara)), [])

    def test_release_for_another_turma_does_not_reach_the_student(self):
        azul = Turma.objects.create(nome="Turma Azul")
        verde = Turma.objects.create(nome="Turma Verde")
        ana = self.criar_aluna("ana@example.org", "Ana", azul)
        _, teorico, _ = self.criar_fase()
        Liberacao.objects.create(turma=verde, quiz=teorico, data=self.hoje)

        self.assertEqual(list(quizzes_visiveis(ana)), [])

    def test_student_without_turma_sees_no_quiz(self):
        turma = Turma.objects.create(nome="Turma Azul")
        ana = self.criar_aluna("ana@example.org", "Ana")
        _, teorico, _ = self.criar_fase()
        Liberacao.objects.create(turma=turma, quiz=teorico, data=self.hoje)

        self.assertEqual(list(quizzes_visiveis(ana)), [])

    def test_released_quiz_without_questions_stays_hidden(self):
        turma = Turma.objects.create(nome="Turma Azul")
        ana = self.criar_aluna("ana@example.org", "Ana", turma)
        _, teorico, _ = self.criar_fase(com_perguntas=False)
        Liberacao.objects.create(turma=turma, quiz=teorico, data=self.hoje)

        self.assertEqual(list(quizzes_visiveis(ana)), [])

    def test_withdrawing_a_release_hides_the_quiz_again(self):
        turma = Turma.objects.create(nome="Turma Azul")
        ana = self.criar_aluna("ana@example.org", "Ana", turma)
        _, teorico, _ = self.criar_fase()
        Liberacao.objects.create(turma=turma, quiz=teorico, data=self.hoje)
        self.assertEqual(list(quizzes_visiveis(ana)), [teorico])

        self.client.post(reverse("turma_liberacao_remover", args=[turma.pk, teorico.pk]))

        self.assertEqual(list(quizzes_visiveis(ana)), [])

    def test_release_date_follows_the_sao_paulo_timezone(self):
        turma = Turma.objects.create(nome="Turma Azul")
        ana = self.criar_aluna("ana@example.org", "Ana", turma)
        _, teorico, _ = self.criar_fase()
        liberacao = Liberacao.objects.create(turma=turma, quiz=teorico, data=datetime(2026, 12, 7).date())

        # 01:00 UTC de 07/12 ainda é 22:00 de 06/12 em Brasília: não liberou
        antes = datetime(2026, 12, 7, 1, 0, tzinfo=dt_timezone.utc)
        with patch("django.utils.timezone.now", return_value=antes):
            self.assertEqual(list(quizzes_visiveis(ana)), [])
            self.assertFalse(liberacao.disponivel)

        # 04:00 UTC de 07/12 já é 01:00 de 07/12 em Brasília: liberou
        depois = datetime(2026, 12, 7, 4, 0, tzinfo=dt_timezone.utc)
        with patch("django.utils.timezone.now", return_value=depois):
            self.assertEqual(list(quizzes_visiveis(ana)), [teorico])
            self.assertTrue(liberacao.disponivel)

    def test_deleting_an_empty_turma_removes_its_releases(self):
        turma = Turma.objects.create(nome="Turma Azul")
        _, teorico, _ = self.criar_fase()
        Liberacao.objects.create(turma=turma, quiz=teorico, data=self.hoje)

        self.client.post(reverse("turma_remover", args=[turma.pk]))

        self.assertFalse(Liberacao.objects.exists())


class ApiTurmasTests(TurmasBaseTests):
    def enviar(self, metodo, url, dados=None):
        return getattr(self.client, metodo)(
            url,
            data=json.dumps(dados) if dados is not None else None,
            content_type="application/json",
        )

    def test_api_requires_a_logged_in_mentor_and_answers_in_json(self):
        turma = Turma.objects.create(nome="Turma Azul")
        aluna = self.criar_aluna("ana@example.org", "Ana", turma)
        urls = [
            reverse("api_turmas"),
            reverse("api_turma", args=[turma.pk]),
            reverse("api_turma_alunas", args=[turma.pk]),
            reverse("api_turma_liberacoes", args=[turma.pk]),
        ]

        self.client.logout()
        for url in urls:
            resposta = self.client.get(url)
            self.assertEqual(resposta.status_code, 401)
            self.assertEqual(resposta.json()["error"], "authentication_required")

        self.client.force_login(aluna)
        for url in urls:
            resposta = self.client.get(url)
            self.assertEqual(resposta.status_code, 403)
            self.assertEqual(resposta.json()["error"], "mentor_required")

    def test_turma_crud(self):
        resposta = self.enviar("post", reverse("api_turmas"), {"nome": "Turma Azul"})
        self.assertEqual(resposta.status_code, 201)
        turma_id = resposta.json()["id"]
        self.assertEqual(resposta.json(), {"id": turma_id, "nome": "Turma Azul", "alunas_count": 0})

        self.assertEqual(self.client.get(reverse("api_turmas")).json()["turmas"][0]["nome"], "Turma Azul")
        self.assertEqual(self.client.get(reverse("api_turma", args=[turma_id])).json()["nome"], "Turma Azul")

        resposta = self.enviar("put", reverse("api_turma", args=[turma_id]), {"nome": "Turma Verde"})
        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(Turma.objects.get(pk=turma_id).nome, "Turma Verde")

        self.assertEqual(self.client.delete(reverse("api_turma", args=[turma_id])).status_code, 204)
        self.assertFalse(Turma.objects.exists())

    def test_turma_validation_and_not_found(self):
        Turma.objects.create(nome="Turma Azul")

        duplicada = self.enviar("post", reverse("api_turmas"), {"nome": "turma azul"})
        self.assertEqual(duplicada.status_code, 400)
        self.assertEqual(duplicada.json()["error"], "dados_invalidos")
        self.assertIn("nome", duplicada.json()["campos"])

        corpo_ruim = self.client.post(reverse("api_turmas"), data="{nao é json", content_type="application/json")
        self.assertEqual(corpo_ruim.status_code, 400)
        self.assertEqual(corpo_ruim.json()["error"], "json_invalido")

        ausente = self.client.get(reverse("api_turma", args=[999]))
        self.assertEqual(ausente.status_code, 404)
        self.assertEqual(ausente.json()["error"], "turma_nao_encontrada")

    def test_turma_with_students_cannot_be_deleted(self):
        turma = Turma.objects.create(nome="Turma Azul")
        self.criar_aluna("ana@example.org", "Ana", turma)

        resposta = self.client.delete(reverse("api_turma", args=[turma.pk]))

        self.assertEqual(resposta.status_code, 409)
        self.assertEqual(resposta.json()["error"], "turma_com_alunas")
        self.assertTrue(Turma.objects.filter(pk=turma.pk).exists())

    def test_students_of_a_turma(self):
        turma = Turma.objects.create(nome="Turma Azul")
        ana = self.criar_aluna("ana@example.org", "Ana")
        bia = self.criar_aluna("bia@example.org", "Bia")
        url = reverse("api_turma_alunas", args=[turma.pk])

        resposta = self.enviar("post", url, {"alunas": [ana.pk, bia.pk]})
        self.assertEqual(resposta.status_code, 201)
        self.assertEqual({a["email"] for a in resposta.json()["alunas"]}, {"ana@example.org", "bia@example.org"})

        listadas = self.client.get(url).json()["alunas"]
        self.assertEqual([a["nome"] for a in listadas], ["Ana", "Bia"])
        self.assertEqual(self.client.get(reverse("api_turma", args=[turma.pk])).json()["alunas_count"], 2)

        remover = reverse("api_turma_aluna", args=[turma.pk, ana.pk])
        self.assertEqual(self.client.delete(remover).status_code, 204)
        self.assertEqual(self.client.delete(remover).status_code, 404)
        ana.perfil.refresh_from_db()
        self.assertIsNone(ana.perfil.turma)

    def test_adding_students_validates_the_body_and_changes_nothing_on_error(self):
        turma = Turma.objects.create(nome="Turma Azul")
        ana = self.criar_aluna("ana@example.org", "Ana")
        url = reverse("api_turma_alunas", args=[turma.pk])

        for corpo in ({}, {"alunas": []}, {"alunas": "1"}, {"alunas": [True]}, {"alunas": ["1"]}):
            self.assertEqual(self.enviar("post", url, corpo).status_code, 400, corpo)

        resposta = self.enviar("post", url, {"alunas": [ana.pk, self.mentor.pk, 999]})
        self.assertEqual(resposta.status_code, 400)
        self.assertEqual(resposta.json()["error"], "aluna_invalida")
        self.assertEqual(resposta.json()["ids"], sorted([self.mentor.pk, 999]))
        ana.perfil.refresh_from_db()
        self.assertIsNone(ana.perfil.turma)

    def test_release_schedule(self):
        turma = Turma.objects.create(nome="Turma Azul")
        fase, teorico, pratico = self.criar_fase("Interface de usuário")
        url = reverse("api_turma_liberacoes", args=[turma.pk])

        criada = self.enviar("post", url, {"quiz": pratico.pk, "data": self.amanha.isoformat()})
        self.assertEqual(criada.status_code, 201)
        self.assertEqual(
            criada.json(),
            {
                "turma_id": turma.pk,
                "quiz_id": pratico.pk,
                "fase_id": fase.pk,
                "fase_numero": 1,
                "fase_nome": "Interface de usuário",
                "quiz_tipo": "pratico",
                "quiz_tipo_label": "Prático",
                "data": self.amanha.isoformat(),
                "disponivel": False,
            },
        )
        hoje = self.enviar("post", url, {"quiz": teorico.pk, "data": self.hoje.isoformat()})
        self.assertTrue(hoje.json()["disponivel"])

        cronograma = self.client.get(url).json()["liberacoes"]
        self.assertEqual({item["quiz_id"] for item in cronograma}, {teorico.pk, pratico.pk})

        alterar = self.enviar(
            "put",
            reverse("api_turma_liberacao", args=[turma.pk, pratico.pk]),
            {"data": self.hoje.isoformat()},
        )
        self.assertEqual(alterar.status_code, 200)
        self.assertTrue(alterar.json()["disponivel"])
        self.assertEqual(Liberacao.objects.get(turma=turma, quiz=pratico).data, self.hoje)

        retirar = self.client.delete(reverse("api_turma_liberacao", args=[turma.pk, pratico.pk]))
        self.assertEqual(retirar.status_code, 204)
        self.assertFalse(Liberacao.objects.filter(turma=turma, quiz=pratico).exists())
        self.assertTrue(Liberacao.objects.filter(turma=turma, quiz=teorico).exists())

    def test_release_validation(self):
        turma = Turma.objects.create(nome="Turma Azul")
        _, teorico, _ = self.criar_fase()
        url = reverse("api_turma_liberacoes", args=[turma.pk])

        self.assertEqual(self.enviar("post", url, {"quiz": 999, "data": self.hoje.isoformat()}).status_code, 400)
        self.assertEqual(self.enviar("post", url, {"quiz": teorico.pk, "data": "amanhã"}).status_code, 400)
        self.assertEqual(self.enviar("post", url, {"quiz": teorico.pk}).status_code, 400)

        self.enviar("post", url, {"quiz": teorico.pk, "data": self.hoje.isoformat()})
        repetida = self.enviar("post", url, {"quiz": teorico.pk, "data": self.amanha.isoformat()})
        self.assertEqual(repetida.status_code, 409)
        self.assertEqual(repetida.json()["error"], "quiz_ja_liberado")
        self.assertEqual(Liberacao.objects.get(turma=turma, quiz=teorico).data, self.hoje)

        liberacao_url = reverse("api_turma_liberacao", args=[turma.pk, teorico.pk])
        self.assertEqual(self.enviar("put", liberacao_url, {"data": "31/02/2026"}).status_code, 400)
        self.assertEqual(self.client.post(liberacao_url).status_code, 405)

    def test_missing_release_returns_404(self):
        turma = Turma.objects.create(nome="Turma Azul")
        _, teorico, _ = self.criar_fase()
        url = reverse("api_turma_liberacao", args=[turma.pk, teorico.pk])

        self.assertEqual(self.enviar("put", url, {"data": self.hoje.isoformat()}).status_code, 404)
        self.assertEqual(self.client.delete(url).status_code, 404)

    def test_releases_of_another_turma_are_not_touched(self):
        azul = Turma.objects.create(nome="Turma Azul")
        verde = Turma.objects.create(nome="Turma Verde")
        _, teorico, _ = self.criar_fase()
        Liberacao.objects.create(turma=verde, quiz=teorico, data=self.hoje)

        resposta = self.client.delete(reverse("api_turma_liberacao", args=[azul.pk, teorico.pk]))

        self.assertEqual(resposta.status_code, 404)
        self.assertTrue(Liberacao.objects.filter(turma=verde, quiz=teorico).exists())


@override_settings(DEBUG=True, QUIX_LOCAL_DEMO_PASSWORD="demo-password")
class DemoSeedLiberacaoTests(TestCase):
    def test_seed_releases_the_demo_quizzes_so_demo_students_see_them(self):
        call_command("seed_demo_data")
        call_command("seed_demo_data")

        self.assertEqual(Liberacao.objects.count(), 8)
        for email in ("aluna.demo@example.com", "clara.demo@example.com"):
            self.assertEqual(quizzes_visiveis(User.objects.get(email=email)).count(), 4)
