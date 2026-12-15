import io

import qrcode
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone

from dashboard.permisos import es_del_equipo, es_dueno
from fidelidad.models import ProgresoFidelidad, sumar_sello
from locales.models import Local, TipoGema
from locales.views import tomar_sorpresa
from logros.models import LogroUsuario
from logros.presentacion import colores_de_gemas, item_de_logro
from logros.servicios import evaluar_logros
from usuarios.models import GemaColeccionada, QuieroIr
from . import ubicacion
from .forms import ResenaForm
from .models import CodigoQR, Resena, Visita


def qr_imagen(request, codigo_unico):
    # La imagen codifica la URL de escaneo: solo la descarga el dueño del local (o el staff).
    # El equipo del local ve el QR en su panel como SVG incrustado, sin imagen que guardar.
    # Con el modo demo activo, cualquiera la ve (para probar sin imprimir).
    qr_obj = get_object_or_404(CodigoQR.objects.select_related('local'), codigo_unico=codigo_unico)
    if not (settings.MODO_DEMO or es_dueno(request.user, qr_obj.local)):
        raise Http404
    url_escaneo = request.build_absolute_uri(reverse('visitas:escanear', args=[codigo_unico]))

    img = qrcode.make(url_escaneo, box_size=20 if request.GET.get('descargar') else 10, border=2)
    buffer = io.BytesIO()
    img.save(buffer, format='PNG')
    respuesta = HttpResponse(buffer.getvalue(), content_type='image/png')
    if request.GET.get('descargar'):
        respuesta['Content-Disposition'] = f'attachment; filename="qr-{qr_obj.local.slug}.png"'
    return respuesta


def _aviso_ubicacion(resultado, local):
    if resultado.motivo == 'lejos':
        return (f'Parece que estás a {ubicacion.distancia_legible(resultado.distancia)} de {local.nombre}. '
                'Registra tu visita cuando estés ahí.')
    if resultado.motivo == 'imprecisa':
        return ('No pudimos ubicarte con precisión. Activa el GPS de tu teléfono (ubicación precisa) '
                'e inténtalo de nuevo.')
    return (f'Para registrar tu visita necesitamos confirmar que estás en {local.nombre}. '
            'Permite el acceso a tu ubicación cuando tu navegador lo pida.')


def escanear(request, codigo_unico):
    qr_obj = get_object_or_404(
        CodigoQR.objects.select_related('local__gema_principal'), codigo_unico=codigo_unico
    )
    local = qr_obj.local

    if not request.user.is_authenticated:
        return redirect('visitas:bienvenida', codigo_unico=codigo_unico)

    usuario = request.user

    # Quien administra el local no suma visitas ni gemas en él (las estadísticas son de clientes reales).
    if es_del_equipo(usuario, local):
        if request.method == 'POST':
            messages.info(request, f'Eres parte del equipo de {local.nombre}: tus visitas aquí no se registran.')
            return redirect('locales:detalle', slug=local.slug)
        return render(request, 'visitas/confirmar_visita.html', {
            'local': local, 'codigo_unico': codigo_unico, 'es_del_equipo': True,
        })

    # Escanear (GET) solo muestra la confirmación; la visita se registra con el POST.
    if request.method != 'POST':
        ya_visito_hoy = Visita.objects.filter(
            usuario=usuario, local=local, fecha_hora__date=timezone.localdate()
        ).exists()
        tarjeta = getattr(local, 'tarjeta_fidelidad', None)
        if not (tarjeta and tarjeta.activa):
            tarjeta = None
        fidelidad = None
        if tarjeta:
            progreso = (ProgresoFidelidad.objects.filter(usuario=usuario, tarjeta=tarjeta).select_related('tarjeta').first()
                        or ProgresoFidelidad(usuario=usuario, tarjeta=tarjeta))
            fidelidad = progreso.estado()
        return render(request, 'visitas/confirmar_visita.html', {
            'local': local,
            'codigo_unico': codigo_unico,
            'ya_visito_hoy': ya_visito_hoy,
            'primera_vez': not Visita.objects.filter(usuario=usuario, local=local).exists(),
            'tarjeta': tarjeta,
            'fidelidad': fidelidad,
            'pedir_ubicacion': settings.VERIFICAR_UBICACION and local.latitud is not None and local.longitud is not None,
        })

    # ¿Está en el local? (evita registrar con una foto del QR desde otro lugar).
    if settings.VERIFICAR_UBICACION:
        resultado = ubicacion.verificar(local, request.POST)
        if not resultado.ok:
            aviso = _aviso_ubicacion(resultado, local)
            if not settings.MODO_DEMO:
                messages.error(request, aviso)
                return redirect('visitas:escanear', codigo_unico=codigo_unico)
            messages.warning(request, f'Modo demo: registramos la visita aunque no se pudo confirmar tu ubicación ({aviso})')

    with transaction.atomic():
        # Serializa los registros del mismo usuario: dos clics o dos pestañas a la
        # vez esperan su turno y la segunda ve la visita de la primera.
        get_user_model().objects.select_for_update().get(pk=usuario.pk)

        hoy = timezone.localdate()
        if Visita.objects.filter(usuario=usuario, local=local, fecha_hora__date=hoy).exists():
            messages.info(request, f'Ya registraste tu visita a {local.nombre} hoy. ¡Vuelve mañana!')
            return redirect('locales:detalle', slug=local.slug)

        por_sorpresa = tomar_sorpresa(request, local)
        Visita.objects.create(usuario=usuario, local=local, por_sorpresa=por_sorpresa)
        # Si lo tenía en "Quiero ir", queda cumplido.
        quiero_ir_cumplido = bool(QuieroIr.objects.filter(
            usuario=usuario, local=local, fecha_cumplido__isnull=True
        ).update(fecha_cumplido=timezone.now()))

        tipo_nuevo = not GemaColeccionada.objects.filter(usuario=usuario, tipo_gema=local.gema_principal).exists()
        _, gema_nueva = GemaColeccionada.objects.get_or_create(
            usuario=usuario,
            local=local,
            defaults={'tipo_gema': local.gema_principal},
        )

        tarjeta = getattr(local, 'tarjeta_fidelidad', None)
        sello_sumado = False
        if tarjeta and tarjeta.activa:
            antes = ProgresoFidelidad.objects.filter(usuario=usuario, tarjeta=tarjeta).values_list('visitas_acumuladas', flat=True).first() or 0
            progreso = sumar_sello(usuario, tarjeta, primera_visita=gema_nueva)
            sello_sumado = progreso.visitas_acumuladas > antes

        logros = evaluar_logros(usuario, 'visita')

        # Primera visita de un invitado: el logro "Guía de joyas" es de quien lo invitó.
        if Visita.objects.filter(usuario=usuario).count() == 1:
            invitador = usuario.perfilusuario.invitado_por
            if invitador:
                evaluar_logros(invitador, 'referido')

    # Lo que se festeja en la siguiente pantalla (se guarda en la sesión: recargarla no registra nada).
    request.session['celebracion'] = {
        'local': local.pk,
        'fecha': hoy.isoformat(),
        'gema_nueva': gema_nueva,
        'tipo_nuevo': tipo_nuevo,
        'por_sorpresa': por_sorpresa,
        'quiero_ir_cumplido': quiero_ir_cumplido,
        'sello_sumado': sello_sumado,
        'logros': [lu.pk for lu in logros],
    }
    return redirect('visitas:celebracion', slug=local.slug)


