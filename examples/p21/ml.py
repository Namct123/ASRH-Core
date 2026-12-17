"""Synthetic ML. Training and test points are disjoint within a draw."""
import json
import random
import sys

case = json.load(sys.stdin)
rng = random.Random(case["seed"])


def draw():
    y = rng.randrange(2)
    return rng.gauss(2*y-1, 1), y


train = [draw() for _ in range(case["input"]["train"])]
test = [draw() for _ in range(case["input"]["test"])]
groups = [[x for x, label in train if label == k] for k in range(2)]
centers = [sum(group)/len(group) for group in groups]
majority = int(len(groups[1]) > len(groups[0]))
rows = [[y, majority, min(range(2), key=lambda k: abs(x-centers[k]))] for x,y in test]


def error(col):
    return sum(row[0] != row[col] for row in rows)/len(rows)


print(json.dumps(dict(id=case["id"], metric="error", unit="fraction",
                      baseline=error(1), candidate=error(2), raw=rows)))
