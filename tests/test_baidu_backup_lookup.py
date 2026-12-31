import importlib.util
from pathlib import Path
import threading
import urllib.request
import urllib.error
import unittest
from unittest.mock import patch


MODULE_PATH = Path(__file__).resolve().parents[1] / "genshin-helper.py"
SPEC = importlib.util.spec_from_file_location("genshin_helper", MODULE_PATH)
helper = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(helper)


class BaiduBackupLookupTests(unittest.TestCase):
    def test_returns_backup_found_by_direct_lookup(self):
        result = {
            "errno": 0,
            "info": [{"path": "/apps/roster/backup.json", "server_mtime": 123}],
        }
        with patch.object(helper, "baidu_api_get", return_value=result) as api_get:
            self.assertEqual(
                helper.baidu_find_cloud_backup("token", "123456789"),
                ("/apps/roster/backup.json", 123),
            )
        api_get.assert_called_once()

    def test_returns_missing_only_after_successful_directory_scan(self):
        with (
            patch.object(helper, "baidu_api_get", side_effect=[
                {"errno": 0, "info": []},
                {"errno": 0, "list": []},
            ]),
            patch.object(helper, "baidu_app_dirs", return_value=["/apps/roster"]),
        ):
            self.assertEqual(
                helper.baidu_find_cloud_backup("token", "123456789"),
                (None, None),
            )

    def test_directory_request_exception_does_not_report_missing(self):
        with (
            patch.object(helper, "baidu_api_get", side_effect=[
                {"errno": 0, "info": []},
                RuntimeError("temporary network failure"),
            ]),
            patch.object(helper, "baidu_app_dirs", return_value=["/apps/roster"]),
        ):
            with self.assertRaisesRegex(RuntimeError, "无法确认百度云备份是否存在"):
                helper.baidu_find_cloud_backup("token", "123456789")

    def test_directory_api_error_does_not_report_missing(self):
        with (
            patch.object(helper, "baidu_api_get", side_effect=[
                {"errno": 0, "info": []},
                {"errno": -1},
            ]),
            patch.object(helper, "baidu_app_dirs", return_value=["/apps/roster"]),
        ):
            with self.assertRaisesRegex(RuntimeError, "errno=-1"):
                helper.baidu_find_cloud_backup("token", "123456789")

    def test_app_directory_lookup_exception_does_not_report_missing(self):
        with (
            patch.object(helper, "baidu_api_get", return_value={"errno": 0, "info": []}),
            patch.object(helper, "baidu_app_dirs", side_effect=RuntimeError("unauthorized")),
        ):
            with self.assertRaisesRegex(RuntimeError, "unauthorized"):
                helper.baidu_find_cloud_backup("token", "123456789")

    def test_retired_wish_import_route_returns_404(self):
        server = helper.HelperServer(("127.0.0.1", 0), helper.Handler)
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        try:
            url = f"http://127.0.0.1:{server.server_address[1]}/gacha/import"
            request = urllib.request.Request(url, data=b"{}", method="POST")
            with self.assertRaises(urllib.error.HTTPError) as error:
                urllib.request.urlopen(request, timeout=5)
            self.assertEqual(error.exception.code, 404)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)

    def test_backup_format_script_is_served_by_local_helper(self):
        server = helper.HelperServer(("127.0.0.1", 0), helper.Handler)
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        try:
            for path, marker in (
                ("backup-format.js", "createBackupEnvelope"),
                ("sync-policy.js", "decideCloudSync"),
                ("allocation-search.js", "estimateSearchStates"),
            ):
                url = f"http://127.0.0.1:{server.server_address[1]}/{path}"
                with urllib.request.urlopen(url, timeout=5) as response:
                    body = response.read().decode("utf-8")
                self.assertEqual(response.status, 200)
                self.assertIn(marker, body)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)


if __name__ == "__main__":
    unittest.main()

