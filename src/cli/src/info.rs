//! `info`, `devices`, `schema` and `tools` - read the container contract.

use anyhow::Result;
use serde_json::Value;

use crate::api::Api;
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

pub fn info(api: &Api, opts: &RunOptions) -> Result<i32> {
    let client_version = env!("CARGO_PKG_VERSION");
    let client_commit = env!("AIGAMETOOLS_GIT_SHA");
    let health = match api.get_json("/api/health") {
        Ok(health) => health,
        Err(error) => {
            println!("aigametools {client_version} (client, {client_commit})");
            println!("container: not reachable");
            println!("  {error}");
            return Ok(1);
        }
    };
    if opts.json {
        println!("{}", serde_json::to_string_pretty(&health)?);
        return Ok(0);
    }
    println!("aigametools {client_version} (client, {client_commit})");
    println!("api:        {}", api.base());
    for key in [
        "version",
        "commit",
        "mode",
        "workspace",
        "uploads_dir",
        "outputs_dir",
        "data_dir",
        "runtimes_dir",
    ] {
        if let Some(value) = health.get(key).and_then(Value::as_str) {
            println!("{:<11} {}", format!("{key}:"), value);
        }
    }
    if let Some(container_version) = health.get("version").and_then(Value::as_str) {
        if container_version != client_version {
            eprintln!(
                "warning: client {client_version} and container {container_version} differ; update the AppImage or run `aigametools update`"
            );
        }
    }
    if let Some(disk) = health.get("disk").filter(|value| !value.is_null()) {
        let free = disk.get("free").and_then(Value::as_u64).unwrap_or(0);
        let total = disk.get("total").and_then(Value::as_u64).unwrap_or(0);
        println!(
            "disk:       {} free of {}",
            human_size(free),
            human_size(total)
        );
    }
    if let Some(deps) = health.get("dependencies") {
        println!(
            "deps:       {} installed, {} missing, {} active",
            deps.get("installed").and_then(Value::as_u64).unwrap_or(0),
            deps.get("missing").and_then(Value::as_u64).unwrap_or(0),
            deps.get("active").and_then(Value::as_u64).unwrap_or(0),
        );
    }
    Ok(0)
}

pub fn devices(api: &Api, opts: &RunOptions) -> Result<i32> {
    let health = api.get_json("/api/health")?;
    let device = health.get("device").cloned().unwrap_or(Value::Null);
    if opts.json {
        println!("{}", serde_json::to_string_pretty(&device)?);
        return Ok(0);
    }
    let vendor = device
        .get("vendor")
        .and_then(Value::as_str)
        .unwrap_or("none");
    let gpu = device.get("gpu").and_then(Value::as_bool).unwrap_or(false);
    let arch = device.get("arch").and_then(Value::as_str).unwrap_or("");
    println!("CPU: always available");
    println!(
        "GPU: {} (vendor: {vendor}{})",
        if gpu { "yes" } else { "no" },
        if arch.is_empty() {
            String::new()
        } else {
            format!(", arch: {arch}")
        }
    );
    for key in ["kfd", "dri", "nvidia"] {
        let value = device.get(key).and_then(Value::as_bool).unwrap_or(false);
        println!("  {key:<7} {}", if value { "ok" } else { "missing" });
    }
    Ok(0)
}

pub fn schema(api: &Api, group: Option<&str>) -> Result<i32> {
    let mut config = api.get_json("/api/tools")?;
    if let Some(group) = group {
        let tools = config
            .get_mut("tools")
            .and_then(Value::as_object_mut)
            .ok_or_else(|| anyhow::anyhow!("tools.json contract has no tools object"))?;
        if !tools
            .keys()
            .any(|id| id.split('.').next() == Some(group))
        {
            anyhow::bail!("unknown group: {group}");
        }
        tools.retain(|id, _| id.split('.').next() == Some(group));
    }
    println!("{}", serde_json::to_string_pretty(&config)?);
    Ok(0)
}

pub fn tools(api: &Api, opts: &RunOptions) -> Result<i32> {
    let config = api.get_json("/api/tools")?;
    if opts.json {
        println!("{}", serde_json::to_string_pretty(&config)?);
        return Ok(0);
    }
    if let Some(tools) = config.get("tools").and_then(Value::as_object) {
        for (id, tool) in tools {
            let label = tool.get("label").and_then(Value::as_str).unwrap_or("");
            println!("{id:<18} {label}");
        }
    }
    Ok(0)
}
