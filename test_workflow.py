import json
import os
import unittest
from graph import create_hitl_graph
from models import load_audit_logs, AUDIT_LOG_FILE


class TestHITLWorkflow(unittest.TestCase):

    def setUp(self):
        # Reset audit log file before each test
        if os.path.exists(AUDIT_LOG_FILE):
            os.remove(AUDIT_LOG_FILE)

    def test_scenario_1_policy_override_approve(self):
        """
        Rule 1 (Policy Override):
        increase_credit_limit with 0.96 confidence must be interrupted for Human Review.
        Human approves -> resumes and executes successfully.
        """
        graph, memory = create_hitl_graph()
        thread_id = "test_cust_001"
        config = {"configurable": {"thread_id": thread_id}}

        initial_state = {
            "customer_id": "CUST001",
            "customer_data": {
                "scenario": "high_risk_high_conf",
                "churn_probability": 0.85,
                "toi": 150000000
            }
        }

        # Step 1: Initial invocation - graph should pause at execute_high_risk_action
        result = graph.invoke(initial_state, config)
        current_state = graph.get_state(config)

        # Assert graph is paused (next node is execute_high_risk_action)
        self.assertIn("execute_high_risk_action", current_state.next)
        self.assertEqual(current_state.values.get("proposed_action"), "increase_credit_limit")
        self.assertGreaterEqual(current_state.values.get("confidence_score"), 0.85)

        # Step 2: Human Operator approves
        graph.update_state(
            config,
            {"human_decision": "approve", "reviewer_id": "operator_alice"}
        )

        # Step 3: Resume graph
        resume_result = graph.invoke(None, config)
        final_state = graph.get_state(config)

        self.assertEqual(len(final_state.next), 0)  # Graph has finished
        self.assertEqual(final_state.values.get("execution_status"), "completed")

        # Verify audit log
        logs = load_audit_logs()
        self.assertEqual(len(logs), 1)
        self.assertEqual(logs[0]["decision"], "approve")
        self.assertEqual(logs[0]["reviewer_id"], "operator_alice")
        print("[PASSED] Scenario 1: Policy Override + Human Approval verified.")

    def test_scenario_2_auto_execute(self):
        """
        Rule 2 (Auto-Execute):
        send_email with confidence >= 0.85 should auto-execute without interruption.
        """
        graph, memory = create_hitl_graph()
        thread_id = "test_cust_002"
        config = {"configurable": {"thread_id": thread_id}}

        initial_state = {
            "customer_id": "CUST002",
            "customer_data": {
                "scenario": "low_risk_high_conf",
                "churn_probability": 0.25,
                "toi": 30000000
            }
        }

        result = graph.invoke(initial_state, config)
        current_state = graph.get_state(config)

        # Assert graph completed immediately without human interrupt
        self.assertEqual(len(current_state.next), 0)
        self.assertEqual(current_state.values.get("execution_status"), "auto_executed")

        # Verify audit log
        logs = load_audit_logs()
        self.assertEqual(len(logs), 1)
        self.assertEqual(logs[0]["decision"], "auto_executed")
        self.assertEqual(logs[0]["reviewer_id"], "system_auto")
        print("[PASSED] Scenario 2: Low-Risk Auto-Execute verified.")

    def test_scenario_3_low_confidence_escalation_edit(self):
        """
        Rule 3 (Escalate/Suggest):
        send_email with confidence < 0.85 must be interrupted for Human Review.
        Human edits the action details -> resumes and executes with edit.
        """
        graph, memory = create_hitl_graph()
        thread_id = "test_cust_003"
        config = {"configurable": {"thread_id": thread_id}}

        initial_state = {
            "customer_id": "CUST003",
            "customer_data": {
                "scenario": "low_risk_low_conf",
                "churn_probability": 0.55,
                "toi": 45000000
            }
        }

        result = graph.invoke(initial_state, config)
        current_state = graph.get_state(config)

        # Assert graph is paused due to low confidence
        self.assertIn("execute_high_risk_action", current_state.next)
        self.assertLess(current_state.values.get("confidence_score"), 0.85)

        # Step 2: Human edits the action
        edited_details = "Send customized VIP call invitation + 25% voucher"
        graph.update_state(
            config,
            {
                "human_decision": "edit",
                "action_details": edited_details,
                "reviewer_id": "operator_bob"
            }
        )

        # Step 3: Resume graph
        graph.invoke(None, config)
        final_state = graph.get_state(config)

        self.assertEqual(len(final_state.next), 0)
        self.assertEqual(final_state.values.get("execution_status"), "completed_with_edit")

        # Verify audit log
        logs = load_audit_logs()
        self.assertEqual(len(logs), 1)
        self.assertEqual(logs[0]["decision"], "edit")
        self.assertEqual(logs[0]["reviewer_id"], "operator_bob")
        print("[PASSED] Scenario 3: Low-Confidence Escalation + Edit verified.")

    def test_scenario_4_high_risk_reject(self):
        """
        Human rejects the high-risk action -> action is aborted and logged.
        """
        graph, memory = create_hitl_graph()
        thread_id = "test_cust_004"
        config = {"configurable": {"thread_id": thread_id}}

        initial_state = {
            "customer_id": "CUST004",
            "customer_data": {
                "scenario": "high_risk_high_conf",
                "churn_probability": 0.90,
                "toi": 200000000
            }
        }

        graph.invoke(initial_state, config)
        current_state = graph.get_state(config)
        self.assertIn("execute_high_risk_action", current_state.next)

        # Human operator rejects
        graph.update_state(
            config,
            {"human_decision": "reject", "reviewer_id": "manager_carol"}
        )

        graph.invoke(None, config)
        final_state = graph.get_state(config)

        self.assertEqual(final_state.values.get("execution_status"), "aborted")
        logs = load_audit_logs()
        self.assertEqual(logs[0]["decision"], "reject")
        print("[PASSED] Scenario 4: High-Risk Action Rejection verified.")


if __name__ == "__main__":
    unittest.main()
