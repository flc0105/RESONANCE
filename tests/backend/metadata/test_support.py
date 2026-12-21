"""Isolated project configuration for metadata service tests."""
import shutil
from pathlib import Path

from backend.extensions.catalog.registry import PROVIDERS, ProviderRegistry
from backend.extensions.online_metadata_manager.source_policy import SOURCE_POLICY_PATH
from backend.extensions.online_metadata_manager.service import MetadataManager


def project_for_tests(base):
    base = Path(base) / 'project-config'
    provider_dir = base / 'providers'
    policy_path = base / 'source-policy.json'
    if not provider_dir.exists():
        shutil.copytree(PROVIDERS, provider_dir)
    if not policy_path.exists():
        shutil.copy2(SOURCE_POLICY_PATH, policy_path)
    return ProviderRegistry(provider_dir), policy_path


def manager_for(library):
    registry, policy_path = project_for_tests(library.data.parent)
    return MetadataManager(library, policy_path=policy_path, registry=registry)
