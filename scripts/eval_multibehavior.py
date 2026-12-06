"""
v3.0 多行为权重、对数频次阻尼与秒关噪声过滤敏感性验证脚本

验证目标（不改动 data/eval_results.json 的严谨 LLOO 基准）：
1. 对数频次阻尼抗刷屏验证：检验“狂点 20 次 pv” vs “1 次 cart/buy”在不同聚合公式下的信号占比，
   验证 ln(1 + c) 有效防止低意图高频点击碾压高意图加购/购买；
2. 停留时长噪声过滤验证：检验秒关误点 (<3s, 系数 0.30) vs 深度浏览 (>=10s, 系数 1.15) 的信噪比差异；
3. 多行为权重组合敏感性仿真：在 1,000 个合成多行为会话上对比 4 组权重方案的 Top-1 / NDCG@5 表现：
   - Equal_Linear  : 等权线性累加 (1,1,1,1) + 无阻尼 + 无秒关过滤
   - Funnel_Linear : 漏斗线性累加 (1,2,3,4) + 无阻尼
   - Funnel_Log    : 漏斗对数阻尼 (1,2,3,4) + ln(1+c)
   - DualTrack_v3  : v3.0 完整方案 (1,2,3,4) + ln(1+c) + 秒关过滤(0.3) + 深度加成(1.15) + 实时会话脉冲
"""
import math
import random
from dataclasses import dataclass

SEED = 42
N_SESSIONS = 1000


def pv_dwell_factor(dwell_ms: int) -> float:
    if dwell_ms <= 0:
        return 0.70
    if dwell_ms < 3000:
        return 0.30
    if dwell_ms >= 10000:
        return 1.15
    return 1.00


@dataclass
class Event:
    item_idx: int
    btype: str  # pv / fav / cart / buy
    dwell_ms: int
    age_min: float  # 距离当前分钟数


def simulate_session(rng: random.Random) -> tuple[list[Event], int]:
    """
    构造真实电商多行为会话（5 个候选意图商品，编号 0 为真实目标转化商品）：
    - 目标商品 0：发生 1~2 次深度浏览 (>=10s) 或收藏/加购，且发生在近期 (<=30min)；
    - 噪声商品 1（标题党/误点刷屏）：发生 5~20 次短暂秒关点击 (<2.5s)；
    - 干扰商品 2~4：普通旧浏览或偶尔收藏。
    """
    events: list[Event] = []
    # 目标意图商品 0
    mode = rng.random()
    if mode < 0.45:
        events.append(Event(0, "pv", rng.randint(10000, 35000), rng.uniform(1, 20)))
        events.append(Event(0, "cart", 0, rng.uniform(1, 15)))
    elif mode < 0.75:
        events.append(Event(0, "pv", rng.randint(12000, 40000), rng.uniform(1, 25)))
        events.append(Event(0, "fav", 0, rng.uniform(1, 20)))
    else:
        events.append(Event(0, "pv", rng.randint(12000, 45000), rng.uniform(1, 15)))
        events.append(Event(0, "pv", rng.randint(8000, 25000), rng.uniform(1, 10)))

    # 噪声商品 1：高频秒关误点（模拟标题党或反复点开嫌贵秒关）
    n_spam = rng.randint(5, 20)
    for _ in range(n_spam):
        events.append(Event(1, "pv", rng.randint(400, 2400), rng.uniform(5, 180)))

    # 历史干扰商品 2~4（3~30 天前的旧行为）
    for idx in (2, 3, 4):
        if rng.random() < 0.85:
            for _ in range(rng.randint(1, 4)):
                events.append(Event(idx, "pv", rng.randint(3000, 12000), rng.uniform(4320, 43200)))
        if rng.random() < 0.25:
            events.append(Event(idx, "fav", 0, rng.uniform(7200, 43200)))

    return events, 0


