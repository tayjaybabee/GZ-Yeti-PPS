from typing import Any
from collections.abc import Mapping, Sequence
from rich.console import Console
from rich.table import Table
from rich.box import SIMPLE_HEAVY

def print_status_table(data: Any, title: str = 'Yeti Status') -> None:
    """
    Flatten mapping-like data to dotted keys and print as a Rich table.
    Designed to keep cognitive complexity as low as possible.
    """
    # Coerce to a mapping if possible
    if isinstance(data, Mapping):
        root = data
    else:
        to_dict = getattr(data, 'to_dict', None)
        root = to_dict() if callable(to_dict) else dict(data)

    # Flatten with a single loop + minimal branching
    stack = [('', root)]
    flat = []
    seq_types = (str, bytes, bytearray)

    while stack:
        prefix, obj = stack.pop()
        is_map = isinstance(obj, Mapping)
        is_seq = isinstance(obj, Sequence) and not isinstance(obj, seq_types)

        if is_map:
            for k, v in obj.items():
                key = f'{prefix}.{k}' if prefix else str(k)
                child_is_map = isinstance(v, Mapping)
                child_is_seq = isinstance(v, Sequence) and not isinstance(v, seq_types)
                if child_is_map or child_is_seq:
                    stack.append((key, v))
                else:
                    flat.append((key, 'None' if v is None else str(v)))
            continue

        if is_seq:
            for i, v in enumerate(obj):
                key = f'{prefix}[{i}]'
                child_is_map = isinstance(v, Mapping)
                child_is_seq = isinstance(v, Sequence) and not isinstance(v, seq_types)
                if child_is_map or child_is_seq:
                    stack.append((key, v))
                else:
                    flat.append((key, 'None' if v is None else str(v)))
            continue

        flat.append((prefix or 'value', 'None' if obj is None else str(obj)))

    flat.sort(key=lambda kv: kv[0].lower())

    table = Table(title=title, box=SIMPLE_HEAVY, show_header=True, expand=True, padding=(0, 1))
    table.add_column('Key', style='bold cyan')
    table.add_column('Value')
    for k, v in flat:
        table.add_row(k, v)

    Console().print(table)
