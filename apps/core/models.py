"""Perfil de quem usa o Sentinela: cargo e unidade, além do usuário do Django."""

from django.conf import settings
from django.db import models

from dominio.distritos import ROMANOS


class Perfil(models.Model):
    class Cargo(models.TextChoices):
        GESTOR = "gestor", "Gestor(a)"
        COORDENADOR = "coordenador", "Coordenador(a) de distrito"
        TECNICO = "tecnico", "Técnico(a) de vigilância"
        ANALISTA = "analista", "Analista de dados"
        DEFESA_CIVIL = "defesa_civil", "Agente da Defesa Civil"
        OUTRO = "outro", "Outro"

    UNIDADES = [
        ("sms", "Secretaria de Saúde · nível central"),
        *[(f"ds{i}", f"Distrito Sanitário {r}") for i, r in enumerate(ROMANOS, start=1)],
        ("defesa_civil", "Defesa Civil do Recife"),
        ("outra", "Outra instituição"),
    ]

    usuario = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="perfil")
    cargo = models.CharField(max_length=20, choices=Cargo.choices, default=Cargo.OUTRO)
    unidade = models.CharField(max_length=20, choices=UNIDADES, default="sms")
    telefone = models.CharField(max_length=20, blank=True)
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "perfil"
        verbose_name_plural = "perfis"

    def __str__(self):
        return f"{self.usuario.get_full_name() or self.usuario.username} · {self.get_cargo_display()}"
