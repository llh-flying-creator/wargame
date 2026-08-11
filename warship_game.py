# -*- coding: utf-8 -*-
"""
双人战争对战模拟游戏（纯战船·地形城池系数专属版）
依据设计文档完整实现：地形系数 / 城池区位 / 战船体系 / 双盲战法 /
                      概率震荡 / 威望系统 / 行军军费 / 七大回合阶段
核心 slogan：依地势定城防，凭战船控水域，择战法决胜负
"""

import random
import sys

# ============================================================
# 一、游戏常量定义（地形 / 城池区位 / 战船 / 双盲战法 / 概率区间）
# ============================================================

# 地形类型
TERRAIN_PLAIN = "平原"
TERRAIN_MOUNTAIN = "山脉"
TERRAIN_RIVER = "河流"

# 地形修正系数（攻方/守方）——全部为相对 1.0 的加性偏移，统一以 1.0+偏移 计算
# 结构: terrain -> {"land_atk":, "land_def":, "ship_atk":, "ship_def":, "passable_ship":}
TERRAIN_COEF = {
    TERRAIN_PLAIN: {
        "land_atk": 0.0, "land_def": 0.0,    # 平原无地形修正
        "ship_atk": -0.2, "ship_def": -0.2,  # 战船登陆作战 -0.2
        "ship_water": False, "passable_ship": True,
    },
    TERRAIN_MOUNTAIN: {
        "land_atk": -0.3, "land_def": 0.25,  # 驻守方陆地防御+0.25，进攻方全军-0.3
        "ship_atk": 0.0, "ship_def": 0.0,
        "ship_water": False, "passable_ship": False,  # 战船无法驶入山脉
    },
    TERRAIN_RIVER: {
        "land_atk": -0.2, "land_def": -0.2,  # 陆地兵量渡河 -0.2
        "ship_atk": 0.2, "ship_def": 0.2,    # 战船水域作战 +0.2
        "ship_water": True, "passable_ship": True,
    },
}

# 城池区位类型
CITY_RIVER_MAIN = "滨河主城"          # 核心水域城池
CITY_PLAIN_SMALL = "平原小城"        # 陆地枢纽城池
CITY_FORTRESS = "靠山临河要塞小城"   # 复合型城池

# 城池区位专属系数
# 结构: city_type -> {"def_bonus":守城攻防, "extra":额外加成描述, "cap":兵量上限, "unlock":[可造战船], "base_food":, "base_gold":}
CITY_COEF = {
    CITY_RIVER_MAIN: {
        "def_bonus": 0.35,            # 守城攻防 +0.35
        "ship_water_extra": 0.10,     # 水域作战全队战船系数额外 +0.1
        "cap": 80,
        "unlock": ["light", "medium", "heavy"],  # 解锁全部三类
        "base_food": 40, "base_gold": 30,
        "prestige": 40,               # 占领威望
    },
    CITY_PLAIN_SMALL: {
        "def_bonus": 0.15,            # 守城攻防 +0.15
        "ship_water_extra": 0.0,
        "cap": 40,
        "unlock": ["light", "medium"],
        "base_food": 25, "base_gold": 20,
        "prestige": 15,
    },
    CITY_FORTRESS: {
        "def_bonus": 0.25,            # 守城攻防 +0.25
        "mountain_def_extra": 0.10,   # 山地驻守防御额外 +0.1
        "ship_branch_extra": 0.05,    # 战船支流作战系数 +0.05
        "cap": 40,
        "unlock": ["light", "medium"],
        "base_food": 25, "base_gold": 20,
        "prestige": 25,
    },
}

# 战船类型
SHIP_LIGHT = "light"    # 轻型侦察艇
SHIP_MEDIUM = "medium"  # 中型突击战船
SHIP_HEAVY = "heavy"    # 重型攻坚楼船

# 战船系数表
# 结构: ship_type -> {"name":, "cost_food":, "cost_gold":, "atk":, "def":, "water":水域适配倍率, "land":陆地登陆倍率}
SHIP_COEF = {
    SHIP_LIGHT: {
        "name": "轻型侦察艇",
        "cost_food": 30, "cost_gold": 20,
        "atk": 1.10, "def": 1.00,
        "water": 1.10,  # 全水域×1.10
        "land": 0.90,   # 平原登陆×0.90
    },
    SHIP_MEDIUM: {
        "name": "中型突击战船",
        "cost_food": 60, "cost_gold": 50,
        "atk": 1.30, "def": 1.20,
        "water": 1.15,  # 河流主干道×1.15
        "land": 0.85,   # 平原登陆×0.85
    },
    SHIP_HEAVY: {
        "name": "重型攻坚楼船",
        "cost_food": 120, "cost_gold": 100,
        "atk": 1.80, "def": 1.30,  # 水域攻击1.80，水陆攻坚2.0
        "siege_atk": 2.0,          # 水陆攻坚专用
        "water": 1.20,             # 河流主干道×1.20，支流×1.0
        "water_branch": 1.0,
        "land": 0.70,              # 所有陆地登陆×0.70
    },
}

# 战船显示名映射
SHIP_NAME = {SHIP_LIGHT: "轻型侦察艇", SHIP_MEDIUM: "中型突击战船", SHIP_HEAVY: "重型攻坚楼船"}

# 双盲战法
TACTIC_ANNIHILATE = "全歼模式"
TACTIC_FLEE = "半数逃跑模式"

# 双盲战法四组合修正系数
# 结构: (攻方战法, 守方战法) -> {"atk":攻方战法系数, "def":守方战法系数}
TACTIC_COMBO = {
    (TACTIC_ANNIHILATE, TACTIC_ANNIHILATE): {"atk": 1.05, "def": 1.05},  # 极致决战局
    (TACTIC_ANNIHILATE, TACTIC_FLEE):       {"atk": 1.10, "def": 0.95},  # 强攻拉扯局
    (TACTIC_FLEE,       TACTIC_ANNIHILATE): {"atk": 0.95, "def": 1.10},  # 佯攻死守局
    (TACTIC_FLEE,       TACTIC_FLEE):       {"atk": 1.00, "def": 1.00},  # 全员拉扯局
}

