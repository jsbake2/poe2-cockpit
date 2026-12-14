"""Parse the Lua data table Path of Building ships its passive trees in.

Upstream publishes each tree version as `tree.lua` and, for most versions, a
`tree.json` beside it. For 1_0 only the Lua file exists, so release day would
otherwise block on upstream adding the JSON. This reads the Lua directly.

It is deliberately not a Lua interpreter: the file is machine-generated data —
nested tables, strings, numbers, booleans, nil — with no expressions, calls or
concatenation, which is a small enough grammar to parse exactly rather than
approximately. Pure Python on purpose: the cockpit's "Update tree data" button
runs on the server, where no Lua runtime is installed.

A table becomes a list when its keys are exactly 1..n (how PoB writes arrays)
and a dict otherwise, with keys stringified — which is the shape upstream's own
tree.json uses, so a converted 1_0 tree is interchangeable with a downloaded
0_5 one. Verified by round-tripping 0_5: parsing its tree.lua reproduces its
published tree.json exactly (see lib/test_luatable.py).
"""

from __future__ import annotations

import re
from typing import Any


class LuaParseError(ValueError):
    """The text is not the data-only Lua table we expect."""


_TOKEN_RE = re.compile(
    r"""
      (?P<ws>\s+|--\[\[.*?\]\]|--[^\n]*)
    | (?P<str>"(?:[^"\\]|\\.)*")
    | (?P<num>-?(?:0[xX][0-9a-fA-F]+|(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?))
    | (?P<name>[A-Za-z_][A-Za-z0-9_]*)
    | (?P<punct>[{}\[\]=,;])
    """,
    re.VERBOSE | re.DOTALL,
)

_ESCAPES = {"a": "\a", "b": "\b", "f": "\f", "n": "\n", "r": "\r",
            "t": "\t", "v": "\v", "\\": "\\", '"': '"', "'": "'", "\n": "\n"}


def _unquote(raw: str) -> str:
    body = raw[1:-1]
    if "\\" not in body:
        return body
    out: list[str] = []
    i = 0
    while i < len(body):
        ch = body[i]
        if ch != "\\":
            out.append(ch)
            i += 1
            continue
        esc = body[i + 1]
        if esc in _ESCAPES:
            out.append(_ESCAPES[esc])
            i += 2
        elif esc.isdigit():  # \ddd decimal byte
            j = i + 1
            while j < len(body) and j < i + 4 and body[j].isdigit():
                j += 1
            out.append(chr(int(body[i + 1:j])))
            i = j
        elif esc == "x":
            out.append(chr(int(body[i + 2:i + 4], 16)))
            i += 4
        else:
            out.append(esc)
            i += 2
    return "".join(out)


def _number(raw: str) -> Any:
    if "x" in raw or "X" in raw:
        return int(raw, 16)
    if any(c in raw for c in ".eE"):
        return float(raw)
    return int(raw)


def _tokenize(text: str) -> list[tuple[str, str]]:
    tokens: list[tuple[str, str]] = []
    pos, end = 0, len(text)
    while pos < end:
        m = _TOKEN_RE.match(text, pos)
        if not m:
            line = text.count("\n", 0, pos) + 1
            raise LuaParseError(f"unexpected character {text[pos]!r} on line {line}")
        pos = m.end()
        kind = m.lastgroup
        if kind != "ws":
            tokens.append((kind, m.group()))
    return tokens


class _Parser:
    def __init__(self, tokens: list[tuple[str, str]]):
        self.t = tokens
        self.i = 0

    def peek(self) -> tuple[str, str]:
        return self.t[self.i] if self.i < len(self.t) else ("eof", "")

    def take(self, want: str = "") -> tuple[str, str]:
        kind, text = self.peek()
        if want and text != want:
            raise LuaParseError(f"expected {want!r}, got {text!r} (token {self.i})")
        self.i += 1
        return kind, text

    def value(self) -> Any:
        kind, text = self.peek()
        if text == "{":
            return self.table()
        self.i += 1
        if kind == "str":
            return _unquote(text)
        if kind == "num":
            return _number(text)
        if text == "true":
            return True
        if text == "false":
            return False
        if text == "nil":
            return None
        raise LuaParseError(f"unexpected token {text!r} (token {self.i - 1})")

    def table(self) -> list | dict:
        self.take("{")
        keyed: dict[Any, Any] = {}
        positional: list[Any] = []
        while True:
            kind, text = self.peek()
            if text == "}":
                self.take()
                break
            if text == "[":                       # ["key"]=v  or  [1]=v
                self.take("[")
                key = self.value()
                self.take("]")
                self.take("=")
                keyed[key] = self.value()
            elif kind == "name" and self.i + 1 < len(self.t) \
                    and self.t[self.i + 1][1] == "=":
                self.take()                        # bare identifier key
                self.take("=")
                keyed[text] = self.value()
            else:
                positional.append(self.value())
            kind, text = self.peek()
            if text in (",", ";"):
                self.take()
            elif text != "}":
                raise LuaParseError(f"expected ',' or '}}', got {text!r}")
        return self._finish(keyed, positional)

    @staticmethod
    def _finish(keyed: dict, positional: list) -> list | dict:
        if not keyed:
            return positional                      # includes the empty table
        if not positional and all(isinstance(k, int) for k in keyed):
            ordered = sorted(keyed)
            if ordered == list(range(1, len(ordered) + 1)):
                return [keyed[k] for k in ordered]  # a Lua array
        merged: dict[str, Any] = {str(i + 1): v for i, v in enumerate(positional)}
        for k, v in keyed.items():
            merged[str(k)] = v
        return merged


def loads(text: str) -> Any:
    """Parse one Lua data table, with or without a leading `return`."""
    text = text.lstrip("﻿")
    tokens = _tokenize(text)
    if tokens and tokens[0] == ("name", "return"):
        tokens = tokens[1:]
    if not tokens:
        raise LuaParseError("empty input")
    p = _Parser(tokens)
    value = p.value()
    rest = p.peek()
    if rest[0] != "eof":
        raise LuaParseError(f"trailing content after the table: {rest[1]!r}")
    return value
