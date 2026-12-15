// Listas desplegables con el estilo de la plataforma.
//
// La lista nativa de un <select> la dibuja el sistema operativo y el CSS no llega a ella.
// Aquí el <select> real se queda (los formularios y filtros funcionan igual y, sin JS,
// queda el nativo); encima se pone un botón transparente que abre nuestra lista:
// tarjeta en escritorio y hoja desde abajo en el celular.
//
// Opcional en cada <option>: data-icono="wifi" (ícono de Tabler) o data-color="#C41E3A" (puntito).
// Para dejar un <select> nativo: <select data-nativo>.
(() => {
    const ESTRECHO = window.matchMedia('(max-width: 639px)');
    const limpiarIcono = (v) => (v || '').replace(/[^a-z0-9-]/g, '');
    let abierto = null; // { select, boton, panel, opciones, activo }
    let contador = 0;

    // ---------- Nombre accesible ----------
    function nombreDe(select) {
        if (select.getAttribute('aria-label')) return select.getAttribute('aria-label');
        const label = select.labels && select.labels[0];
        if (!label) return '';
        const oculto = label.querySelector('.jo-ex-sr, .jo-sr-only');
        if (oculto) return oculto.textContent.trim();
        const copia = label.cloneNode(true);
        copia.querySelectorAll('select, .jo-sel-disparador, small, .jo-pn-error').forEach((n) => n.remove());
        return copia.textContent.replace(/\s+/g, ' ').trim();
    }
    function textoElegido(select) {
        const op = select.options[select.selectedIndex];
        return op ? op.textContent.trim() : '';
    }
    function actualizarEtiqueta(select, boton) {
        const nombre = nombreDe(select);
        boton.setAttribute('aria-label', nombre ? `${nombre}: ${textoElegido(select)}` : textoElegido(select));
    }

    // ---------- Mejorar un <select> ----------
    function mejorar(select) {
        if (select.dataset.joSel || select.multiple || select.size > 1 || select.hasAttribute('data-nativo')) return;
        select.dataset.joSel = '1';

        // Dónde va el botón: en los chips de Explorar cubre el chip completo (ícono y flecha
        // incluidos); en los demás se envuelve el select para cubrir solo su caja.
        let anfitrion = select.parentElement;
        const esChip = anfitrion.matches('.jo-ex-chip--select, .jo-ex-orden');
        if (!esChip) {
            const envoltura = document.createElement('span');
            envoltura.className = 'jo-sel';
            const padre = select.parentElement;
            const cs = getComputedStyle(padre);
            const anchoPadre = padre.clientWidth - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight);
            if (anchoPadre > 0 && select.offsetWidth / anchoPadre > 0.9) envoltura.classList.add('jo-sel--ancho');
            padre.insertBefore(envoltura, select);
            envoltura.appendChild(select);
            anfitrion = envoltura;
        }

        const boton = document.createElement('button');
        boton.type = 'button';
        boton.className = 'jo-sel-disparador';
        boton.setAttribute('aria-haspopup', 'listbox');
        boton.setAttribute('aria-expanded', 'false');
        if (select.disabled) boton.disabled = true;
        anfitrion.appendChild(boton);

        // El select queda visible (muestra el valor) pero fuera del teclado y del lector de pantalla.
        select.tabIndex = -1;
        select.setAttribute('aria-hidden', 'true');
        actualizarEtiqueta(select, boton);
        select.addEventListener('change', () => actualizarEtiqueta(select, boton));

        boton.addEventListener('click', () => (abierto && abierto.select === select ? cerrar(true) : abrir(select, boton)));
        boton.addEventListener('keydown', (e) => {
            if (['ArrowDown', 'ArrowUp', 'Enter', ' '].includes(e.key)) {
                e.preventDefault();
                abrir(select, boton);
            }
        });
        // Si el formulario marca error en el select, que el botón también reciba el foco.
        select.addEventListener('invalid', () => boton.focus());
    }

    // ---------- Abrir / cerrar ----------
    function abrir(select, boton) {
        if (abierto) cerrar(false);
        const hoja = ESTRECHO.matches;
        const id = `joSel${++contador}`;

        const fondo = document.createElement('div');
        fondo.className = 'jo-sel-fondo' + (hoja ? ' jo-sel-fondo--hoja' : '');

        const panel = document.createElement('div');
        panel.className = 'jo-sel-panel' + (hoja ? ' jo-sel-panel--hoja' : '');

        if (hoja) {
            const cabeza = document.createElement('div');
            cabeza.className = 'jo-sel-cabeza';
            const titulo = document.createElement('strong');
            titulo.textContent = nombreDe(select) || 'Elige una opción';
            const x = document.createElement('button');
            x.type = 'button';
            x.className = 'jo-sel-cerrar';
            x.setAttribute('aria-label', 'Cerrar');
            x.innerHTML = '<i class="ti ti-x" aria-hidden="true"></i>';
            x.addEventListener('click', () => cerrar(true));
            cabeza.append(titulo, x);
            panel.appendChild(cabeza);
        }

        const lista = document.createElement('ul');
        lista.className = 'jo-sel-lista';
        lista.id = id;
        lista.setAttribute('role', 'listbox');
        lista.tabIndex = -1;
        const nombre = nombreDe(select);
        if (nombre) lista.setAttribute('aria-label', nombre);

        const opciones = [];
        [...select.options].forEach((op, i) => {
            if (op.hidden) return;
            const li = document.createElement('li');
            li.id = `${id}-${i}`;
            li.className = 'jo-sel-opcion';
            li.setAttribute('role', 'option');
            li.dataset.indice = i;
            const elegida = i === select.selectedIndex;
            li.setAttribute('aria-selected', elegida ? 'true' : 'false');
            if (op.disabled) li.setAttribute('aria-disabled', 'true');
            if (op.value === '') li.classList.add('jo-sel-opcion--vacia');

            const icono = limpiarIcono(op.dataset.icono);
            if (op.dataset.color && /^#[0-9a-f]{3,8}$/i.test(op.dataset.color)) {
                const punto = document.createElement('span');
                punto.className = 'jo-sel-punto';
                punto.style.background = op.dataset.color;
                li.appendChild(punto);
            } else if (icono) {
                const i2 = document.createElement('i');
                i2.className = `ti ti-${icono} jo-sel-icono`;
                i2.setAttribute('aria-hidden', 'true');
                li.appendChild(i2);
            }
            const texto = document.createElement('span');
            texto.className = 'jo-sel-texto';
            texto.textContent = op.textContent.trim();
            li.appendChild(texto);
            const palomita = document.createElement('i');
            palomita.className = 'ti ti-check jo-sel-palomita';
            palomita.setAttribute('aria-hidden', 'true');
            li.appendChild(palomita);

            li.addEventListener('click', () => { if (!op.disabled) elegir(i); });
            li.addEventListener('mousemove', () => marcar(opciones.indexOf(li)));
            lista.appendChild(li);
            opciones.push(li);
        });
        panel.appendChild(lista);
        document.body.append(fondo, panel);

        abierto = { select, boton, panel, fondo, lista, opciones, activo: -1, hoja, busqueda: '', reloj: null };
        boton.setAttribute('aria-expanded', 'true');
        boton.setAttribute('aria-controls', id);
        boton.closest('.jo-ex-chip--select, .jo-ex-orden, .jo-sel')?.classList.add('jo-sel-activo');
        if (hoja) document.documentElement.classList.add('jo-sin-scroll');

        colocar();
        const inicial = Math.max(0, opciones.findIndex((li) => li.getAttribute('aria-selected') === 'true'));
        marcar(inicial);
        lista.focus({ preventScroll: true });
        lista.addEventListener('keydown', teclado);
        fondo.addEventListener('click', () => cerrar(false));
        requestAnimationFrame(() => panel.classList.add('is-visible'));
    }

    function cerrar(devolverFoco) {
        if (!abierto) return;
        const { boton, panel, fondo } = abierto;
        boton.setAttribute('aria-expanded', 'false');
        boton.removeAttribute('aria-controls');
        boton.closest('.jo-sel-activo')?.classList.remove('jo-sel-activo');
        document.documentElement.classList.remove('jo-sin-scroll');
        panel.remove();
        fondo.remove();
        abierto = null;
        if (devolverFoco) boton.focus({ preventScroll: true });
    }

    function elegir(indice) {
        const { select } = abierto;
        const cambio = select.selectedIndex !== indice;
        select.selectedIndex = indice;
        cerrar(true);
        if (cambio) {
            select.dispatchEvent(new Event('input', { bubbles: true }));
            select.dispatchEvent(new Event('change', { bubbles: true }));
        }
    }

    function marcar(pos) {
        const a = abierto;
        if (!a || pos < 0 || pos >= a.opciones.length) return;
        if (a.activo >= 0) a.opciones[a.activo].classList.remove('is-activa');
        a.activo = pos;
        const li = a.opciones[pos];
        li.classList.add('is-activa');
        a.lista.setAttribute('aria-activedescendant', li.id);
        const top = li.offsetTop, bottom = top + li.offsetHeight;
        if (top < a.lista.scrollTop) a.lista.scrollTop = top - 4;
        else if (bottom > a.lista.scrollTop + a.lista.clientHeight) a.lista.scrollTop = bottom - a.lista.clientHeight + 4;
    }

    function siguienteHabilitada(desde, paso) {
        const a = abierto;
        for (let p = desde + paso; p >= 0 && p < a.opciones.length; p += paso) {
            if (a.opciones[p].getAttribute('aria-disabled') !== 'true') return p;
        }
        return desde;
    }

    function teclado(e) {
        const a = abierto;
        if (!a) return;
        switch (e.key) {
            case 'ArrowDown': e.preventDefault(); marcar(siguienteHabilitada(a.activo, 1)); break;
            case 'ArrowUp': e.preventDefault(); marcar(siguienteHabilitada(a.activo, -1)); break;
            case 'Home': e.preventDefault(); marcar(siguienteHabilitada(-1, 1)); break;
            case 'End': e.preventDefault(); marcar(siguienteHabilitada(a.opciones.length, -1)); break;
            case 'Enter':
            case ' ':
                e.preventDefault();
                if (a.activo >= 0 && a.opciones[a.activo].getAttribute('aria-disabled') !== 'true') {
                    elegir(+a.opciones[a.activo].dataset.indice);
                }
                break;
            case 'Escape': e.preventDefault(); cerrar(true); break;
            case 'Tab': cerrar(true); break;
            default:
                // Escribir para saltar: "pe" -> Pet-friendly
                if (e.key.length === 1 && !e.ctrlKey && !e.metaKey && !e.altKey) {
                    clearTimeout(a.reloj);
                    a.busqueda += e.key.toLowerCase();
                    a.reloj = setTimeout(() => { if (abierto) abierto.busqueda = ''; }, 700);
                    const normal = (s) => s.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase();
                    const buscado = normal(a.busqueda);
                    const pos = a.opciones.findIndex((li) => normal(li.textContent).trim().startsWith(buscado));
                    if (pos >= 0) marcar(pos);
                }
        }
    }

    // ---------- Posición (escritorio) ----------
    function colocar() {
        const a = abierto;
        if (!a || a.hoja) return;
        const caja = (a.boton.closest('.jo-ex-chip--select, .jo-ex-orden, .jo-sel') || a.boton).getBoundingClientRect();
        const p = a.panel;
        p.style.minWidth = `${Math.max(caja.width, 200)}px`;
        const margen = 8;
        const abajo = innerHeight - caja.bottom - margen;
        const arriba = caja.top - margen;
        const alto = Math.min(p.scrollHeight, 340);
        const haciaArriba = abajo < Math.min(alto, 220) && arriba > abajo;
        a.lista.style.maxHeight = `${Math.max(140, Math.min(320, (haciaArriba ? arriba : abajo) - 20))}px`;
        const ancho = p.offsetWidth;
        let left = caja.left;
        if (left + ancho > innerWidth - margen) left = Math.max(margen, innerWidth - margen - ancho);
        p.style.left = `${left}px`;
        if (haciaArriba) {
            p.style.top = '';
            p.style.bottom = `${innerHeight - caja.top + 6}px`;
            p.classList.add('jo-sel-panel--arriba');
        } else {
            p.style.bottom = '';
            p.style.top = `${caja.bottom + 6}px`;
        }
    }

    window.addEventListener('resize', () => { if (abierto) cerrar(false); });
    // Al desplazar la página la lista se mueve con su botón (o se cierra si este sale de la vista).
    window.addEventListener('scroll', (e) => {
        if (!abierto || abierto.hoja || abierto.lista.contains(e.target)) return;
        const caja = abierto.boton.getBoundingClientRect();
        if (caja.bottom < 0 || caja.top > innerHeight) cerrar(false);
        else colocar();
    }, true);

    // ---------- Arranque ----------
    function mejorarTodos(raiz = document) {
        raiz.querySelectorAll('select').forEach(mejorar);
    }
    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', () => mejorarTodos());
    else mejorarTodos();
    // Contenido que llega después (htmx) también se mejora.
    document.addEventListener('htmx:afterSettle', (e) => mejorarTodos(e.target));
    window.joMejorarSelects = mejorarTodos;
})();
