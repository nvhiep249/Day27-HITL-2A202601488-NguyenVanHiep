import json
import os
import streamlit as st
import pandas as pd
from datetime import datetime

from graph import create_hitl_graph, GraphState
from models import load_audit_logs, AUDIT_LOG_FILE


# ==============================================================================
# Page Configuration & Styling
# ==============================================================================
st.set_page_config(
    page_title="AI Agent HITL - Churn Risk Retention",
    page_icon="🛡️",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Custom Styling for polished dashboard aesthetic
st.markdown("""
<style>
    .main-header {
        font-size: 2.2rem;
        font-weight: 700;
        color: #1E3A8A;
        margin-bottom: 0.2rem;
    }
    .sub-header {
        font-size: 1.05rem;
        color: #4B5563;
        margin-bottom: 1.5rem;
    }
    .card-box {
        background-color: #F8FAFC;
        border-radius: 10px;
        padding: 1.25rem;
        border: 1px solid #E2E8F0;
        margin-bottom: 1rem;
    }
    .high-risk-badge {
        background-color: #FEE2E2;
        color: #991B1B;
        padding: 4px 10px;
        border-radius: 6px;
        font-weight: 600;
        font-size: 0.85rem;
        display: inline-block;
    }
    .low-risk-badge {
        background-color: #DCFCE7;
        color: #166534;
        padding: 4px 10px;
        border-radius: 6px;
        font-weight: 600;
        font-size: 0.85rem;
        display: inline-block;
    }
    .stat-metric {
        font-size: 1.8rem;
        font-weight: 700;
        color: #1E3A8A;
    }
</style>
""", unsafe_allow_html=True)


# ==============================================================================
# Initialize Session State
# ==============================================================================
if "graph" not in st.session_state or "memory" not in st.session_state:
    graph, memory = create_hitl_graph()
    st.session_state.graph = graph
    st.session_state.memory = memory

if "current_thread_id" not in st.session_state:
    st.session_state.current_thread_id = None


# ==============================================================================
# Sidebar Controls & Customer Presets
# ==============================================================================
with st.sidebar:
    st.image("https://img.icons8.com/color/96/artificial-intelligence.png", width=64)
    st.markdown("### ⚙️ Operator Console")
    reviewer_id = st.selectbox(
        "👤 Reviewer ID",
        ["operator_01", "operator_02", "manager_carol", "compliance_officer_01"],
        index=0
    )

    st.markdown("---")
    st.markdown("### 🎯 Kịch bản Khách hàng mẫu")
    scenario_choice = st.radio(
        "Chọn hồ sơ khách hàng mẫu:",
        [
            "1. CUST-VIP-01 (High Churn - Tăng hạn mức 50M -> Hard Rule)",
            "2. CUST-RET-02 (Low Churn - Gửi email tri ân -> Auto-Execute)",
            "3. CUST-UNC-03 (Medium Churn - Email giảm giá -> Low Confidence Review)"
        ]
    )

    if st.button("🗑️ Xóa toàn bộ Audit Log", use_container_width=True):
        if os.path.exists(AUDIT_LOG_FILE):
            os.remove(AUDIT_LOG_FILE)
            st.success("Đã làm mới Audit Trail!")
            st.rerun()

    st.markdown("---")
    st.markdown("""
    **💡 Quy tắc Routing:**
    - **Rule 1 (Policy Override):** `increase_credit_limit` luôn dừng để người duyệt (kể cả confidence = 0.99).
    - **Rule 2 (Auto-Execute):** `send_email` có confidence >= 0.85 tự động thực thi.
    - **Rule 3 (Escalate):** Action có confidence < 0.85 dừng để người duyệt.
    """)


# ==============================================================================
# Main App Header
# ==============================================================================
st.markdown('<div class="main-header">🛡️ Hệ Thống Agent Human-in-the-Loop (HITL)</div>', unsafe_allow_html=True)
st.markdown('<div class="sub-header">Đánh giá nguy cơ khách hàng rời bỏ (Churn Risk), định tuyến chính sách và phê duyệt quyết định an toàn.</div>', unsafe_allow_html=True)

# Tabs
tab_eval, tab_audit, tab_arch = st.tabs(["🚀 Đánh giá & Phê duyệt", "📜 Nhật ký Kiểm toán (Audit Trail)", "🏗️ Sơ đồ Kiến trúc HITL"])


# ==============================================================================
# TAB 1: Evaluation & Human Approval Interface
# ==============================================================================
with tab_eval:
    # Setup default values based on sidebar scenario
    if "CUST-VIP-01" in scenario_choice:
        def_cust_id = "CUST-VIP-01"
        def_churn = 0.85
        def_toi = 180000000
        def_scenario = "high_risk_high_conf"
    elif "CUST-RET-02" in scenario_choice:
        def_cust_id = "CUST-RET-02"
        def_churn = 0.20
        def_toi = 35000000
        def_scenario = "low_risk_high_conf"
    else:
        def_cust_id = "CUST-UNC-03"
        def_churn = 0.55
        def_toi = 60000000
        def_scenario = "low_risk_low_conf"

    # Input Form
    with st.expander("📋 Thông tin Khách hàng Đầu vào", expanded=True):
        col_c1, col_c2, col_c3 = st.columns(3)
        with col_c1:
            customer_id = st.text_input("Mã Khách hàng (Customer ID)", value=def_cust_id)
        with col_c2:
            churn_prob = st.slider("Xác suất rời bỏ (Churn Probability)", 0.0, 1.0, float(def_churn), 0.05)
        with col_c3:
            toi = st.number_input("Tổng thu nhập hoạt động TOI (VND)", value=int(def_toi), step=10000000)

        run_eval_btn = st.button("⚡ Chạy Agent Đánh giá (Evaluate Customer)", type="primary", use_container_width=True)

    thread_id = f"thread_{customer_id.strip()}"
    config = {"configurable": {"thread_id": thread_id}}

    if run_eval_btn:
        st.session_state.current_thread_id = thread_id
        # Initialize and invoke graph
        initial_state = {
            "customer_id": customer_id,
            "customer_data": {
                "scenario": def_scenario if customer_id == def_cust_id else "custom",
                "churn_probability": churn_prob,
                "toi": toi
            }
        }
        with st.spinner("AI Agent đang phân tích dữ liệu khách hàng và áp dụng chính sách..."):
            st.session_state.graph.invoke(initial_state, config)

    # Check Current State of the Workflow
    active_thread = st.session_state.current_thread_id
    if active_thread:
        thread_cfg = {"configurable": {"thread_id": active_thread}}
        state_snapshot = st.session_state.graph.get_state(thread_cfg)
        state_values = state_snapshot.values
        next_nodes = state_snapshot.next

        # Case 1: Workflow is INTERRUPTED (Waiting for Human Approval)
        if "execute_high_risk_action" in next_nodes:
            st.warning("⚠️ **Workflow đang TẠM DỪNG tại điểm can thiệp (LangGraph Interrupt)**: Cần Human Operator xem xét và ra quyết định trước khi thực hiện!")

            st.markdown("### 📝 Thẻ Phê Duyệt Quyết Định (Action Review Card)")
            with st.container():
                col_info1, col_info2 = st.columns([2, 1])

                with col_info1:
                    st.markdown(f"**Mã Khách hàng:** `{state_values.get('customer_id')}`")
                    action_name = state_values.get("proposed_action", "")
                    if action_name == "increase_credit_limit":
                        st.markdown(f'**Hành động đề xuất:** <span class="high-risk-badge">🚨 {action_name} (High-Risk Financial Action)</span>', unsafe_allow_html=True)
                    else:
                        st.markdown(f'**Hành động đề xuất:** <span class="high-risk-badge">⚠️ {action_name} (Low Confidence Escalation)</span>', unsafe_allow_html=True)

                    st.markdown(f"**Chi tiết đề xuất:** {state_values.get('action_details', 'N/A')}")
                    st.markdown(f"**Lý do từ Agent (Reasoning):**\n> *\"{state_values.get('reasoning', '')}\"*")

                with col_info2:
                    conf = state_values.get("confidence_score", 0.0)
                    st.metric("Điểm tự tin của Agent (Confidence)", f"{conf:.2f}")
                    st.progress(conf)
                    if conf >= 0.85 and action_name == "increase_credit_limit":
                        st.caption("🔒 **Lý do dừng:** Hard Policy Rule cưỡng chế dừng hành động tài chính rủi ro cao.")
                    else:
                        st.caption("🔍 **Lý do dừng:** Điểm tin cậy < 0.85, yêu cầu nhân sự kiểm tra.")

            # Decision Action Buttons
            st.markdown("#### 🎯 Lựa chọn của bạn (Human Operator Decision):")
            col_btn1, col_btn2, col_btn3 = st.columns(3)

            # Option 1: APPROVE
            with col_btn1:
                if st.button("✅ Phê duyệt (Approve)", type="primary", use_container_width=True):
                    st.session_state.graph.update_state(
                        thread_cfg,
                        {
                            "human_decision": "approve",
                            "reviewer_id": reviewer_id
                        }
                    )
                    st.session_state.graph.invoke(None, thread_cfg)
                    st.success("🎉 Đã PHÊ DUYỆT hành động! Graph đã hoàn tất và ghi vào Audit Trail.")
                    st.rerun()

            # Option 2: REJECT
            with col_btn2:
                if st.button("❌ Từ chối (Reject)", use_container_width=True):
                    st.session_state.graph.update_state(
                        thread_cfg,
                        {
                            "human_decision": "reject",
                            "reviewer_id": reviewer_id
                        }
                    )
                    st.session_state.graph.invoke(None, thread_cfg)
                    st.info("🚫 Đã TỪ CHỐI hành động! Đã hủy thực thi và ghi vào Audit Trail.")
                    st.rerun()

            # Option 3: EDIT
            with col_btn3:
                show_edit = st.checkbox("✏️ Chỉnh sửa (Edit)", key="edit_toggle")

            if show_edit:
                st.markdown("##### ✍️ Điều chỉnh thông tin hành động trước khi gửi:")
                current_details = state_values.get("action_details", "")
                edited_details = st.text_input("Nội dung/Hạn mức điều chỉnh:", value=current_details)
                if st.button("🚀 Xác nhận & Thực thi hành động đã sửa (Confirm Edit)", type="primary"):
                    st.session_state.graph.update_state(
                        thread_cfg,
                        {
                            "human_decision": "edit",
                            "action_details": edited_details,
                            "reviewer_id": reviewer_id
                        }
                    )
                    st.session_state.graph.invoke(None, thread_cfg)
                    st.success("✏️ Đã CẬP NHẬT và THỰC THI hành động theo chỉnh sửa của bạn!")
                    st.rerun()

        # Case 2: Workflow COMPLETED
        elif len(next_nodes) == 0 and state_values:
            status = state_values.get("execution_status", "completed")
            decision = state_values.get("human_decision", "N/A")

            if status == "auto_executed":
                st.success(f"⚡ **TỰ ĐỘNG THỰC THI (Auto-Executed)**: Hành động `{state_values.get('proposed_action')}` là an toàn (low-risk) và độ tin cậy đạt chuẩn ({state_values.get('confidence_score'):.2f} >= 0.85). Đã lưu vào Audit Trail.")
            elif decision == "approve":
                st.success(f"✅ **ĐÃ PHÊ DUYỆT & HOÀN TẤT**: Hành động `{state_values.get('proposed_action')}` đã được nhân sự `{state_values.get('reviewer_id', reviewer_id)}` chấp thuận.")
            elif decision == "edit":
                st.success(f"✏️ **ĐÃ CHỈNH SỬA & HOÀN TẤT**: Hành động đã được điều chỉnh thành: *\"{state_values.get('action_details')}\"*")
            elif decision == "reject":
                st.error(f"🚫 **ĐÃ HỦY THỰC THI (Rejected)**: Đề xuất đã bị từ chối bởi `{state_values.get('reviewer_id', reviewer_id)}`.")

            with st.expander("🔍 Xem chi tiết State cuối cùng của Graph", expanded=False):
                st.json(state_values)


# ==============================================================================
# TAB 2: Audit Trail Viewer
# ==============================================================================
with tab_audit:
    st.markdown("### 📜 Nhật ký Kiểm toán Bất biến (Audit Log Trail)")
    logs = load_audit_logs()

    if logs:
        # Metrics summary
        total_logs = len(logs)
        auto_count = sum(1 for l in logs if l.get("decision") == "auto_executed")
        approve_count = sum(1 for l in logs if l.get("decision") == "approve")
        reject_count = sum(1 for l in logs if l.get("decision") == "reject")
        edit_count = sum(1 for l in logs if l.get("decision") == "edit")

        m1, m2, m3, m4, m5 = st.columns(5)
        m1.metric("Tổng số bản ghi", total_logs)
        m2.metric("Tự động (Auto)", auto_count)
        m3.metric("Phê duyệt (Approved)", approve_count)
        m4.metric("Từ chối (Rejected)", reject_count)
        m5.metric("Đã sửa (Edited)", edit_count)

        st.markdown("---")
        df_logs = pd.DataFrame(logs)
        st.dataframe(
            df_logs,
            column_config={
                "timestamp": "Thời gian",
                "agent_id": "Mã Agent",
                "action": "Hành động / Đối tượng",
                "confidence": st.column_config.NumberColumn("Confidence", format="%.2f"),
                "reviewer_id": "Người duyệt / Hệ thống",
                "decision": "Quyết định"
            },
            use_container_width=True
        )

        with st.expander("📄 Dữ liệu JSON gốc (audit_log.json)"):
            st.json(logs)
    else:
        st.info("Chưa có bản ghi nào trong Audit Trail. Hãy thực hiện đánh giá khách hàng ở Tab 1!")


# ==============================================================================
# TAB 3: Architecture & Routing Explanation
# ==============================================================================
with tab_arch:
    st.markdown("### 🏗️ Sơ đồ Luồng Hoạt động Human-in-the-Loop")
    st.markdown("""
    ```mermaid
    graph TD
        A[Customer Data] --> B[evaluate_customer Node]
        B -->|proposed_action + confidence_score| C{route_action Conditional Edge}
        
        C -->|Rule 1: increase_credit_limit Hard Rule| E[execute_high_risk_action]
        C -->|Rule 2: send_email AND confidence >= 0.85| D[execute_low_risk_action]
        C -->|Rule 3: Any action AND confidence < 0.85| E
        
        D -->|Auto Execute & Audit| G[(Audit Log Trail)]
        
        subgraph HITL_PAUSE[LangGraph interrupt_before]
            E -.->|Pause Graph Execution| F[Streamlit Human Reviewer UI]
            F -->|Approve| E
            F -->|Reject| E
            F -->|Edit Details| E
        end
        
        E -->|Resume & Execute Decision| G
    ```
    """)
