#!/usr/bin/env python3
"""
Build Script - Converts markdown content to static HTML pages
Usage: python build.py

This script:
1. Scans content/works/ for .md files
2. Parses YAML frontmatter for metadata
3. Converts markdown to HTML
4. Generates content/works.json index
5. Outputs HTML article pages to works/
"""

import os
import json
import re
from datetime import datetime, date as calendar_date
from pathlib import Path
from urllib.request import urlopen, Request
from html import escape
from html.parser import HTMLParser
import subprocess
import xml.etree.ElementTree as ET
from urllib.parse import quote, unquote

import yaml
import pypandoc

# Configuration
CONTENT_DIR = Path("content/works")
OUTPUT_DIR = Path("works")
INDEX_FILE = OUTPUT_DIR / "works.json"
LINK_CACHE_FILE = OUTPUT_DIR / "link_cache.json"
LINK_FETCH_TIMEOUT = 10
LINK_FETCH_MAX_BYTES = 50000
PDF_EXTRACT_TIMEOUT = 10
COMPONENTS_DIR = Path("components")

# Prism.js Theme - Change this to switch syntax highlighting theme
# Options: prism, prism-dark, prism-funky, prism-okaidia, prism-twilight, 
#          prism-coy, prism-solarizedlight, prism-tomorrow, prism-darcula
PRISM_THEME = "prism-darcula"


def load_component(name: str) -> str:
    """Load a component HTML file from the components directory."""
    path = COMPONENTS_DIR / name
    if path.exists():
        return path.read_text(encoding='utf-8')
    return f"<!-- Component {name} not found -->"


def load_socials(modifier: str = '') -> str:
    """Load the shared social icon row.

    modifier: extra class on the container, e.g. ' socials--lg'.
    """
    return load_component('_socials.html').format(modifier=modifier)


def load_header(active_page: str = '') -> str:
    """Load header component with active page highlighted.

    active_page: 'about', 'cv', 'works', or 'bufo'
    """
    header = load_component('_header.html')
    # Set active class for the current page
    header = header.format(
        active_about=' active' if active_page == 'about' else '',
        active_cv=' active' if active_page == 'cv' else '',
        active_works=' active' if active_page == 'works' else '',
        active_bufo=' active' if active_page == 'bufo' else '',
        socials=load_socials()
    )
    return header


def load_footer() -> str:
    """Load footer component."""
    return load_component('_footer.html').format(socials=load_socials())


def load_head() -> str:
    """Load common head component (meta, favicon, theme script, CSS, JS)."""
    return load_component('_head.html')


class OpenGraphParser(HTMLParser):
    """Parse HTML to extract OpenGraph meta tags."""
    
    def __init__(self):
        super().__init__()
        self.og_data = {}
        self.title = ''
        self.in_title = False
    
    def handle_starttag(self, tag, attrs):
        if tag == 'title':
            self.in_title = True
        if tag == 'meta':
            attrs_dict = dict(attrs)
            # OpenGraph tags
            if attrs_dict.get('property', '').startswith('og:'):
                prop = attrs_dict['property'][3:]  # Remove 'og:' prefix
                self.og_data[prop] = attrs_dict.get('content', '')
            # Twitter card fallbacks
            elif attrs_dict.get('name', '').startswith('twitter:'):
                prop = attrs_dict['name'][8:]  # Remove 'twitter:' prefix
                if prop not in self.og_data:
                    self.og_data[prop] = attrs_dict.get('content', '')
    
    def handle_data(self, data):
        if self.in_title:
            self.title += data
    
    def handle_endtag(self, tag):
        if tag == 'title':
            self.in_title = False


def load_link_cache() -> dict:
    """Load cached OpenGraph data from file."""
    if LINK_CACHE_FILE.exists():
        try:
            return json.loads(LINK_CACHE_FILE.read_text(encoding='utf-8'))
        except (json.JSONDecodeError, IOError):
            pass
    return {}


def save_link_cache(cache: dict):
    """Save OpenGraph cache to file."""
    LINK_CACHE_FILE.write_text(json.dumps(cache, indent=2), encoding='utf-8')


