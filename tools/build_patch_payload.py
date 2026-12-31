#!/usr/bin/env python3
import hashlib, json, os, pathlib, re, shutil, sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
CATALOG = ROOT / "patches" / "catalog.json"
OUT = ROOT / "deploy" / "patches"
REPO = os.environ.get("PATCH_DISTRIBUTION_REPO", "").strip()
BRANCH = os.environ.get("PATCH_DISTRIBUTION_BRANCH", "main").strip() or "main"

if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", REPO):
    raise SystemExit("PATCH_DISTRIBUTION_REPO must be owner/repository")
if not re.fullmatch(r"[A-Za-z0-9._/-]+", BRANCH) or ".." in BRANCH:
    raise SystemExit("Invalid PATCH_DISTRIBUTION_BRANCH")

data = json.loads(CATALOG.read_text(encoding="utf-8"))
if data.get("schemaVersion") != 1 or not isinstance(data.get("patches"), list):
    raise SystemExit("Invalid catalog schema")

seen = set()
active = []
if OUT.exists():
    shutil.rmtree(OUT)
(OUT / "files").mkdir(parents=True, exist_ok=True)

for item in data["patches"]:
    for key in ("id", "name", "category", "file", "version", "enabled"):
        if key not in item:
            raise SystemExit(f"Patch entry missing {key}: {item}")
    pid = item["id"]
    try:
        import uuid
        uuid.UUID(pid)
    except Exception:
        raise SystemExit(f"Patch id must be a UUID: {pid}")
    if pid in seen:
        raise SystemExit(f"Duplicate patch id: {pid}")
    seen.add(pid)
    if item["category"] not in {"aim", "mod", "location"}:
        raise SystemExit(f"Invalid category for {pid}: {item['category']}")
    if not isinstance(item["enabled"], bool):
        raise SystemExit(f"enabled must be boolean for {pid}")
    rel = pathlib.PurePosixPath(item["file"])
    if rel.is_absolute() or ".." in rel.parts or rel.suffix.lower() not in {".3105", ".3106"}:
        raise SystemExit(f"Unsafe or unsupported patch path: {item['file']}")
    source = (ROOT / "patches" / "files" / pathlib.Path(*rel.parts)).resolve()
    files_root = (ROOT / "patches" / "files").resolve()
    if files_root not in source.parents or not source.is_file():
        raise SystemExit(f"Patch file missing/outside storage: {item['file']}")
    raw = source.read_bytes()
    if not raw.startswith(b"3105PATCH\0"):
        raise SystemExit(f"Not a supported HAMD package (3105PATCH magic missing): {item['file']}")
    digest = hashlib.sha256(raw).hexdigest()
    target = rel.suffix[1:]
    public_path = "patches/files/" + rel.as_posix()
    download = f"https://raw.githubusercontent.com/{REPO}/{BRANCH}/{public_path}"
    if item["enabled"]:
        active.append({
            "id": pid,
            "name": str(item["name"]).strip(),
            "target": target,
            "category": item["category"],
            "sha256": digest,
            "download": download
        })
        destination = OUT / "files" / pathlib.Path(*rel.parts)
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, destination)

payload = {"ok": True, "patches": active}
(ROOT / "payload.json").write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
print(f"Validated {len(seen)} entries; publishing {len(active)} enabled patches.")
