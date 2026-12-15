"""Panel de negocio: cada local ve sus propias estadísticas y administra su ficha, fidelidad y QR."""
import datetime
import re
import uuid
from collections import Counter

import qrcode
import qrcode.image.svg
from django.contrib import messages
from django.contrib.auth.models import User
from django.utils.safestring import mark_safe
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Avg, Count, Min, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone

from fidelidad.models import Canje, ProgresoFidelidad, TarjetaFidelidad, canjear_recompensa
from locales.archivos_menu import MAX_HOJAS
from locales.models import Local, MenuPagina
from usuarios.models import GemaColeccionada
from visitas.models import Resena, Visita
from .forms import EnlaceMenuForm, LocalNegocioForm, SubirMenuForm, TarjetaForm
from .models import AccesoNegocio
from .permisos import locales_que_gestiona, rol_en

PERIODOS = [(7, '7 días'), (30, '30 días'), (90, '90 días')]
DIAS_SEMANA = ['Lun', 'Mar', 'Mié', 'Jue', 'Vie', 'Sáb', 'Dom']


def _local_del_panel(request, slug, solo_dueno=False):
    """El local del panel, si la cuenta tiene acceso (y es dueña, cuando la sección lo pide)."""
    local = get_object_or_404(
        Local.objects.select_related('gema_principal', 'qr', 'tarjeta_fidelidad'), slug=slug
    )
    rol = rol_en(request.user, local)
    if rol is None or (solo_dueno and rol == 'equipo'):
        raise PermissionDenied
    request.rol_panel = rol
    return local


def _qr_svg(url):
    """El QR como SVG incrustado en la página: se ve e imprime nítido, pero no hay imagen que guardar."""
    svg = qrcode.make(url, image_factory=qrcode.image.svg.SvgPathImage, border=2).to_string(encoding='unicode')
    svg = re.sub(r'\swidth="[^"]*"\sheight="[^"]*"', '', svg, count=1)
    return mark_safe(svg.replace('<svg ', '<svg class="jo-pn-qr-svg" role="img" aria-label="Código QR" focusable="false" ', 1))


def _base(request, local, seccion):
    """Contexto común: pestañas, aviso de recompensas por entregar y selector de local."""
    rol = getattr(request, 'rol_panel', None) or rol_en(request.user, local)
    tarjeta = getattr(local, 'tarjeta_fidelidad', None)
    por_entregar = 0
    if tarjeta and tarjeta.pk:      # (una tarjeta nueva con errores en el formulario aún no existe)
        por_entregar = sum(len(p.recompensas_pendientes()) for p in _progresos_activos(tarjeta))
    return {
        'local': local,
        'seccion': seccion,
        'rol': rol,
        'es_dueno': rol in ('staff', 'dueno'),
        'por_entregar': por_entregar,
        'mis_locales': list(locales_que_gestiona(request.user).only('nombre', 'slug')[:30]),
    }


def _progresos_activos(tarjeta):
    """Progresos con sellos o premios por recoger (se cachean en la tarjeta para esta petición)."""
    if not hasattr(tarjeta, '_progresos_panel'):
        tarjeta._progresos_panel = list(
            ProgresoFidelidad.objects.filter(tarjeta=tarjeta)
            .filter(Q(visitas_acumuladas__gt=0) | Q(bienvenida_disponible=True))
            .select_related('usuario__perfilusuario')
            .order_by('-visitas_acumuladas', '-fecha_actualizacion')
        )
        for p in tarjeta._progresos_panel:
            p.tarjeta = tarjeta     # comparte los niveles ya cargados
    return tarjeta._progresos_panel


def _porcentaje(actual, anterior):
    if not anterior:
        return None
    return round((actual - anterior) * 100 / anterior)


def _barras(valores):
    """Agrega 'porcentaje' (altura de la barra) a una lista de dicts con 'total'."""
    maximo = max((v['total'] for v in valores), default=0) or 1
    for v in valores:
        v['porcentaje'] = round(v['total'] * 100 / maximo)
    return valores


@login_required
def panel_inicio(request):
    locales = list(locales_que_gestiona(request.user).select_related('gema_principal').order_by('nombre'))
    if len(locales) == 1 and not request.user.is_staff:
        return redirect('dashboard:local', slug=locales[0].slug)
    return render(request, 'dashboard/inicio.html', {'locales': locales})