def fetch_opengraph(url: str, cache: dict, doi: str | None = None) -> dict | None:
    """Cache usable link titles; retry previous failures on subsequent builds."""
    cached = cache.get(url)
    if isinstance(cached, dict) and isinstance(cached.get('title'), str) and cached['title'].strip():
        return cached
    # Old builds cached None and empty responses permanently. Discard those.
    cache.pop(url, None)

    try:
        print(f"    Fetching OG data: {url}")
        req = Request(url, headers={
            'User-Agent': 'Mozilla/5.0 (compatible; LinkPreview/1.0)',
            'Accept': 'text/html',
        })
        with urlopen(req, timeout=LINK_FETCH_TIMEOUT) as response:
            if response.status != 200:
                raise ValueError(f"HTTP {response.status}: no usable page returned")
            charset = response.headers.get_content_charset() or 'utf-8'
            page_html = response.read(LINK_FETCH_MAX_BYTES).decode(charset, errors='replace')
        parser = OpenGraphParser()
        parser.feed(page_html)
        data = {
            'title': (parser.og_data.get('title') or parser.title or '').strip(),
            'description': parser.og_data.get('description', '').strip(),
            'image': parser.og_data.get('image', '').strip(),
        }
        if not data['title']:
            raise ValueError("No page title in the response")
        cache[url] = data
        return data
    except Exception as error:
        print(f"    Failed to fetch OG data: {error}")

    # DOI metadata remains available when a publisher serves a verification page.
    if doi:
        try:
            metadata_url = f"https://api.crossref.org/works/{quote(doi, safe='')}"
            request = Request(metadata_url, headers={
                'User-Agent': 'WebsiteLinkPreview/1.0',
                'Accept': 'application/json',
            })
            with urlopen(request, timeout=LINK_FETCH_TIMEOUT) as response:
                metadata = json.load(response)['message']
            titles = metadata.get('title') or []
            title = titles[0].strip() if titles else ''
            if not title:
                raise ValueError("No title in DOI metadata")
            data = {'title': title, 'description': '', 'image': '', 'source': metadata_url}
            cache[url] = data
            print(f"    Using DOI metadata: {doi}")
            return data
        except Exception as error:
            print(f"    Failed to fetch DOI metadata: {error}")
    # Failures stay uncached, so the next build can try again.
    return None


def extract_pdf_title(path: Path) -> str:
    """Prefer verified PDF metadata, then the largest first-page heading block."""
    if not path.is_file():
        return ''
    metadata_title = ''
    try:
        info = subprocess.check_output(
            ['pdfinfo', str(path)], stderr=subprocess.DEVNULL,
            text=True, encoding='utf-8', errors='replace', timeout=PDF_EXTRACT_TIMEOUT,
        )
        title_match = re.search(r'^Title:[ \t]*(.*)$', info, re.MULTILINE)
        metadata_title = title_match.group(1).strip() if title_match else ''
    except (OSError, subprocess.SubprocessError):
        pass

    try:
        page_xml = subprocess.check_output(
            ['pdftotext', '-f', '1', '-l', '1', '-bbox-layout', str(path), '-'],
            stderr=subprocess.DEVNULL, text=True, encoding='utf-8', errors='replace',
            timeout=PDF_EXTRACT_TIMEOUT,
        )
        root = ET.fromstring(page_xml)
        namespace = {'pdf': 'http://www.w3.org/1999/xhtml'}
        page = root.find('.//pdf:page', namespace)
        if page is None:
            return ''
        words = page.findall('.//pdf:word', namespace)
        page_text = ' '.join(word.text or '' for word in words)
        normalize = lambda value: re.sub(r'\W+', '', value.casefold())
        # Templates often leave an unrelated Title field. Trust it only when visible.
        if len(metadata_title.split()) >= 3 and normalize(metadata_title) in normalize(page_text):
            return metadata_title

        # The heading usually uses the largest type near the top of the page.
        heading_blocks = []
        for block in page.findall('.//pdf:block', namespace):
            lines = []
            for line in block.findall('pdf:line', namespace):
                line_words = line.findall('pdf:word', namespace)
                if not line_words or float(line.attrib['yMin']) > float(page.attrib['height']) / 3:
                    continue
                size = max(float(word.attrib['yMax']) - float(word.attrib['yMin']) for word in line_words)
                text = ' '.join(word.text or '' for word in line_words).strip()
                lines.append((size, text))
            if lines:
                heading_blocks.append(lines)
        if not heading_blocks:
            return ''
        block = max(heading_blocks, key=lambda lines: max(size for size, _ in lines))
        largest_size = max(size for size, _ in block)
        title = ' '.join(text for size, text in block if size >= largest_size * 0.95)
        return title if len(title.split()) >= 3 else ''
    except (OSError, subprocess.SubprocessError, ET.ParseError, ValueError, KeyError):
        # Avoid displaying unverified template metadata when extraction fails.
        return ''


