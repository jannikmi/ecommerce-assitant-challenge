#!/usr/bin/env python3
"""
Simple script to render Mermaid diagram using mermaid.ink API.

This is the simplest method - no local dependencies required except httpx.

Usage:
    pip install httpx
    python scripts/render_diagram_simple.py
"""

import re
import base64
import sys
from pathlib import Path

try:
    import httpx
except ImportError:
    print("Error: httpx is required. Install it with: pip install httpx", file=sys.stderr)
    sys.exit(1)


def extract_mermaid_code(markdown_path: Path) -> str:
    """Extract Mermaid code block from markdown file."""
    content = markdown_path.read_text()
    pattern = r'```mermaid\n(.*?)```'
    match = re.search(pattern, content, re.DOTALL)
    
    if not match:
        raise ValueError(f"Could not find Mermaid diagram in {markdown_path}")
    
    return match.group(1).strip()


def render_diagram(mermaid_code: str, output_path: Path, format: str = "svg"):
    """Render Mermaid diagram using mermaid.ink API."""
    # Encode to base64
    encoded = base64.urlsafe_b64encode(mermaid_code.encode()).decode()
    
    # Build URL
    if format == "svg":
        url = f"https://mermaid.ink/svg/{encoded}"
    else:
        url = f"https://mermaid.ink/img/{encoded}"
    
    print(f"Fetching rendered diagram from mermaid.ink...")
    response = httpx.get(url, timeout=30)
    response.raise_for_status()
    
    # Save to file
    if format == "svg":
        output_path.write_text(response.text)
        print(f"✓ Saved SVG to: {output_path}")
    else:
        output_path.write_bytes(response.content)
        print(f"✓ Saved PNG to: {output_path}")


def main():
    script_dir = Path(__file__).parent
    project_root = script_dir.parent
    arch_file = project_root / "ARCHITECTURE.md"
    
    if not arch_file.exists():
        print(f"Error: {arch_file} not found", file=sys.stderr)
        sys.exit(1)
    
    # Extract Mermaid code
    mermaid_code = extract_mermaid_code(arch_file)
    print(f"Extracted {len(mermaid_code)} characters of Mermaid code")
    
    # Render to SVG
    output_svg = project_root / "ARCHITECTURE.svg"
    render_diagram(mermaid_code, output_svg, "svg")
    
    # Optionally render to PNG
    try:
        output_png = project_root / "ARCHITECTURE.png"
        render_diagram(mermaid_code, output_png, "png")
    except Exception as e:
        print(f"Warning: Could not generate PNG: {e}", file=sys.stderr)
        print("SVG file was generated successfully.")


if __name__ == "__main__":
    main()

