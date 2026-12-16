import builtins
import importlib.util
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch


MODULE_PATH = Path(__file__).resolve().parents[1] / "genshin-helper.py"
SPEC = importlib.util.spec_from_file_location("genshin_helper_gacha", MODULE_PATH)
helper = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(helper)


URL = (
    "https://hk4e-api.mihoyo.com/gacha_info/api/getGachaLog"
    "?authkey=test-token"
)


class GachaCacheReadTests(unittest.TestCase):
    def test_skips_inaccessible_newest_cache_and_uses_older_readable_url(self):
        with tempfile.TemporaryDirectory() as directory:
            old_path = Path(directory) / "old" / "data_2"
            new_path = Path(directory) / "new" / "data_2"
            old_path.parent.mkdir()
            new_path.parent.mkdir()
            old_path.write_text(URL, encoding="utf-8")
            new_path.write_text("newest but locked", encoding="utf-8")
            old_time = 1_000_000_000
            new_time = old_time + 10
            os.utime(old_path, (old_time, old_time))
            os.utime(new_path, (new_time, new_time))
            real_open = builtins.open

            def open_cache(path, *args, **kwargs):
                if Path(path) == new_path:
                    raise PermissionError(13, "Permission denied", str(path))
                return real_open(path, *args, **kwargs)

            with (
                patch.object(helper, "gacha_cache_base", return_value=directory),
                patch("builtins.open", side_effect=open_cache),
            ):
                url, error = helper.gacha_find_url()

            self.assertEqual(url, URL)
            self.assertIsNone(error)

    def test_reports_actionable_error_when_all_cache_files_are_denied(self):
        with tempfile.TemporaryDirectory() as directory:
            cache_path = Path(directory) / "data_2"
            cache_path.write_text("cache", encoding="utf-8")

            def deny_open(path, *args, **kwargs):
                raise PermissionError(13, "Permission denied", str(path))

            with (
                patch.object(helper, "gacha_cache_base", return_value=directory),
                patch("builtins.open", side_effect=deny_open),
            ):
                url, error = helper.gacha_find_url()

            self.assertIsNone(url)
            self.assertIn("Windows 拒绝读取", error)
            self.assertIn("退出原神和 HoYoPlay", error)
            self.assertIn(str(cache_path), error)

    def test_searches_older_readable_files_when_newer_file_has_no_url(self):
        with tempfile.TemporaryDirectory() as directory:
            older = Path(directory) / "older" / "data_2"
            newer = Path(directory) / "newer" / "data_2"
            older.parent.mkdir()
            newer.parent.mkdir()
            older.write_text(URL, encoding="utf-8")
            newer.write_text("no gacha url here", encoding="utf-8")
            os.utime(older, (1_000_000_000, 1_000_000_000))
            os.utime(newer, (1_000_000_010, 1_000_000_010))

            with patch.object(helper, "gacha_cache_base", return_value=directory):
                url, error = helper.gacha_find_url()

            self.assertEqual(url, URL)
            self.assertIsNone(error)


if __name__ == "__main__":
    unittest.main()
