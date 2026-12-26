//! `aigametools deps` - runtimes and weights installed inside the container.

use std::thread::sleep;
use std::time::{Duration, Instant};

use anyhow::{bail, Context, Result};
use serde_json::{json, Value};

use crate::api::Api;
use crate::help;
use crate::RunOptions;

pub fn run(api: &Api, rest: &[String], opts: &RunOptions) -> Result<i32> {
    let sub = rest.first().map(String::as_str).unwrap_or("status");
    let args = &rest.get(1..).unwrap_or(&[]);
    if matches!(sub, "help" | "-h" | "--help") {
        let topic = if sub == "help" {
            rest.get(1).map(String::as_str)
        } else {
            None
        };
        help::deps_help(topic);
        return Ok(0);
    }
    if args.iter().any(|arg| arg == "-h" || arg == "--help") {
        help::deps_help(Some(sub));
        return Ok(0);
    }
    match sub {
        "status" | "list" | "ls" => status(api, opts),
        "install" | "add" | "download" => install(api, args, opts),
        "remove" | "rm" | "uninstall" | "delete" => remove(api, args, opts),
        "cancel" | "pause" | "resume" => control(api, sub, args),
        other => bail!("unknown deps command: {other} (try `aigametools deps --help`)"),
    }
}

fn tool_arg(args: &[String]) -> Result<&str> {
    args.first()
        .map(String::as_str)
        .context("missing tool id (see `aigametools deps status`)")
}

fn opt_value<'a>(args: &'a [String], name: &str) -> Option<&'a str> {
    let mut index = 0;
    while index < args.len() {
        if args[index] == name && index + 1 < args.len() {
            return Some(args[index + 1].as_str());
        }
        if let Some(value) = args[index].strip_prefix(&format!("{name}=")) {
            return Some(value);
        }
        index += 1;
    }
    None
}

fn status(api: &Api, opts: &RunOptions) -> Result<i32> {
    let data = api.get_json("/api/dependencies")?;
    if opts.json {
        println!("{}", serde_json::to_string_pretty(&data)?);
        return Ok(0);
    }
    let tools = data
        .get("tools")
        .and_then(Value::as_array)
        .cloned()
        .unwrap_or_default();
    println!(
        "{:<18} {:<12} {:>10} {:>10}",
        "TOOL", "STATUS", "INSTALLED", "TOTAL"
    );
    for tool in tools {
        println!(
            "{:<18} {:<12} {:>10} {:>10}",
            tool.get("id").and_then(Value::as_str).unwrap_or("-"),
            tool.get("status").and_then(Value::as_str).unwrap_or("-"),
            human_size(
                tool.get("installed_size")
                    .and_then(Value::as_u64)
                    .unwrap_or(0)
            ),
            human_size(tool.get("total_size").and_then(Value::as_u64).unwrap_or(0)),
        );
    }
    if let Some(active) = data.get("active").filter(|value| !value.is_null()) {
        print_op(active);
    }
    if let Some(operations) = data.get("operations").and_then(Value::as_array) {
        for op in operations {
            let id = op.get("id").and_then(Value::as_str);
            let shown = data
                .get("active")
                .and_then(|active| active.get("id"))
                .and_then(Value::as_str);
            if id.is_some() && id == shown {
                continue;
            }
            print_op(op);
        }
    }
    if let Some(queue) = data.get("queue").and_then(Value::as_array) {
        for op in queue {
            print_op(op);
        }
    }
    Ok(0)
}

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

fn op_line(op: &Value) -> String {
    let tool = op.get("tool").and_then(Value::as_str).unwrap_or("-");
    let status = op.get("status").and_then(Value::as_str).unwrap_or("-");
    let progress = op.get("progress").and_then(Value::as_f64).unwrap_or(0.0);
    let step = op.get("step").and_then(Value::as_str).unwrap_or("");
    format!("{tool}: {status} {progress:.0}% {step}")
}

fn print_op(op: &Value) {
    println!(
        "
{}",
        op_line(op)
    );
}

fn install(api: &Api, args: &[String], opts: &RunOptions) -> Result<i32> {
    let tool = tool_arg(args)?;
    let parts = opt_value(args, "--parts").unwrap_or("all");
    let token = opt_value(args, "--token")
        .map(str::to_string)
        .or_else(|| std::env::var("HF_TOKEN").ok());
    api.check_compat()?;
    let mut body = json!({"parts": parts});
    if let Some(token) = token {
        body["token"] = Value::String(token.to_string());
    }
    let response = api.post_json(&format!("/api/dependencies/{tool}/install"), &body)?;
    follow_op(api, &response, tool, opts)
}

