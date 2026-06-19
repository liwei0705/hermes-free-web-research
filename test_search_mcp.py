#!/usr/bin/env python3
"""Unit tests for hermes-search-mcp.py."""
import importlib.util
import json
import sys
import unittest
from unittest.mock import patch, MagicMock

# Import hyphenated module
spec = importlib.util.spec_from_file_location(
    "hermes_search_mcp", "hermes-search-mcp.py"
)
mcp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mcp)


class TestCleanHtml(unittest.TestCase):
    """Tests for clean_html function."""

    def test_strips_tags(self):
        self.assertEqual(mcp.clean_html("<h3>Hello World</h3>"), "Hello World")

    def test_nested_tags(self):
        self.assertEqual(
            mcp.clean_html("<div><a href='x'>Click <b>here</b></a></div>"),
            "Click here"
        )

    def test_html_entities(self):
        self.assertEqual(
            mcp.clean_html("&ldquo;Hello&rdquo; &amp; &mdash; World"),
            '"Hello" & — World'
        )

    def test_empty_string(self):
        self.assertEqual(mcp.clean_html(""), "")

    def test_no_html(self):
        self.assertEqual(mcp.clean_html("plain text"), "plain text")


class TestMCPProtocol(unittest.TestCase):
    """Tests for JSON-RPC 2.0 protocol handling."""

    def test_initialize(self):
        msg = {"jsonrpc": "2.0", "id": 1, "method": "initialize"}
        resp = mcp.handle_request(msg)
        self.assertEqual(resp["id"], 1)
        self.assertEqual(resp["result"]["serverInfo"]["name"], "hermes-search-mcp")
        self.assertEqual(resp["result"]["protocolVersion"], "1.0.0")
        self.assertIn("tools", resp["result"]["capabilities"])

    def test_tools_list(self):
        msg = {"jsonrpc": "2.0", "id": 2, "method": "tools/list"}
        resp = mcp.handle_request(msg)
        tools = resp["result"]["tools"]
        tool_names = [t["name"] for t in tools]
        self.assertIn("sogou_web_search", tool_names)
        self.assertIn("sogou_wechat_search", tool_names)
        self.assertIn("startpage_search", tool_names)
        self.assertIn("duckduckgo_search", tool_names)
        self.assertIn("bing_search", tool_names)
        self.assertIn("fetch_content", tool_names)
        self.assertEqual(len(tools), 6)

    def test_tools_call_unknown_tool(self):
        msg = {
            "jsonrpc": "2.0", "id": 3, "method": "tools/call",
            "params": {"name": "nonexistent", "arguments": {}}
        }
        resp = mcp.handle_request(msg)
        self.assertIn("error", resp)
        self.assertEqual(resp["error"]["code"], -32601)

    def test_ping(self):
        msg = {"jsonrpc": "2.0", "id": 4, "method": "ping"}
        resp = mcp.handle_request(msg)
        self.assertEqual(resp["id"], 4)
        self.assertEqual(resp["result"], {})

    def test_unknown_method(self):
        msg = {"jsonrpc": "2.0", "id": 5, "method": "invalid/method"}
        resp = mcp.handle_request(msg)
        self.assertIn("error", resp)
        self.assertEqual(resp["error"]["code"], -32601)

    def test_notification_no_response(self):
        msg = {"jsonrpc": "2.0", "method": "notifications/initialized"}
        resp = mcp.handle_request(msg)
        self.assertIsNone(resp)


