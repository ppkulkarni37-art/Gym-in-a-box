"""MuJoCo / LeRobot: create the ALOHA sim env, run 100 random steps headless, save a frame."""

import numpy as np
from PIL import Image

STEPS = 100


def test_aloha_random_rollout(artifacts_dir, detail):
    import mujoco
    from lerobot.envs.factory import make_env, make_env_config

    cfg = make_env_config("aloha", task="AlohaInsertion-v0")  # MuJoCo bimanual arm, camera + joints
    envs = make_env(cfg, n_envs=1)
    vec = next(iter(next(iter(envs.values())).values()))  # {suite: {task_id: VectorEnv}}
    try:
        obs, _ = vec.reset(seed=0)
        rng = np.random.default_rng(0)
        # The action space is unbounded; use small random joint targets so the sim stays stable.
        shape = vec.action_space.shape
        for _ in range(STEPS):
            action = rng.uniform(-0.3, 0.3, size=shape).astype(np.float32)
            obs, _reward, _terminated, _truncated, _ = vec.step(action)

        frame = obs["pixels"]["top"][0] if "pixels" in obs else obs["observation.images.top"][0]
    finally:
        vec.close()

    assert frame.ndim == 3 and frame.shape[2] == 3, f"unexpected frame shape {frame.shape}"
    assert frame.std() > 1.0, "frame looks blank"
    path = artifacts_dir / "aloha_frame.png"
    Image.fromarray(frame).save(path)
    detail(
        f"mujoco {mujoco.__version__}, {STEPS} steps, frame {frame.shape[1]}x{frame.shape[0]} -> {path.relative_to(artifacts_dir.parents[1])}"
    )
