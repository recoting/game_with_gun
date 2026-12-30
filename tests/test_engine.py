# -*- coding: utf-8 -*-
"""引擎回归测试：把规则书里的关键裁决都钉住。"""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from engine import GameState, Move, resolve_turn, gen_legal_moves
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
        self.assertEqual(g.players[0].clear_used, 1)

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

    def test_joker_redirects_clear_to_third_person(self):
        g = state(bullets=(5, 0, 3))
        resolve_turn(g, {0: mv(0, CLEAR, target=1), 1: mv(1, JOKER, redirect=2), 2: mv(2, BULLET)})
        # 清空被 joker 转给丙：丙先摸 1 弹再被清空，最终为 0
        self.assertEqual(g.players[2].bullets, 0)
        self.assertEqual(g.players[0].bullets, 5)

    def test_joker_redirect_lure_to_self(self):
        g = state()
        # 甲勾引乙，乙 joker 把勾引转回甲 → 甲勾引自己
        resolve_turn(g, {0: mv(0, LURE, target=1), 1: mv(1, JOKER, redirect=0), 2: mv(2, BULLET)})
        self.assertIn(0, g.players[0].lures)
        # 甲被自己勾引，只能打自己或净化；出拳头打自己 → 合法，自己受伤
        resolve_turn(g, {0: mv(0, PUNCH, target=0), 1: mv(1, BULLET), 2: mv(2, BULLET)})
        self.assertEqual(g.players[0].injury, 1)

    def test_joker_redirects_seal_to_new_target(self):
        g = state()
        # 甲封印乙，乙 joker 把封印转给丙 → 封印丙的子弹，而不是乙的 joker
        resolve_turn(g, {0: mv(0, SEAL, target=1), 1: mv(1, JOKER, redirect=2), 2: mv(2, BULLET)})
        self.assertNotIn(JOKER, g.players[1].sealed)
        self.assertIn(BULLET, g.players[2].sealed)

    def test_joker_chain_redirects_seal(self):
        g = state()
        # 封印经历乙→丙→乙，最终封印乙的 joker
        resolve_turn(g, {0: mv(0, SEAL, target=1), 1: mv(1, JOKER, redirect=2), 2: mv(2, JOKER, redirect=1)})
        self.assertIn(JOKER, g.players[1].sealed)
        self.assertNotIn(BULLET, g.players[2].sealed)

    def test_joker_redirects_photo_to_new_target(self):
        g = state(bullets=(1, 0, 0))
        # 甲拍照乙，乙 joker 把拍照转给丙 → 锁丙的子弹，乙不被锁
        resolve_turn(g, {0: mv(0, PHOTO, target=1), 1: mv(1, JOKER, redirect=2), 2: mv(2, BULLET)})
        self.assertIsNone(g.players[1].photo)
        self.assertEqual(g.players[2].photo, BULLET)

    def test_seal_and_photo_same_gesture_only_purify(self):
        g = state()
        # 甲封印乙的子弹
        resolve_turn(g, {0: mv(0, SEAL, target=1), 1: mv(1, BULLET), 2: mv(2, BULLET)})
        self.assertIn(BULLET, g.players[1].sealed)
        # 乙已被封子弹，但仍可被拍照锁子弹
        g.players[0].bullets = 1
        resolve_turn(g, {0: mv(0, PHOTO, target=1), 1: mv(1, BULLET), 2: mv(2, BULLET)})
        self.assertEqual(g.players[1].photo, BULLET)
        self.assertIn(BULLET, g.players[1].sealed)
        legal = {c.gesture for m in gen_legal_moves(g, 1) for c in m.cards}
        self.assertNotIn(BULLET, legal)
        self.assertIn(PURIFY, legal)

    def test_seal_and_photo_different_gesture_can_play_photo(self):
        g = state()
        resolve_turn(g, {0: mv(0, SEAL, target=1), 1: mv(1, BULLET), 2: mv(2, BULLET)})
        self.assertIn(BULLET, g.players[1].sealed)
        g.players[0].bullets = 1
        resolve_turn(g, {0: mv(0, PHOTO, target=1), 1: mv(1, SHIELD), 2: mv(2, BULLET)})
        self.assertEqual(g.players[1].photo, SHIELD)
        legal = {c.gesture for m in gen_legal_moves(g, 1) for c in m.cards}
        self.assertIn(SHIELD, legal)
        self.assertIn(PURIFY, legal)
        self.assertNotIn(BULLET, legal)


