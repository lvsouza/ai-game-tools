//! Help texts. Per-tool options are generated from `tools.json` so the
//! documentation cannot drift from the API contract.

use crate::args::{type_label, Field, ToolConfig, ToolsConfig};
use crate::commands;

pub fn main_help() {
    println!(
        r#"aigametools - local AI generation in a Docker container

USAGE
  aigametools <group> <action> [options]
  aigametools jobs <command>
  aigametools deps <command>
  aigametools --py <script.py|code> [options]
  aigametools ui [--open]

FIRST RUN
  aigametools setup
      Creates ~/.aigametools, starts the container, links this binary and adds it to PATH.

GROUPS
  audio speak|music|effect          speech, music and sound effects
  image create|edit                image generation and editing
  model3d create|shape|texture|background    image to 3D
  mesh cleanup|lod                 mesh post-processing
  rig create                       automatic rigging
  animation create|ardy            animation retargeting and ARDY text-to-motion

OUTPUT
  -o PATH   where to save the result (default: ./).
            A directory receives every artifact by name; a file path receives
            the primary artifact and the others beside it.

OTHER
  aigametools help <group>          options for each group
  aigametools jobs list|show|logs|cancel|delete|download
  aigametools deps status|install|remove
  aigametools --py FILE|CODE [--project DIR] [--requirements FILE]
                [--with PKG]... [--offline] [--no-install]
                [--timeout S] [--memory MB] [--cpu N] [--quiet]
                [--no-download] [-o PATH] [-- ARGS...]
      Runs Python inside the container with the aigametools SDK available.
      Logs/errors stream live to stdout/stderr and artifacts are downloaded
      according to -o/--no-download.
  aigametools schema [group]        tool contract (tools.json)
  aigametools info [--json]         container and version information
  aigametools devices               GPU visible to the container
  aigametools ui [--open]           open the web interface in the browser
  aigametools setup [--image IMG] [--port N]
  aigametools update [--image IMG]  refresh PATH, pull the matching image and recreate the container
  aigametools unsetup [--purge]
  aigametools version              client version and build commit

EXAMPLES
  aigametools audio speak --text "Hello there" --language en -o speech.wav
  aigametools audio music --prompt "instrumental rock" --duration 60 -o music.wav
  aigametools image create --prompt "a red fox" -o fox.png
  aigametools model3d create photo.png -o model.glb
  aigametools mesh cleanup model.glb -o model_clean.glb
  aigametools jobs list

Everything runs inside the container: this CLI only sends jobs and downloads
the results. State: ~/.aigametools/state   Workspace: ~/.aigametools/workspace"#
    );
}

pub fn group_help(group: &str, config: &ToolsConfig) {
    let specs = commands::specs_for_group(group);
    if specs.is_empty() {
        main_help();
        return;
    }
    println!("aigametools {group} - local generation\n");
    println!("ACTIONS");
    for spec in specs {
        let tool = config.tools.get(spec.tool);
        let label = tool
            .and_then(|tool| tool.label.clone())
            .unwrap_or_else(|| spec.tool.to_string());
        let aliases = if spec.aliases.is_empty() {
            String::new()
        } else {
            format!("  (aliases: {})", spec.aliases.join(", "))
        };
        println!("  {:<12} {}{}", spec.action, label, aliases);
    }
    println!("\nOPTIONS");
    println!("  aigametools {group} <action> --help   options of one action");
    println!("  -o PATH                              output destination (default: ./)");
    println!("  --json --detach --no-download --force  job/output controls");
}

fn print_field(field: &Field) {
    let positional = field.positional.unwrap_or(false);
    let required = field.required.unwrap_or(false);
    let kind = type_label(field);
    let label = field.label.clone().unwrap_or_else(|| field.name.clone());
    let suffix = if required { " (required)" } else { "" };
    if positional {
        let upper = field.name.to_uppercase();
        println!("  {:<10} {:<8} {}{}", upper, kind, label, suffix);
        return;
    }
    let flag = field
        .arg
        .clone()
        .unwrap_or_else(|| format!("--{}", field.name.replace('_', "-")));
    let repeat = if field.repeat.unwrap_or(false) {
        " [repeatable]"
    } else {
        ""
    };
    if kind.is_empty() {
        println!("  {:<24} {}{}{}", flag, label, repeat, suffix);
    } else {
        println!("  {:<24} {:<8} {}{}{}", flag, kind, label, repeat, suffix);
    }
}

pub fn tool_help(action: &str, tool: &ToolConfig) {
    let label = tool.label.clone().unwrap_or_default();
    println!("aigametools {action} - {label}\n");
    if let Some(ui) = &tool.ui {
        if let Some(tagline) = &ui.tagline {
            println!("{tagline}\n");
        }
    }
    println!("FIELDS");
    for field in &tool.fields {
        print_field(field);
    }
    println!(
        r#"
GENERAL
  -o PATH        output destination (default: ./)
  --json         machine-readable result (logs go to stderr)
  --detach       create the job and return immediately
  --no-download  keep the result only in the container workspace
  --force        overwrite an existing output file
  --advanced "FLAGS"  extra engine flags forwarded verbatim

Files are uploaded to the container; results are downloaded from it.
"#
    );
}

pub fn jobs_help() {
    println!(
        r#"aigametools jobs - jobs and assets kept by the container

USAGE
  aigametools jobs list [--limit N] [--terminal]
  aigametools jobs show ID [--json]
  aigametools jobs logs ID
  aigametools jobs cancel ID
  aigametools jobs delete ID [--keep-files]
  aigametools jobs download ID [-o PATH] [--force]

Jobs are shared with the web UI. `delete` removes the job assets from the
container workspace; files already downloaded by the user are not touched."#
    );
}

pub fn deps_help() {
    println!(
        r#"aigametools deps - runtimes and weights installed in the container

USAGE
  aigametools deps status
  aigametools deps install TOOL [--parts runtime,models] [--token TOKEN]
  aigametools deps remove TOOL [--parts runtime,models] [--purge]
  aigametools deps cancel TOOL
  aigametools deps pause TOOL
  aigametools deps resume TOOL

The download happens inside the container; nothing is installed on the host."#
    );
}
