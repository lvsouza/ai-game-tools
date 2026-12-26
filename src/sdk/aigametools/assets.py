"""Asset history API (`aigametools.assets`)."""

from ._assets import (
    Asset,
    cancel_job,
    delete_job,
    get_asset,
    get_job,
    iter_all,
    latest,
    list_assets,
    list_jobs,
    search,
)

list = list_assets  # noqa: A001
get = get_asset


def get_job_entry(job_id: str):
    return get_job(job_id)


__all__ = [
    "Asset", "list", "search", "latest", "iter_all", "get",
    "get_asset", "get_job", "get_job_entry", "cancel_job", "delete_job",
    "list_jobs",
]
