"""Tests for business constraints implementation."""
import pytest
from constraints.data_security import DataSecurityManager


class TestDataSecurity:
    def test_mask_sensitive_id_card(self):
        """Should mask ID card numbers."""
        mgr = DataSecurityManager()
        data = {"name": "张三", "id_card": "110101199001011234"}
        masked = mgr.mask_sensitive_fields(data)
        assert masked["name"] == "张三"  # Names are public
        assert masked["id_card"] != "110101199001011234"  # Should be masked
        assert "***" in masked["id_card"]

    def test_mask_preserves_structure(self):
        """Masking should return same number of fields."""
        mgr = DataSecurityManager()
        data = {"company": "平安银行", "amount": "50000000.00"}
        masked = mgr.mask_sensitive_fields(data)
        assert set(masked.keys()) == set(data.keys())

    def test_check_egress_blocks_raw_text(self):
        """Long raw text should trigger egress violation."""
        mgr = DataSecurityManager()
        context = {
            "api_endpoint": "/v1/chat/completions",
            "original_text": "A" * 5000 + " 这是公告全文，包含大量原始文本数据",
        }
        violations = mgr.check_data_egress(context)
        assert len(violations) > 0, "Should flag raw text in API call"

    def test_check_egress_allows_structured(self):
        """Structured summary should pass egress check."""
        mgr = DataSecurityManager()
        context = {
            "api_endpoint": "/v1/chat/completions",
            "entity": "平安银行",
            "event_type": "违规",
            "summary": "因信息披露违规被处罚（摘要）",
        }
        violations = mgr.check_data_egress(context)
        assert len(violations) == 0, f"Expected no violations, got: {violations}"


class TestLocalExtraction:
    def test_returns_structured_result(self):
        """Local extraction should return structured entity list."""
        from constraints.data_security import local_extraction_pipeline
        text = "平安银行于2023年因信息披露违规被证监会处罚50万元。"
        results = local_extraction_pipeline(text)
        assert isinstance(results, list)
        assert len(results) > 0
        # Should have event_type
        event = results[0]
        assert "event_type" in event
        assert "summary" in event


class TestSecurityReport:
    def test_generates_report(self):
        """Security report should be generated without errors."""
        from constraints.data_security import generate_security_report
        report = generate_security_report()
        assert isinstance(report, dict)
        assert "api_calls" in report