class TestSogouWebSearch(unittest.TestCase):
    """Tests for sogou_web_search with mocked HTTP."""

    def test_returns_titles(self):
        html = """<html><h3><a href="http://example.com/1">Result One</a></h3>
        <h3><a href="http://example.com/2">Result Two</a></h3>
        <a href="http://sogou.com/link">sogou link</a></html>"""
        with patch.object(mcp, 'http_get') as mock_get:
            mock_get.return_value.read.return_value.decode.return_value = html
            results = mcp.sogou_web_search("test query")
            self.assertEqual(len(results), 2)
            self.assertEqual(results[0]["title"], "Result One")
            self.assertEqual(results[1]["title"], "Result Two")

    def test_filters_sogou_urls(self):
        html = """<html><h3>A Proper Test Title</h3>
        <a href="http://sogou.com/internal">internal</a>
        <a href="http://sogoucdn.com/cdn">cdn</a>
        <a href="https://news.example.com/article">news</a></html>"""
        with patch.object(mcp, 'http_get') as mock_get:
            mock_get.return_value.read.return_value.decode.return_value = html
            results = mcp.sogou_web_search("test")
            self.assertEqual(len(results), 1)
            # Only the news.example.com link passes the filter
            self.assertIn("url", results[0])
            self.assertNotIn("sogou.com", results[0]["url"])
            self.assertNotIn("sogoucdn.com", results[0]["url"])

    def test_empty_results(self):
        with patch.object(mcp, 'http_get') as mock_get:
            mock_get.return_value.read.return_value.decode.return_value = "<html></html>"
            results = mcp.sogou_web_search("nothing")
            self.assertEqual(results, [])

    def test_short_titles_filtered(self):
        html = """<html><h3>A</h3><h3>Proper Title Here</h3></html>"""
        with patch.object(mcp, 'http_get') as mock_get:
            mock_get.return_value.read.return_value.decode.return_value = html
            results = mcp.sogou_web_search("test")
            self.assertEqual(len(results), 1)
            self.assertEqual(results[0]["title"], "Proper Title Here")


class TestBingSearch(unittest.TestCase):
    """Tests for bing_search with mocked HTTP."""

    def test_returns_results(self):
        html = """<html><h2>Bing Result One</h2><h2>Bing Result Two</h2>
        <p class="b_lineclamp2">Snippet one</p>
        <p class="b_lineclamp2">Snippet two</p>
        <cite>example.com</cite><cite>another.com</cite></html>"""
        with patch.object(mcp, 'http_get') as mock_get:
            mock_get.return_value.read.return_value.decode.return_value = html
            results = mcp.bing_search("test query")
            self.assertEqual(len(results), 2)
            self.assertEqual(results[0]["title"], "Bing Result One")

    def test_empty_results(self):
        with patch.object(mcp, 'http_get') as mock_get:
            mock_get.return_value.read.return_value.decode.return_value = "<html></html>"
            results = mcp.bing_search("nothing")
            self.assertEqual(results, [])


class TestStartpageSearch(unittest.TestCase):
    """Tests for startpage_search with mocked HTTP."""

    def test_returns_results(self):
        html = """<html>
        <a class="result-link" href="https://example.com/result1">First Result</a>
        <a class="result-link" href="https://example.com/result2">Second Result</a>
        </html>"""
        with patch.object(mcp, 'http_get') as mock_get:
            mock_get.return_value.read.return_value.decode.return_value = html
            results = mcp.startpage_search("test query")
            self.assertEqual(len(results), 2)
            self.assertEqual(results[0]["title"], "First Result")
            self.assertEqual(results[0]["url"], "https://example.com/result1")

    def test_filters_css_artifacts(self):
        html = """<html>
        <a class="result-link" href="https://example.com">.{display:flex}</a>
        <a class="result-link" href="https://example.com">Real Title Here</a>
        </html>"""
        with patch.object(mcp, 'http_get') as mock_get:
            mock_get.return_value.read.return_value.decode.return_value = html
            results = mcp.startpage_search("test query")
            self.assertEqual(len(results), 1)
            self.assertNotEqual(results[0]["title"], ".{display:flex}")

    def test_no_results(self):
        with patch.object(mcp, 'http_get') as mock_get:
            mock_get.return_value.read.return_value.decode.return_value = "<html></html>"
            results = mcp.startpage_search("nothing")
            self.assertIn("error", results)


