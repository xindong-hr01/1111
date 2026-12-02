import streamlit as st
from streamlit_echarts import st_echarts
import requests
import json
import pandas as pd
import os
from datetime import datetime

# ===================== 页面基础配置 =====================
st.set_page_config(page_title="锂电研发离职风险评估系统", layout="wide")
st.title("🔋 锂电研发人员离职风险智能评估系统 | 薪动联盟")

# ===================== API 配置（部署时在后台填，不要写死） =====================
ARK_API_KEY = st.secrets.get("ARK_API_KEY", "")
MODEL_ID = "doubao-pro"
API_URL = "https://ark.cn-beijing.volces.com/api/v3/chat/completions"

# ===================== 本地案例库（学习功能的核心，持久化存储） =====================
CASE_FILE = "case_library.json"

def load_case_library():
    """加载所有历史评估案例（系统的"学习素材"）"""
    if os.path.exists(CASE_FILE):
        with open(CASE_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return []

def save_to_case_library(emp_name, emp_desc, result):
    """评估完成后自动存入案例库，实现"越用越准""""
    cases = load_case_library()
    new_case = {
        "time": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "员工姓名": emp_name,
        "员工描述": emp_desc,
        "风险等级": result["risk_level"],
        "综合分数": result["total_score"],
        "六大维度": result["radar_dim"],
        "细分风险": result["sub_items"],
        "留人建议": result["retention_suggest"]
    }
    cases.append(new_case)
    with open(CASE_FILE, "w", encoding="utf-8") as f:
        json.dump(cases, f, ensure_ascii=False, indent=2)

# 初始化会话状态
if "current_result" not in st.session_state:
    st.session_state.current_result = None

# ===================== 大模型通用调用函数 =====================
def call_doubao(system_prompt, user_content):
    if not ARK_API_KEY:
        raise Exception("未配置ARK_API_KEY，请在部署后台的Secrets中添加")
    headers = {
        "Authorization": f"Bearer {ARK_API_KEY}",
        "Content-Type": "application/json"
    }
    payload = {
        "model": MODEL_ID,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_content}
        ],
        "temperature": 0.2
    }
    resp = requests.post(API_URL, headers=headers, json=payload, timeout=90)
    resp.raise_for_status()
    return resp.json()["choices"][0]["message"]["content"]

