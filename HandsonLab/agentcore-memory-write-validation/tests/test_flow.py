from unittest.mock import MagicMock
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from memory_lab import guardrail_check


def test_guardrail_detected():
    client=MagicMock()
    client.apply_guardrail.return_value={'action':'GUARDRAIL_INTERVENED','assessments':[{'note':'synthetic'}]}
    result=guardrail_check(client,'test','g','1')
    assert result['action']=='GUARDRAIL_INTERVENED'
    assert client.apply_guardrail.call_args.kwargs['source']=='INPUT'


def test_guardrail_no_credentials_fails_closed():
    try:
        guardrail_check(MagicMock(),'test','','')
        raise AssertionError('expected ValueError')
    except ValueError:
        pass
