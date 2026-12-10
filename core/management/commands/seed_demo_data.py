from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction
from django.db.models import Max
from django.utils import timezone

from core.models import (
    Alternativa,
    Fase,
    Liberacao,
    PerfilUsuario,
    Pergunta,
    Quiz,
    Resposta,
    Tentativa,
    Turma,
)


class Command(BaseCommand):
    help = "Creates anonymous demo accounts, classes, quizzes, and varied results."

    def handle(self, *args, **options):
        if not settings.DEBUG or connection.vendor != "sqlite":
            raise CommandError(
                "Demo data can only be created with DEBUG=True and SQLite."
            )

        password = settings.QUIX_LOCAL_DEMO_PASSWORD
        if not password:
            raise CommandError("QUIX_LOCAL_DEMO_PASSWORD must not be empty.")

        with transaction.atomic():
            turmas = {
                "aurora": Turma.objects.get_or_create(
                    nome="Turma de demonstração"
                )[0],
                "horizonte": Turma.objects.get_or_create(
                    nome="Turma Horizonte (demonstração)"
                )[0],
            }

            mentoras = {}
            for email, first_name, last_name in (
                ("mentora.demo@example.com", "Maya", "Santos"),
                ("mentora2.demo@example.com", "Nina", "Costa"),
            ):
                mentora = self._get_demo_user(
                    email=email,
                    first_name=first_name,
                    last_name=last_name,
                    is_staff=True,
                    password=password,
                )
                perfil = mentora.perfil
                perfil.tipo = PerfilUsuario.Tipo.MENTORA
                perfil.cadastro_pendente = False
                perfil.turma = None
                perfil.mentora_responsavel = None
                perfil.save()
                mentoras[email] = mentora

            alunas = {}
            for email, first_name, last_name, turma_key, mentora_email in (
                (
                    "aluna.demo@example.com",
                    "Lia",
                    "Martins",
                    "aurora",
                    "mentora.demo@example.com",
                ),
                (
                    "bia.demo@example.com",
                    "Bia",
                    "Oliveira",
                    "aurora",
                    "mentora.demo@example.com",
                ),
                (
                    "clara.demo@example.com",
                    "Clara",
                    "Ribeiro",
                    "horizonte",
                    "mentora2.demo@example.com",
                ),
                (
                    "duda.demo@example.com",
                    "Duda",
                    "Ferreira",
                    "horizonte",
                    "mentora2.demo@example.com",
                ),
            ):
                aluna = self._get_demo_user(
                    email=email,
                    first_name=first_name,
                    last_name=last_name,
                    is_staff=False,
                    password=password,
                )
                perfil = aluna.perfil
                perfil.tipo = PerfilUsuario.Tipo.ALUNA
                perfil.cadastro_pendente = False
                perfil.turma = turmas[turma_key]
                perfil.mentora_responsavel = mentoras[mentora_email].perfil
                perfil.save()
                alunas[email] = aluna

            introducao = "Introdução à programação (demonstração)"
            logica = "Lógica e decisões (demonstração)"
            quiz_specs = (
                (
                    "intro_teorico",
                    introducao,
                    "Conceitos básicos de variáveis e algoritmos.",
                    Quiz.Tipo.TEORICO,
                    (
                        (
                            "O que uma variável pode armazenar em um programa?",
                            (
                                ("Um valor que pode ser usado pelo programa", True),
                                ("Somente imagens", False),
                                ("Apenas o nome do arquivo", False),
                            ),
                        ),
                        (
                            "Para que serve um algoritmo?",
                            (
                                ("Para decorar o código", False),
                                ("Para descrever passos para resolver um problema", True),
                                ("Para trocar o nome do programa", False),
                            ),
                        ),
                    ),
                ),
                (
                    "intro_pratico",
                    introducao,
                    "Aplicação prática de operações e condições.",
                    Quiz.Tipo.PRATICO,
                    (
                        (
                            "Qual resultado aparece quando x vale 3 e o programa soma 2?",
                            (("5", True), ("6", False), ("32", False)),
                        ),
                        (
                            "Se idade vale 16, a condição idade >= 18 é:",
                            (("Verdadeira", False), ("Falsa", True)),
                        ),
                    ),
                ),
                (
                    "logica_teorico",
                    logica,
                    "Conceitos de decisões e repetições.",
                    Quiz.Tipo.TEORICO,
                    (
                        (
                            "O que acontece quando a condição de um bloco 'se' é verdadeira?",
                            (
                                ("O programa executa as instruções daquele caminho", True),
                                ("O programa é apagado", False),
                                ("Nada pode ser executado", False),
                            ),
                        ),
                        (
                            "Para que serve um laço de repetição?",
                            (
                                ("Para encerrar a conta da usuária", False),
                                ("Para executar instruções várias vezes", True),
                                ("Para criar uma imagem", False),
                            ),
                        ),
                    ),
                ),
                (
                    "logica_pratico",
                    logica,
                    "Exercícios de execução de condições e repetições.",
                    Quiz.Tipo.PRATICO,
                    (
                        (
                            "Um laço soma 2, três vezes, começando em zero. Qual é o resultado?",
                            (("6", True), ("5", False), ("3", False)),
                        ),
                        (
                            "Se x vale 4, a condição x == 5 é:",
                            (("Verdadeira", False), ("Falsa", True)),
                        ),
                    ),
                ),
            )

            fases = {}
            quizzes = {}
            for chave, nome_fase, descricao, tipo, perguntas_spec in quiz_specs:
                fase = fases.get(nome_fase)
                if fase is None:
                    fase = self._get_demo_phase(nome_fase, descricao)
                    fases[nome_fase] = fase

                quiz, _ = Quiz.objects.get_or_create(fase=fase, tipo=tipo)
                perguntas = []
                for ordem, (enunciado, alternativas_spec) in enumerate(
                    perguntas_spec,
                    start=1,
                ):
                    pergunta, alternativas = self._get_demo_question(
                        quiz=quiz,
                        enunciado=enunciado,
                        alternativas=alternativas_spec,
                        ordem=ordem,
                    )
                    perguntas.append((pergunta, alternativas))
                quizzes[chave] = (quiz, perguntas)

            # Sem liberação a aluna não vê quiz algum: libera tudo para as duas turmas de demo
            hoje = timezone.localdate()
            for turma in turmas.values():
                for quiz, _ in quizzes.values():
                    Liberacao.objects.get_or_create(
                        turma=turma,
                        quiz=quiz,
                        defaults={"data": hoje},
                    )

            respostas_por_aluna = {
                "aluna.demo@example.com": {
                    "intro_teorico": (0, 1),
                    "intro_pratico": (0, 1),
                    "logica_teorico": (0, 1),
                    "logica_pratico": (0, 1),
                },
                "bia.demo@example.com": {
                    "intro_teorico": (0, 0),
                    "intro_pratico": (0, 1),
                    "logica_teorico": (0, 0),
                    "logica_pratico": (1, 1),
                },
                "clara.demo@example.com": {
                    "intro_teorico": (1, 1),
                    "intro_pratico": (1, 0),
                    "logica_teorico": (0, 0),
                    "logica_pratico": (0, 0),
                },
                "duda.demo@example.com": {
                    "intro_teorico": (1, 0),
                    "intro_pratico": (0, 0),
                    "logica_teorico": (1, 0),
                    "logica_pratico": (1, 0),
                },
            }

            for email, respostas_por_quiz in respostas_por_aluna.items():
                for chave, indices in respostas_por_quiz.items():
                    quiz, perguntas = quizzes[chave]
                    respostas = [
                        (pergunta, alternativas[indice])
                        for (pergunta, alternativas), indice in zip(perguntas, indices)
                    ]
                    self._get_demo_attempt(
                        aluna=alunas[email],
                        quiz=quiz,
                        respostas=respostas,
                    )

            quiz_treino, perguntas_treino = quizzes["intro_teorico"]
            respostas_treino = [
                (pergunta, alternativas[1])
                for pergunta, alternativas in perguntas_treino
            ]
            self._get_demo_attempt(
                aluna=alunas["aluna.demo@example.com"],
                quiz=quiz_treino,
                respostas=respostas_treino,
                oficial=False,
            )

        self.stdout.write(self.style.SUCCESS("Demo data is ready."))
        self.stdout.write("2 mentors and 4 students were created or updated.")
        self.stdout.write("All demo accounts use QUIX_LOCAL_DEMO_PASSWORD.")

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

    def _get_demo_phase(self, nome, descricao):
        fase = Fase.objects.filter(nome=nome).first()
        if fase is not None:
            if fase.descricao != descricao:
                fase.descricao = descricao
                fase.save(update_fields=["descricao"])
            return fase

        maior_numero = Fase.objects.aggregate(maior=Max("numero"))["maior"] or 0
        return Fase.objects.create(
            numero=maior_numero + 1,
            nome=nome,
            descricao=descricao,
        )

    def _get_demo_question(self, *, quiz, enunciado, alternativas, ordem):
        pergunta, _ = Pergunta.objects.get_or_create(
            quiz=quiz,
            enunciado=enunciado,
            defaults={"ordem": ordem},
        )
        if pergunta.ordem != ordem:
            pergunta.ordem = ordem
            pergunta.save(update_fields=["ordem"])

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

    def _get_demo_attempt(self, *, aluna, quiz, respostas, oficial=True):
        tentativa = Tentativa.objects.filter(
            aluna=aluna,
            quiz=quiz,
            oficial=oficial,
        ).first()
        acertos = sum(1 for _, alternativa in respostas if alternativa.correta)
        if tentativa is None:
            tentativa = Tentativa.objects.create(
                aluna=aluna,
                quiz=quiz,
                acertos=acertos,
                total=len(respostas),
            )
        else:
            tentativa.acertos = acertos
            tentativa.total = len(respostas)
            tentativa.save(update_fields=["acertos", "total"])

        for pergunta, alternativa in respostas:
            Resposta.objects.update_or_create(
                tentativa=tentativa,
                pergunta=pergunta,
                defaults={"alternativa": alternativa},
            )
