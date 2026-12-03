"""Nome, iniciais e cargo de quem está logado, para a barra lateral e o topo."""


def usuario(request):
    u = getattr(request, "user", None)
    if not u or not u.is_authenticated:
        return {}
    nome = u.get_full_name() or u.get_username()
    partes = nome.replace("@", " ").split()
    iniciais = (partes[0][0] + (partes[-1][0] if len(partes) > 1 else "")).upper() if partes else "?"
    perfil = getattr(u, "perfil", None)
    return {
        "usuario_nome": nome,
        "usuario_iniciais": iniciais,
        "usuario_cargo": perfil.get_cargo_display() if perfil else ("Administrador(a)" if u.is_staff else "Usuário(a)"),
    }