# Article HTML template
ARTICLE_TEMPLATE = """<!DOCTYPE html>
<html lang="en" data-theme="dark">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <meta name="description" content="{subtitle}">
  <title>{title} - Florian Hunecke</title>
  <link rel="apple-touch-icon" type="image/png" sizes="96x96" href="/assets/favicon.png">
  <link rel="icon" type="image/svg+xml" sizes="any" href="/assets/favicon.svg">
  <script>
    (function() {{
      var stored = localStorage.getItem('theme');
      var prefersDark = window.matchMedia('(prefers-color-scheme: dark)').matches;
      document.documentElement.setAttribute('data-theme', stored || (prefersDark ? 'dark' : 'light'));
    }})();
  </script>
  <!-- Prism.js for syntax highlighting -->
  <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/prism-themes/1.9.0/{prism_theme}.min.css">
  <link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/prismjs@1.29.0/plugins/line-numbers/prism-line-numbers.min.css">
  <link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/prismjs@1.29.0/plugins/toolbar/prism-toolbar.min.css">
  <link rel="stylesheet" href="/css/style.css">
  <script src="/js/theme.js" defer></script>
  <script src="/js/toc.js" defer></script>
  <!-- MathJax for LaTeX math rendering -->
  <script>
    MathJax = {{
      tex: {{
        inlineMath: [['$', '$'], ['\\\\(', '\\\\)']],
        displayMath: [['$$', '$$'], ['\\\\[', '\\\\]']]
      }},
      svg: {{
        fontCache: 'global'
      }}
    }};
  </script>
  <script id="MathJax-script" async src="https://cdn.jsdelivr.net/npm/mathjax@3/es5/tex-svg.js"></script>
  <!-- Prism.js scripts -->
  <script src="https://cdn.jsdelivr.net/npm/prismjs@1.29.0/prism.min.js" defer></script>
  <script src="https://cdn.jsdelivr.net/npm/prismjs@1.29.0/plugins/autoloader/prism-autoloader.min.js" defer></script>
  <script src="https://cdn.jsdelivr.net/npm/prismjs@1.29.0/plugins/line-numbers/prism-line-numbers.min.js" defer></script>
  <script src="https://cdn.jsdelivr.net/npm/prismjs@1.29.0/plugins/toolbar/prism-toolbar.min.js" defer></script>
  <script src="https://cdn.jsdelivr.net/npm/prismjs@1.29.0/plugins/copy-to-clipboard/prism-copy-to-clipboard.min.js" defer></script>
  <script src="/js/code.js" defer></script>
  <script src="/js/image-preview.js" defer></script>
</head>
<body>
  {header}

  <!-- Main Content -->
  <main class="main">
    <div class="container">
      <article class="article">
        <div class="article__main">
          <header class="article__header">
            <div class="article__banner">
              <img class="article__banner-img" src="{thumbnail}" alt="{title}">
              <div class="article__banner-overlay">
                <h1 class="article__title">{title}</h1>
                <div class="article__meta">
                  <span class="article__type">{type}</span>
                  <span>{date}</span>
                  <span>{reading_time} min read</span>
                </div>
                <div class="article__tags">
                  {tags_html}
                </div>
              </div>
            </div>
            {external_links_html}
          </header>
          <div class="article__content" lang="{article_language}">
            {content}
          </div>
        </div>
        <aside class="article__toc">
          <p class="article__toc-title">On this page</p>
          <ul class="article__toc-list">
            <!-- TOC is generated by JS -->
          </ul>
        </aside>
      </article>
    </div>
  </main>

  {footer}
</body>
</html>
"""


