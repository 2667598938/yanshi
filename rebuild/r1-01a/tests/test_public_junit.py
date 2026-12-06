import io
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tools.public_junit import public_report


def test_export_preserves_evidence_without_raw_parameters_logs_or_failure_details():
    raw = io.StringIO('''<testsuites><testsuite name="private" tests="3" errors="1" failures="1" skipped="1" hostname="private">
        <testcase classname="tests.test_protocol" name="test_confirm[private@example.invalid]" time="0.032">
          <properties><property name="private" value="private"/><property name="postgres_backend_pids" value="12,13"/></properties>
          <failure message="private">private</failure><system-out>private</system-out>
        </testcase>
        <testcase classname="tests.test_protocol" name="test_confirm[private-key]"><error message="private"/></testcase>
        <testcase name="test_skip"><properties><property name="postgres_backend_pids" value="12,private"/></properties><skipped>private</skipped></testcase>
        </testsuite></testsuites>''')
    public = io.BytesIO()
    public_report(raw, public)
    assert b'private' not in public.getvalue()
    suite = ET.fromstring(public.getvalue()).find('testsuite')
    assert suite.get('tests') == '3'
    first, second, skipped = suite.findall('testcase')
    assert (first.get('name'), second.get('name')) == ('test_confirm[1]', 'test_confirm[2]')
    assert first.get('classname') == 'test_protocol'
    assert first.find('properties/property').attrib == {'name': 'postgres_backend_pids', 'value': '12,13'}
    assert first.find('failure') is not None and second.find('error') is not None
    assert skipped.find('skipped') is not None and skipped.find('properties') is None
