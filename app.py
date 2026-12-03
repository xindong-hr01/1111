# -*- coding: utf-8 -*-
# 电池行业核心研发人员离职风险评估系统（三级判定 + 雷达基准带版）
# 一级正常 / 二级关注 / 三级预警：29项指标逐条判级，雷达图叠加三级基准线看贴合度

import streamlit as st
from streamlit_echarts import st_echarts
import requests
import json
import os
import csv
import io
import time
from datetime import datetime

st.set_page_config(page_title="核心研发离职风险评估系统", layout="wide")

API_URL = "https://ark.cn-beijing.volces.com/api/v3/chat/completions"
ARK_API_KEY = st.secrets.get("ARK_API_KEY", "")
ARK_EP_ID = st.secrets.get("ARK_EP_ID", "")
CASE_FILE = "case_library.json"

# ---LOGIC-BEGIN---
LEVEL_NAME = {1: "一级·正常", 2: "二级·关注", 3: "三级·预警"}
LEVEL_SCORE = {1: 0, 2: 1, 3: 2}
WEIGHT = {"高": 3, "中": 2, "低": 1}

# 维度等级带（风险度 R 的取值区间）
BAND_L1 = (0.00, 0.25)   # 一级正常：多数指标为一级
BAND_L2 = (0.25, 0.60)   # 二级关注：多数指标为二级
BAND_L3 = (0.60, 1.00)   # 三级预警：大量指标为三级

SPECS = [
    dict(id=1,  name="外部薪酬比率", dim="薪酬与激励", dir="high", w="高", unit="比率", t1=0.95, t2=0.80, lo=0, hi=3,
         rule="≥0.95 一级｜0.80–0.95 二级｜＜0.80 三级", how="年度现金收入÷当地同职能同职级中位数"),
    dict(id=2,  name="薪酬涨幅偏离度", dim="薪酬与激励", dir="high", w="高", unit="百分点", t1=0, t2=-2, lo=-30, hi=30,
         rule="≥0 一级｜−2~0 二级｜＜−2 三级", how="本次调薪率−行业涨薪率（百分点）"),
    dict(id=3,  name="浮动薪酬兑现率", dim="薪酬与激励", dir="high", w="高", unit="比率", t1=0.95, t2=0.70, lo=0, hi=1.5,
         rule="≥0.95 一级｜0.70–0.95 二级｜＜0.70 三级", how="实发奖金÷承诺奖金"),
    dict(id=4,  name="长期激励覆盖", dim="薪酬与激励", dir="high", w="中", unit="1/0.5/0", t1=1.0, t2=0.5, lo=0, hi=1,
         rule="获授 一级｜仅分红权 二级｜未获授 三级", how="1=获授，0.5=仅分红权，0=未获授"),
    dict(id=5,  name="长期激励兑现率", dim="薪酬与激励", dir="high", w="中", unit="比率", t1=0.90, t2=0.60, lo=0, hi=1,
         rule="≥0.90 一级｜0.60–0.90 二级｜＜0.60 三级", how="实际行权或解锁份额÷授予份额"),
    dict(id=6,  name="研发周期压缩率", dim="考核与压力", dir="high", w="中", unit="比率", t1=0.90, t2=0.70, lo=0, hi=3,
         rule="≥0.90 一级｜0.70–0.90 二级｜＜0.70 三级", how="实际验证周期÷标准验证周期"),
    dict(id=7,  name="研发意见采纳率", dim="考核与压力", dir="high", w="中", unit="比率", t1=0.40, t2=0.20, lo=0, hi=1,
         rule="≥0.40 一级｜0.20–0.40 二级｜＜0.20 三级", how="被采纳方案数÷提交方案数"),
    dict(id=8,  name="协同内耗工时占比", dim="考核与压力", dir="low", w="中", unit="占比", t1=0.10, t2=0.20, lo=0, hi=1,
         rule="≤0.10 一级｜0.10–0.20 二级｜＞0.20 三级", how="协调会议与返工工时÷总工时"),
    dict(id=9,  name="短期经营类指标占比", dim="考核与压力", dir="low", w="中", unit="占比", t1=0.30, t2=0.50, lo=0, hi=1,
         rule="≤0.30 一级｜0.30–0.50 二级｜＞0.50 三级", how="季度经营类指标÷指标总数"),
    dict(id=10, name="质量事故追责次数", dim="考核与压力", dir="low", w="高", unit="起/年", t1=0.2, t2=0.5, lo=0, hi=10,
         rule="≤0.2 一级｜0.2–0.5 二级｜＞0.5 三级", how="被追责事故起数÷在岗年数"),
    dict(id=11, name="月均加班时长", dim="工作强度与环境", dir="low", w="高", unit="小时/月", t1=36, t2=50, lo=0, hi=250,
         rule="≤36 一级｜36–50 二级｜＞50 三级", how="加班小时÷统计月份（法定上限36小时）"),
    dict(id=12, name="深夜下班频次", dim="工作强度与环境", dir="low", w="高", unit="次/月", t1=2, t2=6, lo=0, hi=31,
         rule="≤2 一级｜3–6 二级｜≥7 三级", how="23点后打卡次数÷统计月份"),
    dict(id=13, name="危害因素接触程度", dim="工作强度与环境", dir="low", w="中", unit="等级", t1=0, t2=1, lo=0, hi=2,
         rule="0级 一级｜1级 二级｜2级 三级", how="0=不接触，1=接触且达标，2=接触且超标"),
    dict(id=14, name="作业环境达标率", dim="工作强度与环境", dir="high", w="低", unit="比率", t1=0.95, t2=0.85, lo=0, hi=1,
         rule="≥0.95 一级｜0.85–0.95 二级｜＜0.85 三级", how="工序检测合格项÷检测项（同工序同值）"),
    dict(id=15, name="驻厂出差天数", dim="工作强度与环境", dir="low", w="中", unit="天/年", t1=60, t2=120, lo=0, hi=365,
         rule="≤60 一级｜61–120 二级｜＞120 三级", how="年度驻厂与出差天数"),
    dict(id=16, name="职业健康体检异常项数", dim="工作强度与环境", dir="low", w="中", unit="项", t1=0, t2=2, lo=0, hi=30,
         rule="0项 一级｜1–2项 二级｜≥3项 三级", how="同一份体检报告的异常项数"),
    dict(id=17, name="主线技术路线存续度", dim="职业发展", dir="high", w="中", unit="比率", t1=0.60, t2=0.40, lo=0, hi=1,
         rule="≥0.60 一级｜0.40–0.60 二级｜＜0.40 三级", how="主线在研项目数÷产品线项目总数"),
    dict(id=18, name="技能可迁移度", dim="职业发展", dir="high", w="高", unit="分(1-5)", t1=3.5, t2=2.5, lo=1, hi=5,
         rule="≥3.5 一级｜2.5–3.5 二级｜＜2.5 三级", how="技能矩阵五维均值（1至5分）"),
    dict(id=19, name="研发晋升率", dim="职业发展", dir="high", w="高", unit="次/年", t1=0.33, t2=0.15, lo=0, hi=3,
         rule="≥0.33 一级｜0.15–0.33 二级｜＜0.15 三级", how="近三年晋升次数÷3"),
    dict(id=20, name="技术专家岗占比", dim="职业发展", dir="high", w="低", unit="比率", t1=0.15, t2=0.08, lo=0, hi=1,
         rule="≥0.15 一级｜0.08–0.15 二级｜＜0.08 三级", how="专家岗÷（专家岗＋管理岗）"),
    dict(id=21, name="低价值任务时间占比", dim="职业发展", dir="low", w="中", unit="占比", t1=0.20, t2=0.40, lo=0, hi=1,
         rule="≤0.20 一级｜0.20–0.40 二级｜＞0.40 三级", how="低价值任务工时÷总工时"),
    dict(id=22, name="新技术路线项目占比", dim="行业变革", dir="low", w="低", unit="占比", t1=0.30, t2=0.50, lo=0, hi=1,
         rule="≤0.30 一级｜0.30–0.50 二级｜＞0.50 三级", how="新路线项目数÷项目总数（同团队同值）"),
    dict(id=23, name="研发编制收缩率", dim="行业变革", dir="low", w="中", unit="比率", t1=0, t2=0.05, lo=-0.5, hi=1,
         rule="≤0 一级｜0–0.05 二级｜＞0.05 三级", how="（期初−期末）÷期初人数（同部门同值）"),
    dict(id=24, name="数字化技能具备度", dim="行业变革", dir="high", w="低", unit="等级", t1=1.5, t2=0.5, lo=0, hi=2,
         rule="2级 一级｜1级 二级｜0级 三级", how="0=不具备，1=会用工具，2=能独立建模"),
    dict(id=25, name="新标准合规工作量增幅", dim="行业变革", dir="low", w="中", unit="增幅", t1=0.10, t2=0.30, lo=0, hi=2,
         rule="≤0.10 一级｜0.10–0.30 二级｜＞0.30 三级", how="新增测试工时÷原测试工时"),
    dict(id=26, name="离职前重大事件次数", dim="临界事件", dir="low", w="高", unit="次", t1=0, t2=1, lo=0, hi=10,
         rule="0次 一级｜1次 二级｜≥2次 三级", how="离职前90天重大负面事件次数"),
    dict(id=27, name="强制调岗或冲突次数", dim="临界事件", dir="low", w="高", unit="次", t1=0, t2=1, lo=0, hi=10,
         rule="0次 一级｜1次 二级｜≥2次 三级", how="近一年强制调岗或公开冲突次数"),
    dict(id=28, name="录用至离职间隔天数", dim="临界事件", dir="high", w="高", unit="天", t1=30, t2=15, lo=0, hi=365,
         rule="≥30天 一级｜15–29天 二级｜＜15天 三级", how="离职日期−录用日期"),
    dict(id=29, name="家庭与健康事件次数", dim="临界事件", dir="low", w="高", unit="次", t1=0, t2=1, lo=0, hi=10,
         rule="0次 一级｜1次 二级｜≥2次 三级", how="离职前90天家庭或健康事件次数"),
]