def parse_frontmatter(content: str) -> tuple[dict, str]:
    """Parse YAML frontmatter from markdown content."""
    if not content.startswith("---"):
        return {}, content
    
    parts = content.split("---", 2)
    if len(parts) < 3:
        return {}, content
    
    try:
        frontmatter = yaml.safe_load(parts[1])
        body = parts[2].strip()
        return frontmatter or {}, body
    except yaml.YAMLError:
        return {}, content


def calculate_reading_time(content: str) -> int:
    """Calculate estimated reading time in minutes."""
    words = len(content.split())
    return max(1, round(words / 200))


def slugify(text: str) -> str:
    """Convert text to URL-safe slug."""
    text = text.lower()
    text = re.sub(r'[^a-z0-9]+', '-', text)
    return text.strip('-')


def format_date(date_obj) -> str:
    """Match the gallery's short month and unpadded day format."""
    if isinstance(date_obj, str):
        try:
            date_obj = datetime.fromisoformat(date_obj)
        except ValueError:
            return date_obj
    if isinstance(date_obj, (datetime, calendar_date)):
        return f"{date_obj:%b} {date_obj.day}, {date_obj.year}"
    return str(date_obj)


def process_markdown(md_content: str) -> str:
    """Convert markdown to HTML using Pandoc with full extension support.
    
    Enables:
    - GFM (GitHub Flavored Markdown)
    - Fenced divs (::: name :::)
    - Footnotes
    - Math ($$, $)
    - Smart quotes
    
    Post-processes HTML to make code blocks compatible with Prism.js.
    """
    try:
        # Use markdown format with all extensions for maximum compatibility
        html = pypandoc.convert_text(
            md_content,
            'html',
            format='markdown+gfm_auto_identifiers+fenced_divs+footnotes+tex_math_dollars+smart+fenced_code_blocks+fenced_code_attributes',
            extra_args=['--no-highlight', '--mathjax']
        )
        
        # Post-process: Convert Pandoc's code block format to Prism-compatible format
        # Pandoc outputs: <div class="sourceCode"><pre class="python"><code class="sourceCode python">
        # or: <pre class="python">code</pre>
        # Prism expects: <pre><code class="language-python">code</code></pre>
        
        # Pattern 1: Full sourceCode div wrapper (Pandoc default)
        html = re.sub(
            r'<div class="sourceCode[^"]*"[^>]*>\s*<pre[^>]*>\s*<code class="sourceCode\s+(\w+)"[^>]*>(.*?)</code>\s*</pre>\s*</div>',
            r'<pre><code class="language-\1">\2</code></pre>',
            html,
            flags=re.DOTALL
        )
        
        # Pattern 2: Pre with a plain code child (--no-highlight mode)
        html = re.sub(
            r'<pre class="(\w+)"><code>(.*?)</code></pre>',
            r'<pre><code class="language-\1">\2</code></pre>',
            html,
            flags=re.DOTALL
        )

        # Pattern 2 fallback: Simple pre with class and no code child
        html = re.sub(
            r'<pre class="(\w+)">(.*?)</pre>',
            r'<pre><code class="language-\1">\2</code></pre>',
            html,
            flags=re.DOTALL
        )
        
        # Pattern 3: Pre with code but wrong class format
        html = re.sub(
            r'<pre><code class="sourceCode (\w+)"',
            r'<pre><code class="language-\1"',
            html
        )
        
        # Reserve the final code-block geometry before Prism adds its tokens.
        html = re.sub(
            r'<pre><code class="(language-[^"\s]+)">',
            r'<pre class="line-numbers \1"><code class="\1">',
            html
        )
        return html
    except Exception as e:
        print(f"Pandoc error: {e}")
        return f"<p>Error processing markdown: {e}</p>"


