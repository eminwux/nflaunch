"""Tests for GCP job configuration, including job ID sanitization."""

import re

import pytest

from nflaunch.backends.gcp.job import (
    GCP_JOB_ID_MAX_LENGTH,
    GCPJobConfig,
    sanitize_gcp_job_id,
)

# GCP Batch job ID constraint (CreateJobRequest.job_id): starts with a lowercase
# letter, contains only lowercase letters, numbers, and dashes, ends with an
# alphanumeric character, and is at most 63 characters long.
GCP_JOB_ID_PATTERN = re.compile(r"^[a-z]([a-z0-9-]{0,61}[a-z0-9])?$")


class TestSanitizeGCPJobID:
    """Tests for sanitize_gcp_job_id."""

    def test_valid_id_unchanged(self):
        """A compliant job ID should pass through untouched."""
        job_id = "nf-runner-sample-1-a1b2c3d4"
        assert sanitize_gcp_job_id(job_id) == job_id

    def test_replaces_underscores(self):
        """Underscores are invalid in Batch job IDs and become dashes."""
        result = sanitize_gcp_job_id("nf-runner-sample_001-a1b2c3d4")
        assert result == "nf-runner-sample-001-a1b2c3d4"
        assert GCP_JOB_ID_PATTERN.match(result)

    def test_replaces_dots(self):
        """Dots are invalid in Batch job IDs and become dashes."""
        result = sanitize_gcp_job_id("nf-runner-patient.a-patient.b-a1b2c3d4")
        assert result == "nf-runner-patient-a-patient-b-a1b2c3d4"
        assert GCP_JOB_ID_PATTERN.match(result)

    def test_truncates_long_id_preserving_suffix(self):
        """Over-long IDs are truncated while keeping the unique run suffix."""
        long_sample = "x" * 100
        result = sanitize_gcp_job_id(f"nf-runner-{long_sample}-a1b2c3d4")
        assert len(result) <= GCP_JOB_ID_MAX_LENGTH
        assert result.endswith("-a1b2c3d4")
        assert GCP_JOB_ID_PATTERN.match(result)

    def test_collapses_repeated_separators(self):
        """Runs of mixed separators collapse to a single dash."""
        result = sanitize_gcp_job_id("nf-runner-sample__-_001-a1b2c3d4")
        assert result == "nf-runner-sample-001-a1b2c3d4"
        assert GCP_JOB_ID_PATTERN.match(result)


class TestGCPJobConfigJobID:
    """End-to-end job_id checks through GCPJobConfig.__post_init__."""

    @staticmethod
    def make_config(tmp_path, sample_id):
        return GCPJobConfig(
            container_image="nextflow/nextflow",
            backend="google-batch",
            base_bucket="my-bucket",
            remote_cache_path="",
            remote_run_path="",
            pipeline_name="nf-core/rnaseq",
            pipeline_version="3.14.0",
            profile="",
            params_file="",
            config_file="",
            executor_config_file="",
            samplesheet="",
            nextflow_version="25.04.6",
            sample_id=sample_id,
            plugin="",
            plugin_options={},
            resume="",
            dry_run=True,
            project_id="my-project",
            region="europe-west4",
            service_account_email="sa@my-project.iam.gserviceaccount.com",
            network=None,
            subnetwork=None,
            use_private_address=True,
            spot=True,
            labels={},
            upload_max_workers=1,
        )

    @pytest.mark.parametrize(
        "sample_id",
        [
            "SAMPLE_001",
            "TUMOR_01,NORMAL_01",
            "patient.A,patient.B",
            "T" * 80 + "," + "N" * 80,
            None,
        ],
    )
    def test_job_id_is_valid_for_gcp_batch(self, tmp_path, monkeypatch, sample_id):
        """Any sample ID must yield a Batch-compatible job ID."""
        monkeypatch.setenv("NF_LAUNCH_TMPDIR", str(tmp_path))
        config = self.make_config(tmp_path, sample_id)
        assert GCP_JOB_ID_PATTERN.match(config.job_id), config.job_id
        assert len(config.job_id) <= GCP_JOB_ID_MAX_LENGTH

    def test_job_id_keeps_run_suffix(self, tmp_path, monkeypatch):
        """The workflowrun-derived suffix survives sanitization for uniqueness."""
        monkeypatch.setenv("NF_LAUNCH_TMPDIR", str(tmp_path))
        config = self.make_config(tmp_path, "SAMPLE_001")
        assert config.job_id.endswith(config.workflowrun_id[:8])
