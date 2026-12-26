//! Help texts. Per-tool parameters, runtimes and examples are generated from
//! `tools.json`, `dependencies.json` and the versioned help topic files.

use std::collections::BTreeSet;

use anyhow::{bail, Result};
use serde_json::Value;

use crate::args::{type_label, Field, ToolConfig, ToolsConfig};
use crate::commands;

const DEPENDENCIES_JSON: &str = include_str!(concat!(
    env!("CARGO_MANIFEST_DIR"),
    "/../installer/dependencies.json"
));

const TOPICS: &[(&str, &str)] = &[
    ("overview", include_str!(concat!(env!("CARGO_MANIFEST_DIR"), "/../lib/help/overview.md"))),
    ("runtimes", include_str!(concat!(env!("CARGO_MANIFEST_DIR"), "/../lib/help/runtimes.md"))),
    ("queue", include_str!(concat!(env!("CARGO_MANIFEST_DIR"), "/../lib/help/queue.md"))),
    ("scripts", include_str!(concat!(env!("CARGO_MANIFEST_DIR"), "/../lib/help/scripts.md"))),
    ("sdk", include_str!(concat!(env!("CARGO_MANIFEST_DIR"), "/../lib/help/sdk.md"))),
    ("steps", include_str!(concat!(env!("CARGO_MANIFEST_DIR"), "/../lib/help/steps.md"))),
    ("artifacts", include_str!(concat!(env!("CARGO_MANIFEST_DIR"), "/../lib/help/artifacts.md"))),
    ("env", include_str!(concat!(env!("CARGO_MANIFEST_DIR"), "/../lib/help/env.md"))),
    ("errors", include_str!(concat!(env!("CARGO_MANIFEST_DIR"), "/../lib/help/errors.md"))),
    ("examples", include_str!(concat!(env!("CARGO_MANIFEST_DIR"), "/../lib/help/examples.md"))),
    ("libraries", include_str!(concat!(env!("CARGO_MANIFEST_DIR"), "/../lib/help/libraries.md"))),
    ("bpy", include_str!(concat!(env!("CARGO_MANIFEST_DIR"), "/../lib/help/bpy.md"))),
    ("ffmpeg", include_str!(concat!(env!("CARGO_MANIFEST_DIR"), "/../lib/help/ffmpeg.md"))),
];

const EXAMPLES: &[(&str, &str)] = &[
    ("audio_trim.py", include_str!(concat!(env!("CARGO_MANIFEST_DIR"), "/../lib/help/examples/audio_trim.py"))),
    ("bpy_adjust.py", include_str!(concat!(env!("CARGO_MANIFEST_DIR"), "/../lib/help/examples/bpy_adjust.py"))),
    ("deps_assets_downloads.py", include_str!(concat!(env!("CARGO_MANIFEST_DIR"), "/../lib/help/examples/deps_assets_downloads.py"))),
    ("errors_and_retry.py", include_str!(concat!(env!("CARGO_MANIFEST_DIR"), "/../lib/help/examples/errors_and_retry.py"))),
    ("image_to_lod_rig_animation.py", include_str!(concat!(env!("CARGO_MANIFEST_DIR"), "/../lib/help/examples/image_to_lod_rig_animation.py"))),
    ("model_shape_texture.py", include_str!(concat!(env!("CARGO_MANIFEST_DIR"), "/../lib/help/examples/model_shape_texture.py"))),
    ("queue_fifo.py", include_str!(concat!(env!("CARGO_MANIFEST_DIR"), "/../lib/help/examples/queue_fifo.py"))),
    ("requirements_offline.py", include_str!(concat!(env!("CARGO_MANIFEST_DIR"), "/../lib/help/examples/requirements_offline.py"))),
    ("validation_loop.py", include_str!(concat!(env!("CARGO_MANIFEST_DIR"), "/../lib/help/examples/validation_loop.py"))),
];

fn deps_config() -> Value {
    serde_json::from_str(DEPENDENCIES_JSON).unwrap_or(Value::Null)
}

fn value_text(value: &Value) -> String {
    match value {
        Value::String(text) => text.clone(),
        Value::Bool(flag) => flag.to_string(),
        Value::Null => "null".to_string(),
        Value::Array(items) => items.iter().map(value_text).collect::<Vec<_>>().join(", "),
        other => other.to_string(),
    }
}

fn wrap_lines(text: &str, width: usize, indent: &str) -> String {
    let mut out = String::new();
    for raw in text.lines() {
        if raw.trim().is_empty() {
            out.push('\n');
            continue;
        }
        let mut line = String::new();
        for word in raw.split_whitespace() {
            if !line.is_empty() && line.len() + 1 + word.len() > width {
                out.push_str(indent);
                out.push_str(&line);
                out.push('\n');
                line.clear();
            }
            if !line.is_empty() {
                line.push(' ');
            }
            line.push_str(word);
        }
        if !line.is_empty() {
            out.push_str(indent);
            out.push_str(&line);
            out.push('\n');
        }
    }
    out
}

fn examples_list() -> String {
    EXAMPLES
        .iter()
        .map(|(name, _)| format!("  {name}"))
        .collect::<Vec<_>>()
        .join("\n")
}

pub fn main_help() {
    if let Ok(config) = crate::args::load() {
        print!("{}", main_help_text(&config));
    }
}

