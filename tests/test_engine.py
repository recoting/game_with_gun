# -*- coding: utf-8 -*-
"""引擎回归测试：把规则书里的关键裁决都钉住。"""

import unittest

from engine import GameState, Move, resolve_turn
from gestures import (
    BULLET, SHIELD, GUN, LURE, PURIFY, INTIMIDATE, CLEAR,
    LOAN, PUNCH, JOKER, SEAL, PHOTO,
)


def state(bullets=(0, 0, 0), names=("甲", "乙", "丙")):
    g = GameState(list(names))
    for i, b in enumerate(bullets):
        g.players[i].bullets = b
    return g


def mv(idx, gesture, target=None, bullets=None, redirect=None):
    return Move(idx, gesture, target=target, bullets=bullets, redirect=redirect)


class BasicTests(unittest.TestCase):
    def test_first_turn_gun_explodes(self):
        g = state()
        resolve_turn(g, {0: mv(0, GUN, target=1, bullets=1), 1: mv(1, BULLET), 2: mv(2, BULLET)})
        self.assertFalse(g.players[0].alive)
        self.assertTrue(g.players[1].alive)

    def test_bullet_then_gun_kills(self):
        g = state()
        resolve_turn(g, {0: mv(0, BULLET), 1: mv(1, BULLET), 2: mv(2, BULLET)})
        self.assertEqual([p.bullets for p in g.players], [1, 1, 1])
        resolve_turn(g, {0: mv(0, GUN, target=1, bullets=1), 1: mv(1, BULLET), 2: mv(2, BULLET)})
        self.assertFalse(g.players[1].alive)
        self.assertTrue(g.players[0].alive)
        self.assertTrue(g.players[2].alive)

    def test_duel_higher_wins(self):
        g = state(bullets=(5, 2, 0))
        resolve_turn(g, {0: mv(0, GUN, target=1, bullets=5), 1: mv(1, GUN, target=0, bullets=2), 2: mv(2, SHIELD)})
        self.assertTrue(g.players[0].alive)
        self.assertFalse(g.players[1].alive)

    def test_duel_equal_mutual_nullify(self):
        g = state(bullets=(2, 2, 0))
        resolve_turn(g, {0: mv(0, GUN, target=1, bullets=2), 1: mv(1, GUN, target=0, bullets=2), 2: mv(2, BULLET)})
        self.assertTrue(g.players[0].alive)
        self.assertTrue(g.players[1].alive)

    def test_shield_blocks_one_and_two_but_not_five(self):
        g = state(bullets=(1, 0, 0))
        resolve_turn(g, {0: mv(0, GUN, target=1, bullets=1), 1: mv(1, SHIELD), 2: mv(2, BULLET)})
        self.assertTrue(g.players[1].alive)

        g = state(bullets=(2, 0, 0))
        resolve_turn(g, {0: mv(0, GUN, target=1, bullets=2), 1: mv(1, SHIELD), 2: mv(2, BULLET)})
        self.assertTrue(g.players[1].alive)

        g = state(bullets=(5, 0, 0))
        resolve_turn(g, {0: mv(0, GUN, target=1, bullets=5), 1: mv(1, SHIELD), 2: mv(2, BULLET)})
        self.assertFalse(g.players[1].alive)

    def test_two_guns_always_kill_even_with_shield(self):
        g = state(bullets=(1, 1, 0))
        resolve_turn(g, {0: mv(0, GUN, target=2, bullets=1), 1: mv(1, GUN, target=2, bullets=1), 2: mv(2, SHIELD)})
        self.assertFalse(g.players[2].alive)

    def test_cycle_all_die_draw(self):
        g = state(bullets=(1, 1, 1))
        resolve_turn(g, {0: mv(0, GUN, target=1, bullets=1), 1: mv(1, GUN, target=2, bullets=1), 2: mv(2, GUN, target=0, bullets=1)})
        self.assertEqual(g.winner, "draw")


class PurifyTests(unittest.TestCase):
    def test_purify_offsets_clear(self):
        g = state(bullets=(0, 3, 0))
        resolve_turn(g, {0: mv(0, CLEAR, target=1), 1: mv(1, PURIFY), 2: mv(2, BULLET)})
        self.assertEqual(g.players[1].bullets, 3)
        self.assertTrue(g.clear_used)

    def test_purify_removes_seal(self):
        g = state(bullets=(0, 1, 0))
        # 甲封印乙的“子弹”
        resolve_turn(g, {0: mv(0, SEAL, target=1), 1: mv(1, BULLET), 2: mv(2, BULLET)})
        self.assertIn(BULLET, g.players[1].sealed)
        # 乙出净化，封印一并解除
        resolve_turn(g, {0: mv(0, BULLET), 1: mv(1, PURIFY), 2: mv(2, BULLET)})
        self.assertNotIn(BULLET, g.players[1].sealed)

    def test_purify_removes_photo(self):
        g = state(bullets=(1, 0, 0))
        resolve_turn(g, {0: mv(0, PHOTO, target=1), 1: mv(1, BULLET), 2: mv(2, BULLET)})
        self.assertEqual(g.players[1].photo, BULLET)
        resolve_turn(g, {0: mv(0, BULLET), 1: mv(1, PURIFY), 2: mv(2, BULLET)})
        self.assertIsNone(g.players[1].photo)

    def test_purify_accumulates_mark_once(self):
        g = state()
        resolve_turn(g, {0: mv(0, PURIFY), 1: mv(1, BULLET), 2: mv(2, BULLET)})
        self.assertTrue(g.players[0].purify_mark)
        resolve_turn(g, {0: mv(0, PURIFY), 1: mv(1, BULLET), 2: mv(2, BULLET)})
        self.assertTrue(g.players[0].purify_mark)

    def test_purify_mark_blocks_next_lure(self):
        g = state()
        resolve_turn(g, {0: mv(0, PURIFY), 1: mv(1, BULLET), 2: mv(2, BULLET)})
        self.assertTrue(g.players[0].purify_mark)
        resolve_turn(g, {0: mv(0, BULLET), 1: mv(1, LURE, target=0), 2: mv(2, BULLET)})
        self.assertFalse(g.players[0].purify_mark)
        self.assertNotIn(1, g.players[0].lures)