def build_works():
    """Main build function."""
    print("🔨 Building works...")
    
    # Create output directory
    OUTPUT_DIR.mkdir(exist_ok=True)
    
    # Load link cache for OpenGraph data
    link_cache = load_link_cache()
    
    # Collect all markdown files
    works = []
    
    import shutil
    
    def is_local_asset_link(link: str, asset_dir: Path) -> bool:
        """Check if link refers to a local file in the asset directory."""
        if not asset_dir:
            return False
        # Strip leading ./ if present
        clean = link.lstrip('./')
        # Check if it's a file in the asset directory (not a URL)
        if '://' in link or link.startswith('/'):
            # Could be absolute path to content dir
            if link.startswith(str(asset_dir)) or link.startswith('/' + str(asset_dir)):
                return True
            return False
        # Bare filename or relative path - check if file exists
        return (asset_dir / clean).exists()
    
    for type_dir in ["blog", "project", "publication"]:
        type_path = CONTENT_DIR / type_dir
        if not type_path.exists():
            continue
            
        print(f"📂 {type_dir}")
        
        # Collect and sort entries for tree formatting
        entries = []
        for entry in type_path.iterdir():
            if entry.name.startswith('.'): continue
            if entry.is_file() and entry.suffix == '.md':
                entries.append(entry)
            elif entry.is_dir():
                entries.append(entry)
        entries.sort(key=lambda x: x.name)
        
        for i, entry in enumerate(entries):
            is_last_entry = (i == len(entries) - 1)
            # Use appropriate tree characters
            tree_char = "└──" if is_last_entry else "├──"
            
            # Determine if single-file or bundled article
            md_file = None
            asset_dir = None
            
            if entry.is_file() and entry.suffix == '.md':
                md_file = entry
                slug = slugify(md_file.stem)
            elif entry.is_dir():
                slug = slugify(entry.name)
                # Find index markdown: {folder}.md > index.md > first .md
                md_file = entry / f"{entry.name}.md"
                if not md_file.exists():
                    md_file = entry / "index.md"
                if not md_file.exists():
                    md_files = list(entry.glob("*.md"))
                    md_file = md_files[0] if md_files else None
                if not md_file:
                    continue  # Skip invalid directories
                asset_dir = entry
            
            if not md_file:
                 continue
            
            # Read and parse
            content = md_file.read_text(encoding="utf-8")
            frontmatter, body = parse_frontmatter(content)
            
            # Extract metadata
            title = frontmatter.get("title", md_file.stem.replace("-", " ").title())
            subtitle = frontmatter.get("subtitle", "")
            date = frontmatter.get("date", datetime.now().isoformat()[:10])
            tags = frontmatter.get("tags", [])
            thumbnail = frontmatter.get("thumbnail", "/assets/thumbnails/placeholder.png")
            work_type = type_dir
            
            # URL for this article (slug already set above)
            url = f"/works/{slug}.html"
            
            # Calculate reading time
            reading_time = calculate_reading_time(body)
            
            # Convert markdown to HTML
            html_content = process_markdown(body)
            
            # Generate tags HTML (clickable links to works page with tag filter)
            from urllib.parse import quote
            tags_html = "".join([
                f'<a href="/works.html?tags={quote(tag)}" class="article__tag">{tag}</a>'
                for tag in tags
            ])
            
            # Generate external links HTML with OpenGraph preview cards
            external_links = frontmatter.get("links", {})
            
            # Resolve local asset links for bundled articles
            if asset_dir and external_links:
                for name, link_url in list(external_links.items()):
                    if is_local_asset_link(link_url, asset_dir):
                        clean = link_url.lstrip('./')
                        # Extract just the filename if it's a full path
                        if '/' in clean:
                            clean = Path(clean).name
                        external_links[name] = f"/works/{slug}/{clean}"
            
            external_links_html = ""
            if external_links:
                from urllib.parse import urlparse
                import html
                links_items = []
                
                # Arrow SVG icon for external links
                arrow_svg = '<svg class="link-preview__arrow" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M7 17L17 7M17 7H7M17 7V17"/></svg>'
                
                # Fallback link icon SVG
                fallback_icon_svg = '<svg class="link-preview__icon" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71"/><path d="M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71"/></svg>'
                
                for name, link_url in external_links.items():
                    parsed = urlparse(link_url)
                    domain = parsed.netloc.lower()
                    scheme = parsed.scheme or 'https'
                    
                    # Check if it's a valid external URL
                    is_external = bool(domain) and scheme in ('http', 'https')
                    
                    # Try to fetch OpenGraph data only for external URLs
                    doi = frontmatter.get('doi') if str(name).lower() == 'paper' else None
                    og_data = fetch_opengraph(link_url, link_cache, doi=doi) if is_external else None
                    if not is_external and parsed.path.lower().endswith('.pdf'):
                        pdf_path = asset_dir / Path(unquote(parsed.path)).name if asset_dir else Path(unquote(parsed.path).lstrip('/'))
                        og_data = {'title': extract_pdf_title(pdf_path)}
                    
                    # Create favicon HTML with multi-level fallback chain:
                    # Google (64px) -> DuckDuckGo -> Link SVG icon
                    if is_external:
                        # DuckDuckGo favicon service (good transparent icons)
                        ddg_favicon_url = f"https://icons.duckduckgo.com/ip3/{domain}.ico"
                        # Google's favicon service with higher resolution (64px)
                        google_favicon_url = f"https://www.google.com/s2/favicons?domain={domain}&sz=64"
                        # Escape the SVG for use in JavaScript - replace quotes
                        svg_escaped = fallback_icon_svg.replace('"', '&quot;').replace("'", "\\'")
                        # Build onerror with proper escaping: first try DDG, then use SVG
                        onerror_handler = f"this.onerror=function(){{this.outerHTML='{svg_escaped}'}};this.src='{ddg_favicon_url}';"
                        favicon_html = f'<img class="link-preview__icon" src="{google_favicon_url}" alt="" onerror="{html.escape(onerror_handler, quote=True)}">'
                    else:
                        favicon_html = fallback_icon_svg
                    
                    label = html.escape(str(name))
                    safe_url = html.escape(link_url, quote=True)
                    og_title = str((og_data or {}).get('title', '')).strip()
                    og_desc = str((og_data or {}).get('description', '')).strip()
                    detail = og_title if og_title.lower() != str(name).lower() else ''
                    detail_html = f'<span class="link-preview__desc">{html.escape(detail)}</span>' if detail else ''
                    destination = domain if is_external else f"{Path(parsed.path).suffix.lstrip('.').upper() or 'FILE'} · {Path(parsed.path).name}"
                    preview_title = html.escape(" · ".join(filter(None, [og_title, og_desc])), quote=True)
                    destination_html = f'<span class="link-preview__domain">{html.escape(destination)}</span>'
                    card_class = 'link-preview' if detail else 'link-preview link-preview--short'
                    card = f'''<a class="{card_class}" href="{safe_url}" title="{preview_title}" target="_blank" rel="noopener">
                        <div class="link-preview__icon-slot">{favicon_html}</div>
                        <div class="link-preview__content">
                            <span class="link-preview__title">{label}</span>
                            {detail_html}
                            {destination_html}
                        </div>
                        {arrow_svg}
                    </a>'''

                    links_items.append(card)
                
                external_links_html = f'<div class="article__link-previews">{"".join(links_items)}</div>'
            
            # Generate article HTML
            article_html = ARTICLE_TEMPLATE.format(
                header=load_header('works'),
                footer=load_footer(),
                title=title,
                subtitle=subtitle,
                thumbnail=thumbnail,
                type=work_type,
                date=format_date(date),
                reading_time=reading_time,
                tags_html=tags_html,
                external_links_html=external_links_html,
                content=html_content,
                article_language=frontmatter.get("lang", "en"),
                prism_theme=PRISM_THEME,
            )
            
            # Write article HTML file
            output_path = OUTPUT_DIR / f"{slug}.html"
            try:
                output_path.write_text(article_html, encoding="utf-8")
                # Print success for the article
                print(f"{tree_char} {md_file.name} -> {output_path.name} ✓")
            except Exception:
                print(f"{tree_char} {md_file.name} -> {output_path.name} ✗")
                continue
            
            # Copy bundled assets to output directory
            if asset_dir:
                output_asset_dir = OUTPUT_DIR / slug
                output_asset_dir.mkdir(exist_ok=True)
                
                # Collect assets to copy
                assets = []
                for asset in asset_dir.iterdir():
                    if asset.suffix != '.md' and not asset.name.startswith('.'):
                        assets.append(asset)
                assets.sort(key=lambda x: x.name)
                
                folder_indent = "    " if is_last_entry else "│   "
                
                for j, asset in enumerate(assets):
                    is_last_asset = (j == len(assets) - 1)
                    asset_char = "└──" if is_last_asset else "├──"
                    try:
                        shutil.copy2(asset, output_asset_dir / asset.name)
                        print(f"{folder_indent}{asset_char} {asset.name} ✓")
                    except Exception:
                        print(f"{folder_indent}{asset_char} {asset.name} ✗")
            
            # Add to index
            works.append({
                "title": title,
                "subtitle": subtitle,
                "date": str(date),
                "type": work_type,
                "tags": tags,
                "thumbnail": thumbnail,
                "url": url,
                "readingTime": reading_time,
            })
    
    # Sort by date descending
    works.sort(key=lambda x: x["date"], reverse=True)
    
    # Write index JSON
    CONTENT_DIR.mkdir(parents=True, exist_ok=True)
    INDEX_FILE.write_text(json.dumps(works, indent=2), encoding="utf-8")
    print(f"📋 Generated index: {INDEX_FILE} ({len(works)} works)")
    
    # Save link cache
    save_link_cache(link_cache)
    
    print("✅ Works build complete!")


