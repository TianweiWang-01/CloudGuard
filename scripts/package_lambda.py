"""Create a small deployment ZIP without training dependencies or datasets."""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

root = Path(__file__).resolve().parents[1]
output = root / 'dist/cloudguard-lambda.zip'
output.parent.mkdir(exist_ok=True)
with ZipFile(output, 'w', ZIP_DEFLATED) as archive:
    for path in sorted((root / 'cloudguard').glob('*.py')) + [root / 'models/model.json']:
        archive.write(path, path.relative_to(root))
print(output)