pub fn main_help_text(config: &ToolsConfig) -> String {
    let mut out = String::new();
    out.push_str(
        r#"aigametools - local AI generation in a Docker container

USAGE
  aigametools <group> <action> [options]
  aigametools jobs <command>
  aigametools deps <command>
  aigametools py <script.py|code> [options]   (alias: --py)
  aigametools help [topic]
  aigametools ui [--open]

HOW IT WORKS
  So the host CLI is a thin Rust client; it talks over loopback HTTP to the
  container server. Tool runtimes, model weights, Blender, FFmpeg and Python
  script execution all live inside the container. Every generation becomes a
  job in one serialized FIFO queue (one heavy task at a time). Python scripts
  can create those jobs through the aigametools SDK; the script run itself is
  recorded under /api/scripts and does not enter job history.

DISCOVERY
  aigametools help tools                  all tools and how to inspect them
  aigametools help <group>                actions in a group
  aigametools help <group> <action>       full parameter reference + examples
  aigametools help runtimes               engines/runtimes behind the tools
  aigametools help overview|queue|scripts|sdk|steps|artifacts|env|errors|examples
  aigametools py --help                   Python SDK and script guide (alias: --py)
  aigametools py --help tool image.create
  aigametools py --help examples [name]
  aigametools schema [group]             raw tools.json contract

GROUPS
"#,
    );
    for group in commands::GROUPS {
        let actions = commands::specs_for_group(group)
            .iter()
            .map(|spec| spec.action)
            .collect::<Vec<_>>()
            .join("|");
        out.push_str(&format!("  {:<10} {actions}\n", group));
    }
    out.push_str(
        r#"
TOOLS AVAILABLE
"#,
    );
    for (id, tool) in &config.tools {
        let label = tool.label.clone().unwrap_or_default();
        let client = if tool.is_client_side() { " [browser UI only]" } else { "" };
        out.push_str(&format!("  {id:<18} {}{}\n", label, client));
    }
    out.push_str(
        r#"
OUTPUT
  -o PATH       where to save artifacts (default: ./). A directory receives each
                artifact by name; a file path receives the primary artifact and
                the others beside it.
  --no-download keep results only in the container workspace
  --force       overwrite existing files
  --json        machine-readable job result (logs to stderr)
  --detach      create the job and return immediately
  --advanced "FLAGS"  extra engine flags forwarded verbatim

NOTE: native generation commands (audio/image/model3d/mesh/rig/animation)
are deprecated; use `aigametools py` for asset generation. Administrative
commands remain supported.

COMMANDS
  aigametools setup [--image IMG] [--port N]
  aigametools update [--image IMG]
  aigametools unsetup [--purge]
  aigametools ui [--open]
  aigametools jobs list|show|logs|cancel|delete|download
  aigametools deps status|install|remove|cancel|pause|resume
  aigametools schema [group]
  aigametools tools
  aigametools info [--json]
  aigametools devices
  aigametools version
  aigametools help [topic]
  aigametools py <script.py|code> [options]   (alias: --py)

PYTHON SCRIPTS
  aigametools py pipeline.py [--project DIR] [--requirements FILE]
                [--with PKG]... [--offline] [--no-install]
                [--timeout S] [--memory MB] [--cpu N] [--quiet]
                [--no-download] [-o PATH] [-- ARGS...]
  The script runs inside the container with `import aigametools` available.
  stdout/stderr stream live; exit code is the Python exit code. Use
  `aigametools py --help` for the complete SDK, steps, queue, bpy and
  examples guide.

TOPICS (use `aigametools help <topic>`)
  overview   runtimes  queue  scripts  sdk  steps  libraries  bpy  ffmpeg
  artifacts  env       errors examples

EXAMPLES
  aigametools audio speak --text "Hello there" --language en -o speech.wav
  aigametools image create --prompt "a red fox" -o fox.png
  aigametools model3d create photo.png -o model.glb
  aigametools mesh cleanup model.glb -o model_clean.glb
  aigametools py pipeline.py -o out/
  aigametools py --help tool image.create
  aigametools py --help examples

State: ~/.aigametools/state   Workspace: ~/.aigametools/workspace
"#,
    );
    out
}

fn render_field(field: &Field) -> String {
    let positional = field.positional.unwrap_or(false);
    let required = field.required.unwrap_or(false);
    let label = field.label.clone().unwrap_or_else(|| field.name.clone());
    let kind = if field.kind == "checkbox" { "FLAG" } else { type_label(field) };
    let name = if positional {
        format!("<{}>", field.name.to_uppercase())
    } else {
        field
            .arg
            .clone()
            .unwrap_or_else(|| format!("--{}", field.name.replace('_', "-")))
    };
    let mut flags = Vec::new();
    if required {
        flags.push("required".to_string());
    } else {
        flags.push("optional".to_string());
    }
    if field.repeat.unwrap_or(false) {
        flags.push("repeatable".to_string());
    }
    if field.hidden.unwrap_or(false) {
        flags.push("hidden in UI; accepted by CLI/SDK".to_string());
    }
    let mut out = format!("  {name:<26} {kind:<7} {label} ({})\n", flags.join(", "));
    let mut descriptions = Vec::new();
    if let Some(text) = &field.help {
        if !text.trim().is_empty() {
            descriptions.push(text.clone());
        }
    }
    if let Some(text) = &field.tooltip {
        if !text.trim().is_empty() && !descriptions.contains(text) {
            descriptions.push(text.clone());
        }
    }
    for text in descriptions {
        out.push_str(&wrap_lines(&text, 84, "        "));
    }
    let mut details = Vec::new();
    if let Some(value) = &field.default {
        details.push(format!("default: {}", value_text(value)));
    }
    if field.min.is_some() || field.max.is_some() || field.step.is_some() {
        let min = field.min.as_ref().map(value_text).unwrap_or_else(|| "-".to_string());
        let max = field.max.as_ref().map(value_text).unwrap_or_else(|| "-".to_string());
        let step = field.step.as_ref().map(value_text);
        details.push(match step {
            Some(step) => format!("range: {min}..{max} (step {step})"),
            None => format!("range: {min}..{max}"),
        });
    }
    if let Some(options) = &field.options {
        let rendered = options
            .iter()
            .map(|option| {
                let key = option_text_key(option);
                match field.option_labels.get(&key) {
                    Some(label) if label != &key => format!("{key} ({label})"),
                    _ => key,
                }
            })
            .collect::<Vec<_>>()
            .join(", ");
        details.push(format!("allowed: {rendered}"));
    }
    if !field.datalist.is_empty() {
        details.push(format!("examples: {}", field.datalist.join(", ")));
    }
    if let Some(placeholder) = &field.placeholder {
        details.push(format!("placeholder: {placeholder}"));
    }
    if let Some(accept) = &field.accept {
        details.push(format!("accepts: {accept}"));
    }
    if !field.requires_capabilities.is_empty() {
        details.push(format!(
            "requires capabilities: {}",
            field.requires_capabilities.join(", ")
        ));
    }
    if let Some(prefix) = &field.value_prefix {
        details.push(format!("value prefix: {prefix}"));
    }
    if let Some(false_arg) = &field.false_arg {
        details.push(format!("false value flag: {false_arg}"));
    }
    if !details.is_empty() {
        out.push_str(&wrap_lines(&details.join("; "), 84, "        "));
    }
    out
}

