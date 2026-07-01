#!/usr/bin/env python3
"""
qweb.py — a smart one-shot CLI brain.

Sends a question to a local Ollama model that has three tools:
  - web_search(query): DuckDuckGo search, returns top results (title/url/snippet)
  - fetch_url(url):     fetches a page and returns readable text (curl-style)
  - run_shell(command): runs a shell command on the local machine

The MODEL decides whether/when to use them, so simple questions stay instant
and only real-world / fresh-info / local-system questions trigger a tool.
The final answer streams token-by-token, with a spinner while it thinks.

Usage:  qweb.py "your question here"
"""

import sys
import json
import time
import itertools
import threading
import subprocess
import urllib.request

import ollama
from ddgs import DDGS
from bs4 import BeautifulSoup

MODEL = "qwen3.5:35b-a3b"
MAX_STEPS = 6          # tool-call rounds before we force a final answer
FETCH_CHARS = 6000     # cap on page text fed back to the model
UA = "Mozilla/5.0 (Macintosh; Apple Silicon) qweb/1.0"


def eprint(*a):
    """Status messages -> stderr so they don't pollute the answer."""
    print(*a, file=sys.stderr, flush=True)


def web_search(query: str, max_results: int = 6) -> str:
    try:
        with DDGS() as ddgs:
            results = list(ddgs.text(query, max_results=max_results))
    except Exception as e:
        return f"[search error: {e}]"
    if not results:
        return "[no results]"
    lines = []
    for r in results:
        lines.append(
            f"- {r.get('title', '')}\n  {r.get('href', '')}\n  {r.get('body', '')}"
        )
    return "\n".join(lines)


def fetch_url(url: str) -> str:
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=20) as resp:
            raw = resp.read(2_000_000)  # 2MB cap
            ctype = resp.headers.get("Content-Type", "")
    except Exception as e:
        return f"[fetch error: {e}]"

    if "html" in ctype or raw.lstrip()[:1] == b"<":
        soup = BeautifulSoup(raw, "lxml")
        for tag in soup(["script", "style", "noscript", "header", "footer", "nav"]):
            tag.decompose()
        text = soup.get_text(separator="\n")
        text = "\n".join(line.strip() for line in text.splitlines() if line.strip())
    else:
        text = raw.decode("utf-8", errors="replace")

    if len(text) > FETCH_CHARS:
        text = text[:FETCH_CHARS] + "\n…[truncated]"
    return text or "[empty page]"


def run_shell(command: str) -> str:
    try:
        out = subprocess.run(
            command, shell=True, capture_output=True, text=True, timeout=30
        )
    except subprocess.TimeoutExpired:
        return "[command timed out after 30s]"
    except Exception as e:
        return f"[shell error: {e}]"
    body = (out.stdout or "") + (out.stderr or "")
    body = body.strip() or f"[no output, exit code {out.returncode}]"
    if len(body) > FETCH_CHARS:
        body = body[:FETCH_CHARS] + "\n…[truncated]"
    return body


TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "web_search",
            "description": "Search the web (DuckDuckGo) for current/factual info. "
                           "Returns top results with title, url, and snippet. Use this "
                           "for anything time-sensitive, recent, or that you're unsure about.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "the search query"}
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "fetch_url",
            "description": "Fetch a single web page (or text/JSON URL) and return its "
                           "readable text content. Use after web_search to read a "
                           "promising result, or to hit a known API/page directly.",
            "parameters": {
                "type": "object",
                "properties": {
                    "url": {"type": "string", "description": "the full http(s) URL"}
                },
                "required": ["url"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_shell",
            "description": "Run a shell command on the user's macOS machine and return "
                           "its output. Use for local/system info the user asks about: "
                           "current time and timezone (`date`), files, disk, OS version, "
                           "git status, etc. Prefer simple read-only commands.",
            "parameters": {
                "type": "object",
                "properties": {
                    "command": {"type": "string", "description": "the shell command to run"}
                },
                "required": ["command"],
            },
        },
    },
]