# CV HTML Template
CV_TEMPLATE = """<!DOCTYPE html>
<html lang="en" data-theme="dark">

<head>
    {head}
    <meta name="description"
        content="Curriculum Vitae of Florian Hunecke - Education, Work Experience, and Achievements.">
    <title>CV - Florian Hunecke</title>
</head>

<body>
    {header}

    <!-- Main Content -->
    <main class="main">
        <div class="container">
            <section class="cv">
                <div class="cv__header">
                    <p class="page-title">Curriculum Vitae</p>
                </div>

{sections_html}
            </section>
        </div>
    </main>

    {footer}
</body>

</html>
"""


def cv_logo(entry):
    filename = entry.get("logo")
    if not filename:
        return ""
    label = escape(entry.get("logo_label", ""), quote=True)
    tooltip = f' title="{label}"' if label else ""
    dark = entry.get("logo_dark")
    light_class = ' class="cv__logo-light"' if dark else ""
    images = f'<img{light_class} src="/assets/cv-logos/{escape(filename)}" alt="{label}"{tooltip}>'
    if dark:
        images += f'<img class="cv__logo-dark" src="/assets/cv-logos/{escape(dark)}" alt="{label}"{tooltip}>'
    return f'<span class="cv__logo cv__logo--{escape(Path(filename).stem)}">{images}</span>'