DIMS = ["薪酬与激励", "考核与压力", "工作强度与环境", "职业发展", "行业变革", "临界事件"]
SPEC_MAP = {s["id"]: s for s in SPECS}


def judge_level(spec, value):
    if value is None:
        return None
    try:
        v = float(value)
    except (TypeError, ValueError):
        return None
    if spec["dir"] == "high":
        if v >= spec["t1"]:
            return 1
        if v >= spec["t2"]:
            return 2
        return 3
    if v <= spec["t1"]:
        return 1
    if v <= spec["t2"]:
        return 2
    return 3


def clamp_value(spec, value):
    if value is None:
        return None
    try:
        v = float(value)
    except (TypeError, ValueError):
        return None
    return max(spec["lo"], min(spec["hi"], v))


def weighted_score(pairs):
    num, den = 0, 0
    for lv, w in pairs:
        if lv is None:
            continue
        num += LEVEL_SCORE[lv] * w
        den += 2 * w
    return round(num / den, 3) if den else 0.0


def dim_level_of(score, tri_count):
    """按风险度 + 三级条数定维度等级"""
    if score > BAND_L3[0] or tri_count >= 2:
        return 3
    if score > BAND_L1[1] or tri_count >= 1:
        return 2
    return 1


def build_items(values, pred_values=None):
    items = []
    for spec in SPECS:
        v = clamp_value(spec, values.get(spec["id"]))
        pv = clamp_value(spec, pred_values.get(spec["id"])) if pred_values else None
        items.append({
            "spec": spec, "value": v, "level": judge_level(spec, v),
            "pred_value": pv,
            "pred_level": judge_level(spec, pv) if pv is not None else None,
        })
    return items


def dim_scores(items, key="level"):
    out = {}
    for d in DIMS:
        sub = [it for it in items if it["spec"]["dim"] == d]
        out[d] = weighted_score([(it[key], WEIGHT[it["spec"]["w"]]) for it in sub])
    return out


def dim_levels(items, key="level"):
    out = {}
    for d in DIMS:
        sub = [it for it in items if it["spec"]["dim"] == d]
        tri = sum(1 for it in sub if it[key] == 3)
        out[d] = dim_level_of(dim_scores(items, key)[d], tri)
    return out


def overall_level(items):
    tri = sum(1 for it in items if it["level"] == 3)
    w = weighted_score([(it["level"], WEIGHT[it["spec"]["w"]]) for it in items])
    if tri >= 3 or w > BAND_L3[0]:
        return 3, w
    if tri >= 1 and w >= 0.28:
        return 3, w
    if tri >= 1 or w > BAND_L1[1]:
        return 2, w
    return 1, w


def axis_value(score):
    """0~1 风险度映射到雷达轴 -1.5~1"""
    return round(score * 2.5 - 1.5, 2)


def nearest_band(score):
    """当前风险度最贴近哪条基准线"""
    bands = [(1, 0.0), (2, 0.5), (3, 1.0)]
    b, v = min(bands, key=lambda x: abs(score - x[1]))
    return b, round(abs(score - v), 3)
# ---LOGIC-END---


