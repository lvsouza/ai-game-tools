//! Download job artifacts to the host.

use std::path::{Path, PathBuf};

use anyhow::{bail, Context, Result};
use serde_json::Value;

use crate::api::Api;
use crate::RunOptions;

pub fn download_artifacts(api: &Api, artifacts: &[Value], opts: &RunOptions) -> Result<()> {
    let primary_name = artifacts
        .iter()
        .find(|artifact| {
            artifact
                .get("primary")
                .and_then(Value::as_bool)
                .unwrap_or(false)
        })
        .or_else(|| artifacts.first())
        .and_then(|artifact| artifact.get("name"))
        .and_then(Value::as_str)
        .unwrap_or("")
        .to_string();

    for artifact in artifacts {
        let name = artifact
            .get("name")
            .and_then(Value::as_str)
            .unwrap_or("output.bin");
        let url = artifact
            .get("url")
            .and_then(Value::as_str)
            .with_context(|| format!("artifact {name} has no url"))?;
        let primary = name == primary_name;
        let target = artifact_target(opts.output.as_deref(), name, primary, opts.force)?;
        api.download(url, &target)?;
        if !opts.json {
            println!("result: {}", target.display());
        } else {
            eprintln!("result: {}", target.display());
        }
    }
    Ok(())
}

fn artifact_target(
    output: Option<&str>,
    name: &str,
    primary: bool,
    force: bool,
) -> Result<PathBuf> {
    let target = match output {
        None => PathBuf::from(".").join(name),
        Some(text) => {
            let path = PathBuf::from(text);
            let trailing_separator = text.ends_with('/') || text.ends_with(std::path::MAIN_SEPARATOR);
            if trailing_separator || path.is_dir() {
                path.join(name)
            } else if primary {
                path
            } else {
                path.parent()
                    .map(Path::to_path_buf)
                    .unwrap_or_else(|| PathBuf::from("."))
                    .join(name)
            }
        }
    };
    if force || !target.exists() {
        return Ok(target);
    }
    if primary {
        bail!(
            "{} already exists (use --force to overwrite)",
            target.display()
        );
    }
    let parent = target.parent().unwrap_or(Path::new("."));
    let stem = target
        .file_stem()
        .and_then(|stem| stem.to_str())
        .unwrap_or("output");
    let ext = target
        .extension()
        .and_then(|ext| ext.to_str())
        .unwrap_or("");
    for index in 2..1000 {
        let candidate = if ext.is_empty() {
            parent.join(format!("{stem}-{index}"))
        } else {
            parent.join(format!("{stem}-{index}.{ext}"))
        };
        if !candidate.exists() {
            return Ok(candidate);
        }
    }
    Ok(target)
}

/// Downloads the artifacts of an existing job.
pub fn download_job(api: &Api, job_id: &str, opts: &RunOptions) -> Result<i32> {
    let snapshot = api.get_json(&format!("/api/jobs/{job_id}"))?;
    let artifacts = snapshot
        .get("artifacts")
        .and_then(Value::as_array)
        .cloned()
        .unwrap_or_default();
    if artifacts.is_empty() {
        bail!("job {job_id} has no artifacts");
    }
    download_artifacts(api, &artifacts, opts)?;
    Ok(0)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn default_destination_is_the_current_directory() {
        let target = artifact_target(None, "result.png", true, false).unwrap();
        assert_eq!(target, PathBuf::from(".").join("result.png"));
    }

    #[test]
    fn directory_output_keeps_artifact_names() {
        let dir = std::env::temp_dir();
        let target =
            artifact_target(Some(&format!("{}/", dir.display())), "a.glb", true, false).unwrap();
        assert_eq!(target, dir.join("a.glb"));
    }

    #[test]
    fn file_output_maps_the_primary_artifact() {
        let target =
            artifact_target(Some("/tmp/out/model.glb"), "primary.glb", true, false).unwrap();
        assert_eq!(target, PathBuf::from("/tmp/out/model.glb"));
        let auxiliary =
            artifact_target(Some("/tmp/out/model.glb"), "extra.json", false, false).unwrap();
        assert_eq!(auxiliary, PathBuf::from("/tmp/out/extra.json"));
    }
}
