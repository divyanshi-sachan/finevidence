"""Phase 3 run 5 launcher: DPO training, then FinQA dev evaluation in a separate process.

New code (preference.py, release.py, train_dpo.py, eval_beams.py) comes from the private dataset
finevidence-run5-src; the sampled pairs from finevidence-run5-pairs.
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

COMMIT = "855086b4ca3fbed9cb0cdb5da6d5d2c0bc99e460"
REPO = Path("/kaggle/working/finevidence")
os.environ["PYTORCH_CUDA_ALLOC_CONF"] = "expandable_segments:True"

src = sorted(Path("/kaggle/input").rglob("train_dpo.py"))[0].parent
subprocess.run(
    ["git", "clone", "-q", "https://github.com/divyanshi-sachan/finevidence.git", str(REPO)],
    check=True,
)
subprocess.run(["git", "checkout", "-q", COMMIT], cwd=REPO, check=True)
for name in ("preference.py", "release.py"):
    shutil.copy(src / name, REPO / "src/finevidence/generation" / name)
subprocess.run(
    [sys.executable, "-m", "pip", "install", "-q", "-e", f"{REPO}[model,research,dataset,qlora]"],
    check=True,
)
subprocess.run([sys.executable, str(src / "train_dpo.py")], cwd=REPO, check=True)
env = {
    **os.environ,
    "FINEVIDENCE_ADAPTER": "/kaggle/working/run5/adapter",
    "FINEVIDENCE_EVAL_OUT": "/kaggle/working/run5/eval",
}
subprocess.run([sys.executable, str(src / "eval_beams.py")], cwd=REPO, env=env, check=True)
