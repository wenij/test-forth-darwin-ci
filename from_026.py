"""Compose the published EXP-026 and v13 images for the standard four-way benchmark."""
import argparse
import hashlib
import json
from pathlib import Path

ARCHIVES = {
    "v2": "7d653cd8cac5406db7af1d06a34c551e2f8ab10bd01b33657bf0429aa0b7f747",
    "v13": "d326c91e21413f00d9ca0eaa288bbfcec080435abbfe3f9249f8d4b91223b018",
}
IMAGE = "bin/candidate-a64.img"
STOCK = "bin/stock-a64.img"
EXPECTED = {
    "026": "09b3bbf8bf3cb5a340e3634224935a14cb223da0064c44c81eaeb626208f4c12",
    "v13": "10a82abdad3c26bdf50c6f05ae8db3a7dd5f12b9f15ef91ebf663106d5e26560",
    "bin/iforth-a64": "ad280241f367073ba08501b631b03afbb6cccc6602ea343ee048715716a5e692",
    "bin/iforth-x64": "4bd31ed354bdc99a8be9486b36928a6e2fd3f9e088aa1ba1a0bd90ca7da4c161",
    "bin/darwin-x64.img": "b301cfc1745748f3b4697712064ce5813586e7afc98143712e8c8f883de903cb",
}

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def inventory(directory):
    entries = {str(p.relative_to(directory)): digest(p) for p in directory.rglob("*") if p.is_file()}
    manifest = {}
    for row in (directory / "SHA256SUMS").read_text().splitlines():
        checksum, name = row.split()
        manifest[name.removeprefix("./")] = checksum
    assert manifest == {k: v for k, v in entries.items() if k != "SHA256SUMS"}
    return entries

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("historical", "selected", "view", "receipt"):
        parser.add_argument("--" + name, required=True, type=Path)
    args = parser.parse_args()
    old, new = args.historical.resolve(), args.selected.resolve()
    for tag, directory in (("v2", old), ("v13", new)):
        assert digest(directory.parent / "darwin-runtime.tar.gz") == ARCHIVES[tag]
    original, selected = inventory(old), inventory(new)
    assert original.keys() == selected.keys() and not any(k.startswith("stock/") for k in selected)
    assert {k for k in original if original[k] != selected[k]} == {IMAGE, STOCK, "SHA256SUMS"}
    assert original[IMAGE] == EXPECTED["026"] and selected[IMAGE] == EXPECTED["v13"]
    assert all(selected[k] == EXPECTED[k] for k in EXPECTED if k.startswith("bin/"))
    args.view.mkdir()
    for name in sorted(selected):
        if name == "SHA256SUMS":
            continue
        file = args.view / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.symlink_to(old / IMAGE if name == STOCK else new / name)
    active = {k: digest(args.view / k) for k in selected if k != "SHA256SUMS"}
    assert active == {k: original[IMAGE] if k == STOCK else v for k, v in selected.items() if k != "SHA256SUMS"}
    provenance = {"archives": ARCHIVES, "v2": original, "v13": selected, "active": active}
    args.receipt.write_text(json.dumps(provenance, indent=2) + "\n")

if __name__ == "__main__":
    main()
