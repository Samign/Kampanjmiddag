import { STORE_NAMES, escapeHtml, icon, priceText, safeUrl } from './util.js';

const list = document.getElementById('offers');
const count = document.getElementById('offer-count');
const clear = document.getElementById('clear');
const search = document.getElementById('offer-search');
const groups = document.getElementById('groups');

let offers = [];
export const picked = new Set();

// "creme" finds "crème", but å, ä and ö are their own letters
const fold = (text) => text.toLowerCase().normalize('NFC')
    .replace(/[^\u0000-\u007Fåäö]/g, (c) => c.normalize('NFD').replace(/[\u0300-\u036f]/g, ''));

function offerHtml(offer) {
    const { now, before } = priceText(offer);
    const discount = offer.regular_price > offer.price ? Math.round((1 - offer.price / offer.regular_price) * 100) : 0;
    const store = STORE_NAMES[offer.store];
    const info = [store, offer.brand, offer.size].filter(Boolean).map(escapeHtml).join(' · ');
    return `<li class="offer">
        <label title="${escapeHtml(offer.name)}${before ? ` (ord. ${before})` : ''}">
            <input type="checkbox" value="${offer.id}" ${picked.has(offer.id) ? 'checked' : ''}>
            <span class="offer-text">
                <span class="offer-name">${escapeHtml(offer.name)}</span>
                <span class="offer-info"><b>${escapeHtml(now)}</b>${offer.member_only ? ' (medlem)' : ''} · ${info}</span>
            </span>
            ${discount ? `<span class="discount">−${discount}%</span>` : ''}
        </label>
        <a class="offer-link" href="${safeUrl(offer.url)}" target="_blank" rel="noopener" aria-label="Visa ${escapeHtml(offer.name)} hos ${store}">${icon('open_in_new')}</a>
    </li>`;
}

export function render() {
    const query = fold(search.value.trim());
    const active = [...groups.querySelectorAll('[aria-pressed="true"]')].map((b) => b.dataset.group);
    const shown = offers.filter((o) => (!active.length || active.includes(o.group))
        && (!query || fold(`${o.name} ${o.ingredient} ${o.brand ?? ''}`).includes(query)));
    // Picked ones stay on top, so they're easy to find and undo
    shown.sort((a, b) => picked.has(b.id) - picked.has(a.id));
    list.innerHTML = shown.map(offerHtml).join('')
        || `<li class="offers-empty">${offers.length ? 'Inga varor matchar.' : 'Inga erbjudanden just nu för de här butikerna.'}</li>`;
    list.removeAttribute('aria-busy');
    showCount(shown.length);
}

function showCount(shown = list.querySelectorAll('.offer').length) {
    count.textContent = picked.size ? `${picked.size} ${picked.size === 1 ? 'vara vald' : 'varor valda'}`
        : `${shown} ${shown === 1 ? 'vara' : 'varor'} på kampanj. Välj några, eller bläddra bland alla recept nedan.`;
    clear.hidden = !picked.size;
}

export function setOffers(next) {
    offers = next;
    const ids = new Set(next.map((o) => o.id));
    for (const id of picked) if (!ids.has(id)) picked.delete(id);
    render();
}

export function initOffers(onPick) {
    list.addEventListener('change', (e) => {
        const id = Number(e.target.value);
        if (e.target.checked) picked.add(id); else picked.delete(id);
        showCount();                         // no re-sort here: the row must not jump away under the pointer
        onPick();
    });
    search.addEventListener('input', render);
    groups.addEventListener('click', (e) => {
        const chip = e.target.closest('.chip');
        if (!chip) return;
        chip.setAttribute('aria-pressed', chip.getAttribute('aria-pressed') !== 'true');
        render();
    });
    clear.addEventListener('click', () => { picked.clear(); render(); onPick(); });
}
