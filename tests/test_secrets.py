import unittest

from norma.secrets import SecretGuard

import scratch


def guard_for(env_files=None, environ=None):
    root = scratch.folder()
    for rel, text in (env_files or {}).items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
    return SecretGuard(root, environ=environ or {}), root


class TokenPatterns(unittest.TestCase):
    def setUp(self):
        self.g, _ = guard_for()

    def flagged(self, text):
        return bool(self.g.findings(text))

    def test_provider_tokens_are_flagged(self):
        for t in [
            "sk-ant-api03-" + "a1B2c3D4e5F6g7H8i9J0k1L2m3N4o5P6",
            "ghp_" + "A" * 10 + "b" * 10 + "1234567890XY",
            "github_pat_" + "11ABCDEFG0123456789_abcdefghijklmnop",
            "AKIA" + "ABCDEFGHIJKLMNOP",
            "xoxb-" + "1234567890-abcdefghij",
            "-----BEGIN RSA " + "PRIVATE KEY-----",
            "eyJhbGciOiJIUzI1NiJ9" + ".eyJzdWIiOiIxMjM0NTY3ODkwIn0" + ".dozjgNryP4J3jVmNHl0w5N_XgL0n3I9PlFUP0THsR8U",
            "AIza" + "SyA1234567890abcdefghijklmnopqrstu",
            "sk_live_" + "abcdefghijklmnop12345678",
        ]:
            with self.subTest(t=t[:12]):
                self.assertTrue(self.flagged("use " + t + " here"))

    def test_credentials_in_urls_and_bearer(self):
        self.assertTrue(self.flagged("postgres://admin:" + "hunter2pass" + "@db.example.com/app"))
        self.assertTrue(self.flagged("curl -H 'Authorization: Bear" + "er abcdefghijklmnopqrstuvwxyz012345'"))

    def test_secret_assignments_and_flags(self):
        self.assertTrue(self.flagged("set API_KEY=abc123def456"))
        self.assertTrue(self.flagged('DB_PASSWORD: "s3cretValue"'))
        self.assertTrue(self.flagged("mysql --password=correcthorse"))
        self.assertTrue(self.flagged("login --token abcdef123456"))

    def test_placeholders_and_names_are_fine(self):
        for t in [
            "Read the key from the STAGING_API_KEY environment variable",
            "export API_KEY=$API_KEY",
            "API_KEY=${API_KEY}",
            "API_KEY=<your-key>",
            "API_KEY=xxxxxxxx",
            "Use pnpm, never npm, because CI only has pnpm",
            "Put new services in src/services/payments/handlers/refund-handler.ts",
            "Run tests with `pnpm test:unit --filter @acme/api-gateway-service`",
            "commit 3f2a9c1b7d4e",
        ]:
            with self.subTest(t=t):
                self.assertFalse(self.flagged(t), self.g.findings(t))

    def test_high_entropy_strings(self):
        self.assertTrue(self.flagged("the value is Zx9Qw2Lm8Np4Rt6Vb1Kc3Hd5Jf7Gs0Ty"))
        self.assertTrue(self.flagged("d41d8cd98f00b204e9800998ecf8427ed41d8cd9"))  # 40 hex

    def test_a_path_is_judged_by_its_long_segments(self):
        # macOS's per-user temp folder: a lowercase-and-digits segment next to the capital T folder is no secret
        self.assertFalse(self.flagged("/private/var/folders/q2/p1t6rgxj5fj32g1dc7dmd49r0000gn/T/repo/notes.md"))
        self.assertTrue(self.flagged("/srv/keys/Zx9Qw2Lm8Np4Rt6Vb1Kc3Hd5Jf7Gs0Ty/config"))


class KnownValues(unittest.TestCase):
    def test_values_from_env_files_are_flagged_even_if_innocent_looking(self):
        g, _ = guard_for({".env": "DB_PASS=tulip-garden\nPORT=3000\n# c\n",
                          "apps/web/.env.local": "export WEB_SECRET='morning-dew'\n"})
        self.assertTrue(g.findings("connect with tulip-garden"))
        self.assertTrue(g.findings("value morning-dew here"))
        self.assertFalse(g.findings("port 3000"))  # too short to be a credential

    def test_example_env_files_are_not_sources(self):
        g, _ = guard_for({".env.example": "DB_PASS=changeme-please\n"})
        self.assertFalse(g.findings("changeme-please"))

    def test_secret_named_environment_variables(self):
        g, _ = guard_for(environ={"MY_SERVICE_TOKEN": "plain-words-value", "HOME": "/home/x"})
        self.assertTrue(g.findings("token is plain-words-value"))
        self.assertFalse(g.findings("/home/x"))

    def test_findings_never_contain_the_value(self):
        g, _ = guard_for({".env": "DB_PASS=tulip-garden\n"})
        for f in g.findings("x tulip-garden y"):
            self.assertNotIn("tulip", f)


if __name__ == "__main__":
    unittest.main()
