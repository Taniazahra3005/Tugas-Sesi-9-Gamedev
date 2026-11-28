"""
SURVIVAL GAME - NPC DECISION MAKING
===================================
Implementasi mandiri (tanpa library AI) untuk 4 pendekatan:
  1. Decision Tree
  2. Behaviour Tree
  3. Fuzzy Logic
  4. Markov System

Cara pakai:
    python survival_npc.py                      # simulasi 100 episode, bandingkan 4 NPC
    python survival_npc.py --verbose --agent fuzzy --seed 3   # lihat log 1 episode
    python survival_npc.py --episodes 500
"""

import argparse
import random
from dataclasses import dataclass
from enum import Enum


# =============================================================================
# 1. DUNIA GAME (WORLD) & AKSI
# =============================================================================
class Action(Enum):
    FIGHT = "Melawan musuh"
    FLEE = "Kabur"
    EAT = "Makan"
    REST = "Istirahat"
    GATHER_FOOD = "Cari makanan"
    GATHER_MATERIAL = "Kumpulkan material"
    IDLE = "Berjaga/Diam"


@dataclass
class Enemy:
    hp: float
    strength: float
    distance: float


class World:
    """Simulasi sederhana lingkungan survival. Satu tick = satu keputusan NPC."""

    def __init__(self, seed=None):
        self.rng = random.Random(seed)
        self.health = 100.0
        self.hunger = 20.0      # 0 = kenyang, 100 = kelaparan
        self.stamina = 100.0
        self.food = 2
        self.materials = 2
        self.enemy = None
        self.tick = 0
        self.kills = 0
        self.damage_taken = 0.0

    # ---- persepsi: data yang boleh dilihat NPC -------------------------------
    def perceive(self):
        e = self.enemy
        return {
            "health": self.health,
            "hunger": self.hunger,
            "stamina": self.stamina,
            "food": self.food,
            "materials": self.materials,
            "enemy_present": e is not None,
            "enemy_distance": e.distance if e else 999.0,
            "enemy_hp": e.hp if e else 0.0,
            "enemy_strength": e.strength if e else 0.0,
        }

    def _hurt(self, amount):
        self.health -= amount
        self.damage_taken += amount

    # ---- eksekusi aksi -------------------------------------------------------
    def step(self, action):
        r = self.rng
        self.tick += 1
        e = self.enemy

        if action == Action.EAT:
            if self.food > 0:
                self.food -= 1
                self.hunger = max(0, self.hunger - 40)
                self.health = min(100, self.health + 5)
        elif action == Action.REST:
            self.stamina = min(100, self.stamina + 30)
            self.health = min(100, self.health + 4)
        elif action == Action.GATHER_FOOD:
            self.stamina -= 8
            if r.random() < 0.7:
                self.food += r.randint(1, 2)
        elif action == Action.GATHER_MATERIAL:
            self.stamina -= 8
            self.materials += r.randint(1, 2)
        elif action == Action.FIGHT and e:
            self.stamina -= 12
            dmg = 20 + r.uniform(-4, 4)
            if self.materials > 0:           # pakai material sebagai senjata
                self.materials -= 1
                dmg += 12
            if self.stamina < 15:            # terlalu lelah = serangan lemah
                dmg *= 0.5
            e.hp -= dmg
            if e.hp <= 0:
                self.kills += 1
                self.food += 1               # loot
                self.enemy = None
            else:
                self._hurt(e.strength * r.uniform(0.5, 1.0))
        elif action == Action.FLEE and e:
            self.stamina -= 10
            chance = 0.9 if self.stamina > 15 else 0.4
            if r.random() < chance:
                e.distance += 18
                if e.distance > 40:
                    self.enemy = None
            else:
                self._hurt(e.strength * 0.5)

        # ---- dinamika dunia tiap tick ----
        self.hunger = min(100, self.hunger + 3)
        self.stamina = max(0, min(100, self.stamina + 2))
        if self.hunger >= 100:
            self._hurt(4)

        if self.enemy:
            self.enemy.distance -= 6
            if self.enemy.distance <= 0:
                self._hurt(self.enemy.strength)
                self.enemy.distance = 3
        elif r.random() < 0.15:
            self.enemy = Enemy(hp=60, strength=r.uniform(6, 16), distance=40)

        return self.health > 0


