"""Results must not depend on Python's per-process hash seed (set iteration order).

Ties in typo repair, abbreviation resolution and function voting used to break differently from run to run.
This runs the parser in subprocesses with different PYTHONHASHSEED values and requires identical output.
"""
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = r"""
import json, sys
sys.path.insert(0, sys.argv[1])
from inference.titles import parse_title
titles = ["Engring Manger", "Sr Anlyst", "CSO & CRO", "Tuotr", "Byer", "Hd of Peopel", "Mngr - Data & AI",
          "Lecutrer", "Registered Nrse", "Plant Oeprator", "Senir Associate, Legal", "Assocaite, Market Risk"]
out = []
for t in titles:
    p = parse_title(t, "Professional Services" if "AI" in t else "Banking", None, True)
    out.append([t, p.text, p.rank, p.func, sorted(p.tokens)])
print(json.dumps(out))
"""


def test_parse_is_identical_across_hash_seeds():
    results = []
    for seed in ("1", "2", "3"):
        env = dict(os.environ, PYTHONHASHSEED=seed, PYTHONIOENCODING="utf-8")
        r = subprocess.run([sys.executable, "-c", SCRIPT, ROOT], capture_output=True,
                           text=True, env=env, check=True)
        results.append(json.loads(r.stdout))
    assert results[0] == results[1] == results[2]
