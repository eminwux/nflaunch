"""Google Cloud Platform job configuration and builder."""

import os
import re
from argparse import Namespace
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from nflaunch.backends.base import JobConfig, JobConfigBuilder


def sanitize_gcp_label(value: str) -> str:
    """Return a GCP-compatible label string derived from `value`.

    The value is lowercased, unsupported characters are replaced with dashes,
    repeated separators are collapsed, and leading/trailing non-alphanumeric
    characters are removed.
    """
    value = value.lower()

    # Replace invalid chars with "-"
    value = re.sub(r"[^a-z0-9_-]", "-", value)

    # Collapse multiple dashes/underscores
    value = re.sub(r"[-_]+", "-", value)

    # Remove leading/trailing non-alphanumeric chars
    value = re.sub(r"^[^a-z0-9]+", "", value)
    value = re.sub(r"[^a-z0-9]+$", "", value)

    return value


GCP_JOB_ID_MAX_LENGTH = 63


def sanitize_gcp_job_id(value: str) -> str:
    """Return a GCP Batch-compatible job ID derived from `value`.

    Batch job IDs may only contain lowercase letters, numbers, and dashes, must
    start with a lowercase letter, end with an alphanumeric character, and be at
    most 63 characters long. Callers are expected to pass a value with a
    letter-based prefix (e.g. `nf-runner-...`), which satisfies the leading-letter
    rule after sanitization. When the value must be truncated, the last
    dash-separated token (the unique run suffix) is preserved.
    """
    value = sanitize_gcp_label(value)

    if len(value) > GCP_JOB_ID_MAX_LENGTH:
        head, _, suffix = value.rpartition("-")
        if head:
            keep = GCP_JOB_ID_MAX_LENGTH - len(suffix) - 1
            value = f"{head[:keep].rstrip('-')}-{suffix}"
        else:
            value = value[:GCP_JOB_ID_MAX_LENGTH]

    return value


@dataclass(kw_only=True)
class GCPJobConfig(JobConfig):
    """
    GCP-specific job configuration extending the common job configuration.

    Attributes:
        project_id: GCP project identifier.
        region: Region where the Batch job runs.
        service_account_email: Service account email used by Batch.
        network: VPC network name or resource path.
        subnetwork: Subnetwork name or resource path.
    """

    project_id: str
    region: str
    service_account_email: str
    network: str | None
    subnetwork: str | None
    use_private_address: bool
    spot: bool
    labels: dict[str, str]
    upload_max_workers: int
    machine_type: str | None = None
    cpu_milli: int | None = None
    memory_mib: int | None = None

    def __post_init__(self) -> None:
        super().__post_init__()
        self.job_id = sanitize_gcp_job_id(self.job_id)
        cpu_count = os.cpu_count() or 1
        pipeline_path = Path(self.pipeline_name)
        self.upload_max_workers = self.upload_max_workers or cpu_count
        self.remote_cache_path = self.remote_cache_path or f"{self.base_bucket}/cache"
        self.remote_run_path = self.remote_run_path or f"{self.base_bucket}/run"
        self.labels = self.labels or {}
        self.labels["workflowrun_id"] = self.workflowrun_id
        self.labels["pipeline_name"] = (
            "local/" + pipeline_path.name if pipeline_path.exists() else self.pipeline_name
        )
        self.labels["pipeline_version"] = (
            "v" + self.pipeline_version if self.pipeline_version else ""
        )
        self.labels = {k: sanitize_gcp_label(v) for k, v in self.labels.items() if v}
        self.cpu_milli = self.cpu_milli or 2000
        self.memory_mib = self.memory_mib or 2000
        self.machine_type = self.machine_type or "e2-small"


class GCPJobConfigBuilder(JobConfigBuilder):
    """
    Construct `GCPJobConfig` objects from CLI arguments or mapping data.
    """

    @classmethod
    def build(cls, args: Namespace | Mapping[str, Any]) -> GCPJobConfig:
        """
        Build a `GCPJobConfig` instance from an argparse namespace or mapping.

        Args:
            args: Parsed arguments or dictionary containing job configuration keys.

        Returns:
            A fully populated `GCPJobConfig`.
        """
        if isinstance(args, Namespace):
            data: dict[str, Any] = vars(args)
        else:
            data = dict(args)

        if data.get("plugin_options") is None:
            data["plugin_options"] = {}
        if data.get("labels") is None:
            data["labels"] = {}
        if "use_private_address" not in data:
            data["use_private_address"] = True

        return GCPJobConfig(**data)
