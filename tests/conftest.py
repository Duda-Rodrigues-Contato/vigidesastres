import mongomock
import pytest
from pymongo import UpdateOne

from etl.destinos.mongo import MongoDestino


def _bulk_write_compativel(self, operacoes, **kwargs):
    """O mongomock é mais antigo que o pymongo 4.x atual e não aceita o
    lote de UpdateOne que o pymongo novo monta. Só para os testes, aplica
    as operações uma a uma. No Atlas de verdade, o bulk_write funciona."""
    for op in operacoes:
        if isinstance(op, UpdateOne):
            self.update_one(op._filter, op._doc, upsert=op._upsert)
        else:
            raise NotImplementedError(f"adaptador de teste não cobre {type(op).__name__}")


@pytest.fixture
def client(client, django_user_model, db):
    """O site inteiro exige login: o `client` dos testes já entra logado.
    Para testar a tela de login, use `anonimo`."""
    from django.contrib.auth.models import Group
    usuario = django_user_model.objects.create_user("teste@sentinela.local", "teste@sentinela.local", "Senha-de-teste-123")
    usuario.groups.add(Group.objects.get(name="Equipe de resposta"))  # pode mudar alertas e registrar ações
    client.force_login(usuario)
    return client


@pytest.fixture(autouse=True)
def _cache_limpo():
    """Os contadores de tentativas de login ficam no cache em memória: um teste não vaza para o outro."""
    from django.core.cache import cache
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def anonimo(db):
    from django.test import Client
    return Client()


@pytest.fixture
def cliente(monkeypatch):
    monkeypatch.setattr(mongomock.collection.Collection, "bulk_write", _bulk_write_compativel)
    return mongomock.MongoClient()


@pytest.fixture
def destino(cliente):
    """Destino real, sobre um MongoDB em memória: nada vai para o Atlas."""
    return MongoDestino(cliente=cliente)
