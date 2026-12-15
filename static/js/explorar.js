// Explorar: vista de mapa (Leaflet + OpenStreetMap) y "Más cercanos".
// Privacidad: la ubicación del usuario solo vive en esta página (en memoria). No se manda al
// servidor ni se guarda en la URL; las distancias se calculan aquí mismo.
(() => {
    const seccion = document.querySelector('.jo-ex');
    const form = document.getElementById('explorarForm');
    if (!seccion || !form) return;

    const CENTRO_OAXACA = [17.0654, -96.7236];

    const aviso = document.getElementById('explorarUbicacionAviso');
    const nota = document.getElementById('explorarMapaNota');
    const botonCerca = document.getElementById('explorarCerca');

    let posicion = null;      // { lat, lng } en memoria
    let pidiendo = null;      // promesa en curso de la ubicación
    let mapa = null;
    let capaPines = null;
    let puntoYo = null;

    const tarjetas = () => [...document.querySelectorAll('#resultadosWrapper .jo-ex-card')];
    const conCoordenadas = () => tarjetas().filter((c) => c.dataset.lat && c.dataset.lng);
    const vista = () => (form.querySelector('input[name="vista"]:checked') || {}).value || 'lista';
    const orden = () => (form.querySelector('select[name="orden"]') || {}).value;

    // ---------- Distancias ----------
    const distanciaKm = (a, b) => {
        const rad = (g) => (g * Math.PI) / 180;
        const dLat = rad(b.lat - a.lat);
        const dLng = rad(b.lng - a.lng);
        const h = Math.sin(dLat / 2) ** 2 + Math.cos(rad(a.lat)) * Math.cos(rad(b.lat)) * Math.sin(dLng / 2) ** 2;
        return 6371 * 2 * Math.asin(Math.sqrt(h));
    };
    const textoDistancia = (km) => (km < 1 ? `a ${Math.max(10, Math.round(km * 100) * 10)} m` : `a ${km.toFixed(1)} km`);

    const mostrarAviso = (texto) => {
        aviso.textContent = texto;
        aviso.hidden = !texto;
    };

    const pintarDistancias = () => {
        if (!posicion) return;
        tarjetas().forEach((c) => {
            const caja = c.querySelector('.jo-ex-distancia');
            if (!c.dataset.lat || !caja) return;
            const km = distanciaKm(posicion, { lat: +c.dataset.lat, lng: +c.dataset.lng });
            c.dataset.km = km;
            caja.querySelector('b').textContent = textoDistancia(km);
            caja.hidden = false;
        });
    };

    const ordenarPorCercania = () => {
        const grid = document.querySelector('#resultadosWrapper .jo-ex-grid');
        if (!grid || !posicion) return;
        const cartas = [...grid.querySelectorAll('.jo-ex-card')];
        // Los locales sin coordenadas quedan al final, en el orden que traían.
        cartas
            .map((c, i) => ({ c, i, km: c.dataset.km ? +c.dataset.km : Infinity }))
            .sort((a, b) => a.km - b.km || a.i - b.i)
            .forEach(({ c }) => grid.appendChild(c));
    };

    const pedirUbicacion = () => {
        if (posicion) return Promise.resolve(posicion);
        if (pidiendo) return pidiendo;
        if (!('geolocation' in navigator)) {
            mostrarAviso('Tu navegador no permite usar la ubicación.');
            return Promise.reject(new Error('sin geolocalización'));
        }
        mostrarAviso('Buscando dónde estás…');
        pidiendo = new Promise((ok, mal) => {
            navigator.geolocation.getCurrentPosition(
                (p) => {
                    posicion = { lat: p.coords.latitude, lng: p.coords.longitude };
                    mostrarAviso('');
                    ok(posicion);
                },
                (error) => {
                    mostrarAviso(error.code === error.PERMISSION_DENIED
                        ? 'Sin permiso de ubicación no podemos medir distancias. Puedes activarlo en la configuración de tu navegador.'
                        : 'No pudimos saber dónde estás. Inténtalo de nuevo en un momento.');
                    mal(error);
                },
                { enableHighAccuracy: false, timeout: 10000, maximumAge: 300000 },
            );
        }).finally(() => { pidiendo = null; });
        return pidiendo;
    };

    // ---------- Mapa ----------
    const crear = (etiqueta, clase, texto) => {
        const el = document.createElement(etiqueta);
        if (clase) el.className = clase;
        if (texto) el.textContent = texto;
        return el;
    };

    // Mini tarjeta del pin (con textContent: nada del local se interpreta como HTML)
    const miniTarjeta = (c) => {
        const caja = crear('div', 'jo-ex-pop');
        caja.style.setProperty('--gema', c.dataset.color);
        const gema = crear('span', 'jo-ex-pop-gema', c.dataset.gema);
        const nombre = crear('strong', 'jo-ex-pop-nombre', c.dataset.nombre);
        const horario = c.querySelector('.jo-ex-horario');
        const abierto = horario && horario.classList.contains('jo-ex-horario--abierto');
        const hora = crear('span', `jo-ex-pop-hora${abierto ? ' jo-ex-pop-hora--abierto' : ''}`,
            horario ? horario.textContent.replace(/\s+/g, ' ').trim() : '');
        caja.append(gema, nombre, hora);
        if (c.dataset.km) caja.append(crear('span', 'jo-ex-pop-dist', textoDistancia(+c.dataset.km)));
        const ir = crear('a', 'jo-ex-pop-ir', 'Ver joya →');
        ir.href = c.dataset.url;
        caja.append(ir);
        return caja;
    };

    const pintarPines = () => {
        if (!mapa) return;
        const L = window.L;
        capaPines.clearLayers();
        const puntos = [];
        conCoordenadas().forEach((c) => {
            const ll = [+c.dataset.lat, +c.dataset.lng];
            L.marker(ll, { icon: window.joPinGema(L, c.dataset.color), title: c.dataset.nombre, alt: c.dataset.nombre, riseOnHover: true })
                .bindPopup(() => miniTarjeta(c), { closeButton: false, minWidth: 200, maxWidth: 240 })
                .addTo(capaPines);
            puntos.push(ll);
        });

        const sinUbicacion = tarjetas().length - puntos.length;
        nota.textContent = sinUbicacion
            ? `${sinUbicacion} joya${sinUbicacion === 1 ? '' : 's'} todavía sin ubicación en el mapa.`
            : '';
        nota.hidden = !sinUbicacion;

        if (puntos.length) {
            mapa.fitBounds(puntos, { padding: [48, 48], maxZoom: 16 });
        } else {
            mapa.setView(CENTRO_OAXACA, 14);
        }
    };

    const marcarMiPosicion = () => {
        if (!mapa || !posicion) return;
        const ll = [posicion.lat, posicion.lng];
        if (puntoYo) {
            puntoYo.setLatLng(ll);
        } else {
            puntoYo = window.L.marker(ll, {
                icon: window.L.divIcon({ className: 'jo-ex-yo', html: '<span></span>', iconSize: [22, 22] }),
                title: 'Tú estás aquí',
                alt: 'Tú estás aquí',
                interactive: false,
                zIndexOffset: 1000,
            }).addTo(mapa);
        }
    };

    const abrirMapa = async () => {
        try {
            const L = await window.joCargarLeaflet();
            if (!mapa) {
                document.querySelector('.jo-ex-mapa-cargando')?.remove();
                mapa = L.map('explorarMapa', { scrollWheelZoom: false, zoomControl: true }).setView(CENTRO_OAXACA, 14);
                window.joCapaOSM(L).addTo(mapa);
                capaPines = L.layerGroup().addTo(mapa);
                // Con dos dedos o con el clic hecho, el zoom con la rueda ya no estorba al hacer scroll
                mapa.on('focus click', () => mapa.scrollWheelZoom.enable());
                mapa.on('blur mouseout', () => mapa.scrollWheelZoom.disable());
            }
            mapa.invalidateSize();
            pintarPines();
            marcarMiPosicion();
        } catch (e) {
            const cargando = document.querySelector('.jo-ex-mapa-cargando');
            if (cargando) cargando.textContent = 'No pudimos cargar el mapa. Revisa tu conexión e inténtalo de nuevo.';
        }
    };

    // ---------- Estado de la página ----------
    const actualizar = () => {
        seccion.dataset.vista = vista();
        pintarDistancias();
        if (orden() === 'cercanos') {
            if (posicion) ordenarPorCercania();
            else pedirUbicacion().then(actualizar).catch(() => {}); // p. ej., un link compartido con ?orden=cercanos
        }
        if (vista() === 'mapa') abrirMapa();
    };

    form.addEventListener('change', (e) => {
        if (e.target.name === 'vista') {
            seccion.dataset.vista = vista();
            if (vista() === 'mapa') abrirMapa();
        }
        if (e.target.name === 'orden' && e.target.value === 'cercanos') {
            // Se pide aquí (con el toque del usuario) para que el navegador muestre el permiso.
            pedirUbicacion().then(actualizar).catch(() => {});
        }
    });

    botonCerca.addEventListener('click', () => {
        botonCerca.classList.add('jo-ex-cerca--buscando');
        pedirUbicacion()
            .then(() => {
                pintarDistancias();
                marcarMiPosicion();
                if (mapa) mapa.flyTo([posicion.lat, posicion.lng], 15, { duration: 0.8 });
            })
            .catch(() => {})
            .finally(() => botonCerca.classList.remove('jo-ex-cerca--buscando'));
    });

    // Después de cada cambio de filtros llegan tarjetas nuevas: se repintan distancias y pines.
    document.body.addEventListener('htmx:afterSettle', actualizar);

    // Si el usuario ya había dado permiso antes, se muestran las distancias sin preguntar de nuevo.
    if (navigator.permissions && navigator.permissions.query) {
        navigator.permissions.query({ name: 'geolocation' })
            .then((estado) => { if (estado.state === 'granted') pedirUbicacion().then(actualizar).catch(() => {}); })
            .catch(() => {});
    }

    actualizar();
})();
