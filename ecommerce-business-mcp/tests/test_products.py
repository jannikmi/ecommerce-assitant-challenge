"""
Tests for product information retrieval functionality.
"""

import pytest
from pathlib import Path
from business_mcp.products import (
    find_product_files_by_query,
    get_product_info,
    _get_products_directory,
    _extract_product_name_from_file,
    FUZZY_MATCH_THRESHOLD,
)


def test_get_products_directory():
    """Test that the products directory path is correctly constructed."""
    products_dir = _get_products_directory()
    assert products_dir.exists()
    assert products_dir.is_dir()
    assert products_dir.name == "products"
    assert products_dir.parent.name == "data"


def test_extract_product_name_from_file():
    """Test product name extraction from file content."""
    products_dir = _get_products_directory()
    
    # Test with PROD-A.txt (Wireless Headphones)
    prod_a_path = products_dir / "PROD-A.txt"
    assert prod_a_path.exists()
    
    product_name = _extract_product_name_from_file(prod_a_path)
    assert product_name == "Wireless Headphones"
    
    # Test with PROD-B.txt (USB-C Charger)
    prod_b_path = products_dir / "PROD-B.txt"
    assert prod_b_path.exists()
    
    product_name = _extract_product_name_from_file(prod_b_path)
    assert product_name == "USB-C Charger"


@pytest.mark.parametrize(
    "query, expected_min_matches, expected_filenames",
    [
        ("wireless headphones", 1, ["PROD-A.txt"]),  # Exact match
        ("headphones", 1, ["PROD-A.txt"]),  # Partial match
        ("wireless headfones", 1, ["PROD-A.txt"]),  # Fuzzy match (typo)
        ("usb charger", 1, ["PROD-B.txt"]),  # Partial match
        ("usb-c charger", 1, ["PROD-B.txt"]),  # Exact match
        ("keyboard", 1, ["PROD-C.txt"]),  # Partial match
        ("ergonomic", 1, ["PROD-C.txt"]),  # Partial match
        ("gaming mouse", 1, ["PROD-D.txt"]),  # Exact match
        ("smart watch", 1, ["PROD-E.txt"]),  # Exact match
        ("laptop stand", 1, ["PROD-F.txt"]),  # Exact match
        # Note: Single words like "mouse", "watch", "stand" may not match well
        # with fuzzy matching threshold of 60% as they compare against full product names
    ],
)
def test_find_product_files_by_query(query, expected_min_matches, expected_filenames):
    """Test finding product files by query with various matches."""
    matches = find_product_files_by_query(query, top_k=5)
    
    assert len(matches) >= expected_min_matches
    
    # Check that expected filenames are in the results
    matched_filenames = [filename for filename, _ in matches]
    for expected_filename in expected_filenames:
        assert expected_filename in matched_filenames, f"Expected {expected_filename} in matches"
    
    # Verify matches are sorted by score (descending)
    if len(matches) > 1:
        scores = [score for _, score in matches]
        assert scores == sorted(scores, reverse=True), "Matches should be sorted by score descending"
    
    # Verify all scores are above threshold
    for filename, score in matches:
        assert score >= FUZZY_MATCH_THRESHOLD, f"Score {score} below threshold {FUZZY_MATCH_THRESHOLD}"


def test_find_product_files_by_query_no_matches():
    """Test that queries with no matches return empty list."""
    matches = find_product_files_by_query("completely nonexistent product xyz", top_k=5)
    assert matches == []


def test_find_product_files_by_query_top_k_limit():
    """Test that top_k parameter limits the number of results."""
    # Use a broad query that might match multiple products
    matches = find_product_files_by_query("electronics", top_k=2)
    assert len(matches) <= 2


