from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_required
from django.contrib.messages.views import SuccessMessageMixin
from urllib.parse import urlencode

from django.http import JsonResponse
from django.shortcuts import get_object_or_404, render, redirect
from django.urls import reverse, reverse_lazy
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST
from .avatares import opciones_de
from .forms import PerfilForm, RegistroForm
from .perfil import actividad_de, gema_favorita_de, moods_de, top_lugares_de
from visitas.models import Resena
from fidelidad.models import ProgresoFidelidad
from locales.models import Local
from logros.presentacion import catalogo_de
from logros.servicios import evaluar_logros
from logros.models import LogroUsuario
from .models import PerfilUsuario, QuieroIr
from .pasaporte import coleccion_de, proxima_meta, rango_de


def registro(request):
    if request.user.is_authenticated:
        return redirect('home')

    next_url = request.POST.get('next') or request.GET.get('next') or 'home'
    # Solo se acepta un destino dentro de este mismo sitio (evita open redirect).
    if not url_has_allowed_host_and_scheme(
        next_url, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        next_url = 'home'
    ref_slug = request.POST.get('ref') or request.GET.get('ref')
    codigo_inv = (request.POST.get('inv') or request.GET.get('inv') or '').strip().upper()

    if request.method == 'POST':
        form = RegistroForm(request.POST)
        if form.is_valid():
            user = form.save()
            if ref_slug:
                local_referente = Local.objects.filter(slug=ref_slug).first()
                if local_referente:
                    user.perfilusuario.referido_por = local_referente
                    user.perfilusuario.save()
            if codigo_inv:
                invitador = PerfilUsuario.objects.filter(codigo_invitacion=codigo_inv).exclude(user=user).first()
                if invitador:
                    user.perfilusuario.invitado_por = invitador.user
                    user.perfilusuario.save()
            login(request, user)
            evaluar_logros(user, 'registro')
            return redirect(next_url)
    else:
        form = RegistroForm()

    return render(request, 'usuarios/registro.html', {'form': form})


@require_POST
def alternar_quiero_ir(request, slug):
    """Guarda o quita un lugar de "Quiero ir".

    Desde el navegador (fetch) responde JSON; sin JavaScript, el formulario recarga la
    página de donde vino. Un lugar ya cumplido que se vuelve a guardar queda pendiente
    otra vez ("quiero volver").
    """
    local = get_object_or_404(Local, slug=slug, activo=True)
    con_fetch = request.headers.get('X-Requested-With') == 'fetch'
    destino = request.POST.get('next', '')
    if not url_has_allowed_host_and_scheme(destino, allowed_hosts={request.get_host()},
                                           require_https=request.is_secure()):
        destino = reverse('locales:detalle', args=[local.slug])

    if not request.user.is_authenticated:
        login_url = f"{reverse('usuarios:login')}?{urlencode({'next': destino})}"
        if con_fetch:
            return JsonResponse({'login': login_url}, status=401)
        return redirect(login_url)

    fila = QuieroIr.objects.filter(usuario=request.user, local=local).first()
    if fila and not fila.fecha_cumplido:
        fila.delete()
        guardado = False
    elif fila:
        fila.fecha_cumplido = None
        fila.save(update_fields=['fecha_cumplido'])
        guardado = True
    else:
        QuieroIr.objects.create(usuario=request.user, local=local)
        guardado = True

    if con_fetch:
        pendientes = QuieroIr.objects.filter(usuario=request.user, fecha_cumplido__isnull=True).count()
        return JsonResponse({'guardado': guardado, 'pendientes': pendientes})
    if guardado:
        messages.success(request, f'Guardamos {local.nombre} en tu lista "Quiero ir".')
    else:
        messages.info(request, f'Quitamos {local.nombre} de tu lista "Quiero ir".')
    return redirect(destino)


@login_required
def mi_pasaporte(request):
    gemas = list(request.user.gemas.select_related('local', 'tipo_gema'))
    progresos = [
        p for p in ProgresoFidelidad.objects.filter(usuario=request.user)
        .select_related('tarjeta__local').prefetch_related('tarjeta__niveles_intermedios')
        if p.visitas_acumuladas or p.recompensas_canjeadas or p.bienvenida_disponible
    ]
    for p in progresos:
        p.info = p.estado()
        # Un sello por visita requerida; con más de 12 la plantilla usa una barra.
        p.sellos = p.info['sellos'] if p.tarjeta.visitas_requeridas <= 12 else None
    # Los logros nuevos llevan la etiqueta "Nuevo" y además salen en la hoja animada.
    # Se marcan como vistos hasta después de pintar (ver abajo), para que la hoja alcance a mostrarlos.
    ids_nuevos = set(LogroUsuario.objects.filter(
        usuario=request.user, nivel__gte=1, visto=False
    ).values_list('pk', flat=True))
    catalogo = catalogo_de(request.user, ids_nuevos)

    perfil = request.user.perfilusuario
    enlace_invitacion = request.build_absolute_uri(
        f"{reverse('usuarios:registro')}?inv={perfil.codigo_invitacion}"
    )
    invitados = PerfilUsuario.objects.filter(invitado_por=request.user)
    lista = list(QuieroIr.objects.filter(usuario=request.user, local__activo=True)
                 .select_related('local__gema_principal'))
    ahora = timezone.localtime().time()
    pendientes = [q for q in lista if not q.fecha_cumplido]
    for q in pendientes:
        q.abierto_ahora = q.local.abierto_a(ahora)
    cumplidos = sorted((q for q in lista if q.fecha_cumplido), key=lambda q: q.fecha_cumplido, reverse=True)
    context = {
        'quiero_ir': pendientes,
        'quiero_ir_cumplidos': cumplidos[:8],
        'quiero_ir_cumplidos_total': len(cumplidos),
        'gemas': gemas, 'progresos': progresos, 'catalogo': catalogo,
        'rango': rango_de(len(gemas)),
        'coleccion': coleccion_de(gemas),
        'meta': proxima_meta(catalogo),
        'visitas_total': request.user.visitas.count(),
        'enlace_invitacion': enlace_invitacion,
        'invitados_total': invitados.count(),
        'invitados_activos': invitados.filter(user__visitas__isnull=False).distinct().count(),
    }
    respuesta = render(request, 'usuarios/pasaporte.html', context)
    # Ya pintados (con su etiqueta y su hoja): la próxima vez ya no son nuevos.
    LogroUsuario.objects.filter(pk__in=ids_nuevos).update(visto=True)
    return respuesta


@login_required
def mi_perfil(request):
    user = request.user
    perfil = user.perfilusuario
    gemas = list(user.gemas.select_related('tipo_gema'))
    moods = moods_de(user)
    # Si el mood que eligió al registrarse no es el que más visita, El Explorador se lo comenta.
    mood_sorpresa = None
    if moods and perfil.mood_favorito_id and moods[0]['mood'].pk != perfil.mood_favorito_id:
        mood_sorpresa = moods[0]['mood']
    resenas = list(Resena.objects.filter(usuario=user).select_related('local').order_by('-fecha_creacion'))
    context = {
        'perfil': perfil,
        'avatar': perfil.avatar_info,
        'gema_favorita': gema_favorita_de(gemas),
        'rango': rango_de(len(gemas)),
        'numeros': [
            ('ti-map-pin', user.visitas.count(), 'Visitas'),
            ('ti-building-store', user.visitas.values('local').distinct().count(), 'Lugares'),
            ('ti-diamond', len(gemas), 'Gemas'),
            ('ti-message-star', len(resenas), 'Reseñas'),
        ],
        'moods': moods,
        'mood_sorpresa': mood_sorpresa,
        'top_lugares': top_lugares_de(user),
        'actividad': actividad_de(user),
        'resenas': resenas[:5],
        'resenas_total': len(resenas),
    }
    return render(request, 'usuarios/perfil.html', context)


@login_required
def editar_perfil(request):
    opciones = opciones_de(request.user)
    form = PerfilForm(request.POST or None, user=request.user, opciones_avatar=opciones)
    if request.method == 'POST' and form.is_valid():
        form.save()
        evaluar_logros(request.user, 'perfil')
        messages.success(request, '¡Listo! Tu perfil quedó actualizado.')
        return redirect('usuarios:perfil')
    actual = form['avatar'].value()
    return render(request, 'usuarios/perfil_editar.html', {
        'form': form, 'opciones_avatar': opciones, 'avatar_actual': actual,
    })


class CambiarContrasenaView(SuccessMessageMixin, auth_views.PasswordChangeView):
    template_name = 'usuarios/perfil_contrasena.html'
    success_url = reverse_lazy('usuarios:perfil')
    success_message = 'Tu contraseña se cambió correctamente.'