@login_required
def dashboard_local(request, slug):
    local = _local_del_panel(request, slug)
    dias = int(request.GET.get('dias', 7)) if request.GET.get('dias') in {'7', '30', '90'} else 7
    hoy = timezone.localdate()
    inicio = hoy - datetime.timedelta(days=dias - 1)
    inicio_anterior = inicio - datetime.timedelta(days=dias)

    todas = Visita.objects.filter(local=local)
    periodo = todas.filter(fecha_hora__date__gte=inicio)
    total = periodo.count()
    total_anterior = todas.filter(fecha_hora__date__gte=inicio_anterior, fecha_hora__date__lt=inicio).count()

    # Exploradores del periodo: "nuevos" si su primera visita aquí cae en el periodo.
    primeras = (
        todas.values('usuario').annotate(primera=Min('fecha_hora'))
        .filter(usuario__in=periodo.values('usuario'))
    )
    unicos = primeras.count()
    nuevos = sum(1 for p in primeras if timezone.localtime(p['primera']).date() >= inicio)

    # Visitas por día (o por semana en 90 días), por hora y por día de la semana: en hora de Oaxaca.
    momentos = [timezone.localtime(f) for f in periodo.values_list('fecha_hora', flat=True)]
    por_fecha = Counter(m.date() for m in momentos)
    if dias <= 30:
        serie = [
            {'etiqueta': DIAS_SEMANA[d.weekday()] if dias == 7 else d.strftime('%d'), 'titulo': d, 'total': por_fecha.get(d, 0)}
            for d in (inicio + datetime.timedelta(days=i) for i in range(dias))
        ]
    else:
        serie = []
        for semana in range(dias // 7 + (1 if dias % 7 else 0)):
            desde = inicio + datetime.timedelta(days=semana * 7)
            hasta = min(desde + datetime.timedelta(days=6), hoy)
            serie.append({
                'etiqueta': desde.strftime('%d/%m'), 'titulo': desde,
                'total': sum(n for d, n in por_fecha.items() if desde <= d <= hasta),
            })
    por_hora = Counter(m.hour for m in momentos)
    abre, cierra = local.horario_apertura.hour, local.horario_cierre.hour
    horas = range(abre, cierra + 1) if abre < cierra else range(24)
    serie_horas = [{'etiqueta': f'{h % 12 or 12}{"a" if h < 12 else "p"}', 'hora': h, 'total': por_hora.get(h, 0)} for h in horas]
    por_dia_semana = Counter(m.weekday() for m in momentos)
    serie_semana = [{'etiqueta': n, 'total': por_dia_semana.get(i, 0)} for i, n in enumerate(DIAS_SEMANA)]

    hora_pico = max(serie_horas, key=lambda h: h['total']) if total else None
    dia_pico = max(serie_semana, key=lambda d: d['total']) if total else None

    resenas = Resena.objects.filter(local=local)
    tarjeta = getattr(local, 'tarjeta_fidelidad', None)

    context = _base(request, local, 'resumen')
    context.update({
        'dias': dias,
        'periodos': PERIODOS,
        'total': total,
        'cambio': _porcentaje(total, total_anterior),
        'unicos': unicos,
        'nuevos': nuevos,
        'recurrentes': unicos - nuevos,
        'gemas': GemaColeccionada.objects.filter(local=local, fecha_obtenida__date__gte=inicio).count(),
        'promedio': resenas.aggregate(p=Avg('calificacion'))['p'],
        'num_resenas': resenas.count(),
        'resenas_nuevas': resenas.filter(fecha_creacion__date__gte=inicio).count(),
        'canjes': Canje.objects.filter(tarjeta__local=local, fecha__date__gte=inicio).count() if tarjeta else 0,
        'tarjeta': tarjeta,
        'referidos': local.usuarios_referidos.filter(fecha_registro__date__gte=inicio).count(),
        'serie': _barras(serie),
        'serie_horas': _barras(serie_horas),
        'serie_semana': _barras(serie_semana),
        'hora_pico': hora_pico,
        'dia_pico': dia_pico,
        'visitas_hoy': todas.filter(fecha_hora__date=hoy).count(),
        'recientes': todas.select_related('usuario__perfilusuario')[:8],
        'ultimas_resenas': resenas.select_related('usuario__perfilusuario')[:3],
    })
    return render(request, 'dashboard/dashboard_local.html', context)


@login_required
def resenas(request, slug):
    local = _local_del_panel(request, slug)
    todas = list(Resena.objects.filter(local=local).select_related('usuario__perfilusuario'))
    estrellas = request.GET.get('estrellas')
    filtro = int(estrellas) if estrellas in {'1', '2', '3', '4', '5'} else None
    distribucion = _barras([
        {'estrellas': n, 'total': sum(1 for r in todas if r.calificacion == n)} for n in range(5, 0, -1)
    ])
    context = _base(request, local, 'resenas')
    context.update({
        'resenas': [r for r in todas if filtro is None or r.calificacion == filtro],
        'total_resenas': len(todas),
        'promedio': sum(r.calificacion for r in todas) / len(todas) if todas else None,
        'distribucion': distribucion,
        'filtro': filtro,
        'con_comentario': sum(1 for r in todas if r.comentario),
    })
    return render(request, 'dashboard/resenas.html', context)


@login_required
def fidelidad(request, slug):
    local = _local_del_panel(request, slug)
    tarjeta = getattr(local, 'tarjeta_fidelidad', None)

    if request.method == 'POST' and request.POST.get('accion') == 'entregar' and tarjeta:
        with transaction.atomic():
            canje = canjear_recompensa(
                get_object_or_404(ProgresoFidelidad, pk=request.POST.get('progreso'), tarjeta=tarjeta).usuario,
                tarjeta, confirmado_por=request.user, clave=request.POST.get('clave') or None,
            )
        if canje:
            nombre = canje.usuario.perfilusuario.nombre_visible
            messages.success(request, f'¡Listo! Entregaste «{canje.recompensa}» a {nombre}.')
        else:
            messages.info(request, 'Esa recompensa ya se había canjeado o aún no está lista.')
        return redirect('dashboard:fidelidad', slug=local.slug)

    es_dueno = request.rol_panel in ('staff', 'dueno')
    if request.method == 'POST' and request.POST.get('accion') == 'tarjeta':
        if not es_dueno:
            raise PermissionDenied
        form = TarjetaForm(request.POST, instance=tarjeta or TarjetaFidelidad(local=local))
        if form.is_valid():
            form.save()
            messages.success(request, 'Tarjeta de fidelidad guardada.' if tarjeta else '¡Tu tarjeta de fidelidad está activa!')
            return redirect('dashboard:fidelidad', slug=local.slug)
    else:
        form = TarjetaForm(instance=tarjeta, initial=None if tarjeta else {'visitas_requeridas': 5, 'activa': True})

    progresos = _progresos_activos(tarjeta) if tarjeta else []
    for p in progresos:
        p.info = p.estado()
    context = _base(request, local, 'fidelidad')
    context.update({
        'tarjeta': tarjeta,
        'form': form,
        'niveles_form': [(form[f'nivel{i}_visitas'], form[f'nivel{i}_recompensa']) for i in (1, 2)],
        'listos': [p for p in progresos if p.info['pendientes']],
        'en_camino': [p for p in progresos if not p.info['pendientes'] and not p.completada][:20],
        'con_progreso': len(progresos),
        'completadas': ProgresoFidelidad.objects.filter(tarjeta=tarjeta, completada=True).count() if tarjeta else 0,
        'canjes': Canje.objects.filter(tarjeta=tarjeta).select_related('usuario__perfilusuario', 'confirmado_por')[:15] if tarjeta else [],
        'total_canjes': Canje.objects.filter(tarjeta=tarjeta).count() if tarjeta else 0,
    })
    return render(request, 'dashboard/fidelidad.html', context)


@login_required
def qr(request, slug):
    local = _local_del_panel(request, slug)
    codigo = getattr(local, 'qr', None)

    if request.method == 'POST' and request.POST.get('accion') == 'regenerar' and codigo:
        # Un QR nuevo invalida los anteriores (y las fotos que circulen de ellos).
        if request.rol_panel not in ('staff', 'dueno'):
            raise PermissionDenied
        codigo.codigo_unico = uuid.uuid4().hex
        codigo.save(update_fields=['codigo_unico'])
        messages.success(request, 'Generamos tu QR nuevo. El anterior ya no registra visitas: imprime y coloca este.')
        return redirect('dashboard:qr', slug=local.slug)

    context = _base(request, local, 'qr')
    url_escaneo = request.build_absolute_uri(
        reverse('visitas:escanear', args=[codigo.codigo_unico])
    ) if codigo else None
    context['url_escaneo'] = url_escaneo
    context['qr_svg'] = _qr_svg(url_escaneo) if url_escaneo else ''
    return render(request, 'dashboard/qr.html', context)


MAX_EQUIPO = 20


@login_required
def equipo(request, slug):
    local = _local_del_panel(request, slug, solo_dueno=True)
    accesos = AccesoNegocio.objects.filter(local=local).select_related('usuario__perfilusuario')

    if request.method == 'POST' and request.POST.get('accion') == 'agregar':
        identificador = request.POST.get('identificador', '').strip().lstrip('@')
        usuario = None
        if identificador:
            campo = 'email__iexact' if '@' in identificador else 'username__iexact'
            usuario = User.objects.filter(**{campo: identificador}, is_active=True).first()
        if not usuario:
            messages.error(request, 'No encontramos una cuenta con ese nombre de usuario o correo. Pídele que se registre primero y revisa que esté escrito completo.')
        elif accesos.filter(usuario=usuario).exists():
            messages.info(request, f'{usuario.username} ya tiene acceso a este panel.')
        elif accesos.filter(rol='equipo').count() >= MAX_EQUIPO:
            messages.error(request, f'Tu equipo ya tiene {MAX_EQUIPO} personas. Quita a alguien para agregar a otra.')
        else:
            AccesoNegocio.objects.create(usuario=usuario, local=local, rol='equipo')
            messages.success(request, f'¡Listo! {usuario.username} ya puede entrar al panel desde "Mi negocio" en su menú.')
        return redirect('dashboard:equipo', slug=local.slug)

    if request.method == 'POST' and request.POST.get('accion') == 'quitar':
        # Solo se quita a personas del equipo: los dueños los administra Joyas Ocultas.
        acceso = get_object_or_404(accesos, pk=request.POST.get('acceso'), rol='equipo')
        nombre = acceso.usuario.username
        acceso.delete()
        messages.success(request, f'{nombre} ya no tiene acceso al panel.')
        return redirect('dashboard:equipo', slug=local.slug)

    entregas = dict(
        Canje.objects.filter(tarjeta__local=local, confirmado_por__isnull=False)
        .values_list('confirmado_por').annotate(n=Count('pk'))
    )
    lista = list(accesos.order_by('rol', 'fecha'))
    for a in lista:
        a.entregas = entregas.get(a.usuario_id, 0)
    context = _base(request, local, 'equipo')
    context.update({
        'duenos': [a for a in lista if a.rol == 'dueno'],
        'miembros': [a for a in lista if a.rol == 'equipo'],
        'max_equipo': MAX_EQUIPO,
    })
    return render(request, 'dashboard/equipo.html', context)


@login_required
def menu(request, slug):
    """Las hojas del menú (fotos o PDF) y el enlace a su menú en línea. Solo el dueño."""
    local = _local_del_panel(request, slug, solo_dueno=True)
    subir_form = SubirMenuForm(local=local)
    enlace_form = EnlaceMenuForm(instance=local)

    if request.method == 'POST':
        accion = request.POST.get('accion')
        hojas = local.menu.all()
        if accion == 'subir':
            subir_form = SubirMenuForm(request.POST, request.FILES, local=local)
            if subir_form.is_valid():
                nuevas = subir_form.save(request.user)
                messages.success(request, f'Listo: {len(nuevas)} hoja{"s" if len(nuevas) != 1 else ""} '
                                          f'nueva{"s" if len(nuevas) != 1 else ""} en tu menú.')
                return redirect('dashboard:menu', slug=local.slug)
        elif accion == 'enlace':
            enlace_form = EnlaceMenuForm(request.POST, instance=local)
            if enlace_form.is_valid():
                enlace_form.save()
                messages.success(request, 'Guardamos el enlace de tu menú.' if local.menu_url
                                 else 'Quitamos el enlace de tu menú.')
                return redirect('dashboard:menu', slug=local.slug)
        elif accion in ('titulo', 'mover', 'eliminar'):
            hoja = get_object_or_404(hojas, pk=request.POST.get('hoja'))
            if accion == 'titulo':
                hoja.titulo = request.POST.get('titulo', '').strip()[:60]
                hoja.save(update_fields=['titulo', 'actualizado'])
                messages.success(request, 'Guardamos el título.')
            elif accion == 'mover':
                orden = list(hojas)
                i = orden.index(hoja)
                j = i + (1 if request.POST.get('direccion') == 'abajo' else -1)
                if 0 <= j < len(orden):
                    orden[i], orden[j] = orden[j], orden[i]
                    with transaction.atomic():
                        for n, h in enumerate(orden, start=1):
                            if h.orden != n:
                                MenuPagina.objects.filter(pk=h.pk).update(orden=n)
            else:
                hoja.delete()  # también borra su archivo del almacenamiento
                messages.success(request, 'Eliminamos esa hoja de tu menú.')
            return redirect('dashboard:menu', slug=local.slug)

    context = _base(request, local, 'menu')
    context.update({
        'hojas': list(local.menu.all()),
        'max_hojas': MAX_HOJAS,
        'subir_form': subir_form,
        'enlace_form': enlace_form,
    })
    return render(request, 'dashboard/menu.html', context)


@login_required
def editar(request, slug):
    local = _local_del_panel(request, slug, solo_dueno=True)
    if request.method == 'POST':
        form = LocalNegocioForm(request.POST, instance=local)
        if form.is_valid():
            form.save()
            messages.success(request, 'Guardamos los cambios de tu ficha.')
            return redirect('dashboard:editar', slug=local.slug)
    else:
        form = LocalNegocioForm(instance=local)
    context = _base(request, local, 'editar')
    context['form'] = form
    return render(request, 'dashboard/editar.html', context)