def load_cases():
    if os.path.exists(CASE_FILE):
        try:
            with open(CASE_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return []
    return []


def save_case(rec):
    lib = load_cases()
    lib.append(rec)
    with open(CASE_FILE, "w", encoding="utf-8") as f:
        json.dump(lib, f, ensure_ascii=False, indent=2)


LEVEL_COLOR = {1: "#00b894", 2: "#fdcb6e", 3: "#d63031"}


def radar_option(exp_scores, pred_scores, exp_band, pred_band):
    """雷达：三条等级基准线 + 现状 + 预测"""
    base = lambda val: [axis_value(val) for _ in DIMS]
    return {
        "tooltip": {"trigger": "item"},
        "legend": {
            "data": [
                {"name": "一级上限 R=0.25", "icon": "rect"},
                {"name": "二级上限 R=0.60", "icon": "rect"},
                {"name": "三级基准 R=1.00", "icon": "rect"},
                {"name": "现状评估", "icon": "rect"},
                {"name": "不干预预测", "icon": "circle"},
            ],
            "top": 6, "itemHeight": 8, "textStyle": {"fontSize": 10},
        },
        "radar": {
            "shape": "polygon",
            "indicator": [{"name": d, "max": 1.0, "min": -1.5} for d in DIMS],
            "splitNumber": 5,
            "axisName": {"color": "#2d3436", "fontSize": 12},
        },
        "series": [
            {"name": "一级上限 R=0.25", "type": "radar", "symbol": "none",
             "lineStyle": {"color": "#00b894", "width": 1.2, "opacity": 0.8},
             "silent": True, "data": [base(0.25)]},
            {"name": "二级上限 R=0.60", "type": "radar", "symbol": "none",
             "lineStyle": {"color": "#fdcb6e", "width": 1.4, "opacity": 0.9},
             "silent": True, "data": [base(0.60)]},
            {"name": "三级基准 R=1.00", "type": "radar", "symbol": "none",
             "lineStyle": {"color": "#d63031", "width": 1.6, "opacity": 0.7},
             "silent": True, "data": [base(1.0)]},
            {"name": "现状评估", "type": "radar", "symbol": "rect", "symbolSize": 11,
             "lineStyle": {"color": "#2d3436", "width": 2}, "itemStyle": {"color": "#2d3436"},
             "areaStyle": {"opacity": 0.10}, "z": 10,
             "data": [[axis_value(exp_scores[d]) for d in DIMS]]},
            {"name": "不干预预测", "type": "radar", "symbol": "circle", "symbolSize": 8,
             "lineStyle": {"color": "#0984e3", "type": "dashed", "width": 2},
             "itemStyle": {"color": "#0984e3"}, "areaStyle": {"opacity": 0.04}, "z": 10,
             "data": [[axis_value(pred_scores[d]) for d in DIMS]]},
        ],
    }


def bar_option(items_sub, title):
    names, data = [], []
    for it in items_sub:
        sp, lv = it["spec"], it["level"]
        names.append(f"{sp['id']} {sp['name']}")
        data.append({"value": 0 if lv is None else LEVEL_SCORE[lv] / 2,
                     "itemStyle": {"color": LEVEL_COLOR.get(lv, "#b2bec3")}})
    return {
        "title": {"text": title, "left": "center", "textStyle": {"fontSize": 12, "fontWeight": "normal"}},
        "tooltip": {"trigger": "axis", "axisPointer": {"type": "shadow"}},
        "grid": {"left": "2%", "right": "8%", "top": 36, "bottom": 8, "containLabel": True},
        "xAxis": {"type": "value", "min": 0, "max": 1, "interval": 0.25,
                  "name": "风险分 一级0｜二级0.5｜三级1", "nameLocation": "end"},
        "yAxis": {"type": "category", "data": list(reversed(names)), "axisLabel": {"fontSize": 11}},
        "series": [{"type": "bar", "barWidth": 14, "data": list(reversed(data)),
                    "label": {"show": True, "position": "right", "formatter": "{c}"}}],
    }


def spec_lines():
    return "\n".join(
        f"{s['id']}|{s['name']}|{s['dim']}|单位{s['unit']}|口径:{s['how']}|阈值:{s['rule']}|档位:{s['w']}"
        for s in SPECS
    )


def call_ark(basic, desc, overrides):
    prompt = f"""你是电池行业核心研发人员离职风险分析专家，请输出一份可直接用于HR决策的详细诊断报告。

第一步：对下列29项指标逐条给出【当前数值】和【不干预1-3个月后的预测数值】。
数值必须符合该指标单位与合理区间（加班填小时、比率填0-1小数、百分点差直接填数字）。
描述中毫无线索的，value 填 null，不要编造；有值时 pred_value 必须与当前值有合理差异。

指标清单（编号|名称|维度|单位|口径|三级标准|档位）：
{spec_lines()}

员工基础信息：{json.dumps(basic, ensure_ascii=False)}
员工情况描述：{desc}
人工确认数值（必须直接采用）：{json.dumps(overrides, ensure_ascii=False)}

第二步：基于这些数值写出详细诊断与干预方案。要求：
1) portrait：风险画像 200-300字，讲清"这个人为什么可能在什么时点离职"，串联薪酬、压力、发展、外部机会四条线，不要罗列指标名。
2) level_reason：说明整体定级的依据，引用3-5条关键指标的具体数值与阈值。
3) chain.push：3-5条持续推力，按影响大小排序，每条写明"哪个指标→怎么作用于人"。
4) chain.trigger：0-3条可能的离职触发事件，说明临界点在哪。
5) dim_diagnosis：6个维度逐条给出 evidence（关键指标与数值）、mechanism（如何推动离职）、trend（不干预会恶化到什么程度）。
6) interventions：5-8条可落地动作，每条包含 priority（P0立即/P1两周内/P2一季度）、target（针对哪个风险）、action（具体到可执行，含金额、频次、会议、制度等细节）、owner（责任方）、timeline（时限）、kpi（可验收的量化指标）、effect（预计把哪些指标从几级降到几级）。
7) monitor：30/60/90天的跟踪节奏与复盘动作。
8) summary：一段话整体判断。

只返回JSON，不要任何多余文字、不要markdown代码块，结构严格如下：
{{"indicators":[{{"id":1,"value":0.72,"pred_value":0.66,"basis":"依据"}}...共29条],
 "summary":"整体判断",
 "portrait":"风险画像",
 "level_reason":"定级依据",
 "chain":{{"push":["..."],"trigger":["..."]}},
 "dim_diagnosis":[{{"dim":"薪酬与激励","level":"三级·预警","evidence":"...","mechanism":"...","trend":"..."}}...共6条],
 "interventions":[{{"priority":"P0 立即","target":"...","action":"...","owner":"...","timeline":"...","kpi":"...","effect":"..."}}...5-8条],
 "monitor":["...","..."]}}
"""
    headers = {"Authorization": f"Bearer {ARK_API_KEY}", "Content-Type": "application/json"}
    payload = {"model": ARK_EP_ID, "messages": [{"role": "user", "content": prompt}], "temperature": 0.2}
    max_retry = 2
    last_err = None
    for attempt in range(max_retry + 1):
        try:
            resp = requests.post(API_URL, headers=headers, json=payload, timeout=95)
            resp.raise_for_status()
            content = resp.json()["choices"][0]["message"]["content"].strip()
            if content.startswith("```"):
                content = content.strip("`").strip()
                if content.lower().startswith("json"):
                    content = content[4:].strip()
            a, b = content.find("{"), content.rfind("}")
            if a >= 0 and b > a:
                content = content[a:b + 1]
            return json.loads(content)
        except Exception as e:
            last_err = e
            if attempt < max_retry:
                time.sleep(2)
            else:
                raise last_err


def mock_payload(values_only=False):
    vals = {1: 0.72, 2: -3, 3: 0.65, 4: 0, 5: 0.5, 6: 0.65, 7: 0.15, 8: 0.25, 9: 0.45,
            10: 0.4, 11: 63, 12: 8, 13: 1, 14: 0.9, 15: 100, 16: 2, 17: 0.5, 18: 2.2,
            19: 0.1, 20: 0.1, 21: 0.35, 22: 0.35, 23: 0.05, 24: 1, 25: 0.2,
            26: 1, 27: 1, 28: 20, 29: 1}
    pred = {1: 0.66, 2: -5, 3: 0.55, 4: 0, 5: 0.4, 6: 0.55, 7: 0.1, 8: 0.35, 9: 0.55,
            10: 0.6, 11: 78, 12: 12, 13: 1, 14: 0.88, 15: 130, 16: 3, 17: 0.35, 18: 2.2,
            19: 0.05, 20: 0.1, 21: 0.45, 22: 0.45, 23: 0.08, 24: 1, 25: 0.35,
            26: 2, 27: 1, 28: 12, 29: 1}
    if values_only:
        return vals
    return {
        "indicators": [{"id": i, "value": vals[i], "pred_value": pred[i], "basis": "模拟数据"} for i in vals],
        "summary": "【模拟】该员工处于三级预警：薪酬横向落差、加班强度、晋升停滞三条主线同时发力，并已出现外部接触这一触发信号。若不干预，未来1-3个月离职概率高。",
        "portrait": "张明的问题不是单点不满，而是三条线同时压下来。薪酬线上，同城同岗市场价约为他现有总包的1.39倍（外部薪酬比率0.72），且今年未调薪（涨幅偏离度-3个百分点），"
                    "这让他每个月发工资时都会重新算一次'值不值'；负荷线上，月均加班63小时、23点后下班8次，属于长期透支，身体代价可感；发展线上，两年未晋升、技术专家岗占比仅10%，看不到上升路径。"
                    "更关键的是，这三条线已经互相加固：加班挤掉了学习与准备面试的时间，但因为技能可迁移度低（2.2分），他对外部机会既渴望又缺乏底气，"
                    "一旦接到一个'能用现有技能立刻上手'的offer，走与不走的心理天平会迅速倾斜。目前已有外部公司接触，属于典型的推力累积完成、触发事件启动的阶段。",
        "level_reason": "整体判三级：29项中12项为三级，加权风险度0.735，远超三级基准0.60。关键支撑是外部薪酬比率0.72（<0.80为三级）、月均加班63小时（>50为三级）、"
                        "薪酬涨幅偏离度-3个百分点（<-2为三级）、研发晋升率0.10（<0.15为三级）；同时廉洁事件维度已有1次外部接触，满足'三条以上三级即进入个案干预'的规则。",
        "chain": {
            "push": ["外部薪酬比率0.72→每月可感的横向落差→持续的不满累积",
                     "月均加班63小时+深夜下班8次→身体与家庭代价→'不值得'的判断强化",
                     "研发晋升率0.10+专家岗占比0.10→看不到通道→对未来失去耐心",
                     "薪酬涨幅偏离度-3个百分点→调薪停滞→对组织诚意的怀疑"],
            "trigger": ["已出现外部公司接触：一旦下发录用并要求两周内到岗，离职会在30天内发生",
                        "下次绩效或项目奖兑现若再打折，会成为压垮的最后一根稻草",
                        "若发生一次强制调岗或与领导的技术路线冲突，可能在当周提出离职"]
        },
        "dim_diagnosis": [
            {"dim": "薪酬与激励", "level": "三级·预警", "evidence": "外部薪酬比率0.72、涨幅偏离度-3、兑现率0.65、未获授股权、兑现率0.5",
             "mechanism": "横向落差+纵向停滞+承诺打折三重叠加，是本月就可感知的经济账，也是最容易被外部offer直接对标击穿的一环。",
             "trend": "不调薪情况下，外部薪酬比率将降至0.66，落差从28%扩大到34%，随时可能被同城竞对精准挖走。"},
            {"dim": "考核与压力", "level": "三级·预警", "evidence": "研发周期压缩率0.65、意见采纳率0.15、协同内耗0.25、质量事故追责0.4起/年",
             "mechanism": "验证周期被压缩到标准的65%，方案采纳率仅15%，意味着'责任大、话语权小'，长期形成无力感。",
             "trend": "若项目继续赶节点，采纳率会降至0.10、内耗升至0.35，从'累'转为'憋屈'，离职意愿会从想法变成行动。"},
            {"dim": "工作强度与环境", "level": "三级·预警", "evidence": "月均加班63小时、深夜下班8次/月、驻厂100天、体检异常2项",
             "mechanism": "持续超法定上限75%的加班，加上驻厂与体检指标，构成身体层面的硬约束，是家庭矛盾与健康问题的直接来源。",
             "trend": "不干预将升至78小时、12次/月、驻厂130天、体检异常3项，进入健康风险区间，可能触发'被迫离职休养'。"},
            {"dim": "职业发展", "level": "三级·预警", "evidence": "主线技术存续度0.50、技能可迁移度2.2、晋升率0.10、专家岗占比0.10、低价值任务0.35",
             "mechanism": "技能与本公司工艺强绑定（2.2分），外部可迁移性差，但内部晋升又堵死，形成'走不痛快、留不甘心'的夹层状态。",
             "trend": "再一年不晋升，晋升率降至0.05，技能可迁移度随技术路线迭代进一步下降，会从'想走'变成'被动被优化'。"},
            {"dim": "行业变革", "level": "二级·关注", "evidence": "新技术路线占比0.35、编制收缩0.05、数字化技能1级、新标准工作量增幅0.20",
             "mechanism": "团队在向新路线切换，他现有技能只部分适配，属于背景性压力，短期不直接决定去留，但会放大不安全感。",
             "trend": "新路线占比升至0.45、编制再收缩，会成为压在他身上的第二层不确定性。"},
            {"dim": "临界事件", "level": "二级·关注", "evidence": "离职前重大事件1次、调岗冲突1次、录用至离职间隔20天、家庭健康事件1次",
             "mechanism": "已经出现外部接触与一次冲突记录，说明从'持续不满'进入'具体行动'阶段，触发窗口正在打开。",
             "trend": "若录用要求两周内到岗，间隔天数将降至12天，进入三级，离职几乎不可逆。"}
        ],
        "interventions": [
            {"priority": "P0 立即（7天内）", "target": "薪酬横向落差（指标1、2）",
             "action": "按当地同职能同职级中位数重算总包，先做一次不低于12%的结构性调薪（基本工资+项目津贴），并把下次调薪窗口锁定在6个月内；同步给出书面说明，讲清调薪依据与后续节奏。",
             "owner": "HRBP + 部门负责人 + 薪酬COE", "timeline": "7天内出方案，当月生效",
             "kpi": "外部薪酬比率由0.72提升至0.90以上；涨幅偏离度回到0以上",
             "effect": "预计指标1由三级降至二级、指标2由三级降至一级，整体加权风险度下降约0.08"},
            {"priority": "P0 立即（7天内）", "target": "加班与负荷（指标11、12）",
             "action": "从项目排期里划出'不可侵占的休息日'，连续两周把月加班压到36小时以内；把他手上两条非关键路径任务转给辅助岗；深夜下班改为次日弹性上班，减少23点后打卡。",
             "owner": "直属上级 + 项目管理办公室", "timeline": "本周起执行，两周验收",
             "kpi": "月均加班≤36小时；深夜下班≤2次/月",
             "effect": "指标11由三级降至一级、指标12由三级降至二级，身体与家庭压力同步缓解"},
            {"priority": "P0 立即（7天内）", "target": "通道与成长（指标19、18）",
             "action": "给出书面技术通道时间表：明确下一次晋升评审的时点（不超过6个月）、需要达成的3项具体交付物；安排他进入一条主线技术项目担任模块负责人；同步提供每月4小时的技能迁移培训（跨路线工艺+数据建模）。",
             "owner": "技术委员会 + 直属上级 + 培训中心", "timeline": "两周内出具书面计划，6个月内评审",
             "kpi": "晋升评审时点书面确认；技能可迁移度由2.2提升至2.8以上",
             "effect": "指标19由三级降至二级、指标18由三级降至二级，'留不甘心'的夹层状态被打开"},
            {"priority": "P1 两周内", "target": "话语权与内耗（指标7、8）",
             "action": "建立技术评审的双签机制：涉及他负责模块的技术决策必须有其评审意见；把跨部门变更单流程从5个部门压到3个，指定一名对接人；每月一次'研发-工艺-采购'联席会，把甩锅问题摆到桌面解决。",
             "owner": "研发总监 + 流程管理部", "timeline": "两周内上线机制，一个月看数据",
             "kpi": "研发意见采纳率由0.15升至0.30以上；协同内耗工时占比由0.25降至0.15以下",
             "effect": "指标7由三级降至二级、指标8由三级降至二级"},
            {"priority": "P1 两周内", "target": "承诺兑现与激励（指标3、5）",
             "action": "对已承诺但打折的项目奖做一次补差结算，并书面承诺后续兑现规则（不再与效益二次挂钩）；评估将其纳入下一期股权激励名单，或先给分红权。",
             "owner": "财务 + HRBP", "timeline": "两周内完成补差，下期激励名单同步",
             "kpi": "浮动薪酬兑现率≥0.95；长期激励覆盖由0升至0.5（仅分红权）以上",
             "effect": "指标3由三级降至一级、指标4由三级降至二级，重建信任"},
            {"priority": "P1 两周内", "target": "关键人物挽留与触发阻断（指标26、27、28）",
             "action": "由部门一号位做一次一对一深谈，明确了解外部机会进展；准备'反offer'方案（薪酬+职级+项目负责人三件套）；一旦确认录用通知，48小时内给出正式挽留方案。",
             "owner": "部门一号位 + HRD", "timeline": "本周内面谈，触发后48小时响应",
             "kpi": "面谈记录归档；挽留响应≤48小时；录用至离职间隔≥30天",
             "effect": "阻断触发链条，把指标28拉回一级，避免30天内快速流失"},
            {"priority": "P2 一季度", "target": "环境与结构性风险（指标17、22、23、24）",
             "action": "把部门技术路线图公开到模块级，明确他所在主线的存续期；将新技术路线项目比例控制在30%以内并配套转岗培训；冻结收缩期不再新增合同工替代核心岗。",
             "owner": "研发总监 + 战略部", "timeline": "一季度内完成路线图发布",
             "kpi": "主线存续度≥0.60；新路线项目占比≤0.30；数字化技能由1级升至2级",
             "effect": "环境类指标回到一级/二级，降低不安全感带来的二次冲击"},
            {"priority": "P2 一季度", "target": "制度性复盘",
             "action": "把本次个案的三级项纳入部门季度风险看板，按'三级人数占比+中位数'统计，而不是平均数；对同类岗位做一次薪酬与工时的横向体检，避免单点修补。",
             "owner": "HRBP + 组织发展", "timeline": "季度末复盘",
             "kpi": "核心研发三级项占比下降；同岗位外部薪酬比率≥0.90",
             "effect": "从个案干预升级为组织层面的风险治理"}
        ],
        "monitor": ["第7天：复核调薪方案落地、加班是否回落到36小时以内，确认外部机会进展",
                    "第30天：重跑29项指标，重点看指标1、2、11、12、19是否从三级降级，加权风险度目标降至0.45以下",
                    "第60天：评估晋升时间表执行情况与技能培训进度，检查承诺兑现是否到位",
                    "第90天：整体复评，若仍有≥3条三级，升级至部门一号位牵头的留人专班；若降至≤0.25，转入季度常规跟踪"],
        "retention": ["对标同城同岗中位数，做一次不低于12%的结构性调薪",
                      "连续两周把月加班压回36小时以内",
                      "给出书面的技术通道晋升时间表并进入主线项目",
                      "48小时内响应外部录用，准备反offer方案"],
    }


DIM_MECH = {
    "薪酬与激励": "横向落差、纵向停滞、承诺打折三重叠加，是当月就能感知的经济账，最容易被外部offer直接对标击穿。",
    "考核与压力": "责任大、话语权小，验证周期被压缩但追责照旧，长期形成无力感，比单纯忙碌更伤人。",
    "工作强度与环境": "加班与驻厂构成身体层面的硬约束，是家庭矛盾、健康问题与'被迫离职'的直接来源。",
    "职业发展": "内部晋升堵死、外部技能又不通用，形成'走不痛快、留不甘心'的夹层状态。",
    "行业变革": "技术路线切换与编制收缩带来不安全感，属背景性压力，会放大其他维度的不满。",
    "临界事件": "从持续不满进入具体行动阶段的信号，决定离职发生的时点而不是原因。",
}

DIM_ACTION = {
    "薪酬与激励": ("对标同城同岗中位数重算总包，先做一次结构性调薪并锁定下次调薪窗口", "HRBP+薪酬COE+部门负责人", "外部薪酬比率≥0.90，涨幅偏离度回到0以上"),
    "考核与压力": ("建立技术决策双签机制，把方案采纳率纳入上级考核，压缩跨部门变更流程", "研发总监+流程管理部", "意见采纳率≥0.30，协同内耗占比≤0.15"),
    "工作强度与环境": ("划出不可侵占的休息日，转移非关键路径任务，23点后打卡改为次日弹性", "直属上级+PMO", "月均加班≤36小时，深夜下班≤2次/月"),
    "职业发展": ("出具书面晋升时间表与3项交付物，安排进主线项目，配套技能迁移培训", "技术委员会+直属上级", "晋升评审时点确认，技能可迁移度≥2.8"),
    "行业变革": ("公开技术路线图到模块级，控制新路线项目比例，配套转岗培训", "研发总监+战略部", "主线存续度≥0.60，新路线占比≤0.30"),
    "临界事件": ("部门一号位一对一深谈，掌握外部机会进展，准备反offer方案并48小时响应", "部门一号位+HRD", "面谈归档，录用至离职间隔≥30天"),
}


def auto_diagnosis(items, ds, dl, ps, lv, wscore):
    """模型没给全时，用指标数据自动生成同样结构的详细诊断与干预"""
    dim_diag = []
    for d in DIMS:
        sub = [it for it in items if it["spec"]["dim"] == d]
        bad = sorted([it for it in sub if it["level"] in (2, 3)],
                     key=lambda it: (it["level"], WEIGHT[it["spec"]["w"]]), reverse=True)
        ev = "；".join(
            f"{it['spec']['id']} {it['spec']['name']}{it['value']:g}{it['spec']['unit']}"
            f"（{LEVEL_NAME[it['level']]}，标准{it['spec']['rule']}）"
            for it in bad[:3]
        ) or "各指标均未越过二级阈值，暂无明显风险项"
        dim_diag.append({
            "dim": d, "level": LEVEL_NAME[dl[d]], "evidence": ev,
            "mechanism": DIM_MECH[d],
            "trend": f"不干预则维度风险度由{ds[d]:.2f}升至{ps[d]:.2f}，" + (
                "进入三级预警，成为主导推力" if ps[d] > 0.60 else "维持在关注区间，持续消耗"),
        })

    push = []
    for it in sorted([it for it in items if it["level"] == 3],
                     key=lambda it: WEIGHT[it["spec"]["w"]], reverse=True)[:5]:
        sp = it["spec"]
        push.append(f"{sp['id']} {sp['name']}{it['value']:g}{sp['unit']}（{sp['rule']}）→ 持续推动离职意愿累积")

    trig = [f"{it['spec']['name']}已达三级（{it['value']:g}{it['spec']['unit']}），触发窗口已打开"
            for it in items if it["spec"]["dim"] == "临界事件" and it["level"] == 3]
    if not trig:
        trig = ["暂无明显触发事件，但三级推力项已累积，需重点监控下一次绩效兑现与调薪窗口"]

    ivs = []
    for d in DIMS:
        if dl[d] < 2:
            continue
        target, owner, kpi = DIM_ACTION[d]
        pri = "P0 立即（7天内）" if dl[d] == 3 and ds[d] >= 0.70 else ("P1 两周内" if dl[d] == 3 else "P2 一季度")
        ivs.append({"priority": pri, "target": f"{d}｜{LEVEL_NAME[dl[d]]}", "action": target,
                    "owner": owner, "timeline": "7天" if pri.startswith("P0") else ("两周" if pri.startswith("P1") else "一季度"),
                    "kpi": kpi, "effect": f"目标把{d}维度风险度由{ds[d]:.2f}压到0.25以下"})
    if not ivs:
        ivs.append({"priority": "P2 一季度", "target": "常规保留", "action": "维持季度复评与一次发展面谈",
                    "owner": "HRBP", "timeline": "季度", "kpi": "加权风险度≤0.25", "effect": "防止风险回流"})

    return {
        "portrait": f"整体处于{LEVEL_NAME[lv]}，加权风险度{wscore:.2f}。三级项集中在"
                    + "、".join(d for d in DIMS if dl[d] == 3) + "；"
                    "这些维度相互加固：负荷挤压恢复与择业准备时间，薪酬落差削弱留任意愿，通道受阻让人看不到等待的价值。",
        "level_reason": f"29项中{sum(1 for it in items if it['level']==3)}项三级，加权风险度{wscore:.2f}；"
                        f"一级上限0.25、三级基准0.60，当前已越过三级线。",
        "chain": {"push": push, "trigger": trig},
        "dim_diagnosis": dim_diag,
        "interventions": ivs,
        "monitor": ["第7天：复核P0动作落地与关键指标变化", "第30天：重跑29项，目标加权风险度降至0.45以下",
                    "第60天：检查承诺兑现与晋升/培训进度", "第90天：整体复评，仍有≥3条三级则升级专班"],
    }


def render_report(rep, report_idx="main"):
    items = build_items(rep.get("values", {}), rep.get("pred_values"))
    lv, wscore = overall_level(items)
    ds = dim_scores(items)
    ps = dim_scores(items, key="pred_level")
    dl = dim_levels(items)
    pdl = dim_levels(items, "pred_level")

    auto = auto_diagnosis(items, ds, dl, ps, lv, wscore)
    portrait = rep.get("portrait") or auto["portrait"]
    level_reason = rep.get("level_reason") or auto["level_reason"]
    chain = rep.get("chain") or auto["chain"]
    dim_diag = rep.get("dim_diagnosis") or auto["dim_diagnosis"]
    ivs = rep.get("interventions") or auto["interventions"]
    monitor = rep.get("monitor") or auto["monitor"]

    st.markdown(f"### 整体结论：{LEVEL_NAME[lv]}")
    if lv == 3:
        st.error(f"加权风险度 {wscore:.2f}（一级上限 0.25｜三级基准 0.60）｜三级预警 {sum(1 for it in items if it['level']==3)} 条，进入个案干预")
    elif lv == 2:
        st.warning(f"加权风险度 {wscore:.2f}（一级上限 0.25｜三级基准 0.60）｜存在关注项，纳入月度跟踪与面谈")
    else:
        st.success(f"加权风险度 {wscore:.2f}（一级上限 0.25）｜整体正常，季度复核")

    if rep.get("summary"):
        st.write(rep["summary"])

    # ---------- 详细诊断 ----------
    st.markdown("#### 一、风险画像")
    st.write(portrait)
    st.info(f"**定级依据**：{level_reason}")

    st.markdown("#### 二、风险传导链条")
    c1, c2 = st.columns(2)
    with c1:
        st.markdown("**持续推力（长期累积）**")
        for s in chain.get("push", []):
            st.markdown(f"- {s}")
    with c2:
        st.markdown("**触发事件（决定时点）**")
        for s in chain.get("trigger", []):
            st.markdown(f"- {s}")
    st.caption("判断逻辑：推力决定「想不想走」，触发决定「什么时候走」；两条线同时成立时，离职通常在一个月内发生。")

    st.markdown("#### 三、分维度诊断")
    rows = []
    for it in dim_diag:
        rows.append({
            "维度": it.get("dim", ""),
            "等级": it.get("level", ""),
            "关键证据": it.get("evidence", ""),
            "作用机理": it.get("mechanism", ""),
            "不干预趋势": it.get("trend", ""),
        })
    st.dataframe(rows, use_container_width=True)

    tri = [it for it in items if it["level"] == 3]
    if tri:
        st.markdown("**三级预警明细（优先处理）**")
        st.dataframe([{
            "编号": it["spec"]["id"], "指标": it["spec"]["name"],
            "当前值": f"{it['value']:g}{it['spec']['unit']}",
            "判级标准": it["spec"]["rule"], "档位": it["spec"]["w"],
            "取数口径": it["spec"]["how"],
        } for it in tri], use_container_width=True)

    # ---------- 图表 ----------
    st.markdown("#### 四、六大维度雷达（含等级基准线）")
    st_echarts(options=radar_option(ds, ps, dl, pdl), height="520px")
    st.caption("绿线＝一级上限(R=0.25)：现状在线内即一级正常｜黄线＝二级上限(R=0.60)：绿黄之间即二级关注｜红线＝三级基准(R=1.00)：越过黄线即三级预警。黑实线＝现状，蓝虚线＝不干预预测。")

    st.markdown("#### 五、每个维度的等级水准与当前落点")
    band_rows = []
    for d in DIMS:
        b, gap = nearest_band(ds[d])
        band_rows.append({
            "维度": d,
            "一级正常": "R≤0.25（全一级典型值0.00）",
            "二级关注": "0.25＜R≤0.60（全二级典型值0.50）",
            "三级预警": "R＞0.60 或≥2条三级（全三级＝1.00）",
            "当前风险度R": f"{ds[d]:.3f}",
            "当前等级": LEVEL_NAME[dl[d]],
            "最贴合基准": f"{LEVEL_NAME[b]}（偏差{gap:.3f}）",
            "预测等级": LEVEL_NAME[pdl[d]] if pdl[d] else "—",
            "预测风险度": f"{ps[d]:.3f}",
        })
    st.dataframe(band_rows, use_container_width=True)

    st.markdown("#### 六、细分指标风险条形图")
    choice = st.selectbox("选择维度", ["全部维度"] + DIMS, key=f"dimsel_{report_idx}")
    if choice == "全部维度":
        sub, h = items, 880
    else:
        sub, h = [it for it in items if it["spec"]["dim"] == choice], 240
    st_echarts(options=bar_option(sub, "绿=一级正常｜黄=二级关注｜红=三级预警"), height=f"{h}px")

    st.markdown("#### 七、29项指标明细")
    rows2 = []
    for it in items:
        sp = it["spec"]
        rows2.append({
            "编号": sp["id"], "指标": sp["name"], "维度": sp["dim"],
            "当前值": "—" if it["value"] is None else f"{it['value']:g}{sp['unit']}",
            "判定": LEVEL_NAME[it["level"]] if it["level"] else "缺失",
            "预测值": "—" if it["pred_value"] is None else f"{it['pred_value']:g}{sp['unit']}",
            "预测判定": LEVEL_NAME[it["pred_level"]] if it["pred_level"] else "—",
            "档位": sp["w"], "判级标准": sp["rule"],
        })
    st.dataframe(rows2, use_container_width=True, height=420)

    # ---------- 干预方案 ----------
    st.markdown("#### 八、干预方案（按优先级）")
    for i, iv in enumerate(ivs, 1):
        with st.expander(f"{iv.get('priority','—')}｜{iv.get('target','')}", expanded=(i == 1)):
            st.markdown(f"**具体动作**：{iv.get('action','')}")
            st.markdown(f"**责任方**：{iv.get('owner','')}　**时限**：{iv.get('timeline','')}")
            st.markdown(f"**验收指标**：{iv.get('kpi','')}")
            st.markdown(f"**预期效果**：{iv.get('effect','')}")

    st.markdown("**干预方案一览**")
    st.dataframe([{
        "优先级": iv.get("priority", ""), "针对风险": iv.get("target", ""),
        "责任方": iv.get("owner", ""), "时限": iv.get("timeline", ""),
        "验收指标": iv.get("kpi", ""),
    } for iv in ivs], use_container_width=True)

    st.markdown("#### 九、跟踪节奏")
    for s in monitor:
        st.markdown(f"- {s}")



st.title("🔋 电池行业核心研发人员离职风险评估系统")
st.caption("指标口径与三级阈值取自《电池行业核心研发人员流动指标构建报告》；雷达图叠加一级/二级/三级基准线，看现状与标准线的贴合度")

tab1, tab2, tab3 = st.tabs(["① 快速风险评估", "② 深度归因分析", "③ 后台案例库"])

with tab1:
    left, right = st.columns([1, 1])
    with left:
        st.subheader("员工信息")
        name = st.text_input("姓名")
        dept = st.text_input("部门 / 项目组")
        role = st.text_input("岗位 / 职级")
        tenure = st.text_input("司龄")

        st.subheader("员工情况描述")
        desc = st.text_area("把已知情况一段写清，模型据此拆到29项指标", height=250,
                            placeholder="例：张明，电芯研发部，配方研发工程师，司龄2年7个月。近三个月项目集中交付，经常21点后下班，月加班约60小时；同城同岗薪酬约为市场八成；今年未调薪；部门技术通道名额少，两年未晋升；与同事配合正常；领导临时改需求多，方案很少被采纳；近期有外部公司接触。")

        with st.expander("可选：补充关键数值（填了优先于描述推断）"):
            ov = {}
            v11 = st.number_input("月均加班时长（小时）", min_value=0.0, max_value=250.0, value=None, step=1.0)
            v12 = st.number_input("深夜下班频次（次/月）", min_value=0.0, max_value=31.0, value=None, step=1.0)
            v1 = st.number_input("外部薪酬比率（市场=1）", min_value=0.0, max_value=3.0, value=None, step=0.01)
            v2 = st.number_input("薪酬涨幅偏离度（百分点）", min_value=-30.0, max_value=30.0, value=None, step=0.5)
            v15 = st.number_input("驻厂出差天数（天/年）", min_value=0.0, max_value=365.0, value=None, step=1.0)
            v16 = st.number_input("体检异常项数（项）", min_value=0.0, max_value=30.0, value=None, step=1.0)
            v19 = st.number_input("近三年晋升次数（次）", min_value=0.0, max_value=3.0, value=None, step=1.0)
            for k, v in {1: v1, 2: v2, 11: v11, 12: v12, 15: v15, 16: v16, 19: v19}.items():
                if v is not None:
                    ov[k] = float(v)

        use_mock = st.checkbox("离线模拟测试（不调用大模型）", value=False)
        run = st.button("生成风险评估", type="primary", use_container_width=True)

    with right:
        if run:
            if not desc.strip() and not ov:
                st.warning("请至少填写情况描述或补充数值。")
            else:
                with st.spinner("正在按29项指标取值判级..."):
                    try:
                        if use_mock:
                            pay = mock_payload()
                        else:
                            if not ARK_API_KEY or not ARK_EP_ID:
                                st.error("缺少 ARK_API_KEY 或 ARK_EP_ID，请在 Secrets 配置，或勾选离线模拟。")
                                st.stop()
                            pay = call_ark({"姓名": name, "部门": dept, "岗位": role, "司龄": tenure}, desc, ov)
                        vals, preds = {}, {}
                        for row in pay.get("indicators", []):
                            vals[int(row["id"])] = row.get("value")
                            preds[int(row["id"])] = row.get("pred_value")
                        for k, v in ov.items():
                            vals[k] = v
                            preds.setdefault(k, v)
                        rep = {
                            "ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                            "basic": {"姓名": name, "部门": dept, "岗位": role, "司龄": tenure},
                            "desc": desc,
                            "report": {
                                "values": vals, "pred_values": preds,
                                "summary": pay.get("summary", ""),
                                "portrait": pay.get("portrait", ""),
                                "level_reason": pay.get("level_reason", ""),
                                "chain": pay.get("chain", {}),
                                "dim_diagnosis": pay.get("dim_diagnosis", []),
                                "interventions": pay.get("interventions", []),
                                "monitor": pay.get("monitor", []),
                                "retention": pay.get("retention", []),
                            },
                            "summary": pay.get("summary", ""),
                            "portrait": pay.get("portrait", ""),
                            "values": vals, "pred_values": preds,
                        }
                        items = build_items(vals, preds)
                        lv, w = overall_level(items)
                        rep["overall"], rep["weighted"] = lv, w
                        st.session_state["latest_report"] = rep
                        save_case(rep)
                        st.success(f"评估完成：{LEVEL_NAME[lv]}")
                    except Exception as e:
                        st.error(f"生成失败：{e}")

        rep = st.session_state.get("latest_report")
        if rep:
            st.markdown(f"### 整体风险等级｜{LEVEL_NAME[rep['overall']]}")
            st.markdown(f"加权风险度 **{rep['weighted']:.2f}**（一级上限 0.25｜三级基准 0.60）")
            if rep["summary"]:
                st.info(rep["summary"])
            items = build_items(rep["values"], rep.get("pred_values"))
            tri = [f"{it['spec']['id']} {it['spec']['name']}" for it in items if it["level"] == 3]
            if tri:
                st.markdown("**三级预警项**：" + "、".join(tri))
            st.caption("详细风险画像、传导链条、分维度诊断、8条分级干预方案与30/60/90天跟踪节奏，见「② 深度归因分析」。")
        else:
            st.info("填写左侧信息后点「生成风险评估」，这里显示整体等级。")

with tab2:
    rep = st.session_state.get("latest_report")
    if not rep:
        st.info("请先在「① 快速风险评估」生成一次评估。")
    else:
        st.subheader(f"{rep['basic'].get('姓名') or '该员工'}｜{rep['basic'].get('部门','')}｜{rep['ts']}")
        render_report(rep["report"], report_idx="tab2")

with tab3:
    lib = load_cases()
    st.subheader(f"后台案例库（共 {len(lib)} 条）")
    if not lib:
        st.write("暂无记录")
    else:
        rows = []
        for i, c in enumerate(lib):
            items = build_items(c.get("values", {}), None)
            rows.append({
                "序号": i + 1, "时间": c.get("ts", ""),
                "姓名": c.get("basic", {}).get("姓名", ""),
                "部门": c.get("basic", {}).get("部门", ""),
                "整体等级": LEVEL_NAME.get(c.get("overall"), ""),
                "加权风险度": c.get("weighted", ""),
                "三级项数": sum(1 for it in items if it["level"] == 3),
            })
        st.dataframe(rows, use_container_width=True)

        buf = io.StringIO()
        wr = csv.writer(buf)
        wr.writerow(["时间", "姓名", "部门", "岗位", "整体等级", "加权风险度", "描述", "结论"])
        for c in lib:
            wr.writerow([c.get("ts", ""), c.get("basic", {}).get("姓名", ""), c.get("basic", {}).get("部门", ""),
                         c.get("basic", {}).get("岗位", ""), LEVEL_NAME.get(c.get("overall"), ""),
                         c.get("weighted", ""), c.get("desc", ""), c.get("summary", "")])
        st.download_button("导出案例库 CSV", buf.getvalue(), file_name="离职风险案例库.csv", mime="text/csv")

        idx = st.selectbox("选择案例回看", [f"{i+1}|{c.get('ts','')}|{c.get('basic',{}).get('姓名','')}" for i, c in enumerate(lib)])
        select_no = int(idx.split("|")[0]) - 1
        rec = lib[select_no]
        st.divider()
        render_report(rec.get("report") or {"values": rec.get("values", {}),
                                            "pred_values": rec.get("pred_values", {}),
                                            "summary": rec.get("summary", ""),
                                            "retention": rec.get("retention", [])},
                      report_idx=f"tab3_{select_no}")
