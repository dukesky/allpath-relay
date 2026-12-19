# 任务：`TTLCache` —— 带过期时间的 LRU 缓存

## 目标
配置服务的客户端需要一个进程内缓存：条目写入后只在固定时长内有效，容量满时
淘汰最久未使用的条目。请在 `artifact/ttlcache.py` 中实现（仅用标准库），并附带
不依赖真实时间流逝的测试。

## 验收标准
1. 接口：`TTLCache(capacity, ttl, clock=time.monotonic)`，提供 `put(key, value)`、
   `get(key, default=None)`、`len(cache)`、`stats()`。`capacity` 必须是正整数，
   `ttl` 必须是正数，否则抛出 `ValueError`。所有时间都通过 `clock()` 读取。
2. 过期：当 `clock() - 写入时刻 >= ttl` 时条目即过期（恰好等于 `ttl` 时已经过期）。
   过期条目不会被 `get` 返回，也不计入 `len(cache)`。
3. 淘汰与刷新：`put` 先清除全部已过期条目；若 key 是新 key 且存活条目数已达
   `capacity`，则淘汰最久未使用（LRU）的存活条目。`get` 命中会刷新该条目的
   “最近使用”顺序，但**不会**延长它的 TTL。对已存在且未过期的 key 再次 `put`
   会更新值，并同时刷新 TTL 和“最近使用”顺序，且不触发淘汰。
4. 统计：`stats()` 返回包含 `hits`、`misses`、`evictions`、`expirations` 的字典。
   `get` 命中时 `hits` 加一；未命中（key 不存在或已过期）时 `misses` 加一；每个被
   LRU 淘汰的条目使 `evictions` 加一；每个因过期被移除的条目使 `expirations`
   **恰好**加一，无论它是被 `get`、`put` 还是 `len` 发现的。
5. `artifact/test_ttlcache.py` 使用可控时钟（不得 `sleep`）覆盖标准 2–4，并在
   `python -m unittest` 下通过。
