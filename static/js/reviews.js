// Like / dislike on review cards (home page and reviews list).
(function () {
    const csrf = (document.querySelector('meta[name=csrf-token]') || {}).content || '';
    document.addEventListener('click', function (e) {
        const btn = e.target.closest('button.vote-btn');
        if (!btn) return;
        const card = btn.closest('.cr-card');
        if (!card) return;
        const fd = new FormData();
        fd.append('vote_type', btn.dataset.type);
        fetch('/review/' + card.dataset.reviewId + '/vote/', {
            method: 'POST', body: fd, headers: { 'X-CSRFToken': csrf },
        })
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
})();
