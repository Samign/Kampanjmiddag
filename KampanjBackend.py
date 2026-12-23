import re
import time
import requests
import json
from bs4 import BeautifulSoup
import asyncio
from playwright.async_api import async_playwright
import psycopg2
from psycopg2.extras import execute_batch
from urllib.parse import quote

DB_PARAMS = {
    'dbname': 'kampanjmiddag',
    'user': 'sammy',
    'password': 'Sammydammy123',
    'host': 'db'
}

def create_db_connection():
    conn = psycopg2.connect(**DB_PARAMS)
    cursor = conn.cursor()
    return conn, cursor

def close_db_connection(conn, cursor):
    conn.commit()
    cursor.close()
    conn.close()

def save_recipes_to_db(recipes):

    conn, cursor = create_db_connection()

    execute_batch(cursor, """
        INSERT INTO recipes (name, main_ingredient, ingredients, link, image_link, description)
        VALUES (%s, %s, %s, %s, %s, %s)
        ON CONFLICT (name) DO UPDATE
        SET main_ingredient = (SELECT ARRAY(SELECT DISTINCT unnest(recipes.main_ingredient || EXCLUDED.main_ingredient))),
            ingredients = EXCLUDED.ingredients,
            link = EXCLUDED.link,
            image_link = EXCLUDED.image_link,
            description = EXCLUDED.description
    """, [
        (r["name"], [r["main_ingredient"]], r["ingredients"], r["link"], r["image_link"], r["description"])
        for r in recipes
    ])

    close_db_connection(conn, cursor)

def resetDB():

    conn, cursor = create_db_connection()

    cursor.execute(f'''
        DELETE FROM products
    ''')
    cursor.execute('ALTER SEQUENCE "products_id_seq" RESTART WITH 1')  # Reset auto-increment for Postgres
    
    cursor.execute(f'''
        DELETE FROM recipes
    ''')
    cursor.execute('ALTER SEQUENCE "recipes_id_seq" RESTART WITH 1')  # Reset auto-increment for Postgres

    close_db_connection(conn, cursor)

# Check if any keyword is in the item name using regular expressions
def search_for_keywords(item, keywords, list, type, blacklist=None):
        for keyword in keywords:
            # Find the full word in 'item' that contains the keyword
            match = re.search(r'\b(\w*' + re.escape(keyword) + r'\w*)\b', item.lower())
            if match:
                fullword = match.group(1)
                if blacklist:
                    for blacklisted_word in blacklist:
                        if re.search(re.escape(blacklisted_word), item.lower()):
                            return None
                list.update({item: fullword})
                return type

def tag_product(names, protein_list, carbohydrate_list, vegetable_list):
    
    protein_keywords = [
    "fläsk", "karré", "kotlett", "kyckling", "steak", "lamm", "fisk", "räkor", "krabba",
    "hummer", "lax", "torsk", "ägg", "halloumi", "keso", "bönor", "ost", 
    "edamame", "linser", "kikärtor", "tofu", "tempeh", "chiafrön", "pumpafrön",
    "solrosfrön", "hampafrön", "stek", "högrev", "entrecôte", "fläskfilé", "bacon", "pluma", "korv",
    "skinka", "biff", "färs", "kött", "chorizo", "ox", "ribs", "ben", "skaldjur", "sill", "makrill", 
    "sardiner", "ansjovis", "kolja", "flundra", "schnitzel", "pork", "stek", "pancetta", "kalkon", "salami", "pepperoni"]
    
    blacklist_keywords = ["bröd", "frukt", "paj", "bullar", "bulle", "katt", "hund", "rost", "krydd", "boost","pizza", "mjukost", "snabbnudlar","chips", "snacks", 
                          "fralla", "ostbågar", "sallad", "pasta", "dressing", "take away", "kaffe", "panna", "baconost", "skagenost", "kräftost", "vårrulle", "vårrullar", "semper", "barnmat"]

    if search_for_keywords(names, protein_keywords, protein_list, type="protein", blacklist=blacklist_keywords):
        return "protein"


    carbohydrate_keywords = [
    "potatis", "pasta", "nudlar", "ris", "bröd", "havregryn", "quinoa", "bulgur", "couscous",
    "korn", "råg", "polenta", "pumpa"
    "müsli", "cornflakes", "granola", "tortilla", "baguette", "ciabatta", "deg", "tortelloni"
    ]

    blacklist_keywords = ["wienerbröd", "chokladbröd", "krisp", "sås","dryck","dricka","snabbnudlar", "dricka", "semper", "barnmat", "risifrutti"]

    if search_for_keywords(names, carbohydrate_keywords, carbohydrate_list, type="carbohydrate", blacklist=blacklist_keywords):
        return "carbohydrate"

    vegetable_keywords = [
    "spenat", "kål", "sallad", "morötter", "rödbetor", "broccoli", 
    "tomater", "paprika", "gurka", "bönor", "ärtor", "linser", "lök",
    "zucchini", "aubergine", "selleri", "morot", "planta",
    "rädisa", "sparris", "kronärtskocka", "pumpa", "squash", "svamp", 
    "avacado", "citron", "Ruccola", "majs", "rödbeta", "rädisor",
    "kålrot", "fänkål", "rotselleri", "majrova", "palsternacka", "äggplanta"]

    blacklist_keywords = ["kaka", "kakor", "pulver", "juice", "dryck", "dricka", "tuc", "semper", "Zingo", "juice", "rismellis", "räk", "sås", "vatten"]
    if search_for_keywords(names, vegetable_keywords, vegetable_list, type="vegetable", blacklist=blacklist_keywords):

        return "vegetable"

    return "other"