# =============================================================================
# 2. DECISION TREE
# =============================================================================
class DTNode:
    def decide(self, s):
        raise NotImplementedError


class DTAction(DTNode):
    """Leaf: mengembalikan aksi."""
    def __init__(self, action):
        self.action = action

    def decide(self, s):
        return self.action


class DTDecision(DTNode):
    """Node keputusan: menguji kondisi lalu menuju cabang True/False."""
    def __init__(self, test, yes, no, label=""):
        self.test, self.yes, self.no, self.label = test, yes, no, label

    def decide(self, s):
        return (self.yes if self.test(s) else self.no).decide(s)


def build_decision_tree():
    A = DTAction
    enemy_near = lambda s: s["enemy_present"] and s["enemy_distance"] <= 20

    # cabang: tidak ada musuh dekat -> urus kebutuhan dasar
    survival = DTDecision(
        lambda s: s["hunger"] > 65,
        DTDecision(lambda s: s["food"] > 0, A(Action.EAT), A(Action.GATHER_FOOD), "punya makanan?"),
        DTDecision(
            lambda s: s["stamina"] < 30 or s["health"] < 50,
            A(Action.REST),
            DTDecision(
                lambda s: s["food"] < 2,
                A(Action.GATHER_FOOD),
                DTDecision(lambda s: s["materials"] < 3, A(Action.GATHER_MATERIAL), A(Action.IDLE)),
            ),
        ),
        "lapar?",
    )

    # cabang: musuh dekat -> lawan atau kabur
    combat = DTDecision(
        lambda s: s["health"] < 35 or s["stamina"] < 15,
        A(Action.FLEE),
        DTDecision(
            lambda s: s["enemy_strength"] > 12 and s["health"] < 60,
            A(Action.FLEE),
            A(Action.FIGHT),
        ),
        "kondisi lemah?",
    )

    return DTDecision(enemy_near, combat, survival, "musuh dekat?")


class DecisionTreeAgent:
    name = "Decision Tree"

    def __init__(self):
        self.root = build_decision_tree()

    def decide(self, s):
        return self.root.decide(s)


# =============================================================================
# 3. BEHAVIOUR TREE
# =============================================================================
SUCCESS, FAILURE, RUNNING = "SUCCESS", "FAILURE", "RUNNING"


class BTNode:
    def tick(self, bb):
        raise NotImplementedError


class Selector(BTNode):
    """OR: coba anak satu per satu sampai ada yang SUCCESS."""
    def __init__(self, *children):
        self.children = children

    def tick(self, bb):
        for c in self.children:
            st = c.tick(bb)
            if st != FAILURE:
                return st
        return FAILURE


class Sequence(BTNode):
    """AND: semua anak harus SUCCESS berurutan."""
    def __init__(self, *children):
        self.children = children

    def tick(self, bb):
        for c in self.children:
            st = c.tick(bb)
            if st != SUCCESS:
                return st
        return SUCCESS


class Inverter(BTNode):
    """Decorator: membalik SUCCESS <-> FAILURE."""
    def __init__(self, child):
        self.child = child

    def tick(self, bb):
        st = self.child.tick(bb)
        if st == SUCCESS:
            return FAILURE
        if st == FAILURE:
            return SUCCESS
        return st


class Condition(BTNode):
    def __init__(self, fn):
        self.fn = fn

    def tick(self, bb):
        return SUCCESS if self.fn(bb["state"]) else FAILURE


class Act(BTNode):
    """Leaf aksi: menulis aksi terpilih ke blackboard."""
    def __init__(self, action):
        self.action = action

    def tick(self, bb):
        bb["action"] = self.action
        return SUCCESS


