#!/usr/bin/env python3
"""
_cognitive_audit.py — 认知审计系统（Audit#006 + Audit#010）

Audit#006: 启动时胶囊完整性检查（manifest vs 实际文件系统）
Audit#010: capsule_manifest.json 版本变更热重载检测

Design:
- CapsuleAuditor: 一次性完整性检查（启动时调用）
- CapsuleHotReloader: 持续监控 manifest 变更（运行时每60s检查）
- 均通过 WriteIntent 写入审计日志
"""

import copy
import glob
import hashlib
import json
import logging
import os
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from _cognitive_interfaces import (
    CognitivePhase,
    CognitiveResult,
    CognitiveDataPayload,
)

logger = logging.getLogger(__name__)

# ============================================================
# 常量
# ============================================================

CAPSULE_DIR = Path(__file__).resolve().parent.parent / "knowledge_base" / "cognitive_capsules"
MANIFEST_FILE = CAPSULE_DIR / "capsule_manifest.json"
CAPSULE_GLOB = "认知胶囊_*.md"
SIGNATURE_EXT = ".capsule.sig"

# 热重载检查间隔（秒）
HOT_RELOAD_INTERVAL_S = 60

# ============================================================
# 数据类
# ============================================================

@dataclass
class CapsuleManifestEntry:
    """manifest 中的单个胶囊条目。"""
    id: int
    name: str
    level: str
    depends_on: List[int] = field(default_factory=list)

@dataclass
class CapsuleFileInfo:
    """文件系统上的胶囊信息。"""
    filename: str           # 如 "认知胶囊_01_宪法与身份认知.md"
    stem: str               # 不带扩展名的文件名
    full_path: str
    size_bytes: int
    modified_ts: float
    sha256: str
    has_signature: bool
    signature_valid: Optional[bool] = None  # None=未验证, True=通过, False=失败

@dataclass
class IntegrityReport:
    """完整性检查报告。"""
    timestamp: float = 0.0
    manifest_version: str = ""
    manifest_capsule_count: int = 0
    filesystem_capsule_count: int = 0
    missing_from_filesystem: List[str] = field(default_factory=list)
    """manifest 中有但文件系统缺失的胶囊名。"""
    extra_on_filesystem: List[str] = field(default_factory=list)
    """文件系统有但 manifest 中未列出的文件。"""
    signature_failures: List[str] = field(default_factory=list)
    """签名验证失败的胶囊。"""
    signature_missing: List[str] = field(default_factory=list)
    """无签名文件的胶囊。"""
    all_ok: bool = False
    """没有发现任何问题。"""
    details: str = ""

@dataclass
class ManifestDiff:
    """manifest 版本差异。"""
    old_version: str = ""
    new_version: str = ""
    old_updated: str = ""
    new_updated: str = ""
    added: List[str] = field(default_factory=list)
    removed: List[str] = field(default_factory=list)
    level_changes: List[str] = field(default_factory=list)
    dependency_changes: List[str] = field(default_factory=list)
    has_changes: bool = False


# ============================================================
# 胶囊审计器（Audit#006）
# ============================================================