def cleanup_name(name):
    if not name:
        return ""

    # --- Step 1: Protect percentages by temporarily replacing them with a placeholder ---
    # e.g. "12%" -> "PERCENT12%"
    name = re.sub(r'(\d+%)', r'PERCENT\1', name)

    # --- Step 2: Remove parenthetical content like "(500 g)" ---
    cleaned = re.sub(r'\(.*?\)', ' ', name)

    # --- Step 3: Remove blacklisted words/phrases (case-insensitive) ---
    blacklist = [
        "klass 1", "klass 2", "förpackning", "förp", "förp\.", "st", "styck", "stycken",
        "kg", "g", "l", "ml", "cl", "pkt", "pack", "fp", "frp", "antal", "ca", "ca\.",
        "färsk", "fryst", "ekologisk", "ekologiskt", "ekologiska", "portion", "bit", "bitar",
        "burk", "påse", "ask", "kartong", "kart\.", "portioner", "frigående", "EKO"
    ]
    pattern = r'\b(?:' + '|'.join(re.escape(w) for w in blacklist) + r')\b'
    cleaned = re.sub(pattern, ' ', cleaned, flags=re.IGNORECASE)

    # --- Step 4: Replace remaining punctuation with spaces and collapse whitespace ---
    cleaned = re.sub(r'[^\wÅÄÖåäö%]+', ' ', cleaned)
    cleaned = re.sub(r'\s+', ' ', cleaned).strip()

    # --- Step 5: Restore the protected percentages ---
    cleaned = cleaned.replace('PERCENT', '')

    return cleaned


def search_citygross(protein_list, carbohydrate_list, vegetable_list):
    
    conn, cursor = create_db_connection()

    # Api call:
    # https://www.citygross.se/api/v1/Loop54/category/2930/products?categoryName=Veckans%20erbjudanden&currentWeekDiscountOnly=true&skip=0&take=24
    
    base_url = "https://www.citygross.se/api/v1/Loop54/category/2930/products"

    params = {
        "categoryName": "Veckans erbjudanden",
        "currentWeekDiscountOnly": "true",
        "skip": 0,
        "take": 24
    }

    while True:
        response = requests.get(base_url, params=params)
        data = response.json()

        products = data.get("items", [])
        if not products:
            print("No more products found.")
            break

        for product in products:
            # Find correct keys
            name = product.get("name", "")
            product_info = product.get("productStoreDetails", {})
            price_info = product_info.get("prices", {})
            promotion_info = price_info.get("activePromotion", {})
            price_detail = promotion_info.get("priceDetails", {})
            price = price_detail.get("price", 0.0)
            
            current_price = price_info.get("currentPrice", 0.0)
            old_price = current_price.get("price", None)
            product_link = "https://www.citygross.se" + product.get("url", "")
            
            # Clean up the name
            #name = name.strip()
            
            name = cleanup_name(name)
            # TOD clean up name from key phrases like "klass 1"

            category = tag_product(name, protein_list, carbohydrate_list, vegetable_list)

            print(f"Product: {name}, Price: {price}, Old Price: {old_price}, Category: {category}, Product link: {product_link}")

            cursor.execute("INSERT INTO products (name, price, old_price, category, store, link) VALUES (%s, %s, %s, %s, %s, %s)", 
                           (name, price, old_price, category, "citygross", product_link))
            
        params["skip"] += params["take"]

        time.sleep(0.5)  # To avoid hitting the API too fast
    
    close_db_connection(conn, cursor)

