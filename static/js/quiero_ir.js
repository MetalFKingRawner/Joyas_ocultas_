/* "Quiero ir": guarda o quita un lugar sin recargar la página.
   Escucha en todo el documento, así funciona también en las tarjetas que Explorar
   cambia con htmx. Si algo falla, el formulario se envía normal (recarga la página). */
(function () {
    var aviso = null;

    function anunciar(texto) {
        if (!aviso) {
            aviso = document.createElement('div');
            aviso.className = 'jo-sr-only';
            aviso.setAttribute('role', 'status');
            document.body.appendChild(aviso);
        }
        aviso.textContent = '';
        window.setTimeout(function () { aviso.textContent = texto; }, 50);
    }

    function pintar(boton, guardado) {
        var nombre = boton.dataset.nombre;
        boton.setAttribute('aria-pressed', guardado ? 'true' : 'false');
        boton.setAttribute('aria-label', guardado ? 'Quitar ' + nombre + ' de Quiero ir' : 'Guardar ' + nombre + ' en Quiero ir');
        boton.title = guardado ? 'Quitar de Quiero ir' : 'Guardar en Quiero ir';
        var icono = boton.querySelector('i');
        if (icono) icono.className = 'ti ti-bookmark';
        var texto = boton.querySelector('.jo-qi-texto-boton');
        if (texto) texto.textContent = guardado ? 'En tu lista' : 'Quiero ir';
        boton.classList.remove('jo-qi-boton--salta');
        if (guardado) {
            void boton.offsetWidth; // reinicia la animación
            boton.classList.add('jo-qi-boton--salta');
        }
        // En el pasaporte, el lugar quitado se queda atenuado para poder deshacer.
        var item = boton.closest('.jo-qi-item');
        if (item) item.classList.toggle('jo-qi-item--quitado', !guardado);
    }

    document.addEventListener('submit', function (e) {
        var form = e.target;
        if (!form.matches || !form.matches('form[data-quiero-ir]')) return;
        e.preventDefault();
        var boton = form.querySelector('button');
        if (boton.disabled) return;
        boton.disabled = true;

        fetch(form.action, {
            method: 'POST',
            body: new FormData(form),
            headers: { 'X-Requested-With': 'fetch' },
            credentials: 'same-origin',
        })
            .then(function (r) {
                return r.json().then(function (datos) { return { ok: r.ok, datos: datos }; });
            })
            .then(function (res) {
                if (res.datos.login) { window.location.href = res.datos.login; return; }
                if (!res.ok) throw new Error('respuesta inesperada');
                var guardado = res.datos.guardado;
                // El mismo lugar puede salir dos veces en la página (ficha y "Te podría gustar").
                document.querySelectorAll('form[data-quiero-ir][action="' + form.getAttribute('action') + '"] button')
                    .forEach(function (b) { pintar(b, guardado); });
                var contador = document.querySelector('[data-qi-contador]');
                if (contador) {
                    var n = res.datos.pendientes;
                    contador.textContent = n + ' pendiente' + (n === 1 ? '' : 's');
                }
                anunciar(guardado ? 'Guardado en Quiero ir: ' + boton.dataset.nombre : 'Quitado de Quiero ir: ' + boton.dataset.nombre);
            })
            .catch(function () { form.submit(); })
            .finally(function () { boton.disabled = false; });
    });
})();
