"""Standalone source fragment for the optional MuJoCo differential-drive plant."""

# These stdlib imports are repeated so linters can inspect this source fragment.
import math
import random


def generate_mujoco(seed, count, split, substeps):
    import mujoco

    dt, steps, radius, track = .1, 32, .055, .34
    rng = random.Random(seed)
    scenarios = []
    for index in range(count):
        shifted = split in ("validation", "final") and index % 2 == 1
        friction = rng.uniform(.30, .56) if shifted else rng.uniform(.62, .91)
        mass = rng.uniform(10, 14) if shifted else rng.uniform(6, 9)
        motor_tau = rng.uniform(.23, .34) if shifted else rng.uniform(.12, .22)
        noise = .018 if shifted else .008
        phase = rng.uniform(-math.pi, math.pi)
        shape = index % (3 if split == "train" else 4)
        physics_steps = 8 * substeps
        xml = f"""<mujoco model="asrh_ddmr">
          <compiler angle="degree"/>
          <option timestep="{dt / physics_steps}" integrator="implicitfast" />
          <worldbody>
            <geom name="floor" type="plane" size="8 8 .2" friction="{friction} .01 .001"/>
            <body name="chassis" pos="0 0 .091">
              <freejoint/>
              <geom type="box" size=".16 .12 .025" mass="{mass}"
                    contype="0" conaffinity="0"/>
              <geom name="rear_caster" type="sphere" size=".021" pos="-.15 0 -.068"
                    mass=".05" priority="1" friction=".025 .001 .001"/>
              <geom name="front_caster" type="sphere" size=".021" pos=".15 0 -.068"
                    mass=".05" priority="1" friction=".025 .001 .001"/>
              <body pos="0 {track / 2} -.035">
                <joint name="left" type="hinge" axis="0 1 0" damping=".005" armature=".03"/>
                <geom type="cylinder" size="{radius} .016" euler="90 0 0"
                      mass=".18" priority="1" friction="{friction} .01 .001"/>
              </body>
              <body pos="0 {-track / 2} -.035">
                <joint name="right" type="hinge" axis="0 1 0" damping=".005" armature=".03"/>
                <geom type="cylinder" size="{radius} .016" euler="90 0 0"
                      mass=".18" priority="1" friction="{friction} .01 .001"/>
              </body>
            </body>
          </worldbody>
          <actuator>
            <motor joint="left" ctrllimited="true" ctrlrange="-2 2"/>
            <motor joint="right" ctrllimited="true" ctrlrange="-2 2"/>
          </actuator>
        </mujoco>"""
        model = mujoco.MjModel.from_xml_string(xml)
        data = mujoco.MjData(model)
        for _ in range(10 * physics_steps):
            mujoco.mj_step(model, data)
        wheel_indices = [model.jnt_dofadr[model.joint(name).id] for name in ("left", "right")]
        runs = []

        def state():
            x, y, _, qw, qx, qy, qz = map(float, data.qpos[:7])
            heading = math.atan2(2 * (qw * qz + qx * qy), 1 - 2 * (qy * qy + qz * qz))
            forward = float(data.qvel[0]) * math.cos(heading) + float(data.qvel[1]) * math.sin(heading)
            world_yaw = sum(float(data.xmat[1][i + 6]) * float(data.qvel[3 + i])
                            for i in range(3))
            return (x, y, heading), (forward, world_yaw)

        initial_pose = state()[0]
        for step in range(steps):
            t = step * dt
            speed = .42 + .28 * math.sin(1.6 * t + phase)
            turn = (.16 * math.sin(t + phase), .14, .18 * math.sin(3 * t + phase),
                    .15 if step < 16 else -.15)[shape]
            command = (speed - turn, speed + turn)
            measured_wheels = [float(data.qvel[i]) * radius + rng.gauss(0, noise)
                               for i in wheel_indices]
            measured_body = [v + rng.gauss(0, noise) for v in state()[1]]
            for _ in range(physics_steps):
                for side, wheel in enumerate(wheel_indices):
                    torque = (.06 / motor_tau) * (command[side] / radius - data.qvel[wheel])
                    data.ctrl[side] = max(-2., min(2., torque))
                mujoco.mj_step(model, data)
            pose, velocity = state()
            dx, dy = pose[0] - initial_pose[0], pose[1] - initial_pose[1]
            angle = initial_pose[2]
            relative = (dx * math.cos(angle) + dy * math.sin(angle),
                        dy * math.cos(angle) - dx * math.sin(angle),
                        math.remainder(pose[2] - angle, 2 * math.pi))
            runs.append({"command": command, "observed_wheels": measured_wheels,
                         "observed_body": measured_body,
                         "wheel_truth": tuple(float(data.qvel[i]) * radius for i in wheel_indices),
                         "body": velocity, "pose": relative})
        scenarios.append({"id": f"{split}:{seed}:{index}", "shifted": shifted, "shape": shape,
                          "friction": friction, "mass": mass, "motor_tau": motor_tau,
                          "sensor_noise": noise, "steps": runs})
    return scenarios
