# -*- coding: utf-8 -*-
"""电脑玩家：先保证不出昏招，再按一套简单权重选牌。

这是初版 AI，足够单机试玩；以后要更聪明，只需替换 bot_choose。
"""

import random

from gestures import (
    BULLET, SHIELD, GUN, LURE, PURIFY, INTIMIDATE, CLEAR,
    LOAN, PUNCH, JOKER, SEAL, PHOTO,
)
from engine import Move, gen_legal_moves


def bot_choose(state, pid, rng=None):
    """从所有合法出牌里按权重选一张。"""
    rng = rng or random
    moves = gen_legal_moves(state, pid)
    if not moves:
        return None
    p = state.players[pid]

    scored = []
    for mv in moves:
        c = mv.cards[0]
        g = c.gesture
        if g == BULLET:
            w = 34 if p.bullets == 0 else 14
        elif g == LOAN:
            w = 55
        elif g == GUN:
            w = 42 if p.bullets >= 2 else 24
            w += (c.bullets - 1) * 10   # 子弹够时更倾向打 2 发 / 5 发
        elif g == SHIELD:
            w = 17
        elif g == PUNCH:
            w = 20
        elif g == CLEAR:
            w = 18 if state.players[c.target].bullets > 0 else 3
        elif g == LURE:
            w = 14
        elif g == SEAL:
            w = 12
        elif g == PHOTO:
            w = 10
        elif g == INTIMIDATE:
            w = 9
        elif g == PURIFY:
            w = 12 if (p.sealed or p.photo is not None or p.lures) else 5
        elif g == JOKER:
            w = 8
        else:
            w = 6
        scored.append((w, mv))

    total = sum(w for w, _ in scored)
    r = rng.random() * total
    for w, mv in scored:
        r -= w
        if r <= 0:
            return mv
    return scored[-1][1]
