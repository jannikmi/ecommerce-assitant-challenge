---
name: Basic RAG Product Information
overview: Create a basic RAG setup for product information queries by adding a product information text file and a RAG prompt template, without integrating into the API yet.
todos:
  - id: create-data-directory
    content: Create data directory at ecommerce-assistant-api/src/assistant_api/data/
    status: pending
  - id: create-products-info-file
    content: Create products_info.txt with comprehensive product information matching mock database products
    status: pending
  - id: create-rag-prompt
    content: Create product_rag_agent.txt prompt template with {{product_information}} and {{user_query}} variables
    status: pending
---

# Basic RAG Functionality for Product Information

## Overview

Add basic RAG (Retrieval-Augmented Generation) infrastructure for answering product-related queries. This includes creating individual product information files, implementing fuzzy-matching retrieval logic, and adding an MCP tool for product info access. This is a preparatory step - files will be created but not integrated into the API yet.

## Products in Current System

Based on the mock database, the following products exist:

- Wireless Headphones (PROD-A) - $99.99
- USB-C Charger (PROD-B) - $15.00
- Ergonomic Keyboard (PROD-C) - $75.00
- Gaming Mouse (PROD-D) - $50.00
- Smart Watch (PROD-E) - $199.99
- Laptop Stand (PROD-F) - $30.00

## Implementation Plan

### 1. Create Individual Product Information Files

**Location:** `ecommerce-business-mcp/src/business_mcp/data/products/` (new directory)

**Files to create (one per product, using product IDs as filenames):**

- `PROD-A.txt` (Wireless Headphones)
- `PROD-B.txt` (USB-C Charger)
- `PROD-C.txt` (Ergonomic Keyboard)
- `PROD-D.txt` (Gaming Mouse)
- `PROD-E.txt` (Smart Watch)
- `PROD-F.txt` (Laptop Stand)

**Content for each file:**

- Product name, ID, and price
- Features, specifications, and technical details
- Use cases and compatibility information
- Common questions and answers about the product
- Warranty, shipping, and availability information
- Format as readable, natural language text (not structured data)
- Include realistic e-commerce product details
- Each file should be self-contained and comprehensive

### 2. Implement Product Info Retrieval Logic

**File:** `ecommerce-business-mcp/src/business_mcp/products.py` (new module)

**Functions to implement:**

1. **`find_product_files_by_query(product_query: str, top_k: int = 3) -> list[tuple[str, int]]`**

- Scans all product files in `data/products/` directory
- Extracts product name from each filename (or file content header)
- Uses `thefuzz.fuzz.ratio()` to compute similarity scores (same pattern as `find_order_by_product`)
- Returns top k matching files with their similarity scores: `[(filename, score), ...]`
- Score threshold: 60 (lower threshold than order matching to allow broader product queries)
- Sort by score descending

2. **`get_product_info(product_query: str, top_k: int = 3) -> str`**

- Calls `find_product_files_by_query()` to get top k matches
- Reads content from each matching product file
- Combines content with clear separators/delimiters
- Returns concatenated text with all matching product information
- Returns empty string if no matches found

**Implementation details:**

- Use `pathlib.Path` for file operations
- Use `thefuzz.fuzz.ratio()` (already a dependency in MCP component)
- Match against product names extracted from file content (first line/header), not filenames (since filenames are product IDs)
- Handle file reading errors gracefully
- Log file access for debugging

### 3. Add MCP Tool for Product Info Retrieval

**File:** `shared/schemas/mcp_tools.py`

**Add new schemas:**

- `GetProductInfoInput(BaseModel)` with fields:
- `product_query: str` - The user's product query/question
- `top_k: int = Field(default=3, ge=1, le=10)` - Number of top matching products to return
- `GetProductInfoResponse(BaseModel)` with fields:
- `product_information: str` - Concatenated content from matching product files
- `matched_files: list[str]` - List of filenames that matched
- `match_scores: list[int]` - List of similarity scores (same order as matched_files)

**File:** `ecommerce-business-mcp/src/business_mcp/server.py`

**Add new tool:**

- `@mcp.tool() def get_product_info(input: GetProductInfoInput) -> GetProductInfoResponse`
- Tool description: Retrieves product information using fuzzy matching on product names
- Calls `products.get_product_info()` function
- Returns structured response with product info and metadata

**Import updates:**

- Import `GetProductInfoInput, GetProductInfoResponse` from `shared.schemas.mcp_tools`
- Import `products` module

### 4. Create RAG Prompt Template

**File:** `ecommerce-assistant-api/src/assistant_api/prompts/product_information.txt`

- Create a prompt template following the same pattern as existing prompts in the `prompts/` folder
- Template should:
- Accept variables: `{{product_information}}` (retrieved via MCP tool) and `{{user_query}}`
- Instruct the LLM to answer product-related questions based ONLY on the provided product information
- Emphasize that if information isn't in the provided text, it should say so
- Include guidelines for helpful, conversational responses
- Follow the style and structure of existing prompts (e.g., `order_identification_agent.txt`)
- Handle variable-length product information (since top k may vary)

### 5. File Organization

- **Product data files**: `ecommerce-business-mcp/src/business_mcp/data/products/` (MCP component)
- **Product retrieval logic**: `ecommerce-business-mcp/src/business_mcp/products.py` (MCP component)
- **MCP tool schemas**: `shared/schemas/mcp_tools.py` (shared schemas)
- **MCP tool registration**: `ecommerce-business-mcp/src/business_mcp/server.py` (MCP component)
- **RAG prompt**: `ecommerce-assistant-api/src/assistant_api/prompts/product_information.txt` (API component)

## Design Decisions

- **One file per product**: Easier to manage, update, and extend individual product information
- **Fuzzy matching**: Reuse existing `thefuzz` library and pattern from `find_order_by_product` for consistency
- **Top k retrieval**: Allows retrieving multiple relevant products for comprehensive answers
- **MCP tool**: Follows architecture pattern - all external data access via MCP tools
- **Lower fuzzy threshold (60)**: Product queries may be less precise than order lookups, so allow broader matching
- **Text file format**: Plain text for simplicity and easy editing/maintenance
- **Template-based prompt**: Consistent with existing prompt architecture using `{{variable}}` syntax

## Fuzzy Matching Details

- Use `thefuzz.fuzz.ratio()` (same as order matching)
- Match product query against product names extracted from filenames
- Alternative: Match against first line of each file if product name is in header
- Threshold: 60 (configurable, lower than order matching's 80 for flexibility)
- Return top k sorted by score descending

## Future Integration Notes

When integrating later, the RAG functionality will:

1. Agent receives product query from user
2. Agent calls `get_product_info` MCP tool with query and top_k
3. MCP tool uses fuzzy matching to find relevant product files
4. MCP tool returns concatenated product information
5. Agent uses `PromptTemplate` to load `product_rag_agent.txt`
6. Agent renders prompt with `product_information` (from tool) and `user_query` variables
7. Agent passes rendered prompt to LLM for generating answer

No code changes or API integration in this phase - only file and tool creation.