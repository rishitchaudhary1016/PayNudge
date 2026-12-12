"""Download the two real-document test sets from Hugging Face into data/real/ (india: 30 page images, ~1.5 MB;
pt: 60 random receipt photos with labels, ~34 MB).   .venv/Scripts/python eval/real/download_real.py data/real"""
import json, random, sys, urllib.parse, urllib.request
from pathlib import Path
root = Path(sys.argv[1])
def get(repo, f, dest):
    url = f"https://huggingface.co/datasets/{repo}/resolve/main/" + urllib.parse.quote(f)
    dest.parent.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(url, timeout=60) as r: dest.write_bytes(r.read())
def files(repo):
    with urllib.request.urlopen(f"https://huggingface.co/api/datasets/{repo}", timeout=60) as r:
        return [x["rfilename"] for x in json.load(r)["siblings"]]
# 1. Indian invoices: everything under dataset/test
repo = "adityaeucloid/test_dataset"; n = 0
for f in files(repo):
    if f.startswith("dataset/test/"):
        get(repo, f, root / "india" / f.split("/")[-1]); n += 1
print("india files", n)
# 2. Portuguese receipts: 60 random images (seed 7) + their label files
repo = "Francisco-Cruz/InvoicesReceiptsPT"; fl = files(repo)
imgs = sorted(f for f in fl if f.startswith("1_Images/"))
pick = sorted(random.Random(7).sample(imgs, 60)); n = 0
for f in pick:
    stem = Path(f).stem
    get(repo, f, root / "pt" / "images" / Path(f).name)
    lab = [x for x in fl if x.startswith("2_Annotations_Json/") and Path(x).stem == stem]
    for x in lab: get(repo, x, root / "pt" / "labels" / Path(x).name)
    n += 1
for f in ("README.md",):
    if f in fl: get(repo, f, root / "pt" / "DATASET_README.md")
print("pt images", n)
