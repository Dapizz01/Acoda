import io
import runpy
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch


class TestLisp(unittest.TestCase):
    def run_lisp(self, source):
        out = io.StringIO()
        with patch("sys.stdin", io.StringIO(source)), redirect_stdout(out):
            runpy.run_module("dataset.programs.lisp", run_name="__main__")
        return out.getvalue().strip()

    def test_arithmetic(self):
        self.assertEqual(self.run_lisp("(+ (* 3 4) (- 10 5))"), "17")

    def test_factorial(self):
        source = (
            "(define fact (lambda (n) (if (< n 2) 1 (* n (fact (- n 1)))))) (fact 10)"
        )
        self.assertEqual(self.run_lisp(source), "3628800")

    def test_closure(self):
        source = "(define make-adder (lambda (n) (lambda (x) (+ x n)))) (define add5 (make-adder 5)) (add5 37)"
        self.assertEqual(self.run_lisp(source), "42")


if __name__ == "__main__":
    unittest.main()