class CapsuleAuditor:
    """启动时胶囊完整性检查器。

    对比 capsule_manifest.json 与文件系统实际状态，
    报告缺失/多余/签名失败的胶囊。
    """

    def __init__(self):
        self._last_report: Optional[IntegrityReport] = None

    async def run_integrity_check(
        self,
        verify_signatures: bool = True,
        capsule_signer_module=None,
    ) -> IntegrityReport:
        """执行完整性检查。

        Args:
            verify_signatures: 是否验证签名（需要 cryptography 库）
            capsule_signer_module: _capsule_signer 模块引用（可选）

        Returns:
            IntegrityReport: 检查报告
        """
        report = IntegrityReport(timestamp=time.time())

        # 1. 读取 manifest
        manifest_entries = self._load_manifest()
        if not manifest_entries:
            logger.warning("capsule_manifest.json 不存在或无法解析")
            return report

        report.manifest_version = self._read_manifest_version()
        report.manifest_capsule_count = len(manifest_entries)
        manifest_names: Set[str] = set()
        for entry in manifest_entries:
            manifest_names.add(entry.name)

        # 2. 扫描文件系统
        fs_files = self._scan_filesystem()
        report.filesystem_capsule_count = len(fs_files)

        # 构建文件名到信息的映射（去掉 "认知胶囊_NN_" 前缀匹配）
        fs_name_map: Dict[str, CapsuleFileInfo] = {}
        for finfo in fs_files:
            # 从文件名提取胶囊名称: "认知胶囊_01_宪法与身份认知.md" → "宪法与身份认知"
            name_part = self._extract_capsule_name(finfo.stem)
            if name_part:
                fs_name_map[name_part] = finfo
            else:
                # 无法提取名称的文件算作 extra
                report.extra_on_filesystem.append(finfo.filename)

        # 3. 对比：manifest 中有但文件系统缺失（支持子串匹配）
        for mname in manifest_names:
            found = False
            for fname_part in fs_name_map:
                if mname in fname_part or fname_part in mname:
                    found = True
                    break
            if not found:
                report.missing_from_filesystem.append(mname)

        # 4. 对比：文件系统有但 manifest 中未列出（支持子串匹配）
        matched_fs = set()
        for mname in manifest_names:
            for fname_part, finfo in fs_name_map.items():
                if mname in fname_part or fname_part in mname:
                    matched_fs.add(fname_part)
        for fname_part, finfo in fs_name_map.items():
            if fname_part not in matched_fs:
                report.extra_on_filesystem.append(finfo.filename)

        # 5. 签名验证
        if verify_signatures and capsule_signer_module:
            for fname_part, finfo in fs_name_map.items():
                if not finfo.has_signature:
                    report.signature_missing.append(finfo.filename)
                else:
                    try:
                        ok, msg = capsule_signer_module.verify_capsule(finfo.full_path)
                        if not ok:
                            report.signature_failures.append(
                                f"{finfo.filename}: {msg}"
                            )
                        finfo.signature_valid = ok
                    except Exception as e:
                        report.signature_failures.append(
                            f"{finfo.filename}: 验证异常 {e}"
                        )
        elif not verify_signatures:
            # 标记所有无签名的
            for finfo in fs_files:
                if not finfo.has_signature:
                    report.signature_missing.append(finfo.filename)

        # 6. 综合判断
        report.all_ok = (
            len(report.missing_from_filesystem) == 0
            and len(report.extra_on_filesystem) == 0
            and len(report.signature_failures) == 0
            and len(report.signature_missing) == 0
        )

        if report.all_ok:
            report.details = (
                f"完整: {report.filesystem_capsule_count}/{report.manifest_capsule_count} "
                f"胶囊全部就绪, 签名验证通过"
            )
        else:
            issues = []
            if report.missing_from_filesystem:
                issues.append(f"缺失{len(report.missing_from_filesystem)}")
            if report.extra_on_filesystem:
                issues.append(f"多余{len(report.extra_on_filesystem)}")
            if report.signature_failures:
                issues.append(f"签名失败{len(report.signature_failures)}")
            if report.signature_missing:
                issues.append(f"无签名{len(report.signature_missing)}")
            report.details = f"发现{','.join(issues)}个问题"

        self._last_report = report
        logger.info(f"胶囊完整性检查: {report.details}")
        return report

    def get_last_report(self) -> Optional[IntegrityReport]:
        """获取上次检查报告。"""
        return self._last_report

    # ----------------------------------------------------------
    # 内部
    # ----------------------------------------------------------

    def _load_manifest(self) -> List[CapsuleManifestEntry]:
        """加载胶囊清单。"""
        if not MANIFEST_FILE.exists():
            logger.warning(f"清单文件不存在: {MANIFEST_FILE}")
            return []

        try:
            with open(MANIFEST_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)

            entries = []
            for item in data.get("load_order", []):
                entry = CapsuleManifestEntry(
                    id=item.get("id", 0),
                    name=item.get("name", ""),
                    level=item.get("level", "reference"),
                    depends_on=item.get("depends_on", []),
                )
                entries.append(entry)
            return entries
        except Exception as e:
            logger.warning(f"清单解析失败: {e}")
            return []

    def _read_manifest_version(self) -> str:
        """读取 manifest 版本号。"""
        try:
            with open(MANIFEST_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            return data.get("manifest_version", "unknown")
        except Exception:
            return "unknown"

    def _scan_filesystem(self) -> List[CapsuleFileInfo]:
        """扫描文件系统中的胶囊文件。"""
        results: List[CapsuleFileInfo] = []
        pattern = str(CAPSULE_DIR / CAPSULE_GLOB)
        for filepath in glob.glob(pattern):
            path = Path(filepath)
            stem = path.stem  # 不带 .md

            # 计算 SHA256
            sha = self._compute_sha256(filepath)

            # 检查签名文件
            sig_path = path.parent / (path.name + SIGNATURE_EXT)
            has_sig = sig_path.exists()

            info = CapsuleFileInfo(
                filename=path.name,
                stem=stem,
                full_path=str(path.resolve()),
                size_bytes=path.stat().st_size,
                modified_ts=path.stat().st_mtime,
                sha256=sha,
                has_signature=has_sig,
            )
            results.append(info)

        results.sort(key=lambda x: x.filename)
        return results

    def _extract_capsule_name(self, stem: str) -> str:
        """从文件名中提取胶囊名称。

        "认知胶囊_01_宪法与身份认知_20260607" → "宪法与身份认知"
        "认知胶囊_02_RTS开发文档浓缩" → "RTS开发文档浓缩"
        """
        parts = stem.split("_", 2)
        if len(parts) >= 3:
            name = parts[2]
            # 裁剪尾部日期后缀如 _20260607
            # 日期模式: 8位数字在末尾
            import re
            name = re.sub(r'_\d{8}$', '', name)
            # 裁剪尾部时间戳 _1900
            name = re.sub(r'_\d{4}$', '', name)
            # 裁剪尾部版本后缀如 _r3, _v2.2, _new
            name = re.sub(r'_(r\d+|v[\d.]+|新|new)$', '', name)
            return name
        return stem

    def _compute_sha256(self, filepath: str) -> str:
        """计算文件 SHA256。"""
        try:
            h = hashlib.sha256()
            with open(filepath, "rb") as f:
                for chunk in iter(lambda: f.read(65536), b""):
                    h.update(chunk)
            return h.hexdigest()
        except Exception:
            return ""


# ============================================================
# 胶囊热重载器（Audit#010）
# ============================================================

class CapsuleHotReloader:
    """胶囊清单变更热重载器。

    运行时每60秒检查 capsule_manifest.json 的版本/更新时间，
    检测到变更时触发 reload 并写入审计日志。

    Usage:
        reloader = CapsuleHotReloader()
        await reloader.initialize()
        # 在定时循环中调用:
        diff = await reloader.check_for_changes()
        if diff.has_changes:
            # 处理变更...
    """

    def __init__(self):
        self._initialized = False
        self._cached_manifest: Optional[Dict[str, Any]] = None
        self._cached_entries: List[CapsuleManifestEntry] = []
        self._cached_version: str = ""
        self._cached_updated: str = ""
        self._last_check_ts: float = 0.0
        self._total_reloads: int = 0
        self._last_diff: Optional[ManifestDiff] = None

    async def initialize(self) -> None:
        """初始化：缓存当前 manifest 状态。"""
        self._snapshot_current_manifest()
        self._initialized = True
        logger.info(
            f"胶囊热重载器初始化: version={self._cached_version}, "
            f"capsules={len(self._cached_entries)}"
        )

    async def shutdown(self, reason: str = "") -> None:
        """关闭热重载器。"""
        self._initialized = False
        logger.info(f"胶囊热重载器关闭: {reason}")

    async def check_for_changes(self) -> ManifestDiff:
        """检查 manifest 是否有变更。

        比较当前文件与缓存的版本/条目，返回差异。
        如果检测到变更，自动更新缓存。
        """
        diff = ManifestDiff(
            old_version=self._cached_version,
            old_updated=self._cached_updated,
        )

        new_data = self._read_current_manifest()
        if not new_data:
            return diff

        new_version = new_data.get("manifest_version", "")
        new_updated = new_data.get("updated", "")
        new_entries = self._parse_entries(new_data)

        diff.new_version = new_version
        diff.new_updated = new_updated

        # 检查版本变化
        version_changed = (new_version != self._cached_version)
        time_changed = (new_updated != self._cached_updated)

        if not version_changed and not time_changed:
            diff.has_changes = False
            return diff

        # 计算条目差异
        old_names = {e.name for e in self._cached_entries}
        new_names = {e.name for e in new_entries}
        old_name_map = {e.name: e for e in self._cached_entries}
        new_name_map = {e.name: e for e in new_entries}

        diff.added = list(new_names - old_names)
        diff.removed = list(old_names - new_names)

        for name in new_names & old_names:
            old_e = old_name_map[name]
            new_e = new_name_map[name]
            if old_e.level != new_e.level:
                diff.level_changes.append(
                    f"{name}: {old_e.level}→{new_e.level}"
                )
            if old_e.depends_on != new_e.depends_on:
                diff.dependency_changes.append(
                    f"{name}: deps {old_e.depends_on}→{new_e.depends_on}"
                )

        diff.has_changes = bool(
            version_changed or time_changed
            or diff.added or diff.removed
            or diff.level_changes or diff.dependency_changes
        )

        if diff.has_changes:
            self._total_reloads += 1
            logger.info(
                f"胶囊清单变更检测: "
                f"version {self._cached_version}→{new_version}, "
                f"added={len(diff.added)}, removed={len(diff.removed)}"
            )

            # 更新缓存
            self._cached_version = new_version
            self._cached_updated = new_updated
            self._cached_entries = new_entries
            self._cached_manifest = new_data

        self._last_diff = diff
        return diff

    async def force_reload(self) -> ManifestDiff:
        """强制重新加载并返回差异（无论是否有变更）。"""
        # 清除缓存，强制重新检测
        self._cached_version = ""
        self._cached_updated = ""
        self._cached_entries = []
        return await self.check_for_changes()

    def get_status(self) -> Dict[str, Any]:
        """获取热重载器状态。"""
        return {
            "initialized": self._initialized,
            "cached_version": self._cached_version,
            "cached_capsule_count": len(self._cached_entries),
            "total_reloads": self._total_reloads,
            "last_check_ts": self._last_check_ts,
            "last_diff": {
                "has_changes": self._last_diff.has_changes if self._last_diff else False,
                "added": self._last_diff.added if self._last_diff else [],
                "removed": self._last_diff.removed if self._last_diff else [],
            } if self._last_diff else None,
        }

    def diff_to_dict(self, diff: ManifestDiff) -> Dict[str, Any]:
        """将差异转为可审计的字典格式。"""
        return {
            "old_version": diff.old_version,
            "new_version": diff.new_version,
            "old_updated": diff.old_updated,
            "new_updated": diff.new_updated,
            "added": diff.added,
            "removed": diff.removed,
            "level_changes": diff.level_changes,
            "dependency_changes": diff.dependency_changes,
            "has_changes": diff.has_changes,
        }

    # ----------------------------------------------------------
    # 内部
    # ----------------------------------------------------------

    def _snapshot_current_manifest(self) -> None:
        """读取当前 manifest 并缓存。"""
        data = self._read_current_manifest()
        if data:
            self._cached_manifest = data
            self._cached_version = data.get("manifest_version", "")
            self._cached_updated = data.get("updated", "")
            self._cached_entries = self._parse_entries(data)

    def _read_current_manifest(self) -> Optional[Dict[str, Any]]:
        """读取 manifest 文件。"""
        if not MANIFEST_FILE.exists():
            return None
        try:
            with open(MANIFEST_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception as e:
            logger.warning(f"读取 manifest 失败: {e}")
            return None

    def _parse_entries(self, data: dict) -> List[CapsuleManifestEntry]:
        """从 manifest 数据解析条目列表。"""
        entries = []
        for item in data.get("load_order", []):
            entries.append(CapsuleManifestEntry(
                id=item.get("id", 0),
                name=item.get("name", ""),
                level=item.get("level", "reference"),
                depends_on=item.get("depends_on", []),
            ))
        return entries


# ============================================================
# 便捷函数
# ============================================================

async def run_startup_integrity_check(
    write_intent_module=None,
    capsule_signer_module=None,
) -> IntegrityReport:
    """在 agent 启动时运行完整性检查并写入审计日志。

    Args:
        write_intent_module: _write_intent 模块引用（写入审计用）
        capsule_signer_module: _capsule_signer 模块引用（签名验证用）

    Returns:
        IntegrityReport: 检查报告
    """
    auditor = CapsuleAuditor()
    report = await auditor.run_integrity_check(
        verify_signatures=capsule_signer_module is not None,
        capsule_signer_module=capsule_signer_module,
    )

    # 写入审计日志
    if write_intent_module and hasattr(write_intent_module, "write_verification"):
        try:
            detail_json = json.dumps({
                "manifest_version": report.manifest_version,
                "manifest_capsules": report.manifest_capsule_count,
                "filesystem_capsules": report.filesystem_capsule_count,
                "missing": report.missing_from_filesystem,
                "extra": report.extra_on_filesystem,
                "sig_failures": report.signature_failures,
                "sig_missing": report.signature_missing,
                "all_ok": report.all_ok,
            }, ensure_ascii=False)
            write_intent_module.write_verification(
                "Audit#006_startup_integrity",
                "integrity_check",
                report.all_ok,
                detail_json[:500],
            )
        except Exception as e:
            logger.warning(f"审计日志写入失败 (Audit#006): {e}")

    return report


async def check_hot_reload_capsules(
    reloader: CapsuleHotReloader,
    write_intent_module=None,
) -> ManifestDiff:
    """检查并处理胶囊热重载。

    Args:
        reloader: 已初始化的 CapsuleHotReloader 实例
        write_intent_module: _write_intent 模块引用

    Returns:
        ManifestDiff: 检查结果
    """
    diff = await reloader.check_for_changes()

    if diff.has_changes and write_intent_module and hasattr(write_intent_module, "write_verification"):
        try:
            detail_json = json.dumps(reloader.diff_to_dict(diff), ensure_ascii=False)
            write_intent_module.write_verification(
                "Audit#010_capsule_hot_reload",
                "hot_reload",
                True,  # 检测到变更不一定是错误
                detail_json[:500],
            )
        except Exception as e:
            logger.warning(f"审计日志写入失败 (Audit#010): {e}")

    return diff
