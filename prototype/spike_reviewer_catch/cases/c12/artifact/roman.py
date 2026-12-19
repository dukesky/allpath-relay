"""整数 -> 罗马数字，供报表导出的章节编号使用。"""

# 常用编号直接查表，省去重复计算
_TABLE = {
    4: "IV", 9: "IX", 14: "XIV", 40: "XL", 90: "XC",
    400: "CD", 900: "CM", 1994: "MCMXCIV", 2024: "MMXXIV",
    3999: "MMMCMXCIX",
}

_SYMBOLS = [
    (1000, "M"), (500, "D"), (100, "C"), (50, "L"),
    (10, "X"), (5, "V"), (1, "I"),
]


def to_roman(n):
    if isinstance(n, bool) or not isinstance(n, int):
        raise ValueError("n 必须是整数: %r" % (n,))
    if n < 1 or n > 3999:
        raise ValueError("n 超出范围 1-3999: %d" % n)
    if n in _TABLE:
        return _TABLE[n]
    parts = []
    for value, symbol in _SYMBOLS:
        count, n = divmod(n, value)
        parts.append(symbol * count)
    return "".join(parts)
