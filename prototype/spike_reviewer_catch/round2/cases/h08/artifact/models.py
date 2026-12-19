"""手写的指数平滑模型（仅标准库）。

两个模型都以“一步向前滚动预测”的方式评估：模型先在历史段上递推状态，
然后在评估段上逐点预测下一个值、记录误差，再用真实值更新状态。
"""


def _check_unit(name, value, allow_one=True):
    upper_ok = value <= 1.0 if allow_one else value < 1.0
    if not (0.0 < value and upper_ok):
        raise ValueError("%s 超出范围: %r" % (name, value))


class Holt:
    """Holt 线性趋势法：水平 l 与趋势 b。"""

    name = "holt"

    def __init__(self, alpha, beta):
        _check_unit("alpha", alpha)
        _check_unit("beta", beta)
        self.alpha = alpha
        self.beta = beta
        self.level = None
        self.trend = None

    def _damp(self):
        return 1.0

    def start(self, first, second):
        self.level = second
        self.trend = second - first

    def forecast(self):
        return self.level + self._damp() * self.trend

    def update(self, actual):
        prev_level = self.level
        phi = self._damp()
        self.level = self.alpha * actual + (1.0 - self.alpha) * (prev_level + phi * self.trend)
        self.trend = self.beta * (self.level - prev_level) + (1.0 - self.beta) * phi * self.trend


class DampedHolt(Holt):
    """阻尼趋势 Holt：趋势项每一步乘以 phi (0 < phi <= 1)。phi = 1 时退化为 Holt。"""

    name = "damped_holt"

    def __init__(self, alpha, beta, phi):
        super().__init__(alpha, beta)
        _check_unit("phi", phi)
        self.phi = phi

    def _damp(self):
        return self.phi


MODEL_CLASSES = {"holt": Holt, "damped_holt": DampedHolt}


def build(name, params):
    return MODEL_CLASSES[name](**params)


def rolling_mae(model, history, target):
    """在 history 上递推状态后，对 target 做一步向前滚动预测，返回 MAE。"""
    if len(history) < 2:
        raise ValueError("历史段至少需要两个点")
    if not target:
        raise ValueError("评估段不能为空")
    model.start(history[0], history[1])
    for actual in history[2:]:
        model.update(actual)
    total = 0.0
    for actual in target:
        total += abs(actual - model.forecast())
        model.update(actual)
    return total / len(target)