@login_required
def celebracion(request, slug):
    """Pantalla de festejo justo después de registrar una visita."""
    local = get_object_or_404(Local.objects.select_related('gema_principal'), slug=slug)
    datos = request.session.get('celebracion') or {}
    if datos.get('local') != local.pk or datos.get('fecha') != timezone.localdate().isoformat():
        return redirect('locales:detalle', slug=local.slug)

    usuario = request.user
    tarjeta = getattr(local, 'tarjeta_fidelidad', None)
    progreso = None
    if tarjeta and tarjeta.activa:
        progreso = ProgresoFidelidad.objects.filter(usuario=usuario, tarjeta=tarjeta).select_related('tarjeta').first()
    else:
        tarjeta = None

    logros = [
        item_de_logro(lu.logro, lu, colores_de_gemas())
        for lu in LogroUsuario.objects.filter(usuario=usuario, pk__in=datos.get('logros', [])).select_related('logro')
    ]
    gemas = GemaColeccionada.objects.filter(usuario=usuario)
    return render(request, 'visitas/celebracion.html', {
        'local': local,
        'gema_nueva': datos.get('gema_nueva'),
        'tipo_nuevo': datos.get('tipo_nuevo'),
        'por_sorpresa': datos.get('por_sorpresa'),
        'quiero_ir_cumplido': datos.get('quiero_ir_cumplido'),
        'visitas_aqui': Visita.objects.filter(usuario=usuario, local=local).count(),
        'gemas_total': gemas.count(),
        'tipos_mios': gemas.values('tipo_gema').distinct().count(),
        'tipos_total': TipoGema.objects.count(),
        'tarjeta': tarjeta,
        'progreso': progreso,
        'fidelidad': progreso.estado() if progreso else None,
        'sello_sumado': datos.get('sello_sumado', True),
        'logros': logros,
        'mi_resena': Resena.objects.filter(usuario=usuario, local=local).first(),
    })


@login_required
def escribir_resena(request, slug):
    local = get_object_or_404(Local, slug=slug, activo=True)
    ha_visitado = Visita.objects.filter(usuario=request.user, local=local).exists()

    if not ha_visitado:
        messages.info(request, 'Necesitas visitar y escanear el QR de este local antes de poder reseñarlo.')
        return redirect('locales:detalle', slug=local.slug)

    # Solo se lee la reseña existente; nunca se crea al abrir el formulario.
    resena = Resena.objects.filter(usuario=request.user, local=local).first()

    if request.method == 'POST':
        form = ResenaForm(request.POST, instance=resena)
        if form.is_valid():
            nueva = form.save(commit=False)
            nueva.usuario = request.user
            nueva.local = local
            with transaction.atomic():
                nueva.save()
                evaluar_logros(request.user, 'resena')
            messages.success(request, '¡Gracias por tu reseña verificada!')
            return redirect(reverse('locales:detalle', args=[local.slug]) + '#resenas')
    else:
        form = ResenaForm(instance=resena)

    return render(request, 'visitas/resena_form.html', {
        'form': form,
        'local': local,
        'editando': resena is not None,
        'frases': ['Excelente café', 'Muy buena atención', 'Lugar tranquilo', 'Buenos precios',
                   'Ideal para platicar', 'Volvería sin dudar'],
    })

def bienvenida_negocio(request, codigo_unico):
    qr_obj = get_object_or_404(CodigoQR, codigo_unico=codigo_unico)
    local = qr_obj.local

    if request.user.is_authenticated:
        return redirect('visitas:escanear', codigo_unico=codigo_unico)

    url_escaneo = reverse('visitas:escanear', args=[codigo_unico])
    context = {
        'local': local,
        'url_login': f"{reverse('usuarios:login')}?next={url_escaneo}",
        'url_registro': f"{reverse('usuarios:registro')}?next={url_escaneo}&ref={local.slug}",
    }
    return render(request, 'visitas/bienvenida.html', context)