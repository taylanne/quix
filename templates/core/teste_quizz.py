import io
import json
import shutil
import tempfile

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from .models import Alternativa, Fase, PerfilUsuario, Pergunta, Quiz, Tentativa

User = get_user_model()
MEDIA_TESTE = tempfile.mkdtemp()


@override_settings(
    QUIX_DEVELOPER_EMAILS=("mentora@example.org", "aluna@example.org", "outra@example.org"),
    MEDIA_ROOT=MEDIA_TESTE,
)
class QuizTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA_TESTE, ignore_errors=True)

    def criar_usuaria(self, email, tipo):
        user = User.objects.create_user(username=email, email=email, password="x")
        user.perfil.tipo = tipo
        user.perfil.save(update_fields=["tipo"])
        return user

    def setUp(self):
        self.mentora = self.criar_usuaria("mentora@example.org", PerfilUsuario.Tipo.MENTORA)
        self.aluna = self.criar_usuaria("aluna@example.org", PerfilUsuario.Tipo.ALUNA)
        self.fase = Fase.objects.create(numero=4, nome="Por trás das telas")
        self.quiz = self.fase.quizzes.get(tipo=Quiz.Tipo.TEORICO)
        self.p1 = self.criar_pergunta(self.quiz, "O que é um algoritmo?", ["Uma receita de passos", "Um bolo"], 0)
        self.p2 = self.criar_pergunta(self.quiz, "O que faz o bloco 'se'?", ["Repete", "Testa uma condição"], 1)

    def criar_pergunta(self, quiz, enunciado, textos, indice_correta):
        pergunta = Pergunta.objects.create(quiz=quiz, enunciado=enunciado)
        for i, texto in enumerate(textos):
            Alternativa.objects.create(pergunta=pergunta, texto=texto, correta=(i == indice_correta))
        return pergunta

    def alternativa(self, pergunta, correta):
        return pergunta.alternativas.get(correta=correta)

    def responder(self, acertar_p1, acertar_p2):
        return self.client.post(
            reverse("api_tentativas", args=[self.quiz.id]),
            {
                f"pergunta_{self.p1.id}": self.alternativa(self.p1, acertar_p1).id,
                f"pergunta_{self.p2.id}": self.alternativa(self.p2, acertar_p2).id,
            },
        )

    # Critério: ao cadastrar uma fase, os dois quizzes aparecem automaticamente
    def test_cadastrar_fase_cria_os_dois_quizzes(self):
        self.client.force_login(self.mentora)
        self.client.post(reverse("fase_nova"), {"numero": 5, "nome": "Reino das condições", "descricao": ""})
        fase = Fase.objects.get(numero=5)
        self.assertCountEqual(fase.quizzes.values_list("tipo", flat=True), ["teorico", "pratico"])

    # Critério: a mentora consegue criar uma pergunta com imagem e marcar a alternativa correta
    def test_mentora_cria_pergunta_com_imagem_e_correta(self):
        self.client.force_login(self.mentora)
        quiz = self.fase.quizzes.get(tipo=Quiz.Tipo.PRATICO)
        buffer = io.BytesIO()
        Image.new("RGB", (8, 8), "white").save(buffer, "PNG")
        resposta = self.client.post(
            reverse("quiz_editar", args=[quiz.id]),
            {
                "enunciado": "Qual bloco completa o programa?",
                "imagem": SimpleUploadedFile("blocos.png", buffer.getvalue(), content_type="image/png"),
                "alternativa_a": "quando clicar",
                "alternativa_b": "chamar tela",
                "correta": "B",
            },
        )
        self.assertRedirects(resposta, reverse("quiz_editar", args=[quiz.id]))
        pergunta = quiz.perguntas.get()
        self.assertTrue(pergunta.imagem)
        self.assertEqual(pergunta.alternativas.get(correta=True).texto, "chamar tela")

    def test_correta_nao_pode_ser_alternativa_vazia(self):
        self.client.force_login(self.mentora)
        quiz = self.fase.quizzes.get(tipo=Quiz.Tipo.PRATICO)
        self.client.post(
            reverse("quiz_editar", args=[quiz.id]),
            {"enunciado": "x", "alternativa_a": "a", "alternativa_b": "b", "correta": "C"},
        )
        self.assertFalse(quiz.perguntas.exists())

    # Critério: um quiz não liberado não aparece para a aluna.
    # Enquanto a #17 (liberações) não entra, "liberado" = quiz com perguntas.
    def test_quiz_sem_perguntas_nao_aparece_para_a_aluna(self):
        self.client.force_login(self.aluna)
        pratico = self.fase.quizzes.get(tipo=Quiz.Tipo.PRATICO)
        pagina = self.client.get(reverse("fase_aluna", args=[self.fase.id]))
        self.assertContains(pagina, reverse("quiz_responder", args=[self.quiz.id]))
        self.assertNotContains(pagina, reverse("quiz_responder", args=[pratico.id]))
        self.assertEqual(self.client.get(reverse("quiz_responder", args=[pratico.id])).status_code, 404)

    def test_fase_sem_quiz_disponivel_nao_aparece(self):
        vazia = Fase.objects.create(numero=9, nome="Fase vazia")
        self.client.force_login(self.aluna)
        self.assertNotContains(self.client.get(reverse("aluna_dashboard")), "Fase vazia")
        self.assertEqual(self.client.get(reverse("fase_aluna", args=[vazia.id])).status_code, 404)

    # Critério: ao terminar, a aluna vê os acertos e erros
    def test_aluna_ve_acertos_e_erros(self):
        self.client.force_login(self.aluna)
        resposta = self.responder(acertar_p1=True, acertar_p2=False)
        tentativa = Tentativa.objects.get()
        self.assertRedirects(resposta, f"{reverse('quiz_resultado', args=[self.quiz.id])}?tentativa={tentativa.id}")
        self.assertEqual((tentativa.acertos, tentativa.total), (1, 2))
        pagina = self.client.get(resposta.url)
        self.assertContains(pagina, "Acertou ✓")
        self.assertContains(pagina, "Errou ✗")

    # Critério: refazer não muda a nota oficial
    def test_refazer_nao_muda_a_nota_oficial(self):
        self.client.force_login(self.aluna)
        self.responder(acertar_p1=False, acertar_p2=False)
        self.responder(acertar_p1=True, acertar_p2=True)
        oficial = Tentativa.objects.get(oficial=True)
        self.assertEqual(oficial.acertos, 0)
        self.assertEqual(Tentativa.objects.filter(aluna=self.aluna).count(), 2)
        pagina = self.client.get(reverse("quiz_resultado", args=[self.quiz.id]))
        self.assertContains(pagina, "Esta tentativa (treino)")

    def test_respostas_incompletas_nao_sao_salvas(self):
        self.client.force_login(self.aluna)
        resposta = self.client.post(
            reverse("api_tentativas", args=[self.quiz.id]),
            {f"pergunta_{self.p1.id}": self.alternativa(self.p1, True).id},
        )
        self.assertRedirects(resposta, reverse("quiz_responder", args=[self.quiz.id]))
        self.assertFalse(Tentativa.objects.exists())

    def test_alternativa_de_outra_pergunta_e_recusada(self):
        self.client.force_login(self.aluna)
        self.client.post(
            reverse("api_tentativas", args=[self.quiz.id]),
            {
                f"pergunta_{self.p1.id}": self.alternativa(self.p2, True).id,
                f"pergunta_{self.p2.id}": self.alternativa(self.p2, True).id,
            },
        )
        self.assertFalse(Tentativa.objects.exists())

    def test_api_json(self):
        self.client.force_login(self.aluna)
        url = reverse("api_tentativas", args=[self.quiz.id])
        corpo = {"respostas": {str(self.p1.id): self.alternativa(self.p1, True).id,
                               str(self.p2.id): self.alternativa(self.p2, True).id}}
        criada = self.client.post(url, json.dumps(corpo), content_type="application/json")
        self.assertEqual(criada.status_code, 201)
        self.assertEqual(criada.json()["acertos"], 2)
        self.assertTrue(criada.json()["oficial"])
        lista = self.client.get(url).json()["tentativas"]
        self.assertEqual(len(lista), 1)

    def test_aluna_so_ve_as_proprias_tentativas(self):
        self.client.force_login(self.aluna)
        self.responder(True, True)
        tentativa = Tentativa.objects.get()
        outra = self.criar_usuaria("outra@example.org", PerfilUsuario.Tipo.ALUNA)
        self.client.force_login(outra)
        url = f"{reverse('quiz_resultado', args=[self.quiz.id])}?tentativa={tentativa.id}"
        self.assertEqual(self.client.get(url).status_code, 404)

    def test_mentora_e_levada_para_a_area_administrativa(self):
        self.client.force_login(self.mentora)
        resposta = self.client.get(reverse("quiz_responder", args=[self.quiz.id]))
        self.assertRedirects(resposta, reverse("admin_alunas"))