#!/usr/bin/env python3
"""Check source whitespace and syntax without reformatting recovered/generated files."""
import argparse
import ast
import fnmatch
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
SUFFIXES = {'.py', '.ts', '.js', '.mjs', '.swift', '.json', '.yaml', '.yml', '.md', '.sh', '.css', '.astro', '.txt'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--fix', action='store_true', help='Only normalize LF, trailing whitespace and final newline')
    args = parser.parse_args()
    config = json.loads((ROOT / '.stylecheck.json').read_text())
    names = subprocess.check_output(['git', 'ls-files', '--cached', '--others', '--exclude-standard', '-z'], cwd=ROOT).decode().split('\0')
    failures = []
    count = 0
    for name in sorted(set(filter(None, names))):
        path = ROOT / name
        if path.is_symlink() or not path.is_file() or path.suffix not in SUFFIXES:
            continue
        if not any(fnmatch.fnmatchcase(name, pattern) and ('/' in pattern or '/' not in name) for pattern in config['include']):
            continue
        if any(fnmatch.fnmatchcase(name, pattern) for pattern in config.get('exclude', [])):
            continue
        count += 1
        raw = path.read_bytes()
        try:
            text = raw.decode('utf-8')
            normalized = '\n'.join(line.rstrip(' \t\r') for line in text.splitlines()).rstrip('\n') + '\n' if text else ''
            if raw != normalized.encode('utf-8'):
                if args.fix:
                    path.write_bytes(normalized.encode('utf-8'))
                    print('Fixed:', name)
                else:
                    failures.append(name + ': use LF, no trailing whitespace and one final newline')
            if path.suffix == '.py':
                ast.parse(text, filename=name)
            elif path.suffix == '.json':
                json.loads(text)
        except (UnicodeError, SyntaxError, ValueError) as error:
            failures.append(f'{name}: {error}')
    if failures:
        print('\n'.join(failures), file=sys.stderr)
        raise SystemExit(1)
    print(f'PASS: formatting and Python/JSON syntax ({count} maintained files)')


if __name__ == '__main__':
    main()
