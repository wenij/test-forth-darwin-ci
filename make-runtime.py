"""Pack the selected iForth startup modules and the two Darwin runtimes."""
import argparse
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import subprocess
import tarfile


MODULES = """
a64/assembler/asm-a64-encode.frt
a64/assembler/see-arm64-forms.frt
a64/compiler/numeric.frt
a64/compiler/stride.frt
a64/lib/blocks.frt
a64/lib/cells.frt
a64/lib/cli-console.frt
a64/lib/file-cache.frt
a64/lib/iforth.prf
a64/lib/kernel-compiler.frt
a64/lib/kernel-float.frt
a64/lib/kernel-locals.frt
a64/lib/kernel-loops.frt
a64/lib/kernel-services.frt
a64/lib/kernel-tools.frt
a64/lib/modules.frt
a64/lib/numeric.frt
include/asm-a64.frt
include/asm-arm64.frt
include/assemble.frt
include/colored.frt
include/glossary.frt
include/help.frt
include/iforth.prf
include/introspection.frt
include/locate.frt
include/miscutil.frt
include/os.frt
include/os.prf
include/proced.frt
include/proced.prf
include/see-arm64.frt
include/see.frt
include/setiarm64.frt
include/template.prf
include/terminal.frt
include/terminal.prf
""".split()
CANDIDATE_ONLY = {
    "a64/compiler/numeric.frt", "a64/compiler/stride.frt", "a64/lib/numeric.frt",
}


def git_bytes(root, rev, name):
    return subprocess.check_output(["git", "-C", root, "show", f"{rev}:{name}"])


def add(archive, hashes, name, data, mode=0o644):
    member = tarfile.TarInfo(name)
    member.size = len(data)
    member.mode = mode
    archive.addfile(member, BytesIO(data))
    hashes.append(f"{sha256(data).hexdigest()}  {name}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--stock", required=True, help="Git revision for stock libraries and Darwin binaries")
    parser.add_argument("--candidate", required=True, help="Git revision for candidate libraries")
    parser.add_argument("--candidate-image", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    hashes = []
    with tarfile.open(args.out, "x:gz", compresslevel=6) as archive:
        for path in MODULES:
            current = git_bytes(args.root, args.candidate, path)
            add(archive, hashes, f"common/{path}", current)
            if path not in CANDIDATE_ONLY:
                stock = git_bytes(args.root, args.stock, path)
                if stock != current:
                    add(archive, hashes, f"stock/{path}", stock)

        for name, source, mode in (
            ("iforth-a64", "iflinux/darwin-arm64/iforth", 0o755),
            ("stock-a64.img", "iflinux/darwin-arm64/iforth.img", 0o644),
            ("iforth-x64", "iflinux/darwin-bin64/iforth", 0o755),
            ("darwin-x64.img", "iflinux/darwin-bin64/iforth.img", 0o644),
        ):
            add(archive, hashes, f"bin/{name}", git_bytes(args.root, args.stock, source), mode)
        add(archive, hashes, "bin/candidate-a64.img", args.candidate_image.read_bytes())
        add(archive, [], "SHA256SUMS", ("\n".join(hashes) + "\n").encode("ascii"))


if __name__ == "__main__":
    main()
