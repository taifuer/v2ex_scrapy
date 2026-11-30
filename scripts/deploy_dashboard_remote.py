#!/usr/bin/env python3
import argparse
import hashlib
import json
import re
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DASHBOARD = ROOT / "analysis" / "v2ex-analysis"
DIST = DASHBOARD / "dist"
ARTIFACT_DIR = ROOT / "dist" / "dashboard-deploy"
REMOTE_RE = re.compile(r"^(?:[A-Za-z0-9_][A-Za-z0-9._-]*@)?[A-Za-z0-9][A-Za-z0-9._-]*$")
REMOTE_PATH_RE = re.compile(r"^/[A-Za-z0-9._/-]+$")
VERSION_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")
HEALTH_URL_RE = re.compile(
    r"^https?://(?:127\.0\.0\.1|localhost)(?::[0-9]{1,5})?/[A-Za-z0-9._~/-]*$"
)

RETAIN_ASSETS_SCRIPT = r"""
retain_asset() {
  local name="$1"
  [[ "$name" =~ ^assets/[A-Za-z0-9_.-]+$ ]] || return 0
  [[ "$name" != assets/app-release.json ]] || return 0
  [[ -f "$root/dist/$name" && ! -L "$root/dist/$name" ]] || return 0
  [[ ! -e "$staging/dist/$name" ]] || return 0
  cp -- "$root/dist/$name" "$staging/dist/$name"
}

if [[ -f "$root/dist/assets-current.txt" ]]; then
  while IFS= read -r asset || [[ -n "$asset" ]]; do retain_asset "$asset"; done < "$root/dist/assets-current.txt"
elif [[ -d "$root/dist/assets" ]]; then
  while IFS= read -r asset; do
    retain_asset "assets/$asset"
  done < <(find "$root/dist/assets" -maxdepth 1 -type f -printf '%f\n')
fi
"""

