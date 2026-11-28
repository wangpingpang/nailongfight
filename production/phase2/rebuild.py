#!/usr/bin/env python3
"""Rebuild phase 2 from the pinned, separately supplied T07 single-file package."""
import argparse
import base64
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
import pack

HERE = Path(__file__).resolve().parent
CHANGED_MODULES = ('combat.mjs', 'main.mjs', 'online-room.mjs', 'progress.mjs', 'room-lobby.mjs', 'ui.mjs')


def prepare(base, directory):
    source = base.read_bytes()
    if pack.digest(source) != pack.BASE_SHA256:
        raise ValueError('Unexpected T07 input SHA-256. Supply the original online-enabled T07 file.')
    html = source.decode('utf-8')
    config = json.loads(pack.script_text(html, pack.CONFIG_TAG)[2])
    (directory/'inline-game-config.json').write_bytes(json.dumps(config, ensure_ascii=False, indent=2).encode())
    imports = json.loads(pack.script_text(html, pack.IMPORT_MAP)[2])['imports']
    for name in CHANGED_MODULES:
        prefix, data = imports['game/' + name].split(',', 1)
        if not prefix.endswith(';base64'):
            raise ValueError('Unexpected module encoding: ' + name)
        (directory/name).write_bytes(base64.b64decode(data, validate=True))
    # A temporary working tree keeps the patch outside the caller's Git index.
    subprocess.run(['git', 'init', '-q'], cwd=directory, check=True)
    subprocess.run(['git', '-c', 'core.autocrlf=false', 'apply', '--whitespace=nowarn',
                    str(HERE/'patches'/'phase2.patch')], cwd=directory, check=True)
    shutil.rmtree(directory/'.git')
    shutil.copyfile(HERE/'modules'/'playtest-log.mjs', directory/'playtest-log.mjs')
    shutil.copytree(HERE/'front', directory/'front')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--profile', choices=['retained','original'], required=True)
    args = parser.parse_args()
    out = args.out.resolve()
    if args.base.resolve() in (out/'index.html', out/'manifest.json'):
        parser.error('Choose a different output directory from the original package.')
    profile = HERE/'original'/'make_original.py' if args.profile == 'original' else None
    with tempfile.TemporaryDirectory(prefix='phase2-source-') as tmp:
        changed = Path(tmp)
        prepare(args.base, changed)
        html, receipt = pack.build(args.base, changed, profile=profile)
        pack.save(out, html, receipt)
    record = pack.verify(out)
    print(record['version'], record['entry_sha256'], out/'index.html')


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as exc:
        sys.exit(str(exc))