fn remove(api: &Api, args: &[String], opts: &RunOptions) -> Result<i32> {
    let tool = tool_arg(args)?;
    let parts = opt_value(args, "--parts").unwrap_or("all");
    let purge = args.iter().any(|arg| arg == "--purge");
    api.check_compat()?;
    let response = api.post_json(
        &format!("/api/dependencies/{tool}/remove"),
        &json!({"parts": parts, "purge": purge}),
    )?;
    follow_op(api, &response, tool, opts)
}

fn control(api: &Api, action: &str, args: &[String]) -> Result<i32> {
    let tool = tool_arg(args)?;
    let data = api.post_json(&format!("/api/dependencies/{tool}/{action}"), &json!({}))?;
    let matches: Vec<&Value> = op_candidates(&data)
        .into_iter()
        .filter(|item| item.get("tool").and_then(Value::as_str) == Some(tool))
        .collect();
    if matches.is_empty() {
        print_op(&data);
    } else {
        for op in matches {
            print_op(op);
        }
    }
    Ok(0)
}

fn op_candidates(data: &Value) -> Vec<&Value> {
    let mut candidates: Vec<&Value> = Vec::new();
    if let Some(operations) = data.get("operations").and_then(Value::as_array) {
        candidates.extend(operations.iter());
    } else if let Some(active) = data.get("active").filter(|value| !value.is_null()) {
        candidates.push(active);
    }
    for item in data
        .get("queue")
        .and_then(Value::as_array)
        .into_iter()
        .flatten()
    {
        candidates.push(item);
    }
    candidates
}

fn find_op_id(response: &Value, tool: &str) -> Option<String> {
    if let Some(id) = response.get("id").and_then(Value::as_str) {
        return Some(id.to_string());
    }
    op_candidates(response)
        .into_iter()
        .rev()
        .find(|item| item.get("tool").and_then(Value::as_str) == Some(tool))
        .and_then(|item| item.get("id"))
        .and_then(Value::as_str)
        .map(str::to_string)
}

fn follow_op(api: &Api, response: &Value, tool: &str, opts: &RunOptions) -> Result<i32> {
    let op_id = find_op_id(response, tool).context("the API did not return an operation id")?;
    let mut since: i64 = 0;
    let mut last_line = String::new();
    let deadline = Instant::now() + Duration::from_secs(24 * 60 * 60);
    let mut final_status = String::from("running");
    while Instant::now() < deadline {
        let data = api.get_json(&format!("/api/dependencies?since={since}"))?;
        let current = op_candidates(&data)
            .into_iter()
            .find(|item| item.get("id").and_then(Value::as_str) == Some(op_id.as_str()));
        if let Some(current) = current {
            if let Some(log_seq) = current.get("log_seq").and_then(Value::as_i64) {
                since = since.max(log_seq);
            }
            for line in current
                .get("logs")
                .and_then(Value::as_array)
                .cloned()
                .unwrap_or_default()
            {
                let text = line.as_str().unwrap_or("");
                if opts.json {
                    eprintln!("{text}");
                } else {
                    println!("{text}");
                }
            }
            if !opts.json {
                let line = op_line(current);
                if line != last_line {
                    println!("{line}");
                    last_line = line;
                }
            }
            final_status = current
                .get("status")
                .and_then(Value::as_str)
                .unwrap_or("running")
                .to_string();
        } else {
            let history = data
                .get("history")
                .and_then(Value::as_array)
                .cloned()
                .unwrap_or_default();
            if let Some(finished) = history
                .iter()
                .find(|entry| entry.get("id").and_then(Value::as_str) == Some(op_id.as_str()))
            {
                final_status = finished
                    .get("status")
                    .and_then(Value::as_str)
                    .unwrap_or("done")
                    .to_string();
                if opts.json {
                    println!("{}", serde_json::to_string_pretty(finished)?);
                } else {
                    print_op(finished);
                }
                break;
            }
            if op_candidates(&data).is_empty() {
                final_status = "done".to_string();
                break;
            }
        }
        sleep(Duration::from_millis(500));
    }
    Ok(if final_status == "done" || final_status == "installed" {
        0
    } else {
        1
    })
}
