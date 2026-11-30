import tarfile
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.deploy_dashboard_remote import REMOTE_DEPLOY_SCRIPT, RETAIN_ASSETS_SCRIPT, build_dashboard, package_dist, validate_arguments


class RemoteDeployTest(unittest.TestCase):
    def test_missing_local_data_fails_before_build_or_network_commands(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch("scripts.deploy_dashboard_remote.DASHBOARD", Path(directory)):
                with patch("scripts.deploy_dashboard_remote.subprocess.run") as command:
                    with self.assertRaisesRegex(SystemExit, "Local dashboard data is missing"):
                        build_dashboard()
                    command.assert_not_called()

    def test_keeps_only_previous_release_assets_without_overwriting_current_files(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            old = root / "dist" / "assets"
            new = root / "staging" / "dist" / "assets"
            old.mkdir(parents=True)
            new.mkdir(parents=True)
            for name in ("previous.js", "older.js", "shared.css", "app-release.json"):
                (old / name).write_text("previous", encoding="utf-8")
            (new / "shared.css").write_text("current", encoding="utf-8")
            (new / "app-release.json").write_text("current release", encoding="utf-8")
            (root / "dist" / "assets-current.txt").write_text(
                "assets/shared.css\nassets/../../secret\nassets/app-release.json\nassets/previous.js",
                encoding="utf-8",
            )
            subprocess.run(
                ["bash", "-eu", "-c", RETAIN_ASSETS_SCRIPT],
                env={"root": str(root), "staging": str(root / "staging"), "PS1": ""},
                check=True,
            )
            self.assertTrue((new / "previous.js").exists())
            self.assertFalse((new / "older.js").exists())
            self.assertEqual((new / "shared.css").read_text(), "current")
            self.assertEqual((new / "app-release.json").read_text(), "current release")

    def test_retains_assets_on_first_upgrade_from_legacy_dist(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "dist" / "assets").mkdir(parents=True)
            (root / "staging" / "dist" / "assets").mkdir(parents=True)
            (root / "dist" / "assets" / "old.js").write_text("old", encoding="utf-8")
            subprocess.run(
                ["bash", "-eu", "-c", RETAIN_ASSETS_SCRIPT],
                env={"root": str(root), "staging": str(root / "staging"), "PS1": ""},
                check=True,
            )
            self.assertTrue((root / "staging" / "dist" / "assets" / "old.js").exists())

    def test_packages_only_the_built_dist_tree(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            dist = root / "dist"
            (dist / "assets").mkdir(parents=True)
            (dist / "index.html").write_text("index", encoding="utf-8")
            (dist / "dynamic-manifest.json").write_text("{}", encoding="utf-8")
            (dist / "assets" / "app.js").write_text("app", encoding="utf-8")

            result = package_dist(dist, root / "bundle.tar.gz")

            self.assertEqual(len(result["sha256"]), 64)
            with tarfile.open(result["archive"], "r:gz") as archive:
                names = set(archive.getnames())
            self.assertIn("dist/index.html", names)
            self.assertIn("dist/dynamic-manifest.json", names)
            self.assertIn("dist/assets/app.js", names)

    def test_remote_swap_and_verified_rollback_without_network_or_docker(self):
        for mode in ("success", "rollback", "unhealthy"):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                incoming = root / ".releases/incoming-test"
                incoming.mkdir(parents=True)
                tools = root / "bin"
                tools.mkdir()
                for dist, version in ((root / "dist", "old"), (root / "build", "new")):
                    (dist / "assets").mkdir(parents=True)
                    (dist / "assets/app-release.json").write_text(version)
                    (dist / "index.html").write_text("index")
                    (dist / "dynamic-manifest.json").write_text("{}")
                    (dist / f"dynamic-tag-details-{version}.json").write_text("{}")
                archive = package_dist(root / "build", incoming / "v2ex-dashboard-dist-new.tar.gz")
                stubs = {
                    "docker": """
                        case " $* " in
                          *' ps '*) echo fake-container ;;
                          *' inspect '*) echo fake-image ;;
                          *' up '*) [ "$MODE" = success ] || [ "$DASHBOARD_IMAGE_TAG" = rollback ] ;;
                        esac""",
                    "curl": """
                        for url do :; done
                        file=${url#http://localhost/}
                        if [ "$file" = assets/app-release.json ] && [ "$MODE" = unhealthy ]; then
                          echo wrong-release
                        else
                          cat "$SITE/dist/${file:-index.html}"
                        fi""",
                    "sleep": "exit 0",
                }
                for name, script in stubs.items():
                    path = tools / name
                    path.write_text("#!/bin/sh\n" + script + "\n")
                    path.chmod(0o755)
                result = subprocess.run(
                    ["bash", "-s", "--", str(root), archive["archive"].name, "new",
                     "http://localhost/", "", "3", incoming.name],
                    input=REMOTE_DEPLOY_SCRIPT, text=True, capture_output=True, timeout=15,
                    env={"PATH": f"{tools}:/usr/bin:/bin", "SITE": str(root), "MODE": mode},
                )
                self.assertFalse(incoming.exists())
                self.assertEqual(result.returncode == 0, mode == "success", result.stderr)
                self.assertEqual((root / "dist/assets/app-release.json").read_text(), "new" if mode == "success" else "old")
                if mode != "success":
                    self.assertIn("restored and healthy" if mode == "rollback" else "could not be verified", result.stderr)

    def test_rejects_shell_metacharacters_in_remote_arguments(self):
        for host, directory in (("-bad", "/srv/dashboard"), ("example.com", "/")):
            with self.assertRaises(ValueError):
                validate_arguments(host, directory, "abc123", "")
        validate_arguments(
            "root@example.com",
            "/srv/v2ex-dashboard",
            "abc123",
            "docker-compose.override.yml",
        )
        with self.assertRaises(ValueError):
            validate_arguments(
                "root@example.com;false",
                "/srv/v2ex-dashboard",
                "abc123",
                "docker-compose.override.yml",
            )
        with self.assertRaises(ValueError):
            validate_arguments(
                "root@example.com",
                "/srv/../etc",
                "abc123",
                "docker-compose.override.yml",
            )
        with self.assertRaises(ValueError):
            validate_arguments(
                "root@example.com",
                "/srv/v2ex-dashboard",
                "abc123",
                "docker-compose.override.yml",
                "http://127.0.0.1:3090/;false",
            )


if __name__ == "__main__":
    unittest.main()
