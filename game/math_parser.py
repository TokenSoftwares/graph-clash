"""Safe mathematical expression parser.

Player input is never passed to eval() or exec(). The text is tokenised,
parsed with ``ast.parse(mode="eval")`` and every node is checked against a
strict whitelist. The validated tree is then compiled into plain Python
closures that can only do arithmetic and call whitelisted math functions.
"""

from __future__ import annotations

import ast
import math
import re
from dataclasses import dataclass
from typing import Callable

from . import config

NAN = float("nan")


class ParseError(ValueError):
    """The equation could not be parsed or uses unsupported features."""


def _sign(a: float) -> float:
    return float((a > 0) - (a < 0))


def _cbrt(a: float) -> float:
    return math.copysign(abs(a) ** (1.0 / 3.0), a)


def _sec(a: float) -> float:
    return 1.0 / math.cos(a)


def _csc(a: float) -> float:
    return 1.0 / math.sin(a)


def _cot(a: float) -> float:
    return math.cos(a) / math.sin(a)


# name -> (callable, number of arguments)
FUNCTIONS: dict[str, tuple[Callable, int]] = {
    "sin": (math.sin, 1),
    "cos": (math.cos, 1),
    "tan": (math.tan, 1),
    "asin": (math.asin, 1),
    "acos": (math.acos, 1),
    "atan": (math.atan, 1),
    "sinh": (math.sinh, 1),
    "cosh": (math.cosh, 1),
    "tanh": (math.tanh, 1),
    "sec": (_sec, 1),
    "csc": (_csc, 1),
    "cot": (_cot, 1),
    "sqrt": (math.sqrt, 1),
    "cbrt": (_cbrt, 1),
    "abs": (abs, 1),
    "log": (math.log, 1),
    "ln": (math.log, 1),
    "log10": (math.log10, 1),
    "log2": (math.log2, 1),
    "exp": (math.exp, 1),
    "floor": (math.floor, 1),
    "ceil": (math.ceil, 1),
    "sign": (_sign, 1),
    "min": (min, 2),
    "max": (max, 2),
}

CONSTANTS: dict[str, float] = {"pi": math.pi, "e": math.e, "tau": math.tau}
VARIABLE = "x"

_UNICODE_REPLACEMENTS = {
    "−": "-",  # minus sign
    "–": "-",
    "×": "*",
    "·": "*",
    "÷": "/",
    "π": "pi",
    "²": "^2",
    "³": "^3",
}

_TOKEN_RE = re.compile(
    r"""
    (?P<ws>\s+)
  | (?P<num>(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?)
  | (?P<name>[A-Za-z_][A-Za-z0-9_]*)
  | (?P<op>\*\*|[-+*/^(),])
    """,
    re.VERBOSE,
)

_PREFIX_RE = re.compile(r"^\s*(?:y|f\s*\(\s*x\s*\))\s*=")


def tokenize(text: str) -> list[tuple[str, str]]:
    tokens: list[tuple[str, str]] = []
    pos = 0
    while pos < len(text):
        m = _TOKEN_RE.match(text, pos)
        if not m:
            raise ParseError(f"Unexpected character '{text[pos]}'")
        pos = m.end()
        kind = m.lastgroup
        if kind == "ws":
            continue
        value = m.group()
        if kind == "name" and value not in FUNCTIONS and value not in CONSTANTS and value != VARIABLE:
            raise ParseError(f"Unknown name '{value}' - use x as the variable")
        tokens.append((kind, value))
    return tokens


def normalize(text: str) -> str:
    """Turn friendly input like ``y = 2x^2`` into strict syntax ``2 * x ** 2``."""
    s = text.strip()
    for old, new in _UNICODE_REPLACEMENTS.items():
        s = s.replace(old, new)
    s = s.lower()
    m = _PREFIX_RE.match(s)
    if m:
        s = s[m.end():]
    elif "=" in s:
        raise ParseError("Write the equation as  y = ...")
    s = s.strip()
    if not s:
        raise ParseError("Type an equation, e.g.  y = 0.5*x")
    if len(s) > config.MAX_EQUATION_LENGTH:
        raise ParseError("Equation is too long")

    out: list[str] = []
    prev: tuple[str, str] | None = None
    for kind, value in tokenize(s):
        if prev is not None:
            pk, pv = prev
            left_ok = pk == "num" or (pk == "name" and pv not in FUNCTIONS) or pv == ")"
            right_ok = kind in ("num", "name") or value == "("
            if left_ok and right_ok:
                out.append("*")  # implicit multiplication: 2x, 3(x+1), (x)(x)
        out.append("**" if value == "^" else value)
        prev = (kind, value)
    return " ".join(out)


