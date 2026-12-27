import json
import os
import tempfile
import threading
import unittest
import urllib.request
from unittest.mock import patch
from test_baidu_backup_lookup import helper


class CloudWriteTests(unittest.TestCase):
    def test_upload_rechecks_version(self):
        with helper.HelperServer(("127.0.0.1", 0), helper.Handler) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                with (patch.object(helper, "baidu_token", return_value=("dummy", None)),
                      patch.object(helper, "baidu_find_cloud_backup", return_value=("/test", 101)),
                      patch.object(helper, "baidu_upload", return_value=102) as upload):
                    for expected in (100, None, 101):
                        body = json.dumps(dict(uid="123456789", expectedMtime=expected, content="{}")).encode()
                        with urllib.request.urlopen(f"http://127.0.0.1:{server.server_port}/baidu/push", data=body, timeout=5) as response:
                            self.assertEqual(json.load(response)["ok"], expected == 101)
                    upload.assert_called_once()
            finally:
                server.shutdown()
                thread.join()

    @unittest.skipUnless(os.name == "nt", "Windows DPAPI")
    def test_windows_oauth_storage(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "oauth.json")
            with patch.object(helper, "CRED_STORE", path):
                sample = {"access_token":"fake-value", "refresh_token":"fake-refresh"}
                helper.baidu_save_cred(sample)
                self.assertEqual(helper.baidu_cred(), sample)
                with open(path, encoding="utf8") as f:
                    self.assertNotIn("fake-value", f.read())
