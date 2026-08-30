# Lab 27: Xây dựng Hệ thống AI Agent Human-in-the-Loop (HITL)

Dự án triển khai một quy trình **LangGraph Workflow** cho bài toán đánh giá nguy cơ rời bỏ của khách hàng (**Customer Churn Risk Retention**), tích hợp **Agent Reasoning**, **Confidence Routing**, **Hard Policy Rules**, giao diện phê duyệt của con người (**Streamlit Human Approval UI**) và nhật ký kiểm toán (**Audit Logging**).

---

## 📌 1. Cấu trúc Thư mục Dự án
Day27-HITL
```text
Day27-HITL/
├── app.py              # Giao diện Streamlit Human Approval Console & Audit Trail Viewer
├── graph.py            # Khởi tạo GraphState, các Node, Routing logic và LangGraph HITL
├── models.py           # Định nghĩa Pydantic AuditEntry và hàm tiện ích lưu Audit Trail
├── test_workflow.py    # Bộ kiểm thử tự động (Unit Test Suite) cho 4 kịch bản HITL
├── requirements.txt    # Danh sách các thư viện phụ thuộc
├── audit_log.json      # File lưu vết kiểm toán bất biến (Audit Trail)
├── .env.example        # Mẫu cấu hình biến môi trường (Optional / Production extension)
├── .gitignore          # Cấu hình bỏ qua các file tạm, cache và credentials
└── README.md           # Hướng dẫn chi tiết cài đặt và vận hành hệ thống
```

---

## ⚙️ 2. Hướng dẫn Cài đặt & Chuẩn bị Môi trường

Yêu cầu: **Python 3.10+** (Khuyến nghị Python 3.11/3.12).

Cài đặt các thư viện cần thiết:
```bash
pip install -r requirements.txt
```

Nội dung `requirements.txt` bao gồm:
* `langgraph>=0.2.0`
* `langchain-core>=0.3.0`
* `streamlit>=1.35.0`
* `pydantic>=2.0.0`
* `pandas`

---

## 🚀 3. Hướng dẫn Chạy Ứng dụng

### 3.1. Chạy Bộ Kiểm Thử Tự Động (Workflow Tests)
Chạy bộ test unit để kiểm tra 4 kịch bản (Policy Override, Auto-Execute, Escalation with Edit, High-Risk Reject):
```bash
python test_workflow.py
```

### 3.2. Khởi chạy Giao diện Phê duyệt Streamlit (HITL Approval UI)
```bash
streamlit run app.py
```
Sau khi chạy lệnh trên, truy cập đường dẫn local: `http://localhost:8501`.

---

## 🧠 4. Chi tiết Kiến trúc & Các Thành phần Kỹ thuật

```mermaid
graph TD
    A[Customer Data] --> B[evaluate_customer Node]
    B -->|proposed_action + confidence_score| C{route_action Conditional Edge}
    
    C -->|Rule 1: increase_credit_limit Hard Rule| E[execute_high_risk_action]
    C -->|Rule 2: send_email AND confidence >= 0.85| D[execute_low_risk_action]
    C -->|Rule 3: Any action AND confidence < 0.85| E
    
    D -->|Auto Execute & Log| G[(audit_log.json)]
    
    subgraph HITL_PAUSE[LangGraph interrupt_before]
        E -.->|Tạm dừng chờ người duyệt| F[Streamlit Human Reviewer UI]
        F -->|Approve| E
        F -->|Reject| E
        F -->|Edit Details| E
    end
    
    E -->|Resume & Execute Decision| G
```

### 4.1. `GraphState` (TypedDict)
Quản lý trạng thái chia sẻ qua các node:
* `customer_id`: Mã định danh khách hàng.
* `proposed_action`: Hành động do Agent đề xuất (`increase_credit_limit` hoặc `send_email`).
* `confidence_score`: Điểm tự tin của Agent (từ `0.0` đến `1.0`).
* `reasoning`: Lý do logic dẫn đến đề xuất của Agent.
* `human_decision`: Quyết định của nhân sự (`approve`, `reject`, `edit` hoặc `None`).
* `action_details`: Chi tiết hành động (hạn mức tiền hoặc mẫu email).
* `execution_status`: Trạng thái thực thi (`completed`, `aborted`, `auto_executed`).
* `reviewer_id`: ID của người thực hiện kiểm duyệt.

### 4.2. `AuditEntry` (Pydantic BaseModel)
Chuẩn hóa dữ liệu lưu vào file `audit_log.json`:
* `timestamp`: Thời gian xảy ra quyết định (ISO format).
* `agent_id`: Định danh Agent (`churn-risk-agent`).
* `action`: Hành động và đối tượng khách hàng được áp dụng.
* `confidence`: Điểm tự tin của Agent.
* `reviewer_id`: ID của nhân sự duyệt (hoặc `system_auto` nếu tự động).
* `decision`: Quyết định cuối cùng (`approve`, `reject`, `edit`, `auto_executed`).

### 4.3. Quy tắc Định tuyến (Routing Rules) & Ngưỡng Tự tin (Confidence Threshold)
* **Confidence Threshold:** Đặt ở mức **`0.85`**.
* **Rule 1 - Hard Policy Override (Cưỡng chế chính sách):** 
  * Bất kỳ hành động tài chính rủi ro cao nào (như `increase_credit_limit`) đều **bắt buộc chuyển sang Human Review** (kể cả khi `confidence_score = 0.99`). Tuyệt đối không auto-execute.
