"""Input boundary. Replace or configure this step when the API contract arrives."""

from pathlib import Path
import subprocess
import sys


def receive(app, model, settings, mode, output, env):
    if mode == "datahub":
        subprocess.run(
            [sys.executable, "-B", str(app / "receive_data.py"), "--model", model, "--settings", str(settings)],
            stdout=output, stderr=subprocess.STDOUT, env=env, check=True,
        )
    sys.path.insert(0, str(app))
    from module import input_store, pipeline

    cfg = pipeline.load_config(model, Path(settings), False)
    return input_store.load(cfg, verify=False)["version"]
