"""离线打包。只读固定的源文件，绝不打包 reports、原始日志或朋友档案。"""

import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

HERE = Path(__file__).resolve().parent
DIST = HERE.parent / "dist"
PLUGIN = "astrbot_plugin_cyberclinic"
CONTENTS = ("__init__.py", "engine.py", "main.py", "triage.json", "metadata.yaml")


def build_plugin(folder=DIST):
    folder.mkdir(parents=True, exist_ok=True)
    output = folder / (PLUGIN + ".zip")
    with ZipFile(output, "w") as package:
        for name in CONTENTS:
            entry = ZipInfo(PLUGIN + "/" + name)
            entry.compress_type = ZIP_DEFLATED
            package.writestr(entry, (HERE / name).read_bytes())
    return output


def render():
    config = json.loads((HERE / "triage.json").read_text(encoding="utf-8"))
    rules = json.loads(
        (HERE.parent / "rules/default_rules.json").read_text(encoding="utf-8")
    )
    tags = {
        id_: key for key, group in config["buckets"].items() for id_ in group["ids"]
    }
    config["paths"] = [
        [tags[r["id"]], r["pattern"]] for r in rules["rules"] if r["id"] in tags
    ]
    data = json.dumps(config, ensure_ascii=False, separators=(",", ":")).replace(
        "<", r"\u003c"
    )
    page = (HERE / "clinic.template.html").read_text(encoding="utf-8")
    script = (HERE / "clinic.js").read_text(encoding="utf-8")
    return page.replace("/*CLINIC_SCRIPT*/", script).replace("/*CLINIC_DATA*/", data)


def build_page(folder=DIST):
    folder.mkdir(parents=True, exist_ok=True)
    output = folder / "cyberclinic.html"
    output.write_text(render(), encoding="utf-8", newline="\n")
    return output


if __name__ == "__main__":
    print(build_plugin())
    print(build_page())
