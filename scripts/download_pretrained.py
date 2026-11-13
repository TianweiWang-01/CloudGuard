"""Fetch pinned external reference artifacts and verify SHA-256 without loading pickle files."""
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / 'models/pretrained'

def main():
    manifest = json.loads((BASE / 'manifest.json').read_text())
    for model in manifest['models']:
        destination = BASE / model['directory']
        destination.mkdir(exist_ok=True)
        for artifact in model['files']:
            target = destination / artifact['local_path']
            if not target.exists():
                url = f'https://huggingface.co/{model["repository"]}/resolve/{model["revision"]}/{artifact["upstream_path"]}'
                temporary = target.with_suffix(target.suffix + '.part')
                try:
                    subprocess.run(['curl', '--fail', '--silent', '--show-error', '--location',
                                    '--retry', '3', '--output', str(temporary), url], check=True)
                    digest = hashlib.sha256(temporary.read_bytes()).hexdigest()
                    if digest != artifact['sha256'] or temporary.stat().st_size != artifact['size']:
                        raise ValueError(f'Artifact verification failed: {target}')
                    temporary.replace(target)
                finally:
                    temporary.unlink(missing_ok=True)
            if hashlib.sha256(target.read_bytes()).hexdigest() != artifact['sha256'] or target.stat().st_size != artifact['size']:
                raise ValueError(f'Artifact verification failed: {target}')
            print(f'Verified {target.relative_to(ROOT)} ({target.stat().st_size:,} bytes)')

if __name__ == '__main__':
    main()