def search_willys(protein_list, carbohydrate_list, vegetable_list):
    
    conn, cursor = create_db_connection()

    # Api call:
    # https://www.willys.se/search/campaigns/online?q=2110&type=PERSONAL_GENERAL&page=0&size=20
    
    base_url = "https://www.willys.se/search/campaigns/online"

    params = {
        "q": "2110", 
        "type": "PERSONAL_GENERAL",
        "page": 0,
        "size": 20
    }

    while True:
        response = requests.get(base_url, params=params)
        data = response.json()

        products = data.get("results", [])
        if not products:
            print("No more products found.")
            break
        
        for product in products:
            name = product.get("name", "")
            product_info = product.get("potentialPromotions", {})
            price_info = product_info[0].get("price", {})
            price = price_info.get("value", 0.0)
            
            old_price = product.get("priceValue", None) 

            product_link = "https://www.willys.se/erbjudanden/offline-" + product_info[0].get("code", "")
            
            # Clean up the name
            name = cleanup_name(name)

            category = tag_product(name, protein_list, carbohydrate_list, vegetable_list)

            print(f"Product: {name}, Price: {price}, Old Price: {old_price}, Category: {category}, Product link: {product_link}")

            cursor.execute("INSERT INTO Products (name, price, old_price, category, store, link) VALUES (%s, %s, %s, %s, %s, %s)", 
                           (name, price, old_price, category, "willys", product_link))
            
        params["page"] += params["size"]

        time.sleep(0.5)  # To avoid hitting the API too fast
    
    close_db_connection(conn, cursor)

def parse_bundle_offer(bundle_text):
    try:
        parts = bundle_text.split("för")
        if len(parts) == 2:
            bundle_quantity = float(parts[0].strip())
            bundle_price = float(''.join(filter(lambda x: x.isdigit() or x in {'.', ','}, parts[1])).replace(",", "."))
            return bundle_quantity, bundle_price
    except ValueError as e:
        print(f"Could not parse bundle deal numbers. Error: {e}")
    return None, None

def find_key(obj, key):
    results = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k == key:
                results.append(v)
            else:
                results.extend(find_key(v, key))
    elif isinstance(obj, list):
        for item in obj:
            results.extend(find_key(item, key))
    return results

def search_ica(protein_list, carbohydrate_list, vegetable_list):

    conn, cursor = create_db_connection()

    url = "https://handlaprivatkund.ica.se/stores/1004028/promotions?source=header%20dropdown"
    headers = {"User-Agent": "Mozilla/5.0"}

    response = requests.get(url, headers=headers)
    soup = BeautifulSoup(response.text, "html.parser")

    # Find the script by attribute
    script_tag = soup.find("script", {"data-test": "initial-state-script"})

    if script_tag and script_tag.string:

        match = re.search(r'window\.__INITIAL_STATE__\s*=\s*(\{.*\})', script_tag.string, re.DOTALL)
        if not match:
            raise ValueError("Could not find embedded JSON in page.")

        json_text = match.group(1)
        data = json.loads(json_text)

        matches = find_key(data, "productEntities")

        if matches:
            products_dict = matches[0]
            products = list(products_dict.values())  # Convert dict to list for easier iteration

        # Loop through the dictionary of products
        for product in products:

            found_sale = False

            price_info = product.get("price", {})
            current_price = price_info.get("current", {}).get("amount")
            original_price = price_info.get("original", {}).get("amount")

            if original_price and current_price and original_price != current_price:
                found_sale = True

            else:
                offer_description = product.get("offer", {}).get("description")
                if (not original_price):
                    found_sale = True
                    if ("betala för" in offer_description):
                        parts = offer_description.split("betala för")
                        bundle_amount = float(''.join(filter(lambda x: x.isdigit(), parts[0])))
                        pay_for = float(''.join(filter(lambda x: x.isdigit(), parts[1])))
                        original_price = current_price * bundle_amount
                        current_price = current_price * pay_for
                    elif ("för" in offer_description):
                        bundle_amount, bundle_price = parse_bundle_offer(offer_description)
                        original_price = current_price
                        current_price = round(bundle_price / bundle_amount)
                    else:
                        found_sale = False

            if (found_sale):
                name = product.get("name")
                name = cleanup_name(name)

                retailer_id = product.get("retailerProductId")

                # ICA product page URL (constructed)
                product_url = f"https://handlaprivatkund.ica.se/stores/1004247/products/{retailer_id}"
                category = tag_product(name, protein_list, carbohydrate_list, vegetable_list)

                print(f"Product: {name}, Price: {current_price}, Old Price: {original_price}, Category: {category}, Product link: {product_url}")
                cursor.execute("INSERT INTO Products (name, price, old_price, category, store, link) VALUES (%s, %s, %s, %s, %s, %s)", 
                   (name, current_price, original_price, category, "ica", product_url))
                time.sleep(0.5)
    
    close_db_connection(conn, cursor)

