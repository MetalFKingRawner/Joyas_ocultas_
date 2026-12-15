/* Apariencia (plataforma camaleónica): Automática → Siempre de día → Siempre de noche.
   Cambia la paleta al momento y guarda la elección en una cookie para que el
   servidor mande la página ya con su tema (sin parpadeo) en las siguientes visitas.

   También avisa, una sola vez, cuando la plataforma cambió sola de día a noche
   (o al revés) desde la última visita, para que nadie se sorprenda y sepa que
   puede elegir. */
(function () {
    var boton = document.getElementById('aparienciaBoton');
    if (!boton) return;

    var raiz = document.documentElement;
    var ORDEN = ['auto', 'dia', 'noche'];
    var NOMBRES = { auto: 'Automática', dia: 'Siempre de día', noche: 'Siempre de noche' };
    var ICONOS = { auto: 'sun-moon', dia: 'sun', noche: 'moon' };
    var UN_ANIO = 60 * 60 * 24 * 365;
    var CLAVE_VISTO = 'jo_tema_visto';

    function aplicar(apariencia) {
        var temaAuto = boton.dataset.temaAuto || 'dia';
        var tema = apariencia === 'auto' ? temaAuto : apariencia;

        // Transición suave solo cuando la persona lo pide (no al cargar la página).
        raiz.classList.add('jo-cambiando-tema');
        raiz.dataset.tema = tema;
        window.setTimeout(function () { raiz.classList.remove('jo-cambiando-tema'); }, 400);

        boton.dataset.apariencia = apariencia;
        var nombre = NOMBRES[apariencia];
        boton.setAttribute('aria-label', 'Apariencia: ' + nombre + '. Cambiar');
        boton.title = 'Apariencia: ' + nombre;
        var icono = boton.querySelector('i');
        if (icono) icono.className = 'ti ti-' + ICONOS[apariencia];
        var texto = boton.querySelector('.jo-apariencia-texto strong');
        if (texto) texto.textContent = nombre;

        document.cookie = 'jo_apariencia=' + apariencia + '; path=/; max-age=' + UN_ANIO + '; SameSite=Lax';
        recordar(tema);
    }

    function recordar(tema) {
        try { window.localStorage.setItem(CLAVE_VISTO, tema); } catch (e) { /* modo privado */ }
    }

    boton.addEventListener('click', function () {
        var actual = ORDEN.indexOf(boton.dataset.apariencia);
        aplicar(ORDEN[(actual + 1) % ORDEN.length]);
        cerrarAviso();
    });

    /* ---------- Aviso "ya anocheció / ya amaneció" ---------- */
    var aviso = null;
    var temporizador = null;

    function cerrarAviso() {
        if (!aviso) return;
        aviso.remove();
        aviso = null;
        window.clearTimeout(temporizador);
    }

    function mostrarAviso(tema) {
        var deNoche = tema === 'noche';
        var contrario = deNoche ? 'dia' : 'noche';
        aviso = document.createElement('div');
        aviso.className = 'jo-aviso-momento';
        aviso.setAttribute('role', 'status');
        aviso.innerHTML =
            '<i class="ti ti-' + (deNoche ? 'moon-stars' : 'sunrise') + '" aria-hidden="true"></i>' +
            '<p><strong>' + (deNoche ? 'Ya anocheció en Oaxaca' : 'Ya amaneció en Oaxaca') + '</strong>' +
            (deNoche ? 'Activamos el modo nocturno.' : 'Volvimos al modo de día.') + '</p>' +
            '<button type="button" class="jo-aviso-momento-cambiar">' +
            (deNoche ? 'Prefiero de día' : 'Prefiero de noche') + '</button>' +
            '<button type="button" class="jo-aviso-momento-cerrar" aria-label="Cerrar aviso">' +
            '<i class="ti ti-x" aria-hidden="true"></i></button>';
        document.body.appendChild(aviso);

        aviso.querySelector('.jo-aviso-momento-cambiar').addEventListener('click', function () {
            aplicar(contrario);
            cerrarAviso();
        });
        aviso.querySelector('.jo-aviso-momento-cerrar').addEventListener('click', cerrarAviso);
        temporizador = window.setTimeout(cerrarAviso, 9000);
    }

    var temaActual = raiz.dataset.tema;
    var visto = null;
    try { visto = window.localStorage.getItem(CLAVE_VISTO); } catch (e) { /* modo privado */ }
    // Solo en automático y si ya había visitado antes con el otro tema.
    if (boton.dataset.apariencia === 'auto' && visto && visto !== temaActual) {
        mostrarAviso(temaActual);
    }
    recordar(temaActual);
})();
