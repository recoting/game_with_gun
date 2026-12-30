# -*- coding: utf-8 -*-
"""枪手博弈 · 规则引擎（纯逻辑，与界面解耦）。

支持两种模式：
- 基本模式：无职业，就是最初的规则。
- 职业模式：每人可选一个职业（共 16 个，编号 1–16）。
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

# 职业
JOB_NONE = 0
COWARD = 1
HUNTER = 2
DUAL_GUN = 3
BREEDER = 4
GREEDY = 5
SLEEPER = 6
ARROGANT = 7
PHOTOGRAPHER = 8
VOID = 9
RAGE = 10
CELEBRITY = 11
GLUTTONY = 12
CLOSER = 13
GINSENG = 14
PROPHET = 15
NIGHTMARE = 16

JOB_NAMES = {
    JOB_NONE: "无",
    COWARD: "胆小鬼",
    HUNTER: "猎人",
    DUAL_GUN: "双枪",
    BREEDER: "育种者",
    GREEDY: "贪婪",
    SLEEPER: "瞌睡者",
    ARROGANT: "傲慢",
    PHOTOGRAPHER: "拍照师",
    VOID: "虚空",
    RAGE: "暴怒",
    CELEBRITY: "名人",
    GLUTTONY: "暴食",
    CLOSER: "封闭者",
    GINSENG: "人参果",
    PROPHET: "先知",
    NIGHTMARE: "噩梦",
}

# 名人交换职业时，随职业一起转移的职业专属资源
JOB_RESOURCE_FIELDS = ("extra", "clear_used", "gluttony_absorbed",
                       "bullet_streak", "prophet_ready")

# 双枪可以双出的“单手手势”
SINGLE_HAND = {GUN, LURE, PUNCH, INTIMIDATE, JOKER}


def has_job(p, job):
    """双职业模式下，主职业或副职业命中即算拥有。"""
    return p.job == job or p.job2 == job


def job_display(p):
    names = []
    if p.job != JOB_NONE:
        names.append(JOB_NAMES.get(p.job, "?"))
    if p.job2 != JOB_NONE and p.job2 != p.job:
        names.append(JOB_NAMES.get(p.job2, "?"))
    return "+".join(names) if names else "无"


def _lose_life(p, log, reason, killer=None):
    if not p.alive:
        return
    if p.lives > 0:
        p.lives -= 1
        log.append(f"【{p.name}】{reason}，失去 1 条命（剩余 {p.lives} 条）。")
    if p.lives <= 0:
        p.alive = False
        p.death_cause = reason
        p.killed_by = killer
        log.append(f"【{p.name}】出局。")


class Card:
    __slots__ = ("gesture", "target", "bullets", "redirect")

    def __init__(self, gesture, target=None, bullets=None, redirect=None):
        self.gesture = gesture
        self.target = target
        self.bullets = bullets
        self.redirect = redirect

    def as_dict(self):
        return {
            "gesture": self.gesture,
            "target": self.target,
            "bullets": self.bullets,
            "redirect": self.redirect,
        }


class Player:
    __slots__ = ("idx", "name", "alive", "bullets", "injury", "fear",
                 "debt", "sealed", "photo", "lures", "purify_mark",
                 "job", "job2", "extra", "greedy_streak", "arrogant_success",
                 "rage", "clear_used", "loan_used", "gluttony_absorbed",
                 "ginseng_counts", "bullet_streak", "prophet_ready",
                 "prophet_active", "prev_gun", "lives",
                 "death_cause", "killed_by")

    def __init__(self, idx, name, job=JOB_NONE, job2=JOB_NONE):
        self.idx = idx
        self.name = name
        self.alive = True
        self.lives = 1
        self.death_cause = ""
        self.killed_by = None
        self.bullets = 0
        self.injury = 0
        self.fear = 0
        self.debt = 0
        self.sealed = set()
        self.photo = None
        self.lures = set()
        self.purify_mark = False
        self.job = job
        self.job2 = job2
        self.extra = 0               # 猎人自备弹夹
        self.greedy_streak = 0        # 贪婪连续出子弹次数
        self.arrogant_success = 0     # 傲慢勾引成功次数
        self.rage = False             # 暴怒状态（每回合只能出枪）
        self.clear_used = 0           # 已用清空次数（普通 1 次，虚空 2 次）
        self.loan_used = False        # 是否用过借贷（每人 1 次）
        self.gluttony_absorbed = 0    # 暴食累计吸收子弹数
        self.ginseng_counts = {}      # 对人参果操作成功次数：{人参果idx: 次数}
        self.bullet_streak = 0        # 先知连续亮子弹次数
        self.prophet_ready = False    # 先知是否获得一次可用状态
        self.prophet_active = False   # 先知状态本回合是否已发动
        self.prev_gun = False         # 上一回合是否亮出枪（暴怒用）

    def public(self):
        return {
            "idx": self.idx,
            "name": self.name,
            "alive": self.alive,
            "lives": self.lives,
            "death_cause": self.death_cause,
            "killed_by": self.killed_by,
            "bullets": self.bullets,
            "injury": self.injury,
            "fear": self.fear,
            "debt": self.debt,
            "sealed": sorted(self.sealed),
            "photo": self.photo,
            "lures": sorted(self.lures),
            "purify_mark": self.purify_mark,
            "job": self.job,
            "job2": self.job2,
            "job_name": job_display(self),
            "extra": self.extra,
            "greedy_streak": self.greedy_streak,
            "arrogant_success": self.arrogant_success,
            "rage": self.rage,
            "clear_used": self.clear_used,
            "loan_used": self.loan_used,
            "gluttony_absorbed": self.gluttony_absorbed,
            "ginseng_counts": self.ginseng_counts,
            "prophet_ready": self.prophet_ready,
            "prophet_active": self.prophet_active,
        }


class Move:
    __slots__ = ("player", "cards")

    def __init__(self, player, gesture=None, target=None, bullets=None,
                 redirect=None, cards=None):
        self.player = player
        if cards is not None:
            self.cards = [
                c if isinstance(c, Card) else Card(c.get("gesture"),
                                                   c.get("target"),
                                                   c.get("bullets"),
                                                   c.get("redirect"))
                for c in cards
            ]
        else:
            self.cards = [Card(gesture, target, bullets, redirect)]

    def as_dict(self):
        return {"player": self.player, "cards": [c.as_dict() for c in self.cards]}


class GameState:
    def __init__(self, names, jobs=None, jobs2=None, mode="basic",
                 start_lives=1, start_bullets=0):
        if not (MIN_PLAYERS <= len(names) <= MAX_PLAYERS):
            raise ValueError(f"玩家人数需在 {MIN_PLAYERS}-{MAX_PLAYERS} 之间")
        self.mode = "occupation" if mode == "occupation" else "basic"
        if jobs is None:
            jobs = [JOB_NONE] * len(names)
        if jobs2 is None:
            jobs2 = [JOB_NONE] * len(names)
        jobs = [int(j) for j in jobs[:len(names)]] + [JOB_NONE] * (len(names) - len(jobs))
        jobs2 = [int(j) for j in jobs2[:len(names)]] + [JOB_NONE] * (len(names) - len(jobs2))
        self.players = []
        for i, n in enumerate(names):
            j1 = jobs[i]
            j2 = jobs2[i]
            if j2 == j1:
                j2 = JOB_NONE
            self.players.append(Player(i, n, j1, j2))
        for p in self.players:
            p.lives = max(1, int(start_lives))
            p.bullets = max(0, int(start_bullets))
        self.round = 1
        self.winner = None
        self.last_reveal = None
        self.last_log = []
        self.history = []

    def alive(self):
        return [p for p in self.players if p.alive]

    def to_dict(self):
        return {
            "mode": self.mode,
            "round": self.round,
            "winner": self.winner,
            "players": [p.public() for p in self.players],
            "last_reveal": self.last_reveal,
            "last_log": self.last_log,
            "history": self.history,
        }


def _valid_target(state, self_idx, target, alive):
    if target is None:
        return False
    if target == self_idx:
        return False
    if target < 0 or target >= len(state.players):
        return False
    return target in alive


def _gun_affordable(p, count):
    if has_job(p, HUNTER):
        if count == 5:
            return p.bullets >= 5
        return p.extra >= count or p.bullets >= count
    return p.bullets >= count


def _pay_gun(p, count):
    if has_job(p, HUNTER) and count != 5 and p.extra >= count:
        p.extra -= count
    else:
        p.bullets -= count


def _lure_compliant(p, move):
    """勾引约束：被勾引者必须对勾引者出拳头/枪，或出净化。"""
    if not p.lures:
        return True
    if any(c.gesture == PURIFY for c in move.cards):
        return True
    if len(p.lures) == 1:
        lurer = next(iter(p.lures))
        return any(c.gesture in (PUNCH, GUN) and c.target == lurer
                   for c in move.cards)
    return False


def classify_card(state, pid, card, alive=None):
    """判定单张牌的合法性（不修改状态）。"""
    if alive is None:
        alive = {p.idx for p in state.players if p.alive}
    p = state.players[pid]
    g = card.gesture

    if g in p.sealed:
        return "air", "出被封印的手势"
    if p.photo is not None and g != p.photo and g != PURIFY:
        return "air", "被拍照锁定"

    if g == GUN:
        if card.bullets not in (1, 2, 5):
            return "air", "枪发数非法"
        self_ok = (card.target == pid and pid in p.lures)
        if not (self_ok or _valid_target(state, pid, card.target, alive)):
            return "air", "枪没有合法目标"
        if not _gun_affordable(p, card.bullets):
            return "explosion", "子弹不足仍出枪"
        return "valid", ""

    if g == PHOTO:
        if not _valid_target(state, pid, card.target, alive):
            return "air", "拍照没有合法目标"
        if not has_job(p, PHOTOGRAPHER) and p.bullets < 1:
            return "air", "无弹出拍照（不炸膛）"
        return "valid", ""

    if g == LURE:
        if has_job(p, ARROGANT):
            return "valid", ""
        if not _valid_target(state, pid, card.target, alive):
            return "air", "没有合法目标"
        return "valid", ""

    if g == INTIMIDATE and has_job(p, NIGHTMARE):
        return "valid", ""

    if g in (INTIMIDATE, CLEAR, PUNCH, SEAL):
        self_ok = (g == PUNCH and card.target == pid and pid in p.lures)
        if not (self_ok or _valid_target(state, pid, card.target, alive)):
            return "air", "没有合法目标"
        if g == CLEAR:
            limit = 2 if has_job(p, VOID) else 1
            if p.clear_used >= limit:
                if has_job(p, VOID):
                    return "air", "虚空清空次数已用完"
                return "air", "清空每人限 1 次"
        return "valid", ""

    if g == LOAN:
        if p.loan_used:
            return "air", "借贷每人限 1 次"
        return "valid", ""

    if g in (BULLET, SHIELD, PURIFY, JOKER):
        return "valid", ""

    return "air", "未知手势"


def classify_move(state, move, alive=None):
    """判定整个出牌动作（双枪可能含两张牌）。"""
    if alive is None:
        alive = {p.idx for p in state.players if p.alive}
    p = state.players[move.player]
    if not p.alive:
        return "air", "已出局"
    if p.rage and (len(cards) != 1 or cards[0].gesture != GUN):
        return "air", "暴怒期间只能出枪"
    if not _lure_compliant(p, move):
        return "air", "违背勾引"
    cards = move.cards
    if len(cards) > 1:
        if not has_job(p, DUAL_GUN):
            return "air", "只有双枪能双出"
        for c in cards:
            if c.gesture not in SINGLE_HAND:
                return "air", "非单手手势不可双出"
        if (cards[0].target is not None and cards[1].target is not None
                and cards[0].target == cards[1].target):
            return "air", "两张牌不能指同一人"
    result = "valid"
    for c in cards:
        status, reason = classify_card(state, move.player, c, alive)
        if status == "explosion":
            return "explosion", reason
        if status == "air":
            result = "air"
    return result, ("有牌非法" if result == "air" else "")


def gen_legal_moves(state, pid):
    p = state.players[pid]
    if not p.alive:
        return []
    alive = {x.idx for x in state.players if x.alive}
    opps = [x.idx for x in state.players if x.alive and x.idx != pid]
    singles = []

    def add(card):
        mv = Move(pid, cards=[card])
        if classify_move(state, mv, alive)[0] == "valid":
            singles.append(mv)

    if p.rage:
        for t in opps:
            for b in (1, 2, 5):
                add(Card(GUN, target=t, bullets=b))
    else:
        for g in range(1, 13):
            if g == GUN:
                for t in opps:
                    for b in (1, 2, 5):
                        add(Card(g, target=t, bullets=b))
            elif g == LURE and has_job(p, ARROGANT):
                add(Card(g))
            elif g == INTIMIDATE and has_job(p, NIGHTMARE):
                add(Card(g))
            elif g in TARGET_GESTURES:
                for t in opps:
                    add(Card(g, target=t))
            else:
                add(Card(g))

    moves = list(singles)
    if has_job(p, DUAL_GUN):
        for i in range(len(singles)):
            a = singles[i].cards[0]
            if a.gesture not in SINGLE_HAND:
                continue
            for j in range(i, len(singles)):
                b = singles[j].cards[0]
                if b.gesture not in SINGLE_HAND:
                    continue
                if a.target is not None and b.target is not None and a.target == b.target:
                    continue
                mv = Move(pid, cards=[a, b])
                if classify_move(state, mv, alive)[0] == "valid":
                    moves.append(mv)
    return moves


def legal_summary(state, pid):
    moves = gen_legal_moves(state, pid)
    agg = {}
    for mv in moves:
        for c in mv.cards:
            e = agg.setdefault(c.gesture, {"targets": [], "bullets": [], "redirects": []})
            if c.target is not None and c.target not in e["targets"]:
                e["targets"].append(c.target)
            if c.bullets is not None and c.bullets not in e["bullets"]:
                e["bullets"].append(c.bullets)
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
    return {
        "job": p.job,
        "job2": p.job2,
        "job_name": job_display(p),
        "dual_gun": has_job(p, DUAL_GUN),
        "single_hand": sorted(SINGLE_HAND) if has_job(p, DUAL_GUN) else [],
        "legal": out,
    }


class _Rec:
    __slots__ = ("player", "card", "status", "reason", "cancelled",
                 "gun_disabled", "replaced")

    def __init__(self, player, card):
        self.player = player
        self.card = card
        self.status = "air"
        self.reason = ""
        self.cancelled = False
        self.gun_disabled = False
        self.replaced = False


def _apply_ginseng(state, log, *op_lists):
    """人参果：有人对其操作成功 → 操作者 +2 弹；同一操作者累计 3 次即死。"""
    targets = {p.idx for p in state.players if has_job(p, GINSENG)}
    if not targets:
        return
    for op_list in op_lists:
        for operator, target in op_list:
            if target not in targets:
                continue
            op = state.players[operator]
            if not op.alive:
                continue
            op.bullets += 2
            counts = op.ginseng_counts
            counts[target] = counts.get(target, 0) + 1
            log.append(
                f"【{op.name}】对人参果操作成功，+2 弹"
                f"（对 {state.players[target].name} 第 {counts[target]} 次）。")
            if counts[target] >= 3:
                _lose_life(op, log,
                           f"累计对 {state.players[target].name} 操作成功 3 次，反噬",
                           killer=state.players[target].name)
                if op.alive:
                    counts[target] = 0


def resolve_turn(state, moves):
    log = []
    alive_now = {p.idx for p in state.players if p.alive}

    # 回合开始：清掉“勾引者已死”的勾引标记
    for p in state.players:
        if p.alive:
            p.lures = {l for l in p.lures if l in alive_now}

    # 阶段①：亮牌
    player_moves = {}
    for idx in sorted(alive_now):
        mv = moves.get(idx)
        if mv is None:
            mv = Move(idx, cards=[Card(None)])
        player_moves[idx] = mv

    # 阶段①·5：胆小鬼（在非法判定之前触发）
    others_have_gun = {idx: False for idx in alive_now}
    for idx, mv in player_moves.items():
        if any(c.gesture == GUN for c in mv.cards):
            for other in alive_now:
                if other != idx:
                    others_have_gun[other] = True
    for idx in alive_now:
        p = state.players[idx]
        if has_job(p, COWARD) and others_have_gun[idx]:
            if SHIELD in p.sealed:
                log.append(f"【{p.name}】胆小鬼想换盾，但盾已被封印，保留原手势。")
            else:
                player_moves[idx] = Move(idx, cards=[Card(SHIELD)])
                log.append(f"【{p.name}】胆小鬼：有人亮枪，本回合牌替换为盾。")

    # 阶段②：非法判定（按下标顺序；全局限 1 次同回合抢出按下标小者生效）
    recs = []
    alive_at_reveal = set(alive_now)
    for idx in sorted(alive_at_reveal):
        p = state.players[idx]
        mv = player_moves[idx]
        if not _lure_compliant(p, mv):
            for c in mv.cards:
                rec = _Rec(idx, c)
                rec.status, rec.reason = "air", "违背勾引"
                recs.append(rec)
            log.append(f"【{p.name}】违背勾引，出牌视为空气。")
            continue
        if p.rage and (len(mv.cards) != 1 or mv.cards[0].gesture != GUN):
            for c in mv.cards:
                rec = _Rec(idx, c)
                rec.status, rec.reason = "air", "暴怒期间只能出枪"
                recs.append(rec)
            log.append(f"【{p.name}】暴怒期间只能出枪，本回合牌视为空气。")
            continue
        cards = mv.cards
        for c in mv.cards:
            rec = _Rec(idx, c)
            if len(cards) > 1 and c.gesture not in SINGLE_HAND:
                rec.status, rec.reason = "air", "非单手手势不可双出"
            elif (len(cards) > 1 and cards[0].target is not None
                  and cards[1].target is not None
                  and cards[0].target == cards[1].target):
                rec.status, rec.reason = "air", "两张牌不能指同一人"
            else:
                rec.status, rec.reason = classify_card(state, idx, c, alive_at_reveal)
            rec.replaced = (has_job(p, COWARD) and c.gesture == SHIELD
                            and others_have_gun.get(idx, False))
            recs.append(rec)

    # 阶段②·5：封闭者 —— 亮出与封闭者完全相同手势（牌名+发数）者，该牌无效
    closers = [rec for rec in recs
               if rec.status == "valid"
               and has_job(state.players[rec.player], CLOSER)]
    if closers:
        closer_keys = {(rec.card.gesture, rec.card.bullets) for rec in closers}
        for rec in recs:
            if rec.status != "valid":
                continue
            if has_job(state.players[rec.player], CLOSER):
                continue
            if (rec.card.gesture, rec.card.bullets) in closer_keys:
                rec.status = "air"
                rec.reason = "与封闭者手势相同，效果无效"

    # 支付与死亡（先判炸膛，再处理合法牌）
    this_turn_gun = set()
    for rec in recs:
        p = state.players[rec.player]
        if rec.status == "explosion":
            _lose_life(p, log, f"炸膛（{rec.reason}）")
        elif rec.status == "air":
            log.append(f"【{p.name}】{rec.reason}，该张视为空气。")
        else:
            if rec.card.gesture == GUN:
                _pay_gun(p, rec.card.bullets)
                this_turn_gun.add(rec.player)
            elif rec.card.gesture == PHOTO:
                if not has_job(p, PHOTOGRAPHER):
                    p.bullets -= 1
            elif rec.card.gesture == LOAN:
                p.loan_used = True
            elif rec.card.gesture == CLEAR:
                p.clear_used += 1

    # 阶段②·6：暴怒触发（连续两个回合都亮出「枪」）
    for p in state.players:
        if (p.alive and has_job(p, RAGE) and p.prev_gun
                and p.idx in this_turn_gun):
            for other in state.players:
                if not other.alive or other.idx == p.idx or has_job(other, SLEEPER):
                    continue
                if other.bullets == 0:
                    log.append(f"【{other.name}】被暴怒时已是 0 弹，暴怒立即解除。")
                    continue
                other.rage = True
                log.append(f"【{other.name}】被【{p.name}】施加暴怒。")
            log.append(f"【{p.name}】暴怒：连续两回合亮枪，全场被施压。")
    for p in state.players:
        if p.alive:
            p.prev_gun = p.idx in this_turn_gun

    # 阶段③：净化（瞌睡者恒为③累计）
    status_ops = [rec for rec in recs
                  if rec.status == "valid" and rec.card.gesture in OFFSET_GESTURES
                  and rec.card.target is not None]
    for rec in recs:
        if rec.status != "valid" or rec.card.gesture != PURIFY:
            continue
        p = state.players[rec.player]
        if has_job(p, SLEEPER):
            if not p.purify_mark:
                p.purify_mark = True
                log.append(f"【{p.name}】净化·累计：获得 1 层净化标记。")
            continue
        hit = [op for op in status_ops if op.card.target == rec.player]
        if hit:
            for op in hit:
                op.cancelled = True
            log.append(f"【{p.name}】净化·抵消：本回合针对他的状态操作全部无效。")
        had_marks = bool(p.sealed or p.photo is not None or p.lures)
        if had_marks:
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
        if not hit and not had_marks:
            if not p.purify_mark:
                p.purify_mark = True
                log.append(f"【{p.name}】净化·累计：获得 1 层净化标记。")

    # 阶段④：对枪配对
    guns = [rec for rec in recs
            if rec.status == "valid" and rec.card.gesture == GUN]
    for i in range(len(guns)):
        for j in range(i + 1, len(guns)):
            a, b = guns[i], guns[j]
            if a.card.target == b.player and b.card.target == a.player:
                an = state.players[a.player].name
                bn = state.players[b.player].name
                if a.card.bullets > b.card.bullets:
                    b.gun_disabled = True
                    log.append(f"对枪：{an} 的 {a.card.bullets} 发压过 {bn} 的 {b.card.bullets} 发。")
                elif b.card.bullets > a.card.bullets:
                    a.gun_disabled = True
                    log.append(f"对枪：{bn} 的 {b.card.bullets} 发压过 {an} 的 {a.card.bullets} 发。")
                else:
                    a.gun_disabled = True
                    b.gun_disabled = True
                    log.append(f"对枪：{an} 与 {bn} 同 {a.card.bullets} 发，互消哑火。")

    # 阶段⑤⑥：盾判定 + 命中死亡
    shields = {rec.player for rec in recs
               if rec.status == "valid" and rec.card.gesture == SHIELD}
    active_guns = [rec for rec in guns if not rec.gun_disabled]
    incoming = {}
    for rec in active_guns:
        incoming.setdefault(rec.card.target, []).append(rec)
    gun_hits = []
    for target_idx, glist in incoming.items():
        t = state.players[target_idx]
        if target_idx in shields and has_job(t, GLUTTONY):
            for g in glist:
                t.bullets += g.card.bullets
                t.gluttony_absorbed += g.card.bullets
                log.append(
                    f"【{t.name}】暴食的盾吸收 {state.players[g.player].name} "
                    f"的 {g.card.bullets} 发枪，子弹 +{g.card.bullets}"
                    f"（吸收 {t.gluttony_absorbed}/9）。")
            continue
        if target_idx in shields and has_job(t, COWARD):
            five = [g for g in glist if g.card.bullets == 5]
            if five:
                for g in five:
                    gun_hits.append((g.player, target_idx))
                log.append(f"【{t.name}】胆小鬼的盾被 5 发枪击破，命中。")
                killers = "、".join(state.players[g.player].name for g in five)
                _lose_life(t, log, "被 5 发枪破盾命中", killer=killers)
            else:
                log.append(f"【{t.name}】胆小鬼的盾挡下全部 1/2 发枪。")
            continue
        if len(glist) >= 2:
            for g in glist:
                gun_hits.append((g.player, target_idx))
            shooters = "、".join(state.players[g.player].name for g in glist)
            log.append(f"【{t.name}】被 {len(glist)} 人同时瞄准（{shooters}），每发都算命中。")
            for g in glist:
                if t.alive:
                    _lose_life(t, log, "被枪命中", killer=shooters)
        else:
            rec = glist[0]
            shooter = state.players[rec.player].name
            if target_idx in shields and rec.card.bullets <= 2:
                log.append(f"【{t.name}】出盾，挡下 {shooter} 的 {rec.card.bullets} 发枪。")
            else:
                gun_hits.append((rec.player, target_idx))
                if target_idx in shields:
                    log.append(f"【{t.name}】的盾被 {rec.card.bullets} 发枪击破，命中。")
                else:
                    log.append(f"【{t.name}】被 {shooter} 的 {rec.card.bullets} 发枪命中。")
                _lose_life(t, log, "被枪命中", killer=shooter)
    for p in state.players:
        if p.alive and has_job(p, GLUTTONY) and p.gluttony_absorbed >= 9:
            _lose_life(p, log, "暴食吸收达到 9 颗，自爆")
            if p.alive:
                p.gluttony_absorbed = 0

    # 阶段⑦：死者手势作废（已射出的枪除外）
    for rec in recs:
        if (not state.players[rec.player].alive
                and rec.card.gesture != GUN and rec.status == "valid"):
            rec.cancelled = True
            log.append(f"【{state.players[rec.player].name}】已死，其 {gesture_name(rec.card.gesture)} 作废。")

    reveal = []
    for rec in recs:
        c = rec.card
        reveal.append({
            "player": rec.player,
            "name": state.players[rec.player].name,
            "gesture": c.gesture,
            "target": c.target,
            "bullets": c.bullets,
            "redirect": c.redirect,
            "status": rec.status,
            "reason": rec.reason,
            "cancelled": rec.cancelled,
        })

    # 阶段⑧：存活者结算
    alive_stage8 = {p.idx for p in state.players if p.alive}

    # 8.0 joker
    jokers = [rec for rec in recs
              if rec.status == "valid" and not rec.cancelled
              and rec.card.gesture == JOKER]
    active_ops = [rec for rec in recs
                  if rec.status == "valid" and not rec.cancelled
                  and rec.card.gesture in STATUS_GESTURES]
    joker_transfers = []
    for jrec in jokers:
        jp = state.players[jrec.player]
        if has_job(jp, SLEEPER):
            log.append(f"【{jp.name}】瞌睡者无状态可被转嫁，joker 落空。")
            continue
        for op in active_ops:
            if op.card.target == jrec.player:
                new_target = jrec.card.redirect
                if (new_target is None or new_target not in alive_stage8
                        or new_target == jrec.player):
                    new_target = op.player
                op.card.target = new_target
                joker_transfers.append((jrec.player, new_target))
                log.append(
                    f"【{jp.name}】joker 转嫁：把 {state.players[op.player].name} "
                    f"的 {gesture_name(op.card.gesture)} 转给 {state.players[new_target].name}。")

    # 8.1 子弹（贪婪按连续次数计；所得先还债）
    played_bullet = set()
    gross_by_player = {}
    for rec in recs:
        if rec.status == "valid" and not rec.cancelled and rec.card.gesture == BULLET:
            played_bullet.add(rec.player)
    for p in state.players:
        if not p.alive:
            continue
        if has_job(p, GREEDY) and p.idx in played_bullet:
            p.greedy_streak += 1
        elif has_job(p, GREEDY):
            p.greedy_streak = 0
        if has_job(p, PROPHET):
            if p.idx in played_bullet:
                p.bullet_streak += 1
                if p.bullet_streak >= 2:
                    p.prophet_ready = True
                    p.bullet_streak = 0
                    log.append(f"【{p.name}】先知连续两回合亮子弹，获得一次先知状态。")
            else:
                p.bullet_streak = 0
    for rec in recs:
        if rec.status == "valid" and not rec.cancelled and rec.card.gesture == BULLET:
            p = state.players[rec.player]
            gain = p.greedy_streak if has_job(p, GREEDY) else 1
            gross_by_player[p.idx] = gross_by_player.get(p.idx, 0) + gain
            if p.debt > 0:
                paid = min(p.debt, gain)
                p.debt -= paid
                add = gain - paid
            else:
                add = gain
            p.bullets += add
            log.append(f"【{p.name}】获得 {gain} 颗子弹（实得 {add}，共 {p.bullets} 颗）。")
    total_gross = sum(gross_by_player.values())

    # 8.2 借贷
    for rec in recs:
        if rec.status == "valid" and not rec.cancelled and rec.card.gesture == LOAN:
            p = state.players[rec.player]
            p.bullets += 2
            p.debt += 2
            total_gross += 2
            log.append(f"【{p.name}】借贷 +2 弹（欠 {p.debt} 弹）。")

    # 8.2·5 育种者（借贷之后、清空之前）
    for rec in recs:
        if (rec.status == "valid" and not rec.cancelled
                and rec.card.gesture == BULLET
                and has_job(state.players[rec.player], BREEDER)):
            p = state.players[rec.player]
            gain = total_gross - 1
            if gain > 0:
                p.bullets += gain
                log.append(f"【{p.name}】育种者收获全场新增子弹 {gain} 颗（不含自己那 1 颗）。")
            else:
                log.append(f"【{p.name}】育种者本回合无额外收获。")

    # 8.3 清空（在借贷/育种者之后；可清猎人的自备弹夹）
    clear_hits = []
    for rec in recs:
        if rec.status == "valid" and not rec.cancelled and rec.card.gesture == CLEAR:
            t = state.players[rec.card.target]
            if has_job(t, SLEEPER):
                log.append(f"【{t.name}】瞌睡者免疫清空。")
                continue
            if has_job(t, VOID):
                log.append(f"【{t.name}】虚空免疫清空。")
                continue
            had = t.bullets > 0 or (has_job(t, HUNTER) and t.extra > 0)
            t.bullets = 0
            if has_job(t, HUNTER):
                t.extra = 0
            if t.rage:
                t.rage = False
                log.append(f"【{t.name}】暴怒因被清空而解除。")
            if had:
                clear_hits.append((state.players[rec.player].idx, t.idx))
            log.append(f"【{state.players[rec.player].name}】清空了【{t.name}】的全部子弹。")

    # 8.4 状态：恐吓（瞌睡者不免疫）
    intimidate_hits = []
    purify_played = {rec.player for rec in recs
                     if rec.status == "valid" and not rec.cancelled
                     and rec.card.gesture == PURIFY}
    for rec in recs:
        if rec.status != "valid" or rec.cancelled or rec.card.gesture != INTIMIDATE:
            continue
        p = state.players[rec.player]
        if has_job(p, NIGHTMARE):
            for t in state.players:
                if not t.alive or t.idx == rec.player:
                    continue
                if t.idx in shields or t.idx in purify_played:
                    t.fear += 1
                    intimidate_hits.append((rec.player, t.idx))
                    log.append(f"【{t.name}】被噩梦的恐吓命中，恐惧 +1（共 {t.fear} 层）。")
            continue
        t = state.players[rec.card.target]
        if t.alive and rec.card.target in shields:
            t.fear += 1
            intimidate_hits.append((rec.player, t.idx))
            log.append(f"【{t.name}】出盾被恐吓，恐惧 +1（共 {t.fear} 层）。")
        else:
            log.append(f"【{p.name}】的恐吓落空。")

    # 8.5 拳头
    punch_hits = []
    for rec in recs:
        if rec.status == "valid" and not rec.cancelled and rec.card.gesture == PUNCH:
            t = state.players[rec.card.target]
            p = state.players[rec.player]
            if not t.alive:
                log.append(f"【{p.name}】的拳头落空（目标已死）。")
            elif rec.card.target in shields:
                p.injury += 1
                log.append(f"【{p.name}】拳头打中盾，伤势反弹给自己（{p.injury} 层）。")
            else:
                t.injury += 1
                punch_hits.append((p.idx, t.idx))
                log.append(f"【{t.name}】被拳头打中，伤势 +1（共 {t.injury} 层）。")

    # 8.6 挂标记：先清旧勾引，再挂新勾引 / 封印 / 拍照
    for p in state.players:
        p.lures.clear()
    rec_by_player = {}
    for rec in recs:
        rec_by_player.setdefault(rec.player, []).append(rec)

    played_purify = {rec.player for rec in recs
                     if rec.status == "valid" and rec.card.gesture == PURIFY}
    lure_hits = []
    seal_hits = []
    photo_hits = []

    for rec in recs:
        if rec.status != "valid" or rec.cancelled or rec.card.gesture != LURE:
            continue
        p = state.players[rec.player]
        if has_job(p, ARROGANT):
            targets = [x.idx for x in state.players if x.alive and x.idx != p.idx]
            hit_targets = [t for t in targets if not has_job(state.players[t], SLEEPER)]
            if any(t not in played_purify for t in hit_targets):
                p.arrogant_success += 1
                log.append(f"【{p.name}】傲慢勾引成功（第 {p.arrogant_success} 次）。")
                if p.arrogant_success % 2 == 0:
                    p.bullets += 1
                    log.append(f"【{p.name}】傲慢奖励 +1 弹（共 {p.bullets} 颗）。")
            else:
                log.append(f"【{p.name}】傲慢勾引失败。")
            for t in targets:
                if has_job(state.players[t], SLEEPER):
                    continue
                if t in played_purify:
                    continue
                if state.players[t].purify_mark:
                    state.players[t].purify_mark = False
                else:
                    state.players[t].lures.add(p.idx)
                    lure_hits.append((p.idx, t))
            continue
        t = state.players[rec.card.target]
        if not t.alive or has_job(t, SLEEPER):
            continue
        if t.purify_mark:
            t.purify_mark = False
            log.append(f"【{t.name}】用净化标记抵消了【{p.name}】的勾引。")
        else:
            t.lures.add(p.idx)
            lure_hits.append((p.idx, t.idx))
            log.append(f"【{t.name}】被【{p.name}】勾引。")

    for rec in recs:
        if rec.status == "valid" and not rec.cancelled and rec.card.gesture == SEAL:
            t = state.players[rec.card.target]
            if not t.alive or has_job(t, SLEEPER):
                continue
            tgest = rec_by_player[rec.card.target][0].card.gesture
            if tgest == PURIFY:
                log.append(f"【{state.players[rec.player].name}】的封印不能指定净化，落空。")
            else:
                t.sealed.add(tgest)
                seal_hits.append((state.players[rec.player].idx, t.idx))
                log.append(f"【{t.name}】被封印了【{gesture_name(tgest)}】，此后不可再出。")

    for rec in recs:
        if rec.status == "valid" and not rec.cancelled and rec.card.gesture == PHOTO:
            t = state.players[rec.card.target]
            if not t.alive or has_job(t, SLEEPER):
                continue
            tgest = rec_by_player[rec.card.target][0].card.gesture
            t.photo = tgest
            photo_hits.append((state.players[rec.player].idx, t.idx))
            log.append(f"【{t.name}】被拍照锁定为【{gesture_name(tgest)}】。")

    # 8.7 人参果：对人参果操作成功 → 操作者 +2 弹；累计 3 次即死
    _apply_ginseng(state, log, gun_hits, joker_transfers, clear_hits,
                   intimidate_hits, punch_hits, seal_hits, photo_hits, lure_hits)

    # 阶段⑨：累计与胜负；猎人自备弹夹补充
    turn_no = state.round
    for p in state.players:
        if p.alive:
            if p.injury >= INJURY_DEATH:
                _lose_life(p, log, f"伤势达到 {INJURY_DEATH} 层")
                if p.alive:
                    p.injury = 0
            elif p.fear >= FEAR_DEATH and not has_job(p, NIGHTMARE):
                _lose_life(p, log, f"恐惧达到 {FEAR_DEATH} 层")
                if p.alive:
                    p.fear = 0

    # 阶段⑨·5：名人换职业（每回合都检测；唯一最大弹者才换）
    alive_jobs = [p for p in state.players if p.alive]
    celebrities = [p for p in alive_jobs if has_job(p, CELEBRITY)]
    if len(celebrities) == 1:
        celeb = celebrities[0]
        if celeb.job2 != JOB_NONE:
            log.append(f"【{celeb.name}】名人处于双职业模式，本回合不交换职业。")
        else:
            max_bullets = max((p.bullets for p in alive_jobs), default=None)
            max_players = [p for p in alive_jobs if p.bullets == max_bullets]
            if (len(max_players) == 1 and max_players[0].idx != celeb.idx
                    and max_players[0].job2 == JOB_NONE):
                other = max_players[0]
                celeb.job, other.job = other.job, celeb.job
                for field in JOB_RESOURCE_FIELDS:
                    a = getattr(celeb, field)
                    setattr(celeb, field, getattr(other, field))
                    setattr(other, field, a)
                log.append(
                    f"【{celeb.name}】名人与【{other.name}】交换职业："
                    f"{JOB_NAMES.get(celeb.job)} ↔ {JOB_NAMES.get(other.job)}。")

    for p in state.players:
        if p.alive and p.rage and p.bullets == 0:
            p.rage = False
            log.append(f"【{p.name}】暴怒因子弹为 0 而解除。")

    if turn_no % 3 == 0:
        for p in state.players:
            if p.alive and has_job(p, HUNTER) and p.extra < 2:
                p.extra += 1
                log.append(f"【{p.name}】猎人自备弹夹 +1（{p.extra}/2）。")

    for p in state.players:
        p.prophet_active = False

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
    state.history.append({"round": turn_no, "reveal": reveal, "log": log})
    state.last_reveal = reveal
    state.last_log = log
    return {"reveal": reveal, "log": log}
