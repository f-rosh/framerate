// Circles list: instant client-side filtering of the "other circles" grid,
// and the "+" tile focusing the search box. (Without JS, the search form
// still works as a normal GET request.)
(function () {
    const input = document.getElementById('cl-search');
    const grid = document.getElementById('cl-grid');
    const empty = document.getElementById('cl-empty');
    const form = document.getElementById('cl-search-form');
    if (!input || !grid) return;

    function apply() {
        const q = input.value.trim().toLowerCase();
        let shown = 0;
        grid.querySelectorAll('.cl-card').forEach(card => {
            const hit = !q || card.dataset.text.includes(q);
            card.hidden = !hit;
            if (hit) shown++;
        });
        if (empty) empty.hidden = shown > 0;
    }
    input.addEventListener('input', apply);
    form.addEventListener('submit', e => { e.preventDefault(); apply(); });
    apply();

    const add = document.getElementById('cl-add');
    if (add) {
        add.addEventListener('click', () => {
            setTimeout(() => input.focus({ preventScroll: true }), 450);
        });
    }
})();