def _compile(node: ast.AST) -> Callable[[float], float]:
    if isinstance(node, ast.Expression):
        return _compile(node.body)

    if isinstance(node, ast.Constant):
        value = node.value
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ParseError("Only numbers are allowed")
        c = float(value)
        return lambda x: c

    if isinstance(node, ast.Name):
        if node.id == VARIABLE:
            return lambda x: x
        if node.id in CONSTANTS:
            c = CONSTANTS[node.id]
            return lambda x: c
        raise ParseError(f"Unknown name '{node.id}'")

    if isinstance(node, ast.UnaryOp):
        operand = _compile(node.operand)
        if isinstance(node.op, ast.USub):
            return lambda x: -operand(x)
        if isinstance(node.op, ast.UAdd):
            return operand
        raise ParseError("Unsupported operator")

    if isinstance(node, ast.BinOp):
        a = _compile(node.left)
        b = _compile(node.right)
        op = node.op
        if isinstance(op, ast.Add):
            return lambda x: a(x) + b(x)
        if isinstance(op, ast.Sub):
            return lambda x: a(x) - b(x)
        if isinstance(op, ast.Mult):
            return lambda x: a(x) * b(x)
        if isinstance(op, ast.Div):
            return lambda x: a(x) / b(x)
        if isinstance(op, ast.Pow):
            return lambda x: math.pow(a(x), b(x))
        raise ParseError("Only + - * / and ^ operators are allowed")

    if isinstance(node, ast.Call):
        if not isinstance(node.func, ast.Name) or node.func.id not in FUNCTIONS:
            raise ParseError("Unknown function")
        if node.keywords:
            raise ParseError("Keyword arguments are not allowed")
        name = node.func.id
        fn, nargs = FUNCTIONS[name]
        if len(node.args) != nargs:
            plural = "s" if nargs != 1 else ""
            raise ParseError(f"{name}() takes {nargs} argument{plural}")
        args = [_compile(arg) for arg in node.args]
        if nargs == 1:
            a0 = args[0]
            return lambda x: fn(a0(x))
        a0, a1 = args
        return lambda x: fn(a0(x), a1(x))

    raise ParseError("Unsupported expression")


@dataclass(frozen=True)
class Equation:
    """A validated, callable y = f(x)."""

    source: str
    expression: str
    _fn: Callable[[float], float]

    def __call__(self, x: float) -> float:
        try:
            value = self._fn(x)
        except (ArithmeticError, ValueError, TypeError):
            return NAN
        if isinstance(value, complex):
            return NAN
        try:
            return float(value)
        except (TypeError, ValueError, OverflowError):
            return NAN

    @property
    def display(self) -> str:
        return "y = " + self.expression.replace(" ** ", "^").replace(" * ", "*").replace(" / ", "/")


def parse_equation(text: str) -> Equation:
    """Parse player input into a safe callable. Raises ParseError."""
    expr = normalize(text)
    try:
        tree = ast.parse(expr, mode="eval")
    except SyntaxError:
        raise ParseError("Invalid syntax - check brackets and operators") from None
    except (ValueError, RecursionError, MemoryError):
        raise ParseError("Equation could not be read") from None
    if sum(1 for _ in ast.walk(tree)) > config.MAX_AST_NODES:
        raise ParseError("Equation is too complex")
    fn = _compile(tree)
    return Equation(source=text.strip(), expression=expr, _fn=fn)


def try_parse(text: str) -> tuple[Equation | None, str | None]:
    try:
        return parse_equation(text), None
    except ParseError as exc:
        return None, str(exc)