fn option_text_key(value: &Value) -> String {
    value_text(value)
}

fn runtime_ids(tool: &ToolConfig) -> Vec<String> {
    let mut seen = BTreeSet::new();
    let mut out = Vec::new();
    let mut add = |id: &str| {
        if !id.is_empty() && seen.insert(id.to_string()) {
            out.push(id.to_string());
        }
    };
    if let Some(exec) = &tool.exec {
        if let Some(id) = &exec.tool {
            add(id);
        }
    }
    if let Some(steps) = &tool.pipeline {
        for step in steps {
            if let Some(exec) = &step.exec {
                if let Some(id) = &exec.tool {
                    add(id);
                }
            }
        }
    }
    out
}

fn hardware_text(value: &Value) -> String {
    let mut parts = Vec::new();
    if let Some(compute) = value.get("compute").and_then(Value::as_str) {
        parts.push(format!("compute: {compute}"));
    }
    if let Some(backends) = value.get("backends").and_then(Value::as_array) {
        let list = backends.iter().filter_map(Value::as_str).collect::<Vec<_>>().join(", ");
        if !list.is_empty() {
            parts.push(format!("backends: {list}"));
        }
    }
    if let Some(vram) = value.get("min_vram_gb").and_then(Value::as_u64) {
        parts.push(format!("min VRAM: {vram} GB"));
    }
    if let Some(ram) = value.get("min_ram_gb").and_then(Value::as_u64) {
        parts.push(format!("min RAM: {ram} GB"));
    }
    if let Some(note) = value.get("note").and_then(Value::as_str) {
        if !note.is_empty() {
            parts.push(note.to_string());
        }
    }
    if parts.is_empty() {
        "n/a".to_string()
    } else {
        parts.join("; ")
    }
}

fn render_runtime(id: &str, deps: &Value) -> String {
    if id == "ffmpeg" {
        return "  ffmpeg - FFmpeg (bundled in the container image; no deps install required)\n".to_string();
    }
    let Some(cfg) = deps.get("tools").and_then(|tools| tools.get(id)) else {
        return format!("  {id} - runtime metadata not declared in dependencies.json\n");
    };
    let label = cfg.get("label").and_then(Value::as_str).unwrap_or(id);
    let description = cfg.get("description").and_then(Value::as_str).unwrap_or("");
    let mut out = format!("  {id} - {label}\n");
    if !description.is_empty() {
        out.push_str(&wrap_lines(description, 84, "      "));
    }
    out.push_str(&format!(
        "      Install: aigametools deps install {id} [--parts runtime,models]\n"
    ));
    if let Some(requires) = cfg.get("requires").and_then(Value::as_array) {
        let list = requires.iter().filter_map(Value::as_str).collect::<Vec<_>>();
        if !list.is_empty() {
            out.push_str(&format!("      Requires: {}\n", list.join(", ")));
        }
    }
    if let Some(hardware) = cfg.get("hardware") {
        out.push_str(&format!("      Hardware: {}\n", hardware_text(hardware)));
    }
    if let Some(model) = cfg.get("model") {
        if let Some(name) = model.get("name").and_then(Value::as_str) {
            if !name.is_empty() {
                out.push_str(&format!("      Model: {name}\n"));
            }
        }
        if let Some(repo) = model.get("repo").and_then(Value::as_str) {
            if !repo.is_empty() {
                out.push_str(&format!("      Source: {repo}\n"));
            }
        }
        if let Some(license) = model.get("license").and_then(Value::as_str) {
            if !license.is_empty() {
                out.push_str(&wrap_lines(&format!("License: {license}"), 84, "      "));
            }
        }
    }
    let mut sizes = Vec::new();
    for part in ["runtime", "models"] {
        if let Some(part_cfg) = cfg.get(part) {
            let label = part_cfg.get("label").and_then(Value::as_str).unwrap_or(part);
            let size = part_cfg.get("size").and_then(Value::as_u64).unwrap_or(0);
            if size > 0 {
                sizes.push(format!("{label}: {:.1} MB", size as f64 / 1_000_000.0));
            } else {
                sizes.push(label.to_string());
            }
        }
    }
    if !sizes.is_empty() {
        out.push_str(&format!("      Parts: {}\n", sizes.join("; ")));
    }
    out
}

fn render_output_section(tool: &ToolConfig) -> String {
    let mut lines = Vec::new();
    if let Some(output) = &tool.output {
        let mut bits = Vec::new();
        if output.none.unwrap_or(false) {
            bits.push("no single output flag".to_string());
        }
        if let Some(ext) = &output.ext {
            bits.push(format!("default extension: {ext}"));
        }
        if let Some(glob) = &output.glob {
            bits.push(format!("primary glob: {glob}"));
        }
        if !output.globs.is_empty() {
            bits.push(format!("primary globs: {}", output.globs.join(", ")));
        }
        if let Some(field) = &output.ext_field {
            bits.push(format!("extension field: {field}"));
        }
        if !bits.is_empty() {
            lines.push(format!("  Output: {}", bits.join("; ")));
        }
    }
    if let Some(artifacts) = &tool.artifacts {
        for artifact in artifacts {
            let kind = artifact.kind.clone().unwrap_or_else(|| "file".to_string());
            let glob = artifact.glob.clone().unwrap_or_else(|| "*".to_string());
            let mut bits = vec![format!("type={kind}"), format!("glob={glob}")];
            if artifact.internal.unwrap_or(false) {
                bits.push("internal".to_string());
            }
            if let Some(role) = &artifact.role {
                bits.push(format!("role={role}"));
            }
            lines.push(format!("  Artifact: {}", bits.join("; ")));
        }
    }
    if lines.is_empty() {
        "  (see the server response for produced artifacts)\n".to_string()
    } else {
        lines.join("\n") + "\n"
    }
}

