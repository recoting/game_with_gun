# -*- coding: utf-8 -*-
"""职业模式回归测试。"""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from engine import (
    GameState, Move, Card, resolve_turn,
    JOB_NONE, COWARD, HUNTER, DUAL_GUN, BREEDER, GREEDY, SLEEPER, ARROGANT,
    PHOTOGRAPHER, VOID, RAGE, CELEBRITY, GLUTTONY, CLOSER, GINSENG,
    PROPHET, NIGHTMARE,
)
from gestures import (
    BULLET, SHIELD, GUN, LURE, PURIFY, INTIMIDATE, CLEAR,
    LOAN, PUNCH, JOKER, SEAL, PHOTO,
)


def gs(jobs, bullets=(0, 0, 0)):
    g = GameState(["甲", "乙", "丙"], jobs=jobs, mode="occupation")
    for i, b in enumerate(bullets):
        g.players[i].bullets = b
    return g


def mv(idx, gesture, target=None, bullets=None, redirect=None):
    return Move(idx, gesture=gesture, target=target, bullets=bullets, redirect=redirect)


class CowardTests(unittest.TestCase):
    def test_replace_to_shield_blocks(self):
        g = gs([COWARD, JOB_NONE, JOB_NONE], bullets=(0, 1, 0))
        # 甲 0 弹亮枪本会炸膛，但乙也亮枪 → 甲被动替换为盾
        resolve_turn(g, {0: mv(0, GUN, target=1, bullets=1),
                         1: mv(1, GUN, target=0, bullets=1),
                         2: mv(2, BULLET)})
        self.assertTrue(g.players[0].alive)
        self.assertEqual(g.players[0].bullets, 0)

    def test_coward_shield_blocks_multiple_guns(self):
        g = gs([COWARD, JOB_NONE, JOB_NONE], bullets=(0, 1, 2))
        resolve_turn(g, {0: mv(0, SHIELD),
                         1: mv(1, GUN, target=0, bullets=1),
                         2: mv(2, GUN, target=0, bullets=2)})
        self.assertTrue(g.players[0].alive)


class HunterTests(unittest.TestCase):
    def test_extra_magazine_first(self):
        g = gs([HUNTER, JOB_NONE, JOB_NONE], bullets=(0, 0, 0))
        g.players[0].extra = 2
        resolve_turn(g, {0: mv(0, GUN, target=1, bullets=2),
                         1: mv(1, BULLET), 2: mv(2, BULLET)})
        self.assertFalse(g.players[1].alive)
        self.assertEqual(g.players[0].extra, 0)
        self.assertEqual(g.players[0].bullets, 0)

    def test_cannot_combine_for_five(self):
        g = gs([HUNTER, JOB_NONE, JOB_NONE], bullets=(3, 0, 0))
        g.players[0].extra = 2
        resolve_turn(g, {0: mv(0, GUN, target=1, bullets=5),
                         1: mv(1, BULLET), 2: mv(2, BULLET)})
        self.assertFalse(g.players[0].alive)

    def test_clear_wipes_extra(self):
        g = gs([HUNTER, JOB_NONE, JOB_NONE], bullets=(2, 0, 0))
        g.players[0].extra = 1
        resolve_turn(g, {0: mv(0, BULLET), 1: mv(1, CLEAR, target=0), 2: mv(2, BULLET)})
        self.assertEqual(g.players[0].bullets, 0)
        self.assertEqual(g.players[0].extra, 0)


class DualGunTests(unittest.TestCase):
    def test_two_guns_two_targets(self):
        g = gs([DUAL_GUN, JOB_NONE, JOB_NONE], bullets=(2, 0, 0))
        m = Move(0, cards=[Card(GUN, target=1, bullets=1), Card(GUN, target=2, bullets=1)])
        resolve_turn(g, {0: m, 1: mv(1, BULLET), 2: mv(2, BULLET)})
        self.assertFalse(g.players[1].alive)
        self.assertFalse(g.players[2].alive)
        self.assertEqual(g.players[0].bullets, 0)

    def test_same_target_both_air(self):
        g = gs([DUAL_GUN, JOB_NONE, JOB_NONE], bullets=(2, 0, 0))
        m = Move(0, cards=[Card(GUN, target=1, bullets=1), Card(GUN, target=1, bullets=1)])
        resolve_turn(g, {0: m, 1: mv(1, BULLET), 2: mv(2, BULLET)})
        self.assertTrue(g.players[1].alive)
        self.assertEqual(g.players[0].bullets, 2)


