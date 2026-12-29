# -*- coding: utf-8 -*-
"""职业模式回归测试。"""

import unittest

from engine import (
    GameState, Move, Card, resolve_turn,
    JOB_NONE, COWARD, HUNTER, DUAL_GUN, BREEDER, GREEDY, SLEEPER, ARROGANT,
)
from gestures import BULLET, SHIELD, GUN, LURE, PURIFY, CLEAR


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
        # 1 + 1 + 1（三人子弹）+ 3（育种者所得）
        self.assertEqual(g.players[0].bullets, 4)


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


if __name__ == "__main__":
    unittest.main()
