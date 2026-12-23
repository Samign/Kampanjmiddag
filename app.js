// Main initialization when page loads
window.onload = function () {
    initializeStoreButtons();
    initializeEventListeners();
    tryFetchFeaturedRecipe();

    const toggle = this.document.getElementById('mode-switch');
    const modeText = this.document.querySelector('.mode-text');
    const root = this.document.documentElement;

    if (!this.localStorage.getItem('stores')) {
        const defaultStores = ['citygross', 'ica', 'willys', 'coop'];
        this.localStorage.setItem('stores', JSON.stringify(defaultStores));
    }

    JSON.parse(this.localStorage.getItem('stores')).forEach(store => {
        const activeButtons = document.querySelectorAll('[id=inactive]');
        activeButtons.forEach(button => {
            if (button.dataset.store === store) {
                activateStore(button);
            }
        });
    });

    getIngredients();
    
    toggle.checked = root.classList.contains('dark');
    modeText.textContent = toggle.checked ? 'Dark mode' : 'Light mode';

    toggle.addEventListener('change', function () {
        root.classList.toggle('dark', toggle.checked);
        modeText.textContent = toggle.checked ? 'Dark mode' : 'Light mode';
        localStorage.setItem('theme', toggle.checked ? 'dark' : 'light');
    });

    const selectButton = this.document.querySelector('.select-button');
    selectButton.addEventListener('click', () => {
        const fieldset = this.document.getElementById('ingredient-list-fieldset');
        const checkboxesContainers = fieldset.querySelectorAll('.product:not([style*="display: none"])');

        const checkboxes = Array.from(checkboxesContainers).map(container => container.querySelector('input[type="checkbox"]'));

        const selectMode = selectButton.dataset.mode === 'select';

        checkboxes.forEach(checkbox => {
            checkbox.checked = selectMode;
        });

        selectButton.dataset.mode = selectMode ? 'deselect' : 'select';
        selectButton.textContent = selectMode ? 'Avmarkera alla' : 'Markera alla';
    });

    const search = this.document.getElementById('search');
    const ingredientList = this.document.getElementById('ingredient-list');

    let searchTimeout;

    search.addEventListener('input', () => {
        clearTimeout(searchTimeout);
        searchTimeout = setTimeout(() => {
            const query = normalizeString(search.value);
            ingredientList.querySelectorAll('.product').forEach(item => {
                const text = normalizeString(item.getAttribute('for') || item.textContent);
                const matches = text.includes(query);
                item.style.display = matches ? 'block' : 'none';
            });
        }, 150);
    });
};

function normalizeString(str) {
    return str.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
}

// Wait until .on-sale-ingredient elements are present before adding event listeners
function waitForOnSaleIngredients(retries = 20) {
    const buttons = document.querySelectorAll('.on-sale-ingredient');
    if (buttons.length > 0) {
        buttons.forEach(function (button) {
            button.addEventListener('click', function (event) {
                event.stopPropagation();
                event.preventDefault();
                const url = button.getAttribute('data-url');
                if (url) {
                    window.open(url, '_blank');
                }
            });
        });
    } else if (retries > 0) {
        setTimeout(() => waitForOnSaleIngredients(retries - 1), 200);
    }
}
document.addEventListener('DOMContentLoaded', function () {
    waitForOnSaleIngredients();
});

// Initialize store buttons with correct active/inactive states
function initializeStoreButtons() {
    const storeButtons = document.querySelectorAll('.store-button');

    storeButtons.forEach(button => {

        // Add click event listener
        button.addEventListener('click', function () {
            toggleStoreButtonState(this);
        });
    });
}

// Set up all event listeners
function initializeEventListeners() {
    // Randomize button
    const randomizeButton = document.getElementById('randomize-button');
    if (randomizeButton) {
        randomizeButton.addEventListener('click', randomizeIngredient);
    }

    // Search button
    const searchButton = document.getElementById('search-button');
    if (searchButton) {
        searchButton.addEventListener('click', fetchRecipes);
    }
}

// Toggle store active/inactive state
function activateStore(button) {
    
    let activeButtons = document.querySelectorAll('[id=active]');

    if (button.id === "active") {
        // Check if at least one store remains active
        if (activeButtons.length <= 1) {
            showToast("Du måste ha minst en butik vald");
            return;
        }

        button.setAttribute("id", "inactive");
        button.classList.remove("store-logo-active");
        button.classList.add("store-logo-inactive");

    } else {
        button.setAttribute("id", "active");
        button.classList.remove("store-logo-inactive");
        button.classList.add("store-logo-active");
    }
}

