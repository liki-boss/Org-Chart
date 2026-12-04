"""Company split by a hash of the company id, so it is stable across runs: fit 40% | calibrate 25% | test 35%."""
import hashlib


def split_of(cid):
    h = int(hashlib.md5(cid.encode()).hexdigest(), 16) % 100
    return "fit" if h < 40 else ("calib" if h < 65 else "test")
