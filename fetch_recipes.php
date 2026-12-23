<?php
header('Content-Type: application/json');

$db = new PDO('pgsql:host=db;port=5432;dbname=kampanjmiddag', 'sammy', 'Sammydammy123');
$db->setAttribute(PDO::ATTR_ERRMODE, PDO::ERRMODE_EXCEPTION);

$selectedIngredients = isset($_POST['ingredients']) ? $_POST['ingredients'] : '';
$selectedStores = isset($_POST['stores']) ? trim($_POST['stores']) : '';

if (empty($selectedIngredients)) {
    echo '<p>No ingredient selected.</p>';
    return;
}

if (empty($selectedStores)) {
    echo 'nah what the hell';
    return;
}

// Fetch products for selected stores
$storeArray  = array_map('trim', explode(',', $selectedStores));

$placeholders = implode(',', array_fill(0, count($storeArray), '?'));
$sql = "SELECT * FROM products WHERE store IN ($placeholders)";
$stmt = $db->prepare($sql);

foreach ($storeArray as $i => $store) {
    $stmt->bindValue($i + 1, $store, PDO::PARAM_STR);
}

$stmt->execute();
$allProductsArray = $stmt->fetchAll(PDO::FETCH_ASSOC);

$inputArray = explode(',', $selectedIngredients);

if ($inputArray) {
    // build query using ANY
    $sql = "SELECT *
            FROM recipes
            WHERE " . implode(" OR ", array_fill(0, count($inputArray), "? = ANY(main_ingredient)"));

    $stmt = $db->prepare($sql);

    foreach ($inputArray as $i => $ingredient) {
        $stmt->bindValue($i + 1, $ingredient, PDO::PARAM_STR);
    }
    $stmt->execute();
    $recipeResults = $stmt->fetchAll(PDO::FETCH_ASSOC);
} else {
    $recipeResults = [];
}

$sql = "
WITH blacklist AS (
    SELECT unnest(ARRAY[
        'vatten', 'saft', 'juice', 'sås',
        'röda', 'blåa', 'dusch', 'gula', 'gröna', 'salt', 'salt och peppar', 'peppar'
    ]) AS word
),
selected_recipes AS (
    SELECT *
    FROM recipes
    WHERE main_ingredient && :ingredients
),
recipe_ingredients AS (
    SELECT DISTINCT
        id,
        name,
        main_ingredient,
        description,
        link,
        image_link,
        trim(regexp_replace(lower(unnest(string_to_array(ingredients, ','))),'\s+', ' ', 'g')) AS ingredient
    FROM selected_recipes
),
ranked_matches AS (
    SELECT
        r.id,
        r.name AS recipe_name,
        r.main_ingredient AS search_ingredient,
        r.description,
        r.link AS recipe_link,
        r.image_link AS recipe_image,
        r.ingredient,
        p.name AS product_name,
        p.store,
        p.price,
        p.old_price,
        p.link AS product_link,
        SIMILARITY(lower(p.name), r.ingredient) AS similarity_score,
        DENSE_RANK() OVER (
            PARTITION BY r.id, r.ingredient
            ORDER BY SIMILARITY(lower(p.name), r.ingredient) DESC
        ) AS rn
    FROM recipe_ingredients r
    JOIN products p
      ON SIMILARITY(unaccent(lower(p.name)), unaccent(r.ingredient)) > 0.4
    WHERE NOT EXISTS (
        SELECT 1 FROM blacklist b
        WHERE lower(p.name) LIKE '%' || lower(b.word) || '%'
    )
        AND lower(p.store) = ANY(:stores)
)
SELECT
    id,
    recipe_name AS title,
    search_ingredient AS searchIngredient,
    description,
    recipe_link AS link,
    recipe_image AS image,
    json_agg(
        json_build_object(
            'ingredient', ingredient,
            'label', product_name,
            'store', store,
            'price', price,
            'oldprice', old_price,
            'link', product_link,
            'similarity', similarity_score
        )
        ORDER BY price DESC
    ) AS ingredients,
    ROUND(SUM(old_price) - SUM(price)) AS savings,
    ROUND(
        CASE WHEN SUM(old_price) > 0
            THEN ((SUM(old_price) - SUM(price)) / SUM(old_price)) * 100
            ELSE 0
        END
    ) AS savingPercentage
FROM ranked_matches
WHERE rn = 1  -- only take the closest match per ingredient
GROUP BY id, recipe_name, search_ingredient, description, recipe_link, recipe_image
ORDER BY savings DESC;

";


$stmt = $db->prepare($sql);
$stmt->bindValue(':ingredients', '{' . implode(',', $inputArray) . '}', PDO::PARAM_STR);
$stmt->bindValue(':stores', '{' . implode(',', $storeArray) . '}', PDO::PARAM_STR);
$stmt->execute();
$recipesJson = $stmt->fetchAll(PDO::FETCH_ASSOC);

$response = 
[
    'debug' => $recipesJson,
    'count' => count($recipesJson)
];

echo json_encode($recipesJson, JSON_PRETTY_PRINT | JSON_UNESCAPED_UNICODE);
