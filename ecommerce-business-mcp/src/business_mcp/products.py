"""
Product information retrieval module.

Provides functions for retrieving product information from text files using fuzzy matching.
"""

from pathlib import Path
from typing import List, Tuple
from thefuzz import fuzz
import logging

logger = logging.getLogger(__name__)

# Default threshold for fuzzy matching (lower than order matching for flexibility)
FUZZY_MATCH_THRESHOLD = 60


def _get_products_directory() -> Path:
    """Get the path to the products data directory."""
    # Path relative to this module's location
    module_dir = Path(__file__).parent
    return module_dir / "data" / "products"


def _extract_product_name_from_file(file_path: Path) -> str:
    """
    Extract product name from the first line of a product file.
    
    Product files start with a line like "Product Name (PROD-X)".
    This function extracts just the product name part.
    
    Args:
        file_path: Path to the product file.
    
    Returns:
        Product name string, or empty string if extraction fails.
    """
    try:
        with file_path.open(encoding="utf-8") as f:
            first_line = f.readline().strip()
            # Extract product name before the parentheses (e.g., "Wireless Headphones (PROD-A)" -> "Wireless Headphones")
            if "(" in first_line:
                product_name = first_line.split("(")[0].strip()
            else:
                product_name = first_line
            return product_name
    except Exception as e:
        logger.warning(f"Failed to extract product name from {file_path}: {e}")
        return ""


def find_product_files_by_query(product_query: str, top_k: int = 3) -> List[Tuple[str, int]]:
    """
    Find product files matching a query using fuzzy matching on product names.
    
    Scans all product files in the data/products directory and uses fuzzy string
    matching to find the top k most relevant products based on product name similarity.
    
    Args:
        product_query: The user's product query/question to match against.
        top_k: Number of top matching products to return (default: 3, max: 10).
    
    Returns:
        List of tuples containing (filename, similarity_score) for the top k matches.
        Sorted by score descending. Only includes matches above the threshold.
    """
    products_dir = _get_products_directory()
    
    if not products_dir.exists():
        logger.error(f"Products directory not found: {products_dir}")
        return []
    
    matches = []
    query_lower = product_query.lower()
    
    # Scan all .txt files in the products directory
    for file_path in products_dir.glob("*.txt"):
        product_name = _extract_product_name_from_file(file_path)
        if not product_name:
            continue
        
        # Calculate similarity score
        score = fuzz.ratio(query_lower, product_name.lower())
        
        if score >= FUZZY_MATCH_THRESHOLD:
            matches.append((file_path.name, score))
            logger.debug(f"Match found: {file_path.name} (product: {product_name}, score: {score})")
    
    # Sort by score descending
    matches.sort(key=lambda x: x[1], reverse=True)
    
    # Return top k
    return matches[:top_k]


def get_product_info(product_query: str, top_k: int = 3) -> Tuple[str, List[str], List[int]]:
    """
    Retrieve product information for products matching a query.
    
    Uses fuzzy matching to find relevant product files and returns their
    combined content along with metadata about which files matched.
    
    Args:
        product_query: The user's product query/question.
        top_k: Number of top matching products to retrieve (default: 3).
    
    Returns:
        Tuple containing:
        - product_information: Concatenated content from matching product files
        - matched_files: List of filenames that matched
        - match_scores: List of similarity scores (same order as matched_files)
    
    Returns empty strings and empty lists if no matches found.
    """
    products_dir = _get_products_directory()
    
    # Find matching files
    matches = find_product_files_by_query(product_query, top_k)
    
    if not matches:
        logger.info(f"No product matches found for query: {product_query}")
        return "", [], []
    
    matched_files = []
    match_scores = []
    product_contents = []
    
    for filename, score in matches:
        file_path = products_dir / filename
        
        try:
            content = file_path.read_text(encoding="utf-8")
            product_contents.append(f"--- Product: {filename} (Match Score: {score}%) ---\n\n{content}\n\n")
            matched_files.append(filename)
            match_scores.append(score)
            logger.info(f"Retrieved product info from {filename} (score: {score})")
        except Exception as e:
            logger.error(f"Failed to read product file {file_path}: {e}")
            # Continue with other files even if one fails
    
    product_information = "".join(product_contents)
    
    return product_information, matched_files, match_scores