class BreederTests(unittest.TestCase):
    def test_gains_all_bullets_added(self):
        g = gs([BREEDER, JOB_NONE, JOB_NONE])
        resolve_turn(g, {0: mv(0, BULLET), 1: mv(1, BULLET), 2: mv(2, BULLET)})
        # 自己那 1 颗 +（全场新增 3 - 自己 1）= 3
        self.assertEqual(g.players[0].bullets, 3)

    def test_two_breeders_get_same_bonus(self):
        g = GameState(["甲", "乙", "丙"],
                      jobs=[BREEDER, BREEDER, JOB_NONE], mode="occupation")
        resolve_turn(g, {0: mv(0, BULLET), 1: mv(1, BULLET), 2: mv(2, BULLET)})
        # 两个育种者都只收获 2（全场 3 - 自己 1），不应因结算顺序变成 4
        self.assertEqual(g.players[0].bullets, 3)
        self.assertEqual(g.players[1].bullets, 3)
        self.assertEqual(g.players[2].bullets, 1)

    def test_breeder_in_debt_still_gains_others(self):
        g = gs([BREEDER, JOB_NONE, JOB_NONE])
        g.players[0].debt = 1
        resolve_turn(g, {0: mv(0, BULLET), 1: mv(1, BULLET), 2: mv(2, BULLET)})
        # 自己 1 颗先还债（净 0），奖励 = 全场 3 - 自己 1 = 2
        self.assertEqual(g.players[0].bullets, 2)
        self.assertEqual(g.players[0].debt, 0)


class GreedyTests(unittest.TestCase):
    def test_streak_growth(self):
        g = gs([GREEDY, JOB_NONE, JOB_NONE])
        for _ in range(3):
            resolve_turn(g, {0: mv(0, BULLET), 1: mv(1, BULLET), 2: mv(2, BULLET)})
        self.assertEqual(g.players[0].bullets, 6)


class SleeperTests(unittest.TestCase):
    def test_immune_to_clear(self):
        g = gs([SLEEPER, JOB_NONE, JOB_NONE], bullets=(3, 0, 0))
        resolve_turn(g, {0: mv(0, BULLET), 1: mv(1, CLEAR, target=0), 2: mv(2, BULLET)})
        self.assertEqual(g.players[0].bullets, 4)

    def test_immune_to_lure(self):
        g = gs([SLEEPER, JOB_NONE, JOB_NONE])
        resolve_turn(g, {0: mv(0, BULLET), 1: mv(1, LURE, target=0), 2: mv(2, BULLET)})
        self.assertNotIn(1, g.players[0].lures)

    def test_purify_always_accumulates(self):
        g = gs([SLEEPER, JOB_NONE, JOB_NONE])
        resolve_turn(g, {0: mv(0, PURIFY), 1: mv(1, BULLET), 2: mv(2, BULLET)})
        self.assertTrue(g.players[0].purify_mark)


class ArrogantTests(unittest.TestCase):
    def test_lure_hits_all_and_counts_success(self):
        g = gs([ARROGANT, JOB_NONE, JOB_NONE])
        resolve_turn(g, {0: mv(0, LURE), 1: mv(1, BULLET), 2: mv(2, BULLET)})
        self.assertIn(0, g.players[1].lures)
        self.assertIn(0, g.players[2].lures)
        self.assertEqual(g.players[0].arrogant_success, 1)

    def test_reward_every_two_success(self):
        g = gs([ARROGANT, JOB_NONE, JOB_NONE])
        for _ in range(2):
            resolve_turn(g, {0: mv(0, LURE), 1: mv(1, BULLET), 2: mv(2, BULLET)})
        self.assertEqual(g.players[0].bullets, 1)
        self.assertEqual(g.players[0].arrogant_success, 2)

    def test_sleeper_target_does_not_count(self):
        g = gs([ARROGANT, SLEEPER, JOB_NONE])
        # 乙是瞌睡者（不算未出净化）；丙出净化 → 傲慢本次失败
        resolve_turn(g, {0: mv(0, LURE), 1: mv(1, BULLET), 2: mv(2, PURIFY)})
        self.assertEqual(g.players[0].arrogant_success, 0)