pub fn tool_help_text(action: &str, tool_id: &str, tool: &ToolConfig) -> String {
    let deps = deps_config();
    let label = tool.label.clone().unwrap_or_else(|| tool_id.to_string());
    let mut out = String::new();
    out.push_str(&format!("aigametools {action} - {label} ({tool_id})\n"));
    out.push_str("DEPRECATED CLI COMMAND: use Python in the container (`aigametools py`).\n\n");
    if let Some(description) = &tool.description {
        out.push_str(&wrap_lines(description, 88, ""));
        out.push('\n');
    }
    if let Some(ui) = &tool.ui {
        if let Some(tagline) = &ui.tagline {
            out.push_str(&wrap_lines(tagline, 88, ""));
            out.push('\n');
        }
    }
    let mut meta = Vec::new();
    if let Some(category) = &tool.category {
        meta.push(format!("category={category}"));
    }
    if let Some(stage) = &tool.stage {
        meta.push(format!("stage={stage}"));
    }
    if tool.is_client_side() {
        meta.push("browser UI only (not a container job or Python SDK tool)".to_string());
    }
    if tool.advanced.unwrap_or(false) {
        meta.push("advanced tool".to_string());
    }
    if !meta.is_empty() {
        out.push_str(&format!("{}\n\n", meta.join("; ")));
    }
    out.push_str("RUNTIME(S) BEHIND THIS TOOL\n");
    if tool.is_client_side() {
        out.push_str("  Browser-side tool: runs in the web UI, not through the container job queue.\n");
        if let Some(ui) = &tool.ui {
            if let Some(source) = &ui.source {
                if let Some(label) = &source.label {
                    out.push_str(&format!("  Source: {label}"));
                    if let Some(url) = &source.url {
                        out.push_str(&format!(" ({url})"));
                    }
                    out.push('\n');
                }
            }
        }
    } else {
        let runtimes = runtime_ids(tool);
        if runtimes.is_empty() {
            out.push_str("  (no runtime declared in tools.json)\n");
        } else {
            for id in runtimes {
                out.push_str(&render_runtime(&id, &deps));
            }
        }
    }
    if !tool.is_client_side() {
        out.push_str(
            "\nHOW IT WORKS\n  The CLI uploads input files to the container and creates a job.\n  The server validates file contents (accept / requires_capabilities),\n  queues the job in one serialized FIFO worker, executes the runtime(s)\n  above, inspects and publishes artifacts. The same job is visible in the\n  web UI history; Python scripts create identical jobs via the SDK.\n",
        );
        if tool.pipeline.is_some() {
            out.push_str("  This tool has a multi-step internal pipeline; some fields are\n  conditional on mode/input fields (see field notes below).\n");
        }
    }
    out.push_str("\nPARAMETERS\n");
    let groups: [(&str, &str); 3] = [
        ("primary", "Primary parameters"),
        ("advanced", "Advanced parameters"),
        ("other", "Other parameters"),
    ];
    for (group_key, title) in groups {
        let fields: Vec<&Field> = tool
            .fields
            .iter()
            .filter(|field| {
                let group = field.group.as_deref().unwrap_or("primary");
                if group_key == "other" {
                    group != "primary" && group != "advanced"
                } else {
                    group == group_key
                }
            })
            .collect();
        if fields.is_empty() {
            continue;
        }
        out.push_str(&format!("  -- {title} --\n"));
        for field in fields {
            out.push_str(&render_field(field));
        }
    }
    out.push_str("\nOUTPUTS\n");
    out.push_str(&render_output_section(tool));
    if let Some(docs) = &tool.docs {
        if !docs.notes.is_empty() {
            out.push_str("\nNOTES\n");
            for note in &docs.notes {
                out.push_str(&wrap_lines(&format!("  - {note}"), 88, "    "));
            }
        }
        if !docs.examples.is_empty() {
            out.push_str("\nEXAMPLES\n");
            for example in &docs.examples {
                out.push_str(&format!("  {}\n", example.title));
                if let Some(cli) = &example.cli {
                    out.push_str(&format!("    CLI:\n"));
                    for line in cli.lines() {
                        out.push_str(&format!("      $ {line}\n"));
                    }
                }
                if let Some(python) = &example.python {
                    out.push_str("    Python:\n");
                    for line in python.lines() {
                        out.push_str(&format!("      {line}\n"));
                    }
                }
                if let Some(advanced) = &example.advanced {
                    out.push_str("    Advanced Python:\n");
                    for line in advanced.lines() {
                        out.push_str(&format!("      {line}\n"));
                    }
                }
                out.push('\n');
            }
        }
        if !docs.see_also.is_empty() {
            out.push_str("SEE ALSO\n");
            for item in &docs.see_also {
                if item.starts_with("aigametools") {
                    out.push_str(&format!("  {item}\n"));
                } else if item.contains('.') {
                    out.push_str(&format!("  aigametools help {}\n", item.replace('.', " ")));
                } else {
                    out.push_str(&format!("  {item}\n"));
                }
            }
        }
    }
    out.push_str(
        "\nGENERAL OPTIONS\n  -o PATH        output destination (default: ./)\n  --json         machine-readable result (logs go to stderr)\n  --detach       create the job and return immediately\n  --no-download  keep results only in the container workspace\n  --force        overwrite existing output files\n  --advanced \"FLAGS\"  extra engine flags appended verbatim\n\nFiles are uploaded to the container; results are downloaded from it.\nFor Python usage and chained examples: aigametools py --help\n",
    );
    out
}

pub fn group_help(group: &str, config: &ToolsConfig) {
    print!("{}", group_help_text(group, config));
}