def search_coop(protein_list, carbohydrate_list, vegetable_list):

    print("Searching Coop...")

    conn, cursor = create_db_connection()

    async def get_subscription_key_and_body():
        print("getting subscription key...")
        url = "https://www.coop.se/handla/aktuella-erbjudanden/"
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            page = await browser.new_page()

            subscription_key = None
            request_body = None

            async def handle_request(route, request):
                nonlocal subscription_key, request_body
                if "personalization/search/products/promotions" in request.url:
                    if "ocp-apim-subscription-key" in request.headers:
                        subscription_key = request.headers["ocp-apim-subscription-key"]
                    if request.post_data:
                        request_body = json.loads(request.post_data)
                await route.continue_()

            await page.route("**/*", handle_request)
            await page.goto(url)
            await page.wait_for_timeout(5000)
            await browser.close()
            return subscription_key, request_body

    # run playwright
    subscription_key, request_body = asyncio.run(get_subscription_key_and_body())
    if not subscription_key or not request_body:
        print("Failed to get Coop API subscription key or body.")
        return

    api_url = "https://external.api.coop.se/personalization/search/products/promotions?api-version=v1&store=730400&groups=CUSTOMER_PRIVATE&direct=false&only-primary=true"

    page_num = 0
    while True:

        print(f"Fetching Coop page {page_num + 1}...")
        # Coop uses skip/take pagination in request body
        request_body["resultsOptions"]["skip"] = page_num * request_body["resultsOptions"].get("take", 48)

        response = requests.post(
            api_url,
            headers={
                "Content-Type": "application/json",
                "Ocp-Apim-Subscription-Key": subscription_key,
            },
            data=json.dumps(request_body),
        )
        data = response.json()

        products = data.get("results", [])
        items = products.get("items", [])
        
        if not items:
            print("No more Coop products found.")
            break
        

        print(f"Number of Coop products found: {len(items)}")

        for product in items:
            name = product.get("name", "").strip()
            price_info = product.get("onlinePromotions", [])[0]
            price = round(price_info.get("priceData", []).get("b2cPrice", 0) / price_info.get("numberOfProductRequired", 1))
            old_price = product.get("salesPriceData", []).get("b2cPrice", 0)

            nav_category = product.get("navCategories", [])[0]
            if nav_category.get("name") == "":
                nav_category = product.get("navCategories", [])[1]
            
            third_category = nav_category.get("name").replace(", ", "-").replace(" & ", "-").replace(" ","-") + "/"
            try:
                nav_category_2 = nav_category.get("superCategories", [])[0] 
                second_category = nav_category_2.get("name").replace(", ", "-").replace(" & ", "-").replace(" ","-") + "/"
                nav_category_3 = nav_category_2.get("superCategories", [])[0]
                first_category = nav_category_3.get("name").replace(", ", "-").replace(" & ", "-").replace(" ","-") + "/"
            except IndexError:
                second_category = ""
                third_category = ""


            converted_name = name.replace(" ","-")

            product_link = f"https://www.coop.se/handla/varor/{first_category}/{second_category}/{third_category}/{converted_name}-{product.get('ean', '')}"

            # Clean up the name
            name = cleanup_name(name)

            category = tag_product(name, protein_list, carbohydrate_list, vegetable_list)

            print(f"Coop Product: {name}, Price: {price}, Old Price: {old_price}, Category: {category}, Link: {product_link}")

            cursor.execute(
                """
                INSERT INTO Products (name, price, old_price, category, store, link)
                VALUES (%s, %s, %s, %s, %s, %s)
                """,
                (name, price, old_price, category, "coop", product_link),
            )

        page_num += 1
        time.sleep(0.5)  # avoid hitting Coop API too fast

    close_db_connection(conn, cursor)

semaphore = asyncio.Semaphore(3)