def build_behaviour_tree():
    enemy_near = Condition(lambda s: s["enemy_present"] and s["enemy_distance"] <= 20)
    in_danger = Condition(lambda s: s["health"] < 35 or s["stamina"] < 15 or
                          (s["enemy_strength"] > 12 and s["health"] < 60))
    can_fight = Condition(lambda s: s["stamina"] >= 15)
    hungry = Condition(lambda s: s["hunger"] > 65)
    has_food = Condition(lambda s: s["food"] > 0)
    tired = Condition(lambda s: s["stamina"] < 30 or s["health"] < 50)
    low_food = Condition(lambda s: s["food"] < 2)
    low_mat = Condition(lambda s: s["materials"] < 3)

    return Selector(
        # Prioritas 1: ancaman musuh
        Sequence(enemy_near, Selector(
            Sequence(in_danger, Act(Action.FLEE)),
            Sequence(can_fight, Act(Action.FIGHT)),
            Act(Action.FLEE),
        )),
        # Prioritas 2: lapar
        Sequence(hungry, Selector(
            Sequence(has_food, Act(Action.EAT)),
            Act(Action.GATHER_FOOD),
        )),
        # Prioritas 3: pemulihan
        Sequence(tired, Act(Action.REST)),
        # Prioritas 4: persiapan sumber daya
        Sequence(low_food, Act(Action.GATHER_FOOD)),
        Sequence(low_mat, Act(Action.GATHER_MATERIAL)),
        # Fallback
        Act(Action.IDLE),
    )


class BehaviourTreeAgent:
    name = "Behaviour Tree"

    def __init__(self):
        self.root = build_behaviour_tree()

    def decide(self, s):
        bb = {"state": s, "action": Action.IDLE}
        self.root.tick(bb)
        return bb["action"]


# =============================================================================
# 4. FUZZY LOGIC (Mamdani sederhana)
# =============================================================================
def trap(x, a, b, c, d):
    """Fungsi keanggotaan trapesium (a<=b<=c<=d). Bahu kiri: a==b, bahu kanan: c==d."""
    if x < a or x > d:
        return 0.0
    if b <= x <= c:
        return 1.0
    if x < b:
        return (x - a) / (b - a)
    return (d - x) / (d - c)


def tri(x, a, b, c):
    return trap(x, a, b, b, c)


def f_and(*v):  # operator AND = min
    return min(v)


def f_or(*v):   # operator OR = max
    return max(v)


def f_not(v):
    return 1.0 - v


class FuzzyAgent:
    name = "Fuzzy Logic"

    # himpunan fuzzy untuk output "danger" (0-100)
    DANGER_SETS = {
        "low":  lambda x: trap(x, 0, 0, 20, 45),
        "med":  lambda x: tri(x, 25, 50, 75),
        "high": lambda x: trap(x, 55, 80, 100, 100),
    }

    # ---- tahap 1: fuzzifikasi ----
    def fuzzify(self, s):
        d = s["enemy_distance"]
        present = 1.0 if s["enemy_present"] else 0.0
        return {
            "near":        present * trap(d, 0, 0, 10, 25),
            "far":         present * trap(d, 15, 35, 60, 60),
            "weak":        trap(s["enemy_strength"], 0, 0, 8, 14),
            "strong":      trap(s["enemy_strength"], 10, 16, 30, 30),
            "hp_low":      trap(s["health"], 0, 0, 25, 50),
            "hp_med":      tri(s["health"], 25, 50, 75),
            "hp_high":     trap(s["health"], 50, 75, 100, 100),
            "hunger_med":  tri(s["hunger"], 30, 55, 80),
            "hunger_high": trap(s["hunger"], 60, 85, 100, 100),
            "stam_low":    trap(s["stamina"], 0, 0, 15, 40),
            "food_low":    trap(s["food"], 0, 0, 1, 3),
            "mat_low":     trap(s["materials"], 0, 0, 2, 4),
            "has_food":    1.0 if s["food"] > 0 else 0.0,
        }

    # ---- tahap 2: inferensi Mamdani untuk "danger" + defuzzifikasi centroid ----
    def danger_level(self, f):
        if f["near"] == 0 and f["far"] == 0:
            return 0.0
        fire = {
            "high": f_or(
                f_and(f["near"], f["strong"]),
                f_and(f["near"], f["hp_low"]),
            ),
            "med": f_or(
                f_and(f["near"], f["hp_med"]),
                f_and(f["near"], f["weak"], f["stam_low"]),
            ),
            "low": f_or(
                f_and(f["near"], f["weak"], f["hp_high"]),
                f["far"],
            ),
        }
        # agregasi (max) lalu centroid
        num = den = 0.0
        for x in range(0, 101):
            mu = max(min(fire[k], self.DANGER_SETS[k](x)) for k in fire)
            num += x * mu
            den += mu
        return num / den if den else 0.0

    # ---- tahap 3: aturan aksi, aggregasi max per aksi ----
    def scores(self, s):
        f = self.fuzzify(s)
        danger = self.danger_level(f)
        d_low = self.DANGER_SETS["low"](danger)
        d_med = self.DANGER_SETS["med"](danger)
        d_high = self.DANGER_SETS["high"](danger)
        near = f["near"]
        calm = f_not(near)
        stam_ok = f_not(f["stam_low"])

        sc = {
            Action.FLEE: f_or(
                f_and(near, d_high),
                f_and(near, d_med, f_or(f["hp_low"], f["stam_low"])),
            ),
            Action.FIGHT: f_and(near, f_or(d_low, d_med), f_not(f["hp_low"]), stam_ok),
            Action.EAT: f_and(f["hunger_high"], f["has_food"], calm),
            Action.GATHER_FOOD: f_and(f_or(
                0.6 * f["food_low"],
                f["hunger_high"] * f_not(f["has_food"]),
            ), calm, stam_ok),
            Action.REST: f_or(f_and(f["stam_low"], calm), f_and(f["hp_low"], calm)),
            Action.GATHER_MATERIAL: 0.4 * f_and(f["mat_low"], calm, stam_ok),
            Action.IDLE: 0.1,
        }
        return sc, danger

    def decide(self, s):
        sc, _ = self.scores(s)
        return max(sc, key=sc.get)   # aksi dengan derajat keanggotaan tertinggi


