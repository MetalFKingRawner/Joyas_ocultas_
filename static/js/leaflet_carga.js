// Carga Leaflet (mapas) solo cuando se necesita, desde unpkg y con verificación de integridad (SRI).
// Uso: joCargarLeaflet().then((L) => { ... }) y joCapaOSM(L) para los mosaicos de OpenStreetMap.
(() => {
    const LEAFLET = {
        css: 'https://unpkg.com/leaflet@1.9.4/dist/leaflet.css',
        cssSri: 'sha256-p4NxAoJBhIIN+hmNHrzRCf9tD/miZyoHS5obTRR9BMY=',
        js: 'https://unpkg.com/leaflet@1.9.4/dist/leaflet.js',
        jsSri: 'sha256-20nQCchB9co0qIjJZRGuk2/Z9VM+kNiyxNV1lvTlZBo=',
    };
    let promesa = null;

    window.joCargarLeaflet = () => {
        if (window.L) return Promise.resolve(window.L);
        if (promesa) return promesa;
        promesa = new Promise((ok, mal) => {
            const css = document.createElement('link');
            Object.assign(css, { rel: 'stylesheet', href: LEAFLET.css, integrity: LEAFLET.cssSri, crossOrigin: '' });
            document.head.appendChild(css);
            const js = document.createElement('script');
            Object.assign(js, { src: LEAFLET.js, integrity: LEAFLET.jsSri, crossOrigin: '' });
            js.onload = () => ok(window.L);
            js.onerror = () => { promesa = null; mal(new Error('no cargó Leaflet')); };
            document.head.appendChild(js);
        });
        return promesa;
    };

    window.joCapaOSM = (L) => L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
        maxZoom: 19,
        // OpenStreetMap bloquea los mosaicos que llegan sin Referer ("Access blocked").
        // Django manda por defecto "same-origin", que lo quita en peticiones a otros sitios;
        // aquí se envía solo el origen (p. ej. https://joyasocultas.mx), nunca la URL completa.
        referrerPolicy: 'strict-origin-when-cross-origin',
        attribution: '&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">OpenStreetMap</a>',
    });

    // Pin con forma de gota y el color de la gema (mismo estilo en Explorar y en la ficha)
    window.joPinGema = (L, color) => L.divIcon({
        className: 'jo-ex-pin',
        html: `<span style="--gema:${color}"><i class="ti ti-diamond"></i></span>`,
        iconSize: [38, 46],
        iconAnchor: [19, 44],
        popupAnchor: [0, -40],
    });
})();
