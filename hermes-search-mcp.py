#!/usr/bin/env python3
"""
Hermes Search MCP Server — wraps 搜狗网页, 搜狗微信, 必应, DDG, and URL fetch.
Implements MCP JSON-RPC 2.0 over stdio. Zero dependencies.
"""
import sys, json, re, ssl, urllib.request, urllib.parse

CTX = ssl.create_default_context()
CTX.check_hostname = False
CTX.verify_mode = ssl.CERT_NONE
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"


def log(msg):
    """Log to stderr (not stdout — stdout is the MCP transport)."""
    print(f"[mcp-search] {msg}", file=sys.stderr, flush=True)


def http_get(url, timeout=15):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    return urllib.request.urlopen(req, timeout=timeout, context=CTX)


def clean_html(text):
    """Strip HTML tags and entities."""
    text = re.sub(r"<[^>]+>", "", text)
    text = text.replace("&zwnj;", "").replace("&ldquo;", '"').replace("&rdquo;", '"')
    text = text.replace("&quot;", '"').replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")
    text = text.replace("&ensp;", " ").replace("&nbsp;", " ").replace("&mdash;", "—")
    return text.strip()


# ── Search Engines ──────────────────────────────────────────

def sogou_web_search(query, max_results=8):
    """搜狗网页搜索 — returns real news URLs."""
    q = urllib.parse.quote(query)
    url = f"https://www.sogou.com/web?query={q}"
    html = http_get(url).read().decode("utf-8", errors="ignore")

    titles = re.findall(r"<h3[^>]*>(.*?)</h3>", html, re.DOTALL)
    urls = re.findall(r'href="(https?://[^"]+)"', html)
    external = [u for u in urls if "sogou.com" not in u and "sogoucdn.com" not in u]

    results = []
    for i, t in enumerate(titles[:max_results]):
        clean = clean_html(t)
        if clean and len(clean) > 5:
            item = {"title": clean, "position": i + 1}
            if i < len(external):
                item["url"] = external[i]
            results.append(item)
    return results


def sogou_wechat_search(query, max_results=8):
    """搜狗微信搜索 — WeChat public account articles."""
    q = urllib.parse.quote(query)
    url = f"https://weixin.sogou.com/weixin?type=2&query={q}&ie=utf8"
    html = http_get(url).read().decode("utf-8", errors="ignore")

    titles = re.findall(r"<h3[^>]*>(.*?)</h3>", html, re.DOTALL)
    descriptions = re.findall(r'<p class="txt-info"[^>]*>(.*?)</p>', html, re.DOTALL)

    results = []
    for i, t in enumerate(titles[:max_results]):
        clean = clean_html(t)
        if clean and len(clean) > 5:
            item = {"title": clean, "position": i + 1}
            if i < len(descriptions):
                desc = clean_html(descriptions[i])
                if desc:
                    item["snippet"] = desc[:300]
            results.append(item)
    return results


def bing_search(query, max_results=8):
    """必应搜索 — English or mixed-language queries."""
    q = urllib.parse.quote(query)
    url = f"https://www.bing.com/search?q={q}&setlang=en&cc=us&count={max_results}"
    html = http_get(url).read().decode("utf-8", errors="ignore")

    titles = re.findall(r"<h2[^>]*>(.*?)</h2>", html, re.DOTALL)
    snippets = re.findall(r'<p[^>]*class="[^"]*b_lineclamp[^"]*"[^>]*>(.*?)</p>', html, re.DOTALL)
    links = re.findall(r"<cite[^>]*>(.*?)</cite>", html, re.DOTALL)

    results = []
    for i, t in enumerate(titles[:max_results]):
        clean = clean_html(t)
        if clean and len(clean) > 5:
            item = {"title": clean, "position": i + 1}
            if i < len(links):
                item["url"] = clean_html(links[i])[:200]
            if i < len(snippets):
                item["snippet"] = clean_html(snippets[i])[:300]
            results.append(item)
    return results


