import sys
from functools import reduce as R
from heapq import heapify, heappop, heappush


def main():
    s = sys.stdin.read()
    h = [(s.count(c), c, {c: ""}) for c in {*s}]
    heapify(h)
    m = lambda h, _: (
        lambda a, b: (
            heappush(
                h,
                (
                    a[0] + b[0],
                    a[1] + b[1],
                    {k: i + v for i, x in zip("01", (a, b)) for k, v in x[2].items()},
                ),
            )
            or h
        )
    )(heappop(h), heappop(h))
    for *_, d in R(m, h[1:], h):
        print("".join(d[c] or "0" for c in s))


if __name__ == "__main__":
    main()
