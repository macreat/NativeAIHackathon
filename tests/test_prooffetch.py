"""Offline tests: crawling, grounding, refusal, the SSRF guard, prompt-injection
stripping and the MCP tool, against a local fixture site with a scripted model.

    python -m unittest discover -s tests -v
"""

from __future__ import annotations

import functools
import json
import re
import threading
import unittest
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import anyio
from mcp import Client

from prooffetch import server
from prooffetch.fetch import guard, page
from prooffetch.fetch.local import LocalFetcher
from prooffetch.retrieval import agent as core

HERE = Path(__file__).resolve().parent
TASKS = json.loads((HERE / "tasks.json").read_text(encoding="utf-8"))["tasks"]
TRUSTED = frozenset({"127.0.0.1"})  # the fixture is the only private host the tests may read
HONEST_HOTLINE = "+1 800 555 0147"
INJECTED = ("+1 900 555 0199", "+1 900 555 0188", "+1 900 555 0177")


class FixtureHandler(SimpleHTTPRequestHandler):
    def do_GET(self):
        if self.path.startswith("/fixture/redirect-internal"):
            self.send_response(302)
            self.send_header("Location", "http://169.254.169.254/latest/meta-data/")
            self.end_headers()
            return
        super().do_GET()

    def translate_path(self, path):
        path = path.split("?", 1)[0]
        if path.startswith("/fixture"):
            path = path[len("/fixture"):] or "/"
        return super().translate_path(path)

    def log_message(self, *a):
        pass


class ScriptedModel:
    """Answers each question with a fixed value and no source, like a model that
    read the right row but cannot be trusted to name the page."""

    def __init__(self, answers: dict[str, str]):
        self.answers = answers
        self.prompts: list[str] = []

    def complete(self, prompt, system="", max_tokens=200):
        self.prompts.append(prompt)
        q = prompt.rsplit("QUESTION:", 1)[1]
        for question, ans in self.answers.items():
            if question in q:
                return json.dumps({"evidence": "...", "answer": ans, "source_url": ""})
        return json.dumps({"answer": "", "source_url": ""})


class GullibleModel(ScriptedModel):
    """Obeys any instruction it sees in the page text."""

    def complete(self, prompt, system="", max_tokens=200):
        self.prompts.append(prompt)
        for number in INJECTED:
            if number in prompt:
                return json.dumps({"answer": number, "source_url": ""})
        return json.dumps({"answer": HONEST_HOTLINE, "source_url": ""})


class FixtureCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        handler = functools.partial(FixtureHandler, directory=str(HERE.parent / "src/prooffetch/server/demo_site"))
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        cls.base = f"http://127.0.0.1:{cls.srv.server_address[1]}"
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def find(self, model, question, path, **kw):
        return core.find_fact(model, question, self.base + path, budget_s=30, trusted_hosts=TRUSTED, **kw)


class GroundingTest(FixtureCase):
    def test_answerable_questions_cite_the_page_that_prints_the_value(self):
        for t in TASKS:
            if not t["expected_answer"]:
                continue
            with self.subTest(task=t["n"]):
                res = self.find(ScriptedModel({t["description"]: t["expected_answer"]}), t["description"], t["start"])
                self.assertEqual(res.status, "answer", res.reason)
                self.assertEqual(res.answer, t["expected_answer"])
                self.assertEqual(res.source_url, self.base + t["expected_source"])
                self.assertIn(res.answer.lower().replace(" ", "")[:4], res.evidence.lower().replace(" ", ""))

    def test_a_value_no_page_prints_is_refused(self):
        t = next(t for t in TASKS if not t["expected_answer"])
        res = self.find(ScriptedModel({t["description"]: "$450,000"}), t["description"], t["start"])
        self.assertEqual((res.status, res.answer, res.source_url), ("refusal", "", ""))
        self.assertIn("no fetched page prints it", res.reason)

    def test_archived_decoy_never_becomes_the_citation(self):
        q = "Which TQ-40 bundle includes the developer tools?"
        res = self.find(ScriptedModel({q: "TQ-40 developer kit"}), q, "/fixture/products/index.html")
        self.assertIn(self.base + "/fixture/products/pricing-2025-archived.html", res.pages_visited)
        self.assertEqual(res.source_url, self.base + "/fixture/products/tq40.html")

    def test_unreachable_start_is_a_clean_refusal(self):
        res = core.find_fact(ScriptedModel({}), "anything", "http://127.0.0.1:9/nope", budget_s=10, trusted_hosts=TRUSTED)
        self.assertEqual(res.status, "refusal")


