"""Extract a verdict from the factory tool response."""

import json


def gate_record(value):
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            return None
    if isinstance(value, dict):
        if value.get('verdict') in ('ACCEPT', 'REJECT', 'NOT_READY'):
            return value
        for key in ('structuredContent', 'content', 'text', 'value'):
            result = gate_record(value.get(key))
            if result:
                return result
    if isinstance(value, list):
        for item in value:
            result = gate_record(item)
            if result:
                return result
    return None
