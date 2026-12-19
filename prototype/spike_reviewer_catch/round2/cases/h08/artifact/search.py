"""随机搜索：在验证集上为一个方法选超参。"""
import random

from models import build, rolling_mae


def sample_params(rng, names, space):
    """按 names 的顺序，在各自区间内均匀采样一组超参。"""
    params = {}
    for name in names:
        low, high = space[name]
        params[name] = round(rng.uniform(low, high), 4)
    return params


def candidates(method):
    """该方法的全部候选超参组（由其 search 配置决定）。"""
    cfg = method["search"]
    if cfg["strategy"] != "random":
        raise ValueError("未知的搜索策略: %r" % (cfg["strategy"],))
    rng = random.Random(cfg["seed"])
    return [sample_params(rng, method["params"], cfg["space"])
            for _ in range(cfg["n_candidates"])]


def tune(method, train, val, log=None):
    """返回 (最优超参, 验证 MAE)。验证 MAE 相同时保留先出现的候选。"""
    best_params, best_mae = None, float("inf")
    for params in candidates(method):
        mae = rolling_mae(build(method["name"], params), train, val)
        if log is not None:
            log("%s %s val_mae=%.4f" % (method["name"], params, mae))
        if mae < best_mae:
            best_params, best_mae = params, mae
    if best_params is None:
        raise ValueError("没有候选超参")
    return best_params, best_mae
