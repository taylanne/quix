from django.conf import settings
from django.db import models
from django.utils import timezone


class Turma(models.Model):
    nome = models.CharField(max_length=100, unique=True)

    class Meta:
        ordering = ["nome"]

    def __str__(self):
        return self.nome


class PerfilUsuario(models.Model):
    class Tipo(models.TextChoices):
        ALUNA = "aluna", "Aluna"
        MENTORA = "mentora", "Mentora"

    usuario = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="perfil",
    )
    foto = models.ImageField(upload_to="perfis/", blank=True)
    tipo = models.CharField(max_length=10, choices=Tipo.choices, default=Tipo.ALUNA)
    cadastro_pendente = models.BooleanField(default=True)
    mentora_responsavel = models.ForeignKey(
        "self",
        on_delete=models.SET_NULL,
        related_name="cadastros_para_aprovar",
        null=True,
        blank=True,
    )
    turma = models.ForeignKey(
        Turma,
        on_delete=models.PROTECT,
        related_name="perfis",
        null=True,
        blank=True,
    )

    def __str__(self):
        return f"{self.usuario} ({self.get_tipo_display()})"


class Fase(models.Model):
    numero = models.PositiveIntegerField(unique=True)
    nome = models.CharField(max_length=100)
    descricao = models.TextField(blank=True)

    class Meta:
        ordering = ["numero"]

    def __str__(self):
        return f"Fase {self.numero}: {self.nome}"

    def save(self, *args, **kwargs):
        nova = self._state.adding
        super().save(*args, **kwargs)
        if nova:
            # Toda fase nasce com um quiz teórico e um prático, vazios
            Quiz.objects.create(fase=self, tipo=Quiz.Tipo.TEORICO)
            Quiz.objects.create(fase=self, tipo=Quiz.Tipo.PRATICO)


class Quiz(models.Model):
    class Tipo(models.TextChoices):
        TEORICO = "teorico", "Teórico"
        PRATICO = "pratico", "Prático"

    fase = models.ForeignKey(Fase, on_delete=models.CASCADE, related_name="quizzes")
    tipo = models.CharField(max_length=10, choices=Tipo.choices)

    class Meta:
        ordering = ["fase__numero", "-tipo"]
        verbose_name_plural = "quizzes"
        constraints = [
            models.UniqueConstraint(fields=["fase", "tipo"], name="um_quiz_de_cada_tipo_por_fase"),
        ]

    def __str__(self):
        return f"{self.fase} - {self.get_tipo_display()}"


class LiberacaoQuerySet(models.QuerySet):
    def disponiveis(self):
        """Liberações cuja data já chegou.

        "Hoje" vale no fuso do projeto (TIME_ZONE = America/Sao_Paulo), então um quiz
        liberado para amanhã só passa a valer à meia-noite de Brasília, e não à de UTC.
        """
        return self.filter(data__lte=timezone.localdate())


class Liberacao(models.Model):
    """Libera um quiz para uma turma a partir de uma data (uma por quiz e turma)."""

    turma = models.ForeignKey(Turma, on_delete=models.CASCADE, related_name="liberacoes")
    quiz = models.ForeignKey(Quiz, on_delete=models.CASCADE, related_name="liberacoes")
    data = models.DateField()

    objects = LiberacaoQuerySet.as_manager()

    class Meta:
        ordering = ["data", "quiz__fase__numero", "-quiz__tipo"]
        verbose_name = "liberação"
        verbose_name_plural = "liberações"
        constraints = [
            models.UniqueConstraint(fields=["turma", "quiz"], name="um_quiz_liberado_uma_vez_por_turma"),
        ]

    def __str__(self):
        return f"{self.quiz} - {self.turma} ({self.data:%d/%m/%Y})"

    @property
    def disponivel(self):
        return self.data <= timezone.localdate()


class Pergunta(models.Model):
    quiz = models.ForeignKey(Quiz, on_delete=models.CASCADE, related_name="perguntas")
    enunciado = models.TextField()
    imagem = models.ImageField(upload_to="perguntas/", blank=True)
    ordem = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["quiz", "ordem", "id"]

    def __str__(self):
        return self.enunciado[:50]


class Alternativa(models.Model):
    pergunta = models.ForeignKey(Pergunta, on_delete=models.CASCADE, related_name="alternativas")
    texto = models.CharField(max_length=255)
    correta = models.BooleanField(default=False)

    def __str__(self):
        return self.texto


class Tentativa(models.Model):
    aluna = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="tentativas")
    quiz = models.ForeignKey(Quiz, on_delete=models.CASCADE, related_name="tentativas")
    acertos = models.PositiveIntegerField(default=0)
    total = models.PositiveIntegerField(default=0)
    oficial = models.BooleanField(default=False, editable=False)
    criada_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-criada_em"]

    def __str__(self):
        return f"{self.aluna} - {self.quiz} ({self.acertos}/{self.total})"

    def save(self, *args, **kwargs):
        if self._state.adding:
            # Só a primeira tentativa da aluna neste quiz vale como nota oficial
            ja_tentou = Tentativa.objects.filter(aluna=self.aluna, quiz=self.quiz).exists()
            self.oficial = not ja_tentou
        super().save(*args, **kwargs)


class Resposta(models.Model):
    tentativa = models.ForeignKey(Tentativa, on_delete=models.CASCADE, related_name="respostas")
    pergunta = models.ForeignKey(Pergunta, on_delete=models.CASCADE)
    alternativa = models.ForeignKey(Alternativa, on_delete=models.CASCADE)

    @property
    def correta(self):
        return self.alternativa.correta
