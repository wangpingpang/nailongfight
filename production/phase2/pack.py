#!/usr/bin/env python3
"""Build the T07 desktop and static-web candidate from its hash-pinned base package."""
import argparse
import base64
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import sys
import tempfile


BASE_SHA256 = 'e3baced22fab7fa90989c507c212ee5f56da2986056444df3e154febc3957d16'
HASH_MARK = 'BUILDHASH'
ID_LENGTH = 12
DEFAULT_RELEASE = '0.2.0-rc.1'
RELEASE_PATTERN = r'[0-9]+\.[0-9]+\.[0-9]+(?:-[A-Za-z0-9]+(?:[.-][A-Za-z0-9]+)*)?'
MODULE_START = '<script type="module">import "game/main.mjs";</script>'
IMPORT_MAP = '<script type="importmap">'
CONFIG_TAG = '<script type="application/json" id="inline-game-config">'
BASE_DATA_URI = 'data:text/javascript;charset=utf-8;base64,'
JSON_SCRIPTS = {
    'inline-game-config', 'inline-game-assets', 'inline-fighter-audio',
    'fighter-archive-content', 'sacred-vestment-assets',
}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def inline_json(value):
    # Literal '<' inside a JSON string could otherwise end a browser script tag.
    return json.dumps(value, ensure_ascii=False, separators=(',', ':'), allow_nan=False).replace('<', '\\u003c')


def script_text(html, tag):
    begin = html.find(tag)
    if begin < 0 or html.find(tag, begin + len(tag)) >= 0:
        raise ValueError(f'Expected one script tag {tag}')
    start = begin + len(tag)
    end = html.index('</script>', start)
    return (start, end, html[start:end])


def set_script_text(html, tag, content):
    start, end, _ = script_text(html, tag)
    return html[:start] + content + html[end:]


def versioned_html(html, current_version, next_version):
    start, end, raw = script_text(html, CONFIG_TAG)
    if json.loads(raw).get('version') != current_version:
        raise ValueError('The content profile must preserve the build-managed configuration version')
    current = inline_json(current_version)
    if raw.count(current) != 1:
        raise ValueError('Expected exactly one build version in inline-game-config')
    return html[:start] + raw.replace(current, inline_json(next_version), 1) + html[end:]


def snippet_injections(files, location):
    blocks = []
    for name, content in files.items():
        if not name.startswith(location + '/'):
            continue
        tag = 'style' if name.endswith('.css') else 'script'
        text = content.decode('utf-8')
        if re.search(rf'</{tag}\b', text, flags=re.I):
            raise ValueError(f'{name} contains a raw closing {tag} tag')
        blocks.append(f'<{tag}>\n{text}\n</{tag}>')
    return '\n'.join(blocks) + ('\n' if blocks else '')


def collect_overrides(directory):
    if directory is None:
        return {}
    if not directory.is_dir():
        raise ValueError(f'Override directory is missing: {directory}')
    files = {}
    for file in sorted(directory.rglob('*')):
        if file.is_dir():
            continue
        name = file.relative_to(directory).as_posix()
        is_module = re.fullmatch(r'[A-Za-z0-9_-]+\.mjs', name)
        is_json = name.endswith('.json') and name[:-5] in JSON_SCRIPTS
        is_snippet = re.fullmatch(r'(?:front|end)/[A-Za-z0-9_.-]+\.(?:css|js)', name)
        if not (is_module or is_json or is_snippet):
            raise ValueError(f'Unknown override input: {name}')
        files[name] = file.read_bytes()
    return files


def apply_overrides(html, files, release):
    _, _, config_text = script_text(html, CONFIG_TAG)
    config = json.loads(files.get('inline-game-config.json', config_text))
    config['version'] = release + '+' + HASH_MARK
    html = set_script_text(html, CONFIG_TAG, inline_json(config))
    _, _, import_text = script_text(html, IMPORT_MAP)
    import_map = json.loads(import_text)
    for name, data in files.items():
        if name.endswith('.mjs'):
            # Validate the module's encoding now instead of shipping a bad data URL.
            data.decode('utf-8')
            import_map['imports']['game/' + name] = BASE_DATA_URI + base64.b64encode(data).decode('ascii')
        elif name.endswith('.json') and name != 'inline-game-config.json':
            tag = f'<script type="application/json" id="{name[:-5]}">'
            html = set_script_text(html, tag, inline_json(json.loads(data)))
    html = set_script_text(html, IMPORT_MAP, inline_json(import_map))
    for location, anchor in (('front', '</head>'), ('end', MODULE_START)):
        if html.count(anchor) != 1:
            raise ValueError(f'Missing or repeated anchor {anchor}')
        injection = snippet_injections(files, location)
        if injection:
            html = html.replace(anchor, injection + anchor, 1)
    return html


