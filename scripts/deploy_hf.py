"""One-command deploy to Hugging Face Spaces (no GitHub needed).

Usage:
  1. Create a free account at https://huggingface.co/join
  2. Create a WRITE token at https://huggingface.co/settings/tokens
  3. Run:  .venv/bin/python scripts/deploy_hf.py --token hf_xxx --space yourname/french-on-the-fly
     (or set HF_TOKEN env var and omit --token)
  4. In the Space settings, add secret GROQ_API_KEY (free key from console.groq.com).
     Optional: HF_TOKEN + FOF_BACKUP_REPO=yourname/fof-backup (private dataset)
     so the user database survives Space rebuilds.
"""
import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

INCLUDE = ["app.py", "requirements.txt", "Dockerfile", "core", "views", "content", "assets", ".streamlit"]

README_HEADER = """---
title: French on the Fly
emoji: 🇫🇷
colorFrom: blue
colorTo: red
sdk: docker
app_port: 7860
pinned: false
license: mit
short_description: Learn French with a daily AI partner - voice in, voice out
---

"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--token", default=os.environ.get("HF_TOKEN"))
    ap.add_argument("--space", required=True, help="e.g. yourname/french-on-the-fly")
    ap.add_argument("--private", action="store_true", help="make the Space private")
    args = ap.parse_args()

    if not args.token:
        sys.exit("Need a HF write token: --token hf_xxx or HF_TOKEN env var.")

    from huggingface_hub import HfApi
    api = HfApi(token=args.token)

    api.create_repo(repo_id=args.space, repo_type="space", space_sdk="docker",
                    private=args.private, exist_ok=True)

    # Space README with front-matter (HF requires it)
    body = (ROOT / "README.md").read_text(encoding="utf-8") if (ROOT / "README.md").exists() else ""
    (ROOT / ".hf_readme.md").write_text(README_HEADER + body, encoding="utf-8")
    api.upload_file(path_or_fileobj=str(ROOT / ".hf_readme.md"), path_in_repo="README.md",
                    repo_id=args.space, repo_type="space")
    (ROOT / ".hf_readme.md").unlink()

    for item in INCLUDE:
        p = ROOT / item
        if p.is_dir():
            api.upload_folder(folder_path=str(p), path_in_repo=item,
                              repo_id=args.space, repo_type="space",
                              ignore_patterns=["__pycache__", "*.pyc", "weeks/*",
                                               "secrets.toml", "*.env", ".env*"])
        elif p.exists():
            api.upload_file(path_or_fileobj=str(p), path_in_repo=item,
                            repo_id=args.space, repo_type="space")
        print(f"  uploaded {item}")

    print(f"\n✅ Deployed ! Your app: https://huggingface.co/spaces/{args.space}")
    print("➡️  Now add the GROQ_API_KEY secret in the Space settings (Settings → Variables and secrets).")


if __name__ == "__main__":
    main()