class EconomyTests(unittest.TestCase):
    def test_loan_then_clear_same_turn(self):
        g = state()
        resolve_turn(g, {0: mv(0, LOAN), 1: mv(1, CLEAR, target=0), 2: mv(2, BULLET)})
        self.assertEqual(g.players[0].bullets, 0)
        self.assertEqual(g.players[0].debt, 2)

    def test_bullet_pays_debt_first(self):
        g = state()
        resolve_turn(g, {0: mv(0, LOAN), 1: mv(1, BULLET), 2: mv(2, BULLET)})
        self.assertEqual(g.players[0].bullets, 2)
        self.assertEqual(g.players[0].debt, 2)
        resolve_turn(g, {0: mv(0, BULLET), 1: mv(1, BULLET), 2: mv(2, BULLET)})
        self.assertEqual(g.players[0].bullets, 2)
        self.assertEqual(g.players[0].debt, 1)


class PunchIntimidateTests(unittest.TestCase):
    def test_punch_on_shield_rebounds(self):
        g = state()
        resolve_turn(g, {0: mv(0, PUNCH, target=1), 1: mv(1, SHIELD), 2: mv(2, BULLET)})
        self.assertEqual(g.players[1].injury, 0)
        self.assertEqual(g.players[0].injury, 1)

    def test_punch_hits_elsewhere(self):
        g = state()
        resolve_turn(g, {0: mv(0, PUNCH, target=1), 1: mv(1, BULLET), 2: mv(2, BULLET)})
        self.assertEqual(g.players[1].injury, 1)

    def test_intimidate_hits_shield(self):
        g = state()
        resolve_turn(g, {0: mv(0, INTIMIDATE, target=1), 1: mv(1, SHIELD), 2: mv(2, BULLET)})
        self.assertEqual(g.players[1].fear, 1)

    def test_three_fear_kills(self):
        g = state()
        for _ in range(3):
            resolve_turn(g, {0: mv(0, INTIMIDATE, target=1), 1: mv(1, SHIELD), 2: mv(2, BULLET)})
        self.assertFalse(g.players[1].alive)


class SealPhotoLureJokerTests(unittest.TestCase):
    def test_seal_bans_targets_card_next_turn(self):
        g = state(bullets=(0, 1, 0))
        resolve_turn(g, {0: mv(0, SEAL, target=1), 1: mv(1, BULLET), 2: mv(2, BULLET)})
        self.assertIn(BULLET, g.players[1].sealed)
        self.assertEqual(g.players[1].bullets, 2)
        resolve_turn(g, {0: mv(0, BULLET), 1: mv(1, BULLET), 2: mv(2, BULLET)})
        # 乙的“子弹”被封印，视为空气，没有加弹
        self.assertEqual(g.players[1].bullets, 2)

    def test_photo_locks_card_next_turn(self):
        g = state(bullets=(1, 0, 0))
        resolve_turn(g, {0: mv(0, PHOTO, target=1), 1: mv(1, BULLET), 2: mv(2, BULLET)})
        self.assertEqual(g.players[1].photo, BULLET)
        self.assertEqual(g.players[0].bullets, 0)
        resolve_turn(g, {0: mv(0, BULLET), 1: mv(1, SHIELD), 2: mv(2, BULLET)})
        # 乙被锁“子弹”，出盾视为空气，不产生盾
        self.assertEqual(g.players[1].bullets, 1)

    def test_lure_forces_punch_or_gun_or_purify(self):
        g = state(bullets=(0, 0, 0))
        resolve_turn(g, {0: mv(0, LURE, target=1), 1: mv(1, BULLET), 2: mv(2, BULLET)})
        self.assertIn(0, g.players[1].lures)
        self.assertEqual(g.players[1].bullets, 1)
        resolve_turn(g, {0: mv(0, BULLET), 1: mv(1, BULLET), 2: mv(2, BULLET)})
        # 乙违背勾引：子弹视为空气，不加弹
        self.assertEqual(g.players[1].bullets, 1)

    def test_joker_bounces_clear_back(self):
        g = state(bullets=(5, 0, 0))
        resolve_turn(g, {0: mv(0, CLEAR, target=1), 1: mv(1, JOKER), 2: mv(2, BULLET)})
        # 清空被 joker 弹回给甲
        self.assertEqual(g.players[0].bullets, 0)
        self.assertEqual(g.players[1].bullets, 0)


if __name__ == "__main__":
    unittest.main()