# 全歼决战模式概率表
# 结构: (比值下限, 比值上限) -> {"win_rate":强势方胜率, "keep_min":, "keep_max":胜方留存比例}
ANNIHILATE_TABLE = [
    ((0.9, 1.0),  {"win_rate": 0.55, "keep_min": 0.40, "keep_max": 0.60}),
    ((0.7, 0.9),  {"win_rate": 0.70, "keep_min": 0.50, "keep_max": 0.70}),
    ((0.4, 0.7),  {"win_rate": 0.85, "keep_min": 0.70, "keep_max": 0.85}),
    ((0.1, 0.4),  {"win_rate": 0.95, "keep_min": 0.85, "keep_max": 0.95}),
    ((0.0, 0.1),  {"win_rate": 1.00, "keep_min": 0.95, "keep_max": 0.95}),
]

# 半数逃跑模式概率表
# 结构: (比值下限, 比值上限) -> {"win_rate":, "flee_min":败方留存下限, "flee_max":败方留存上限, "loss":胜方损耗}
FLEE_TABLE = [
    ((0.9, 1.0),  {"win_rate": 0.55, "flee_min": 0.45, "flee_max": 0.55, "loss": 0.30}),
    ((0.7, 0.9),  {"win_rate": 0.70, "flee_min": 0.40, "flee_max": 0.50, "loss": 0.20}),
    ((0.4, 0.7),  {"win_rate": 0.85, "flee_min": 0.35, "flee_max": 0.45, "loss": 0.10}),
    ((0.1, 0.4),  {"win_rate": 0.95, "flee_min": 0.30, "flee_max": 0.40, "loss": 0.05}),
    ((0.0, 0.1),  {"win_rate": 1.00, "flee_min": 0.25, "flee_max": 0.35, "loss": 0.00}),
]

# 威望系数封顶
PRESTIGE_CAP = 0.35
# 每点威望对应系数（滨河主城40点→0.08，要塞25点→0.05，平原15点→0.03）
# 即 每5点威望 = 0.01 系数
PRESTIGE_PER_COEF = 0.002  # 0.01/5

# 兵量招募与维持
RECRUIT_COST_FOOD = 20
RECRUIT_COST_GOLD = 10
UPKEEP_FOOD_PER_UNIT = 2

# 城池升级
MAX_CITY_LEVEL = 3
LEVEL_COEF_BONUS = 0.05       # 每升1级区位基础系数 +0.05
LEVEL_RESOURCE_BONUS = 0.2    # 每升1级资源产出倍率 +0.2
UPGRADE_COST_GOLD = 80        # 升级金币消耗（简化为固定值）

# 浮桥
BRIDGE_COST_GOLD = 50

# 随机震荡区间
OSCILLATE_MIN = 0.85
OSCILLATE_MAX = 1.15

# 行军军费梯度（按离城回合数）
MARCH_COST = {1: 1, 2: 2, 3: 3}  # 每单位兵量金币消耗

# 赤字惩罚
DEFICIT_FOOD_PENALTY = -0.2          # 粮食赤字全队系数 -0.2
DEFICIT_CONSECUTIVE_PENALTY = -0.15  # 连续2回合赤字 -0.15
DEFICIT_RESOURCE_LOSS = 0.3          # 赤字状态下资源产出折损30%

# 破城连锁
CITY_FALLEN_EXTRA_LOSS = 0.10  # 破城后驻守军团额外损耗10%


# ============================================================
# 二、游戏实体数据结构
# ============================================================

class Warship:
    """战船：纯系数载具，无血量"""
    def __init__(self, ship_type):
        self.ship_type = ship_type
        self.coef = SHIP_COEF[ship_type]


class Corps:
    """军团：承载兵量与战船搭配的作战单位"""
    def __init__(self, owner, corps_id, troops=0, terrain=TERRAIN_PLAIN,
                 at_city=None, status="garrison"):
        self.owner = owner            # 归属玩家
        self.corps_id = corps_id      # 军团编号
        self.troops = troops          # 兵量基数
        self.warships = []            # 搭载战船列表
        self.terrain = terrain        # 当前所处地形
        self.at_city = at_city        # 驻守/攻击的城池id
        self.status = status          # garrison=驻守 / march=行军 / siege=攻城 / field=野战
        self.away_turns = 0           # 连续离城回合数（军费计时）
        self.target_city = None       # 攻城目标
        self.on_water = False         # 是否在水域作战

    def has_heavy(self):
        return any(w.ship_type == SHIP_HEAVY for w in self.warships)

    def avg_ship_coef(self, role, on_water, is_siege=False):
        """计算全队战船加权平均系数（攻击/防御）
        role: 'atk' 或 'def'
        on_water: 是否水域作战
        is_siege: 是否攻坚（楼船攻坚系数2.0）
        无战船时返回1.0"""
        if not self.warships:
            return 1.0
        total = 0.0
        for w in self.warships:
            c = w.coef
            if role == "atk":
                base = c["atk"]
                # 楼船攻坚专用
                if is_siege and w.ship_type == SHIP_HEAVY:
                    base = c.get("siege_atk", c["atk"])
            else:
                base = c["def"]
            # 水域适配倍率
            if on_water:
                water = c["water"]
                base *= water
            else:
                # 陆地登陆倍率
                base *= c["land"]
            total += base
        return total / len(self.warships)


class City:
    """城池：区位差异化，无血量，仅靠系数压制判定破城"""
    def __init__(self, city_id, city_type, owner, terrain):
        self.city_id = city_id
        self.city_type = city_type
        self.owner = owner
        self.terrain = terrain              # 城池所处地形
        self.level = 1
        self.coef = CITY_COEF[city_type]
        self.garrison = Corps(owner, f"{city_id}_gar", troops=0,
                              terrain=terrain, at_city=city_id, status="garrison")
        self.fallen = False                 # 是否被攻破（区位系数失效）

    def def_bonus_total(self):
        """守城区位攻防系数（含等级加成）"""
        if self.fallen:
            return 0.0
        base = self.coef["def_bonus"]
        level_bonus = (self.level - 1) * LEVEL_COEF_BONUS
        return base + level_bonus

    def resource_output(self):
        """本回合资源产出（粮食, 金币），含等级倍率"""
        food = self.coef["base_food"] * (1 + (self.level - 1) * LEVEL_RESOURCE_BONUS)
        gold = self.coef["base_gold"] * (1 + (self.level - 1) * LEVEL_RESOURCE_BONUS)
        return food, gold

    def can_build(self, ship_type):
        return ship_type in self.coef["unlock"]


