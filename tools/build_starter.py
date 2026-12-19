"""Build the starter ZIP from the installed wheel and an explicit file list."""

from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile
import tomllib

from pull_stage.demo import generate


root = Path(__file__).resolve().parents[1]
version = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf8"))["project"]["version"]
wheel = root / "dist" / f"pull_stage-{version}-py3-none-any.whl"
archive = root / "dist" / f"arknights-endfield-gacha-renderer-{version}-starter.zip"
with TemporaryDirectory() as tmp, ZipFile(archive, "w", compression=ZIP_DEFLATED) as bundle:
    sample = Path(tmp)
    generate(sample)
    for file in sorted(sample.rglob("*")):
        if file.is_file():
            bundle.write(file, file.relative_to(sample))
    for name in ["README.md", "README.en.md", "LICENSE", "NOTICE.md", "assets/README.md", "examples/preview.png"]:
        bundle.write(root / name, name)
    for name in ["start.py", "start.bat", "使用说明.txt"]:
        body = (root / "tools" / "starter" / name).read_text(encoding="utf8")
        bundle.writestr(name, body.replace("\n", "\r\n").encode("utf8"))
    bundle.write(wheel, wheel.name)
print(archive)
