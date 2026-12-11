"""Install the two user-local GCC runtime libraries for the v1.1.0 CLI on Debian 12."""
import argparse
import hashlib
import io
import os
from pathlib import Path
import subprocess
import tempfile
import urllib.request
import zipfile

CHANNEL = "https://conda.anaconda.org/conda-forge/linux-64/"
PACKAGES = (
    ("libstdcxx-14.3.0-h934c35e_18", "432dae77895183ffd061f5ba571d71a396c29aea0bf336b5353ffa11df0b661b",
     "lib/libstdc++.so.6.0.33", "libstdc++.so.6", "libstdc++"),
    ("libgcc-14.3.0-he0feb66_18", "cfd377ffa8cb9250f7313e76f68fb80e9c1fe408023003d4fd27fb19b6d92f46",
     "lib/libgcc_s.so.1", "libgcc_s.so.1", "gcc-libs"),
)


def install(destination):
    if destination.exists():
        raise SystemExit("Choose a new directory for the two CLI runtime libraries.")
    with tempfile.TemporaryDirectory(dir=destination.parent) as tmp:
        root = Path(tmp)
        output = root / "runtime"
        output.mkdir()
        for package, digest, member, soname, license_dir in PACKAGES:
            with urllib.request.urlopen(CHANNEL + package + ".conda", timeout=90) as response:
                data = response.read()
            if hashlib.sha256(data).hexdigest() != digest:
                raise ValueError("Unexpected conda-forge archive for " + package)
            archive = root / "package.tar.zst"
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                archive.write_bytes(z.read("pkg-" + package + ".tar.zst"))
            for source, name in ((member, soname), ("share/licenses/" + license_dir + "/RUNTIME.LIBRARY.EXCEPTION",
                                                     package + "-RUNTIME.LIBRARY.EXCEPTION")):
                with (output / name).open("wb") as target:
                    subprocess.run(["tar", "--zstd", "-xOf", str(archive), source], stdout=target, check=True)
        os.rename(output, destination)
    print("CLI runtime ready in", destination)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    install(parser.parse_args().directory.resolve())