REMOTE_DEPLOY_SCRIPT = r"""
set -euo pipefail

root="$1"
bundle="$2"
version="$3"
health_url="$4"
override="$5"
keep_releases="$6"
release_dir="$root/.releases"
incoming="$release_dir/$7"
archive="$release_dir/$bundle"
sidecar="$archive.sha256"
staging="$release_dir/staging-$version-$$"
backup="$root/.dist-previous"

mkdir -p "$release_dir"
cleanup_upload() {
  rm -f -- "$incoming/$bundle" "$incoming/$bundle.sha256"
  rmdir -- "$incoming" 2>/dev/null || true
}
trap cleanup_upload EXIT
exec 9>"$root/.deploy.lock"
flock -n 9 || { echo "Another dashboard deployment is running." >&2; exit 1; }

cd "$incoming"
sha256sum -c "$(basename "$sidecar")"
mv -- "$bundle" "$bundle.sha256" "$release_dir/"
cd "$release_dir"
rm -rf "$staging"
mkdir -p "$staging"
tar --no-same-owner -xzf "$archive" -C "$staging"
test -f "$staging/dist/index.html"
test -f "$staging/dist/dynamic-manifest.json"
test -d "$staging/dist/assets"

""" + RETAIN_ASSETS_SCRIPT + r"""

cd "$root"
compose=(docker compose -f docker-compose.yml)
if [[ -n "$override" ]]; then
  test -f "$override"
  compose+=(-f "$override")
fi

previous_container="$("${compose[@]}" ps -a -q dashboard 2>/dev/null || true)"
previous_image=""
if [[ -n "$previous_container" ]]; then
  previous_image="$(docker inspect --format '{{.Image}}' "$previous_container" 2>/dev/null || true)"
  if [[ -n "$previous_image" ]]; then
    docker image tag "$previous_image" v2ex-dashboard:rollback
  fi
fi

dashboard_ready() {
  local detail release
  detail="$(find "$root/dist" -maxdepth 1 -type f -name 'dynamic-tag-details-*.json' -printf '%f\n' -quit)"
  release="$(<"$root/dist/assets/app-release.json")" || return 1
  [[ -n "$release" ]] && curl --fail --silent --max-time 3 "$health_url" >/dev/null \
    && curl --fail --silent --max-time 3 "${health_url%/}/dynamic-manifest.json" >/dev/null \
    && [[ "$(curl --fail --silent --max-time 3 "${health_url%/}/assets/app-release.json")" == "$release" ]] \
    && { [[ -z "$detail" ]] || curl --fail --silent --max-time 3 "${health_url%/}/$detail" >/dev/null; } \
    && { [[ ! -f "$root/.deploy/baidu-analytics.js" ]] || curl --fail --silent --max-time 3 "${health_url%/}/baidu-analytics.js" >/dev/null; }
}

wait_ready() {
  local attempt
  for ((attempt=0; attempt<$1; attempt++)); do
    if dashboard_ready; then return 0; fi
    sleep 1
  done
  return 1
}

replaced=false
rollback() {
  status=$?
  trap - ERR
  set +e
  if [[ "$replaced" == true && -d "$backup" ]]; then
    rm -rf "$root/dist"
    mv "$backup" "$root/dist"
  fi
  if [[ -n "$previous_image" ]]; then
    if DASHBOARD_IMAGE_TAG=rollback "${compose[@]}" up -d --force-recreate --no-build dashboard && wait_ready 20; then
      echo "Previous dashboard release restored and healthy." >&2
    else
      echo "Rollback could not be verified. Check the dashboard service." >&2
    fi
  else
    echo "Dashboard deployment failed; no prior image available for rollback." >&2
  fi
  rm -rf "$staging"
  exit "$status"
}
trap rollback ERR

rm -rf "$backup"
if [[ -d "$root/dist" ]]; then
  mv "$root/dist" "$backup"
  replaced=true
fi
mv "$staging/dist" "$root/dist"
rmdir "$staging"

DASHBOARD_IMAGE_TAG="$version" "${compose[@]}" build dashboard
DASHBOARD_IMAGE_TAG="$version" "${compose[@]}" up -d --force-recreate dashboard

wait_ready 40

rm -rf "$backup"
trap - ERR

while IFS= read -r tag; do
  case "$tag" in
    "$version"|rollback|latest|"<none>") ;;
    *) docker image rm "v2ex-dashboard:$tag" >/dev/null 2>&1 || true ;;
  esac
done < <(docker images v2ex-dashboard --format '{{.Tag}}' | sort -u)

mapfile -t archives < <(ls -1t "$release_dir"/v2ex-dashboard-dist-*.tar.gz 2>/dev/null || true)
if (( ${#archives[@]} > keep_releases )); then
  for old in "${archives[@]:keep_releases}"; do
    rm -f "$old" "$old.sha256"
  done
fi

container_id="$("${compose[@]}" ps -q dashboard)"
image_id="$(docker inspect --format '{{.Image}}' "$container_id")"
printf 'Dashboard ready: %s\nVersion: %s\nContainer: %s\nImage: %s\n' \
  "$health_url" "$version" "$container_id" "$image_id"
"""


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def validate_arguments(
    remote: str,
    remote_dir: str,
    version: str,
    override: str,
    health_url: str = "http://127.0.0.1:3090/",
) -> None:
    if not REMOTE_RE.fullmatch(remote):
        raise ValueError("remote must use host or user@host without shell characters")
    if not REMOTE_PATH_RE.fullmatch(remote_dir) or not Path(remote_dir).name or ".." in Path(remote_dir).parts:
        raise ValueError("remote directory must be a simple absolute path")
    if not VERSION_RE.fullmatch(version):
        raise ValueError("version is not a valid Docker tag component")
    if not HEALTH_URL_RE.fullmatch(health_url):
        raise ValueError("health URL must use local HTTP(S) without shell characters")
    if override and (
        Path(override).is_absolute()
        or ".." in Path(override).parts
        or not re.fullmatch(r"[A-Za-z0-9._/-]+", override)
    ):
        raise ValueError("compose override must be a simple relative path")


