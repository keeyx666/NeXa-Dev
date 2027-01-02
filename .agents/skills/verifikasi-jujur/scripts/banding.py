#!/usr/bin/env python3
"""Bandingkan solusi dengan brute force pada input acak.
Pakai: python3 banding.py solusi.py brute.py [jumlah]
Kedua file harus punya fungsi solve(arr, k)."""
import importlib.util, random, sys

def muat(path, nama):
    spec = importlib.util.spec_from_file_location(nama, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.solve

def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    s, b = muat(sys.argv[1], "s"), muat(sys.argv[2], "b")
    n = int(sys.argv[3]) if len(sys.argv) > 3 else 5000
    random.seed(1)
    for t in range(n):
        a = [random.randint(-5, 5) for _ in range(random.randint(0, 8))]
        k = random.randint(-5, 8)
        x, y = s(a[:], k), b(a[:], k)
        if x != y:
            print(f"GAGAL di tes {t+1}: arr={a} k={k} solusi={x} benar={y}")
            sys.exit(1)
    print(f"LOLOS {n} tes")

if __name__ == "__main__":
    main()