class Player:
    """玩家状态"""
    def __init__(self, pid, name):
        self.pid = pid
        self.name = name
        self.food = 200
        self.gold = 150
        self.cities = {}          # city_id -> City
        self.corps = {}           # corps_id -> Corps（非驻城军团）
        self.prestige = 0         # 威望值
        self.prestige_coef = 0.0  # 威望全局系数（封顶0.35）
        self.deficit_food = False
        self.deficit_gold = False
        self.consecutive_deficit = 0  # 连续粮食赤字回合数
        self.turn_penalty = 0.0       # 本回合临时衰减惩罚（连续2回合赤字）
        self.tactic = None            # 本回合双盲战法选择
        self.bridges = set()          # 已搭建浮桥的地形集合（消除渡河惩罚）
        self.bridge_ids = set()       # 已搭建浮桥的区域id（展示用）
        self.pending_prestige = 0     # 本回合获得、下回合才生效的威望
        self._upgraded_this_turn = False  # 单回合单城升级限制
        self.alive = True

    def active_bridge_set(self):
        """已搭建浮桥的地形集合（用于消除渡河地形惩罚）"""
        return self.bridges

    def total_troops(self):
        total = 0
        for c in self.cities.values():
            total += c.garrison.troops
        for corps in self.corps.values():
            total += corps.troops
        return total

    def troop_cap(self):
        cap = 0
        for c in self.cities.values():
            if not c.fallen:
                cap += c.coef["cap"]
        return cap

    def alive_cities(self):
        return [c for c in self.cities.values() if not c.fallen]

    def marching_corps(self):
        return [c for c in self.corps.values() if c.status in ("march", "siege", "field")]


# ============================================================
# 三、战斗结算系统（系数叠加 / 随机震荡 / 概率判定 / 损耗）
# ============================================================

def oscillate():
    """独立随机浮动 85%~115%"""
    return random.uniform(OSCILLATE_MIN, OSCILLATE_MAX)


def calc_combat_coef(corps, role, is_defender_city=None, tactic_coef=None,
                     prestige_coef=0.0, turn_penalty=0.0, deficit_penalty=0.0,
                     is_siege=False, bridge_set=None):
    """计算综合战力系数
    综合战力系数 = 战船攻防系数 × 地形修正系数 × 城池区位系数 × 双盲战法组合系数 × 威望全局系数
    role: 'atk' 或 'def'
    bridge_set: 该玩家已搭建浮桥的地形集合（用于消除渡河惩罚）
    """
    on_water = corps.on_water
    # 1. 战船攻防系数（加权平均）
    ship_coef = corps.avg_ship_coef(role, on_water, is_siege)

    # 2. 地形修正系数
    t = TERRAIN_COEF[corps.terrain]
    if on_water:
        terrain_coef = 1.0 + t["ship_atk"] if role == "atk" else 1.0 + t["ship_def"]
    else:
        terrain_coef = 1.0 + (t["land_atk"] if role == "atk" else t["land_def"])

    # 2.1 浮桥：消除渡河地形惩罚（陆地渡河 -0.2 / 战船登陆 -0.2 等）
    if bridge_set is not None and corps.terrain in bridge_set:
        terrain_coef = 1.0
        corps.bridge_applied = True
    else:
        corps.bridge_applied = False

    # 3. 城池区位系数（守城方）
    city_coef = 1.0
    if is_defender_city is not None and is_defender_city.garrison.owner == corps.owner:
        city_coef = 1.0 + is_defender_city.def_bonus_total()
        # 3.1 城池额外加成（水域作战 / 山地驻守防御 / 支流作战）
        coef = is_defender_city.coef
        if role == "def":
            if on_water and coef.get("ship_water_extra", 0.0) > 0:
                city_coef += coef["ship_water_extra"]
            if corps.terrain == TERRAIN_MOUNTAIN and coef.get("mountain_def_extra", 0.0) > 0:
                city_coef += coef["mountain_def_extra"]
            if on_water and corps.terrain == TERRAIN_RIVER and coef.get("ship_branch_extra", 0.0) > 0:
                city_coef += coef["ship_branch_extra"]

    # 4. 双盲战法系数
    tac_coef = tactic_coef if tactic_coef is not None else 1.0

    # 5. 威望全局系数（最终乘算，1.0 + 系数）
    pres_coef = 1.0 + prestige_coef

    # 6. 临时惩罚（赤字/连续赤字）
    penalty = 1.0 + turn_penalty + deficit_penalty

    coef = ship_coef * terrain_coef * city_coef * tac_coef * pres_coef * penalty
    return max(coef, 0.01)