@pytest.mark.parametrize(
    "query, expected_min_products, expected_content_keywords",
    [
        ("wireless headphones", 1, ["Wireless Headphones", "PROD-A", "99.99", "Bluetooth"]),
        ("usb charger", 1, ["USB-C Charger", "PROD-B", "15.00", "Power Delivery"]),
        ("keyboard", 1, ["Ergonomic Keyboard", "PROD-C", "75.00", "mechanical"]),
        ("gaming mouse", 1, ["Gaming Mouse", "PROD-D", "50.00", "DPI"]),
        ("smart watch", 1, ["Smart Watch", "PROD-E", "199.99", "fitness"]),
        ("laptop stand", 1, ["Laptop Stand", "PROD-F", "30.00", "adjustable"]),
    ],
)
def test_get_product_info(query, expected_min_products, expected_content_keywords):
    """Test retrieving product information for queries."""
    product_info, matched_files, match_scores = get_product_info(query, top_k=3)
    
    assert len(matched_files) >= expected_min_products
    assert len(match_scores) == len(matched_files)
    assert len(product_info) > 0
    
    # Verify that all expected keywords are in the product information
    product_info_lower = product_info.lower()
    for keyword in expected_content_keywords:
        assert keyword.lower() in product_info_lower, f"Expected keyword '{keyword}' not found in product info"
    
    # Verify scores are in descending order
    if len(match_scores) > 1:
        assert match_scores == sorted(match_scores, reverse=True), "Scores should be in descending order"
    
    # Verify all scores are above threshold
    for score in match_scores:
        assert score >= FUZZY_MATCH_THRESHOLD


def test_get_product_info_no_matches():
    """Test that queries with no matches return empty results."""
    product_info, matched_files, match_scores = get_product_info("nonexistent product xyz", top_k=3)
    
    assert product_info == ""
    assert matched_files == []
    assert match_scores == []


def test_get_product_info_top_k():
    """Test that top_k parameter limits the number of products returned."""
    # Use a query that might match multiple products
    product_info, matched_files, match_scores = get_product_info("electronics device", top_k=2)
    
    assert len(matched_files) <= 2
    assert len(match_scores) <= 2


def test_get_product_info_multiple_products():
    """Test retrieving information for multiple products."""
    # Query that might match multiple products (like "device" or "electronics")
    product_info, matched_files, match_scores = get_product_info("device", top_k=3)
    
    # Should return some matches if any products match
    if len(matched_files) > 0:
        assert len(product_info) > 0
        
        # Verify format includes separator/delimiter
        assert "--- Product:" in product_info or "PROD-" in product_info
        
        # Verify all matched files are in the content
        for filename in matched_files:
            assert filename in product_info


def test_get_product_info_content_format():
    """Test that product information is properly formatted with separators."""
    product_info, matched_files, match_scores = get_product_info("wireless headphones", top_k=1)
    
    assert len(product_info) > 0
    assert "--- Product:" in product_info or "PROD-A" in product_info
    
    # Verify it contains the product ID
    if matched_files:
        assert matched_files[0] in product_info


def test_find_product_files_fuzzy_threshold():
    """Test that fuzzy matching threshold is applied correctly."""
    # Use a query that's similar but not identical (should still match above threshold)
    matches = find_product_files_by_query("wireless headfones", top_k=5)  # Typo: "headfones"
    
    # Should still match "Wireless Headphones" due to fuzzy matching
    matched_filenames = [filename for filename, _ in matches]
    if "PROD-A.txt" in matched_filenames:
        # Find the score for PROD-A
        prod_a_score = next(score for filename, score in matches if filename == "PROD-A.txt")
        assert prod_a_score >= FUZZY_MATCH_THRESHOLD


def test_get_product_info_all_products_exist():
    """Test that all expected product files exist and can be retrieved."""
    expected_products = [
        ("wireless headphones", "PROD-A.txt"),
        ("usb-c charger", "PROD-B.txt"),
        ("ergonomic keyboard", "PROD-C.txt"),
        ("gaming mouse", "PROD-D.txt"),
        ("smart watch", "PROD-E.txt"),
        ("laptop stand", "PROD-F.txt"),
    ]
    
    for query, expected_filename in expected_products:
        product_info, matched_files, match_scores = get_product_info(query, top_k=1)
        
        assert len(product_info) > 0, f"Should find product info for '{query}'"
        assert len(matched_files) > 0, f"Should find matches for '{query}'"
        assert expected_filename in matched_files, f"Should match {expected_filename} for '{query}'"

