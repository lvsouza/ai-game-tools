//! Generation commands: build a job payload, follow it and download results.

use std::io::{BufRead, BufReader};
use std::path::{Path, PathBuf};

use anyhow::{bail, Context, Result};
use serde_json::{json, Value};

use crate::api::Api;
use crate::args::{self, Field};
use crate::commands;
use crate::help;
use crate::RunOptions;

pub fn deprecation_warning(tool_id: &str) -> String {
    format!(
        "warning: CLI generation commands are deprecated; use Python instead: aigametools py --help tool {tool_id} || aigametools py script.py"
    )
}

pub fn generate(api: &Api, group: &str, rest: &[String], opts: &RunOptions) -> Result<i32> {
    let config = args::load()?;
    let Some(action_index) = rest.iter().position(|token| !token.starts_with('-')) else {
        help::group_help(group, &config);
        return Ok(0);
    };
    let action = rest[action_index].clone();
    if group == "rig" && action == "manual" {
        bail!("manual rigging is available in the web UI only");
    }
    let Some(spec) = commands::resolve(group, &action) else {
        bail!("unknown {group} action: {action} (try `aigametools help {group}`)");
    };
    let tool = config
        .tools
        .get(spec.tool)
        .with_context(|| format!("tool not declared in tools.json: {}", spec.tool))?;
    if tool.is_client_side() {
        bail!("{} runs in the browser UI only", spec.tool);
    }
    let mut tool_args: Vec<String> = rest.to_vec();
    tool_args.remove(action_index);
    if tool_args.iter().any(|arg| arg == "-h" || arg == "--help") {
        print!(
            "{}",
            help::tool_help_text(&format!("{group} {action}"), spec.tool, tool)
        );
        return Ok(0);
    }
    if std::env::var("AIGAMETOOLS_NO_DEPRECATION").map(|v| v != "1").unwrap_or(true) {
        eprintln!("{}", deprecation_warning(spec.tool));
    }

    let parsed = args::parse(tool, &tool_args)?;
    let local_opts = RunOptions {
        output: parsed.output.clone().or_else(|| opts.output.clone()),
        ..opts.clone()
    };
    let mut values = parsed.values;
    for field in &tool.fields {
        if field.kind != "file" {
            continue;
        }
        if let Some(value) = values.get(&field.name).cloned() {
            let uploaded = upload_value(api, &field, value)?;
            values.insert(field.name.clone(), uploaded);
        }
    }

    let append_job = match values.remove("append_job") {
        Some(Value::String(value)) if !value.trim().is_empty() => Some(value),
        Some(Value::Array(items)) => items
            .into_iter()
            .find_map(|item| item.as_str().map(str::to_string))
            .filter(|value| !value.trim().is_empty()),
        _ => None,
    };
    let mut advanced = parsed.advanced.join(" ");
    if let Some(extra) = &opts.advanced {
        if !extra.trim().is_empty() {
            if !advanced.is_empty() {
                advanced.push(' ');
            }
            advanced.push_str(extra.trim());
        }
    }

    api.check_compat()?;
    let payload = json!({
        "tool": spec.tool,
        "values": Value::Object(values),
        "advanced": advanced,
    });
    let snapshot = if let Some(job_id) = &append_job {
        api.post_json(
            &format!("/api/jobs/{job_id}/variations"),
            &json!({
                "values": payload.get("values").cloned().unwrap_or(Value::Null),
                "advanced": payload.get("advanced").cloned().unwrap_or(Value::Null),
            }),
        )
        .context("appending the variation to the job")?
    } else {
        api.post_json("/api/jobs", &payload)
            .context("creating the job")?
    };
    let id = snapshot
        .get("id")
        .and_then(Value::as_str)
        .context("the API did not return a job id")?
        .to_string();

    if local_opts.detach {
        if local_opts.json {
            println!("{}", json!({"id": id, "status": snapshot.get("status")}));
        } else {
            println!("job: {id}");
        }
        return Ok(0);
    }
    follow(api, &id, &local_opts)
}

fn upload_value(api: &Api, field: &Field, value: Value) -> Result<Value> {
    match value {
        Value::Array(items) => {
            let mut uploaded = Vec::with_capacity(items.len());
            for item in items {
                uploaded.push(upload_one(api, &item)?);
            }
            Ok(Value::Array(uploaded))
        }
        other => upload_one(api, &other),
    }
    .with_context(|| format!("uploading field {}", field.name))
}

fn upload_one(api: &Api, value: &Value) -> Result<Value> {
    let path = value.as_str().context("file fields must be a local path")?;
    let data = std::fs::read(path).with_context(|| format!("reading {path}"))?;
    let name = Path::new(path)
        .file_name()
        .and_then(|name| name.to_str())
        .unwrap_or("upload.bin");
    let response = api.upload(name, &data)?;
    response
        .get("path")
        .cloned()
        .context("the upload response has no path")
}

pub fn follow(api: &Api, job_id: &str, opts: &RunOptions) -> Result<i32> {
    let stream = api.stream(&format!("/api/jobs/{job_id}/stream"))?;
    let reader = BufReader::new(stream);
    let mut done: Option<Value> = None;
    let mut last_status = String::new();
    let mut last_queue = 0i64;
    for line in reader.lines() {
        let line = line.context("reading the job stream")?;
        if line.trim().is_empty() {
            continue;
        }
        let Ok(event) = serde_json::from_str::<Value>(&line) else {
            continue;
        };
        match event.get("type").and_then(Value::as_str) {
            Some("snapshot") => {
                let status = event
                    .get("status")
                    .and_then(Value::as_str)
                    .unwrap_or("")
                    .to_string();
                let queue = event
                    .get("queue_position")
                    .and_then(Value::as_i64)
                    .unwrap_or(0);
                if status != last_status || queue != last_queue {
                    let message = if status == "queued" && queue > 0 {
                        format!("queued (#{queue})")
                    } else {
                        status.clone()
                    };
                    if opts.json {
                        eprintln!("{message}");
                    } else {
                        println!("{message}");
                    }
                    last_status = status;
                    last_queue = queue;
                }
            }
            Some("log") => {
                let text = event.get("text").and_then(Value::as_str).unwrap_or("");
                let stream_name = event
                    .get("stream")
                    .and_then(Value::as_str)
                    .unwrap_or("stdout");
                if opts.json || stream_name == "stderr" {
                    eprintln!("{text}");
                } else {
                    println!("{text}");
                }
            }
            Some("done") => {
                done = Some(event);
                break;
            }
            _ => {}
        }
    }
    let done = done.context("the job stream ended before the job finished")?;
    let status = done.get("status").and_then(Value::as_str).unwrap_or("");
    let artifacts: Vec<Value> = done
        .get("artifacts")
        .and_then(Value::as_array)
        .cloned()
        .unwrap_or_default();

    if !opts.no_download && !artifacts.is_empty() {
        download_artifacts(api, &artifacts, opts)?;
    }

    if opts.json {
        println!("{}", serde_json::to_string_pretty(&done)?);
    }
    match status {
        "done" => Ok(0),
        "canceled" => Ok(130),
        _ => {
            if !opts.json {
                let error = done.get("error").and_then(Value::as_str).unwrap_or(status);
                eprintln!("error: {error}");
            }
            Ok(1)
        }
    }
}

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
    #[test]
    fn deprecation_warning_points_to_python() {
        let text = deprecation_warning("image.create");
        assert!(text.contains("deprecated"));
        assert!(text.contains("aigametools py --help tool image.create"));
    }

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
