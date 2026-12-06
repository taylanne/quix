import json
import re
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
from google.auth.exceptions import GoogleAuthError
from PIL import Image

from .models import Fase, PerfilUsuario, Pergunta, Tentativa, Turma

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
