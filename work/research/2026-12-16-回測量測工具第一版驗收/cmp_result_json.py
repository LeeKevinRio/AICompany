"""Compare two result.json files leaf by leaf (numbers: relative 1e-9)."""
import json, math, sys

def load(p):
    return json.loads(open(p, encoding="utf-8").read())

new, old = load(sys.argv[1]), load(sys.argv[2])
skip = set(sys.argv[3:])  # top-level keys to skip
stats = {"leaves": 0, "exact": 0, "close": 0}
missing, extra, diffs = [], [], []

def num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)

def walk(a, b, path):
    if isinstance(b, dict) and isinstance(a, dict):
        for k in b:
            if k not in a:
                missing.append(path + [k]); continue
            walk(a[k], b[k], path + [k])
        for k in a:
            if k not in b:
                extra.append(path + [k])
        return
    if isinstance(b, list) and isinstance(a, list):
        if len(a) != len(b):
            diffs.append((path, f"len {len(a)} vs {len(b)}")); return
        for i, (x, y) in enumerate(zip(a, b)):
            walk(x, y, path + [i])
        return
    stats["leaves"] += 1
    if num(a) and num(b):
        if (math.isnan(a) and math.isnan(b)) or a == b:
            stats["exact"] += 1
        elif math.isclose(a, b, rel_tol=1e-9, abs_tol=0.0):
            stats["close"] += 1
        else:
            diffs.append((path, a, b))
    elif a == b:
        stats["exact"] += 1
    else:
        diffs.append((path, a, b))

for k in old:
    if k in skip: continue
    if k not in new: missing.append([k]); continue
    walk(new[k], old[k], [k])
for k in new:
    if k not in old and k not in skip: extra.append([k])
print("leaves", stats)
print("missing_in_new", len(missing)); [print("  ", "/".join(map(str, m))) for m in missing]
print("extra_in_new", len(extra)); [print("  ", "/".join(map(str, m))) for m in extra]
print("diffs", len(diffs)); [print("  ", "/".join(map(str, d[0])), *[repr(x)[:120] for x in d[1:]]) for d in diffs[:80]]
