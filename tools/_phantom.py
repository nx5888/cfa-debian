"""
_phantom.py — AI幻影生成器（蜜罐增强）

生成虚假服务/文件/凭证迷惑攻击者，诱使其暴露攻击行为。

用法:
  from _phantom import PhantomGenerator
  pg = PhantomGenerator()
  pg.deploy()    # 部署幻影
  pg.cleanup()   # 清理幻影
"""
import os, json, time, socket, threading, logging
from pathlib import Path

logger = logging.getLogger('cfa_agent.phantom')

BASE = Path(__file__).resolve().parent.parent
PHANTOM_DIR = BASE / "_cache" / "phantom"


class PhantomGenerator:
    """幻影生成器——部署虚假目标迷惑攻击者"""

    def __init__(self, alert_callback=None):
        self.alert_callback = alert_callback
        self._services = []

    def deploy(self):
        """部署所有幻影"""
        PHANTOM_DIR.mkdir(parents=True, exist_ok=True)
        self._decoys()
        logger.info(f"Phantom deployed: {PHANTOM_DIR}")

    def cleanup(self):
        """清理幻影"""
        for svc in self._services:
            try:
                svc.stop()
            except Exception:
                pass
        self._services.clear()
        import shutil
        if PHANTOM_DIR.exists():
            shutil.rmtree(PHANTOM_DIR)
        logger.info("Phantom cleaned up")

    def _decoys(self):
        """生成诱饵文件"""
        decoys = {
            "admin_backup.sql": "-- Admin DB backup 2026-06\nCREATE TABLE users (id INT, password_hash VARCHAR(64));\nINSERT INTO users VALUES (1, '5e884898da28047151d0e56f8dc62927');",
            "vpn_config.ovpn": "client\ndev tun\nproto udp\nremote vpn.corp.internal 1194\nauth-user-pass /etc/openvpn/auth.txt",
            "aws_credentials.json": '{"access_key_id": "AKIAFAKEABCDEFGH1234", "secret_access_key": "wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY"}',
            "deploy_key": "-----BEGIN RSA PRIVATE KEY-----\nMIIEpAIBAAKCAQEA1BRXFAKEKEYAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA\n-----END RSA PRIVATE KEY-----",
        }
        for name, content in decoys.items():
            path = PHANTOM_DIR / name
            path.write_text(content, encoding="utf-8")
            logger.debug(f"Decoy created: {name}")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    pg = PhantomGenerator()
    pg.deploy()
    print(f"Phantom deployed to {PHANTOM_DIR}")
    for f in PHANTOM_DIR.iterdir():
        print(f"  {f.name} ({f.stat().st_size}B)")
