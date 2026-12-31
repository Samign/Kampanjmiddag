import { STORE_NAMES, escapeHtml, icon, kr, minutes, priceText, safeUrl, siteName, tagHtml } from './util.js';

const image = (recipe) => (safeUrl(recipe.image_url)
    ? `<img src="${safeUrl(recipe.image_url)}" alt="" loading="lazy" decoding="async" referrerpolicy="no-referrer">`
    : placeholder());
const placeholder = () => `<div class="placeholder">${icon('chef_hat')}</div>`;

// A photo that fails to load becomes the placeholder
document.addEventListener('error', (e) => {
    if (e.target instanceof HTMLImageElement && e.target.closest('[data-photo]')) e.target.outerHTML = placeholder();
}, true);

const macros = (r) => (!r.reliable || !(r.kcal > 0) ? '' : `
    <p class="card-macros" title="Uppskattat per portion">
        <span class="m-kcal"><b>${Math.round(r.kcal)}</b> kcal</span>
        <span class="m-protein"><b>${Math.round(r.protein_g)} g</b> protein</span>
    </p>`);

const saving = (r) => (r.savings >= 1 ? `Spara ${Math.round(r.savings)} kr` : '');
const onSale = (r) => `${r.matched} av ${r.total} ingredienser på kampanj`;

export const cardHtml = (r) => `
    <article class="recipe-card" data-course="dinner">
        <div class="recipe-image-container" data-photo>${image(r)}${saving(r) ? `<span class="tag tag-saving"><small>Spara</small> ${Math.round(r.savings)}<small> kr</small></span>` : ''}</div>
        <div class="recipe-content">
            <p class="card-meta">${[r.minutes && `<strong>${minutes(r.minutes)}</strong>`, r.servings && `${r.servings} portioner`, escapeHtml(siteName(r.url))].filter(Boolean).join(', ')}</p>
            <h3><button type="button" class="card-open" data-id="${r.id}">${escapeHtml(r.title)}</button></h3>
            <p class="card-have">${onSale(r)}</p>
            ${macros(r)}
        </div>
    </article>`;

export const skeletonHtml = '<div class="skeleton" aria-hidden="true"><div class="recipe-image-container"></div><i></i><i></i></div>'.repeat(6);

export const pickHtml = (r) => `
    <div class="suggestion">
        <div class="suggestion-image" data-photo>${image(r)}</div>
        <div>
            <h3>${escapeHtml(r.title)}</h3>
            <p>${[r.minutes && minutes(r.minutes), onSale(r), saving(r) && saving(r).toLowerCase()].filter(Boolean).join(', ')}</p>
            <div class="suggestion-actions">
                <button type="button" class="btn p" data-id="${r.id}">Visa receptet</button>
                <button type="button" class="btn" data-again>Ett annat</button>
            </div>
        </div>
    </div>`;

// FoodDecider's nutrition ring
function ringHtml(r) {
    const parts = [['protein', 'Protein', r.protein_g, 4], ['carbs', 'Kolhydrater', r.carbs_g, 4], ['fat', 'Fett', r.fat_g, 9]];
    const total = parts.reduce((sum, [, , g, kcal]) => sum + g * kcal, 0) || 1;
    const around = 2 * Math.PI * 38;
    let offset = 0;
    const arcs = parts.map(([key, , g, kcal]) => {
        const length = (g * kcal / total) * around;
        const arc = `<circle cx="50" cy="50" r="38" class="macro-ring-${key}" transform="rotate(-90 50 50)"
            stroke-dasharray="${Math.max(0, length - 3)} ${around}" stroke-dashoffset="${-offset}"></circle>`;
        offset += length;
        return arc;
    }).join('');
    return `<div class="macro-ring-container">
        <svg class="macro-ring" viewBox="0 0 100 100" role="img" aria-label="${Math.round(r.kcal)} kcal per portion">
            <circle cx="50" cy="50" r="38" class="macro-ring-background"></circle>${arcs}
            <text x="50" y="50" text-anchor="middle" class="macro-calories">${Math.round(r.kcal)}</text>
            <text x="50" y="61" text-anchor="middle" class="macro-calories-label">kcal</text>
        </svg>
        <div class="macro-legend">${parts.map(([key, label, g, kcal]) => `
            <div class="macro-legend-item ${key}">
                <span class="macro-label">${label} <span class="macro-pct">(${Math.round(g * kcal / total * 100)}%)</span></span>
                <span class="macro-value">${Math.round(g)} g</span>
            </div>`).join('')}
        </div>
    </div>`;
}

function nutritionHtml(r) {
    if (!r.servings) return '<p class="rv-muted">Receptet anger inte antal portioner, så värdena går inte att räkna ut.</p>';
    if (!r.reliable) return `<p class="rv-muted">Näringsdata saknas för en stor del av receptet (${r.counted} av ${r.total} ingredienser kunde räknas), därför visas inga siffror.</p>`;
    if (r.nutrition_source === 'site') return `${ringHtml(r)}<p class="rv-muted">Näringsvärden per portion enligt ${escapeHtml(siteName(r.url))}.</p>`;
    const missing = r.total - r.counted;
    return `${ringHtml(r)}<p class="rv-muted">Uppskattat. ${missing
        ? `${missing} av ${r.total} ingredienser saknar mängd eller näringsdata och är inte medräknade, så de verkliga värdena är högre.`
        : 'Alla ingredienser är medräknade.'}</p>`;
}

function lineHtml({ raw, offer }) {
    if (!offer) return `<li>${escapeHtml(raw)}</li>`;
    const { before } = priceText(offer);
    return `<li>${escapeHtml(raw)}
        <a class="deal" href="${safeUrl(offer.url)}" target="_blank" rel="noopener">
            ${tagHtml(offer)}
            <span><span class="deal-name">${escapeHtml(offer.name)}</span>
            <small>${STORE_NAMES[offer.store]}${offer.member_only ? ', medlemspris' : ''}${before ? `, ord. ${before}` : ''}</small></span>
        </a></li>`;
}

export const detailHtml = (r) => `
    <button type="button" class="close-button" aria-label="Stäng" data-close>&times;</button>
    <div class="rv">
        <div class="rvh">
            <div class="expanded-recipe-image" data-photo>${image(r)}</div>
            <div class="rv-info">
                <h2 class="recipe-title" id="recipe-title">${escapeHtml(r.title)}</h2>
                <div class="recipe-time">
                    ${r.minutes ? `<div class="recipe-time-section"><h5>Tid</h5><span>${minutes(r.minutes)}</span></div>` : ''}
                    ${r.servings ? `<div class="recipe-time-section"><h5>Portioner</h5><span>${r.servings}</span></div>` : ''}
                    ${r.savings >= 1 ? `<div class="recipe-time-section"><h5>Du sparar</h5><span>${kr(r.savings)}</span></div>` : ''}
                </div>
                <div class="recipe-actions"><a class="btn p" href="${safeUrl(r.url)}" target="_blank" rel="noopener">Laga receptet på ${escapeHtml(siteName(r.url))} ${icon('open_in_new')}</a></div>
            </div>
        </div>
        <div class="rvb">
            <section class="ingredients">
                <h3>Ingredienser</h3>
                <ul class="lines">${r.ingredients.map(lineHtml).join('')}</ul>
            </section>
            <section class="macros-box"><h3>Näring per portion</h3>${nutritionHtml(r)}</section>
        </div>
    </div>`;
