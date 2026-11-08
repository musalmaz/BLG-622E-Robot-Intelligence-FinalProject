"""Deney kayit sistemi: zaman damgali sinyaller, olaylar, video, tohum."""
from __future__ import annotations

import csv
import json
import platform
import subprocess
import time
from datetime import datetime
from pathlib import Path

import yaml


def _git_hash() -> str:
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"], stderr=subprocess.DEVNULL
        ).decode().strip()
    except Exception:
        return "unknown"


class RunLogger:
    """runs/<zaman>_<ad>/ altinda: config.yaml, meta.json, signals.csv,
    events.jsonl, video.mp4"""

    def __init__(self, cfg, run_dir: str | Path | None = None):
        self.cfg = cfg
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        self.dir = Path(run_dir) if run_dir else Path(cfg.log.root) / f"{stamp}_{cfg.name}"
        self.dir.mkdir(parents=True, exist_ok=True)
        with open(self.dir / "config.yaml", "w") as f:
            yaml.safe_dump(cfg.to_dict(), f, sort_keys=False)
        self._t0 = time.time()
        self._sig_f = None
        self._sig_w = None
        self._ev_f = open(self.dir / "events.jsonl", "a")
        self._video = None
        self.episode = -1
        self.write_meta()

    def write_meta(self) -> None:
        import mujoco, numpy, robosuite
        meta = {
            "seed": self.cfg.seed,
            "start_time": datetime.now().isoformat(),
            "git_hash": _git_hash(),
            "python": platform.python_version(),
            "robosuite": robosuite.__version__,
            "mujoco": mujoco.__version__,
            "numpy": numpy.__version__,
        }
        with open(self.dir / "meta.json", "w") as f:
            json.dump(meta, f, indent=2)

    # --- episode yasam dongusu ---
    def start_episode(self, episode: int, seed: int) -> None:
        self.episode = episode
        self._ep_t0 = time.time()
        self.event("episode_start", seed=seed)
        if self.cfg.log.video:
            import imageio
            self._video = imageio.get_writer(
                str(self.dir / f"video_ep{episode:03d}.mp4"), fps=self.cfg.log.video_fps
            )

    def end_episode(self, **info) -> None:
        self.event("episode_end", **info)
        if self._video is not None:
            self._video.close()
            self._video = None

    # --- kayit ---
    def signals(self, step: int, **values) -> None:
        """Bir adimin sinyallerini zaman damgasiyla yazar. Vektorler sutunlara acilir."""
        row = {"episode": self.episode, "step": step, "t": time.time() - self._t0}
        for k, v in values.items():
            if getattr(v, "ndim", 0) > 0 or isinstance(v, (list, tuple)):
                for i, x in enumerate(v):
                    row[f"{k}_{i}"] = float(x)
            else:
                row[k] = float(v)
        if self._sig_w is None:
            self._sig_f = open(self.dir / "signals.csv", "w", newline="")
            self._sig_w = csv.DictWriter(self._sig_f, fieldnames=list(row))
            self._sig_w.writeheader()
        self._sig_w.writerow(row)

    def event(self, name: str, **data) -> None:
        rec = {"t": time.time() - self._t0, "episode": self.episode, "event": name, **data}
        self._ev_f.write(json.dumps(rec, default=str) + "\n")
        self._ev_f.flush()

    def frame(self, img) -> None:
        if self._video is not None:
            self._video.append_data(img[::-1])  # robosuite goruntusu ters gelir

    def close(self) -> None:
        if self._video is not None:
            self._video.close()
        if self._sig_f:
            self._sig_f.close()
        self._ev_f.close()