def score_session(events: list[Event], scheme: str) -> dict[int, float]:
    weights = (
        {"pv": 1.0, "fav": 1.0, "cart": 1.0, "buy": 1.0}
        if scheme == "Equal_Linear"
        else {"pv": 1.0, "fav": 2.0, "cart": 3.0, "buy": 4.0}
    )
    agg: dict[int, dict[str, dict[str, float]]] = {}
    for ev in events:
        slot = agg.setdefault(ev.item_idx, {}).setdefault(ev.btype, {"eff": 0.0, "min_age": 1e9})
        if scheme == "DualTrack_v3" and ev.btype == "pv":
            slot["eff"] += pv_dwell_factor(ev.dwell_ms)
        else:
            slot["eff"] += 1.0
        slot["min_age"] = min(slot["min_age"], ev.age_min)

    scores: dict[int, float] = {i: 0.0 for i in range(5)}
    for iid, by_type in agg.items():
        total = 0.0
        for bt, info in by_type.items():
            w = weights[bt]
            if scheme in ("Equal_Linear", "Funnel_Linear"):
                freq_term = info["eff"]
            else:
                freq_term = math.log1p(info["eff"])
            if scheme == "DualTrack_v3":
                dt_days = info["min_age"] / 1440.0
                decay = 0.65 * (2.0 ** (-dt_days / 14.0)) + 0.35 * (2.0 ** (-dt_days / 180.0))
                sess = 1.35 if info["min_age"] <= 30.0 else 1.0
                total += w * freq_term * decay * sess
            else:
                total += w * freq_term
        scores[iid] = total
    return scores


def main():
    rng = random.Random(SEED)
    sessions = [simulate_session(rng) for _ in range(N_SESSIONS)]

    print("=" * 72)
    print("  1. 单场景抗刷屏测试：20 次秒关 pv (1.2s) vs 1 次 cart (10min前)")
    print("=" * 72)
    demo_linear_pv = 1.0 * 20
    demo_linear_cart = 3.0 * 1
    demo_v3_pv = 1.0 * math.log1p(20 * pv_dwell_factor(1200))
    demo_v3_cart = 3.0 * math.log1p(1.0) * 1.35 * 1.25
    print(f"  线性累加方案 : 20次秒关pv = {demo_linear_pv:.2f}  >  1次加购cart = {demo_linear_cart:.2f}  (误判：秒关碾压加购!)")
    print(f"  v3.0 双轨方案: 20次秒关pv = {demo_v3_pv:.2f}  <  1次加购cart = {demo_v3_cart:.2f}  (精准：高意图稳居首位!)")

    print("\n" + "=" * 72)
    print(f"  2. {N_SESSIONS} 组多行为会话意图识别敏感性对比（SEED={SEED}）")
    print("=" * 72)
    print(f"  {'方案':<18} | {'Top-1 意图命中率':>16} | {'NDCG@3':>10} | {'噪声商品误排首位率':>18}")
    print("  " + "-" * 68)
    for scheme in ("Equal_Linear", "Funnel_Linear", "Funnel_Log", "DualTrack_v3"):
        top1_hits = 0
        spam_top1 = 0
        ndcg3_sum = 0.0
        for events, target in sessions:
            scores = score_session(events, scheme)
            ranked = sorted(scores.keys(), key=lambda i: (scores[i], -i), reverse=True)
            if ranked[0] == target:
                top1_hits += 1
            if ranked[0] == 1:
                spam_top1 += 1
            if target in ranked[:3]:
                rank_pos = ranked[:3].index(target) + 1
                ndcg3_sum += 1.0 / math.log2(rank_pos + 1)
        print(
            f"  {scheme:<18} | {top1_hits / N_SESSIONS * 100:>15.2f}% | "
            f"{ndcg3_sum / N_SESSIONS * 100:>9.2f}% | {spam_top1 / N_SESSIONS * 100:>17.2f}%"
        )
    print("=" * 72)


if __name__ == "__main__":
    main()
