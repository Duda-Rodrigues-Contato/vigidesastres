"""Cria a tabela do cache no banco (CACHES em settings.py), usada pelo limite de tentativas de login.

Na Vercel não há etapa de "release": a tabela nasce junto com o `python manage.py migrate`.
"""

from django.core.management import call_command
from django.db import migrations


def criar_tabela(apps, schema_editor):
    call_command("createcachetable", database=schema_editor.connection.alias, verbosity=0)


class Migration(migrations.Migration):

    dependencies = [("core", "0001_initial")]

    operations = [migrations.RunPython(criar_tabela, migrations.RunPython.noop)]
