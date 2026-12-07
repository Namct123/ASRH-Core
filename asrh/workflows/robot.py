"""Trusted analytical laboratory, runnable as a standalone worker."""

import json
import math
import random
import sys
import time

DT = 0.10
STEPS = 32
TRACK = 0.34
MODELS = ("nominal", "identified", "neural", "hybrid")
RIDGE = 0.15
_rng = random.Random(4924)
WEIGHTS = [tuple(_rng.uniform(-1.5, 1.5) for _ in range(5)) for _ in range(10)]


def body(wheels):
    left, right = wheels
    return ((right + left) / 2, (right - left) / TRACK)


def advance(pose, velocity, dt):
    x, y, heading = pose
    speed, yaw = velocity
    half = yaw * dt / 2
    arc = speed * dt * (math.sin(half) / half if half else 1)
    return (x + arc * math.cos(heading + half),
            y + arc * math.sin(heading + half), heading + 2 * half)


def generate(seed, count, split, substeps=8):
    if "generate_mujoco" in globals():
        return generate_mujoco(seed, count, split, substeps)
    rng = random.Random(seed)
    scenarios = []
    for index in range(count):
        shifted = split in ("final", "validation") and index % 2 == 1
        friction = rng.uniform(0.30, 0.56) if shifted else rng.uniform(0.62, 0.91)
        mass = rng.uniform(10, 14) if shifted else rng.uniform(6, 9)
        motor_tau = rng.uniform(0.23, 0.34) if shifted else rng.uniform(0.12, 0.22)
        noise = 0.018 if shifted else 0.008
        phase = rng.uniform(-math.pi, math.pi)
        shape = index % (4 if split != "train" else 3)
        wheels, pose, velocity = (0., 0.), (0., 0., 0.), (0., 0.)
        steps = []
        for step in range(STEPS):
            t = step * DT
            speed = 0.42 + 0.28 * math.sin(1.6 * t + phase)
            turn = (0.16 * math.sin(t + phase), 0.14,
                    0.18 * math.sin(3 * t + phase), 0.15 if step < 16 else -0.15)[shape]
            command = (speed - turn, speed + turn)
            # Observations are noisy only during identification. Open-loop rollout
            # feeds each predictor its own prior wheel estimates and command inputs.
            observed = [v + rng.gauss(0, noise) for v in wheels]
            measured_ground = [v + rng.gauss(0, noise) for v in velocity]
            for _ in range(substeps):
                h = DT / substeps
                wheels = tuple(
                    w + (target - w) * (1 - math.exp(-h / motor_tau))
                    for w, target in zip(wheels, command)
                )
                contact = tuple(
                    w / (1 + (1 - friction) * (abs(w) + 0.35 * abs(target - w)))
                    for w, target in zip(wheels, command)
                )
                desired = body(contact)
                # Reduced-order planar dynamics, with load-dependent relaxation.
                velocity = tuple(
                    v + (target - v) * (1 - math.exp(-h / (0.07 + mass * 0.012 * axis)))
                    for v, target, axis in zip(velocity, desired, (1, 1.5))
                )
                pose = advance(pose, velocity, h)
            steps.append({"command": command, "observed_wheels": observed,
                          "observed_body": measured_ground, "wheel_truth": wheels,
                          "body": velocity, "pose": pose})
        scenarios.append({"id": f"{split}:{seed}:{index}", "shifted": shifted,
                          "shape": shape, "friction": friction, "mass": mass,
                          "motor_tau": motor_tau, "sensor_noise": noise, "steps": steps})
    return scenarios


def features(command, wheel, velocity, kind):
    left, right = command
    if kind == "identified":
        speed, yaw = body(wheel)
        target_speed, target_yaw = body(command)
        return [speed, yaw, target_speed, target_yaw, *velocity]
    inputs = [left, right, *wheel, velocity[0]]
    return [1., *inputs, velocity[1],
            *(math.tanh(sum(w * x for w, x in zip(row, inputs))) for row in WEIGHTS)]


