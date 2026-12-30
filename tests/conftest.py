import pytest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).parent.parent))


@pytest.fixture
def sample_company_data():
    return {
        "ts_code": "000001.SZ",
        "name": "平安银行",
        "industry": "货币金融服务",
        "chairman": "谢永林",
        "province": "广东",
    }