pub fn group_help_text(group: &str, config: &ToolsConfig) -> String {
    let specs = commands::specs_for_group(group);
    if specs.is_empty() {
        return main_help_text(config);
    }
    let mut out = format!(
        "aigametools {group} - local generation\nDEPRECATED CLI GROUP: use `aigametools py` (Python) instead; these commands remain for compatibility.\n\nACTIONS\n"
    );
    for spec in specs {
        let tool = config.tools.get(spec.tool);
        let label = tool
            .and_then(|tool| tool.label.clone())
            .unwrap_or_else(|| spec.tool.to_string());
        let description = tool
            .and_then(|tool| tool.description.clone())
            .unwrap_or_default();
        let aliases = if spec.aliases.is_empty() {
            String::new()
        } else {
            format!("  (aliases: {})", spec.aliases.join(", "))
        };
        out.push_str(&format!("  {:<12} {}{}\n", spec.action, label, aliases));
        if !description.is_empty() {
            out.push_str(&wrap_lines(&description, 78, "               "));
        }
        let runtimes = tool.map(runtime_ids).unwrap_or_default();
        if !runtimes.is_empty() {
            out.push_str(&format!("               runtime: {}\n", runtimes.join(", ")));
        }
    }
    out.push_str(
        "\nOPTIONS\n  aigametools <group> <action> --help   full parameters, runtimes and examples\n  -o PATH                               output destination (default: ./)\n  --json --detach --no-download --force  job/output controls\n  --advanced \"FLAGS\"                    extra engine flags\n\nDISCOVERY\n  aigametools help tools\n  aigametools help runtimes\n  aigametools --py --help\n",
    );
    out
}

pub fn tool_help_by_id(tool_id: &str, config: &ToolsConfig) -> Result<String> {
    let Some(tool) = config.tools.get(tool_id) else {
        bail!(
            "unknown tool: {tool_id} (use `aigametools help tools` to list tools)"
        );
    };
    let action = commands::COMMANDS
        .iter()
        .find(|spec| spec.tool == tool_id)
        .map(|spec| format!("{} {}", spec.group, spec.action))
        .unwrap_or_else(|| tool_id.replace('.', " "));
    Ok(tool_help_text(&action, tool_id, tool))
}

pub fn jobs_help(sub: Option<&str>) {
    print!("{}", jobs_help_text(sub));
}

pub fn jobs_help_text(sub: Option<&str>) -> String {
    let sub = sub.map(|value| match value {
        "ls" => "list",
        "info" => "show",
        "log" => "logs",
        "stop" => "cancel",
        "rm" | "remove" => "delete",
        "get" => "download",
        other => other,
    });
    let specific = match sub {
        Some("list") => "USAGE\n  aigametools jobs list [--limit N] [--terminal]\n\nLists jobs newest-first. --terminal shows only done/error/canceled/interrupted.\n--json is available as a global option (aigametools --json jobs list).",
        Some("show") => "USAGE\n  aigametools jobs show ID [--json]\n\nShows status, tool, title, timestamps, artifacts and error for one job.",
        Some("logs") => "USAGE\n  aigametools jobs logs ID\n\nStreams live job log lines from /api/jobs/{id}/stream until completion.",
        Some("cancel") => "USAGE\n  aigametools jobs cancel ID\n\nRequests cancellation: queued jobs become canceled; running processes get SIGTERM then SIGKILL.",
        Some("delete") => "USAGE\n  aigametools jobs delete ID [--keep-files]\n\nRemoves the job record. By default deletes container job files/artifacts; --keep-files keeps files. Files already downloaded to the host are never touched.",
        Some("download") => "USAGE\n  aigametools jobs download ID [-o PATH] [--force]\n\nDownloads published artifacts of a finished job to PATH (default ./). -o DIR/ saves by name; -o file uses the primary artifact path.",
        _ => "",
    };
    if !specific.is_empty() {
        return format!("{specific}\n");
    }
    r#"aigametools jobs - jobs and assets kept by the container

USAGE
  aigametools jobs list [--limit N] [--terminal]
  aigametools jobs show ID [--json]
  aigametools jobs logs ID
  aigametools jobs cancel ID
  aigametools jobs delete ID [--keep-files]
  aigametools jobs download ID [-o PATH] [--force]

Jobs are shared with the web UI and Python scripts. Script runs themselves and
their internal steps are NOT listed here; only real tool jobs (including those
created by a script) appear. `delete` removes assets from the container
workspace; files already downloaded to the host are not touched.

See also: aigametools help queue, aigametools help artifacts
Use `aigametools jobs <command> --help` for details of one command."#
        .to_string()
}

pub fn deps_help(sub: Option<&str>) {
    print!("{}", deps_help_text(sub));
}

pub fn deps_help_text(sub: Option<&str>) -> String {
    let sub = sub.map(|value| match value {
        "list" | "ls" => "status",
        "add" | "download" => "install",
        "rm" | "uninstall" | "delete" => "remove",
        other => other,
    });
    let specific = match sub {
        Some("status") => "USAGE\n  aigametools deps status\n\nLists every runtime/model package with status (installed/missing/partial), installed and total size, active operations and queue.",
        Some("install") => "USAGE\n  aigametools deps install TOOL [--parts runtime,models] [--token TOKEN]\n\nStarts downloading runtime and/or models inside the container. Required dependencies are queued first; TOOL is the dependency id from `deps status` (e.g. fluximage, trellis2model, meshtools, pipertts, ardy). --token is needed for gated models (e.g. DINOv3 for TRELLIS).",
        Some("remove") => "USAGE\n  aigametools deps remove TOOL [--parts runtime,models] [--purge]\n\nRemoves installed parts. Shared dependencies cannot be removed while a dependent is installed. --purge also deletes downloaded caches where supported.",
        Some("cancel") | Some("pause") | Some("resume") => "USAGE\n  aigametools deps <cancel|pause|resume> TOOL\n\nControls active/queued install operations of TOOL. Progress and logs are visible in the UI or deps status.",
        _ => "",
    };
    if !specific.is_empty() {
        return format!("{specific}\n");
    }
    r#"aigametools deps - runtimes and weights installed in the container

USAGE
  aigametools deps status
  aigametools deps install TOOL [--parts runtime,models] [--token TOKEN]
  aigametools deps remove TOOL [--parts runtime,models] [--purge]
  aigametools deps cancel TOOL
  aigametools deps pause TOOL
  aigametools deps resume TOOL

Downloads happen inside the container; nothing is installed on the host.
TOOL is a dependency id from `deps status`; see `aigametools help runtimes`
for what each runtime is, hardware requirements and which tools use it.
Use `aigametools deps <command> --help` for details."#
        .to_string()
}