def resolve_battle(attacker, defender, atk_city=None, def_city=None, atk_bridge=None, def_bridge=None):
    """执行一场战斗结算
    attacker, defender: Corps
    atk_city: 攻方所属城池（若有）
    def_city: 守方所属城池（若有，用于区位系数）
    atk_bridge/def_bridge: 双方已搭建浮桥的地形集合
    返回结算结果 dict
    """
    result = {
        "attacker": attacker, "defender": defender,
        "def_city": def_city,
        "log": [],
        # 供界面展示的战力明细（零兵量兜底时保持 0）
        "atk_base": 0.0, "def_base": 0.0,
        "atk_final": 0.0, "def_final": 0.0,
    }

    # 零兵量兜底
    if attacker.troops <= 0 and defender.troops <= 0:
        result["winner"] = None
        result["log"].append("双方均无兵量，平局。")
        return result
    if attacker.troops <= 0:
        result["winner"] = "defender"
        result["log"].append("攻方零兵量，直接战败。")
        return result
    if defender.troops <= 0:
        result["winner"] = "attacker"
        result["log"].append("守方零兵量，直接战败。")
        return result

    # 攻坚判定：无重型楼船时，水陆攻坚攻城系数锁定0.3
    is_siege = (def_city is not None)
    if is_siege and not attacker.has_heavy():
        siege_lock = 0.3
        result["log"].append(f"攻方无重型楼船，攻坚攻城系数锁定 {siege_lock}，难以攻破高区位城池。")
    else:
        siege_lock = None

    # 双盲战法系数
    atk_tactic = attacker.owner.tactic or TACTIC_ANNIHILATE
    def_tactic = defender.owner.tactic or TACTIC_ANNIHILATE
    combo = TACTIC_COMBO.get((atk_tactic, def_tactic), {"atk": 1.0, "def": 1.0})
    result["log"].append(f"双盲战法揭晓 —— 攻方:{atk_tactic} 守方:{def_tactic} "
                         f"(攻系数{combo['atk']:.2f} / 守系数{combo['def']:.2f})")

    # 综合战力系数
    atk_coef = calc_combat_coef(
        attacker, "atk", is_defender_city=None,
        tactic_coef=combo["atk"],
        prestige_coef=attacker.owner.prestige_coef,
        turn_penalty=attacker.owner.turn_penalty,
        deficit_penalty=DEFICIT_FOOD_PENALTY if attacker.owner.deficit_food else 0.0,
        is_siege=is_siege,
        bridge_set=atk_bridge,
    )
    if siege_lock is not None:
        atk_coef = min(atk_coef, siege_lock)

    def_coef = calc_combat_coef(
        defender, "def", is_defender_city=def_city,
        tactic_coef=combo["def"],
        prestige_coef=defender.owner.prestige_coef,
        turn_penalty=defender.owner.turn_penalty,
        deficit_penalty=DEFICIT_FOOD_PENALTY if defender.owner.deficit_food else 0.0,
        bridge_set=def_bridge,
    )

    # 理论战力基数
    atk_base = attacker.troops * atk_coef
    def_base = defender.troops * def_coef

    # 随机震荡 85%~115%
    atk_final = atk_base * oscillate()
    def_final = def_base * oscillate()
    result["log"].append(f"攻方战力: 基数{atk_base:.1f} × 震荡 → {atk_final:.1f}")
    if attacker.bridge_applied:
        result["log"].append("  （浮桥消除渡河地形惩罚）")
    result["log"].append(f"守方战力: 基数{def_base:.1f} × 震荡 → {def_final:.1f}")
    if defender.bridge_applied:
        result["log"].append("  （浮桥消除渡河地形惩罚）")
    # 回填战力明细供界面弹窗展示
    result["atk_base"], result["def_base"] = atk_base, def_base
    result["atk_final"], result["def_final"] = atk_final, def_final

    # 战力比值 = 弱势方 / 强势方
    if atk_final >= def_final:
        strong_side = "attacker"
        strong_val, weak_val = atk_final, def_final
    else:
        strong_side = "defender"
        strong_val, weak_val = def_final, atk_final
    ratio = weak_val / strong_val if strong_val > 0 else 0.0
    ratio = min(max(ratio, 0.0), 1.0)
    result["log"].append(f"战力比值(弱/强): {ratio:.3f}  强势方: {strong_side}")

    # 选择概率表（根据攻方战法决定全歼/逃跑结算）
    if atk_tactic == TACTIC_ANNIHILATE:
        table = ANNIHILATE_TABLE
        mode = "全歼决战"
    else:
        table = FLEE_TABLE
        mode = "半数逃跑"

    # 锁定概率区间
    entry = None
    for (lo, hi), e in table:
        if lo <= ratio < hi or (hi == 1.0 and ratio == 1.0):
            entry = e
            break
    if entry is None:
        entry = table[-1][1]

    win_rate = entry["win_rate"]
    # 强势方胜率，ROLL点
    roll = random.random()
    strong_wins = roll < win_rate
    winner_side = strong_side if strong_wins else ("defender" if strong_side == "attacker" else "attacker")
    result["winner"] = winner_side
    result["log"].append(f"模式:{mode} 强势方胜率{win_rate*100:.0f}% ROLL={roll:.3f} → 胜方:{winner_side}")

    # 损耗结算
    winner = attacker if winner_side == "attacker" else defender
    loser = defender if winner_side == "attacker" else attacker

    if atk_tactic == TACTIC_ANNIHILATE:
        # 全歼：败方全军清零，胜方留存 keep_min~keep_max
        keep = random.uniform(entry["keep_min"], entry["keep_max"])
        winner.troops = int(winner.troops * keep)
        loser.troops = 0
        result["log"].append(f"全歼结算：败方{loser.corps_id}全军清零，胜方{winner.corps_id}留存{keep*100:.0f}% → {winner.troops}兵")
    else:
        # 半数逃跑：败方留存 flee_min~flee_max，胜方损耗 loss
        flee = random.uniform(entry["flee_min"], entry["flee_max"])
        loser.troops = int(loser.troops * flee)
        winner.troops = int(winner.troops * (1 - entry["loss"]))
        result["log"].append(f"逃跑结算：败方{loser.corps_id}留存{flee*100:.0f}% → {loser.troops}兵，"
                             f"胜方{winner.corps_id}损耗{entry['loss']*100:.0f}% → {winner.troops}兵")

    # 攻城破城判定（设计文档 6.6 第7步）
    # 核心规则：攻方综合总系数 > 守城方区位攻防系数 + 地形buff系数，且攻方取胜，持续交战1回合即可破城
    if is_siege and def_city is not None and winner_side == "attacker":
        # 守城方区位 + 地形基准（用于破城压制判定，不含随机震荡）
        def_city_coef_total = 1.0 + def_city.def_bonus_total()  # 区位攻防系数
        t = TERRAIN_COEF[def_city.terrain]
        def_terrain_buf = 1.0 + (t["land_def"] if def_city.terrain != TERRAIN_RIVER else t["ship_def"])
        # 城池额外加成（山地驻守防御 / 水域作战）纳入守方基准
        coef = def_city.coef
        if coef.get("ship_water_extra", 0.0) > 0:
            def_city_coef_total += coef["ship_water_extra"]
        if def_city.terrain == TERRAIN_MOUNTAIN and coef.get("mountain_def_extra", 0.0) > 0:
            def_city_coef_total += coef["mountain_def_extra"]
        if def_city.terrain == TERRAIN_RIVER and coef.get("ship_branch_extra", 0.0) > 0:
            def_city_coef_total += coef["ship_branch_extra"]
        # 攻方综合总系数（使用统一基准，不包括己方随机震荡）
        atk_total_coef = atk_coef  # 已含战船×地形×战法×威望×惩罚
        # 设计文档：攻方综合总系数 需 > 守城方(区位+地形) 才压制
        if atk_total_coef > def_city_coef_total + (def_terrain_buf - 1.0):
            result["city_fallen"] = True
            result["log"].append(
                f"★ 攻方综合系数{atk_total_coef:.3f} > 守城基准{def_city_coef_total + (def_terrain_buf-1.0):.3f}，"
                f"攻破 {def_city.city_type}（{def_city.city_id}）！")
            # 破城连锁：驻守军团额外损耗10%
            def_city.garrison.troops = int(def_city.garrison.troops * (1 - CITY_FALLEN_EXTRA_LOSS))
        else:
            result["city_fallen"] = False
            result["log"].append(
                f"○ 攻方综合系数{atk_total_coef:.3f} ≤ 守城基准{def_city_coef_total + (def_terrain_buf-1.0):.3f}，"
                f"未能破城（守方区位壁垒生效）")
    else:
        result["city_fallen"] = False

    return result


