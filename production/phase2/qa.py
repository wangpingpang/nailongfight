#!/usr/bin/env python3
"""Exercise a completed standalone HTML with its own embedded modules and configuration."""
import argparse
import base64
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
import pack

TESTS = Path(__file__).resolve().parent/'tests'


def check(html_file):
    html = html_file.read_text(encoding='utf-8')
    pack.validate_roster(html)
    config = pack.script_text(html, pack.CONFIG_TAG)[2]
    imports = json.loads(pack.script_text(html, pack.IMPORT_MAP)[2])['imports']
    print('Testing', json.loads(config)['version'], flush=True)
    with tempfile.TemporaryDirectory(prefix='phase2-tests-') as tmp:
        root = Path(tmp)
        for key, url in imports.items():
            if not re.fullmatch(r'game/[A-Za-z0-9_-]+\.mjs', key):
                raise ValueError('Unexpected import key: ' + key)
            prefix, data = url.split(',', 1)
            if not prefix.startswith('data:') or not prefix.endswith(';base64'):
                raise ValueError('Expected an embedded game module: ' + key)
            (root/Path(key).name).write_bytes(base64.b64decode(data, validate=True))
        cfg_file = root/'inline-game-config.json'
        cfg_file.write_text(config, encoding='utf-8')
        (root/'package.json').write_text('{"name":"game","type":"module","exports":{"./*":"./*"}}', encoding='utf-8')
        env = {**os.environ, 'GAME_MODULES': tmp, 'T07_MODULES': tmp, 'GAME_CONFIG': str(cfg_file)}
        subprocess.run(['node','--test',str(TESTS/'campaign-phase2.test.mjs'),
                        str(TESTS/'feel.test.mjs'), str(TESTS/'input-buffer.test.mjs')], check=True, env=env)
    subprocess.run([sys.executable, str(TESTS/'check_audio.py'), str(html_file)], check=True)
    subprocess.run(['node', str(TESTS/'room-regression.mjs'), str(html_file)], check=True)
    subprocess.run(['node', str(TESTS/'rematch.mjs'), str(html_file)], check=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('html', type=Path)
    args = parser.parse_args()
    check(args.html.resolve())
