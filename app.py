# -*- coding: utf-8 -*-
# 锂电研发人员离职风险智能评估系统
# 输入方式：直接填写员工基础信息 + 一段综合情况描述，系统自动拆解6维度并生成雷达图

import streamlit as st
from streamlit_echarts import st_echarts
import requests
import json
import os
from datetime import datetime

# ====================== 页面基础配置 ======================
st.set_page_config(page_title="锂电研发离职风险评估系统", layout="wide")
st.title("🔋 锂电研发人员离职风险智能评估系统 | 薪动联盟")

# ====================== API 配置（从 Secrets 读取） ======================
API_URL = "https://ark.cn-beijing.volces.com/api/v3/chat/completions"
ARK_API_KEY = st.secrets.get("ARK_API_KEY", "")
ARK_EP_ID = st.secrets.get("ARK_EP_ID", "")

# ====================== 后台案例库 ======================
CASE_FILE = "case_library.json"
DIMENSIONS = ["薪酬与激励", "考核与压力", "工作负荷", "成长发展", "团队氛围", "领导管理"]


def load_case_library():
    if os.path.exists(CASE_FILE):
        try:
            with open(CASE_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except (json.JSONDecodeError, IOError):
            return []
    return []


def save_case_library(case):
    lib = load_case_library()
    lib.append(case)
    with open(CASE_FILE, "w", encoding="utf-8") as f:
        json.dump(lib, f, ensure_ascii=False, indent=2)


# ====================== 雷达图配置 ======================
def build_radar_option(exp_data, pred_data):
    return {
        "tooltip": {"trigger": "item"},
        "legend": {
            "data": [
                {"name": "实验值", "icon": "rect"},
                {"name": "预测值", "icon": "circle"}
            ],
            "top": 10
        },
        "radar": {
            "shape": "polygon",
            "indicator": [
                {"name": dim, "max": 1.0, "min": -1.5} for dim in DIMENSIONS
            ],
            "splitNumber": 5
        },
        "series": [
            {
                "name": "实验值",
                "type": "radar",
                "symbol": "rect",
                "symbolSize": 12,
                "lineStyle": {"color": "#d63031"},
                "itemStyle": {"color": "#d63031"},
                "areaStyle": {"opacity": 0.1},
                "data": [exp_data]
            },
            {
                "name": "预测值",
                "type": "radar",
                "symbol": "circle",
                "symbolSize": 10,
                "lineStyle": {"color": "#0984e3", "type": "dashed"},
                "itemStyle": {"color": "#0984e3"},
                "areaStyle": {"opacity": 0.05},
                "data": [pred_data]
            }
        ]
    }


def render_radar(exp_data, pred_data):
    st_echarts(options=build_radar_option(exp_data, pred_data), height="600px")


# ====================== 大模型评估接口 ======================
def ark_evaluate(basic_info, description):
    prompt = f"""
你是资深锂电研发人才离职风险专家。请根据下面这位员工的基础信息和综合情况描述，
自行梳理并评估以下6个维度：薪酬与激励、考核与压力、工作负荷、成长发展、团队氛围、领导管理。
每个维度打分取值范围 -1.5 ~ 1，分数越高代表离职风险越高（负数代表风险偏低）。
exp 为结合当前实际情况的评估分，pred 为结合后续趋势的预测分。

员工基础信息：{basic_info}
员工综合情况描述：{description}

严格按以下 JSON 格式返回，不要输出任何多余文字或解释：
{{
  "exp": [薪酬分, 考核分, 工作负荷分, 成长分, 团队氛围分, 领导管理分],
  "pred": [薪酬分, 考核分, 工作负荷分, 成长分, 团队氛围分, 领导管理分],
  "risk_summary": "总体风险等级判断 + 各维度要点 + 针对性干预建议"
}}
"""
    headers = {
        "Authorization": f"Bearer {ARK_API_KEY}",
        "Content-Type": "application/json"
    }
    payload = {
        "model": ARK_EP_ID,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.3
    }
    resp = requests.post(API_URL, headers=headers, json=payload, timeout=60)
    resp.raise_for_status()
    res_json = resp.json()
    content = res_json["choices"][0]["message"]["content"]
    content = content.strip().strip("`")
    if content.startswith("json"):
        content = content[4:].strip()
    return json.loads(content)


# ====================== 离线模拟（无密钥时预览效果） ======================
def mock_evaluate():
    return {
        "exp": [0.6, 0.4, 0.7, -0.3, -0.2, 0.1],
        "pred": [0.55, 0.45, 0.62, -0.25, -0.15, 0.08],
        "risk_summary": "【模拟测试结果】该员工工作负荷维度风险偏高，薪酬激励存在一定隐患；建议沟通近期工作量，并同步薪酬与发展预期。"
    }


# ====================== 页面输入区 ======================
col1, col2 = st.columns([1, 1.2])

with col1:
    st.subheader("📝 员工信息录入")
    emp_name = st.text_input("员工姓名")
    emp_dept = st.text_input("研发部门")
    emp_role = st.text_input("岗位 / 职级")
    emp_tenure = st.text_input("司龄")

    st.markdown("---")
    st.write("📋 员工综合情况描述（一段写清即可，模型会自动拆到6个维度）")
    description = st.text_area(
        "例如：薪酬水平与满意度、近期考核与压力、加班与工作量、晋升与成长、团队关系、直属领导管理方式等",
        height=220,
        placeholder="例：入职两年，负责电芯配方研发；近期项目节点紧，经常加班；对当前薪酬不太满意；晋升通道不够清晰；和同事配合顺畅；直属领导安排任务较急，沟通偏少……"
    )

    use_mock = st.checkbox("🧪 离线模拟测试（不调用大模型，先预览页面与图表效果）", value=False)
    run_btn = st.button("🚀 生成离职风险评估", type="primary")

# ====================== 评估主逻辑 ======================
if run_btn:
    if not description.strip():
        st.warning("⚠️ 请先填写员工综合情况描述，再生成评估。")
        st.stop()

    basic_info = {
        "姓名": emp_name,
        "部门": emp_dept,
        "岗位职级": emp_role,
        "司龄": emp_tenure
    }

    with st.spinner("AI正在分析员工信息，生成风险雷达图..."):
        try:
            if use_mock:
                result = mock_evaluate()
            else:
                if not ARK_API_KEY or not ARK_EP_ID:
                    st.error("⚠️ 缺少 ARK_API_KEY 或 ARK_EP_ID，请在 Secrets 中配置；或先勾选离线模拟测试。")
                    st.stop()
                result = ark_evaluate(basic_info, description)

            exp = result["exp"]
            pred = result["pred"]
            summary = result["risk_summary"]
            radar_option = build_radar_option(exp, pred)

            case_record = {
                "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "basic": basic_info,
                "description": description,
                "exp": exp,
                "pred": pred,
                "radar_option": radar_option,
                "summary": summary
            }
            save_case_library(case_record)

            with col2:
                st.subheader("📊 6维离职风险雷达对比图")
                render_radar(exp, pred)
                st.info("✅ 红色方块=当前评估值｜蓝色虚线圆点=趋势预测值")
                st.markdown("### 📋 风险诊断与干预建议")
                st.write(summary)

            st.success("✅ 本次评估结果与雷达图已自动存入后台案例库。")
        except Exception as e:
            st.error(f"评估失败：{e}")

# ====================== 后台历史案例库（可还原雷达图） ======================
with st.expander("📚 查看全部历史评估案例库（后台存档，可还原雷达图）"):
    all_case = load_case_library()

    if len(all_case) == 0:
        st.write("暂无评估案例")
    else:
        table_rows = []
        for idx, case in enumerate(all_case):
            basic = case.get("basic", {})
            table_rows.append({
                "序号": idx + 1,
                "评估时间": case.get("time", ""),
                "姓名": basic.get("姓名", case.get("name", "")),
                "部门": basic.get("部门", case.get("dept", "")),
                "风险结论": case.get("summary", "")
            })
        st.dataframe(table_rows, use_container_width=True)

        st.markdown("---")
        st.write("🔍 选择一条历史案例，还原当时的雷达对比图：")
        options = [f"#{r['序号']} {r['评估时间']} {r['姓名']}（{r['部门']}）" for r in table_rows]
        selected = st.selectbox("选择历史案例", options)
        selected_idx = options.index(selected)
        case = all_case[selected_idx]

        if "radar_option" in case:
            st_echarts(options=case["radar_option"], height="500px")
        else:
            render_radar(case["exp"], case["pred"])

        st.markdown("### 📋 当时的风险诊断与干预建议")
        st.write(case.get("summary", ""))
        with st.expander("查看该案例的后台存档明细"):
            st.json(case)
