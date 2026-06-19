---
name: web-research
description: Web research in network-constrained environments — workarounds when search engines are blocked, working API endpoints, and fallback synthesis techniques.
tags: [research, web, search, wikipedia, github]
triggers:
  - "search the web for..."
  - "research X topic online"
  - "find information about..."
  - "look up..."
  - Chinese-language research queries (news, speeches, corporate events, WeChat articles)
  - Any request that would normally use web_search
---

# Web Research

General-purpose web research in network-constrained environments.

## Search Engines (MCP — preferred)

The `hermes-search` MCP server provides native tools. Server: `hermes-search-mcp.py` (zero-dependency Python, JSON-RPC over stdio).

| Tool | Engine | Best For |
|------|--------|----------|
| `mcp_hermes_search_sogou_web_search` | 搜狗网页 | Chinese news, primary sources |
| `mcp_hermes_search_sogou_wechat_search` | 搜狗微信 | WeChat public account articles |
| `mcp_hermes_search_startpage_search` | Startpage | English (Google results), no VPN |
| `mcp_hermes_search_duckduckgo_search` | DuckDuckGo | English, best-effort via proxy |
| `mcp_hermes_search_bing_search` | Bing | English backup (`setlang=en&cc=us`) |
| `mcp_hermes_search_fetch_content` | — | Fetch full text from any URL |

**Always prefer MCP tools over inline Python.** Inline templates in Steps 6-8 are kept as fallback for diagnostics.

Adding this server to `config.yaml` requires `hermes gateway restart` — not just `/reload-mcp`.

## Search Strategy

### Chinese-language research
搜狗网页 → 搜狗微信

### English-language research
Startpage (primary, always works) → DDG (best-effort via proxy) → Bing (backup)

### Always
Cross-validate claims across ≥2 independent sources. Prefer primary sources (official announcements, news agencies) over secondary (summary articles).

If the user provides a specific URL, go directly to `fetch_content` before searching.

## Web Extraction Techniques

### Step 1: Sitemap Discovery

Many sites serve all URLs at `/sitemap.xml`. Try this before search engines:

```bash
curl -skL --connect-timeout 15 --max-time 30 \
  "https://TARGET_DOMAIN/sitemap.xml" 2>&1 | \
  python3 -c "
import sys, re
body = sys.stdin.read()
urls = re.findall(r'<loc>([^<]+)</loc>', body)
matches = [u for u in urls if 'KEYWORD' in u.lower()]
for u in matches:
    print(u)
"
```

Sitemaps are authoritative and JS-independent. Handle `<sitemapindex>` by following sub-sitemap URLs. WordPress sites often use `/wp-sitemap.xml`.

### Step 2: Next.js RSC Payload Extraction

When static HTML contains no data (Next.js App Router sites), the data lives in the RSC payload:

```bash
curl -skL --connect-timeout 15 --max-time 30 \
  "https://TARGET_DOMAIN/PAGE_PATH" \
  -H "Accept: text/x-component" \
  -H "RSC: 1" \
  -H "Next-Router-State-Tree: %5B%22%22%2C%22SEGMENT%22%2C%7B%7D%5D" \
  2>&1 | python3 -c "
import sys, json, re
payload = sys.stdin.read()
# Extract embedded JSON data by common key patterns
matches = re.findall(r'\\\"KEY\\\":\\\"?([^\\\"}]+)', payload)
for m in matches[:20]:
    print(m)
"
```

Router state tree encoding: `["", "segment", {}]` → URL-encode brackets/quotes: `%5B%22%22%2C%22segment%22%2C%7B%7D%5D`.

**Not all Next.js sites support RSC headers.** If response is HTML, data is SSR'd or API-driven — find a public API instead.

### Step 3: PDF Extraction

```bash
curl -skL -o /tmp/document.pdf "PDF_URL"
python3 -m pip install pymupdf 2>&1 | tail -3
python3 -c "
import fitz
doc = fitz.open('/tmp/document.pdf')
for i in range(doc.page_count):
    print(f'=== PAGE {i+1} ===')
    print(doc[i].get_text())
" > /tmp/document-full.txt
```

Use `terminal` (not `execute_code`) — the sandbox may lack `pymupdf`.

## Direct APIs (no search engine needed)

### Wikipedia API

```python
# Search
url = "https://en.wikipedia.org/w/api.php?action=query&list=search&srsearch=TERM&format=json"

# Full page extract
url = "https://en.wikipedia.org/w/api.php?action=query&titles=PAGE&prop=extracts&explaintext=1&format=json"

# Revision history
url = "https://en.wikipedia.org/w/api.php?action=query&titles=PAGE&prop=revisions&rvlimit=1&rvdir=newer&format=json"
```

