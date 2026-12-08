"""Write a shareable pytest JUnit report using only test identifiers and numeric evidence."""

from collections import Counter
import re
import sys
import xml.etree.ElementTree as ET


def public_report(source, target):
    raw = ET.parse(source)
    report = ET.Element('testsuites')
    for original in raw.iter('testsuite'):
        attributes = {'name': 'r1-identity'}
        for key in ('tests', 'failures', 'errors', 'skipped', 'time'):
            value = original.get(key, '')
            if re.fullmatch(r'[0-9]+(?:\.[0-9]+)?', value):
                attributes[key] = value
        suite = ET.SubElement(report, 'testsuite', attributes)
        variants = Counter()
        for index, case in enumerate(original.findall('testcase'), 1):
            name, parameter, _ = case.get('name', '').partition('[')
            if not re.fullmatch(r'test_\w+', name, re.ASCII):
                name = f'case-{index}'
            module = case.get('classname', '').split('.')[-1]
            if not re.fullmatch(r'test_\w+', module, re.ASCII):
                module = 'identity'
            if parameter:
                variants[module, name] += 1
                name = f'{name}[{variants[module, name]}]'
            clean = ET.SubElement(suite, 'testcase', name=name, classname=module)
            if re.fullmatch(r'[0-9]+(?:\.[0-9]+)?', case.get('time', '')):
                clean.set('time', case.get('time'))
            properties = ET.Element('properties')
            numeric_evidence = {
                'postgres_backend_pids': r'[0-9]+(?:,[0-9]+)*',
                'known_elapsed_ms': r'[0-9]+',
                'unknown_elapsed_ms': r'[0-9]+',
            }
            for prop in case.findall('properties/property'):
                key, value = prop.get('name'), prop.get('value', '')
                if key in numeric_evidence and re.fullmatch(numeric_evidence[key], value):
                    ET.SubElement(properties, 'property', name=key, value=value)
            if len(properties):
                clean.append(properties)
            for outcome in ('failure', 'error', 'skipped'):
                if case.find(outcome) is not None:
                    ET.SubElement(clean, outcome)
    if not report.findall('testsuite'):
        raise ValueError('pytest report contains no testsuite')
    ET.ElementTree(report).write(target, encoding='utf-8', xml_declaration=True)


if __name__ == '__main__':
    public_report(sys.argv[1], sys.argv[2])