function toggleStoreButtonState(button) {
    activateStore(button);
    getIngredients();
}

function getIngredients() 
{
    // Extract store names
    activeButtons = document.querySelectorAll('[id=active]');
    const stores = Array.from(activeButtons).map(btn => btn.dataset.store);

    localStorage.setItem('stores', JSON.stringify(stores));

    // Send the selected stores to the server
    sendStoresData(stores);
}

// Display toast message
function showToast(message) {
    const toast = document.getElementById('toast');
    const toastMessage = document.getElementById('toast-message');

    if (toast && toastMessage) {
        toastMessage.textContent = message;
        toast.classList.add('show');

        setTimeout(function () {
            toast.classList.remove('show');
        }, 3000);
    }
}

// Send selected stores to server and update ingredients dropdown
function sendStoresData(stores) {
    const selectedStores = stores.join(',');

    fetch('get_ingredients.php', {
        method: 'POST',
        headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
        body: 'stores=' + encodeURIComponent(selectedStores)
    })
        .then(response => {
            if (!response.ok) throw new Error(`HTTP error! status: ${response.status}`);
            return response.text();
        })
        .then(data => {
            renderIngredientOptions(sortByDiscount(JSON.parse(data)));
        })
        .catch(error => {
            showToast('Kunde inte ladda ingredienser. Försök igen senare.');
            console.log('Error fetching ingredients:', error);
        });
}

function renderIngredientOptions(data) {
    const ingredientList = document.getElementById('ingredient-list');
    ingredientList.innerHTML = '';

    data.forEach(item => {
        price = parseFloat(item.price);
        oldPrice = parseFloat(item.old_price);
        // console.log("Calculating discount for item:", item.name, "Price:", price, "Old Price:", oldPrice);
        const discountPrecentage = ((oldPrice - price )/ oldPrice * 100).toFixed(1);
        const discount = (oldPrice - price).toFixed(2);
        // console.log("Calculated discount:", discount);

        ingredientList.innerHTML += `
        <div class="product">
            <label for="${item.name}">
                <input type="checkbox" name="${item.name}" id="${item.name}">
                <span class="ingredient-checkbox"></span>
                <div class="product-info">
                    <span class="ingredient-name">${item.name}</span>
                    <div class="sale-price-info"> <span class="sale-info">SPARAR</span> <span class="sale-info-numbers"> ${discountPrecentage}%  /  ${discount} kr </span> </div>
                </div>
                <a class="ingredient-store" href="${item.link}" target="_blank">${item.store}</a>
            </label>
        </div>
        `;
    });
}

function sortByDiscount(ingredients) {
    return ingredients.sort((a, b) => {
        let aPrice = parseFloat(a.price);
        let bPrice = parseFloat(b.price);
        let aOldPrice = parseFloat(a.old_price);
        let bOldPrice = parseFloat(b.old_price);
        const discountA = aOldPrice ? ((aOldPrice - aPrice) / aOldPrice) : 0;
        const discountB = bOldPrice ? ((bOldPrice - bPrice) / bOldPrice) : 0;
        return discountB - discountA;
    });
}