pub fn schema_help() -> String {
    "aigametools schema - print the raw tools.json contract\n\nUSAGE\n  aigametools schema [group]\n  aigametools schema --help\n\nPrints tools.json (or only the tools of one group) with every field,\noptions, defaults, accept rules, capabilities and artifacts. This is the\nmachine-readable source used by the CLI help, UI and Python SDK.\n\nSee also: aigametools help tools, aigametools help <group> <action>".to_string()
}

pub fn info_help() -> String {
    "aigametools info - client and container version/health\n\nUSAGE\n  aigametools info [--json]\n\nShows CLI version/commit, API URL, container version, workspace paths,\ndisk usage and dependency summary. --json prints /api/health JSON.\nWarns when client and container versions differ.".to_string()
}

pub fn devices_help() -> String {
    "aigametools devices - GPU visibility inside the container\n\nUSAGE\n  aigametools devices [--json]\n\nShows CPU availability, detected GPU vendor/arch and device files\n(/dev/kfd, /dev/dri, nvidia). This is what the container runtimes see.".to_string()
}

pub fn tools_help() -> String {
    "aigametools tools - list tool ids and labels\n\nUSAGE\n  aigametools tools [--json]\n\nLists every tool in tools.json. For descriptions, runtimes, parameters and\nexamples use:\n  aigametools help tools\n  aigametools help <group>\n  aigametools help <group> <action>\n  aigametools py --help tool <tool_id>".to_string()
}

pub fn ui_help() -> String {
    "aigametools ui - show/open the web UI\n\nUSAGE\n  aigametools ui [--open]\n\nPrints the web UI URL served by the container. --open launches the default\nbrowser. The UI uses the same API, jobs queue and artifacts as the CLI.".to_string()
}

pub fn setup_help() -> String {
    "aigametools setup - first-run installation\n\nUSAGE\n  aigametools setup [--image IMG] [--port N]\n\nCreates ~/.aigametools (state/workspace/docker-compose.yml/.env), selects\nthe container image matching this CLI version, pulls it if needed, starts\nthe container, waits for /api/health and links this binary on PATH.\n--image overrides the image; --port sets the loopback API port.".to_string()
}

pub fn update_help() -> String {
    "aigametools update - update the container\n\nUSAGE\n  aigametools update [--image IMG]\n\nRefreshes PATH and pulls the container image matching this CLI version,\nthen recreates the container. Update the CLI binary separately to move the\nclient to a new version.".to_string()
}

pub fn unsetup_help() -> String {
    "aigametools unsetup - stop and remove installation\n\nUSAGE\n  aigametools unsetup [--purge]\n\nStops the container and removes the PATH link. --purge also deletes\n~/.aigametools (runtimes, weights, workspace and history).".to_string()
}

pub fn version_help() -> String {
    "aigametools version - client version and build commit\n\nUSAGE\n  aigametools version\n  aigametools -V | --version".to_string()
}

fn find_tool_target(rest: &[String], config: &ToolsConfig) -> Option<(String, String)> {
    if rest.is_empty() {
        return None;
    }
    let first = &rest[0];
    if config.tools.contains_key(first) {
        let action = commands::COMMANDS
            .iter()
            .find(|spec| spec.tool == first.as_str())
            .map(|spec| format!("{} {}", spec.group, spec.action))
            .unwrap_or_else(|| first.replace('.', " "));
        return Some((action, first.clone()));
    }
    if rest.len() >= 2 && commands::GROUPS.contains(&first.as_str()) {
        let group = first.as_str();
        let action_arg = &rest[1];
        if let Some(spec) = commands::resolve(group, action_arg) {
            return Some((format!("{group} {}", spec.action), spec.tool.to_string()));
        }
        if let Some(spec) = commands::COMMANDS
            .iter()
            .find(|spec| spec.group == group && spec.tool == action_arg)
        {
            return Some((format!("{group} {}", spec.action), spec.tool.to_string()));
        }
    }
    None
}

pub fn run_help(rest: &[String], config: &ToolsConfig) -> Result<i32> {
    if rest.is_empty() {
        print!("{}", main_help_text(config));
        return Ok(0);
    }
    let first = rest[0].as_str();
    if first == "all" {
        print!("{}", main_help_text(config));
        for (name, text) in TOPICS {
            print!("\n\n===== {name} =====\n\n{text}");
        }
        print!("\n\n===== tool reference =====\n\n");
        for (id, tool) in &config.tools {
            let action = commands::COMMANDS
                .iter()
                .find(|spec| spec.tool == id.as_str())
                .map(|spec| format!("{} {}", spec.group, spec.action))
                .unwrap_or_else(|| id.replace('.', " "));
            print!("{}", tool_help_text(&action, id, tool));
            print!("\n");
        }
        return Ok(0);
    }
    if first == "tool" {
        let rest = &rest[1..];
        let Some((_action, tool_id)) = find_tool_target(rest, config) else {
            bail!("missing or unknown tool (example: `aigametools help tool image.create`)");
        };
        print!("{}", tool_help_by_id(&tool_id, config)?);
        return Ok(0);
    }
    if first == "jobs" {
        print!("{}", jobs_help_text(rest.get(1).map(String::as_str)));
        return Ok(0);
    }
    if first == "deps" || first == "dependencies" {
        print!("{}", deps_help_text(rest.get(1).map(String::as_str)));
        return Ok(0);
    }
    if first == "py" || first == "python" {
        return run_py_help(&rest[1..], config);
    }
    if first == "schema" {
        print!("{}\n", schema_help());
        return Ok(0);
    }
    if first == "info" {
        print!("{}\n", info_help());
        return Ok(0);
    }
    if first == "devices" {
        print!("{}\n", devices_help());
        return Ok(0);
    }
    if first == "tools" || first == "list" {
        print!("{}\n", tools_help());
        return Ok(0);
    }
    if first == "ui" || first == "web" {
        print!("{}\n", ui_help());
        return Ok(0);
    }
    if first == "setup" || first == "install" {
        print!("{}\n", setup_help());
        return Ok(0);
    }
    if first == "update" || first == "upgrade" {
        print!("{}\n", update_help());
        return Ok(0);
    }
    if first == "unsetup" || first == "uninstall" {
        print!("{}\n", unsetup_help());
        return Ok(0);
    }
    if first == "version" {
        print!("{}\n", version_help());
        return Ok(0);
    }
    if let Some((name, text)) = TOPICS.iter().find(|(name, _)| *name == first) {
        if *name == "examples" {
            if let Some(example) = rest.get(1) {
                return print_example(example);
            }
        }
        print!("{text}\n");
        return Ok(0);
    }
    if commands::GROUPS.contains(&first) {
        if rest.len() >= 2 {
            if let Some(spec) = commands::resolve(first, rest[1].as_str()) {
                print!("{}", tool_help_by_id(spec.tool, config)?);
                return Ok(0);
            }
        }
        group_help(first, config);
        return Ok(0);
    }
    if config.tools.contains_key(first) {
        print!("{}", tool_help_by_id(first, config)?);
        return Ok(0);
    }
    bail!(
        "unknown help topic: {first}\nAvailable topics: {}\nOr use: aigametools help tool <tool_id> | aigametools help <group> [action]",
        TOPICS.iter().map(|(name, _)| *name).collect::<Vec<_>>().join(", ")
    )
}