def build_cv():
    """Generate cv.html from content/cv.yaml."""
    print("🔨 Building CV...")
    
    cv_yaml_path = Path("content/cv.yaml")
    if not cv_yaml_path.exists():
        print("  ⚠️ content/cv.yaml not found, skipping CV generation")
        return
    
    cv_data = yaml.safe_load(cv_yaml_path.read_text(encoding="utf-8"))
    
    sections_html = ""
    for section in cv_data.get("sections", []):
        section_title = section.get("title", "")
        entries_html = ""
        
        for entry in section.get("entries", []):
            entry_title = entry.get("title", "")
            subentries = entry.get("subentries", [])
            
            rows_html = ""
            
            # Title row: (location or date) | title
            entry_meta = ""
            if entry.get("location"):
                entry_meta = f'<p class="cv__location">{entry["location"]}</p>'
            elif entry.get("date"):
                entry_meta = f'<p class="cv__date">{entry["date"]}</p>'
            
            heading_date = ""
            heading_subtitle = ""
            for index, sub in enumerate(subentries):
                sub_meta = ""
                if sub.get("date"):
                    sub_meta = f'<p class="cv__date">{sub["date"]}</p>'
                elif sub.get("location"):
                    sub_meta = f'<p class="cv__location">{sub["location"]}</p>'
                
                sub_content = ""
                if sub.get("subtitle"):
                    sub_content += f'<p class="cv__subtitle">{sub["subtitle"]}</p>'
                if index == 0:
                    heading_date = sub_meta if (sub.get("date") or sub.get("location") or "").strip() else ""
                    heading_subtitle = sub_content
                    sub_meta = ""
                    sub_content = ""
                if sub.get("description"):
                    sub_content += f'<p class="cv__description">{sub["description"]}</p>'
                if sub.get("items"):
                    items_html = ""
                    for item in sub["items"]:
                        if isinstance(item, dict):
                            items_html += f'<li><a href="{item["link"]}">{item["text"]}</a></li>'
                        else:
                            # Convert markdown links [text](url) to HTML
                            import re
                            item_html = re.sub(r'\[([^\]]+)\]\(([^)]+)\)', r'<a href="\2">\1</a>', item)
                            items_html += f'<li>{item_html}</li>'
                    sub_content += f'<ul class="cv__list">{items_html}</ul>'
                
                if not sub_content and not sub_meta:
                    continue
                rows_html += f'''
                        <div class="cv__entry-row">
                            {sub_meta}<div class="cv__content">{sub_content}</div>
                        </div>'''
            
            entries_html += f'''
                    <article class="cv__entry">
                        <div class="cv__entry-heading">
                            <div class="cv__entry-meta">{entry_meta}{heading_date}</div>
                            {cv_logo(entry)}
                            <h3 class="cv__title">{entry_title}</h3>
                            {heading_subtitle}
                        </div>{rows_html}
                    </article>'''
        
        sections_html += f"""
                <!-- {section_title} -->
                <section class="cv__section">
                    <h2 class="cv__section-title">{section_title}</h2>
{entries_html}                </section>
"""
    
    # Generate final HTML
    cv_html = CV_TEMPLATE.format(
        head=load_head(),
        header=load_header('cv'),
        footer=load_footer(),
        sections_html=sections_html
    )
    
    # Write to cv.html
    output_path = Path("cv.html")
    output_path.write_text(cv_html, encoding="utf-8")
    print(f"└── cv.yaml -> cv.html ✓")
    print("✅ CV build complete!")


