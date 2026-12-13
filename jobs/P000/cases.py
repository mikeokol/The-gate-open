def cases(rng):
    xs = [0, 1, -3, 10**12] + [rng.randrange(-10**9, 10**9) for _ in range(20)]
    return [{"name": f"double_{i}", "req": "1", "call": {"module": "double", "function": "double", "args": [x]},
             "expect": 2 * x} for i, x in enumerate(xs)]
