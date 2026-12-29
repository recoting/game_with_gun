# -*- coding: utf-8 -*-
"""枪手博弈 · 规则引擎（纯逻辑，与界面解耦）。

引擎只负责：给定一回合所有人暗选的手势，按九阶段把结果算出来。
它不关心界面、不关心联机——任何外壳只要把“谁出了什么牌”收集齐，
交给 resolve_turn() 即可，所以以后做联网时这套逻辑原样复用。
"""

from gestures import (
    BULLET, SHIELD, GUN, LURE, PURIFY, INTIMIDATE, CLEAR,
    LOAN, PUNCH, JOKER, SEAL, PHOTO,
    TARGET_GESTURES, OFFSET_GESTURES, STATUS_GESTURES, gesture_name,
)

INJURY_DEATH = 5
FEAR_DEATH = 3
MAX_ROUNDS = 200
MIN_PLAYERS = 2
MAX_PLAYERS = 8


class Player:
    __slots__ = ("idx", "name", "alive", "bullets", "injury", "fear",
                 "debt", "sealed", "photo", "lures", "purify_mark")

    def __init__(self, idx, name):
        self.idx = idx
        self.name = name
        self.alive = True
        self.bullets = 0
        self.injury = 0
        self.fear = 0
        self.debt = 0
        self.sealed = set()       # 被封印的手势编号集合
        self.photo = None         # 被拍照锁定的手势编号
        self.lures = set()        # 本回合对我施加勾引的人
        self.purify_mark = False  # 净化累计标记（上限 1）

    def public(self):
        return {
            "idx": self.idx,
            "name": self.name,
            "alive": self.alive,
            "bullets": self.bullets,
            "injury": self.injury,
            "fear": self.fear,
            "debt": self.debt,
            "sealed": sorted(self.sealed),
            "photo": self.photo,
            "lures": sorted(self.lures),
            "purify_mark": self.purify_mark,
        }


class Move:
    __slots__ = ("player", "gesture", "target", "bullets", "redirect")

    def __init__(self, player, gesture, target=None, bullets=None, redirect=None):
        self.player = player
        self.gesture = gesture
        self.target = target          # 枪/勾引/恐吓/清空/拳头/封印/拍照的目标
        self.bullets = bullets        # 枪：1/2/5
        self.redirect = redirect      # joker：转第三人（可选）

    def as_dict(self):
        return {
            "player": self.player,
            "gesture": self.gesture,
            "target": self.target,
            "bullets": self.bullets,
            "redirect": self.redirect,
        }


class GameState:
    def __init__(self, names):
        if not (MIN_PLAYERS <= len(names) <= MAX_PLAYERS):
            raise ValueError(f"玩家人数需在 {MIN_PLAYERS}-{MAX_PLAYERS} 之间")
        self.players = [Player(i, n) for i, n in enumerate(names)]
        self.round = 1
        self.loan_used = False
        self.clear_used = False
        self.seal_used = False
        self.winner = None           # None / 0..2 / "draw"
        self.last_reveal = None
        self.last_log = []

    def alive(self):
        return [p for p in self.players if p.alive]

    def to_dict(self):
        return {
            "round": self.round,
            "winner": self.winner,
            "players": [p.public() for p in self.players],
            "loan_used": self.loan_used,
            "clear_used": self.clear_used,
            "seal_used": self.seal_used,
            "last_reveal": self.last_reveal,
            "last_log": self.last_log,
        }


def _valid_target(state, self_idx, target, alive):
    if target is None:
        return False
    if target == self_idx:
        return False
    if target < 0 or target >= len(state.players):
        return False
    return target in alive


