# -*- coding: utf-8 -*-
"""图鉴数据：职业信息 + 手势信息 + 每个职业待填的小故事。"""

import json
import os


JOB_INFO = {
    1: {
        "name": "胆小鬼",
        "ability": "有人亮枪时，自己本回合的牌整张替换为「盾」。",
        "trigger": "亮牌阶段结束后、非法判定之前；除自己外至少一名玩家亮出「枪」（不论发数、是否合法、是否命中）。",
        "detail": "原手势的效果与消耗全部不发生；替换后的盾能挡全部 1/2 发枪，5 发破盾；被拍照锁定仍替换；盾被封印则替换失败。",
    },
    2: {
        "name": "猎人",
        "ability": "拥有自备弹夹（初始 0，上限 2），开枪时优先扣自备弹夹。",
        "trigger": "第 3、6、9、12… 回合的阶段⑨结束后，自备弹夹 +1（达上限不再增）。",
        "detail": "自备弹夹仅限「枪」，不可用于「拍照」；不能与原弹夹合并凑 5 发；可被「清空」清掉。",
    },
    3: {
        "name": "双枪",
        "ability": "每回合可亮出两张单手手势牌，分别指向两名不同玩家，各付各的代价。",
        "trigger": "单手手势：枪、勾引、拳、恐吓、joker。",
        "detail": "两张牌可相同；不能指同一人；对枪分别独立配对；一张非法则该张视为空气，另一张照常结算。",
    },
    4: {
        "name": "育种者",
        "ability": "本回合亮出「子弹」时，获得全场所有玩家「增加的子弹数」之和（含自己那 1 颗）。",
        "trigger": "阶段⑧资源段：子弹 → 借贷 → 育种者 → 清空。",
        "detail": "计入所有人的子弹 +1、借贷的 +2、贪婪所得、其他育种者所得；不计猎人自备弹夹补充，也不计任何减少。",
    },
    5: {
        "name": "贪婪",
        "ability": "连续出「子弹」的第 x 次，总共获得 x 颗（含基础的 1 颗）。",
        "trigger": "首次出为 x=1；任意回合未出「子弹」，x 归零重新计。",
        "detail": "被清空只清弹不清计数；第 5 次连续出子弹得 5 颗，可当回合直接出 5 发枪破盾。",
    },
    6: {
        "name": "瞌睡者",
        "ability": "永久自动抵消一切针对自己的状态类操作：封印、拍照、勾引、清空。",
        "trigger": "阶段③之前，优先级高于一切。",
        "detail": "不抵消恐吓（恐惧照常累计）、枪、拳头；恐惧 3 层照死；自己出净化恒为累计标记；joker 对其落空。",
    },
    7: {
        "name": "傲慢",
        "ability": "出的「勾引」同时对其他所有人生效，众人都须对傲慢出拳、枪或净化。",
        "trigger": "勾引成功累计到第 2、4、6、8… 次时，立即获得 1 颗子弹。",
        "detail": "至少一名目标未出净化算成功；瞌睡者被勾引不算未出净化（不构成成功）。",
    },
    8: {
        "name": "拍照师",
        "ability": "出「拍照」不消耗子弹。",
        "trigger": "其余照旧：仍是元手势，锁定目标此后只能出该手势，仍可被净化解除。",
        "detail": "0 弹出拍照可以，不炸膛；每回合仍只能出一张拍照；被封印拍照照常不能出；自己被拍照锁定仍需出净化自救。",
    },
    9: {
        "name": "虚空",
        "ability": "「清空」可用 2 次；自身永不被清空。",
        "trigger": "常人全局限 1 次；虚空自己的 2 次用完后第三次视为空气。",
        "detail": "别人对虚空出清空无效，对方次数照算用掉；joker 把清空转嫁给虚空仍无效。",
    },
    10: {
        "name": "暴怒",
        "ability": "连续两个回合都亮出「枪」时，除自己外全场获得【暴怒】。",
        "trigger": "中间不断；再次触发时已暴怒者刷新，不叠加。",
        "detail": "暴怒每回合必须亮枪；子弹为 0 自动解除；净化不能解；瞌睡者免疫；发数自选且不超现有子弹。",
    },
    11: {
        "name": "名人",
        "ability": "每回合阶段⑨，全场子弹数最大值唯一时，与该玩家交换职业。",
        "trigger": "并列最大不交换；名人自己是唯一最大不交换。",
        "detail": "职业完全互换；猎人弹夹、虚空剩余清空次数、暴食吸收计数随职业一起转移。",
    },
    12: {
        "name": "暴食",
        "ability": "出「盾」可防 5 发枪；被枪攻击时吸收全部子弹转为自己子弹；累计吸收 ≥9 即死。",
        "trigger": "吸收计数为累计总量，不因花掉子弹而减少。",
        "detail": "被清空后计数保留；吸收致死算自爆，开枪者不算击杀。",
    },
    13: {
        "name": "封闭者",
        "ability": "本回合若有人亮出与封闭者完全相同的手势（牌名+发数），该玩家的牌效果无效。",
        "trigger": "1 发、2 发、5 发算不同手势。",
        "detail": "封闭者自己能重复出同一手势。",
    },
    14: {
        "name": "人参果",
        "ability": "有人对人参果操作成功时，操作成功者获得 2 颗子弹；同一操作者累计 3 次即死。",
        "trigger": "操作成功按通用定义；计数按操作者分别累计。",
        "detail": "人参果也可以操作自己，同样享受技能福利与代价。",
    },
    15: {
        "name": "先知",
        "ability": "连续两个回合亮出「子弹」后，可选进入【先知状态】。",
        "trigger": "持续一次，用掉即退出。",
        "detail": "本回合等其他两人亮牌后，再选择自己出什么牌；连续第三个子弹不触发，需重新计数。",
    },
    16: {
        "name": "噩梦",
        "ability": "恐吓对全场同时生效；可命中出盾或出净化者；不因恐惧层数达 3 而死亡。",
        "trigger": "恐吓成功：目标出盾或出净化。",
        "detail": "恐惧照常累计，但达到 3 层不会死亡。",
    },
}


def _root():
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def stories_path():
    return os.path.join(_root(), "data", "job_stories.json")


def load_stories():
    p = stories_path()
    if os.path.isfile(p):
        try:
            with open(p, "r", encoding="utf-8") as f:
                d = json.load(f)
            if isinstance(d, dict):
                return {int(k): v for k, v in d.items()}
        except Exception:
            pass
    return {}


def save_story(job_id, story):
    d = load_stories()
    d[int(job_id)] = story
    os.makedirs(os.path.dirname(stories_path()), exist_ok=True)
    with open(stories_path(), "w", encoding="utf-8") as f:
        json.dump({str(k): v for k, v in d.items()}, f, ensure_ascii=False, indent=2)


def codex_payload():
    from gestures import GESTURES
    stories = load_stories()
    jobs = []
    for jid in sorted(JOB_INFO):
        info = JOB_INFO[jid]
        jobs.append({
            "id": jid,
            "name": info["name"],
            "ability": info["ability"],
            "trigger": info.get("trigger", ""),
            "detail": info["detail"],
            "story": stories.get(jid, ""),
        })
    gestures = [{
        "id": gid,
        "name": GESTURES[gid]["name"],
        "cost": GESTURES[gid]["cost"],
        "brief": GESTURES[gid]["brief"],
        "desc": GESTURES[gid]["desc"],
    } for gid in sorted(GESTURES)]
    return {"jobs": jobs, "gestures": gestures}
