import math
import unittest

from game.math_parser import ParseError, parse_equation, try_parse


class TestParserAccepts(unittest.TestCase):
    EXAMPLES = {
        "y = 2*x + 3": lambda x: 2 * x + 3,
        "y = -0.5*x**2 + 3*x": lambda x: -0.5 * x ** 2 + 3 * x,
        "y = 3*sin(x)": lambda x: 3 * math.sin(x),
        "y = 2*cos(x)": lambda x: 2 * math.cos(x),
        "y = abs(x - 4)": lambda x: abs(x - 4),
        "y = sqrt(x)": lambda x: math.sqrt(x),
        "y = log(x + 1)": lambda x: math.log(x + 1),
        "y = exp(x/3)": lambda x: math.exp(x / 3),
        "y = x**3/10": lambda x: x ** 3 / 10,
        "y = tan(x)": lambda x: math.tan(x),
        "y = pi*x + e": lambda x: math.pi * x + math.e,
        "f(x) = x^2": lambda x: x ** 2,
        "x^2 - 2x": lambda x: x ** 2 - 2 * x,
        "2(x+1)": lambda x: 2 * (x + 1),
        "Y = 3X": lambda x: 3 * x,
        "-x^2": lambda x: -(x ** 2),
        "2^-1*x": lambda x: 0.5 * x,
        "1.5e2*x": lambda x: 150 * x,
        "max(x, 2) + min(x, 1)": lambda x: max(x, 2) + min(x, 1),
        "y = 0.5·x − π": lambda x: 0.5 * x - math.pi,
    }

    def test_examples(self):
        for text, expected in self.EXAMPLES.items():
            eq = parse_equation(text)
            for x in (0.5, 1.0, 2.0, 3.7):
                self.assertAlmostEqual(eq(x), expected(x), places=9, msg=text)

    def test_power_is_right_associative(self):
        self.assertAlmostEqual(parse_equation("2^3^2")(0), 512.0)


class TestParserRejects(unittest.TestCase):
    MALICIOUS = [
        "__import__('os').system('ls')",
        "x.__class__",
        "open('file')",
        "lambda: 1",
        "[1, 2]",
        "x if x else 1",
        "1; 2",
        "eval('1')",
        "y = os",
        "x == 1",
        "x % 2",
        "x // 2",
        "a = 1",
        "sin(x, 2)",
        "sin()",
        "'abc'",
        "x & 1",
        "(1, 2)",
        "{1: 2}",
        "",
        "   ",
        "y =",
        "2 +",
        "(x",
        "x" * 200,
    ]

    def test_rejected(self):
        for text in self.MALICIOUS:
            eq, err = try_parse(text)
            self.assertIsNone(eq, msg=text)
            self.assertTrue(err, msg=text)

    def test_complexity_limit(self):
        with self.assertRaises(ParseError):
            parse_equation("+".join(["x"] * 79))


class TestSafeEvaluation(unittest.TestCase):
    def test_division_by_zero_is_nan(self):
        self.assertTrue(math.isnan(parse_equation("1/x")(0.0)))

    def test_domain_errors_are_nan(self):
        self.assertTrue(math.isnan(parse_equation("sqrt(x)")(-1.0)))
        self.assertTrue(math.isnan(parse_equation("log(x)")(0.0)))
        self.assertTrue(math.isnan(parse_equation("log(x)")(-3.0)))
        self.assertTrue(math.isnan(parse_equation("(-8)^(1/3)")(1.0)))
        self.assertTrue(math.isnan(parse_equation("asin(x)")(5.0)))

    def test_overflow_is_not_a_crash(self):
        v = parse_equation("exp(x)")(100000.0)
        self.assertFalse(math.isfinite(v))
        v = parse_equation("10^10^10")(1.0)
        self.assertFalse(math.isfinite(v))
        v = parse_equation("x^1000")(1e10)
        self.assertFalse(math.isfinite(v))

    def test_cube_root_helper(self):
        self.assertAlmostEqual(parse_equation("cbrt(x)")(-8.0), -2.0)


if __name__ == "__main__":
    unittest.main()
