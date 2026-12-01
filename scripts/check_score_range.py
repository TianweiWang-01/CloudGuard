"""Report whether any held-out score falls below the smallest number DynamoDB can store."""
import csv
from decimal import Decimal
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from cloudguard.inference import Predictor

MIN_NUMBER = Decimal('1E-130')

def main():
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / 'data/processed/test.csv'
    predictor = Predictor()
    smallest, zeros, below, rows = None, 0, [], 0
    with path.open() as handle:
        for row in csv.DictReader(handle):
            rows += 1
            score = predictor.predict({name: float(row[name]) for name in predictor.features})['score']
            if score == 0:
                zeros += 1
                continue
            value = Decimal(repr(score))
            smallest = value if smallest is None else min(smallest, value)
            if value < MIN_NUMBER:
                below.append((row['transaction_id'], score))
    print(f'rows={rows} exact_zero={zeros} smallest_positive={smallest}')
    print(f'below DynamoDB minimum ({MIN_NUMBER}): {len(below)}')
    for transaction_id, score in below[:10]:
        print(' ', transaction_id, score)

if __name__ == '__main__':
    main()