# ============================================================
# 四、经济结算系统（粮食 / 金币 / 赤字 / 行军军费梯度）
# ============================================================

def economic_phase(game, player):
    """经济结算阶段：先扣后产"""
    log = []
    # 1. 兵量维持扣粮
    total_troops = player.total_troops()
    food_upkeep = total_troops * UPKEEP_FOOD_PER_UNIT
    player.food -= food_upkeep
    log.append(f"[{player.name}] 兵量维持消耗粮食: {food_upkeep}（总兵量{total_troops}×{UPKEEP_FOOD_PER_UNIT}）")

    # 2. 行军军费扣金（仅在外军团）
    march_cost = 0
    for corps in player.marching_corps():
        turns = min(corps.away_turns, 3) if corps.away_turns > 0 else 1
        cost = corps.troops * MARCH_COST.get(turns, 3)
        march_cost += cost
        log.append(f"  军团{corps.corps_id} 离城{turns}回合 × 兵量{corps.troops} = 军费{cost}金")
    player.gold -= march_cost
    if march_cost > 0:
        log.append(f"[{player.name}] 行军军费合计消耗金币: {march_cost}")

    # 3. 赤字判定
    prev_deficit = player.deficit_food
    player.deficit_food = player.food < 0
    player.deficit_gold = player.gold < 0
    if player.deficit_food:
        player.consecutive_deficit += 1
        log.append(f"[{player.name}] ★ 粮食赤字！连续{player.consecutive_deficit}回合，本回合全队系数{DEFICIT_FOOD_PENALTY}")
    else:
        player.consecutive_deficit = 0
    if player.deficit_gold:
        log.append(f"[{player.name}] ★ 金币赤字！禁止征兵/造船/升级")

    # 4. 资源产出（赤字折损30%）
    food_gain, gold_gain = 0, 0
    for city in player.alive_cities():
        f, g = city.resource_output()
        food_gain += f
        gold_gain += g
    if player.deficit_food or player.deficit_gold:
        food_gain *= (1 - DEFICIT_RESOURCE_LOSS)
        gold_gain *= (1 - DEFICIT_RESOURCE_LOSS)
        log.append(f"[{player.name}] 赤字状态资源产出折损{int(DEFICIT_RESOURCE_LOSS*100)}%")
    player.food += food_gain
    player.gold += gold_gain
    log.append(f"[{player.name}] 城池产出: 粮食+{food_gain:.0f} 金币+{gold_gain:.0f} "
               f"→ 余额 粮{player.food:.0f}/金{player.gold:.0f}")
    return log


# ============================================================
# 五、威望值系统
# ============================================================

def gain_prestige(player, city_type):
    """占领城池获取威望（本回合仅累计到 pending，下回合收尾才生效）"""
    prestige = CITY_COEF[city_type]["prestige"]
    player.pending_prestige += prestige


def lose_prestige(player, city_type):
    """丢失城池扣除威望（即时从已生效威望与 pending 中扣除）"""
    prestige = CITY_COEF[city_type]["prestige"]
    # 优先扣 pending，再扣已生效威望
    if player.pending_prestige >= prestige:
        player.pending_prestige -= prestige
    else:
        remain = prestige - player.pending_prestige
        player.pending_prestige = 0
        player.prestige = max(0, player.prestige - remain)
    _refresh_prestige_coef(player)


def _refresh_prestige_coef(player):
    """根据已生效威望刷新全局系数（封顶0.35）"""
    player.prestige_coef = min(player.prestige * PRESTIGE_PER_COEF, PRESTIGE_CAP)


def commit_pending_prestige(player):
    """回合收尾：将本回合获得的 pending 威望转入正式生效"""
    if player.pending_prestige != 0:
        player.prestige = max(0, player.prestige + player.pending_prestige)
        player.pending_prestige = 0
        _refresh_prestige_coef(player)


# ============================================================
# 六、七大回合阶段流程
# ============================================================

