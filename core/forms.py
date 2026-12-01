from django import forms
from django.contrib.auth import get_user_model
from .models import Fase
User = get_user_model()


class AlunaForm(forms.Form):
    nome = forms.CharField(max_length=150, label="Nome")
    email = forms.EmailField(label="E-mail")

    def __init__(self, *args, usuario=None, **kwargs):
        self.usuario = usuario
        super().__init__(*args, **kwargs)

    def clean_email(self):
        email = self.cleaned_data["email"].strip().casefold()
        users = User.objects.filter(email__iexact=email)
        if self.usuario:
            users = users.exclude(pk=self.usuario.pk)
        if users.exists():
            raise forms.ValidationError("Já existe uma conta cadastrada com este e-mail.")
        return email


class LocalLoginForm(forms.Form):
    email = forms.EmailField(label="E-mail")
    password = forms.CharField(
        label="Senha",
        strip=False,
        widget=forms.PasswordInput,
    )


ESTILO_CAMPO = "w-full border rounded-lg px-3 py-2 focus:outline-none focus:ring-2 focus:ring-brand"


class FaseForm(forms.ModelForm):
    class Meta:
        model = Fase
        fields = ["numero", "nome", "descricao"]
        labels = {"numero": "Número", "nome": "Nome", "descricao": "Descrição"}
        widgets = {
            "numero": forms.NumberInput(attrs={"class": ESTILO_CAMPO}),
            "nome": forms.TextInput(attrs={"class": ESTILO_CAMPO}),
            "descricao": forms.Textarea(attrs={"class": ESTILO_CAMPO, "rows": 3}),
        }


ESTILO_TEXTO = "w-full border rounded-lg px-3 py-2 focus:outline-none focus:ring-2 focus:ring-brand"

LETRAS = ["A", "B", "C", "D"]


class PerguntaForm(forms.Form):
    """Uma pergunta de múltipla escolha com até 4 alternativas (mínimo 2)."""

    enunciado = forms.CharField(
        label="Enunciado",
        widget=forms.Textarea(attrs={"class": ESTILO_TEXTO, "rows": 3}),
    )
    imagem = forms.ImageField(
        label="Imagem (opcional)",
        required=False,
        help_text="Print dos blocos ou da tela do App Inventor / Blockly.",
    )
    alternativa_a = forms.CharField(label="Alternativa A", max_length=255,
                                    widget=forms.TextInput(attrs={"class": ESTILO_TEXTO}))
    alternativa_b = forms.CharField(label="Alternativa B", max_length=255,
                                    widget=forms.TextInput(attrs={"class": ESTILO_TEXTO}))
    alternativa_c = forms.CharField(label="Alternativa C", max_length=255, required=False,
                                    widget=forms.TextInput(attrs={"class": ESTILO_TEXTO}))
    alternativa_d = forms.CharField(label="Alternativa D", max_length=255, required=False,
                                    widget=forms.TextInput(attrs={"class": ESTILO_TEXTO}))
    correta = forms.ChoiceField(
        label="Alternativa correta",
        choices=[(letra, letra) for letra in LETRAS],
        widget=forms.RadioSelect,
    )
    remover_imagem = forms.BooleanField(label="Remover a imagem atual", required=False)

    def clean(self):
        dados = super().clean()
        correta = dados.get("correta")
        if correta and not (dados.get(f"alternativa_{correta.lower()}") or "").strip():
            self.add_error("correta", "A alternativa marcada como correta está vazia.")
        return dados

    def alternativas(self):
        """Lista de (texto, correta) só com as alternativas preenchidas."""
        correta = self.cleaned_data["correta"]
        return [
            (self.cleaned_data[f"alternativa_{letra.lower()}"].strip(), letra == correta)
            for letra in LETRAS
            if (self.cleaned_data.get(f"alternativa_{letra.lower()}") or "").strip()
        ]

    @classmethod
    def dados_iniciais(cls, pergunta):
        """Preenche o formulário com uma pergunta já existente (para editar)."""
        iniciais = {"enunciado": pergunta.enunciado}
        for letra, alternativa in zip(LETRAS, pergunta.alternativas.all()):
            iniciais[f"alternativa_{letra.lower()}"] = alternativa.texto
            if alternativa.correta:
                iniciais["correta"] = letra
        return iniciais