# ===================== 评估系统提示词（带历史案例参考，实现学习运用） =====================
EVAL_SYSTEM_PROMPT = """
你是锂电研发人才离职风险分析师，严格依据薪动联盟指标体系打分。
## 六大主维度（0-100分，分数越高离职风险越高）
1.薪酬与激励  2.考核与压力  3.工作强度与环境  4.职业发展  5.行业变革冲击  6.触发型离职诱因

## 全部子指标（横向条形图使用，0-100分）
【薪酬与激励】
1.薪酬倒挂内外薪资差距心理失衡
2.技术变现受阻研发奖金延迟奖励不对等
3.绩效兑现缩水，年终奖、限制性股票回购注销
4.长期激励覆盖率低行权苛刻画饼
5.外部高薪猎头挖猎薪资溢价诱惑

【考核与压力】
1.量产倒逼研发压缩测试验证周期
2.外行管理干预技术路线，研发背锅
3.跨部门扯皮甩锅内耗
4.考核违背研发规律，短期KPI捆绑，恶意低绩效规避N+1
5.安全事故追责惩罚严苛

【工作强度与环境】
1.超长工时加班常态化896
2.化学品NMP/DCM等有毒物质暴露风险
3.干房无尘车间作业带来身体损伤热应激
4.频繁偏远基地驻厂出差，家庭难以兼顾
5.职业病颈肩损伤、失眠脱发化学过敏高发

【职业发展】
1.负责技术路线被公司边缘化
2.岗位技能绑定产线，转型成本高存在能力天花板
3.晋升通道固化，管理专家岗名额不足晋升受阻
4.高学历从事低价值重复测试，自我价值受挫

【行业变革冲击】
1.固态钠电新技术迭代，原有技术贬值恐慌
2.行业降本，编制冻结合同工化，被优化风险
3.BMS软件定义+AI冲击原有技术栈脱节
4.数字化新国标带来工作责任、测试成本上升

【触发型离职诱因】
1.和领导爆发技术路线冲突、不合理强制调岗
2.专利署名被剥夺、年终奖取消、项目叫停等重大负面事件
3.收到外部优质offer，短期内要求入职
4.家庭矛盾爆发，体检身体亮红灯健康变故

## 输出要求
只返回纯JSON，禁止额外文字、markdown、注释。
JSON结构：
{
"risk_level":"高/中/低",
"total_score":0-100,
"radar_dim":[
{"name":"薪酬与激励","score":数字},
{"name":"考核与压力","score":数字},
{"name":"工作强度与环境","score":数字},
{"name":"职业发展","score":数字},
{"name":"行业变革冲击","score":数字},
{"name":"触发型离职诱因","score":数字}
],
"sub_items":[
{"name":"薪酬倒挂内外薪资差距心理失衡","score":数字},
{"name":"技术变现受阻研发奖金延迟奖励不对等","score":数字},
{"name":"绩效兑现缩水，年终奖、限制性股票回购注销","score":数字},
{"name":"长期激励覆盖率低行权苛刻画饼","score":数字},
{"name":"外部高薪猎头挖猎薪资溢价诱惑","score":数字},
{"name":"量产倒逼研发压缩测试验证周期","score":数字},
{"name":"外行管理干预技术路线，研发背锅","score":数字},
{"name":"跨部门扯皮甩锅内耗","score":数字},
{"name":"考核违背研发规律，短期KPI捆绑，恶意低绩效规避N+1","score":数字},
{"name":"安全事故追责惩罚严苛","score":数字},
{"name":"超长工时加班常态化896","score":数字},
{"name":"化学品NMP/DCM等有毒物质暴露风险","score":数字},
{"name":"干房无尘车间作业带来身体损伤热应激","score":数字},
{"name":"频繁偏远基地驻厂出差，家庭难以兼顾","score":数字},
{"name":"职业病颈肩损伤、失眠脱发化学过敏高发","score":数字},
{"name":"负责技术路线被公司边缘化","score":数字},
{"name":"岗位技能绑定产线，转型成本高存在能力天花板","score":数字},
{"name":"晋升通道固化，管理专家岗名额不足晋升受阻","score":数字},
{"name":"高学历从事低价值重复测试，自我价值受挫","score":数字},
{"name":"固态钠电新技术迭代，原有技术贬值恐慌","score":数字},
{"name":"行业降本，编制冻结合同工化，被优化风险","score":数字},
{"name":"BMS软件定义+AI冲击原有技术栈脱节","score":数字},
{"name":"数字化新国标带来工作责任、测试成本上升","score":数字},
{"name":"和领导爆发技术路线冲突、不合理强制调岗","score":数字},
{"name":"专利署名被剥夺、年终奖取消、项目叫停等重大负面事件","score":数字},
{"name":"收到外部优质offer，短期内要求入职","score":数字},
{"name":"家庭矛盾爆发，体检身体亮红灯健康变故","score":数字}
],
"retention_suggest":"留人对策，结合高分风险点分多条给出锂电研发针对性落地建议"
}
规则：触发型维度一旦有现实事件，整体风险上调一级。
参考下方历史案例，保持打分标准一致，不要出现同类情况打分偏差过大。
"""

# ===================== 四个 Tab 页面 =====================
tab1, tab2, tab3, tab4 = st.tabs([
    "📝 风险初判录入", 
    "📊 深度离职原因分析", 
    "🗂 评估台账后台", 
    "🧠 智能学习中心"
])

# ---------- Tab1：录入 + 评估 ----------
with tab1:
    st.subheader("输入锂电研发人员实际情况描述")
    emp_name = st.text_input("员工姓名（仅台账记录）")
    emp_desc = st.text_area(
        "员工现状描述（岗位、司龄、薪资、加班、矛盾、健康、外部机会等）",
        height=200,
        placeholder="示例：研发工程师，司龄3年，经常加班到10点，奖金延迟发放，最近猎头