pub fn print_example(example: &str) -> Result<i32> {
    if example == "all" {
        for (name, body) in EXAMPLES {
            println!("===== {name} =====\n{body}\n");
        }
        return Ok(0);
    }
    let normalized = if example.ends_with(".py") {
        example.to_string()
    } else {
        format!("{example}.py")
    };
    if let Some((name, body)) = EXAMPLES.iter().find(|(name, _)| *name == normalized) {
        println!("===== {name} =====\n{body}");
        Ok(0)
    } else {
        bail!(
            "unknown example: {example}\nAvailable examples:\n{}",
            examples_list()
        )
    }
}

fn py_quick_help() -> String {
    r#"aigametools py - run Python inside the container (alias: aigametools --py)

USAGE
  aigametools py <script.py|"code"> [options] [-- script args...]

OPTIONS
  --project DIR       project root uploaded to the container
                      (default: script directory, or cwd for inline code)
  --requirements FILE requirements.txt installed into a cached venv
  --with PKG          extra pip package (repeatable)
  --offline           pip install with --no-index
  --no-install        require an existing cached environment
  --timeout SECONDS   kill the script after timeout
  --memory MB         memory limit (container process; alias --memory-mb)
  --cpu N             CPU affinity limit (default: 1)
  --quiet             do not forward job/step logs from the SDK
  -o PATH             download run artifacts (same rules as jobs)
  --no-download       do not download artifacts
  --force             overwrite existing downloaded files
  --json              accepted for compatibility (--py output stays raw)
  --                  pass all remaining arguments to sys.argv

HOW IT WORKS
  The host CLI packs the project and uploads it to /api/scripts. The container
  unpacks it into an isolated workspace directory and runs python3 -u with the
  `aigametools` SDK available. stdout/stderr stream live; exit code is the
  Python exit code. No Python is required on the host.

  Tool calls create normal FIFO jobs visible in /api/jobs and history/assets.
  Internal steps (run.python / run.ffmpeg / run.blender) run in the same FIFO
  lane but are NOT jobs and never appear in history/assets. The script run
  itself is not in asset history.

PYTHON HELP TOPICS
  aigametools py --help overview      architecture and workflow
  aigametools py --help tools         modules and how to inspect fields
  aigametools py --help tool <id>     full tool reference (e.g. image.create)
  aigametools py --help sdk           SDK API, Job/Artifact/errors
  aigametools py --help scripts       CLI options, project/env/limits
  aigametools py --help steps         run.python / ffmpeg / blender(bpy)
  aigametools py --help queue         FIFO, steps vs jobs, history rules
  aigametools py --help artifacts     job/step/run outputs + validation
  aigametools py --help env           requirements, venv, offline, limits
  aigametools py --help runtimes      engines behind the tools
  aigametools py --help libraries     Python library docs + packages()
  aigametools py --help bpy           Blender/bpy scripts via run.blender
  aigametools py --help ffmpeg        FFmpeg step + audio.editor
  aigametools py --help errors        errors, exit codes, troubleshooting
  aigametools py --help examples      chained Python examples
  aigametools py --help all           everything

EXAMPLES
  aigametools py pipeline.py -o out/
  aigametools py "import aigametools; print(aigametools.audio.speak(text='Hi').status)"
  aigametools py pipeline.py -- arg1 --flag
  aigametools py --help tool image.create
  aigametools py --help examples image_to_lod_rig_animation
"#
    .to_string()
}

