# -*- coding: utf-8 -*-
# @Time    : 2026/11/26 00:45
# @Author  : Codex
# @File    : bind_images.py
"""核验本地准确镜像后绑定八份已审定组件清单，不发布到远端仓库。"""

import argparse
import json
from pathlib import Path
import subprocess

from modarchitect.contracts.identifiers import identity_sha256
from modarchitect.contracts.model_center.component_packages import ComponentPackageManifest


def main() -> None:
    """只更新本批独立制品清单，不改变领域合同、已有修订或生产配置。"""
    parser = argparse.ArgumentParser()
    parser.add_argument("--tag-prefix", default="modarchitect-closure-")
    args = parser.parse_args()
    root = Path(__file__).parent
    profiles = json.loads((root / "runtime-profiles.json").read_text(encoding="utf-8"))
    for key, profile in profiles.items():
        code, revision = key.split("@")
        tag = args.tag_prefix + code.replace("_", "-") + ":" + revision
        image = subprocess.check_output(["docker", "image", "inspect", tag, "--format", "{{.Id}}"], text=True).strip()
        path = root / "manifests" / (code + ".json")
        manifest = json.loads(path.read_text(encoding="utf-8"))
        manifest["artifact"]["manifest_digest"] = image
        frozen = ComponentPackageManifest.model_validate(manifest).model_dump(mode="json")
        assert frozen["component"]["code"] == code and frozen["component"]["revision"] == int(revision)
        path.write_text(json.dumps(frozen, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        profile.update(image=image, manifest_digest="sha256:" + identity_sha256(frozen))
    (root / "runtime-profiles.json").write_text(json.dumps(profiles, indent=2) + "\n", encoding="utf-8")
    print("Bound eight validated local image manifests")


if __name__ == "__main__":
    main()
