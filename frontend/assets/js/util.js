export const STORE_NAMES = { ica: 'ICA', willys: 'Willys', coop: 'Coop', citygross: 'City Gross' };

export const escapeHtml = (value) => String(value ?? '').replace(/[&<>"']/g, (c) => (
    { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);

/** Only https links from the shops and recipe site end up in the page. */
export const safeUrl = (url) => (/^https:\/\//.test(url ?? '') ? escapeHtml(url) : '');

const money = new Intl.NumberFormat('sv-SE', { minimumFractionDigits: 0, maximumFractionDigits: 2 });
export const kr = (value) => `${money.format(value).replace(/,(\d)$/, ',$10')} kr`;

export const minutes = (m) => (m < 60 ? `${m} min` : `${Math.floor(m / 60)} h${m % 60 ? ` ${m % 60} min` : ''}`);

export const icon = (name) => `<span class="material-symbols-outlined" aria-hidden="true">${name}</span>`;

/** "koket.se": the site a recipe comes from. */
export const siteName = (url) => { try { return new URL(url).hostname.replace(/^www\./, ''); } catch { return ''; } };

/** "2 för 50 kr" or "39,90 kr/kg", and what it normally costs. */
export function priceText(offer) {
    const unit = offer.price_unit === 'kg' ? '/kg' : '';
    return {
        now: offer.min_qty > 1 && offer.label ? offer.label : kr(offer.price) + unit,
        // Next to "2 för 30 kr" it must be clear that the regular price is for one
        before: offer.regular_price > offer.price ? kr(offer.regular_price) + (unit || (offer.min_qty > 1 ? '/st' : '')) : '',
    };
}

/** The shelf label: "19,90", "2 för 30" or "69 /kg", with the price as the big thing. */
export function tagHtml(offer) {
    const bundle = offer.min_qty > 1 && /^(.*för) (.+?) kr$/.exec(offer.label ?? '');
    const [small, big] = bundle ? [bundle[1], bundle[2]] : ['', kr(offer.price).slice(0, -3)];
    return `<span class="tag">${small ? `<small>${escapeHtml(small)}</small> ` : ''}${escapeHtml(big)}<small>${offer.price_unit === 'kg' ? ' kr/kg' : ' kr'}</small></span>`;
}

export function storage(key, value) {
    try {
        if (value === undefined) return localStorage.getItem(key);
        localStorage.setItem(key, value);
    } catch { /* storage blocked: the choice lasts until the page closes */ }
    return null;
}

export function debounce(fn, ms) {
    let timer;
    return (...args) => { clearTimeout(timer); timer = setTimeout(fn, ms, ...args); };
}
