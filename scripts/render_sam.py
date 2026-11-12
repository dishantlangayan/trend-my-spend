#!/usr/bin/env python3
"""Render the SAM agent and workflow YAML from their *.yaml.tmpl templates.

The templates carry the placeholder __PROJECT_DIR__ where the agents and workflows must tell the toolset which folder
holds your config/, data/ and statements/. This script replaces it with the absolute path of this repository (or the
folder you pass) and writes the .yaml files that `sam config plan/apply` reads. The generated files are git-ignored
because they contain a path on your machine.

    python3 scripts/render_sam.py                 # use this repository's folder
    python3 scripts/render_sam.py /path/to/folder # use another folder for config/data/statements
"""
import os
import sys

root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
project = os.path.abspath(os.path.expanduser(sys.argv[1])) if len(sys.argv) > 1 else root
count = 0
for sub in ("sam/agents", "sam/workflows"):
    folder = os.path.join(root, sub)
    for name in sorted(os.listdir(folder)):
        if not name.endswith(".yaml.tmpl"):
            continue
        with open(os.path.join(folder, name), encoding="utf-8") as f:
            text = f.read()
        out = os.path.join(folder, name[:-len(".tmpl")])
        with open(out, "w", encoding="utf-8") as f:
            f.write(text.replace("__PROJECT_DIR__", project))
        print("wrote", os.path.relpath(out, root))
        count += 1
print("%d files rendered for project folder %s" % (count, project))
