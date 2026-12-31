"""Build-time TiDB Cloud settings. Do not put real credentials in Git."""
ENABLED = True
HOST = "gateway01.ap-northeast-1.prod.aws.tidbcloud.com"
PORT = 4000
USER = "PiuSHSgeYj6dgnb.a.dokaan_report"
PASSWORD = "123"  # Injected from GitHub Actions secret TIDB_PASSWORD during release builds.
DATABASE = "dokaan"
SSL_CA = "isrgrootx1.pem"  # Uses the operating system CA store with hostname verification.
