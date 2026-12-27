//! `aigametools jobs` - inspect, cancel, delete and download jobs.

use std::io::{BufRead, BufReader};

use anyhow::{bail, Context, Result};
use serde_json::{json, Value};

use crate::api::Api;
use crate::download;
use crate::help;
use crate::RunOptions;

fn human_size(value: u64) -> String {
    if value >= 1024 * 1024 * 1024 {
        format!("{:.1} GB", value as f64 / (1024.0 * 1024.0 * 1024.0))
    } else if value >= 1024 * 1024 {
        format!("{:.0} MB", value as f64 / (1024.0 * 1024.0))
    } else if value >= 1024 {
        format!("{:.0} KB", value as f64 / 1024.0)
    } else {
        format!("{value} B")
    }
}

pub fn run(api: &Api, rest: &[String], opts: &RunOptions) -> Result<i32> {
    let sub = rest.first().map(String::as_str).unwrap_or("list");
    let args = &rest.get(1..).unwrap_or(&[]);
    if matches!(sub, "help" | "-h" | "--help") {
        let topic = if sub == "help" {
            rest.get(1).map(String::as_str)
        } else {
            None
        };
        help::jobs_help(topic);
        return Ok(0);
    }
    if args.iter().any(|arg| arg == "-h" || arg == "--help") {
        help::jobs_help(Some(sub));
        return Ok(0);
    }
    match sub {
        "list" | "ls" => list(api, args, opts),
        "show" | "info" => show(api, args, opts),
        "logs" | "log" => logs(api, args, opts),
        "cancel" | "stop" => cancel(api, args),
        "delete" | "rm" | "remove" => delete(api, args),
        "download" | "get" => download(api, args, opts),
        other => bail!("unknown jobs command: {other} (try `aigametools jobs --help`)"),
    }
}

fn first_id(args: &[String]) -> Result<&str> {
    args.first().map(String::as_str).context("missing job id")
}

fn list(api: &Api, args: &[String], opts: &RunOptions) -> Result<i32> {
    let mut limit: Option<u64> = None;
    let mut terminal = false;
    let mut index = 0;
    while index < args.len() {
        match args[index].as_str() {
            "--limit" | "-n" if index + 1 < args.len() => {
                limit = args[index + 1].parse().ok();
                index += 2;
            }
            "--terminal" => {
                terminal = true;
                index += 1;
            }
            other => bail!("unknown option: {other}"),
        }
    }
    let mut path = String::from("/api/jobs?");
    if let Some(limit) = limit {
        path.push_str(&format!("limit={limit}&"));
    }
    if terminal {
        path.push_str("terminal=1");
    }
    let data = api.get_json(path.trim_end_matches(['?', '&']))?;
    if opts.json {
        println!("{}", serde_json::to_string_pretty(&data)?);
        return Ok(0);
    }
    let jobs = data
        .get("jobs")
        .and_then(Value::as_array)
        .cloned()
        .unwrap_or_default();
    if jobs.is_empty() {
        println!("no jobs");
        return Ok(0);
    }
    println!("{:<24} {:<10} {:<18} {}", "ID", "STATUS", "TOOL", "TITLE");
    for job in jobs {
        println!(
            "{:<24} {:<10} {:<18} {}",
            job.get("id").and_then(Value::as_str).unwrap_or("-"),
            job.get("status").and_then(Value::as_str).unwrap_or("-"),
            job.get("tool").and_then(Value::as_str).unwrap_or("-"),
            job.get("title").and_then(Value::as_str).unwrap_or(""),
        );
    }
    Ok(0)
}

fn show(api: &Api, args: &[String], opts: &RunOptions) -> Result<i32> {
    let id = first_id(args)?;
    let data = api.get_json(&format!("/api/jobs/{id}"))?;
    if opts.json {
        println!("{}", serde_json::to_string_pretty(&data)?);
        return Ok(0);
    }
    for key in [
        "id", "tool", "status", "title", "created", "started", "finished", "error",
    ] {
        if let Some(value) = data.get(key).and_then(Value::as_str) {
            println!("{key:<9} {value}");
        }
    }
    if let Some(artifacts) = data.get("artifacts").and_then(Value::as_array) {
        if !artifacts.is_empty() {
            println!("artifacts:");
            for artifact in artifacts {
                println!(
                    "  {:<40} {:<8} {}",
                    artifact.get("name").and_then(Value::as_str).unwrap_or("-"),
                    artifact.get("type").and_then(Value::as_str).unwrap_or("-"),
                    human_size(artifact.get("size").and_then(Value::as_u64).unwrap_or(0)),
                );
            }
        }
    }
    Ok(0)
}

fn logs(api: &Api, args: &[String], opts: &RunOptions) -> Result<i32> {
    let id = first_id(args)?;
    let stream = api.stream(&format!("/api/jobs/{id}/stream"))?;
    for line in BufReader::new(stream).lines() {
        let line = line?;
        let Ok(event) = serde_json::from_str::<Value>(&line) else {
            continue;
        };
        match event.get("type").and_then(Value::as_str) {
            Some("log") => {
                let text = event.get("text").and_then(Value::as_str).unwrap_or("");
                if opts.json || event.get("stream").and_then(Value::as_str) == Some("stderr") {
                    eprintln!("{text}");
                } else {
                    println!("{text}");
                }
            }
            Some("done") => {
                if opts.json {
                    println!("{}", serde_json::to_string_pretty(&event)?);
                }
                return Ok(0);
            }
            _ => {}
        }
    }
    Ok(0)
}

fn cancel(api: &Api, args: &[String]) -> Result<i32> {
    let id = first_id(args)?;
    let data = api.post_json(&format!("/api/jobs/{id}/cancel"), &json!({}))?;
    println!(
        "{}: {}",
        id,
        data.get("status")
            .and_then(Value::as_str)
            .unwrap_or("canceled")
    );
    Ok(0)
}

fn delete(api: &Api, args: &[String]) -> Result<i32> {
    let id = first_id(args)?;
    let keep = args.iter().any(|arg| arg == "--keep-files");
    let path = format!("/api/jobs/{id}?delete_files={}", if keep { 0 } else { 1 });
    api.delete_json(&path)?;
    println!("deleted: {id}");
    Ok(0)
}

fn download(api: &Api, args: &[String], opts: &RunOptions) -> Result<i32> {
    let id = first_id(args)?.to_string();
    let mut output = opts.output.clone();
    let mut index = 1;
    while index < args.len() {
        match args[index].as_str() {
            "-o" | "--output" if index + 1 < args.len() => {
                output = Some(args[index + 1].clone());
                index += 2;
            }
            other => bail!("unknown option: {other}"),
        }
    }
    let local = RunOptions {
        output,
        ..opts.clone()
    };
    download::download_job(api, &id, &local)
}
