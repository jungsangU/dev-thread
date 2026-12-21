"""Build a target-independent offline wheelhouse from this distribution and installed PyYAML."""
from pathlib import Path
import argparse
import base64
import csv
import hashlib
from importlib.metadata import distribution
from io import StringIO
import subprocess
import sys
from zipfile import ZipFile, ZIP_DEFLATED


def yaml_wheel(destination):
    # PyYAML's Python fallback is platform independent. Include its original MIT license.
    dist = distribution('PyYAML')
    info = next(str(path).split('/')[0] for path in dist.files if str(path).endswith('/METADATA'))
    members = {}
    for path in dist.files:
        name = str(path)
        if (name.startswith('yaml/') and name.endswith('.py')) or (
                name.startswith(info + '/') and (name.endswith('/METADATA') or '/licenses/' in name)):
            members[name] = dist.locate_file(path).read_bytes()
    if not any('/licenses/' in name for name in members):
        raise RuntimeError('Installed PyYAML license is missing')
    members[info + '/WHEEL'] = b'Wheel-Version: 1.0\nGenerator: DevThread offline builder\nRoot-Is-Purelib: true\nTag: py3-none-any\n'
    output = StringIO()
    writer = csv.writer(output, lineterminator='\n')
    for name, data in sorted(members.items()):
        value = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b'=').decode()
        writer.writerow((name, 'sha256=' + value, len(data)))
    writer.writerow((info + '/RECORD', '', ''))
    members[info + '/RECORD'] = output.getvalue().encode()
    with ZipFile(destination / ('pyyaml-' + dist.version + '-py3-none-any.whl'), 'w', ZIP_DEFLATED) as wheel:
        for name, data in members.items():
            wheel.writestr(name, data)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    source = Path(__file__).resolve().parents[1]
    if any(output.glob('*.whl')):
        raise SystemExit('Use an empty wheelhouse to avoid mixing releases')
    subprocess.run([sys.executable, '-m', 'pip', 'wheel', '--no-index', '--no-build-isolation', '--no-deps',
                    '--wheel-dir', str(output), str(source)], check=True)
    yaml_wheel(output)


if __name__ == '__main__':
    main()