class PhotographerTests(unittest.TestCase):
    def test_photo_without_bullet_still_locks(self):
        g = gs([PHOTOGRAPHER, JOB_NONE, JOB_NONE])
        resolve_turn(g, {0: mv(0, PHOTO, target=1), 1: mv(1, BULLET), 2: mv(2, BULLET)})
        self.assertEqual(g.players[1].photo, BULLET)
        self.assertEqual(g.players[0].bullets, 0)


class VoidTests(unittest.TestCase):
    def test_two_clears_allowed_third_air(self):
        g = gs([VOID, JOB_NONE, JOB_NONE], bullets=(0, 0, 2))
        for _ in range(2):
            resolve_turn(g, {0: mv(0, CLEAR, target=2),
                             1: mv(1, BULLET), 2: mv(2, BULLET)})
        self.assertEqual(g.players[0].clear_used, 2)
        resolve_turn(g, {0: mv(0, CLEAR, target=2),
                         1: mv(1, BULLET), 2: mv(2, BULLET)})
        self.assertEqual(g.players[2].bullets, 1)

    def test_immune_to_clear(self):
        g = gs([VOID, JOB_NONE, JOB_NONE], bullets=(3, 0, 0))
        resolve_turn(g, {0: mv(0, BULLET), 1: mv(1, CLEAR, target=0), 2: mv(2, BULLET)})
        self.assertEqual(g.players[0].bullets, 4)


class RageTests(unittest.TestCase):
    def test_trigger_and_force_gun(self):
        g = GameState(["甲", "乙", "丙", "丁"],
                      jobs=[RAGE, JOB_NONE, JOB_NONE, JOB_NONE],
                      mode="occupation")
        g.players[0].bullets = 2
        g.players[3].bullets = 3
        resolve_turn(g, {0: mv(0, GUN, target=1, bullets=1),
                         1: mv(1, BULLET), 2: mv(2, BULLET), 3: mv(3, BULLET)})
        resolve_turn(g, {0: mv(0, GUN, target=2, bullets=1),
                         1: mv(1, BULLET), 2: mv(2, BULLET), 3: mv(3, BULLET)})
        self.assertTrue(g.players[3].rage)
        # 暴怒者只能出枪：出子弹视为空气
        resolve_turn(g, {0: mv(0, BULLET), 3: mv(3, BULLET)})
        self.assertEqual(g.players[3].bullets, 5)

    def test_rage_clears_when_bullets_zero(self):
        g = gs([JOB_NONE, JOB_NONE, JOB_NONE])
        g.players[0].rage = True
        g.players[0].bullets = 1
        resolve_turn(g, {0: mv(0, GUN, target=1, bullets=1),
                         1: mv(1, BULLET), 2: mv(2, BULLET)})
        self.assertEqual(g.players[0].bullets, 0)
        self.assertFalse(g.players[0].rage)


class CelebrityTests(unittest.TestCase):
    def test_swap_with_unique_max_and_transfer_resources(self):
        g = gs([CELEBRITY, HUNTER, JOB_NONE], bullets=(1, 5, 2))
        g.players[1].extra = 2
        resolve_turn(g, {0: mv(0, BULLET), 1: mv(1, BULLET), 2: mv(2, BULLET)})
        self.assertEqual(g.players[0].job, HUNTER)
        self.assertEqual(g.players[0].extra, 2)
        self.assertEqual(g.players[1].job, CELEBRITY)
        self.assertEqual(g.players[1].extra, 0)


