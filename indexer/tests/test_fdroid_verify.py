import shutil
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path

from orion_indexer.providers.fdroid_verify import VerifyError, signed_entry


def run(*command):
    return subprocess.run(command, check=True, capture_output=True, text=True).stdout


@unittest.skipUnless(shutil.which("jarsigner") and shutil.which("keytool"), "needs a JDK")
class VerifyTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        self.jar, store = root / "entry.jar", str(root / "keys.p12")
        with zipfile.ZipFile(self.jar, "w") as z:
            z.writestr("entry.json", '{"index": 1}')
        self.unsigned = self.jar.read_bytes()
        run("keytool", "-genkeypair", "-keystore", store, "-storepass", "secret1", "-alias", "a",
            "-keyalg", "RSA", "-keysize", "2048", "-dname", "CN=test")
        run("jarsigner", "-keystore", store, "-storepass", "secret1", str(self.jar), "a")
        pem = run("keytool", "-J-Duser.language=en", "-list", "-v", "-keystore", store, "-storepass", "secret1")
        self.fingerprint = pem.split("SHA256:")[1].split()[0].replace(":", "")

    def test_accepts_pinned_signature(self):
        self.assertEqual(signed_entry(self.jar, self.fingerprint), {"index": 1})

    def test_rejects_other_certificate(self):
        with self.assertRaises(VerifyError):
            signed_entry(self.jar, "0" * 64)

    def test_rejects_unsigned(self):
        self.jar.write_bytes(self.unsigned)
        with self.assertRaises(VerifyError):
            signed_entry(self.jar, self.fingerprint)

    def test_rejects_tampered_content(self):
        with zipfile.ZipFile(self.jar) as z:
            files = {n: z.read(n) for n in z.namelist()}
        files["entry.json"] = b'{"index": 2}'
        with zipfile.ZipFile(self.jar, "w") as z:
            for n, data in files.items():
                z.writestr(n, data)
        with self.assertRaises(VerifyError):
            signed_entry(self.jar, self.fingerprint)


if __name__ == "__main__":
    unittest.main()