# =============================================================================
# 5. MARKOV SYSTEM (matriks transisi dinamis)
# =============================================================================
class MarkovAgent:
    """
    Aksi berikutnya dipilih secara probabilistik dari matriks transisi P[aksi_sekarang][aksi_berikut].
    Matriks dasar memberi "kepribadian/kebiasaan" NPC; kondisi game memodifikasi
    probabilitasnya (dinamis), lalu baris dinormalisasi.
    """
    name = "Markov System"
    STATES = list(Action)

    # Matriks dasar (urutan kolom = urutan Action): tiap baris jumlahnya 1
    #            FIGHT FLEE  EAT   REST  G_FOOD G_MAT IDLE
    BASE = {
        Action.FIGHT:           [0.40, 0.10, 0.05, 0.15, 0.10, 0.10, 0.10],
        Action.FLEE:            [0.10, 0.30, 0.10, 0.30, 0.10, 0.05, 0.05],
        Action.EAT:             [0.05, 0.05, 0.10, 0.25, 0.20, 0.20, 0.15],
        Action.REST:            [0.05, 0.05, 0.15, 0.30, 0.20, 0.15, 0.10],
        Action.GATHER_FOOD:     [0.05, 0.05, 0.15, 0.15, 0.30, 0.20, 0.10],
        Action.GATHER_MATERIAL: [0.05, 0.05, 0.10, 0.15, 0.20, 0.35, 0.10],
        Action.IDLE:            [0.05, 0.05, 0.15, 0.15, 0.25, 0.20, 0.15],
    }

    def __init__(self, seed=None):
        self.rng = random.Random(seed)
        self.current = Action.IDLE

    def context_weights(self, s):
        w = {a: 1.0 for a in self.STATES}
        near = s["enemy_present"] and s["enemy_distance"] <= 20
        weak = s["health"] < 40 or s["stamina"] < 20

        if near:
            w[Action.FIGHT] = 0.3 if weak else 6.0
            w[Action.FLEE] = 8.0 if weak else 0.8
            for a in (Action.EAT, Action.REST, Action.GATHER_FOOD,
                      Action.GATHER_MATERIAL, Action.IDLE):
                w[a] = 0.05
        else:
            w[Action.FIGHT] = w[Action.FLEE] = 0.001

        if s["hunger"] > 65:
            w[Action.EAT] = 8.0 if s["food"] > 0 else 0.0
            w[Action.GATHER_FOOD] *= 1.5 if s["food"] > 0 else 8.0
        else:
            w[Action.EAT] = 0.0 if s["food"] == 0 else 0.2

        if s["stamina"] < 30:
            w[Action.REST] *= 6.0
        if s["health"] < 50:
            w[Action.REST] *= 2.0
        if s["food"] < 2:
            w[Action.GATHER_FOOD] *= 2.0
        if s["materials"] < 3:
            w[Action.GATHER_MATERIAL] *= 2.0
        return w

    def transition_probs(self, s):
        row, w = self.BASE[self.current], self.context_weights(s)
        p = [row[i] * w[a] + 1e-6 for i, a in enumerate(self.STATES)]
        total = sum(p)
        return [x / total for x in p]

    def decide(self, s):
        probs = self.transition_probs(s)
        self.current = self.rng.choices(self.STATES, weights=probs, k=1)[0]
        return self.current

    @classmethod
    def stationary_distribution(cls, iters=200):
        """Distribusi jangka panjang dari matriks dasar (power iteration)."""
        n = len(cls.STATES)
        pi = [1.0 / n] * n
        for _ in range(iters):
            new = [0.0] * n
            for i, a in enumerate(cls.STATES):
                for j in range(n):
                    new[j] += pi[i] * cls.BASE[a][j]
            pi = new
        return dict(zip(cls.STATES, pi))