def startpage_search(query, max_results=8):
    """Startpage search — privacy search engine proxying Google results. Works without VPN."""
    q = urllib.parse.quote(query)
    url = f"https://www.startpage.com/sp/search?query={q}&num={max_results}"
    html = http_get(url).read().decode("utf-8", errors="ignore")

    # Startpage SSR embeds result links as:
    # <a class="...result-link..." href="REAL_URL" ...>TITLE_WITH_MARKUP</a>
    result_links = re.findall(
        r'<a[^>]*class="[^"]*result-link[^"]*"[^>]*href="(https?://[^"]+)"[^>]*>(.*?)</a>',
        html, re.DOTALL,
    )

    results = []
    snippet_idx = 0  # Track snippet position independently
    snippet_matches = re.findall(
        r'<p[^>]*class="[^"]*description[^"]*"[^>]*>(.*?)</p>',
        html, re.DOTALL,
    )
    for href, title_html in result_links[:max_results]:
        title = clean_html(title_html)
        # Filter out CSS-in-title SSR artifacts (startpage inlines some CSS in first result)
        if not title or len(title) < 10 or title.startswith(".") or "{" in title:
            snippet_idx += 1
            continue

        item = {"position": len(results) + 1, "title": title, "url": href}

        # Try to extract snippet from nearby <p class="...description...">
        # Snippet is usually adjacent in the HTML
        if snippet_idx < len(snippet_matches):
            item["snippet"] = clean_html(snippet_matches[snippet_idx])[:300]
        snippet_idx += 1

        results.append(item)

    if not results:
        return {
            "error": "Startpage search returned no results. "
            "Try sogou_web_search or bing_search instead."
        }

    return results[:max_results]


def duckduckgo_search(query, max_results=8):
    """DuckDuckGo search — best-effort via HTTP_PROXY or DoH. May hit CAPTCHA."""
    import os, subprocess
    results = []
    q = urllib.parse.quote(query)
    html = ""
    used_proxy = False

    proxy = os.environ.get("http_proxy") or os.environ.get("HTTP_PROXY")

    # Strategy 1: HTTP proxy (from http_proxy env var)
    if proxy:
        try:
            cmd = [
                "curl", "-skL", "--connect-timeout", "8", "--max-time", "12",
                "-x", proxy,
                "-H", "User-Agent: Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36",
                f"https://html.duckduckgo.com/html/?q={q}",
            ]
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=15)
            if proc.stdout and len(proc.stdout) > 100:
                html = proc.stdout
                used_proxy = True
        except Exception:
            pass

    # Strategy 2: DoH direct (bypass DNS poisoning)
    if not html:
        try:
            cmd = [
                "curl", "-skL", "--connect-timeout", "8", "--max-time", "12",
                "--doh-url", "https://dns.google/dns-query",
                "-H", "User-Agent: Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36",
                f"https://html.duckduckgo.com/html/?q={q}",
            ]
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=15)
            if proc.stdout and len(proc.stdout) > 100:
                html = proc.stdout
        except Exception:
            pass

    # Check for CAPTCHA
    if "anomaly" in html or "g-recaptcha" in html:
        return {
            "error": "DDG returned CAPTCHA (datacenter IP flagged). "
            f"Tried: {'HTTP proxy' if used_proxy else 'DoH direct'}. "
            "Use startpage_search instead — same quality, always works."
        }

    if not html:
        return {
            "error": "DDG unreachable — both HTTP proxy and DoH direct failed. "
            "Use startpage_search or bing_search instead."
        }

    # Extract results
    titles = re.findall(
        r'<a[^>]*class="result__a"[^>]*href="([^"]+)"[^>]*>(.*?)</a>', html, re.DOTALL
    )
    snippets = re.findall(
        r'<a[^>]*class="result__snippet"[^>]*>(.*?)</a>', html, re.DOTALL
    )

    for i, (href, title_html) in enumerate(titles[:max_results]):
        title = clean_html(title_html)
        if not title or len(title) < 3:
            continue

        item = {"position": len(results) + 1, "title": title}

        # Decode DDG redirect URL
        if "uddg=" in href:
            encoded = href.split("uddg=")[1].split("&")[0]
            item["url"] = urllib.parse.unquote(encoded)
        else:
            item["url"] = href

        if i < len(snippets):
            item["snippet"] = clean_html(snippets[i])[:300]

        results.append(item)

    if not results:
        return {
            "error": "DDG connected but returned no results (likely CAPTCHA). "
            "Use startpage_search instead."
        }

    return results[:max_results]


