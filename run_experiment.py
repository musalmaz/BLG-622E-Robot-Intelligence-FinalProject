#!/usr/bin/env python
"""Tek komutla deney: python run_experiment.py [--config yol] [anahtar=deger ...]

Ornek: python run_experiment.py configs/default.yaml ablation.recovery_on=false seed=3
"""
import argparse

from thinobj.config import load_config
from thinobj.experiments.runner import run


def main():
    p = argparse.ArgumentParser()
    p.add_argument("config", nargs="?", default="configs/default.yaml")
    p.add_argument("overrides", nargs="*", help="anahtar=deger (ornek: ablation.perception=stereo)")
    a = p.parse_args()
    cfg = load_config(a.config, a.overrides)
    logger = run(cfg)
    print(f"Log directory: {logger.dir}")


if __name__ == "__main__":
    main()