async def scrape_food(context, food):
    async with semaphore:
        results = []
        page = await context.new_page()

        async def on_console(msg):
            text = msg.text
            if "UPDATE_RESULTS" in text:
                data = await msg.args[1].json_value()
                recipes = data.get("recipes", {}).get("result", [])
                for r in recipes:
                    title = r.get("title")
                    slug = r.get("slug")
                    results.append({
                        "title": title,
                        "slug": slug
                    })

        page.on("console", on_console)
        url = "https://recept.se/sok?q=" + quote(food, safe="")
        print("loading ", url)

        await page.goto(f"https://recept.se/sok?q={quote(food)}", wait_until="networkidle")
        await page.wait_for_timeout(1000)

        print(f"Found {len(results)} recipes for {food} using link: {url}")

        recipes = []
        for d in results[:20]:  # Limit per food
            name = d.get("title")
            link = "https://recept.se/recept/" + d.get("slug")

            # Open recipe page
            recipe_page = await context.new_page()
            await recipe_page.goto(link)
            await recipe_page.wait_for_timeout(1000)  # small delay to let datalayer populate

            ingredients_list = await recipe_page.evaluate("""() => {
                if (window.dataLayer) {
                    for (const entry of window.dataLayer) {
                        if (entry.recipeIngredients) return entry.recipeIngredients.split(",");
                    }
                }
                return [];
            }""")
            
            ingredients = ", ".join([i.strip() for i in ingredients_list])
            image_elem = await recipe_page.query_selector(
                'head > meta[name="og:image"], head > meta[property="og:image"]'
            )
            image_link = await image_elem.get_attribute('content') if image_elem else ""
            if not image_elem:
                print(f"Image not found for {link}")

            try:
                desc_elem = await recipe_page.query_selector('head meta[name="description"]')
                description = await desc_elem.get_attribute('content') if desc_elem else ""
            except Exception as e:
                print(f"Description not found for {link}: {e}")
                description = ""



            print(f"Scraped recipe: {name}")
            print(f"Ingredients: {ingredients}")
            print(f"Image link: {image_link}")
            print(f"Description: {description}")

            recipes.append({
                "name": name,
                "main_ingredient": food,
                "ingredients": ingredients,
                "link": link,
                "image_link": image_link,
                "description": description,
            })

            await recipe_page.close()

        await page.close()
        return recipes


async def scrape_all_foods(food_list):
    """Scrape multiple foods concurrently using asyncio tasks"""
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(
        headless=True,     
        args=[
            "--disable-blink-features=AutomationControlled",
            "--disable-dev-shm-usage",
            "--no-sandbox",
            "--disable-setuid-sandbox",
            "--disable-gpu",
            "--disable-extensions",
            "--disable-features=IsolateOrigins,site-per-process",
        ])

        context = await browser.new_context()

        # page = await context.new_page()
        # # Accept cookies once
        # await page.goto("https://recept.se", timeout=15000)
        # await page.wait_for_timeout(1000)
        # try:
        #     btn = await page.wait_for_selector("#onetrust-accept-btn-handler", timeout=5000)
        #     await btn.click()
        # except:
        #     print("No cookie button found.")
        #     pass
        # await page.close()

        tasks = [asyncio.create_task(scrape_food(context, food)) for food in food_list]
        results = await asyncio.gather(*tasks)
        await browser.close()

    return [item for sub in results for item in sub]

async def main(protein_list, carbohydrate_list, vegetable_list):
    
    # Only for debugging, fetch products from DB
    conn, cursor = create_db_connection()
    # Get all products from the database
    cursor.execute("SELECT name FROM products")
    products = cursor.fetchall()
    # Extract names and create food_list without duplicates
    food_list = list(set(product[0] for product in products))
    print(f"Found {len(food_list)} unique products for recipe search")
    close_db_connection(conn, cursor)

    #food_list = list(set(list(protein_list.keys()) + list(carbohydrate_list.keys()) + list(vegetable_list.keys())))
    recipes = await scrape_all_foods(food_list)
    save_recipes_to_db(recipes)
    print(f"Inserted {len(recipes)} recipes into Postgres")

if __name__ == "__main__":

    print("Resetting database...")
    resetDB()

    protein_list = {}
    carbohydrate_list = {}
    vegetable_list = {}

    # Fetch foods from api calls
    search_citygross(protein_list, carbohydrate_list, vegetable_list)
    search_willys(protein_list, carbohydrate_list, vegetable_list)
    search_ica(protein_list, carbohydrate_list, vegetable_list)
    search_coop(protein_list, carbohydrate_list, vegetable_list)

    print("Searching for recipes...")
    
    # error in this asyncio where the website is not loaded properly could be headless issue.
    asyncio.run(main(protein_list, carbohydrate_list, vegetable_list))

    print("Recipe search completed.")
