<?php
header('Content-Type: application/json');

// Get and sanitize the selected stores from POST
$selectedStores = isset($_POST['stores']) ? trim($_POST['stores']) : '';

// If empty, return early with a message
if (empty($selectedStores)) {
    // echo '<option value="">Inga butiker valda :(</option>';
    exit;
}

// Split the comma-separated string into an array and clean it
$storeArray = array_filter(array_map('trim', explode(',', $selectedStores)));

// If no valid stores after cleaning, return early
if (empty($storeArray)) {
    // echo '<option value="">Inga butiker valda</option>';
    echo json_decode('{"error":"No valid stores selected"}');
    exit;
}

try {
    $db = new PDO('pgsql:host=db;port=5432;dbname=kampanjmiddag', 'sammy', 'Sammydammy123');
    $db->setAttribute(PDO::ATTR_ERRMODE, PDO::ERRMODE_EXCEPTION);
    
    // Create placeholders like ?,?,? based on the number of stores
    $placeholders = implode(',', array_fill(0, count($storeArray), '?'));

    // Prepare SQL with placeholders and correct logic grouping
    $sql = "SELECT * FROM products 
            WHERE store IN ($placeholders)
            AND category IN ('protein', 'vegetable', 'carbohydrate')
            ORDER BY category, name";

    $stmt = $db->prepare($sql);

    // $sql = "SELECT * FROM recipes ORDER BY category, name";
    
    $stmt = $db->prepare($sql);
    // Bind each store to the correct placeholder
    foreach ($storeArray as $index => $store) {
        $stmt->bindValue($index + 1, $store, PDO::PARAM_STR);
    }
    // Execute the query
    $stmt->execute();

    echo json_encode($stmt->fetchAll(PDO::FETCH_ASSOC));
    
    // Group the results by category
    // $categories = [
    //     'protein' => [],
    //     'vegetable' => [],
    //     'Carbohydrate' => []
    // ];
    
    // // Track if we found any products
    // $productsFound = false;

    // while ($row = $stmt->fetch(PDO::FETCH_ASSOC)) {
    //     $productsFound = true;
    //     $categories[strtolower($row['category'])][] = $row;
    // }

    // // If no products found, return a message
    // if (!$productsFound) {
    //     echo '<option value="">No ingredients found for selected stores</option>';
    // } else {
    //     // Output options grouped by category
    //     foreach ($categories as $category => $products) {
    //         if (!empty($products)) {
    //             // echo '<optgroup label="' . htmlspecialchars(ucfirst($category)) . '">';
    //             foreach ($products as $product) {
    //                 echo '<div class="product"> <input type="checkbox" id="' . htmlspecialchars($product['name']) . '" name="' . htmlspecialchars($product['name']) . '"/> 
    //                 <label for="' . htmlspecialchars($product['name']) . '">' . htmlspecialchars($product['name']) . ' från ' . htmlspecialchars($product['store']) . ' </label></div>'; ;
    //             }
    //             // echo '</optgroup>';
    //         }
    //     }
    // }
    
} catch (Exception $e) {
    http_response_code(500);
    echo json_encode(['error' => 'Database error: ' . $e->getMessage()]);
    // echo "<script>console.error('DB connection failed: " . addslashes($e->getMessage()) . "');</script>";
    // // Log the error (to a file, not to the output)
    // error_log('Database error: ' . $e->getMessage());
    
    // // Return a user-friendly message
    // echo '<option value="">Error loading ingredients</option>';
}
?>
