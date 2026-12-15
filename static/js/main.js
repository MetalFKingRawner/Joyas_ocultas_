// Menú móvil
const menuToggle = document.getElementById('menuToggle');
const mainNav = document.getElementById('mainNav');

if (menuToggle && mainNav) {
    const abrirMenu = (si) => {
        mainNav.classList.toggle('jo-nav-open', si);
        menuToggle.setAttribute('aria-expanded', String(si));
        menuToggle.setAttribute('aria-label', si ? 'Cerrar menú' : 'Abrir menú');
    };
    menuToggle.addEventListener('click', () => abrirMenu(!mainNav.classList.contains('jo-nav-open')));
    document.addEventListener('click', (e) => {
        if (mainNav.classList.contains('jo-nav-open') && !mainNav.contains(e.target) && !menuToggle.contains(e.target)) {
            abrirMenu(false);
        }
    });
    document.addEventListener('keydown', (e) => {
        if (e.key === 'Escape' && mainNav.classList.contains('jo-nav-open')) {
            abrirMenu(false);
            menuToggle.focus();
        }
    });
}

// La barra toma fondo y sombra en cuanto se baja un poco
const joHeader = document.getElementById('joHeader');
if (joHeader) {
    const marcarScroll = () => joHeader.classList.toggle('jo-header--scroll', window.scrollY > 8);
    marcarScroll();
    window.addEventListener('scroll', marcarScroll, { passive: true });
}

// Menú del usuario (avatar + nombre): desplegable en escritorio y submenú dentro del menú móvil.
const usuarioMenu = document.getElementById('usuarioMenu');
if (usuarioMenu) {
    const boton = usuarioMenu.querySelector('.jo-usuario-boton');
    const abrir = (si) => {
        usuarioMenu.classList.toggle('jo-usuario--abierto', si);
        boton.setAttribute('aria-expanded', String(si));
    };
    boton.addEventListener('click', (e) => {
        e.stopPropagation();
        abrir(!usuarioMenu.classList.contains('jo-usuario--abierto'));
    });
    document.addEventListener('click', (e) => {
        if (!usuarioMenu.contains(e.target)) abrir(false);
    });
    document.addEventListener('keydown', (e) => {
        if (e.key === 'Escape' && usuarioMenu.classList.contains('jo-usuario--abierto')) {
            abrir(false);
            boton.focus();
        }
    });
}

// Mostrar u ocultar contraseña en los formularios de acceso
document.querySelectorAll('.jo-acceso-ojo').forEach((boton) => {
    boton.addEventListener('click', () => {
        const campo = boton.parentElement.querySelector('input');
        const ver = campo.type === 'password';
        campo.type = ver ? 'text' : 'password';
        boton.setAttribute('aria-pressed', String(ver));
        boton.setAttribute('aria-label', ver ? 'Ocultar contraseña' : 'Mostrar contraseña');
        boton.querySelector('i').className = ver ? 'ti ti-eye-off' : 'ti ti-eye';
    });
});

// Explorar: URL limpia para compartir (sin campos vacíos ni el orden por defecto) y botón "Sorpréndeme"
const explorarForm = document.getElementById('explorarForm');
if (explorarForm) {
    const limpiar = (datos) => {
        [...datos.keys()].forEach((clave) => {
            const valores = datos.getAll(clave).filter((v) => v !== '');
            datos.delete(clave);
            valores.forEach((v) => {
                const porDefecto = (clave === 'orden' && v === 'recomendados') || (clave === 'vista' && v === 'lista');
                if (!porDefecto) datos.append(clave, v);
            });
        });
        return datos;
    };
    document.body.addEventListener('htmx:configRequest', (e) => {
        if (e.detail.elt === explorarForm && e.detail.formData) limpiar(e.detail.formData);
    });

    // En móvil los moods son una fila deslizable: el elegido se lleva a la vista
    const filaMoods = document.getElementById('explorarMoods');
    const moodElegido = filaMoods && filaMoods.querySelector('input:checked');
    if (moodElegido && filaMoods.scrollWidth > filaMoods.clientWidth) {
        const pastilla = moodElegido.closest('label');
        filaMoods.scrollLeft = pastilla.offsetLeft - filaMoods.offsetLeft - 16;
    }

    const sorpresa = document.getElementById('explorarSorpresa');
    if (sorpresa) {
        sorpresa.addEventListener('click', () => {
            const params = new URLSearchParams(limpiar(new FormData(explorarForm)));
            sorpresa.classList.add('jo-ex-sorpresa--girando');
            sorpresa.disabled = true;
            const quieto = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
            setTimeout(() => { location.href = `${sorpresa.dataset.url}?${params}`; }, quieto ? 0 : 700);
        });
        // Si el usuario vuelve con "atrás", el botón queda listo de nuevo
        window.addEventListener('pageshow', () => {
            sorpresa.classList.remove('jo-ex-sorpresa--girando');
            sorpresa.disabled = false;
        });
    }
}

// Animación de aparición al hacer scroll
const revealElements = document.querySelectorAll('.jo-reveal');

const observer = new IntersectionObserver((entries) => {
    entries.forEach(entry => {
        if (entry.isIntersecting) {
            entry.target.classList.add('jo-visible');
            observer.unobserve(entry.target);
        }
    });
}, { threshold: 0.15 });

revealElements.forEach(el => observer.observe(el));