// Fetch recipes based on selected ingredient and stores
function fetchRecipes() {

    // Get all active store buttons and extract their store names
    const activeButtons = document.querySelectorAll('[id=active]');
    const stores = Array.from(activeButtons).map(btn => btn.dataset.store);

    // Show loading state
    document.getElementById('recipes-container').innerHTML = `
    <div class="skeleton-card">
    <div class="skeleton skeleton-image"></div>
    <div class="skeleton skeleton-title"></div>
    <div class="skeleton skeleton-text"></div>
    <div class="skeleton skeleton-text"></div>
    <div class="skeleton skeleton-text"></div>
    </div>
    <div class="skeleton-card">
    <div class="skeleton skeleton-image"></div>
    <div class="skeleton skeleton-title"></div>
    <div class="skeleton skeleton-text"></div>
    <div class="skeleton skeleton-text"></div>
    <div class="skeleton skeleton-text"></div>
    </div>
    <div class="skeleton-card">
    <div class="skeleton skeleton-image"></div>
    <div class="skeleton skeleton-title"></div>
    <div class="skeleton skeleton-text"></div>
    <div class="skeleton skeleton-text"></div>
    <div class="skeleton skeleton-text"></div>
    </div>
    `;

    document.getElementById('featured-container').innerHTML = `
    <div class="loading">
    <div class="loading-spinner"></div>
    </div>
    `;

    const ingredientContainer = document.getElementById('ingredient-list');

    const selectedIngredients = [];

    ingredientContainer.querySelectorAll('input[type="checkbox"]').forEach(checkbox => {
        if (checkbox.checked) {
            selectedIngredients.push(checkbox.name);
        };
    });

    if (selectedIngredients.length == 0) return;
    
    // Use fetch API
    fetch('fetch_recipes.php', {
        method: 'POST',
        headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
        body: `ingredients=${encodeURIComponent(selectedIngredients)}&stores=${encodeURIComponent(stores.join(','))}`
    })
        .then(response => {
            if (!response.ok) throw new Error(`HTTP error! status: ${response.status}`);
            return response.json();
        })
        .then(data => {
            processRecipeData(data, selectedIngredients);
        })
        .catch(error => {
            console.error('Error fetching recipes:', error);
            document.getElementById('recipes-container').innerHTML = '<p>Fel vid hämtning av recept.</p>';
            document.getElementById('featured-container').innerHTML = 'Inga utvalda recept';
            showToast('Kunde inte ladda recept. Försök igen senare.');
        });
}

