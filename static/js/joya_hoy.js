/* "Tu joya de hoy" en el inicio.
   - "Otra opción" muestra la siguiente recomendación (ya vienen ordenadas del servidor).
     La opción elegida se recuerda durante el día en esta pestaña.
   - Si la persona YA dio permiso de ubicación antes (no se le vuelve a preguntar aquí),
     las 3 primeras se acomodan por cercanía y se muestra la distancia.
     Privacidad: la ubicación solo se usa en esta página; no se manda ni se guarda. */
(function () {
    var seccion = document.querySelector('[data-joya-hoy]');
    if (!seccion) return;
    var caja = seccion.querySelector('.jo-hoy-opciones');
    var CLAVE = 'jo_joya_hoy_' + seccion.dataset.fecha;

    var opciones = function () { return Array.prototype.slice.call(caja.querySelectorAll('.jo-hoy')); };

    function mostrar(indice, enfocar) {
        var lista = opciones();
        var n = ((indice % lista.length) + lista.length) % lista.length;
        lista.forEach(function (o, i) { o.hidden = i !== n; });
        try { window.sessionStorage.setItem(CLAVE, String(n)); } catch (e) { /* modo privado */ }
        if (enfocar) {
            var nombre = lista[n].querySelector('.jo-hoy-nombre');
            nombre.setAttribute('tabindex', '-1');
            nombre.focus({ preventScroll: true });
        }
    }

    function actual() {
        return opciones().findIndex(function (o) { return !o.hidden; });
    }

    seccion.addEventListener('click', function (e) {
        if (!e.target.closest('[data-otra]')) return;
        var antes = opciones()[actual()];
        mostrar(actual() + 1, true);
        var ahora = opciones()[actual()];
        if (antes !== ahora) {
            ahora.classList.remove('jo-hoy--entra');
            void ahora.offsetWidth;
            ahora.classList.add('jo-hoy--entra');
        }
    });

    var guardado = null;
    try { guardado = window.sessionStorage.getItem(CLAVE); } catch (e) { /* modo privado */ }
    if (guardado !== null) mostrar(parseInt(guardado, 10) || 0, false);

    // ---------- Cercanía (solo con permiso ya concedido) ----------
    function distanciaKm(a, b) {
        var rad = function (g) { return (g * Math.PI) / 180; };
        var dLat = rad(b.lat - a.lat);
        var dLng = rad(b.lng - a.lng);
        var h = Math.pow(Math.sin(dLat / 2), 2) + Math.cos(rad(a.lat)) * Math.cos(rad(b.lat)) * Math.pow(Math.sin(dLng / 2), 2);
        return 6371 * 2 * Math.asin(Math.sqrt(h));
    }
    function texto(km) {
        return km < 1 ? 'A ' + Math.max(10, Math.round(km * 100) * 10) + ' m de ti' : 'A ' + km.toFixed(1) + ' km de ti';
    }

    function usarUbicacion(pos) {
        var yo = { lat: pos.coords.latitude, lng: pos.coords.longitude };
        var visible = opciones()[actual()];
        var lista = opciones();
        lista.forEach(function (o) {
            if (!o.dataset.lat) return;
            var km = distanciaKm(yo, { lat: +o.dataset.lat, lng: +o.dataset.lng });
            o.dataset.km = km;
            var li = o.querySelector('.jo-hoy-distancia');
            li.querySelector('span').textContent = texto(km);
            li.hidden = false;
        });
        // Entre las 3 mejores, la más cercana va primero (el resto conserva su orden).
        var top = lista.slice(0, 3).sort(function (a, b) {
            return (a.dataset.km ? +a.dataset.km : Infinity) - (b.dataset.km ? +b.dataset.km : Infinity);
        });
        top.concat(lista.slice(3)).forEach(function (o) { caja.appendChild(o); });
        // Si la persona no había pedido otra opción, se queda con la más cercana.
        if (guardado === null) mostrar(0, false);
        else mostrar(opciones().indexOf(visible), false);
    }

    if (navigator.permissions && navigator.geolocation) {
        navigator.permissions.query({ name: 'geolocation' }).then(function (estado) {
            if (estado.state !== 'granted') return;
            navigator.geolocation.getCurrentPosition(usarUbicacion, function () {}, {
                enableHighAccuracy: false, timeout: 8000, maximumAge: 300000,
            });
        }).catch(function () {});
    }
})();