def apply_profile(html, profile):
    # Profiles are explicitly selected, trusted build-time source kept with the release.
    spec = importlib.util.spec_from_file_location('nailong_content_profile', profile)
    if spec is None or spec.loader is None:
        raise ValueError(f'Cannot load content profile: {profile}')
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    sys.path.insert(0, str(profile.resolve().parent))
    try:
        # Read exact bytes on every build; timestamp-based bytecode can become stale
        # when a profile generator rewrites equal-sized source within one second.
        exec(compile(profile.read_bytes(), str(profile), "exec"), module.__dict__)
        html = module.apply_to_html(html)
    finally:
        sys.path.pop(0)
        sys.modules.pop(spec.name, None)
    if not isinstance(html, str):
        raise ValueError('apply_to_html must return an HTML string')
    return html


def build(base, overrides, release=DEFAULT_RELEASE, profile=None):
    if re.fullmatch(RELEASE_PATTERN, release) is None:
        raise ValueError('Use a semantic release number such as 0.2.0-rc.1')
    template = base.read_bytes()
    if digest(template) != BASE_SHA256:
        raise ValueError('Base SHA-256 mismatch. Use the original T07 desktop file with online multiplayer.')
    files = collect_overrides(overrides)
    html = apply_overrides(template.decode('utf-8'), files, release)
    if profile is not None:
        html = apply_profile(html, profile)
    # The placeholder breaks the cyclic dependency between the ID and its own printed value.
    content_hash = digest(html.encode('utf-8'))
    build_id = release + '+' + content_hash[:ID_LENGTH]
    final_html = versioned_html(html, release + '+' + HASH_MARK, build_id).encode('utf-8')
    receipt = {
        'schema': 1, 'version': build_id, 'entry': 'index.html',
        'entry_bytes': len(final_html), 'entry_sha256': digest(final_html),
        'canonical_content_sha256': content_hash, 'base_sha256': BASE_SHA256,
        'overrides_sha256': {name: digest(data) for name, data in files.items()},
        'content_profile_sha256': digest(profile.read_bytes()) if profile else None,
    }
    return final_html, receipt


def atomic_write(file, data):
    if file.exists() and file.read_bytes() == data:
        return
    with tempfile.NamedTemporaryFile(dir=file.parent, delete=False) as tmp:
        tmp_name = Path(tmp.name)
        try:
            tmp.write(data)
            tmp.flush()
            os.fsync(tmp.fileno())
        except BaseException:
            tmp_name.unlink(missing_ok=True)
            raise
    try:
        tmp_name.chmod(0o644)
        os.replace(tmp_name, file)
    finally:
        tmp_name.unlink(missing_ok=True)


def save(out, html, receipt):
    out.mkdir(parents=True, exist_ok=True)
    import platform
    if platform.system() != 'Windows':
        import fcntl
        directory_fd = os.open(out, os.O_RDONLY)
        try:
            fcntl.flock(directory_fd, fcntl.LOCK_EX)
            write_release(out, html, receipt)
        finally:
            os.close(directory_fd)
    else:
        write_release(out, html, receipt)


def write_release(out, html, receipt):
    atomic_write(out / 'index.html', html)
    atomic_write(out / 'manifest.json', (json.dumps(receipt, indent=2, ensure_ascii=False) + '\n').encode('utf-8'))


def verify(directory):
    receipt = json.loads((directory / 'manifest.json').read_text(encoding='utf-8'))
    entry = (directory / 'index.html').read_bytes()
    if (receipt.get('entry') != 'index.html' or receipt.get('schema') != 1 or
            receipt.get('base_sha256') != BASE_SHA256 or len(entry) != receipt['entry_bytes'] or
            digest(entry) != receipt['entry_sha256']):
        raise ValueError('The manifest and index.html do not match')
    build_id = receipt['version']
    if re.fullmatch(RELEASE_PATTERN + r'\+[a-f0-9]{12}', build_id) is None:
        raise ValueError('Invalid manifest version')
    release, suffix = build_id.split('+')
    canonical = versioned_html(entry.decode('utf-8'), build_id, release + '+' + HASH_MARK)
    actual = digest(canonical.encode('utf-8'))
    if actual != receipt['canonical_content_sha256'] or actual[:ID_LENGTH] != suffix:
        raise ValueError('Content ID mismatch')
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', type=Path)
    parser.add_argument('--overrides', type=Path)
    parser.add_argument('--out', type=Path)
    parser.add_argument('--release', default=DEFAULT_RELEASE)
    parser.add_argument('--original-profile', type=Path, help='Trusted Python module defining apply_to_html(html)')
    parser.add_argument('--verify', type=Path, metavar='CANDIDATE_DIR')
    args = parser.parse_args()
    if args.verify:
        if args.base or args.overrides or args.out or args.original_profile:
            parser.error('Use --verify by itself')
        receipt = verify(args.verify)
    else:
        if args.base is None or args.out is None:
            parser.error('Provide --base and --out for a build')
        html, receipt = build(args.base, args.overrides, args.release, args.original_profile)
        save(args.out, html, receipt)
    print(f"{receipt['version']}  {receipt['entry_sha256']}  index.html")


if __name__ == '__main__':
    try:
        main()
    except (OSError, KeyError, ValueError) as exc:
        sys.exit(f'build: {exc}')
