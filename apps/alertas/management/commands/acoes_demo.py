"""Ações de exemplo para demonstrar as telas de Ações, Dashboard e Relatórios.

    python manage.py acoes_demo            # cria (rodar de novo não duplica)
    python manage.py acoes_demo --remover  # apaga só as de demonstração

Todas ficam com responsável "Demonstração", para não se misturarem com ações reais.
"""

from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.alertas.models import AcaoResposta, Alerta

MARCA = "Demonstração"

# (dias atrás, nome, equipe, distrito, status, liga ao alerta de calor do distrito?)
ACOES = [
    (0, "Ponto de hidratação e orientação sobre calor na Policlínica", "Atenção Básica", "DS VI", "andamento", True),
    (0, "Busca ativa de idosos acamados durante a onda de calor", "Agentes Comunitários de Saúde", "DS II", "andamento", True),
    (1, "Orientação sobre calor nas unidades de saúde da família", "Vigilância em Saúde", "DS VII", "andamento", True),
    (3, "Mutirão de eliminação de focos do Aedes aegypti", "Vigilância Ambiental", "DS III", "concluida", False),
    (5, "Aplicação de larvicida em pontos estratégicos", "Vigilância Ambiental", "DS IV", "concluida", False),
    (8, "Vistoria em encosta com risco de deslizamento", "Defesa Civil", "DS VII", "concluida", False),
    (12, "Limpeza de canaletas antes das chuvas", "Emlurb / Defesa Civil", "DS I", "concluida", False),
]


class Command(BaseCommand):
    help = "Cria (ou remove, com --remover) ações de demonstração marcadas como 'Demonstração'."

    def add_arguments(self, parser):
        parser.add_argument("--remover", action="store_true", help="apaga as ações de demonstração")

    def handle(self, *args, remover=False, **kwargs):
        if remover:
            n, _ = AcaoResposta.objects.filter(responsavel=MARCA).delete()
            self.stdout.write(self.style.SUCCESS(f"{n} ações de demonstração removidas."))
            return
        hoje = timezone.localdate()
        criadas = 0
        for dias, nome, equipe, distrito, status, liga in ACOES:
            alerta = (Alerta.objects.filter(distrito=distrito, tipo="Calor").exclude(status=Alerta.Status.ENCERRADO).first()
                      if liga else None)
            _, nova = AcaoResposta.objects.update_or_create(
                nome=nome, responsavel=MARCA,
                defaults={"equipe": equipe, "distrito": distrito, "data": hoje - timedelta(days=dias),
                          "status": status, "alerta": alerta})
            criadas += nova
        self.stdout.write(self.style.SUCCESS(
            f"{len(ACOES)} ações de demonstração prontas ({criadas} novas). Para apagar: python manage.py acoes_demo --remover"))