# =============================================================================
# 6. SIMULASI & EVALUASI
# =============================================================================
MAX_TICKS = 300


def make_agent(key, seed):
    return {
        "tree": DecisionTreeAgent,
        "bt": BehaviourTreeAgent,
        "fuzzy": FuzzyAgent,
        "markov": lambda: MarkovAgent(seed),
    }[key]()


def run_episode(agent, seed, verbose=False):
    world = World(seed)
    alive = True
    counts = {a: 0 for a in Action}
    while alive and world.tick < MAX_TICKS:
        s = world.perceive()
        action = agent.decide(s)
        counts[action] += 1
        if verbose:
            en = f"musuh@{s['enemy_distance']:.0f}" if s["enemy_present"] else "aman"
            print(f"t={world.tick:3d} HP={s['health']:5.1f} Lapar={s['hunger']:5.1f} "
                  f"Stam={s['stamina']:5.1f} Food={s['food']} Mat={s['materials']} "
                  f"[{en:9s}] -> {action.value}")
        alive = world.step(action)
    return {
        "survived": alive, "ticks": world.tick, "health": max(world.health, 0),
        "kills": world.kills, "damage": world.damage_taken, "counts": counts,
    }


def benchmark(episodes, base_seed=1000):
    keys = ["tree", "bt", "fuzzy", "markov"]
    print(f"\nBenchmark: {episodes} episode x {MAX_TICKS} tick (seed dunia sama untuk semua agen)\n")
    print(f"{'Agen':<16}{'Survive%':>9}{'Avg Tick':>10}{'Avg HP':>8}{'Avg Kill':>10}{'Avg Dmg':>9}")
    print("-" * 62)
    for k in keys:
        res = [run_episode(make_agent(k, base_seed + i), base_seed + i) for i in range(episodes)]
        n = len(res)
        name = make_agent(k, 0).name
        print(f"{name:<16}{100 * sum(r['survived'] for r in res) / n:>8.1f}%"
              f"{sum(r['ticks'] for r in res) / n:>10.1f}"
              f"{sum(r['health'] for r in res) / n:>8.1f}"
              f"{sum(r['kills'] for r in res) / n:>10.2f}"
              f"{sum(r['damage'] for r in res) / n:>9.1f}")

    print("\nDistribusi stasioner Markov (matriks dasar, perilaku jangka panjang):")
    for a, p in MarkovAgent.stationary_distribution().items():
        print(f"  {a.value:<20}{p:6.1%}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--episodes", type=int, default=100)
    ap.add_argument("--verbose", action="store_true", help="tampilkan log 1 episode")
    ap.add_argument("--agent", choices=["tree", "bt", "fuzzy", "markov"], default="bt")
    ap.add_argument("--seed", type=int, default=1)
    args = ap.parse_args()

    if args.verbose:
        agent = make_agent(args.agent, args.seed)
        print(f"=== Episode log: {agent.name} (seed={args.seed}) ===")
        r = run_episode(agent, args.seed, verbose=True)
        print(f"\nHasil: {'BERTAHAN' if r['survived'] else 'MATI'} | tick={r['ticks']} "
              f"| HP akhir={r['health']:.1f} | kill={r['kills']}")
    else:
        benchmark(args.episodes)


if __name__ == "__main__":
    main()