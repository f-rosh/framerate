// Follow buttons (profile + friends page) and the notification bell.
(function () {
    const csrf = (document.querySelector('meta[name=csrf-token]') || {}).content || '';

    // ----- Follow / unfollow -----
    function paintFollow(btn, d) {
        btn.classList.toggle('is-following', d.following && !d.friend);
        btn.classList.toggle('is-friend', d.friend);
        btn.querySelector('.material-icons').textContent = d.friend ? 'group' : (d.following ? 'check' : 'person_add');
        btn.querySelector('.follow-label').textContent = d.friend ? 'Friends' : (d.following ? 'Following' : 'Follow');
    }
    document.addEventListener('click', function (e) {
        const btn = e.target.closest('button.follow-btn');
        if (!btn) return;
        btn.disabled = true;
        fetch('/friends/follow/' + encodeURIComponent(btn.dataset.username) + '/', {
            method: 'POST', headers: { 'X-CSRFToken': csrf },
        })
            .then(r => r.json().then(d => ({ ok: r.ok, d })))
            .then(({ ok, d }) => {
                if (!ok) { alert(d.error || 'Could not update.'); return; }
                paintFollow(btn, d);
                const fc = document.getElementById('followers-count');
                if (fc && btn.closest('.card')) fc.textContent = d.followers;
            })
            .catch(() => alert('Could not update.'))
            .finally(() => { btn.disabled = false; });
    });

    // ----- Mark all notifications read (bell popup) -----
    const markAll = document.getElementById('notif-read-all');
    if (markAll) {
        markAll.addEventListener('click', function (e) {
            e.stopPropagation();
            fetch(markAll.dataset.url, {
                method: 'POST', headers: { 'X-CSRFToken': csrf, 'X-Requested-With': 'fetch' },
            }).then(r => {
                if (!r.ok) return;
                document.querySelectorAll('.fr-notif-item.unread').forEach(el => el.classList.remove('unread'));
                const badge = document.getElementById('bell-badge');
                if (badge) badge.remove();
            });
        });
    }
})();
