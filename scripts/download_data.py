"""scripts/download_data.py — 跨平台数据下载脚本"""
import shutil
import zipfile
from pathlib import Path
from urllib.request import urlretrieve

URL = "https://www.kaggle.com/api/v1/datasets/download/[YOUR_KAGGLE_DATASET]"
FILE_NAME = "order_history_kaggle_data.zip"

ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw"
RAW_DIR.mkdir(parents=True, exist_ok=True)

ZIP_PATH = RAW_DIR / FILE_NAME
TMP_DIR = RAW_DIR / "_extract"

print(f"📥 下载中：{URL}")
urlretrieve(URL, ZIP_PATH)

print("📦 解压中...")
with zipfile.ZipFile(ZIP_PATH, "r") as zf:
    zf.extractall(TMP_DIR)

for suffix in ["*.xlsx", "*.csv", "*.json"]:
    files = list(TMP_DIR.rglob(suffix))
    if files:
        shutil.copy2(files[0], RAW_DIR / files[0].name)
        print(f"✅ 已保存：{files[0].name}")
        break

shutil.rmtree(TMP_DIR)
print("🎉 下载完成")
