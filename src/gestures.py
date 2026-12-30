# -*- coding: utf-8 -*-
"""手势数据层：12 张手势的编号、名称、耗弹、效果与限制。

引擎只读这张表，不把手势写死在结算逻辑里；以后改数值、改文案、
加手势都尽量只动这里。
"""

BULLET = 1
SHIELD = 2
GUN = 3
LURE = 4
PURIFY = 5
INTIMIDATE = 6
CLEAR = 7
LOAN = 8
PUNCH = 9
JOKER = 10
SEAL = 11
PHOTO = 12

# 需要指定目标的手势
TARGET_GESTURES = {GUN, LURE, INTIMIDATE, CLEAR, PUNCH, SEAL, PHOTO}

# 净化 ①档可抵消的“针对自己的状态操作”
OFFSET_GESTURES = {LURE, INTIMIDATE, CLEAR, SEAL, PHOTO}

# joker 可转嫁的“状态类手势”（按规则书的手势总表归类）
STATUS_GESTURES = {LURE, INTIMIDATE, CLEAR, SEAL, PHOTO}

GESTURES = {
    BULLET: {
        "name": "子弹",
        "cost": 0,
        "brief": "摸一颗弹",
        "desc": "获得 1 颗子弹；有欠弹时先还债。",
    },
    SHIELD: {
        "name": "盾",
        "cost": 0,
        "brief": "挡 1 发、2 发枪",
        "desc": "抵挡 1 发、2 发枪，可无限连出；5 发破盾；拳头打盾反弹。",
    },
    GUN: {
        "name": "枪",
        "cost": "1 / 2 / 5",
        "brief": "命中即死，5 发破盾",
        "desc": "指向一名对手，命中即死；5 发破盾；一把枪只指一人。",
    },
    LURE: {
        "name": "勾引",
        "cost": 0,
        "brief": "逼对方下回合出拳 / 枪 / 净化",
        "desc": "下回合目标须对勾引者出拳头或枪，或出净化。",
    },
    PURIFY: {
        "name": "净化",
        "cost": 0,
        "brief": "抵消 / 解除 / 累计，三选一",
        "desc": "①抵消针对你的状态操作与②解除自身封印/拍照/勾引可同时发生；①②都没有时才③累计 1 层净化标记。",
    },
    INTIMIDATE: {
        "name": "恐吓",
        "cost": 0,
        "brief": "打盾，叠恐惧，3 层死",
        "desc": "仅当目标本回合出盾时命中，叠 1 层恐惧。",
    },
    CLEAR: {
        "name": "清空",
        "cost": 0,
        "brief": "清光对手存量弹，限 1 次",
        "desc": "清空一名对手的全部存量子弹；全局限 1 次；在借贷之后结算。",
    },
    LOAN: {
        "name": "借贷",
        "cost": 0,
        "brief": "先拿 2 弹，欠 2 弹，限 1 次",
        "desc": "立即 +2 弹，欠 2 弹；后续补弹先还债；全局限 1 次；所得当回合可被清空。",
    },
    PUNCH: {
        "name": "拳头",
        "cost": 0,
        "brief": "叠 1 层伤势，打盾反弹自己",
        "desc": "命中叠 1 层伤势；打中盾则伤势反弹给自己。",
    },
    JOKER: {
        "name": "joker",
        "cost": 0,
        "brief": "状态牌原路反弹",
        "desc": "将他人施加于你的状态类手势转嫁出去；默认反弹给施加者，转第三人须出牌时明示。",
    },
    SEAL: {
        "name": "封印",
        "cost": 0,
        "brief": "禁掉对方本回合出的手势",
        "desc": "禁掉目标本回合所出的那张手势，可被净化解除；不可封净化；不可与拍照共存于同一目标。",
    },
    PHOTO: {
        "name": "拍照",
        "cost": 1,
        "brief": "锁死对方只能出一张手势，耗 1 弹",
        "desc": "定格目标本回合所出的手势，此后其只能出此手势；被锁者可出净化自救；无弹视为空气不炸膛。",
    },
}


def gesture_name(gid):
    if gid is None:
        return "未出牌"
    return GESTURES[gid]["name"]
