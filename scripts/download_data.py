"""Download the ULB dataset from the mirror used by TensorFlow's official tutorial."""
from pathlib import Path
import csv
import hashlib
import json
import subprocess

ROOT = Path(__file__).resolve().parents[1]
URL = 'https://storage.googleapis.com/download.tensorflow.org/data/creditcard.csv'

def main():
    target = ROOT / 'data/raw/creditcard.csv'
    target.parent.mkdir(parents=True, exist_ok=True)
    if not target.exists():
        temporary = target.with_suffix('.part')
        try:
            subprocess.run(['curl', '--fail', '--location', '--retry', '3', '--output', str(temporary), URL], check=True)
            temporary.replace(target)
        finally:
            temporary.unlink(missing_ok=True)
    with target.open() as handle:
        reader = csv.DictReader(handle)
        assert reader.fieldnames == ['Time'] + [f'V{i}' for i in range(1, 29)] + ['Amount', 'Class'], 'Unexpected schema'
        count = fraud = 0
        for row in reader:
            count += 1
            fraud += int(row['Class'])
    if (count, fraud) != (284807, 492):
        raise ValueError(f'Unexpected dataset: {count} rows, {fraud} frauds')
    metadata = dict(source=URL, rows=count, frauds=fraud,
                    sha256=hashlib.file_digest(target.open('rb'), 'sha256').hexdigest())
    (ROOT / 'reports/data_source.json').write_text(json.dumps(metadata, indent=2) + '\n')
    print(json.dumps(metadata, indent=2))

if __name__ == '__main__':
    main()