DISPATCH = {"web_search": web_search, "fetch_url": fetch_url, "run_shell": run_shell}

SYSTEM = (
    "You are a fast, helpful command-line assistant running on the user's macOS "
    "machine. You have three tools: web_search and fetch_url for the internet, and "
    "run_shell to run commands locally. Use web_search/fetch_url for current, "
    "real-time, or factual info you can't be certain of (recent news, prices, "
    "versions, live data). Use run_shell for anything about THIS computer — the "
    "local time and timezone (`date`), files, disk, OS version, git, etc. You may "
    "combine tools (e.g. read local time with `date`, then reason about it). For "
    "the time in another place, do NOT do timezone math in your head — let the "
    "shell do it, e.g. `TZ=\"Europe/Madrid\" date` for Spain, `TZ=\"Asia/Tokyo\" date` "
    "for Japan. For "
    "general knowledge or coding, just answer directly and skip the tools. Keep "
    "answers concise and terminal-friendly, and base factual claims on what the "
    "tools return."
)


class Spinner:
    """A braille spinner on stderr, e.g. '🤔 thinking ⠹'. Runs in a thread
    until stopped; stopping clears the line so streamed output starts clean."""
    FRAMES = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"

    def __init__(self, label="thinking"):
        self.label = label
        self._stop = threading.Event()
        self._thread = None

    def start(self):
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def _run(self):
        for ch in itertools.cycle(self.FRAMES):
            if self._stop.is_set():
                break
            sys.stderr.write("\r\033[K🤔 " + self.label + " " + ch)
            sys.stderr.flush()
            time.sleep(0.08)

    def stop(self):
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=0.3)
        sys.stderr.write("\r\033[K")
        sys.stderr.flush()


def stream_answer(messages, tools):
    """Stream one assistant turn. Shows the spinner until the first token/tool
    call, prints content deltas live, and returns (content, tool_calls)."""
    spin = Spinner()
    spin.start()
    started = False
    content_parts = []
    tool_calls = []
    try:
        for chunk in ollama.chat(model=MODEL, messages=messages, tools=tools,
                                 think=False, stream=True):
            msg = chunk["message"]
            tc = msg.get("tool_calls")
            if tc:
                tool_calls.extend(tc)
            piece = msg.get("content")
            if piece:
                if not started:
                    spin.stop()
                    started = True
                content_parts.append(piece)
                sys.stdout.write(piece)
                sys.stdout.flush()
    finally:
        if not started:
            spin.stop()
    if started:
        sys.stdout.write("\n")
        sys.stdout.flush()
    return "".join(content_parts), tool_calls


def main():
    question = " ".join(sys.argv[1:]).strip()
    if not question:
        eprint("usage: qweb.py <question>")
        sys.exit(1)

    messages = [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": question},
    ]

    for _ in range(MAX_STEPS):
        content, calls = stream_answer(messages, TOOLS)
        assembled = {"role": "assistant", "content": content}
        if calls:
            assembled["tool_calls"] = calls
        messages.append(assembled)

        if not calls:
            return  # final answer already streamed

        for call in calls:
            fn = call["function"]["name"]
            args = call["function"].get("arguments", {}) or {}
            if isinstance(args, str):
                try:
                    args = json.loads(args)
                except Exception:
                    args = {}
            if fn == "web_search":
                eprint(f"🔎 searching: {args.get('query', '')}")
            elif fn == "fetch_url":
                eprint(f"🌐 fetching: {args.get('url', '')}")
            elif fn == "run_shell":
                eprint(f"💻 running: {args.get('command', '')}")
            handler = DISPATCH.get(fn)
            result = handler(**args) if handler else f"[unknown tool: {fn}]"
            messages.append({"role": "tool", "name": fn, "content": result})

    # Ran out of tool rounds — force a final, tool-free answer.
    messages.append({
        "role": "user",
        "content": "Give your best final answer now based on what you found.",
    })
    stream_answer(messages, None)


if __name__ == "__main__":
    main()
