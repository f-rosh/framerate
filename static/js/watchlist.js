// Watchlist toggle buttons (movie page, review cards, watchlist page).
(function () {
    const csrf = (document.querySelector('meta[name=csrf-token]') || {}).content || '';

    function paint(btn, on) {
        btn.classList.toggle('is-on', on);
        const icon = btn.querySelector('.material-icons');
        if (icon) icon.textContent = on ? 'bookmark' : 'bookmark_border';
        const label = btn.querySelector('.wl-label');
        if (label) label.textContent = on ? 'In your watchlist' : 'Add to watchlist';
        if (btn.classList.contains('wl-corner'))
            btn.title = on ? 'Remove from watchlist' : 'Add to watchlist';
    }

    document.addEventListener('click', function (e) {
        const btn = e.target.closest('button.wl-btn');
        if (!btn) return;
        e.preventDefault();
        const id = btn.dataset.tmdb;
        btn.disabled = true;
        fetch('/watchlist/toggle/' + id + '/', { method: 'POST', headers: { 'X-CSRFToken': csrf } })
            .then(r => r.json().then(d => ({ ok: r.ok, d })))
            .then(({ ok, d }) => {
                if (!ok) { alert(d.error || 'Could not update your watchlist.'); return; }
                // keep every button for this movie on the page in sync
                document.querySelectorAll('button.wl-btn[data-tmdb="' + id + '"]').forEach(b => paint(b, d.on));
                // on the watchlist page, removing a movie removes its card
                if (!d.on && btn.classList.contains('wl-remove')) {
                    btn.closest('.wl-card').remove();
                    const n = document.querySelectorAll('.wl-card').length;
                    const c = document.getElementById('wl-count');
                    if (c) c.textContent = n + ' movie' + (n === 1 ? '' : 's');
                    if (!n) { const em = document.getElementById('wl-empty'); if (em) em.hidden = false; }
                }
            })
            .catch(() => alert('Could not update your watchlist.'))
            .finally(() => { btn.disabled = false; });
    });
})();