Use `execute_code` Python with `urllib.request`. Include `User-Agent: Mozilla/5.0` header. Python `urllib.request` is often more reliable than `terminal` curl for API calls.

### GitHub API

```bash
# Raw content
curl -skL "https://raw.githubusercontent.com/OWNER/REPO/main/README.md"

# Repo metadata (stars, created date, license)
curl -skL "https://api.github.com/repos/OWNER/REPO" -H "Accept: application/vnd.github+json"
```

**Important**: GitHub API works via `terminal` curl but NOT via `fetch_content` — `fetch_content` on `api.github.com` returns empty. Parse API results with `python3 -c "import json,sys; ..."`.

## Inline Search Templates (fallback — when MCP unavailable)

### Step 6: 搜狗网页

```python
import urllib.request, ssl, re

ctx = ssl.create_default_context()
ctx.check_hostname = False; ctx.verify_mode = ssl.CERT_NONE
headers = {'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36'}

query = urllib.request.quote("KEYWORDS")
url = f"https://www.sogou.com/web?query={query}"
resp = urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=15, context=ctx)
html = resp.read().decode('utf-8', errors='ignore')

titles = re.findall(r'<h3[^>]*>(.*?)</h3>', html, re.DOTALL)
for i, t in enumerate(titles[:12]):
    clean = re.sub(r'<[^>]+>', '', t).strip()
    if clean and len(clean) > 5:
        print(f"{i+1}. {clean}")
```

### Step 7: 搜狗微信

```python
query = urllib.request.quote("KEYWORDS")
url = f"https://weixin.sogou.com/weixin?type=2&query={query}&ie=utf8"
resp = urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=15, context=ctx)
html = resp.read().decode('utf-8', errors='ignore')

titles = re.findall(r'<h3[^>]*>(.*?)</h3>', html, re.DOTALL)
descriptions = re.findall(r'<p class="txt-info"[^>]*>(.*?)</p>', html, re.DOTALL)
```

**Sogou anti-spider**: Following redirect links triggers CAPTCHA. ONE attempt only. Extract what you can from titles + descriptions, then ask the user to search WeChat directly.

### Step 8: Bing

```python
query = urllib.request.quote("QUERY_WITH_ENGLISH_TERMS")
url = f"https://www.bing.com/search?q={query}&setlang=en&cc=us&count=8"
resp = urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=15, context=ctx)
html = resp.read().decode('utf-8', errors='ignore')

titles = re.findall(r'<h2[^>]*>(.*?)</h2>', html, re.DOTALL)
links = re.findall(r'<cite[^>]*>(.*?)</cite>', html, re.DOTALL)
```

Bing fails on pure Chinese queries (returns dictionary definitions). Always include English terms.

## Pitfalls

- **No `web_search` tool** — it doesn't exist. Use MCP tools or inline templates.
- **Don't use Perl regex (`grep -P`)** — not supported. Use Python or `sed`.
- **SSL certificates may fail** — use `verify=False` in Python, `-k` in curl.
- **`fetch_content` on `api.github.com` returns empty** — use `terminal` curl instead.
- **`raw.githubusercontent.com`** is reliable for top-level files but returns 404 on subdirectories. Use GitHub API to discover paths.
- **`delegate_task` for search returns summaries, not content** — don't rely on it for search results.
- **When ALL methods fail**: report honestly. List what was tried, describe the failure, ask the user to provide content. Don't extrapolate.
- **Company content is often split across multiple domains** — check ALL the company's domains (product site, docs, developer portal) for sitemaps, not just the corporate domain.
- **Proxy discovery**: local proxies may run under non-obvious process names. Always port-scan alongside `ps aux`.
- **DDG CAPTCHA is server-side and definitive** — no client-side trick bypasses it. Use Startpage instead.
- **Bing: pure Chinese returns dictionary definitions** — use 搜狗 for Chinese content.
- **百度 is JS-rendered** — HTML extraction won't work.

## DDG Notes

DDG faces two common blockers in constrained networks: DNS poisoning and server-side CAPTCHA on datacenter IPs. The MCP server's DDG function tries HTTP proxy → DoH → CAPTCHA detection → graceful fallback to Startpage. When a local proxy with clean exit IP is available, DDG works. Otherwise, Startpage has equivalent quality (Google results) and is more reliable.
