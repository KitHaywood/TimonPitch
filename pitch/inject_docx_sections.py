#!/usr/bin/env python3
"""
Inject sections from the extracted docx markdown into PITCH.md placeholders.

Docx structure (use these headings in Word):
    # EXECUTIVE_SUMMARY
    Your executive summary text here...
    
    # INVESTMENT_THESIS  
    Your investment thesis text here...
    
    # DISCLAIMER
    Legal disclaimer text...

PITCH.md placeholders:
    {{EXECUTIVE_SUMMARY}}
    {{INVESTMENT_THESIS}}
    {{DISCLAIMER}}

The script parses the docx markdown by heading, then replaces placeholders.
"""

import re
import sys
from pathlib import Path
from datetime import datetime

def unescape_markdown(text: str) -> str:
    """
    Remove pandoc's backslash escapes from markdown.
    e.g. \# -> #, \* -> *, \_ -> _
    """
    # Remove backslash escapes for common markdown chars
    text = re.sub(r'\\([#*_\[\](){}>`~|\\-])', r'\1', text)
    return text


def parse_sections(md_content: str) -> dict[str, str]:
    """
    Parse markdown content into sections based on h1 headings.
    
    Returns dict mapping section name (uppercase) to content.
    Handles pandoc's escaped markdown (e.g. \# SECTION\_NAME).
    """
    sections = {}
    
    # First unescape the content
    md_content = unescape_markdown(md_content)
    
    # Split by h1 headings (# SECTION_NAME)
    pattern = r'^#\s+([A-Z][A-Z0-9_]*)\s*$'
    
    lines = md_content.split('\n')
    current_section = None
    current_content = []
    
    for line in lines:
        match = re.match(pattern, line.strip())
        if match:
            # Save previous section
            if current_section:
                sections[current_section] = '\n'.join(current_content).strip()
            # Start new section
            current_section = match.group(1)
            current_content = []
        elif current_section:
            current_content.append(line)
    
    # Save last section
    if current_section:
        sections[current_section] = '\n'.join(current_content).strip()
    
    return sections


def inject_sections(template: str, sections: dict[str, str]) -> str:
    """
    Replace {{SECTION_NAME}} placeholders with section content.
    
    Also replaces {{DATE}} with current date.
    """
    result = template
    
    # Inject each section
    for name, content in sections.items():
        placeholder = '{{' + name + '}}'
        if placeholder in result:
            result = result.replace(placeholder, content)
            print(f"  ✓ Injected {name} ({len(content)} chars)")
        else:
            print(f"  ⚠ Section {name} has no placeholder in template")
    
    # Find remaining placeholders (unfilled)
    remaining = re.findall(r'\{\{([A-Z][A-Z0-9_]*)\}\}', result)
    for name in remaining:
        if name != 'DATE':
            print(f"  ○ Placeholder {{{{{name}}}}} unfilled (no section in docx)")
    
    # Replace {{DATE}}
    result = result.replace('{{DATE}}', datetime.now().strftime('%d %B %Y'))
    
    return result


def main():
    if len(sys.argv) < 4:
        print("Usage: inject_docx_sections.py <template.md> <sections.md> <output.md>")
        print("")
        print("  template.md  - PITCH.md with {{PLACEHOLDER}} markers")
        print("  sections.md  - Extracted docx content with # SECTION_NAME headings")
        print("  output.md    - Output file with sections injected")
        sys.exit(1)
    
    template_path = Path(sys.argv[1])
    sections_path = Path(sys.argv[2])
    output_path = Path(sys.argv[3])
    
    # Read inputs
    template = template_path.read_text()
    
    if sections_path.exists() and sections_path.stat().st_size > 0:
        sections_md = sections_path.read_text()
        sections = parse_sections(sections_md)
        print(f"▸ Parsed {len(sections)} sections from docx: {list(sections.keys())}")
    else:
        sections = {}
        print("▸ No docx sections available (file empty or missing)")
    
    # Inject
    result = inject_sections(template, sections)
    
    # Write output
    output_path.write_text(result)
    print(f"▸ Written to {output_path}")


if __name__ == '__main__':
    main()
