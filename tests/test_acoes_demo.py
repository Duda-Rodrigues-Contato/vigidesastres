import pytest
from django.core.management import call_command

from apps.alertas.models import AcaoResposta, Alerta


@pytest.mark.django_db
def test_cria_sem_duplicar_e_remove_so_as_de_demonstracao():
    Alerta.objects.create(titulo="Calor — DS VI", tipo="Calor", nivel="MÉDIO", distrito="DS VI", motivo="x", chave="c6")
    real = AcaoResposta.objects.create(nome="Ação de verdade", distrito="DS I", data="2026-01-10")
    call_command("acoes_demo")
    call_command("acoes_demo")  # rodar de novo não duplica
    demo = AcaoResposta.objects.filter(responsavel="Demonstração")
    assert demo.count() == 7 and demo.filter(alerta__distrito="DS VI").exists()
    call_command("acoes_demo", "--remover")
    assert list(AcaoResposta.objects.all()) == [real]