def fetch_content(url, max_length=8000):
    """Fetch and extract text content from a URL."""
    try:
        resp = http_get(url, timeout=15)
        ct = resp.headers.get("Content-Type", "")
        html = resp.read().decode("utf-8", errors="ignore")

        # Remove scripts, styles, and HTML tags
        text = re.sub(r"<script[^>]*>.*?</script>", "", html, flags=re.DOTALL | re.IGNORECASE)
        text = re.sub(r"<style[^>]*>.*?</style>", "", text, flags=re.DOTALL | re.IGNORECASE)
        text = clean_html(text)

        # Collapse whitespace
        text = re.sub(r"\n{3,}", "\n\n", text)
        text = re.sub(r"[ \t]{2,}", " ", text)

        if len(text) > max_length:
            text = text[:max_length] + f"\n... [truncated at {max_length} chars]"

        return {"url": url, "content": text, "length": len(text), "status": resp.status}
    except Exception as e:
        return {"url": url, "error": str(e), "status": 0}


# ── MCP Protocol ────────────────────────────────────────────

TOOLS = [
    {
        "name": "sogou_web_search",
        "description": "搜索搜狗网页 — 返回中文新闻源的真实URL（新京报、证券时报等一手来源）",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "搜索关键词"},
                "max_results": {"type": "integer", "description": "最大结果数（默认8）", "default": 8},
            },
            "required": ["query"],
        },
    },
    {
        "name": "sogou_wechat_search",
        "description": "搜索搜狗微信 — 微信公众号文章，适合行业分析和观点评论",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "搜索关键词"},
                "max_results": {"type": "integer", "description": "最大结果数（默认8）", "default": 8},
            },
            "required": ["query"],
        },
    },
    {
        "name": "bing_search",
        "description": "必应搜索 — 英文或混合语言查询（公司名+模型名场景最佳）。纯中文查询效果差。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "搜索关键词（建议包含英文术语）"},
                "max_results": {"type": "integer", "description": "最大结果数（默认8）", "default": 8},
            },
            "required": ["query"],
        },
    },
    {
        "name": "startpage_search",
        "description": "Startpage搜索 — 隐私搜索引擎，代理Google结果。无需VPN，始终可用，英文搜索质量好。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "搜索关键词"},
                "max_results": {"type": "integer", "description": "最大结果数（默认8）", "default": 8},
            },
            "required": ["query"],
        },
    },
    {
        "name": "duckduckgo_search",
        "description": "DuckDuckGo搜索 — best-effort，自动检测http_proxy环境变量走代理，否则DoH直连。可能被CAPTCHA拦截，失败时自动提示用startpage_search。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "搜索关键词"},
                "max_results": {"type": "integer", "description": "最大结果数（默认8）", "default": 8},
            },
            "required": ["query"],
        },
    },
    {
        "name": "fetch_content",
        "description": "获取网页全文内容。传入URL，返回提取的纯文本。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "url": {"type": "string", "description": "要获取内容的网页URL"},
                "max_length": {"type": "integer", "description": "最大字符数（默认8000）", "default": 8000},
            },
            "required": ["url"],
        },
    },
]

HANDLERS = {
    "sogou_web_search": sogou_web_search,
    "sogou_wechat_search": sogou_wechat_search,
    "bing_search": bing_search,
    "startpage_search": startpage_search,
    "duckduckgo_search": duckduckgo_search,
    "fetch_content": fetch_content,
}


def handle_request(msg):
    """Process a single JSON-RPC request and return the response."""
    req_id = msg.get("id")
    method = msg.get("method", "")

    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": "1.0.0",
                "serverInfo": {"name": "hermes-search-mcp", "version": "1.0.0"},
                "capabilities": {"tools": {}},
            },
        }

    elif method == "notifications/initialized":
        return None  # No response for notifications

    elif method == "tools/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOLS}}

    elif method == "tools/call":
        params = msg.get("params", {})
        tool_name = params.get("name", "")
        arguments = params.get("arguments", {})

        handler = HANDLERS.get(tool_name)
        if not handler:
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {"code": -32601, "message": f"Unknown tool: {tool_name}"},
            }

        try:
            result = handler(**arguments)
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {"content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False, indent=2)}]},
            }
        except Exception as e:
            log(f"Tool error [{tool_name}]: {e}")
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {"content": [{"type": "text", "text": json.dumps({"error": str(e)}, ensure_ascii=False)}], "isError": True},
            }

    elif method == "ping":
        return {"jsonrpc": "2.0", "id": req_id, "result": {}}

    else:
        return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": f"Method not found: {method}"}}


def main():
    log("Server starting...")
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
            resp = handle_request(msg)
            if resp is not None:
                sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
                sys.stdout.flush()
        except json.JSONDecodeError as e:
            log(f"JSON parse error: {e}")
        except Exception as e:
            log(f"Unexpected error: {e}")


if __name__ == "__main__":
    main()