def build_dashboard() -> None:
    manifest = DASHBOARD / "public" / "dynamic-manifest.json"
    if not manifest.exists():
        raise SystemExit(
            "Local dashboard data is missing. Run .venv/bin/python "
            "analysis/build_analytics.py --if-changed, or restore a verified local "
            "archive with scripts/install_dashboard_data.py. Data is not distributed via GitHub Releases."
        )
    installed_lock = DASHBOARD / "node_modules" / ".package-lock.json"
    if not installed_lock.is_file() or (DASHBOARD / "package-lock.json").stat().st_mtime_ns > installed_lock.stat().st_mtime_ns:
        subprocess.run(["npm", "ci"], cwd=DASHBOARD, check=True)
    subprocess.run(["npm", "run", "build"], cwd=DASHBOARD, check=True)
    subprocess.run(["npm", "run", "test:budget"], cwd=DASHBOARD, check=True)


def package_dist(dist: Path, output: Path) -> dict:
    required = (dist / "index.html", dist / "dynamic-manifest.json", dist / "assets")
    if not all(path.exists() for path in required):
        raise ValueError("dashboard dist is incomplete")
    if json.loads((dist / "dynamic-manifest.json").read_text()).get("dataset_kind") == "synthetic":
        raise ValueError("Synthetic fixture data must not be deployed")
    output.parent.mkdir(parents=True, exist_ok=True)
    with tarfile.open(output, "w:gz", compresslevel=6) as archive:
        archive.add(dist, arcname="dist")
    digest = sha256(output)
    sidecar = output.with_suffix(f"{output.suffix}.sha256")
    sidecar.write_text(f"{digest}  {output.name}\n", encoding="ascii")
    return {
        "archive": output,
        "sidecar": sidecar,
        "sha256": digest,
        "bytes": output.stat().st_size,
    }


def git_version() -> str:
    return subprocess.run(
        ["git", "rev-parse", "--short=12", "HEAD"],
        cwd=ROOT,
        check=True,
        text=True,
        capture_output=True,
    ).stdout.strip()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--remote", required=True, help="SSH host or user@host")
    parser.add_argument("--port", type=int, default=22)
    parser.add_argument("--remote-dir", required=True)
    parser.add_argument("--version")
    parser.add_argument("--health-url", default="http://127.0.0.1:3090/")
    parser.add_argument("--compose-override", default="docker-compose.override.yml")
    parser.add_argument("--keep-releases", type=int, default=3)
    parser.add_argument("--skip-build", action="store_true")
    args = parser.parse_args()

    version = args.version or git_version()
    if not 1 <= args.port <= 65535:
        parser.error("--port must be between 1 and 65535")
    if args.keep_releases < 1:
        parser.error("--keep-releases must be positive")
    try:
        validate_arguments(
            args.remote,
            args.remote_dir,
            version,
            args.compose_override,
            args.health_url,
        )
    except ValueError as exc:
        parser.error(str(exc))

    if not args.skip_build:
        build_dashboard()
    else:
        subprocess.run(["npm", "run", "test:budget"], cwd=DASHBOARD, check=True)
    subprocess.run([
        sys.executable, str(ROOT / "scripts/verify_dashboard_release.py"),
        "--dist", str(DIST),
    ], check=True)
    ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="incoming-", dir=ARTIFACT_DIR) as upload:
        upload_dist(args, version, Path(upload))


def upload_dist(args, version: str, upload: Path):
    bundle = upload / f"v2ex-dashboard-dist-{version}.tar.gz"
    packaged = package_dist(DIST, bundle)
    print(
        f"Packaged dist: {packaged['bytes']:,} bytes, "
        f"SHA-256 {packaged['sha256']}"
    )

    release_dir = f"{args.remote_dir}/.releases"
    incoming = f"{release_dir}/{upload.name}"
    subprocess.run(
        ["ssh", "-p", str(args.port), args.remote, "mkdir", "-p", incoming],
        check=True,
    )
    subprocess.run(
        [
            "scp",
            "-P",
            str(args.port),
            str(packaged["archive"]),
            str(packaged["sidecar"]),
            f"{args.remote}:{incoming}/",
        ],
        check=True,
    )
    subprocess.run(
        [
            "ssh",
            "-p",
            str(args.port),
            args.remote,
            "bash",
            "-s",
            "--",
            args.remote_dir,
            bundle.name,
            version,
            args.health_url,
            args.compose_override,
            str(args.keep_releases),
            upload.name,
        ],
        input=REMOTE_DEPLOY_SCRIPT,
        text=True,
        check=True,
    )


if __name__ == "__main__":
    main()
