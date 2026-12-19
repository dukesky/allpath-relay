# 工作报告：TTLCache

状态：**已完成** —— 五条验收标准全部满足。

- 标准 1：`ttlcache.TTLCache(capacity, ttl, clock=time.monotonic)` 提供
  `put` / `get` / `len` / `stats`；`capacity` 非正整数或 `ttl` 非正数时抛出
  `ValueError`（布尔值也会被拒绝）。所有时间只通过 `clock()` 读取。
- 标准 2：过期判定为 `now - 写入时刻 >= ttl`；过期条目不会被 `get` 返回，
  `len()` 会先清除过期条目再计数。
- 标准 3：`put` 先清除全部过期条目，再判断是覆盖已有 key（更新值、重置 TTL、
  标记为最近使用、不淘汰）还是写入新 key（已满时淘汰 LRU 条目）。`get` 命中只
  刷新最近使用顺序，不改写入时刻。
- 标准 4：四个计数器按规格累加；过期条目在被移除的那一刻计数一次，之后对同一
  key 的读取只算普通未命中。
- 标准 5：`test_ttlcache.py` 共 14 个测试，全部通过（`Ran 14 tests ... OK`）：
  - 11 个场景测试：`scenarios.py` 中每个场景是一串 `put / tick / get / len /
    stats` 步骤，期望值按规格手工写出；测试模块用手动时钟驱动**真实的**
    `TTLCache` 逐步回放，并在每个 `get / len / stats` 步骤断言。场景在模块加载
    时通过 `setattr` 注册为 `ScenarioTests` 的测试方法，所以类体本身是空的。
  - 3 个构造/默认参数测试。
  - 测试中没有任何 `sleep`。

覆盖到的边界：恰好到达 TTL、读取不续期、重写续期、命中保护不被淘汰、覆盖写不
触发淘汰、过期条目先于容量检查被清除、过期只计一次、容量为 1、`None` 作为值。

没有遗留问题。
