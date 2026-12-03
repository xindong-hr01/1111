# -*- coding: utf-8 -*-
# 锂电研发人员离职风险智能评估系统
# 功能：6维度录入 -> 大模型评估 -> 雷达对比图（实验值/预测值）-> 后台案例库自动存档 -> 历史案例可还原出图

import streamlit as st
from streamlit_echarts import st_echarts
import requests
import json
import os
from datetime import datetime

# ====================== 页面基础配置 ======================
st.set_page_config(page_title="锂电研发离职风险评估系统", layout="wide")
st.title("🔋 锂电研发人员离职风险智能评估系统 | 薪动联盟")

# ====================== API 配置（密钥在 Streamlit 后台 Secrets 填写，不要写死在代码里） ======================
API_URL = "https://ark.cn-beijing.volces.com/api/v3/chat/completions"
MODEL_ID = "doubao-pro"
ARK_API_KEY = st.secrets.get("ARK_API_KEY", "")

# ====================== 后台案例库（持久化存储，图的数据也一并存在后台） ======================
CASE_FILE = "case_library.json"

DIMENSIONS = ["薪酬与激励", "考核与压力", "工作负荷", "成长发展", "团队氛围", "领导管理"]


def load_case_library():
    """加载后台全部历史评估案例"""
    if os.path.exists(CASE_FILE):
        try:
            with open(CASE_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except (json.JSONDecodeError, IOError):
            return []
    return []


def save_case_library(case):
    """评估完成后自动存入后台案例库，实现越用越准"""
    lib = load_case_library()
    lib.append(case)
    with open(CASE_FILE, "w", encoding="utf-8") as f:
        json.dump(lib, f, ensure_ascii=False, indent=2)


# ====================== 雷达图配置（后台生成，前端渲染，配置一并存档到后台） ======================
def build_radar_option(exp_data, pred_data):
    """生成雷达图配置：红色方块=实验值，蓝色圆点虚线=预测值"""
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
    """在页面渲染雷达图"""
    option = build_radar_option(exp_data, pred_data)
    st_echarts(options=option, height="600px")


# ====================== 大模型评估接口 ======================
def ark_evaluate(dim_data):
    prompt = f"""
你是锂电研发人才离职风险专家，对下面6个维度打分（取值范围 -1.5 ~ 1，分数越高代表离职风险越高）。
维度：【薪酬与激励、考核与压力、工作负荷、成长发展、团队氛围、领导管理】
输入信息：{dim_data}

严格按以下 JSON 格式返回，不要输出任何多余文字：
{{
  "exp": [薪酬分, 考核分, 工作负荷分, 成长分, 团队氛围分, 领导管理分],
  "pred": [薪酬分, 考核分, 工作负荷分, 成长分, 团队氛围分, 领导管理分],
  "risk_summary": "风险结论与干预建议"
}}
"""
    headers = {
        "Authorization": f"Bearer {ARK_API_KEY}",
        "Content-Type": "application/json"
    }
    payload = {
        "model": MODEL_ID,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.3
    }
    resp = requests.post(API_URL, headers=headers, json=payload, timeout=60)
    resp.raise_for_status()
    res_json = resp.json()
    content = res_json["choices"][0]["message"]["content"]
    # 兼容模型返回里包裹 ```json ``` 的情况
    content = content.strip().strip("`")
    if content.startswith("json"):
        content = content[4:].strip()
    return json.loads(content)


# ====================== 页面输入区 ======================
col1, col2 = st.columns([1, 1.2])

with col1:
    st.subheader("📝 人员信息与维度录入")
    emp_name = st.text_input("员工姓名")
    emp_dept = st.text_input("研发部门")
    st.markdown("---")
    st.write("6维度基础信息（供模型评估）")
    salary_info = st.text_area("薪酬与激励情况")
    kpi_info = st.text_area("考核与压力情况")
    workload_info = st.text_area("工作负荷情况")
    growth_info = st.text_area("成长发展通道")
    team_info = st.text_area("团队氛围")
    leader_info = st.text_area("领导管理情况")

    run_btn = st.button("🚀 启动离职风险评估", type="primary")

# ====================== 评估主逻辑 ======================
if run_btn:
    if not ARK_API_KEY:
        st.error("⚠️ 尚未配置 ARK_API_KEY，请在 Streamlit 后台 Advanced settings -> Secrets 中填写后再评估。")
    else:
        input_package = {
            "薪酬与激励": salary_info,
            "考核与压力": kpi_info,
            "工作负荷": workload_info,
            "成长发展": growth_info,
            "团队氛围": team_info,
            "领导管理": leader_info
        }

        with st.spinner("AI正在评估风险，生成雷达对比图..."):
            try:
                result = ark_evaluate(input_package)
                exp = result["exp"]
                pred = result["pred"]
                summary = result["risk_summary"]

                # 雷达图配置在后台生成，连同分数一起存入案例库
                radar_option = build_radar_option(exp, pred)

                case_record = {
                    "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    "name": emp_name,
                    "dept": emp_dept,
                    "input": input_package,
                    "exp": exp,
                    "pred": pred,
                    "radar_option": radar_option,
                    "summary": summary
                }
                save_case_library(case_record)

                with col2:
                    st.subheader("📊 6维离职风险雷达对比图")
                    render_radar(exp, pred)
                    st.info("✅ 红色方块=实验评估值｜蓝色虚线圆点=模型预测值")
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
        # 后台列表：时间 / 姓名 / 部门 / 风险结论
        table_rows = []
        for idx, case in enumerate(all_case):
            table_rows.append({
                "序号": idx + 1,
                "评估时间": case.get("time", ""),
                "姓名": case.get("name", ""),
                "部门": case.get("dept", ""),
                "风险结论": case.get("summary", "")
            })
        st.dataframe(table_rows, use_container_width=True)

        st.markdown("---")
        st.write("🔍 选择一条历史案例，在后台还原当时的雷达对比图：")
        options = [f"#{r['序号']} {r['评估时间']} {r['姓名']}（{r['部门']}）" for r in table_rows]
        selected = st.selectbox("选择历史案例", options)
        selected_idx = options.index(selected)
        case = all_case[selected_idx]

        # 优先用后台存档的图表配置还原；若旧记录没有配置，则用存档分数重新生成
        if "radar_option" in case:
            st_echarts(options=case["radar_option"], height="500px")
        else:
            render_radar(case["exp"], case["pred"])

        st.markdown("### 📋 当时的风险诊断与干预建议")
        st.write(case.get("summary", ""))

        with st.expander("查看该案例的后台存档明细"):
            st.json(case)