class GluttonyTests(unittest.TestCase):
    def test_shield_absorbs_guns(self):
        g = gs([GLUTTONY, JOB_NONE, JOB_NONE], bullets=(0, 5, 2))
        resolve_turn(g, {0: mv(0, SHIELD),
                         1: mv(1, GUN, target=0, bullets=5),
                         2: mv(2, GUN, target=0, bullets=2)})
        self.assertTrue(g.players[0].alive)
        self.assertEqual(g.players[0].bullets, 7)
        self.assertEqual(g.players[0].gluttony_absorbed, 7)

    def test_absorb_nine_dies(self):
        g = gs([GLUTTONY, JOB_NONE, JOB_NONE], bullets=(0, 5, 5))
        resolve_turn(g, {0: mv(0, SHIELD),
                         1: mv(1, GUN, target=0, bullets=5),
                         2: mv(2, GUN, target=0, bullets=5)})
        self.assertFalse(g.players[0].alive)
        self.assertEqual(g.players[0].gluttony_absorbed, 10)


class CloserTests(unittest.TestCase):
    def test_same_gesture_becomes_air(self):
        g = gs([CLOSER, JOB_NONE, JOB_NONE])
        resolve_turn(g, {0: mv(0, BULLET), 1: mv(1, BULLET), 2: mv(2, LOAN)})
        self.assertEqual(g.players[0].bullets, 1)
        self.assertEqual(g.players[1].bullets, 0)
        self.assertEqual(g.players[2].bullets, 2)

    def test_different_bullet_counts_not_cancelled(self):
        g = gs([CLOSER, JOB_NONE, JOB_NONE], bullets=(1, 2, 0))
        resolve_turn(g, {0: mv(0, GUN, target=2, bullets=1),
                         1: mv(1, GUN, target=2, bullets=2),
                         2: mv(2, BULLET)})
        self.assertFalse(g.players[2].alive)


class GinsengTests(unittest.TestCase):
    def test_operator_reward_and_third_death(self):
        g = gs([JOB_NONE, GINSENG, JOB_NONE])
        for _ in range(2):
            resolve_turn(g, {0: mv(0, PUNCH, target=1),
                             1: mv(1, BULLET), 2: mv(2, BULLET)})
        self.assertEqual(g.players[0].ginseng_counts[1], 2)
        self.assertEqual(g.players[0].bullets, 4)
        resolve_turn(g, {0: mv(0, PUNCH, target=1),
                         1: mv(1, BULLET), 2: mv(2, BULLET)})
        self.assertEqual(g.players[0].ginseng_counts[1], 3)
        self.assertFalse(g.players[0].alive)

    def test_clear_counts_as_success(self):
        g = gs([JOB_NONE, GINSENG, JOB_NONE], bullets=(0, 3, 0))
        resolve_turn(g, {0: mv(0, CLEAR, target=1),
                         1: mv(1, BULLET), 2: mv(2, BULLET)})
        self.assertEqual(g.players[0].bullets, 2)
        self.assertEqual(g.players[0].ginseng_counts[1], 1)

    def test_multiple_ginsengs_count_separately(self):
        g = GameState(["甲", "乙", "丙"],
                      jobs=[JOB_NONE, GINSENG, GINSENG], mode="occupation")
        for _ in range(2):
            resolve_turn(g, {0: mv(0, PUNCH, target=1),
                             1: mv(1, BULLET), 2: mv(2, BULLET)})
            resolve_turn(g, {0: mv(0, PUNCH, target=2),
                             1: mv(1, BULLET), 2: mv(2, BULLET)})
        self.assertTrue(g.players[0].alive)
        self.assertEqual(g.players[0].ginseng_counts[1], 2)
        self.assertEqual(g.players[0].ginseng_counts[2], 2)


class ProphetTests(unittest.TestCase):
    def test_two_bullets_grants_prophet_ready(self):
        g = gs([PROPHET, JOB_NONE, JOB_NONE])
        resolve_turn(g, {0: mv(0, BULLET), 1: mv(1, BULLET), 2: mv(2, BULLET)})
        self.assertFalse(g.players[0].prophet_ready)
        resolve_turn(g, {0: mv(0, BULLET), 1: mv(1, BULLET), 2: mv(2, BULLET)})
        self.assertTrue(g.players[0].prophet_ready)

    def test_prophet_active_cleared_after_resolve(self):
        g = gs([PROPHET, JOB_NONE, JOB_NONE])
        g.players[0].prophet_active = True
        resolve_turn(g, {0: mv(0, BULLET), 1: mv(1, BULLET), 2: mv(2, BULLET)})
        self.assertFalse(g.players[0].prophet_active)


