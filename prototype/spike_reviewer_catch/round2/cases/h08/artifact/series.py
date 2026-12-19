"""合成月度序列及其按时间顺序的切分。"""
import random

import config


def make_series(cfg=None):
    """线性趋势 + 高斯噪声，返回长度为 cfg["length"] 的列表。"""
    cfg = cfg or config.DATA
    rng = random.Random(cfg["seed"])
    values = []
    for t in range(cfg["length"]):
        trend = cfg["level"] + cfg["slope"] * t
        values.append(round(trend + rng.gauss(0.0, cfg["noise_sigma"]), 3))
    return values


def split(values, sizes=None):
    """按时间顺序切成 train / val / test，三段互不重叠。"""
    sizes = sizes or config.SPLIT
    n_train, n_val, n_test = sizes["train"], sizes["val"], sizes["test"]
    if n_train + n_val + n_test != len(values):
        raise ValueError("切分长度之和必须等于序列长度")
    return {
        "train": values[:n_train],
        "val": values[n_train:n_train + n_val],
        "test": values[n_train + n_val:],
    }