pub fn run_py_help(args: &[String], config: &ToolsConfig) -> Result<i32> {
    if args.is_empty() {
        print!("{}", py_quick_help());
        return Ok(0);
    }
    let first = args[0].as_str();
    if first == "all" {
        print!("{}", py_quick_help());
        for (name, text) in TOPICS {
            print!("\n\n===== {name} =====\n\n{text}");
        }
        print!("\n\n===== tool reference =====\n\n");
        for id in config.tools.keys() {
            print!("{}", tool_help_by_id(id, config)?);
            print!("\n");
        }
        return Ok(0);
    }
    if first == "tools" {
        let mut out = String::from(
            "Python SDK tools (`import aigametools`)\n\nModules/functions are generated from tools.json. Every tool field is a\nkeyword argument (or positional where declared); extra options: wait,\nquiet, timeout, advanced, raise_on_error, pipeline_id.\n\n",
        );
        let mut groups: std::collections::BTreeMap<String, Vec<(&str, &str)>> =
            std::collections::BTreeMap::new();
        for (id, tool) in &config.tools {
            let (group, action) = id.split_once('.').unwrap_or((id.as_str(), ""));
            groups
                .entry(group.to_string())
                .or_default()
                .push((action, tool.label.as_deref().unwrap_or(id.as_str())));
        }
        for (group, items) in groups {
            out.push_str(&format!("aigametools.{group}\n"));
            for (action, label) in items {
                let tool_id = format!("{group}.{action}");
                if config
                    .tools
                    .get(&tool_id)
                    .map(|tool| tool.is_client_side())
                    .unwrap_or(false)
                {
                    out.push_str(&format!("  {action:<14} {label} [browser UI only]\n"));
                } else {
                    out.push_str(&format!("  {action:<14} {label}\n"));
                }
            }
            out.push('\n');
        }
        out.push_str("Use `aigametools py --help tool <tool_id>` for full parameters,\nruntimes and examples (for example `image.create`).\n");
        print!("{out}");
        return Ok(0);
    }
    if first == "tool" || config.tools.contains_key(first) || commands::GROUPS.contains(&first) {
        let rest = if first == "tool" { &args[1..] } else { args };
        let Some((_action, tool_id)) = find_tool_target(rest, config) else {
            bail!("missing or unknown tool (example: `aigametools py --help tool image.create`)");
        };
        print!("{}", tool_help_by_id(&tool_id, config)?);
        return Ok(0);
    }
    if first == "examples" || first == "example" {
        if args.len() < 2 {
            if let Some((_, text)) = TOPICS.iter().find(|(name, _)| *name == "examples") {
                print!("{text}\n");
            }
            return Ok(0);
        }
        return print_example(args[1].as_str());
    }
    if let Some((_, text)) = TOPICS.iter().find(|(name, _)| *name == first) {
        print!("{text}\n");
        return Ok(0);
    }
    bail!(
        "unknown py help topic: {first}\nAvailable topics: {} | tools | tool <id> | examples [name] | all",
        TOPICS.iter().map(|(name, _)| *name).collect::<Vec<_>>().join(", ")
    )
}

#[cfg(test)]
mod tests {
    use super::*;

    fn config() -> ToolsConfig {
        crate::args::load().unwrap()
    }

    #[test]
    fn every_tool_has_complete_generated_help() {
        let config = config();
        for (id, tool) in &config.tools {
            let text = tool_help_by_id(id, &config).unwrap();
            assert!(text.contains(id), "tool id missing in help for {id}");
            assert!(text.contains("PARAMETERS"), "parameters missing for {id}");
            for field in &tool.fields {
                let flag = if field.positional.unwrap_or(false) {
                    format!("<{}>", field.name.to_uppercase())
                } else {
                    field
                        .arg
                        .clone()
                        .unwrap_or_else(|| format!("--{}", field.name.replace('_', "-")))
                };
                assert!(
                    text.contains(&flag),
                    "field {flag} missing in help for {id}"
                );
                let squeezed = text.split_whitespace().collect::<Vec<_>>().join(" ");
                if let Some(help) = &field.help {
                    let wanted = help.split_whitespace().collect::<Vec<_>>().join(" ");
                    assert!(
                        squeezed.contains(&wanted),
                        "field help text missing for {id}.{}",
                        field.name
                    );
                }
                if let Some(tooltip) = &field.tooltip {
                    let wanted = tooltip.split_whitespace().collect::<Vec<_>>().join(" ");
                    assert!(
                        squeezed.contains(&wanted),
                        "field tooltip missing for {id}.{}",
                        field.name
                    );
                }
            }
            let docs = tool.docs.as_ref().unwrap_or_else(|| panic!("docs missing for {id}"));
            assert!(!docs.examples.is_empty(), "examples missing for {id}");
            for example in &docs.examples {
                assert!(
                    text.contains(&example.title),
                    "example title missing in help for {id}"
                );
                if let Some(python) = &example.python {
                    assert!(
                        text.contains(python.lines().next().unwrap_or("")),
                        "python example missing for {id}"
                    );
                }
            }
            if !tool.is_client_side() {
                assert!(text.contains("RUNTIME(S) BEHIND THIS TOOL"), "runtime section missing for {id}");
                for runtime in runtime_ids(tool) {
                    assert!(
                        text.contains(&runtime),
                        "runtime {runtime} missing in help for {id}"
                    );
                }
            }
        }
    }

    #[test]
    fn help_topics_and_examples_are_embedded() {
        let config = config();
        for (name, text) in TOPICS {
            assert!(!text.trim().is_empty(), "empty topic {name}");
            let result = run_help(&[name.to_string()], &config);
            assert!(result.is_ok(), "help topic {name} failed");
        }
        for (name, text) in EXAMPLES {
            assert!(!text.trim().is_empty(), "empty example {name}");
            assert!(print_example(name).is_ok(), "example {name} not printable");
        }
    }

    #[test]
    fn py_help_covers_sdk_tools_and_examples() {
        let config = config();
        assert!(run_py_help(&[], &config).is_ok());
        let tools_help = py_quick_help();
        assert!(tools_help.contains("py --help tool"));
        assert!(run_py_help(&["tools".to_string()], &config).is_ok());
        for topic in ["overview", "sdk", "scripts", "steps", "queue", "artifacts", "env", "errors", "runtimes", "examples", "libraries", "bpy", "ffmpeg"] {
            assert!(
                TOPICS.iter().any(|(name, _)| *name == topic),
                "missing topic {topic}"
            );
            assert!(run_py_help(&[topic.to_string()], &config).is_ok());
        }
        assert!(run_py_help(&["tool".into(), "image.create".into()], &config).is_ok());
        assert!(run_py_help(&["examples".into()], &config).is_ok());
    }

    #[test]
    fn command_help_mentions_all_subcommands() {
        assert!(jobs_help_text(None).contains("download"));
        assert!(deps_help_text(None).contains("install"));
        assert!(schema_help().contains("tools.json"));
        let config = config();
        for group in commands::GROUPS {
            let text = group_help_text(group, &config);
            for spec in commands::specs_for_group(group) {
                assert!(
                    text.contains(spec.action),
                    "action {} missing from group {group} help",
                    spec.action
                );
            }
        }
    }
}