function parseMainIngredientString(str) {
    if (!str) return [];

    // Remove curly braces and quotes, then split by comma
    return str
        .replace(/[{}"]/g, "")   // remove { } and " characters
        .split(",")               // split into parts
        .map(s => s.trim())       // trim whitespace
        .filter(Boolean);         // remove empty entries
}

function checkIngredientMatch(searchIngredient, selectedIngredients) {
    const parsedIngredients = parseMainIngredientString(searchIngredient);

    const match = selectedIngredients.find(word => parsedIngredients.includes(word));

    return match || null;
}

// Process and display recipe data
function processRecipeData(data, selectedIngredients) {
    let htmlArray = new Map();
    let html = '';

    let featuredRecipes = [];

    if (Array.isArray(data) && data.length > 0) {

        const groupedByIngredient = data.reduce((groups, recipe) => {
            let ingredient = '';

            ingredient = checkIngredientMatch(recipe.searchingredient, selectedIngredients);
            
            if (!ingredient) return groups;

            if (!groups[ingredient]) groups[ingredient] = [];

            if (!groups[ingredient].some(r => r.link === recipe.link)){
                groups[ingredient].push(recipe);
            }

            return groups;

        }, {});


        // Sort recipes by savings value (highest first)
        Object.values(groupedByIngredient).forEach(group => {
            group.sort((a, b) => b.savings - a.savings);

            featuredRecipes.push(group[0].id);
        });

        data.forEach((recipe) => {
            // Create recipe card HTML
            htmlArray.set(recipe.id, createRecipeCardHTML(recipe));
        });

        // Add all non-featured recipes to the main container
        htmlArray.forEach((item, key) => {
            if (!featuredRecipes.includes(key)) {
                html += item;
            }
        });
    } else {
        html = '<p>Inga recept hittades.</p>';
    }

    if (featuredRecipes.length > 0) {
        // Update containers
        document.getElementById('featured-container').innerHTML = '';
        featuredRecipes.forEach(recipe_id => {
            document.getElementById('featured-container').innerHTML += htmlArray.get(recipe_id);
        });
    } else {
        document.getElementById('featured-container').innerHTML = 'Inga utvalda recept';
        // randomizeIngredient();
    }

    document.getElementById('recipes-container').innerHTML = html || '<p>Inga ytterligare recept hittades.</p>';
    waitForOnSaleIngredients();
}

// Building HTML for a recipe card 
function createRecipeCardHTML(recipe) {

    const ingredientsArray = Array.isArray(recipe.ingredients) ? recipe.ingredients : JSON.parse(recipe.ingredients);
    
    console.log("Ingredients Array: ", ingredientsArray);

    const grouped = ingredientsArray.reduce((acc, item) => {
        if (!acc[item.ingredient]) acc[item.ingredient] = [];
        acc[item.ingredient].push(item);
        return acc;
    }, {});
    
    let ingredients = '';

    Object.keys(grouped).forEach(ingredientName => {
        const items = grouped[ingredientName];

        items.sort((a,b) => a.price - b.price);

        const bestMatch = items[0];
        const hasAlternatives = items.length > 1;

        console.log("items: ", items);
        
        // CLASS HIDDEN ON OTHER INGREDIENTS THEN WHEN CLICKED HAVE JAVASCRIPT TOGGLE THE CLASS TO SHOW THEM 
        if (hasAlternatives) {
            ingredients += `
            <div class="alternatives">
                <p>${items.length} erbjudanden på ${bestMatch.ingredient}</p>
                <button class="on-sale-ingredient" data-url="${bestMatch.link}">
                    <span class="ingredient-name">${bestMatch.label}</span> 
                    <span class="store-name">från ${bestMatch.store}</span>
                    <div class="price-info">
                        <span class="price">${bestMatch.price} kr</span>
                        <span class="old-price">${bestMatch.oldprice} kr</span>
                    </div>
                </button>
            ${items.slice(1).map(item => `
                <button class="on-sale-ingredient" data-url="${item.link}">
                    <span class="ingredient-name">${item.label}</span> 
                    <span class="store-name">från ${item.store}</span>
                    <div class="price-info">
                        <span class="price">${item.price} kr</span>
                        <span class="old-price">${item.oldprice} kr</span>
                    </div>
                </button>
            `).join('')}
            </div>`;
        } else {
            ingredients += `
            <button class="on-sale-ingredient" data-url="${bestMatch.link}">
                <span class="ingredient-name">${bestMatch.ingredient}</span> 
                <span class="store-name">från ${bestMatch.store}</span>
                <div class="price-info">
                    <span class="price">${bestMatch.price} kr</span>
                    <span class="old-price">${bestMatch.oldprice} kr</span>
                </div>
            </button>`;
        }
});

    return `
        <a class="recipe-card" href="${recipe.link}" target="_blank">
            <div class="ribbon"><span>${recipe.savings} kr billigare</span><span>${recipe.savingpercentage}% rabatt</span></div>
            <div>
                <img src="${recipe.image}" alt="Recipe Image" class="recipe-image">
                <p class="recept-link"> Visa hela receptet på recept.se </p>
            </div>
            <div class="recipe-content">
                <h2 class="recipe-title">${recipe.title}</h2>
                <h4 class="recipe-description">${recipe.description}</h4>
                <div class="ingredients-container">
                    <p class="ingredients-title">Ingredienser som har erbjudande på sig</p>
                    ${ingredients}
                </div>
            </div>
        </a>`;
}

// Randomize ingredient selection
function randomizeIngredient() {

    const ingredientContainer = document.getElementById('ingredient-list');

    const checkboxes = ingredientContainer.querySelectorAll('input[type="checkbox"]');

    if (checkboxes.length === 0) {
        showToast("Inga ingredienser att välja från");
        return;
    }

    // Deselect all checkboxes first
    checkboxes.forEach(checkbox => {
        checkbox.checked = false;
    });

    randomIndex = Math.floor(Math.random() * checkboxes.length);

    checkboxes[randomIndex].checked = true;

    showToast(`Valde slumpmässigt: ${checkboxes[randomIndex].name}`);

    checkboxes[randomIndex].scrollIntoView({ behavior: 'smooth', block: 'center' });

    fetchRecipes();
}

// Try to fetch featured recipe on page load
function tryFetchFeaturedRecipe(retries = 5) {
    const featured = document.getElementById('featured-container');
    if (featured && (featured.textContent.trim() === 'Inga utvalda recept' ||
        featured.textContent.trim() === '' ||
        featured.innerHTML.includes('loading-spinner')) &&
        retries > 0) {

        console.log("Trying to fetch featured recipe, retries left:", retries);

        // Try to select a random ingredient and fetch recipes
        const dropdown = document.getElementById('ingredient-dropdown');
        if (dropdown && dropdown.options.length > 1) {
            randomizeIngredient();
        } else {
            // If dropdown isn't populated yet, wait a bit longer
            setTimeout(() => tryFetchFeaturedRecipe(retries - 1), 500);
        }
    }
}