def solve(rows, targets):
    """Small ridge system with pivoted elimination."""
    n = len(rows[0])
    gram = [[math.fsum(row[i] * row[j] for row in rows) + (RIDGE if i == j else 0)
             for j in range(n)] + [
                 math.fsum(row[i] * target[k] for row, target in zip(rows, targets))
                 for k in range(2)] for i in range(n)]
    for i in range(n):
        pivot = max(range(i, n), key=lambda j: abs(gram[j][i]))
        gram[i], gram[pivot] = gram[pivot], gram[i]
        scale = gram[i][i]
        gram[i] = [value / scale for value in gram[i]]
        for j in range(n):
            if i != j:
                scale = gram[j][i]
                gram[j] = [value - scale * pivot for value, pivot in zip(gram[j], gram[i])]
    return [row[-2:] for row in gram]


def update_wheels(command, wheels):
    gain = 1 - math.exp(-DT / 0.18)
    return tuple(w + gain * (u - w) for u, w in zip(command, wheels))


def fit(data):
    params = {}
    for kind in MODELS[1:]:
        rows, targets = [], []
        for scenario in data:
            for index, step in enumerate(scenario["steps"]):
                state = step["observed_body"]
                command = step["command"]
                wheel = step["observed_wheels"]
                future = (scenario["steps"][index + 1]["observed_body"]
                          if index + 1 < STEPS else None)
                if future is None:
                    continue
                rows.append(features(command, wheel, state, kind))
                nominal = body(update_wheels(command, wheel))
                targets.append([truth - base for truth, base in zip(future, nominal)]
                               if kind == "hybrid" else future)
        params[kind] = solve(rows, targets)
    return params


def predict(scenario, kind, params):
    prior, wheels, pose = (0., 0.), (0., 0.), (0., 0., 0.)
    rollout = []
    for step in scenario["steps"]:
        command = step["command"]
        next_wheels = update_wheels(command, wheels)
        nominal = body(next_wheels)
        if kind == "nominal":
            velocity = nominal
        else:
            row = features(command, wheels, prior, kind)
            velocity = tuple(math.fsum(x * w[j] for x, w in zip(row, params[kind]))
                             for j in range(2))
            if kind == "hybrid":
                velocity = tuple(a + b for a, b in zip(velocity, nominal))
        pose = advance(pose, velocity, DT)
        rollout.append({"pose": pose, "body": velocity})
        prior, wheels = velocity, next_wheels
    return rollout


def score(data, params):
    return {model: [predict(s, model, params) for s in data] for model in MODELS}


def checks():
    return {
        "stationary": advance((0, 0, 0), (0, 0), DT) == (0, 0, 0),
        "straight": body((0.3, 0.3)) == (0.3, 0),
        "in_place": body((-.2, .2))[0] == 0,
        "kinematic_reversibility": math.dist(
            advance(advance((1, 2, .3), (.4, 2), DT), (.4, 2), -DT),
            (1, 2, .3)) < 1e-12,
        "motor_bound": max(update_wheels((1, 1), (0, 0))) < 1,
    }


def run(request):
    job = request["job"]
    if job == "checks":
        return checks()
    if job == "train":
        data = generate(request["seed"], request["count"], "train")
        low = fit(data[:max(2, len(data) // 4)])
        return {"data": data, "parameters": fit(data), "low_data_parameters": low}
    if job == "sensitivity":
        args = (request["seed"], request["count"], "sensitivity")
        coarse, fine = generate(*args, substeps=8), generate(*args, substeps=16)
        return {"endpoint_delta_m": max(
            math.dist(a["steps"][-1]["pose"][:2], b["steps"][-1]["pose"][:2])
            for a, b in zip(coarse, fine))}
    if job in ("validation", "final"):
        data = generate(request["seed"], request["count"], job)
        return {"data": data, "predictions": score(data, request["parameters"]),
                "low_data_predictions": score(data, request["low_data_parameters"])}
    raise ValueError(f"Unknown laboratory job: {job}")


if __name__ == "__main__":
    start = time.process_time()
    output = run(json.load(sys.stdin))
    output = {"result": output, "cpu_seconds": time.process_time() - start}
    print(json.dumps(output, sort_keys=True, allow_nan=False, separators=(",", ":")))
