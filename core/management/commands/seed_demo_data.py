from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction
from django.db.models import Max

from core.models import (
    Alternativa,
    Fase,
    PerfilUsuario,
    Pergunta,
    Quiz,
    Resposta,
    Tentativa,
    Turma,
)


class Command(BaseCommand):
    help = "Creates anonymous demo accounts, a class, quizzes, and results."

    def handle(self, *args, **options):
        if not settings.DEBUG or connection.vendor != "sqlite":
            raise CommandError(
                "Demo data can only be created with DEBUG=True and SQLite."
            )

        password = settings.QUIX_LOCAL_DEMO_PASSWORD
        if not password:
            raise CommandError("QUIX_LOCAL_DEMO_PASSWORD must not be empty.")

        with transaction.atomic():
            turma, _ = Turma.objects.get_or_create(nome="Turma de demonstração")
            mentora = self._get_demo_user(
                email="mentora.demo@example.com",
                first_name="Maya",
                last_name="Mentora",
                is_staff=True,
                password=password,
            )
            aluna = self._get_demo_user(
                email="aluna.demo@example.com",
                first_name="Lia",
                last_name="Aluna",
                is_staff=False,
                password=password,
            )

            perfil_mentora = mentora.perfil
            perfil_mentora.tipo = PerfilUsuario.Tipo.MENTORA
            perfil_mentora.cadastro_pendente = False
            perfil_mentora.turma = None
            perfil_mentora.mentora_responsavel = None
            perfil_mentora.save()

            perfil_aluna = aluna.perfil
            perfil_aluna.tipo = PerfilUsuario.Tipo.ALUNA
            perfil_aluna.cadastro_pendente = False
            perfil_aluna.turma = turma
            perfil_aluna.mentora_responsavel = perfil_mentora
            perfil_aluna.save()

            fase = self._get_demo_phase()
            teorico, _ = Quiz.objects.get_or_create(
                fase=fase,
                tipo=Quiz.Tipo.TEORICO,
            )
            pratico, _ = Quiz.objects.get_or_create(
                fase=fase,
                tipo=Quiz.Tipo.PRATICO,
            )

            pergunta_teorica, alternativas_teoricas = self._get_demo_question(
                quiz=teorico,
                enunciado="O que uma variável pode armazenar em um programa?",
                alternativas=(
                    ("Um valor que pode ser usado pelo programa", True),
                    ("Somente imagens", False),
                    ("Apenas o nome do arquivo", False),
                ),
            )
            pergunta_pratica, alternativas_praticas = self._get_demo_question(
                quiz=pratico,
                enunciado="Qual resultado aparece quando x vale 3 e o programa soma 2?",
                alternativas=(
                    ("5", True),
                    ("6", False),
                    ("32", False),
                ),
            )

            self._get_demo_attempt(
                aluna=aluna,
                quiz=teorico,
                pergunta=pergunta_teorica,
                alternativa=alternativas_teoricas[0],
            )
            self._get_demo_attempt(
                aluna=aluna,
                quiz=pratico,
                pergunta=pergunta_pratica,
                alternativa=alternativas_praticas[0],
            )

        self.stdout.write(self.style.SUCCESS("Demo data is ready."))
        self.stdout.write("Mentora: mentora.demo@example.com")
        self.stdout.write("Aluna: aluna.demo@example.com")
        self.stdout.write("Both accounts use QUIX_LOCAL_DEMO_PASSWORD.")

    def _get_demo_user(self, *, email, first_name, last_name, is_staff, password):
        User = get_user_model()
        user, _ = User.objects.get_or_create(
            username=email,
            defaults={
                "email": email,
                "first_name": first_name,
                "last_name": last_name,
                "is_active": True,
                "is_staff": is_staff,
                "is_superuser": False,
            },
        )
        user.email = email
        user.first_name = first_name
        user.last_name = last_name
        user.is_active = True
        user.is_staff = is_staff
        user.is_superuser = False
        user.set_password(password)
        user.save(
            update_fields=[
                "email",
                "first_name",
                "last_name",
                "is_active",
                "is_staff",
                "is_superuser",
                "password",
            ]
        )
        PerfilUsuario.objects.get_or_create(
            usuario=user,
            defaults={
                "tipo": (
                    PerfilUsuario.Tipo.MENTORA
                    if is_staff
                    else PerfilUsuario.Tipo.ALUNA
                )
            },
        )
        return user

    def _get_demo_phase(self):
        nome = "Introdução à programação (demonstração)"
        fase = Fase.objects.filter(nome=nome).first()
        if fase is not None:
            return fase

        maior_numero = Fase.objects.aggregate(maior=Max("numero"))["maior"] or 0
        return Fase.objects.create(
            numero=maior_numero + 1,
            nome=nome,
            descricao="Fase fictícia criada para demonstrar o QuiX.",
        )

    def _get_demo_question(self, *, quiz, enunciado, alternativas):
        pergunta, _ = Pergunta.objects.get_or_create(
            quiz=quiz,
            enunciado=enunciado,
            defaults={"ordem": 1},
        )
        resultados = []
        for texto, correta in alternativas:
            alternativa, _ = Alternativa.objects.get_or_create(
                pergunta=pergunta,
                texto=texto,
                defaults={"correta": correta},
            )
            if alternativa.correta != correta:
                alternativa.correta = correta
                alternativa.save(update_fields=["correta"])
            resultados.append(alternativa)
        return pergunta, resultados

    def _get_demo_attempt(self, *, aluna, quiz, pergunta, alternativa):
        tentativa, _ = Tentativa.objects.get_or_create(
            aluna=aluna,
            quiz=quiz,
            defaults={"acertos": 1, "total": 1},
        )
        Resposta.objects.get_or_create(
            tentativa=tentativa,
            pergunta=pergunta,
            defaults={"alternativa": alternativa},
        )
