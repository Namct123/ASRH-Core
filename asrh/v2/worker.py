"""Pure deterministic virtual workers. No access to the controller database."""
import json
import sys
import sqlite3
from contextlib import closing, contextmanager


def simulate(request, partial=False):
    if request["worker"] == "identity":
        return [request["seed"]]
    c, dt, steps = request["c"], request["dt"], request["steps"]
    rows = request.get("rows") or [[0, 1.0, 0.0]]
    _, x, v = rows[-1]

    def slope(a, b):
        return b, -4 * a - c * b

    for i in range(len(rows), (steps // 2 if partial else steps) + 1):
        a, b = slope(x, v)
        d, e = slope(x + dt*a/2, v + dt*b/2)
        f, g = slope(x + dt*d/2, v + dt*e/2)
        h, k = slope(x + dt*f, v + dt*g)
        x += dt*(a+2*d+2*f+h)/6
        v += dt*(b+2*e+2*g+k)/6
        rows.append([i, x, v])
    return rows


@contextmanager
def execution_guard(path):
    """Job-local OS lock, released even if the controller or worker is killed."""
    with closing(sqlite3.connect(path, timeout=0)) as db:
        db.execute("BEGIN IMMEDIATE")
        yield db


def arm(path, attempt):
    # A delayed process may start after recovery. It must match this token.
    with execution_guard(path) as db:
        db.execute("CREATE TABLE IF NOT EXISTS active(attempt TEXT)")
        db.execute("DELETE FROM active")
        if attempt:
            db.execute("INSERT INTO active VALUES(?)", (attempt,))
        db.commit()


def main():
    if len(sys.argv) == 1:
        print(json.dumps(simulate(json.load(sys.stdin)), allow_nan=False))
        return
    path, attempt, *custom = sys.argv[1:]
    with execution_guard(path) as db:
        if db.execute("SELECT attempt FROM active").fetchone() != (attempt,):
            raise SystemExit(2)
        if custom:
            import hashlib
            from pathlib import Path
            source, expected = custom
            code = Path(source).read_bytes()
            if hashlib.sha256(code).hexdigest() != expected:
                raise SystemExit(3)
            sys.argv = ["worker.py"]
            import types
            module = types.ModuleType("__main__")
            module.__file__ = "worker.py"
            sys.modules["__main__"] = module
            exec(compile(code, "worker.py", "exec", dont_inherit=True), module.__dict__)
        else:
            print(json.dumps(simulate(json.load(sys.stdin)), allow_nan=False), flush=True)


if __name__ == "__main__":
    main()
