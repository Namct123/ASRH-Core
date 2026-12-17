"""Pure deterministic virtual workers. No access to the controller database."""
import json
import sys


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


if __name__ == "__main__":
    print(json.dumps(simulate(json.load(sys.stdin)), allow_nan=False))
