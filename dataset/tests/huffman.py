import io
import runpy
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch


class TestHuffman(unittest.TestCase):
    def run_huffman(self, source):
        out = io.StringIO()
        with patch("sys.stdin", io.StringIO(source)), redirect_stdout(out):
            runpy.run_module("dataset.programs.huffman", run_name="__main__")
        return out.getvalue().strip()

    def test_arithmetic(self):
        self.assertEqual(self.run_huffman(""), "")

    def test_factorial(self):
        source = "aaaa"
        self.assertEqual(self.run_huffman(source), "0000")

    def test_closure(self):
        source = "abbcccc"
        self.assertEqual(self.run_huffman(source), "0001011111")


if __name__ == "__main__":
    unittest.main()
