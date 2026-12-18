"""Quem mudou o status do alerta e o grupo "Equipe de resposta" (pode mudar alertas e registrar ações)."""

from django.db import migrations, models

GRUPO = "Equipe de resposta"
PERMISSOES = [("alertas", "change_alerta"), ("alertas", "add_acaoresposta"), ("alertas", "change_acaoresposta")]


def criar_grupo(apps, schema_editor):
    # As permissões só nascem no post_migrate: cria antes, para poder ligar ao grupo.
    from django.contrib.auth.management import create_permissions
    for config in apps.get_app_configs():
        config.models_module = True
        create_permissions(config, verbosity=0)
        config.models_module = None
    Group = apps.get_model("auth", "Group")
    Permission = apps.get_model("auth", "Permission")
    grupo, _ = Group.objects.get_or_create(name=GRUPO)
    for app, codigo in PERMISSOES:
        grupo.permissions.add(Permission.objects.get(content_type__app_label=app, codename=codigo))


def remover_grupo(apps, schema_editor):
    apps.get_model("auth", "Group").objects.filter(name=GRUPO).delete()


class Migration(migrations.Migration):

    dependencies = [
        ("alertas", "0001_initial"),
        ("auth", "0012_alter_user_first_name_max_length"),
        ("contenttypes", "0002_remove_content_type_name"),
    ]

    operations = [
        migrations.AddField(
            model_name="alerta",
            name="atualizado_por",
            field=models.CharField(blank=True, help_text="Quem mudou o status pela última vez", max_length=150),
        ),
        migrations.RunPython(criar_grupo, remover_grupo),
    ]
