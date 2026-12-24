import contextlib
import io
import os
import sys
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import review  # noqa: E402

DIFF = """diff --git a/src/app.ts b/src/app.ts
index 1..2 100644
--- a/src/app.ts
+++ b/src/app.ts
@@ -1 +1 @@
-a
+b
diff --git a/package-lock.json b/package-lock.json
index 1..2 100644
--- a/package-lock.json
+++ b/package-lock.json
@@ -1 +1 @@
-x
+y
diff --git a/web/dist/main.js b/web/dist/main.js
--- a/web/dist/main.js
+++ b/web/dist/main.js
@@ -1 +1 @@
-x
+y
"""


class SplitDiffTest(unittest.TestCase):
    def test_splits_by_file(self):
        paths = [p for p, _ in review.split_diff(DIFF)]
        self.assertEqual(paths, ["src/app.ts", "package-lock.json", "web/dist/main.js"])

    def test_japanese_file_names_are_readable(self):
        # GitHub は、日本語のファイル名を引用符と8進数で返す
        name = "".join(f"\\{b:03o}" for b in "日本語".encode())
        diff = (
            f'diff --git "a/docs/{name}.md" "b/docs/{name}.md"\n--- "a/docs/{name}.md"\n+++ "b/docs/{name}.md"\n'
            '@@ -1 +1 @@\n-a\n+print("\\346")\n'
            f'diff --git "a/dist/{name}.js" "b/dist/{name}.js"\n@@ -1 +1 @@\n-x\n+y\n'
        )
        kept, skipped = review.build_diff(diff, 100_000)
        self.assertIn("+++ b/docs/日本語.md\n", kept)
        self.assertIn('+print("\\346")\n', kept)  # 差分の中身は変えない
        self.assertEqual(skipped, ["dist/日本語.js（除外の対象）"])


class ExcludedTest(unittest.TestCase):
    def test_lockfile_and_dist_are_excluded(self):
        self.assertTrue(review.excluded("package-lock.json"))
        self.assertTrue(review.excluded("web/dist/main.js"))
        self.assertTrue(review.excluded("assets/logo.png"))

    def test_source_is_kept(self):
        self.assertFalse(review.excluded("src/app.ts"))
        self.assertFalse(review.excluded("src/distance.ts"))


class BuildDiffTest(unittest.TestCase):
    def test_excluded_files_are_listed(self):
        diff, skipped = review.build_diff(DIFF, 100_000)
        self.assertIn("src/app.ts", diff)
        self.assertNotIn("package-lock.json", diff)
        self.assertEqual(len(skipped), 2)

    def test_over_limit_files_are_listed(self):
        big = "diff --git a/a.py b/a.py\n" + "+x\n" * 5000
        # 余りが多ければ途中まで入れ、少なければ丸ごと外す
        diff, skipped = review.build_diff(DIFF + big, 3_000)
        self.assertIn("ここから先を切った", diff)
        self.assertLessEqual(len(diff), 3_100)
        self.assertIn("a.py（途中から）", skipped)
        diff, skipped = review.build_diff(DIFF + big, 500)
        self.assertNotIn("a/a.py", diff)
        self.assertIn("a.py（差分の上限を超えたため）", skipped)


class RequestFailedTest(unittest.TestCase):
    def test_keeps_status(self):
        error = urllib.error.HTTPError("https://example.invalid", 406, "Not Acceptable", {}, io.BytesIO(b"too_large"))
        with mock.patch.object(review.urllib.request, "urlopen", side_effect=error):
            with self.assertRaises(review.RequestFailed) as caught:
                review.request("GET", "https://example.invalid", {})
        self.assertEqual(caught.exception.status, 406)
        # 捕まえなければ、これまでどおり SystemExit として止まる
        self.assertIsInstance(caught.exception, SystemExit)


class ResponseEncodingTest(unittest.TestCase):
    def test_diff_with_non_utf8_file_is_read(self):
        response = mock.MagicMock()
        response.__enter__.return_value = response
        response.headers = {"Content-Type": "application/vnd.github.diff; charset=utf-8"}
        response.read.return_value = "+名前,住所\n".encode("shift_jis") + "+次の行\n".encode()
        with mock.patch.object(review.urllib.request, "urlopen", return_value=response):
            text = review.request("GET", "https://example.invalid", {})
        self.assertIn("+次の行\n", text)


class TooLargeDiffTest(unittest.TestCase):
    """差分の取得が 406 のときは、レビューせずにその旨をサマリーに書いて 0 で終える。"""

    def run_main(self, diff_status: int):
        calls = []

        def fake_request(method, url, headers, body=None, retries=3):
            calls.append((method, headers.get("Accept")))
            if headers.get("Accept") == "application/vnd.github.diff":
                raise review.RequestFailed(f"{method} {url} が失敗した（HTTP {diff_status}）", diff_status)
            return {"title": "t", "body": "", "base": {"ref": "main"}, "head": {"sha": "abc"}}

        with tempfile.TemporaryDirectory() as tmp:
            summary = Path(tmp) / "summary.md"
            env = {"GITHUB_TOKEN": "x", "REPO": "o/r", "PR_NUMBER": "1", "GITHUB_STEP_SUMMARY": str(summary), "TARGET_DIR": tmp}
            with mock.patch.dict(os.environ, env), mock.patch.object(review, "request", side_effect=fake_request), \
                    mock.patch.object(sys, "argv", ["review.py"]), contextlib.redirect_stdout(io.StringIO()), \
                    contextlib.redirect_stderr(io.StringIO()):
                code = review.main()
            text = summary.read_text() if summary.exists() else ""
        return code, text, calls

    def test_406_writes_summary_and_exits_0(self):
        code, text, calls = self.run_main(406)
        self.assertEqual(code, 0)
        self.assertIn("差分が大きすぎて", text)
        self.assertNotIn("POST", [method for method, _ in calls])

    def test_other_errors_still_fail(self):
        with self.assertRaises(SystemExit):
            self.run_main(404)


if __name__ == "__main__":
    unittest.main()
