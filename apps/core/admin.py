from django.contrib import admin
from django.contrib.auth import get_user_model
from django.contrib.auth.admin import UserAdmin

from .forms import AdminEntrarForm
from .models import Perfil

User = get_user_model()


class PerfilInline(admin.StackedInline):
    model = Perfil
    can_delete = False
    extra = 0


@admin.register(Perfil)
class PerfilAdmin(admin.ModelAdmin):
    list_display = ("usuario", "cargo", "unidade", "telefone", "criado_em")
    list_filter = ("cargo", "unidade")
    search_fields = ("usuario__first_name", "usuario__last_name", "usuario__email")


# o login do /admin/ usa o mesmo limite de tentativas do /entrar/
admin.site.login_form = AdminEntrarForm

admin.site.unregister(User)


@admin.register(User)
class UsuarioAdmin(UserAdmin):
    inlines = [PerfilInline]
    list_display = ("username", "email", "first_name", "last_name", "is_active", "is_staff", "date_joined")
    ordering = ("is_active", "-date_joined")  # cadastros aguardando aprovação aparecem primeiro
    actions = ["aprovar_cadastros", "incluir_na_equipe_de_resposta"]

    @admin.action(description="Aprovar cadastros selecionados")
    def aprovar_cadastros(self, request, queryset):
        n = queryset.filter(is_active=False).update(is_active=True)
        self.message_user(request, f"{n} cadastro(s) aprovado(s).")

    @admin.action(description="Incluir na Equipe de resposta (pode mudar alertas e registrar ações)")
    def incluir_na_equipe_de_resposta(self, request, queryset):
        from django.contrib.auth.models import Group
        grupo = Group.objects.get(name="Equipe de resposta")
        for usuario in queryset:
            usuario.groups.add(grupo)
        self.message_user(request, f"{queryset.count()} usuário(s) incluído(s) na Equipe de resposta.")
