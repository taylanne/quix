from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError

from .models import Fase, PerfilUsuario, Quiz, Turma

User = get_user_model()

ESTILO_CAMPO = (
    "w-full rounded-lg border border-gray-300 px-3 py-2 "
    "focus:border-brand focus:outline-none focus:ring-2 focus:ring-brand/30"
)


class AlunaForm(forms.Form):
    nome = forms.CharField(
        max_length=150,
        label="Nome completo",
        widget=forms.TextInput(
            attrs={"class": ESTILO_CAMPO, "autocomplete": "name"}
        ),
    )
    email = forms.EmailField(
        label="E-mail",
        widget=forms.EmailInput(
            attrs={"class": ESTILO_CAMPO, "autocomplete": "email"}
        ),
    )
    turma = forms.ModelChoiceField(
        queryset=Turma.objects.none(),
        required=False,
        label="Turma",
        empty_label="Sem turma",
        help_text="Escolha a turma da aluna ou deixe sem turma por enquanto.",
        widget=forms.Select(attrs={"class": ESTILO_CAMPO}),
    )

    def __init__(self, *args, usuario=None, **kwargs):
        self.usuario = usuario
        super().__init__(*args, **kwargs)
        self.fields["turma"].queryset = Turma.objects.all()

    def clean_email(self):
        email = self.cleaned_data["email"].strip().casefold()
        users = User.objects.filter(email__iexact=email)
        if self.usuario:
            users = users.exclude(pk=self.usuario.pk)
        if users.exists():
            raise forms.ValidationError("Já existe uma conta cadastrada com este e-mail.")
        return email


class TurmaForm(forms.ModelForm):
    class Meta:
        model = Turma
        fields = ["nome"]
        labels = {"nome": "Nome da turma"}
        widgets = {
            "nome": forms.TextInput(
                attrs={"class": ESTILO_CAMPO, "autocomplete": "off"}
            ),
        }

    def clean_nome(self):
        nome = self.cleaned_data["nome"].strip()
        turmas_com_mesmo_nome = Turma.objects.filter(nome__iexact=nome)
        if self.instance.pk:
            turmas_com_mesmo_nome = turmas_com_mesmo_nome.exclude(
                pk=self.instance.pk
            )
        if turmas_com_mesmo_nome.exists():
            raise forms.ValidationError("Já existe uma turma com esse nome.")
        return nome


def _campo_data_liberacao():
    # <input type="date"> e a API enviam a data no formato ISO (AAAA-MM-DD)
    return forms.DateField(
        label="Data de liberação",
        input_formats=["%Y-%m-%d"],
        widget=forms.DateInput(
            format="%Y-%m-%d",
            attrs={"type": "date", "class": ESTILO_CAMPO},
        ),
    )


class DataLiberacaoForm(forms.Form):
    data = _campo_data_liberacao()


class LiberacaoForm(DataLiberacaoForm):
    quiz = forms.ModelChoiceField(
        queryset=Quiz.objects.none(),
        label="Quiz",
        widget=forms.Select(attrs={"class": ESTILO_CAMPO}),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["quiz"].queryset = Quiz.objects.select_related("fase")


class LocalLoginForm(forms.Form):
    email = forms.EmailField(
        label="E-mail",
        widget=forms.EmailInput(attrs={"class": ESTILO_CAMPO, "autocomplete": "email"}),
    )
    password = forms.CharField(
        label="Senha",
        strip=False,
        widget=forms.PasswordInput(
            attrs={"class": ESTILO_CAMPO, "autocomplete": "current-password"}
        ),
    )


class MentoraResponsavelChoiceField(forms.ModelChoiceField):
    def label_from_instance(self, perfil):
        nome = perfil.usuario.get_full_name().strip()
        return nome or "Mentora sem nome"


class FotoPerfilForm(forms.Form):
    foto = forms.ImageField(
        label="Foto de perfil",
        widget=forms.FileInput(
            attrs={"accept": "image/*", "class": "peer sr-only"}
        ),
    )

    def clean_foto(self):
        foto = self.cleaned_data["foto"]
        if foto.size > 5 * 1024 * 1024:
            raise forms.ValidationError("A foto deve ter no máximo 5 MB.")
        return foto


class CadastroForm(forms.Form):
    tipo_solicitado = forms.ChoiceField(
        label="Tipo de cadastro",
        choices=[
            (PerfilUsuario.Tipo.ALUNA, "Aluna"),
            (PerfilUsuario.Tipo.MENTORA, "Mentora"),
        ],
        initial=PerfilUsuario.Tipo.ALUNA,
        widget=forms.RadioSelect(attrs={"class": "h-4 w-4 accent-brand"}),
    )
    mentora_responsavel = MentoraResponsavelChoiceField(
        queryset=PerfilUsuario.objects.none(),
        label="Mentora responsável",
        empty_label="Selecione uma mentora",
        required=False,
        widget=forms.Select(attrs={"class": ESTILO_CAMPO}),
    )
    nome = forms.CharField(
        max_length=150,
        label="Nome completo",
        widget=forms.TextInput(attrs={"class": ESTILO_CAMPO, "autocomplete": "name"}),
    )
    email = forms.EmailField(
        label="E-mail",
        widget=forms.EmailInput(attrs={"class": ESTILO_CAMPO, "autocomplete": "email"}),
    )
    password = forms.CharField(
        label="Senha",
        strip=False,
        widget=forms.PasswordInput(
            attrs={"class": ESTILO_CAMPO, "autocomplete": "new-password"}
        ),
    )
    password_confirmation = forms.CharField(
        label="Confirme a senha",
        strip=False,
        widget=forms.PasswordInput(
            attrs={"class": ESTILO_CAMPO, "autocomplete": "new-password"}
        ),
    )

    def __init__(self, *args, mentoras=None, **kwargs):
        super().__init__(*args, **kwargs)
        if mentoras is not None:
            self.fields["mentora_responsavel"].queryset = mentoras

    def clean_email(self):
        email = self.cleaned_data["email"].strip().casefold()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("Já existe uma conta cadastrada com este e-mail.")
        return email

    def clean(self):
        cleaned_data = super().clean()
        password = cleaned_data.get("password")
        confirmation = cleaned_data.get("password_confirmation")
        if password and confirmation and password != confirmation:
            self.add_error("password_confirmation", "As senhas não coincidem.")
        if password:
            nome = cleaned_data.get("nome", "").strip().split(maxsplit=1)
            user = User(
                username=cleaned_data.get("email", ""),
                email=cleaned_data.get("email", ""),
                first_name=nome[0] if nome else "",
                last_name=nome[1] if len(nome) > 1 else "",
            )
            try:
                validate_password(password, user)
            except ValidationError as error:
                self.add_error("password", error)
        tipo_solicitado = cleaned_data.get("tipo_solicitado")
        if tipo_solicitado == PerfilUsuario.Tipo.ALUNA:
            if not cleaned_data.get("mentora_responsavel"):
                self.add_error(
                    "mentora_responsavel",
                    "Selecione uma mentora para receber sua solicitação.",
                )
        elif tipo_solicitado == PerfilUsuario.Tipo.MENTORA:
            cleaned_data["mentora_responsavel"] = None
        return cleaned_data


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