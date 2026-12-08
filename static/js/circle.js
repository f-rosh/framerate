// Circle page: chatroom (polling), like/dislike, "show more" reviews.
(function () {
    const root = document.getElementById('circle-root');
    if (!root) return;

    const csrf = (document.querySelector('meta[name=csrf-token]') || {}).content || '';
    const isMember = root.dataset.member === '1';
    const isAuth = root.dataset.auth === '1';
    const messagesUrl = root.dataset.messagesUrl;
    const sendUrl = root.dataset.sendUrl;
    const deleteUrl = root.dataset.deleteUrl;          // ends with /0/delete/
    const loginUrl = root.dataset.loginUrl;

    function post(url, data) {
        const fd = new FormData();
        Object.keys(data || {}).forEach(k => fd.append(k, data[k]));
        return fetch(url, { method: 'POST', body: fd, headers: { 'X-CSRFToken': csrf } });
    }

    // ---------- Chat ----------
    const log = document.getElementById('chat-log');
    const form = document.getElementById('chat-form');
    const input = document.getElementById('chat-input');
    let lastId = 0;
    let firstLoad = true;
    let polling = false;

    function fmtTime(iso) {
        const d = new Date(iso);
        const t = d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
        return d.toDateString() === new Date().toDateString()
            ? t : d.toLocaleDateString([], { month: 'short', day: 'numeric' }) + ' ' + t;
    }

    function avatarEl(m) {
        if (m.avatar) {
            const img = document.createElement('img');
            img.className = 'fr-avatar fr-avatar-sm';
            img.src = m.avatar; img.alt = '';
            return img;
        }
        const span = document.createElement('span');
        span.className = 'fr-avatar fr-avatar-sm fr-avatar-default';
        span.innerHTML = '<span class="material-icons">person</span>';
        return span;
    }

    function messageEl(m) {
        const row = document.createElement('div');
        row.className = 'chat-msg' + (m.mine ? ' mine' : '');
        row.dataset.id = m.id;
        row.appendChild(avatarEl(m));
        const body = document.createElement('div');
        body.className = 'chat-bubble';
        const meta = document.createElement('div');
        meta.className = 'chat-meta';
        const name = document.createElement('a');
        name.href = '/profile/' + encodeURIComponent(m.user) + '/';
        name.textContent = m.user;
        const time = document.createElement('span');
        time.textContent = fmtTime(m.ts);
        meta.append(name, time);
        if (m.can_delete) {
            const del = document.createElement('button');
            del.type = 'button'; del.className = 'chat-del'; del.title = 'Delete message';
            del.innerHTML = '<span class="material-icons">close</span>';
            del.addEventListener('click', () => {
                post(deleteUrl.replace('/0/', '/' + m.id + '/')).then(r => {
                    if (r.ok) row.remove();
                });
            });
            meta.appendChild(del);
        }
        const text = document.createElement('div');
        text.className = 'chat-text';
        text.textContent = m.body;            // textContent: never interpret HTML
        body.append(meta, text);
        row.appendChild(body);
        return row;
    }

    function appendMessages(list) {
        if (!list.length) return;
        const nearBottom = log.scrollHeight - log.scrollTop - log.clientHeight < 80;
        list.forEach(m => {
            if (log.querySelector('[data-id="' + m.id + '"]')) return;
            log.appendChild(messageEl(m));
            lastId = Math.max(lastId, m.id);
        });
        if (firstLoad || nearBottom) log.scrollTop = log.scrollHeight;
    }

    function poll() {
        if (polling || document.hidden) return;
        polling = true;
        fetch(messagesUrl + (lastId ? '?after=' + lastId : ''))
            .then(r => r.json())
            .then(data => {
                if (firstLoad) {
                    log.innerHTML = '';
                    if (!data.messages.length) {
                        log.innerHTML = '<div class="chat-note">No messages yet. ' +
                            (isMember ? 'Say hi!' : 'Join to start the conversation.') + '</div>';
                    }
                }
                if (data.messages.length) {
                    const note = log.querySelector('.chat-note');
                    if (note) note.remove();
                }
                appendMessages(data.messages);
                firstLoad = false;
            })
            .catch(() => {})
            .finally(() => { polling = false; });
    }

    if (log) {
        poll();
        setInterval(poll, 4000);
        document.addEventListener('visibilitychange', () => { if (!document.hidden) poll(); });
    }

    if (form) {
        form.addEventListener('submit', e => {
            e.preventDefault();
            const body = input.value.trim();
            if (!body) return;
            input.disabled = true;
            post(sendUrl, { body })
                .then(r => r.json().then(d => ({ ok: r.ok, d })))
                .then(({ ok, d }) => {
                    if (ok) {
                        input.value = '';
                        const note = log.querySelector('.chat-note');
                        if (note) note.remove();
                        firstLoad = false;
                        appendMessages([d.message]);
                        log.scrollTop = log.scrollHeight;
                    } else {
                        alert(d.error || 'Could not send.');
                    }
                })
                .finally(() => { input.disabled = false; input.focus(); });
        });
    }

    // ---------- Like / dislike ----------
    root.addEventListener('click', e => {
        const btn = e.target.closest('button.vote-btn');
        if (!btn) return;
        const card = btn.closest('.cr-card');
        const id = card.dataset.reviewId;
        post('/review/' + id + '/vote/', { vote_type: btn.dataset.type })
            .then(r => r.json())
            .then(data => {
                if (data.error) return;
                const like = card.querySelector('[data-type=like]');
                const dis = card.querySelector('[data-type=dislike]');
                like.querySelector('.n').textContent = data.likes;
                dis.querySelector('.n').textContent = data.dislikes;
                like.classList.toggle('is-like', data.user_vote === 'like');
                dis.classList.toggle('is-dislike', data.user_vote === 'dislike');
            });
    });

    // ---------- Show more ----------
    const more = document.getElementById('more-btn');
    if (more) {
        more.addEventListener('click', () => {
            const q = new URLSearchParams({
                partial: 1, page: more.dataset.next, sort: more.dataset.sort, t: more.dataset.t,
            });
            more.disabled = true;
            fetch(location.pathname + '?' + q)
                .then(r => r.json())
                .then(d => {
                    document.getElementById('review-feed').insertAdjacentHTML('beforeend', d.html);
                    if (d.has_next) { more.dataset.next = d.next_page; more.disabled = false; }
                    else more.remove();
                })
                .catch(() => { more.disabled = false; });
        });
    }

    // ---------- Featured movies (TMDb) ----------
    const fm = document.getElementById('featured');
    if (fm) {
        const tabs = document.getElementById('fm-tabs');
        const strip = document.getElementById('fm-strip');
        function show(group, btn) {
            tabs.querySelectorAll('button').forEach(b => b.classList.toggle('active', b === btn));
            strip.innerHTML = '';
            group.movies.forEach(m => {
                const a = document.createElement('a');
                a.className = 'fm-movie'; a.href = '/movie/' + m.id + '/';
                const img = document.createElement('img');
                img.src = m.poster; img.alt = m.title; img.loading = 'lazy';
                const t = document.createElement('span');
                t.className = 'fm-title'; t.textContent = m.title;
                const y = document.createElement('span');
                y.className = 'fm-year'; y.textContent = m.year;
                a.append(img, t, y);
                strip.appendChild(a);
            });
            strip.scrollLeft = 0;
        }
        fetch(fm.dataset.url)
            .then(r => r.json())
            .then(data => {
                const groups = (data.groups || []).filter(g => g.movies && g.movies.length);
                if (!groups.length) return;            // nothing found: stay hidden
                groups.forEach((g, i) => {
                    const b = document.createElement('button');
                    b.type = 'button'; b.textContent = g.label;
                    b.addEventListener('click', () => show(g, b));
                    tabs.appendChild(b);
                    if (i === 0) show(g, b);
                });
                fm.hidden = false;
            })
            .catch(() => {});
    }
})();