class NightmareTests(unittest.TestCase):
    def test_global_intimidate_hits_shield_and_purify(self):
        g = gs([NIGHTMARE, JOB_NONE, JOB_NONE])
        resolve_turn(g, {0: mv(0, INTIMIDATE), 1: mv(1, SHIELD), 2: mv(2, PURIFY)})
        self.assertEqual(g.players[1].fear, 1)
        self.assertEqual(g.players[2].fear, 1)
        self.assertEqual(g.players[0].fear, 0)

    def test_nightmare_immune_to_fear_death(self):
        g = gs([NIGHTMARE, JOB_NONE, JOB_NONE])
        g.players[0].fear = 3
        resolve_turn(g, {0: mv(0, BULLET), 1: mv(1, BULLET), 2: mv(2, BULLET)})
        self.assertTrue(g.players[0].alive)


class DualJobTests(unittest.TestCase):
    def test_job_name_and_hunter_effect(self):
        g = GameState(["甲", "乙", "丙"],
                      jobs=[HUNTER, JOB_NONE, JOB_NONE],
                      jobs2=[VOID, JOB_NONE, JOB_NONE], mode="occupation")
        self.assertEqual(g.players[0].public()["job_name"], "猎人+虚空")
        g.players[0].extra = 2
        resolve_turn(g, {0: mv(0, GUN, target=1, bullets=2),
                         1: mv(1, BULLET), 2: mv(2, BULLET)})
        self.assertFalse(g.players[1].alive)
        self.assertEqual(g.players[0].extra, 0)

    def test_secondary_void_clear_immunity(self):
        g = GameState(["甲", "乙", "丙"],
                      jobs=[JOB_NONE, JOB_NONE, JOB_NONE],
                      jobs2=[VOID, JOB_NONE, JOB_NONE], mode="occupation")
        g.players[0].bullets = 3
        resolve_turn(g, {0: mv(0, BULLET), 1: mv(1, CLEAR, target=0),
                         2: mv(2, BULLET)})
        self.assertEqual(g.players[0].bullets, 4)


class LivesTests(unittest.TestCase):
    def test_gun_hit_costs_life(self):
        g = GameState(["甲", "乙", "丙"], mode="basic", start_lives=2)
        g.players[0].bullets = 1
        resolve_turn(g, {0: mv(0, GUN, target=1, bullets=1),
                         1: mv(1, BULLET), 2: mv(2, BULLET)})
        self.assertTrue(g.players[1].alive)
        self.assertEqual(g.players[1].lives, 1)

    def test_explosion_costs_life(self):
        g = GameState(["甲", "乙", "丙"], mode="basic", start_lives=2)
        resolve_turn(g, {0: mv(0, GUN, target=1, bullets=1),
                         1: mv(1, BULLET), 2: mv(2, BULLET)})
        self.assertTrue(g.players[0].alive)
        self.assertEqual(g.players[0].lives, 1)

    def test_gluttony_self_destruct_costs_life(self):
        g = GameState(["甲", "乙", "丙"],
                      jobs=[GLUTTONY, JOB_NONE, JOB_NONE],
                      mode="occupation", start_lives=2)
        g.players[1].bullets = 5
        g.players[2].bullets = 5
        resolve_turn(g, {0: mv(0, SHIELD),
                         1: mv(1, GUN, target=0, bullets=5),
                         2: mv(2, GUN, target=0, bullets=5)})
        self.assertTrue(g.players[0].alive)
        self.assertEqual(g.players[0].lives, 1)
        self.assertEqual(g.players[0].gluttony_absorbed, 0)

    def test_ginseng_recoil_costs_life(self):
        g = GameState(["甲", "乙", "丙"],
                      jobs=[JOB_NONE, GINSENG, JOB_NONE],
                      mode="occupation", start_lives=2)
        for _ in range(3):
            resolve_turn(g, {0: mv(0, PUNCH, target=1),
                             1: mv(1, BULLET), 2: mv(2, BULLET)})
        self.assertTrue(g.players[0].alive)
        self.assertEqual(g.players[0].lives, 1)
        self.assertEqual(g.players[0].ginseng_counts[1], 0)


if __name__ == "__main__":
    unittest.main()