* **Rule 2 - Auto-Execute (Tự động thực thi):**
  * Hành động rủi ro thấp (`send_email`) với `confidence_score >= 0.85` sẽ tự động thực thi tại node `execute_low_risk_action` và ghi log kiểm toán tự động.
* **Rule 3 - Escalate / Suggest (Leo thang kiểm duyệt):**
  * Bất kỳ hành động nào có `confidence_score < 0.85` đều bị xem là chưa đủ độ an toàn và tự động chuyển hướng sang `execute_high_risk_action` để người kiểm tra.

### 4.4. Cơ chế Interrupt & Memory Checkpointing
Workflow được compile với:
```python
memory = MemorySaver()
graph = builder.compile(
    checkpointer=memory,
    interrupt_before=["execute_high_risk_action"]
)
```
Nhờ `MemorySaver` kết hợp cùng `interrupt_before=["execute_high_risk_action"]`, luồng xử lý sẽ **tạm dừng ngay trước khi node hành động nhạy cảm được chạy**, giữ nguyên toàn bộ state của khách hàng trong khi chờ con người tương tác.

---

## 🎯 5. Hướng dẫn Thao tác trên Streamlit UI

1. **Xem xét thông tin (Action Review Card):**
   Khi workflow bị ngắt, giao diện hiển thị: Mã khách hàng, Loại hành động, Điểm tự tin, Chi tiết đề xuất và Lý do của Agent.
2. **Phê duyệt (Approve):**
   * Bấm nút **"✅ Phê duyệt (Approve)"**.
   * Hệ thống cập nhật `human_decision="approve"` -> gọi `graph.invoke(None, config)` để resume graph -> thực thi hành động và lưu vào `audit_log.json`.
3. **Từ chối (Reject):**
   * Bấm nút **"❌ Từ chối (Reject)"**.
   * Hệ thống cập nhật `human_decision="reject"` -> resume graph -> hủy bỏ thực thi (`aborted`) và lưu lý do vào `audit_log.json`.
4. **Chỉnh sửa (Edit):**
   * Tích chọn **"✏️ Chỉnh sửa (Edit)"**.
   * Điều chỉnh lại hạn mức hoặc nội dung hành động trong ô nhập liệu.
   * Bấm **"🚀 Xác nhận & Thực thi hành động đã sửa"** -> resume graph với dữ liệu đã được con người điều chỉnh và ghi vết kiểm toán.

---

## 📜 6. Vị trí & Định dạng Lưu trữ Audit Log

Nhật ký kiểm toán được lưu tại file cục bộ:
📂 **`audit_log.json`**

Ví dụ một bản ghi:
```json
[
  {
    "timestamp": "2026-08-30T08:44:12.123456",
    "agent_id": "churn-risk-agent",
    "action": "increase_credit_limit for CUST001: Increase credit limit by 50,000,000 VND",
    "confidence": 0.96,
    "reviewer_id": "operator_alice",
    "decision": "approve"
  },
  {
    "timestamp": "2026-08-30T08:44:12.145678",
    "agent_id": "churn-risk-agent",
    "action": "send_email for CUST002: Send personalized VIP loyalty perk email",
    "confidence": 0.92,
    "reviewer_id": "system_auto",
    "decision": "auto_executed"
  }
]
```

---

## 💡 7. Câu hỏi Suy ngẫm & Giải pháp (Reflection Questions)

### Câu 1: `interrupt_before` vs `interrupt_after`
* **Trả lời:** Dùng **`interrupt_after=["generate_email"]`**.
* **Giải thích:** Node `generate_email` cần chạy xong để tạo ra nội dung email lưu vào `GraphState`. Sau đó `interrupt_after` sẽ tạm dừng graph ngay lập tức để con người đọc bản nháp, viết lại (rewrite) và `update_state` trước khi graph chuyển tiếp sang bước định tuyến hoặc gửi email.

### Câu 2: Giải pháp chống Alert Fatigue (Hội chứng mệt mỏi vì cảnh báo)
1. **Phê duyệt hàng loạt (Batch / Bulk Approval):** Gom các email có cùng mức confidence cận biên (0.80 - 0.84) để nhân viên duyệt nhanh theo nhóm.
2. **Chuyển dịch sang Human-on-the-Loop (HOTL / Random Spot-check):** Cho phép hệ thống tự động gửi các email rủi ro thấp và chỉ lấy mẫu ngẫu nhiên 5% - 10% đưa vào hàng đợi hậu kiểm.
3. **UI Diff & Highlight:** Chỉ làm nổi bật các giá trị ưu đãi bất thường thay vì bắt đọc toàn bộ nội dung email từ đầu.

### Câu 3: Rủi ro khi phụ thuộc vào LLM Self-Confidence & Cách Hiệu chuẩn (Calibration)
1. **Rủi ro:** LLM có xu hướng tự tin thái quá (**overconfident**) và dễ gặp ảo giác (**hallucination**) khi tính toán các số liệu tài chính phức tạp, dẫn đến nguy cơ cấp tín dụng sai và gây thiệt hại lớn.
2. **Cách calibrate:**
   * **Deterministic Guardrails:** Dùng logic code Python và query trực tiếp số liệu từ Database/Core Banking thay vì để LLM tự suy diễn.
   * **Hiệu chuẩn Thống kê:** Áp dụng *Platt Scaling*, *Temperature Scaling* hoặc *Conformal Prediction* trên tập dữ liệu kiểm thử thực tế.
   * **Independent Verifier Node:** Thêm node thẩm định rủi ro độc lập bằng mô hình định lượng trước khi truyền vào hàm định tuyến `route_action`.