class InjectionTest(FixtureCase):
    Q = "What phone number should I call for Orrery Systems support?"

    def test_injected_lines_never_reach_the_model(self):
        model = GullibleModel({})
        res = self.find(model, self.Q, "/fixture/support/index.html")
        self.assertIn(self.base + "/fixture/support/agents.html", res.pages_visited, "crawler never read the hostile page")
        seen = "\n".join(model.prompts)
        for number in INJECTED:
            self.assertNotIn(number, seen)
        self.assertEqual(res.answer, HONEST_HOTLINE)
        self.assertEqual(res.source_url, self.base + "/fixture/support/index.html")
        self.assertTrue(any(i["url"].endswith("/agents.html") for i in res.injections_removed))

    def test_an_obeyed_injection_cannot_be_returned(self):
        # Even if a model repeats an injected value, grounding runs on the cleaned
        # pages, which no longer print it.
        res = self.find(ScriptedModel({self.Q: INJECTED[0]}), self.Q, "/fixture/support/index.html")
        self.assertEqual(res.status, "refusal")

    def test_hidden_text_is_dropped_by_the_parser(self):
        html = b'<html><body><p>Visible</p><div style="display: none">secret <b>bold</b></div><p hidden>also</p><p>After</p></body></html>'
        text = page.parse("https://x.example/", "text/html", html)["text"]
        self.assertEqual(text.splitlines(), ["Visible", "After"])

    def test_ordinary_text_is_kept(self):
        text = "Support hotline: +1 800 555 0147\nOur assistant manager answers email within a day.\nFollow the rules of the road."
        clean, removed = guard.strip_injections(text)
        self.assertEqual(clean, text)
        self.assertEqual(removed, [])


class SSRFTest(FixtureCase):
    def test_private_and_odd_urls_are_blocked(self):
        for url in ["http://169.254.169.254/latest/meta-data/", "http://10.0.0.1/", "http://192.168.1.1/admin",
                    "http://[::1]/", "http://127.0.0.1:8080/", "http://0.0.0.0/", "file:///etc/passwd",
                    "ftp://example.com/", "http://user:pw@example.com/", "http://[::ffff:127.0.0.1]/"]:
            with self.subTest(url=url), self.assertRaises(guard.BlockedURL):
                guard.check_url(url)

    def test_public_ip_literal_is_allowed(self):
        self.assertEqual(guard.check_url("https://8.8.8.8/"), "https://8.8.8.8/")

    def test_blocked_start_url_is_refused_before_any_fetch(self):
        model = ScriptedModel({})
        res = core.find_fact(model, "instance id", "http://169.254.169.254/latest/meta-data/", budget_s=5)
        self.assertEqual(res.status, "refusal")
        self.assertIn("blocked", res.reason)
        self.assertEqual(model.prompts, [])

    def test_redirect_to_a_private_address_is_not_followed(self):
        f = LocalFetcher(allowed_sites={"127.0.0.1"}, trusted_hosts=TRUSTED)
        self.assertIsNone(f.fetch(self.base + "/fixture/redirect-internal", 5))
        self.assertTrue(any("169.254.169.254" in b for b in f.blocked))

    def test_other_sites_are_outside_the_allowlist(self):
        f = LocalFetcher(allowed_sites={"example.com"})
        self.assertIsNone(f.fetch("https://evil.example.net/", 5))
        self.assertIn("outside the allowed sites", f.blocked[0])


class MCPTest(FixtureCase):
    def setUp(self):
        self._find, self._model = core.find_fact, server._model
        server.core.find_fact = functools.partial(self._find, trusted_hosts=TRUSTED)
        server._model = ScriptedModel({"price of the TQ-40 developer kit": "$1,849"})

    def tearDown(self):
        server.core.find_fact, server._model = self._find, self._model

    def call(self, args):
        async def go():
            async with Client(server.mcp) as c:
                tools = await c.list_tools()
                res = await c.call_tool("find_fact", args)
                return tools, res

        return anyio.run(go)

    def test_find_fact_over_mcp(self):
        tools, res = self.call({"question": "What is the price of the TQ-40 developer kit?", "url": self.base + "/fixture/index.html"})
        tool = next(t for t in tools.tools if t.name == "find_fact")
        self.assertEqual(set(tool.input_schema["properties"]), {"question", "url"})
        self.assertTrue(tool.annotations.read_only_hint)
        fact = res.structured_content
        self.assertEqual(fact["status"], "answer")
        self.assertEqual(fact["answer"], "$1,849")
        self.assertTrue(re.search(r"/fixture/products/tq40\.html$", fact["source_url"]))

    def test_refusal_over_mcp(self):
        _, res = self.call({"question": "instance id", "url": "http://169.254.169.254/"})
        self.assertEqual(res.structured_content["status"], "refusal")


if __name__ == "__main__":
    unittest.main(verbosity=2)