class LimitAndPriorityTests(unittest.TestCase):
    def test_each_player_can_loan_once(self):
        g = state()
        resolve_turn(g, {0: mv(0, LOAN), 1: mv(1, BULLET), 2: mv(2, BULLET)})
        self.assertEqual(g.players[0].bullets, 2)
        resolve_turn(g, {0: mv(0, BULLET), 1: mv(1, LOAN), 2: mv(2, BULLET)})
        # 借贷每人限 1 次：乙第一次使用合法
        self.assertEqual(g.players[1].bullets, 3)
        self.assertEqual(g.players[1].debt, 2)

    def test_same_player_second_loan_is_air(self):
        g = state()
        resolve_turn(g, {0: mv(0, LOAN), 1: mv(1, BULLET), 2: mv(2, BULLET)})
        self.assertEqual(g.players[0].bullets, 2)
        resolve_turn(g, {0: mv(0, LOAN), 1: mv(1, BULLET), 2: mv(2, BULLET)})
        # 甲第二次借贷视为空气
        self.assertEqual(g.players[0].bullets, 2)
        self.assertEqual(g.players[0].debt, 2)

    def test_each_player_can_clear_once(self):
        g = state(bullets=(0, 0, 2))
        resolve_turn(g, {0: mv(0, CLEAR, target=2), 1: mv(1, BULLET), 2: mv(2, BULLET)})
        self.assertEqual(g.players[2].bullets, 0)
        resolve_turn(g, {0: mv(0, BULLET), 1: mv(1, CLEAR, target=2), 2: mv(2, BULLET)})
        # 乙第一次清空也合法：丙摸到 1 后被清到 0
        self.assertEqual(g.players[2].bullets, 0)

    def test_same_player_second_clear_is_air(self):
        g = state(bullets=(0, 0, 2))
        resolve_turn(g, {0: mv(0, CLEAR, target=2), 1: mv(1, BULLET), 2: mv(2, BULLET)})
        self.assertEqual(g.players[2].bullets, 0)
        resolve_turn(g, {0: mv(0, CLEAR, target=2), 1: mv(1, BULLET), 2: mv(2, BULLET)})
        # 甲第二次清空视为空气：丙摸到 1 后保留
        self.assertEqual(g.players[2].bullets, 1)

    def test_seal_is_reusable(self):
        g = state()
        resolve_turn(g, {0: mv(0, SEAL, target=1), 1: mv(1, BULLET), 2: mv(2, BULLET)})
        self.assertIn(BULLET, g.players[1].sealed)
        resolve_turn(g, {0: mv(0, BULLET), 1: mv(1, SEAL, target=2), 2: mv(2, BULLET)})
        self.assertIn(BULLET, g.players[2].sealed)

    def test_photo_without_bullet_is_air(self):
        g = state(bullets=(0, 0, 0))
        resolve_turn(g, {0: mv(0, PHOTO, target=1), 1: mv(1, BULLET), 2: mv(2, BULLET)})
        self.assertIsNone(g.players[1].photo)
        self.assertTrue(g.players[0].alive)

    def test_purify_offsets_and_removes_together(self):
        g = state(bullets=(0, 1, 0))
        resolve_turn(g, {0: mv(0, SEAL, target=1), 1: mv(1, BULLET), 2: mv(2, BULLET)})
        self.assertIn(BULLET, g.players[1].sealed)
        # 乙身上有封印，同时本回合又被甲勾引：出净化①抵消勾引、②解除封印，两者同时发生
        resolve_turn(g, {0: mv(0, LURE, target=1), 1: mv(1, PURIFY), 2: mv(2, BULLET)})
        self.assertNotIn(BULLET, g.players[1].sealed)
        self.assertNotIn(0, g.players[1].lures)
        self.assertFalse(g.players[1].purify_mark)

    def test_multiple_lures_force_purify(self):
        g = state()
        resolve_turn(g, {0: mv(0, LURE, target=2), 1: mv(1, LURE, target=2), 2: mv(2, BULLET)})
        self.assertEqual(g.players[2].lures, {0, 1})
        # 丙被两人勾引，出拳头打甲也违背勾引，视为空气
        resolve_turn(g, {0: mv(0, BULLET), 1: mv(1, BULLET), 2: mv(2, PUNCH, target=0)})
        self.assertEqual(g.players[0].injury, 0)


class NPlayerTests(unittest.TestCase):
    def test_two_player_gun_wins(self):
        g = GameState(["甲", "乙"])
        g.players[0].bullets = 1
        resolve_turn(g, {0: mv(0, GUN, target=1, bullets=1), 1: mv(1, BULLET)})
        self.assertFalse(g.players[1].alive)
        self.assertEqual(g.winner, 0)

    def test_four_player_multi_aim_kills_even_with_shield(self):
        g = GameState(["甲", "乙", "丙", "丁"])
        g.players[0].bullets = 1
        g.players[1].bullets = 1
        resolve_turn(g, {
            0: mv(0, GUN, target=3, bullets=1),
            1: mv(1, GUN, target=3, bullets=1),
            2: mv(2, BULLET),
            3: mv(3, SHIELD),
        })
        self.assertFalse(g.players[3].alive)


if __name__ == "__main__":
    unittest.main()