def classify_move(state, move, alive=None):
    """判定一张牌的合法性，不修改状态。

    返回 (status, reason)，status ∈ {'valid', 'air', 'explosion'}。
    explosion 表示“子弹不足仍出枪 → 炸膛立死”。
    """
    if alive is None:
        alive = {p.idx for p in state.players if p.alive}
    p = state.players[move.player]
    g = move.gesture

    # 勾引约束：被勾引者本回合必须对勾引者出拳头/枪，或出净化
    if p.lures:
        lurers = p.lures
        compliant = (g == PURIFY) or (
            g in (PUNCH, GUN) and len(lurers) == 1 and move.target in lurers)
        if not compliant:
            return "air", "违背勾引"

    # 被封印
    if g in p.sealed:
        return "air", "出被封印的手势"

    # 被拍照锁定（出净化例外）
    if p.photo is not None and g != p.photo and g != PURIFY:
        return "air", "被拍照锁定"

    if g == GUN:
        if move.bullets not in (1, 2, 5):
            return "air", "枪发数非法"
        if not _valid_target(state, move.player, move.target, alive):
            return "air", "枪没有合法目标"
        if p.bullets < move.bullets:
            return "explosion", "子弹不足仍出枪"
        return "valid", ""

    if g == PHOTO:
        if not _valid_target(state, move.player, move.target, alive):
            return "air", "拍照没有合法目标"
        if p.bullets < 1:
            return "air", "无弹出拍照（不炸膛）"
        return "valid", ""

    if g in (LURE, INTIMIDATE, CLEAR, PUNCH, SEAL):
        if not _valid_target(state, move.player, move.target, alive):
            return "air", "没有合法目标"
        if g == CLEAR and state.clear_used:
            return "air", "清空全局限 1 次"
        if g == SEAL and state.seal_used:
            return "air", "封印全局限 1 次"
        return "valid", ""

    if g == LOAN:
        if state.loan_used:
            return "air", "借贷全局限 1 次"
        return "valid", ""

    if g in (BULLET, SHIELD, PURIFY, JOKER):
        return "valid", ""

    return "air", "未知手势"


def gen_legal_moves(state, pid):
    """生成某玩家当前所有“不炸膛、不落空”的合法出牌。"""
    p = state.players[pid]
    if not p.alive:
        return []
    alive = {x.idx for x in state.players if x.alive}
    opps = [x.idx for x in state.players if x.alive and x.idx != pid]
    out = []
    for g in range(1, 13):
        if g == GUN:
            for t in opps:
                for b in (1, 2, 5):
                    mv = Move(pid, g, target=t, bullets=b)
                    if classify_move(state, mv, alive)[0] == "valid":
                        out.append(mv)
        elif g in TARGET_GESTURES:
            for t in opps:
                mv = Move(pid, g, target=t)
                if classify_move(state, mv, alive)[0] == "valid":
                    out.append(mv)
        else:
            mv = Move(pid, g)
            if classify_move(state, mv, alive)[0] == "valid":
                out.append(mv)
    return out


def legal_summary(state, pid):
    """把某玩家可出的牌归纳成给界面用的小表。"""
    moves = gen_legal_moves(state, pid)
    agg = {}
    for mv in moves:
        g = mv.gesture
        e = agg.setdefault(g, {"targets": [], "bullets": [], "redirects": []})
        if mv.target is not None and mv.target not in e["targets"]:
            e["targets"].append(mv.target)
        if mv.bullets is not None and mv.bullets not in e["bullets"]:
            e["bullets"].append(mv.bullets)
    p = state.players[pid]
    opps = [x.idx for x in state.players if x.alive and x.idx != pid]
    if JOKER in agg:
        agg[JOKER]["redirects"] = opps
    out = []
    for g in sorted(agg):
        out.append({
            "gesture": g,
            "targets": sorted(agg[g]["targets"]),
            "bullets": sorted(agg[g]["bullets"]),
            "redirects": sorted(agg[g]["redirects"]),
        })
    return out


class _Rec:
    __slots__ = ("move", "status", "reason", "cancelled", "gun_disabled")

    def __init__(self, move):
        self.move = move
        self.status = "air"
        self.reason = ""
        self.cancelled = False
        self.gun_disabled = False