# Static pages configuration: (source_file, output_file, active_page)
STATIC_PAGES = [
    ("src/index.html", "index.html", "about"),
    ("src/works.html", "works.html", "works"),
    ("src/bufo.html", "bufo/index.html", "bufo"),
    ("src/404.html", "404.html", ""),
]


def build_static_pages():
    """Build static HTML pages from src/ templates with component injection."""
    print("🔨 Building static pages...")
    
    src_dir = Path("src")
    if not src_dir.exists():
        print("  ⚠️ src/ directory not found, skipping static pages")
        return
    
    for src_file, output_file, active_page in STATIC_PAGES:
        src_path = Path(src_file)
        if not src_path.exists():
            print(f"  ⚠️ {src_file} not found, skipping")
            continue
        
        # Read template
        template = src_path.read_text(encoding="utf-8")
        
        # Inject components
        html = template.format(
            head=load_head(),
            header=load_header(active_page),
            footer=load_footer(),
            socials_lg=load_socials(' socials--lg')
        )
        
        # Write output (nested outputs give us clean /bufo/ style URLs)
        output_path = Path(output_file)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(html, encoding="utf-8")
        is_last = (src_file == STATIC_PAGES[-1][0])
        char = "└──" if is_last else "├──"
        print(f"{char} {src_path.name} -> {output_path.name} ✓")
    
    print("✅ Static pages build complete!")


if __name__ == "__main__":
    build_works()
    build_cv()
    build_static_pages()
    print("\n🎉 All builds complete!")