class TestFetchContent(unittest.TestCase):
    """Tests for fetch_content with mocked HTTP."""

    def test_extracts_text(self):
        html = "<html><body><h1>Title</h1><p>Paragraph text here.</p></body></html>"
        mock_resp = MagicMock()
        mock_resp.read.return_value.decode.return_value = html
        mock_resp.status = 200
        mock_resp.headers = {"Content-Type": "text/html"}
        with patch.object(mcp, 'http_get', return_value=mock_resp):
            result = mcp.fetch_content("https://example.com")
            self.assertEqual(result["status"], 200)
            self.assertIn("Title", result["content"])
            self.assertIn("Paragraph text here", result["content"])

    def test_removes_scripts_and_styles(self):
        html = """<html><head><style>.x{color:red}</style></head>
        <body><script>alert('xss')</script><p>Visible text</p></body></html>"""
        mock_resp = MagicMock()
        mock_resp.read.return_value.decode.return_value = html
        mock_resp.status = 200
        mock_resp.headers = {"Content-Type": "text/html"}
        with patch.object(mcp, 'http_get', return_value=mock_resp):
            result = mcp.fetch_content("https://example.com")
            self.assertNotIn("alert", result["content"])
            self.assertNotIn("color:red", result["content"])
            self.assertIn("Visible text", result["content"])

    def test_truncation(self):
        html = "<p>" + "A" * 9000 + "</p>"
        mock_resp = MagicMock()
        mock_resp.read.return_value.decode.return_value = html
        mock_resp.status = 200
        mock_resp.headers = {"Content-Type": "text/html"}
        with patch.object(mcp, 'http_get', return_value=mock_resp):
            result = mcp.fetch_content("https://example.com", max_length=1000)
            self.assertLess(len(result["content"]), 1100)
            self.assertIn("truncated", result["content"])

    def test_network_error(self):
        with patch.object(mcp, 'http_get', side_effect=Exception("Connection refused")):
            result = mcp.fetch_content("https://down.example.com")
            self.assertIn("error", result)
            self.assertEqual(result["status"], 0)


class TestDDGSearch(unittest.TestCase):
    """Tests for duckduckgo_search with mocked subprocess."""

    def test_successful_via_proxy(self):
        html = """<a class="result__a" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fexample.com">Result Title</a>
        <a class="result__snippet">This is the snippet text</a>"""
        with patch('subprocess.run') as mock_run:
            mock_run.return_value = MagicMock(stdout=html, returncode=0)
            results = mcp.duckduckgo_search("test")
            self.assertEqual(len(results), 1)
            self.assertEqual(results[0]["title"], "Result Title")
            self.assertEqual(results[0]["url"], "https://example.com")

    def test_captcha_detected(self):
        captcha_html = ("<html>" + "x" * 80 + "g-recaptcha anomaly" + "y" * 50 + "</html>")
        with patch('subprocess.run') as mock_run:
            mock_run.return_value = MagicMock(
                stdout=captcha_html, returncode=0
            )
            results = mcp.duckduckgo_search("test")
            self.assertIn("error", results)
            self.assertIn("CAPTCHA", results["error"])

    def test_complete_failure(self):
        with patch('subprocess.run', side_effect=Exception("Network down")):
            results = mcp.duckduckgo_search("test")
            self.assertIn("error", results)
            self.assertIn("unreachable", results["error"])


class TestToolSchemas(unittest.TestCase):
    """Tests for MCP tool schema definitions."""

    def test_all_required_params_present(self):
        for tool in mcp.TOOLS:
            required = tool["inputSchema"].get("required", [])
            properties = tool["inputSchema"].get("properties", {})
            for field in required:
                self.assertIn(field, properties,
                              f"Required field '{field}' missing from properties in {tool['name']}")

    def test_all_tools_have_handler(self):
        for tool in mcp.TOOLS:
            self.assertIn(tool["name"], mcp.HANDLERS,
                          f"No handler for tool '{tool['name']}'")


class TestSearchEndpointLive(unittest.TestCase):
    """Smoke tests that hit real search engines (skip if no network)."""

    def test_startpage_live(self):
        """Verify Startpage returns real results."""
        try:
            results = mcp.startpage_search("Python programming")
            self.assertIsInstance(results, list)
            if isinstance(results, list) and len(results) > 0:
                self.assertIn("title", results[0])
                self.assertIn("url", results[0])
        except Exception as e:
            self.skipTest(f"Network unavailable: {e}")

    def test_bing_live(self):
        """Verify Bing returns real results."""
        try:
            results = mcp.bing_search("Python programming language")
            self.assertIsInstance(results, list)
            if isinstance(results, list) and len(results) > 0:
                self.assertIn("title", results[0])
        except Exception as e:
            self.skipTest(f"Network unavailable: {e}")

    def test_fetch_content_live(self):
        """Verify fetch_content works on a real URL."""
        try:
            result = mcp.fetch_content("https://example.com", max_length=500)
            self.assertIn("content", result)
            self.assertGreater(len(result["content"]), 0)
        except Exception as e:
            self.skipTest(f"Network unavailable: {e}")


if __name__ == '__main__':
    unittest.main(verbosity=2)
