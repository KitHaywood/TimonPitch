#!/usr/bin/env bash
# Shared build functions for PDF generation
# Used by build_explainer.sh and build_pitch.sh

set -euo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$DIR/.." && pwd)"
CSS="$DIR/pdf_style.css"

# Inline CSS into HTML (replaces external link with embedded style)
inline_css() {
  local html_path="$1"
  local css_path="${2:-$CSS}"
  python3 - "$html_path" "$css_path" <<'PYEOF'
import sys, re
html_path, css_path = sys.argv[1], sys.argv[2]

with open(css_path) as f:
    css = f.read()
with open(html_path) as f:
    html = f.read()

# Replace the pandoc <link rel="stylesheet"...> with inline <style>
html = re.sub(
    r'<link\s+rel="stylesheet"\s+href="[^"]*\.css"[^>]*/?>',
    f'<style>\n{css}\n</style>',
    html,
)

with open(html_path, 'w') as f:
    f.write(html)
PYEOF
}

# Convert HTML to PDF via WeasyPrint
html_to_pdf() {
  local html_path="$1"
  local pdf_path="$2"
  python3 - <<PYEOF
import weasyprint
html_path = r"""$html_path"""
pdf_path  = r"""$pdf_path"""
weasyprint.HTML(filename=html_path).write_pdf(pdf_path)
print("✔ PDF written to", pdf_path)
PYEOF
}

# Main build function: MD → HTML → PDF
# Args: $1=md_path, $2=pdf_path, $3=extra_pandoc_args (optional)
build_pdf() {
  local md_path="$1"
  local pdf_path="$2"
  local extra_pandoc_args="${3:-}"
  local title="${4:-Document}"

  local html_path
  html_path="$(mktemp "$DIR/.pandoc_out_XXXXXX.html")"

  echo "▸ Converting Markdown → HTML … ($pdf_path)"
  # shellcheck disable=SC2086
  pandoc "$md_path" \
      -o "$html_path" \
      --standalone \
      --toc \
      --toc-depth=3 \
      --webtex="https://latex.codecogs.com/svg.image?" \
      --css="$CSS" \
      --metadata title="$title" \
      --highlight-style=kate \
      --resource-path="$DIR:$PROJECT_ROOT:$PROJECT_ROOT/research/results/charts" \
      $extra_pandoc_args

  echo "▸ Inlining CSS …"
  inline_css "$html_path"

  echo "▸ Converting HTML → PDF …"
  html_to_pdf "$html_path" "$pdf_path"

  echo "▸ Cleaning up intermediate HTML …"
  rm -f "$html_path"
}
