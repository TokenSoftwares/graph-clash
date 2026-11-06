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


_CHAR_HINTS = {
    "=": "Only one '=' is allowed - write  y = ...",
    "<": "Comparisons (< >) aren't allowed - just write the curve, e.g.  y = 0.5*x",
    ">": "Comparisons (< >) aren't allowed - just write the curve, e.g.  y = 0.5*x",
    "[": "Use round brackets ( ) instead of [ ]",
    "]": "Use round brackets ( ) instead of [ ]",
    "{": "Use round brackets ( ) instead of { }",
    "}": "Use round brackets ( ) instead of { }",
    "%": "'%' isn't supported - use / for division",
    "!": "Factorials (!) aren't supported",
    "|": "Use abs(...) instead of |...|",
}
_FUNCS_LONGEST_FIRST = sorted(FUNCTIONS, key=len, reverse=True)
_ATOMS_LONGEST_FIRST = sorted([VARIABLE, *CONSTANTS], key=len, reverse=True)


def _split_atoms(name: str) -> list | None:
    """'xpi' -> ['x', 'pi'];  None if the name isn't made only of x / constants."""
    out, i = [], 0
    while i < len(name):
        for atom in _ATOMS_LONGEST_FIRST:
            if name.startswith(atom, i):
                out.append(atom)
                i += len(atom)
                break
        else:
            return None
    return out


def suggest_for_name(name: str) -> str:
    """A friendly error for an unknown word, with a likely fix when there is one."""
    for fn in _FUNCS_LONGEST_FIRST:
        if name.startswith(fn) and len(name) > len(fn):
            rest = name[len(fn):]
            return f"Functions need brackets - did you mean  {fn}({rest}) ?"
    atoms = _split_atoms(name.rstrip("0123456789"))
    digits = name[len(name.rstrip("0123456789")):]
    if atoms and digits:
        base = "*".join(atoms)
        return f"'{name}' isn't valid - did you mean  {base}^{digits}  or  {digits}*{base} ?"
    if atoms and len(atoms) > 1:
        return f"Use * between terms - did you mean  {'*'.join(atoms)} ?"
    if len(name) == 1:
        return f"Only x can be used as the variable (found '{name}')"
    return f"Unknown name '{name}' - functions are listed under ? help"


def tokenize(text: str) -> list[tuple[str, str]]:
    tokens: list[tuple[str, str]] = []
    pos = 0
    prev_end = -1
    while pos < len(text):
        m = _TOKEN_RE.match(text, pos)
        if not m:
            ch = text[pos]
            raise ParseError(_CHAR_HINTS.get(ch, f"Unexpected character '{ch}'"))
        start, pos = m.start(), m.end()
        kind = m.lastgroup
        if kind == "ws":
            continue
        value = m.group()
        if kind == "name" and value not in FUNCTIONS and value not in CONSTANTS and value != VARIABLE:
            raise ParseError(suggest_for_name(value))
        if kind == "num" and tokens and tokens[-1][0] == "num" and prev_end == start:
            raise ParseError(f"'{tokens[-1][1]}{value}' is not a valid number")
        tokens.append((kind, value))
        prev_end = pos
    return tokens


def _check_structure(tokens: list) -> None:
    """Catch common mistakes early so the player gets a specific message."""
    depth = 0
    for i, (kind, value) in enumerate(tokens):
        nxt = tokens[i + 1] if i + 1 < len(tokens) else None
        if kind == "name" and value in FUNCTIONS and (nxt is None or nxt[1] != "("):
            raise ParseError(f"{value} needs brackets, e.g.  {value}(x)")
        if value == "(":
            depth += 1
            if nxt is not None and nxt[1] == ")":
                raise ParseError("Empty brackets ( ) - put something inside")
        elif value == ")":
            depth -= 1
            if depth < 0:
                raise ParseError("There's a ')' without a matching '('")
    if depth > 0:
        raise ParseError(f"Missing {depth} closing bracket{'s' if depth > 1 else ''} ')'")
    first, last = tokens[0][1], tokens[-1][1]
    if first in ("*", "/", "^", "**", ",", ")"):
        raise ParseError(f"The equation can't start with '{first}'")
    if last in ("+", "-", "*", "/", "^", "**", ",", "("):
        raise ParseError(f"The equation can't end with '{last}' - something is missing")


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

    tokens = tokenize(s)
    _check_structure(tokens)
    out: list[str] = []
    prev: tuple[str, str] | None = None
    for kind, value in tokens:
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
