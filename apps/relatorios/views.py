"""Relatórios: tela de montagem e a API com os números reais do período."""

from datetime import date, timedelta

from django.http import JsonResponse
from django.shortcuts import render

from . import servicos

LIMITE_DIAS = 366


def relatorios_view(request):
    hoje = date.today()
    return render(request, "relatorios/relatorios.html", {
        "inicio_padrao": (hoje - timedelta(days=29)).isoformat(), "fim_padrao": hoje.isoformat(),
        "distritos": servicos.DISTRITOS,
    })


def api_relatorio(request):
    try:
        inicio = date.fromisoformat(request.GET.get("inicio", ""))
        fim = date.fromisoformat(request.GET.get("fim", ""))
    except ValueError:
        return JsonResponse({"erro": "Informe as datas no formato AAAA-MM-DD."}, status=400)
    if inicio > fim:
        return JsonResponse({"erro": "A data inicial não pode ser maior que a data final."}, status=400)
    if fim > date.today():
        return JsonResponse({"erro": "As datas não podem ser posteriores a hoje."}, status=400)
    if (fim - inicio).days >= LIMITE_DIAS:
        return JsonResponse({"erro": "Escolha um período de até 1 ano."}, status=400)
    return JsonResponse(servicos.montar(inicio, fim, request.GET.get("distrito", "")))