class Game:
    def __init__(self):
        self.turn = 0
        self.players = {}
        self.battle_logs = []
        self.winner = None
        self._init_players()

    def _init_players(self):
        """初始化双方对称态势"""
        for pid, name in [(1, "玩家A"), (2, "玩家B")]:
            p = Player(pid, name)
            # 双方各3座区位差异化城池，点位地形系数完全对称
            p.cities[f"{pid}_river_main"] = City(f"{pid}_river_main", CITY_RIVER_MAIN, p, TERRAIN_RIVER)
            p.cities[f"{pid}_plain"] = City(f"{pid}_plain", CITY_PLAIN_SMALL, p, TERRAIN_PLAIN)
            p.cities[f"{pid}_fortress"] = City(f"{pid}_fortress", CITY_FORTRESS, p, TERRAIN_MOUNTAIN)
            # 初始驻守兵量
            p.cities[f"{pid}_river_main"].garrison.troops = 40
            p.cities[f"{pid}_plain"].garrison.troops = 20
            p.cities[f"{pid}_fortress"].garrison.troops = 20
            self.players[pid] = p

    # ---------- 6.1 回合前置判定 ----------
    def phase_pre_turn(self):
        log = []
        self.turn += 1
        log.append(f"\n{'='*60}")
        log.append(f"  第 {self.turn} 回合 · 回合前置判定")
        log.append(f"{'='*60}")
        # 终局判定：无可用城池直接判负
        for pid, p in self.players.items():
            if not p.alive_cities():
                p.alive = False
                log.append(f"{p.name} 已无可用城池，判负！")
                self.winner = 2 if pid == 1 else 1
                return log
        # 连续2回合粮食赤字 → 战前衰减惩罚 -0.15
        for pid, p in self.players.items():
            if p.consecutive_deficit >= 2:
                p.turn_penalty = DEFICIT_CONSECUTIVE_PENALTY
                log.append(f"{p.name} 连续{p.consecutive_deficit}回合粮食赤字，战前衰减惩罚 {DEFICIT_CONSECUTIVE_PENALTY}")
            else:
                p.turn_penalty = 0.0
        # 清空本回合战法（下阶段重新选择）
        for p in self.players.values():
            p.tactic = None
            p._upgraded_this_turn = False
        return log

    # ---------- 6.2 经济结算阶段 ----------
    def phase_economic(self):
        log = ["\n--- 经济结算阶段（先扣后产）---"]
        for p in self.players.values():
            log.extend(economic_phase(self, p))
        return log

    # ---------- 6.3 玩家运营阶段 ----------
    def phase_operations(self):
        log = ["\n--- 玩家运营阶段（同步并行）---"]
        for pid in (1, 2):
            p = self.players[pid]
            self._player_operations(p, log)
        return log

    def _player_operations(self, player, log):
        """CLI 交互：征兵/造船/升级/浮桥/调配"""
        # 赤字禁止征兵、造船、升级
        blocked = player.deficit_food or player.deficit_gold
        while True:
            self._show_player_status(player)
            if blocked:
                print(f"  ⚠ {player.name} 资源赤字，本回合禁止征兵/造船/升级")
            print("  可选操作: [1]征兵 [2]造船 [3]升级城池 [4]搭建浮桥 [5]调配军团 [0]结束运营")
            choice = input(f"  {player.name} 选择操作: ").strip()
            if choice == "0" or choice == "":
                break
            elif choice == "1" and not blocked:
                self._op_recruit(player, log)
            elif choice == "2" and not blocked:
                self._op_build_ship(player, log)
            elif choice == "3" and not blocked:
                self._op_upgrade_city(player, log)
            elif choice == "4":
                self._op_bridge(player, log)
            elif choice == "5":
                self._op_deploy(player, log)
            else:
                print("  无效操作或赤字限制")

    def _show_player_status(self, player):
        print(f"\n  === {player.name} 状态 ===")
        print(f"  粮食:{player.food:.0f}  金币:{player.gold:.0f}  威望:{player.prestige}({player.prestige_coef:+.2f})  "
              f"总兵量:{player.total_troops()}/{player.troop_cap()}")
        for cid, c in player.cities.items():
            status = "已沦陷" if c.fallen else f"Lv{c.level}"
            print(f"  城池 {c.city_type}({cid}) [{status}] 驻军:{c.garrison.troops} "
                  f"守城系数:+{c.def_bonus_total():.2f} 战船:{len(c.garrison.warships)}")
        for cid, corps in player.corps.items():
            print(f"  军团 {corps.corps_id} 兵量:{corps.troops} 状态:{corps.status} "
                  f"离城:{corps.away_turns}回合 战船:{len(corps.warships)}")

    def _op_recruit(self, player, log):
        cap = player.troop_cap()
        cur = player.total_troops()
        avail = cap - cur
        if avail <= 0:
            print("  兵量已达上限"); return
        print(f"  可征兵量: {avail}（单兵消耗 粮{RECRUIT_COST_FOOD}+金{RECRUIT_COST_GOLD}）")
        try:
            n = int(input(f"  征兵数量: ").strip())
        except ValueError:
            return
        n = max(0, min(n, avail))
        cost_food = n * RECRUIT_COST_FOOD
        cost_gold = n * RECRUIT_COST_GOLD
        if player.food < cost_food or player.gold < cost_gold:
            print("  资源不足"); return
        # 选择驻入城池
        cids = [cid for cid, c in player.cities.items() if not c.fallen]
        print(f"  驻入城池: {cids}")
        cid = input("  选择城池id: ").strip()
        if cid not in cids:
            print("  无效城池"); return
        player.food -= cost_food
        player.gold -= cost_gold
        player.cities[cid].garrison.troops += n
        log.append(f"[{player.name}] 征兵 {n} → {cid}（耗粮{cost_food}/金{cost_gold}）")

    def _op_build_ship(self, player, log):
        cids = [cid for cid, c in player.cities.items() if not c.fallen]
        print(f"  可造船城池: {cids}")
        cid = input("  选择城池id: ").strip()
        if cid not in player.cities or player.cities[cid].fallen:
            print("  无效城池"); return
        city = player.cities[cid]
        print("  战船: [1]轻型侦察艇(粮30/金20) [2]中型突击战船(粮60/金50) [3]重型攻坚楼船(粮120/金100,仅主城)")
        ch = input("  选择: ").strip()
        smap = {"1": SHIP_LIGHT, "2": SHIP_MEDIUM, "3": SHIP_HEAVY}
        if ch not in smap:
            return
        st = smap[ch]
        if not city.can_build(st):
            print("  该城池无权建造此战船"); return
        c = SHIP_COEF[st]
        if player.food < c["cost_food"] or player.gold < c["cost_gold"]:
            print("  资源不足"); return
        player.food -= c["cost_food"]
        player.gold -= c["cost_gold"]
        city.garrison.warships.append(Warship(st))
        log.append(f"[{player.name}] {city.city_type} 建造 {SHIP_NAME[st]}（耗粮{c['cost_food']}/金{c['cost_gold']}）")

    def _op_upgrade_city(self, player, log):
        # 设计文档：单回合单城仅升1级
        if getattr(player, "_upgraded_this_turn", False):
            print("  本回合已升级过城池，单回合单城仅限1次"); return
        cids = [cid for cid, c in player.cities.items() if not c.fallen and c.level < MAX_CITY_LEVEL]
        if not cids:
            print("  无可升级城池"); return
        print(f"  可升级城池: {cids}（每级+{LEVEL_COEF_BONUS}区位系数/+{int(LEVEL_RESOURCE_BONUS*100)}%产出，耗金{UPGRADE_COST_GOLD}）")
        cid = input("  选择城池id: ").strip()
        if cid not in cids:
            print("  无效"); return
        if player.gold < UPGRADE_COST_GOLD:
            print("  金币不足"); return
        player.gold -= UPGRADE_COST_GOLD
        player.cities[cid].level += 1
        player._upgraded_this_turn = True
        log.append(f"[{player.name}] 升级 {cid} → Lv{player.cities[cid].level}")

    def _op_bridge(self, player, log):
        print(f"  搭建浮桥消耗金币 {BRIDGE_COST_GOLD}，消除渡河地形惩罚")
        if player.gold < BRIDGE_COST_GOLD:
            print("  金币不足"); return
        print(f"  可选河流地形: [1]主河(river_main) [2]支流(river_branch)")
        rid = input("  河流区域id(如 river_main): ").strip()
        if not rid:
            return
        # 浮桥以河流地形标识登记，战斗时用于消除该地形渡河惩罚
        bridge_terrain = TERRAIN_RIVER
        player.gold -= BRIDGE_COST_GOLD
        player.bridges.add(bridge_terrain)
        player.bridge_ids.add(rid)
        log.append(f"[{player.name}] 搭建浮桥 {rid}（渡河地形惩罚已消除）")

    def _op_deploy(self, player, log):
        """调配：从城池分兵组建行军军团"""
        cids = [cid for cid, c in player.cities.items() if not c.fallen and c.garrison.troops > 0]
        if not cids:
            print("  无可调配城池"); return
        print(f"  可调配城池: {cids}")
        cid = input("  来源城池id: ").strip()
        if cid not in player.cities or player.cities[cid].fallen:
            print("  无效"); return
        src = player.cities[cid]
        try:
            n = int(input(f"  分出兵量(最多{src.garrison.troops}): ").strip())
        except ValueError:
            return
        n = max(0, min(n, src.garrison.troops))
        if n <= 0:
            return
        # 选择目标地形
        print(f"  目标地形: [1]平原 [2]河流 [3]山脉(战船禁行)")
        tc = input("  选择: ").strip()
        tmap = {"1": TERRAIN_PLAIN, "2": TERRAIN_RIVER, "3": TERRAIN_MOUNTAIN}
        if tc not in tmap:
            return
        terrain = tmap[tc]
        # 山脉战船禁行：进入山脉时战船无法通行，强制不携带战船
        mountain_block_ships = (terrain == TERRAIN_MOUNTAIN)
        if mountain_block_ships and src.garrison.warships:
            print("  ⚠ 山脉战船禁行，将不带战船进入山脉")
        # 创建新军团
        cid_new = f"{player.pid}_corps_{len(player.corps)+1}"
        corps = Corps(player, cid_new, troops=n, terrain=terrain, status="march")
        corps.away_turns = 1
        corps.on_water = (terrain == TERRAIN_RIVER)
        # 战船调配（简化：可携带部分战船；山脉禁行时不携带）
        if src.garrison.warships and not mountain_block_ships:
            print(f"  城池现有战船 {len(src.garrison.warships)} 艘，输入携带数量:")
            try:
                ns = int(input("  携带战船数: ").strip())
            except ValueError:
                ns = 0
            ns = max(0, min(ns, len(src.garrison.warships)))
            for _ in range(ns):
                corps.warships.append(src.garrison.warships.pop())
        elif mountain_block_ships:
            pass  # 战船留在城池
        src.garrison.troops -= n
        player.corps[cid_new] = corps
        log.append(f"[{player.name}] 从 {cid} 分兵 {n} 组建 {cid_new}（地形{terrain}，携带战船{len(corps.warships)}）")

    # ---------- 6.4 行军部署阶段 ----------
    def phase_march_deploy(self):
        log = ["\n--- 行军部署阶段 ---"]
        for pid in (1, 2):
            p = self.players[pid]
            self._player_deploy(p, log)
        return log

    def _player_deploy(self, player, log):
        cids = list(player.corps.keys())
        if not cids:
            log.append(f"[{player.name}] 无在外军团可部署")
            return
        for cid in cids:
            corps = player.corps[cid]
            print(f"\n  军团 {cid} 兵量:{corps.troops} 战船:{len(corps.warships)} 当前地形:{corps.terrain}")
            print("  部署: [1]野战推进 [2]攻城 [3]回城驻守 [4]原地待命")
            ch = input(f"  {player.name} 选择: ").strip()
            if ch == "1":
                corps.status = "field"
                corps.away_turns += 1
                log.append(f"[{player.name}] {cid} 野战推进（离城{corps.away_turns}回合）")
            elif ch == "2":
                # 选择敌方城池
                enemy = self.players[2 if player.pid == 1 else 1]
                targets = [t for t, c in enemy.cities.items() if not c.fallen]
                if not targets:
                    print("  无可攻城池"); continue
                print(f"  可攻城池: {targets}")
                tid = input("  选择目标: ").strip()
                if tid not in targets:
                    continue
                # 攻城需集结在敌方城池接壤平原
                corps.terrain = TERRAIN_PLAIN
                corps.on_water = False
                corps.status = "siege"
                corps.target_city = tid
                corps.away_turns += 1
                log.append(f"[{player.name}] {cid} 攻城 → {tid}")
            elif ch == "3":
                # 回城驻守
                own = [t for t, c in player.cities.items() if not c.fallen]
                print(f"  可回城池: {own}")
                tid = input("  选择城池: ").strip()
                if tid in own:
                    city = player.cities[tid]
                    city.garrison.troops += corps.troops
                    city.garrison.warships.extend(corps.warships)
                    del player.corps[cid]
                    log.append(f"[{player.name}] {cid} 回城驻守 {tid}，清零离城计时")
            else:
                corps.away_turns += 1
                log.append(f"[{player.name}] {cid} 原地待命（离城{corps.away_turns}回合）")

    # ---------- 6.5 双盲战法选择阶段 ----------
    def phase_tactic_select(self):
        log = ["\n--- 双盲战法选择阶段（互不可见）---"]
        for pid in (1, 2):
            p = self.players[pid]
            print(f"\n  {p.name} 请选择本回合战法（对方不可见）:")
            print("  [1]全歼模式（激进攻坚·破城决胜，败方全军清零）")
            print("  [2]半数逃跑模式（稳健拉扯·保存主力，败方留存残兵）")
            ch = input(f"  {p.name} 选择: ").strip()
            p.tactic = TACTIC_ANNIHILATE if ch == "1" else TACTIC_FLEE
            # 简化隐私：清屏避免对方看到
            print("\n" * 3)
        log.append("双方战法已锁定，将于战斗结算阶段揭晓")
        return log

    # ---------- 6.6 战斗结算阶段 ----------
    def phase_combat(self):
        log = ["\n--- 战斗结算阶段 ---"]
        # 设计文档 6.6 第1步：军费计时刷新（结算开始前先刷新军团离城计时）
        for p in self.players.values():
            for corps in p.corps.values():
                if corps.status in ("march", "field", "siege"):
                    corps.away_turns = max(corps.away_turns, 1)

        # 揭晓双方战法
        for pid in (1, 2):
            p = self.players[pid]
            log.append(f"{p.name} 战法: {p.tactic}")

        # 多战场独立结算：攻城战 + 野战
        battles = []
        # 攻城战
        for atk_pid in (1, 2):
            atk = self.players[atk_pid]
            def_player = self.players[2 if atk_pid == 1 else 1]
            for cid, corps in list(atk.corps.items()):
                if corps.status == "siege" and corps.target_city:
                    def_city = def_player.cities.get(corps.target_city)
                    if def_city and not def_city.fallen:
                        defender = def_city.garrison
                        battles.append(("siege", corps, defender, def_city, atk, def_player))
        # 野战：双方field军团在同一地形遭遇
        a_fields = [c for c in self.players[1].corps.values() if c.status == "field"]
        b_fields = [c for c in self.players[2].corps.values() if c.status == "field"]
        for ac in a_fields:
            for bc in b_fields:
                if ac.terrain == bc.terrain:
                    battles.append(("field", ac, bc, None, self.players[1], self.players[2]))

        if not battles:
            log.append("本回合无交战")
        for kind, atk, def_, city, atk_p, def_p in battles:
            log.append(f"\n▶ {'攻城战' if kind=='siege' else '野战'}: {atk.corps_id}(攻,{atk_p.name}) vs {def_.corps_id}(守,{def_p.name})")
            result = resolve_battle(atk, def_, atk_city=None, def_city=city,
                                    atk_bridge=atk_p.active_bridge_set(),
                                    def_bridge=def_p.active_bridge_set())
            log.extend(result["log"])
            # 城池沦陷处理
            if result.get("city_fallen") and city:
                log.append(f"  ★ {city.city_type}({city.city_id}) 沦陷！{def_p.name} 区位系数永久失效")
                city.fallen = True
                city.owner = atk_p
                lose_prestige(def_p, city.city_type)
                gain_prestige(atk_p, city.city_type)
                log.append(f"  威望变动: {atk_p.name}+{CITY_COEF[city.city_type]['prestige']}(下回合生效) "
                           f"{def_p.name}-{CITY_COEF[city.city_type]['prestige']}(→{def_p.prestige_coef:+.2f})")
                # 占领军团切换驻城状态，清零行军计时
                atk.status = "garrison"
                atk.away_turns = 0
                atk.at_city = city.city_id
                city.garrison = atk
                if atk.corps_id in atk_p.corps:
                    del atk_p.corps[atk.corps_id]
        return log

    # ---------- 6.7 回合收尾判定 ----------
    def phase_end_turn(self):
        log = ["\n--- 回合收尾判定 ---"]
        # 终局校验：三座城池全部沦陷
        for pid, p in self.players.items():
            fallen_count = sum(1 for c in p.cities.values() if c.fallen)
            if fallen_count == len(p.cities):
                p.alive = False
                p.prestige = 0
                p.prestige_coef = 0.0
                p.pending_prestige = 0
                winner = 2 if pid == 1 else 1
                self.winner = winner
                log.append(f"★ {p.name} 三座城池全部沦陷，{self.players[winner].name} 获胜！")
                return log
        # 威望延迟生效：本回合获得的 pending 威望在此收尾转入正式生效
        for p in self.players.values():
            if p.pending_prestige != 0:
                commit_pending_prestige(p)
                log.append(f"[{p.name}] 威望正式生效: {p.prestige}（系数{p.prestige_coef:+.2f}）")
        # 状态重置：临时惩罚清零，威望系数保留
        for p in self.players.values():
            p.turn_penalty = 0.0
            p.tactic = None
        log.append("临时地形buff/回合惩罚/战法系数已清零，永久威望系数保留")
        return log

    # ---------- 主循环 ----------
    def run(self):
        print("="*60)
        print("  双人战争对战模拟游戏（纯战船·地形城池系数专属版）")
        print("  slogan：依地势定城防，凭战船控水域，择战法决胜负")
        print("="*60)
        while self.winner is None:
            # 6.1 前置判定
            for line in self.phase_pre_turn():
                print(line)
            if self.winner:
                break
            # 6.2 经济结算
            for line in self.phase_economic():
                print(line)
            # 6.3 运营阶段
            for line in self.phase_operations():
                print(line)
            # 6.4 行军部署
            for line in self.phase_march_deploy():
                print(line)
            # 6.5 双盲战法
            for line in self.phase_tactic_select():
                print(line)
            # 6.6 战斗结算
            for line in self.phase_combat():
                print(line)
            # 6.7 回合收尾
            for line in self.phase_end_turn():
                print(line)
        print("\n" + "="*60)
        print(f"  对局结束！胜者：{self.players[self.winner].name}")
        print("="*60)


# ============================================================
# 七、入口（默认启动图形化界面，--cli 切换命令行模式）
# ============================================================
if __name__ == "__main__":
    import sys
    if "--cli" in sys.argv:
        Game().run()
    else:
        from warship_game_gui import GUIGame
        GUIGame().run()
