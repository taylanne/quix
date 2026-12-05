from django.conf import settings

from .models import PerfilUsuario


def get_or_create_profile(user):
    tipo = (
        PerfilUsuario.Tipo.MENTORA
        if user.is_staff or user.is_superuser
        else PerfilUsuario.Tipo.ALUNA
    )
    return PerfilUsuario.objects.get_or_create(
        usuario=user,
        defaults={"tipo": tipo},
    )


def is_developer(user):
    allowed_emails = getattr(settings, "QUIX_DEVELOPER_EMAILS", ())
    if not user.is_authenticated:
        return False
    if user.email.casefold() in allowed_emails:
        return True
    return is_approved_account(user)


def is_approved_account(user):
    if not user.is_authenticated or not user.is_active or user.is_superuser:
        return False
    perfil = PerfilUsuario.objects.filter(
        usuario=user,
        cadastro_pendente=False,
    ).first()
    if perfil is None:
        return False
    if perfil.tipo == PerfilUsuario.Tipo.ALUNA:
        return not user.is_staff
    return perfil.tipo == PerfilUsuario.Tipo.MENTORA and user.is_staff


def is_mentor(user):
    if not user.is_authenticated:
        return False
    if user.is_superuser:
        return True
    return PerfilUsuario.objects.filter(
        usuario=user,
        tipo=PerfilUsuario.Tipo.MENTORA,
    ).exists()
