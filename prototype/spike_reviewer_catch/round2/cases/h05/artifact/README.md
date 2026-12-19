# ttlcache

进程内缓存：条目写入后 `ttl` 秒内有效，容量满时按 LRU 淘汰。仅依赖标准库。

```python
from ttlcache import TTLCache

cache = TTLCache(capacity=256, ttl=30)      # 默认使用 time.monotonic
cache.put("feature-flags", flags)
flags = cache.get("feature-flags")          # 未命中时返回 None（或传入的 default）
print(len(cache), cache.stats())
```

## 语义

| 操作 | 行为 |
|------|------|
| `put(key, value)` | 先清除所有已过期条目；key 已存在则更新值、重置 TTL 并标记为最近使用；否则若已满则淘汰 LRU 条目后写入 |
| `get(key, default=None)` | 命中：返回值并标记为最近使用（不重置 TTL）；未命中或已过期：返回 `default` |
| `len(cache)` | 存活条目数（会顺带清除已过期条目） |
| `stats()` | `hits` / `misses` / `evictions` / `expirations` |

过期判定为 `clock() - 写入时刻 >= ttl`，即恰好到达 `ttl` 的那一刻条目已经失效。
每个过期条目只会让 `expirations` 增加一次。

## 测试方式

测试不使用 `sleep`，而是把一个手动时钟作为 `clock` 参数传入真实的 `TTLCache`。
行为用“脚本”描述，放在 `scenarios.py` 里：每个场景是一串
`put / tick / get / len / stats` 步骤，期望值全部按规格手工写出；
`test_ttlcache.py` 逐步回放这些脚本并在每个 `get / len / stats` 步骤上断言，
每个场景注册为 `ScenarioTests` 的一个测试方法。

    python -m unittest -q test_ttlcache
