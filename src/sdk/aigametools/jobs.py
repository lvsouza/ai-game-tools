"""Global job history API (`aigametools.jobs`)."""

from ._assets import cancel_job, delete_job, get_job, list_jobs

list = list_jobs  # noqa: A001
get = get_job
cancel = cancel_job
delete = delete_job

__all__ = ["list", "get", "cancel", "delete", "list_jobs", "get_job", "cancel_job", "delete_job"]
