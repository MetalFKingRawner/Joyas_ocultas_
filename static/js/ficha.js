// Ficha del local: mini mapa (se carga al acercarse a él) y botón Compartir.
(() => {
    // ---------- Mini mapa ----------
    const caja = document.getElementById('fichaMapa');
    if (caja && window.joCargarLeaflet) {
        const pintar = () => {
            window.joCargarLeaflet()
                .then((L) => {
                    caja.querySelector('.jo-ex-mapa-cargando')?.remove();
                    const punto = [+caja.dataset.lat, +caja.dataset.lng];
                    const color = getComputedStyle(caja).getPropertyValue('--gema').trim() || '#C41E3A';
                    const mapa = L.map(caja, {
                        scrollWheelZoom: false,
                        dragging: !L.Browser.mobile, // en el celular un dedo sigue haciendo scroll de la página
                        tap: false,
                    }).setView(punto, 16);
                    window.joCapaOSM(L).addTo(mapa);
                    L.marker(punto, { icon: window.joPinGema(L, color), title: caja.dataset.nombre, alt: caja.dataset.nombre }).addTo(mapa);
                })
                .catch(() => {
                    const aviso = caja.querySelector('.jo-ex-mapa-cargando');
                    if (aviso) aviso.textContent = 'No pudimos cargar el mapa. Usa los botones de abajo para ver la ruta.';
                });
        };
        // Leaflet y los mosaicos solo se descargan si el usuario llega a esa parte de la página.
        if ('IntersectionObserver' in window) {
            const vigia = new IntersectionObserver((entradas) => {
                if (entradas.some((e) => e.isIntersecting)) {
                    vigia.disconnect();
                    pintar();
                }
            }, { rootMargin: '300px' });
            vigia.observe(caja);
        } else {
            pintar();
        }
    }

    // ---------- Compartir ----------
    const compartir = document.getElementById('fichaCompartir');
    if (compartir) {
        const etiqueta = compartir.querySelector('span');
        compartir.addEventListener('click', async () => {
            const datos = { title: compartir.dataset.titulo, text: compartir.dataset.texto, url: location.href.split('#')[0] };
            if (navigator.share) {
                try { await navigator.share(datos); } catch (e) { /* el usuario canceló */ }
                return;
            }
            try {
                await navigator.clipboard.writeText(datos.url);
                etiqueta.textContent = '¡Enlace copiado!';
            } catch (e) {
                etiqueta.textContent = 'Copia el enlace de arriba';
            }
            setTimeout(() => { etiqueta.textContent = 'Compartir'; }, 2200);
        });
    }

    // ---------- Servicios: el significado de cada ícono ----------
    // Con mouse aparece al pasar por encima; en el celular, al tocarlo. Esc o tocar fuera lo cierra.
    const servicios = [...document.querySelectorAll('[data-servicio]')];
    if (servicios.length) {
        const cerrar = (btn) => {
            btn.setAttribute('aria-expanded', 'false');
            btn.parentElement.classList.remove('is-abierto');
        };
        const abrir = (btn) => {
            servicios.forEach((b) => b !== btn && cerrar(b));
            const li = btn.parentElement;
            const globo = li.querySelector('.jo-fi-servicio-globo');
            globo.style.setProperty('--corrimiento', '0px');
            btn.setAttribute('aria-expanded', 'true');
            li.classList.add('is-abierto');
            // Que el globito no se salga de la pantalla en los íconos de las orillas.
            const caja = globo.getBoundingClientRect();
            const margen = 12;
            let corre = 0;
            if (caja.left < margen) corre = margen - caja.left;
            else if (caja.right > innerWidth - margen) corre = innerWidth - margen - caja.right;
            globo.style.setProperty('--corrimiento', `${corre}px`);
        };
        servicios.forEach((btn) => {
            const li = btn.parentElement;
            let porMouse = false; // con mouse ya se abrió al pasar encima: el clic no debe cerrarlo
            btn.addEventListener('click', () => {
                if (porMouse) return;
                if (btn.getAttribute('aria-expanded') === 'true') cerrar(btn);
                else abrir(btn);
            });
            li.addEventListener('pointerenter', (e) => { if (e.pointerType === 'mouse') { porMouse = true; abrir(btn); } });
            li.addEventListener('pointerleave', (e) => { if (e.pointerType === 'mouse') { porMouse = false; cerrar(btn); } });
        });
        document.addEventListener('click', (e) => {
            if (!e.target.closest('.jo-fi-servicio')) servicios.forEach(cerrar);
        });
        document.addEventListener('keydown', (e) => { if (e.key === 'Escape') servicios.forEach(cerrar); });
    }

    // ---------- Visor del menú ----------
    // Sin JS (o sin <dialog>) cada hoja sigue abriendo la imagen en otra pestaña.
    const visor = document.getElementById('menuVisor');
    const hojas = [...document.querySelectorAll('[data-menu-visor]')];
    if (visor && hojas.length && typeof visor.showModal === 'function') {
        const lienzo = document.getElementById('menuVisorLienzo');
        const imagen = document.getElementById('menuVisorImagen');
        const titulo = document.getElementById('menuVisorTitulo');
        const original = document.getElementById('menuVisorOriginal');
        let actual = 0;

        const alejar = () => { lienzo.classList.remove('is-zoom'); lienzo.scrollTo(0, 0); };
        const mostrar = (i) => {
            actual = (i + hojas.length) % hojas.length;
            const hoja = hojas[actual];
            alejar();
            imagen.src = hoja.href;
            imagen.alt = hoja.querySelector('img').alt;
            original.href = hoja.href;
            const nombre = hoja.dataset.titulo || `Hoja ${actual + 1}`;
            titulo.textContent = hojas.length > 1 ? `${nombre} · ${actual + 1} de ${hojas.length}` : nombre;
        };

        hojas.forEach((hoja, i) => hoja.addEventListener('click', (e) => {
            e.preventDefault();
            mostrar(i);
            visor.showModal();
            document.documentElement.classList.add('jo-sin-scroll');
        }));
        visor.addEventListener('close', () => document.documentElement.classList.remove('jo-sin-scroll'));
        visor.querySelector('[data-menu-cerrar]').addEventListener('click', () => visor.close());
        visor.querySelectorAll('[data-menu-paso]').forEach((b) => b.addEventListener('click', () => mostrar(actual + +b.dataset.menuPaso)));
        // Clic fuera de la imagen (en el fondo oscuro) cierra.
        visor.addEventListener('click', (e) => { if (e.target === visor || e.target === lienzo) visor.close(); });
        visor.addEventListener('keydown', (e) => {
            if (e.key === 'ArrowRight') mostrar(actual + 1);
            if (e.key === 'ArrowLeft') mostrar(actual - 1);
        });

        // Tocar la imagen acerca justo donde tocaste; tocar otra vez aleja.
        let arrastre = null;
        imagen.addEventListener('click', (e) => {
            if (arrastre && arrastre.movio) return;
            if (lienzo.classList.contains('is-zoom')) { alejar(); return; }
            const caja = imagen.getBoundingClientRect();
            const fx = (e.clientX - caja.left) / caja.width;
            const fy = (e.clientY - caja.top) / caja.height;
            lienzo.classList.add('is-zoom');
            requestAnimationFrame(() => {
                lienzo.scrollLeft = fx * imagen.offsetWidth - lienzo.clientWidth / 2;
                lienzo.scrollTop = fy * imagen.offsetHeight - lienzo.clientHeight / 2;
            });
        });
        // Con mouse: arrastrar para moverse por la imagen acercada (en el celular ya se desliza con el dedo).
        lienzo.addEventListener('pointerdown', (e) => {
            if (e.pointerType !== 'mouse' || !lienzo.classList.contains('is-zoom')) return;
            arrastre = { x: e.clientX, y: e.clientY, l: lienzo.scrollLeft, t: lienzo.scrollTop, movio: false };
        });
        window.addEventListener('pointermove', (e) => {
            if (!arrastre) return;
            const dx = e.clientX - arrastre.x, dy = e.clientY - arrastre.y;
            if (Math.abs(dx) + Math.abs(dy) > 4) arrastre.movio = true;
            lienzo.scrollLeft = arrastre.l - dx;
            lienzo.scrollTop = arrastre.t - dy;
        });
        window.addEventListener('pointerup', () => { setTimeout(() => { arrastre = null; }, 0); });
    }
})();
