"""National inputs for the MediKids Act estimate."""


from __future__ import annotations

import os
import resource
import threading
import time
from pathlib import Path

import numpy as np

from medikids_act import assumptions as A
from medikids_act import coverage as COV

ROOT = Path(__file__).resolve().parents[1]
Y = A.YEAR


def results_dir() -> Path:
    path = Path(os.environ.get("MEDIKIDS_RESULTS", ROOT / "results"))
    path.mkdir(parents=True, exist_ok=True)
    return path


def log(message: str) -> None:
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e9  # bytes on macOS
    stamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    print(f"{stamp} {message} (peak rss {peak:.1f} GB)", flush=True)


def code_version() -> str:
    """The repository commit the run used, with a mark if the tree had uncommitted changes."""
    import subprocess

    def git(*args: str) -> str:
        done = subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True)
        return done.stdout.strip() if done.returncode == 0 else ""

    commit = git("rev-parse", "HEAD") or "unknown"
    dirty = bool(git("status", "--porcelain", "--untracked-files=no"))
    return commit + ("+uncommitted" if dirty else "")


def require_local_dataset() -> Path:
    """Stop unless the certified dataset is already on disk with the right hash.

    ``policyengine`` downloads the file (about 0.8 GB) into ``./data`` when it
    is missing. A run should never start a download that size by surprise, so
    this refuses unless ``MEDIKIDS_ALLOW_DOWNLOAD=1``.
    """
    from policyengine.provenance import dataset_materialization as dm

    spec = dm._resolve_bundle_dataset("us")
    present = spec.destination.is_file() and dm.sha256_file(spec.destination) == spec.sha256
    if not present and os.environ.get("MEDIKIDS_ALLOW_DOWNLOAD") != "1":
        raise SystemExit(
            f"The certified dataset is not at {spec.destination.resolve()} (or its hash "
            "differs). Running would download about 0.8 GB. Put the file there, or set "
            "MEDIKIDS_ALLOW_DOWNLOAD=1 to let policyengine fetch it."
        )
    return spec.destination


def guard_memory() -> None:
    """End the process if its peak memory passes ``MEDIKIDS_MAX_RSS_GB``.

    A shared machine may enforce its own ceiling on heavy runs. Stopping here
    first, with a clear message, keeps this run from tripping it.
    """
    limit = float(os.environ.get("MEDIKIDS_MAX_RSS_GB", "0"))
    if limit <= 0:
        return

    def watch() -> None:
        while True:
            peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e9
            if peak > limit:
                print(
                    f"peak memory {peak:.1f} GB passed the {limit:.1f} GB limit; stopping",
                    flush=True,
                )
                os._exit(86)
            time.sleep(1)

    threading.Thread(target=watch, daemon=True).start()


def _array(sim, name: str, period=Y, entity: str | None = "person") -> np.ndarray:
    """One value per member of ``entity`` (``None`` keeps the variable's own entity)."""
    values = sim.calculate(name, period, map_to=entity) if entity else sim.calculate(name, period)
    if hasattr(values, "decode_to_str"):
        values = values.decode_to_str()
    values = np.asarray(values)
    # Text is stored as fixed-width strings so the files load without pickle.
    return values.astype(str) if values.dtype == object else values


def read_survey_columns(dataset: str | None, person_id: np.ndarray) -> dict[str, np.ndarray]:
    """Survey coverage items from the dataset's person table, in simulation order.

    The engine has no variables for these columns, so they are read from the
    same file the simulation runs on and matched on person id.
    """
    import pandas as pd

    path = dataset or str(require_local_dataset())
    with pd.HDFStore(path, mode="r") as store:
        table = store.select("person", columns=["person_id", *COV.SURVEY_COLUMNS])
    table = table.set_index("person_id")
    if not table.index.is_unique or not np.isin(person_id, table.index).all():
        raise ValueError("the simulation's people do not match the dataset's person table")
    table = table.loc[person_id]
    return {name: table[name].to_numpy() for name in COV.SURVEY_COLUMNS}
