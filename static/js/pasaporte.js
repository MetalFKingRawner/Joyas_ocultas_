// Pasaporte: filtros de logros, detalle de cada insignia y compartir la invitación.
(function () {
    // Filtros por familia (sin JS se ven todos los logros).
    const filtros = document.querySelectorAll('.jo-pp-filtro');
    const logros = document.querySelectorAll('.jo-pp-logro');
    filtros.forEach(btn => {
        btn.addEventListener('click', () => {
            const filtro = btn.dataset.filtro;
            filtros.forEach(b => b.setAttribute('aria-pressed', String(b === btn)));
            logros.forEach(l => { l.hidden = filtro !== 'todos' && l.dataset.familia !== filtro; });
        });
    });

    // Detalle de la insignia en una hoja (dialog nativo: Escape y el fondo la cierran).
    const dialogo = document.getElementById('ppDetalle');
    if (dialogo && typeof dialogo.showModal === 'function') {
        const $ = id => document.getElementById(id);
        logros.forEach(btn => {
            btn.addEventListener('click', () => {
                const d = btn.dataset;
                $('ppDetalleFamilia').textContent = d.familiaTitulo;
                $('ppDetalleNombre').textContent = d.nombre;
                $('ppDetalleDescripcion').textContent = d.descripcion;
                $('ppDetalleAvance').textContent = d.avance;
                const barra = $('ppDetalleBarra');
                barra.hidden = d.estado !== 'progreso';
                barra.firstElementChild.style.width = d.porcentaje + '%';
                const insignia = btn.querySelector('.jo-ins').cloneNode(true);
                insignia.style.setProperty('--ins', '132px');
                $('ppDetalleInsignia').replaceChildren(insignia);
                dialogo.showModal();
            });
        });
        // Tocar fuera del panel cierra la hoja.
        dialogo.addEventListener('click', e => { if (e.target === dialogo) dialogo.close(); });
    }

    // Compartir: menú nativo del teléfono si existe; si no, copiar el enlace.
    const compartir = document.getElementById('compartirInvitacion');
    const enlace = document.getElementById('enlaceInvitacion');
    if (compartir && enlace) {
        const etiqueta = compartir.querySelector('span');
        compartir.addEventListener('click', async () => {
            if (navigator.share) {
                try {
                    await navigator.share({ title: 'Joyas Ocultas', text: compartir.dataset.texto, url: enlace.value });
                    return;
                } catch (err) {
                    if (err.name === 'AbortError') return;
                }
            }
            enlace.select();
            try { await navigator.clipboard.writeText(enlace.value); } catch (err) { document.execCommand('copy'); }
            etiqueta.textContent = '¡Copiado!';
            setTimeout(() => { etiqueta.textContent = 'Compartir'; }, 2000);
        });
    }
})();
