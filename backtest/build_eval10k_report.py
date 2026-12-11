#!/usr/bin/env python3
"""Build out/eval10k_report.html from out/eval10k_report.json (written by analyse10k.py)."""
import os, json, datetime

HERE = os.path.dirname(os.path.abspath(__file__))
D = json.load(open(os.path.join(HERE, "out", "eval10k_report.json")))
D["built"] = datetime.date.today().isoformat()
TPL = open(os.path.join(HERE, "eval10k_template.html"), encoding="utf-8").read()
out = os.path.join(HERE, "out", "eval10k_report.html")
open(out, "w", encoding="utf-8").write(TPL.replace("/*DATA*/", json.dumps(D, separators=(",", ":"))))
print("wrote %s (%.0f KB)" % (out, os.path.getsize(out) / 1024))
