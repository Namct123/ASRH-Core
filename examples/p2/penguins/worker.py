"""Materialize one raw observational outcome per source CSV row."""

import csv
import json
from pathlib import Path
import sys


def evaluate(data, setup):
    group, outcome = setup["group_column"], setup["value_column"]
    missing = set(setup["missing"])
    with data.open(newline="", encoding="utf-8-sig") as stream:
        rows = csv.DictReader(stream)
        if rows.fieldnames is None or not {group, outcome} <= set(rows.fieldnames):
            raise ValueError("Missing frozen grouping or measurement column")
        values = [[index, row[group], None if row[outcome] in missing else int(row[outcome])]
                  for index, row in enumerate(rows, 1)]
    return {"primary": values}


if __name__ == "__main__":
    stage, data, *args = sys.argv[1:]
    path = Path(data)
    if stage == "prepare" and not args:
        output = json.loads(path.read_bytes())
    elif stage == "evaluate" and len(args) == 1:
        output = evaluate(path, json.loads(Path(args[0]).read_bytes()))
    else:
        raise ValueError("Expected prepare SETUP or evaluate OBSERVATIONS STATE")
    print(json.dumps(output, sort_keys=True, separators=(",", ":")))
