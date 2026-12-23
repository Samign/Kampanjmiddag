import { get } from './api.js';
import { initOffers, picked, setOffers } from './offers.js';
import { cardHtml, detailHtml, pickHtml, skeletonHtml } from './recipes.js';
import { toast } from './toast.js';
import { STORE_NAMES, debounce, storage } from './util.js';

const PAGE = 24;
const $ = (id) => document.getElementById(id);
const stores = [...document.querySelectorAll('#stores .store')];

let shown = 0;
let total = 0;
let request;                                 // the running recipe search; a newer one cancels it

// ── What the visitor has chosen ──────────────────────────────────────────────
const activeStores = () => stores.filter((b) => b.getAttribute('aria-pressed') === 'true').map((b) => b.dataset.store);
const choice = () => ({
    stores: activeStores().length === stores.length ? '' : activeStores().join(','),
    offers: [...picked].sort((a, b) => a - b).join(','),
});

// ── Offers and recipes ───────────────────────────────────────────────────────
async function loadOffers() {
    $('offers').setAttribute('aria-busy', 'true');
    try {
        setOffers(await get('offers', { stores: choice().stores }));
    } catch (error) {
        console.error(error);
        setOffers([]);
        toast.error('Kunde inte hämta erbjudandena. Försök igen om en stund.');
    }
}

async function loadRecipes({ more = false } = {}) {
    request?.abort();
    request = new AbortController();
    const { signal } = request;
    const box = $('recipes');
    if (!more) {
        shown = 0;
        if (!box.querySelector('.recipe-card')) box.innerHTML = skeletonHtml;
        box.classList.add('is-loading');
    }
    try {
        const data = await get('recipes', { ...choice(), sort: $('sort-select').value, limit: PAGE, offset: shown || '' }, signal);
        const html = data.recipes.map(cardHtml).join('');
        if (more) box.insertAdjacentHTML('beforeend', html);
        else box.innerHTML = html || emptyHtml();
        shown += data.recipes.length;
        if (!more) total = data.total;
        $('count').textContent = total ? `${total} recept` : 'Recept';
        $('more').hidden = !data.recipes.length || shown >= total;
        box.classList.remove('is-loading');
    } catch (error) {
        if (error.name === 'AbortError') return;
        console.error(error);
        box.classList.remove('is-loading');
        if (!more) box.innerHTML = '<div class="empty"><h3>Något gick fel</h3><p>Ladda om sidan för att försöka igen.</p></div>';
        toast.error('Kunde inte hämta recepten.');
    }
}

const emptyHtml = () => `<div class="empty"><h3>Inga recept hittades</h3><p>${picked.size
    ? 'Välj någon vara till, eller ta bort en.' : 'Prova att lägga till en butik.'}</p></div>`;

// ── Surprise me ──────────────────────────────────────────────────────────────
let lastPick;
async function surprise() {
    if (!total) return toast.info('Det finns inga recept att välja bland just nu.');
    const pool = Math.min(total, 60);        // the 60 best savings, not the whole tail
    let offset = Math.floor(Math.random() * pool);
    if (pool > 1 && offset === lastPick) offset = (offset + 1) % pool;
    lastPick = offset;
    try {
        const { recipes: [recipe] } = await get('recipes', { ...choice(), limit: 1, offset: offset || '' });
        if (!recipe) return undefined;
        $('pick').innerHTML = pickHtml(recipe);
        const smooth = !matchMedia('(prefers-reduced-motion: reduce)').matches;
        $('pick').scrollIntoView({ behavior: smooth ? 'smooth' : 'auto', block: 'center' });
    } catch (error) {
        console.error(error);
        toast.error('Kunde inte välja ett recept.');
    }
    return undefined;
}

// ── One recipe ───────────────────────────────────────────────────────────────
async function openRecipe(id) {
    try {
        const recipe = await get(`recipes/${id}`, choice());
        // The same package can cover two lines; it's only bought (and saved on) once
        const deals = new Map(recipe.ingredients.filter((i) => i.offer).map((i) => [i.offer.id, i.offer.saving]));
        recipe.savings = [...deals.values()].reduce((a, b) => a + b, 0);
        $('recipe').innerHTML = detailHtml(recipe);
        $('recipe').showModal();
        $('recipe').scrollTop = 0;
    } catch (error) {
        console.error(error);
        toast.error('Kunde inte öppna receptet.');
    }
}

// ── Header ───────────────────────────────────────────────────────────────────
async function showStatus() {
    const rows = await get('status').catch(() => []);
    const times = rows.map((r) => r.updated_at).filter(Boolean).sort();
    if (!times.length) return;
    const when = new Intl.DateTimeFormat('sv-SE', { weekday: 'short', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });
    const late = rows.filter((r) => r.failing).map((r) => STORE_NAMES[r.store]);
    $('updated').textContent = `Uppdaterad ${when.format(new Date(times.at(-1)))}${late.length ? `, utom ${late.join(' och ')}` : ''}`;
}

function initTheme() {
    const dark = matchMedia('(prefers-color-scheme: dark)');
    const isDark = () => (document.documentElement.dataset.theme ?? (dark.matches ? 'dark' : 'light')) === 'dark';
    const draw = () => { $('theme').firstElementChild.textContent = isDark() ? 'light_mode' : 'dark_mode'; };
    $('theme').addEventListener('click', () => {
        const theme = isDark() ? 'light' : 'dark';
        document.documentElement.dataset.theme = theme;
        storage('theme', theme);
        draw();
    });
    dark.addEventListener('change', draw);
    draw();
}

// ── Start ────────────────────────────────────────────────────────────────────
function initStores() {
    let saved = [];
    try { saved = JSON.parse(storage('stores') ?? '[]'); } catch { /* old or broken value */ }
    saved = Array.isArray(saved) ? saved.filter((s) => s in STORE_NAMES) : [];
    if (saved.length) stores.forEach((b) => b.setAttribute('aria-pressed', saved.includes(b.dataset.store)));
    $('stores').addEventListener('click', async (e) => {
        const chip = e.target.closest('.store');
        if (!chip) return;
        const on = chip.getAttribute('aria-pressed') === 'true';
        if (on && activeStores().length === 1) return toast.info('Välj minst en butik.');
        chip.setAttribute('aria-pressed', !on);
        storage('stores', JSON.stringify(activeStores()));
        await loadOffers();                  // first, because it drops picks from the shop just removed
        return loadRecipes();
    });
}

initTheme();
initStores();
initOffers(debounce(loadRecipes, 200));
$('sort-select').addEventListener('change', () => loadRecipes());
$('more').addEventListener('click', () => loadRecipes({ more: true }));
$('surprise').addEventListener('click', surprise);
document.addEventListener('click', (e) => {
    const opener = e.target.closest('[data-id]');
    if (opener) openRecipe(opener.dataset.id);
    else if (e.target.closest('[data-again]')) surprise();
    else if (e.target.closest('[data-close]') || e.target === $('recipe')) $('recipe').close();
});

showStatus();
loadOffers();
loadRecipes();
