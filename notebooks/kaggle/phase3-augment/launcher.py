"""Phase 3 run 3 launcher: program-rewrite continued training, then FinQA dev evaluation.

Code not yet in the pinned commit (augmentation.py, train_phase.py, eval_beams.py) comes from
the private dataset finevidence-run3-src. Training and evaluation run as separate processes
so evaluation starts with an empty GPU (run 2 ran out of memory evaluating after training).
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

COMMIT = "855086b4ca3fbed9cb0cdb5da6d5d2c0bc99e460"
REPO = Path("/kaggle/working/finevidence")
os.environ["PYTORCH_CUDA_ALLOC_CONF"] = "expandable_segments:True"

src = sorted(Path("/kaggle/input").rglob("train_phase.py"))[0].parent
subprocess.run(
    ["git", "clone", "-q", "https://github.com/divyanshi-sachan/finevidence.git", str(REPO)],
    check=True,
)
subprocess.run(["git", "checkout", "-q", COMMIT], cwd=REPO, check=True)
shutil.copy(src / "augmentation.py", REPO / "src/finevidence/generation/augmentation.py")
subprocess.run(
    [sys.executable, "-m", "pip", "install", "-q", "-e", f"{REPO}[model,research,dataset,qlora]"],
    check=True,
)
subprocess.run([sys.executable, str(src / "train_phase.py")], cwd=REPO, check=True)
env = {
    **os.environ,
    "FINEVIDENCE_ADAPTER": "/kaggle/working/run3/adapter",
    "FINEVIDENCE_EVAL_OUT": "/kaggle/working/run3/eval",
}
subprocess.run([sys.executable, str(src / "eval_beams.py")], cwd=REPO, env=env, check=True)