def resolve_turn(state, moves):
    """结算一回合。moves: {player_idx: Move}。

    返回 {'reveal': [...], 'log': [...]}；同时就地更新 state。
    """
    log = []
    n = len(state.players)

    # 回合开始：清掉“勾引者已死”的勾引标记
    alive_now = {p.idx for p in state.players if p.alive}
    for p in state.players:
        if p.alive:
            p.lures = {l for l in p.lures if l in alive_now}

    # 阶段①②：亮牌 + 非法判定
    # 全局限 1 次的牌（借贷/清空/封印）若同回合被多人抢出，按下标靠前者生效。
    recs = []
    alive_at_reveal = set(alive_now)
    for idx in sorted(alive_at_reveal):
        p = state.players[idx]
        mv = moves.get(idx)
        if mv is None or mv.gesture is None:
            rec = _Rec(Move(idx, None))
            rec.status = "air"
            rec.reason = "未出牌"
            recs.append(rec)
            log.append(f"【{p.name}】未出牌，视为空气。")
            continue
        rec = _Rec(mv)
        status, reason = classify_move(state, mv, alive=alive_at_reveal)
        rec.status = status
        rec.reason = reason
        g = mv.gesture
        if status == "explosion":
            p.alive = False
            log.append(f"【{p.name}】{reason}，炸膛立死！")
        elif status == "air":
            log.append(f"【{p.name}】{reason}，出牌视为空气。")
        else:
            # 合法：当场付耗弹、消耗“全局限 1 次”的次数
            if g == GUN:
                p.bullets -= mv.bullets
            elif g == PHOTO:
                p.bullets -= 1
            elif g == LOAN:
                state.loan_used = True
            elif g == CLEAR:
                state.clear_used = True
            elif g == SEAL:
                state.seal_used = True
        recs.append(rec)

    # 阶段③：净化结算（三态，只执行最先满足的一档）
    status_ops = [rec for rec in recs
                  if rec.status == "valid" and rec.move.gesture in OFFSET_GESTURES]
    for rec in recs:
        if rec.status == "valid" and rec.move.gesture == PURIFY:
            p = state.players[rec.move.player]
            hit = [op for op in status_ops if op.move.target == rec.move.player]
            if hit:
                for op in hit:
                    op.cancelled = True
                log.append(f"【{p.name}】净化·抵消：本回合针对他的状态操作全部无效。")
            elif p.sealed or p.photo is not None or p.lures:
                marks = []
                if p.sealed:
                    marks.append("封印")
                if p.photo is not None:
                    marks.append("拍照")
                if p.lures:
                    marks.append("勾引")
                p.sealed.clear()
                p.photo = None
                p.lures.clear()
                log.append(f"【{p.name}】净化·解除：解除 {'、'.join(marks)}。")
            else:
                if not p.purify_mark:
                    p.purify_mark = True
                    log.append(f"【{p.name}】净化·累计：获得 1 层净化标记。")
                else:
                    log.append(f"【{p.name}】净化·累计：已有净化标记，维持 1 层。")

    # 阶段④：对枪配对（只算互指；5 > 2 > 1；同发互消）
    guns = [rec for rec in recs
            if rec.status == "valid" and rec.move.gesture == GUN]
    for i in range(len(guns)):
        for j in range(i + 1, len(guns)):
            a, b = guns[i], guns[j]
            if a.move.target == b.move.player and b.move.target == a.move.player:
                an = state.players[a.move.player].name
                bn = state.players[b.move.player].name
                if a.move.bullets > b.move.bullets:
                    b.gun_disabled = True
                    log.append(f"对枪：{an} 的 {a.move.bullets} 发压过 {bn} 的 {b.move.bullets} 发。")
                elif b.move.bullets > a.move.bullets:
                    a.gun_disabled = True
                    log.append(f"对枪：{bn} 的 {b.move.bullets} 发压过 {an} 的 {a.move.bullets} 发。")
                else:
                    a.gun_disabled = True
                    b.gun_disabled = True
                    log.append(f"对枪：{an} 与 {bn} 同 {a.move.bullets} 发，互消哑火。")

    # 阶段⑤⑥：盾判定 + 命中与死亡
    shields = {rec.move.player for rec in recs
               if rec.status == "valid" and rec.move.gesture == SHIELD}
    active_guns = [rec for rec in guns if not rec.gun_disabled]
    incoming = {}
    for rec in active_guns:
        incoming.setdefault(rec.move.target, []).append(rec)
    deaths = set()
    for target_idx, glist in incoming.items():
        t = state.players[target_idx]
        if len(glist) >= 2:
            deaths.add(target_idx)
            shooters = "、".join(state.players[g.move.player].name for g in glist)
            log.append(f"【{t.name}】被 {len(glist)} 人同时瞄准（{shooters}），无论出多少发都必死。")
        else:
            rec = glist[0]
            shooter = state.players[rec.move.player].name
            if target_idx in shields and rec.move.bullets <= 2:
                log.append(f"【{t.name}】出盾，挡下 {shooter} 的 {rec.move.bullets} 发枪。")
            else:
                deaths.add(target_idx)
                if target_idx in shields:
                    log.append(f"【{t.name}】的盾被 {rec.move.bullets} 发枪击破，命中即死。")
                else:
                    log.append(f"【{t.name}】被 {shooter} 的 {rec.move.bullets} 发枪命中，死亡。")
    for idx in deaths:
        state.players[idx].alive = False

    # 阶段⑦：死者手势作废（已射出的枪除外）
    for rec in recs:
        if (not state.players[rec.move.player].alive
                and rec.move.gesture != GUN
                and rec.status == "valid"):
            rec.cancelled = True
            log.append(f"【{state.players[rec.move.player].name}】已死，其 {gesture_name(rec.move.gesture)} 作废。")

    # 亮牌快照（之后 joker 会改目标，界面仍显示原目标）
    reveal = []
    for rec in recs:
        mv = rec.move
        reveal.append({
            "player": mv.player,
            "name": state.players[mv.player].name,
            "gesture": mv.gesture,
            "target": mv.target,
            "bullets": mv.bullets,
            "redirect": mv.redirect,
            "status": rec.status,
            "reason": rec.reason,
            "cancelled": rec.cancelled,
        })

    # 阶段⑧：存活者结算
    alive_stage8 = {p.idx for p in state.players if p.alive}

    # 8.0 joker：转嫁施加于自己的状态类手势
    jokers = [rec for rec in recs
              if rec.status == "valid" and not rec.cancelled
              and rec.move.gesture == JOKER]
    active_ops = [rec for rec in recs
                  if rec.status == "valid" and not rec.cancelled
                  and rec.move.gesture in STATUS_GESTURES]
    for jrec in jokers:
        jp = state.players[jrec.move.player]
        for op in active_ops:
            if op.move.target == jrec.move.player:
                new_target = jrec.move.redirect
                if (new_target is None or new_target not in alive_stage8
                        or new_target == jrec.move.player):
                    new_target = op.move.player
                op.move.target = new_target
                log.append(
                    f"【{jp.name}】joker 转嫁：把 {state.players[op.move.player].name} "
                    f"的 {gesture_name(op.move.gesture)} 转给 {state.players[new_target].name}。")

    # 8.1 子弹（先还债）
    for rec in recs:
        if rec.status == "valid" and not rec.cancelled and rec.move.gesture == BULLET:
            p = state.players[rec.move.player]
            if p.debt > 0:
                p.debt -= 1
                log.append(f"【{p.name}】摸弹先还债，欠弹剩 {p.debt}。")
            else:
                p.bullets += 1
                log.append(f"【{p.name}】获得 1 颗子弹（共 {p.bullets} 颗）。")

    # 8.2 借贷（+2 弹，欠 2 弹）
    for rec in recs:
        if rec.status == "valid" and not rec.cancelled and rec.move.gesture == LOAN:
            p = state.players[rec.move.player]
            p.bullets += 2
            p.debt += 2
            log.append(f"【{p.name}】借贷 +2 弹（欠 {p.debt} 弹）。")

    # 8.3 清空（在借贷之后）
    for rec in recs:
        if rec.status == "valid" and not rec.cancelled and rec.move.gesture == CLEAR:
            t = state.players[rec.move.target]
            t.bullets = 0
            log.append(f"【{state.players[rec.move.player].name}】清空了【{t.name}】的全部子弹。")

    # 8.4 状态：恐吓
    for rec in recs:
        if rec.status == "valid" and not rec.cancelled and rec.move.gesture == INTIMIDATE:
            t = state.players[rec.move.target]
            if t.alive and rec.move.target in shields:
                t.fear += 1
                log.append(f"【{t.name}】出盾被恐吓，恐惧 +1（共 {t.fear} 层）。")
            else:
                log.append(f"【{state.players[rec.move.player].name}】的恐吓落空。")

    # 8.5 拳头
    for rec in recs:
        if rec.status == "valid" and not rec.cancelled and rec.move.gesture == PUNCH:
            t = state.players[rec.move.target]
            p = state.players[rec.move.player]
            if not t.alive:
                log.append(f"【{p.name}】的拳头落空（目标已死）。")
            elif rec.move.target in shields:
                p.injury += 1
                log.append(f"【{p.name}】拳头打中盾，伤势反弹给自己（{p.injury} 层）。")
            else:
                t.injury += 1
                log.append(f"【{t.name}】被拳头打中，伤势 +1（共 {t.injury} 层）。")

    # 8.6 挂标记：先清旧勾引，再挂新勾引 / 封印 / 拍照
    for p in state.players:
        p.lures.clear()

    rec_by_player = {rec.move.player: rec for rec in recs}

    for rec in recs:
        if rec.status == "valid" and not rec.cancelled and rec.move.gesture == LURE:
            t = state.players[rec.move.target]
            if not t.alive:
                continue
            if t.purify_mark:
                t.purify_mark = False
                log.append(f"【{t.name}】用净化标记抵消了【{state.players[rec.move.player].name}】的勾引。")
            else:
                t.lures.add(rec.move.player)
                log.append(f"【{t.name}】被【{state.players[rec.move.player].name}】勾引。")

    for rec in recs:
        if rec.status == "valid" and not rec.cancelled and rec.move.gesture == SEAL:
            t = state.players[rec.move.target]
            if not t.alive:
                continue
            tgest = rec_by_player[rec.move.target].move.gesture
            if tgest == PURIFY:
                log.append(f"【{state.players[rec.move.player].name}】的封印不能指定净化，落空。")
            elif t.photo is not None:
                log.append(f"【{state.players[rec.move.player].name}】的封印与拍照不可共存，落空。")
            else:
                t.sealed.add(tgest)
                log.append(f"【{t.name}】被封印了【{gesture_name(tgest)}】，此后不可再出。")

    for rec in recs:
        if rec.status == "valid" and not rec.cancelled and rec.move.gesture == PHOTO:
            t = state.players[rec.move.target]
            if not t.alive:
                continue
            if t.sealed:
                log.append(f"【{state.players[rec.move.player].name}】的拍照与封印不可共存，落空。")
            else:
                tgest = rec_by_player[rec.move.target].move.gesture
                t.photo = tgest
                log.append(f"【{t.name}】被拍照锁定为【{gesture_name(tgest)}】。")

    # 阶段⑨：累计与胜负
    for p in state.players:
        if p.alive:
            if p.injury >= INJURY_DEATH:
                p.alive = False
                log.append(f"【{p.name}】伤势达到 {INJURY_DEATH} 层，死亡。")
            elif p.fear >= FEAR_DEATH:
                p.alive = False
                log.append(f"【{p.name}】恐惧达到 {FEAR_DEATH} 层，死亡。")

    survivors = [p for p in state.players if p.alive]
    if len(survivors) == 1:
        state.winner = survivors[0].idx
        log.append(f"【{survivors[0].name}】获胜！")
    elif len(survivors) == 0:
        state.winner = "draw"
        log.append("全部死亡，本局平局。")

    state.round += 1
    if state.winner is None and state.round > MAX_ROUNDS:
        state.winner = "draw"
        log.append(f"回合数超过 {MAX_ROUNDS} 上限，平局。")
    state.last_reveal = reveal
    state.last_log = log
    return {"reveal": reveal, "log": log}
