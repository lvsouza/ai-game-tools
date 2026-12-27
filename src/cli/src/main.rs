//! aigametools - command line client for the aigametools container.

mod api;
mod args;
mod config;
mod deps;
mod download;
mod help;
mod info;
mod jobs;
mod platform;
mod py;
mod setup;

use anyhow::{bail, Result};

use api::Api;
use config::Config;

#[derive(Clone, Debug, Default)]
pub struct RunOptions {
    pub json: bool,
    pub no_download: bool,
    pub force: bool,
    pub output: Option<String>,
}

fn take_globals(argv: &mut Vec<String>) -> RunOptions {
    let mut opts = RunOptions::default();
    let mut rest = Vec::new();
    let mut index = 0;
    while index < argv.len() {
        match argv[index].as_str() {
            "--" => {
                rest.extend(argv[index..].iter().cloned());
                break;
            }
            "--py" | "py" | "--python" | "python" => {
                rest.extend(argv[index..].iter().cloned());
                break;
            }
            "--json" => opts.json = true,
            "--no-download" => opts.no_download = true,
            "--force" => opts.force = true,
            other => rest.push(other.to_string()),
        }
        index += 1;
    }
    *argv = rest;
    opts
}

fn wants_help(args: &[String]) -> bool {
    args.iter().any(|arg| arg == "-h" || arg == "--help")
}

fn flag_value(args: &[String], name: &str) -> Option<String> {
    let mut index = 0;
    while index < args.len() {
        if args[index] == name && index + 1 < args.len() {
            return Some(args[index + 1].clone());
        }
        if let Some(value) = args[index].strip_prefix(&format!("{name}=")) {
            return Some(value.to_string());
        }
        index += 1;
    }
    None
}

fn dispatch(argv: &[String], opts: &RunOptions) -> Result<i32> {
    let Some(command) = argv.first().map(String::as_str) else {
        help::main_help();
        return Ok(0);
    };
    let rest = &argv[1..];
    match command {
        "help" | "-h" | "--help" => {
            let config = args::load()?;
            help::run_help(rest, &config)
        }
        "version" | "-V" | "--version" => {
            if wants_help(rest) {
                println!("{}", help::version_help());
                return Ok(0);
            }
            println!(
                "{} ({})",
                env!("CARGO_PKG_VERSION"),
                env!("AIGAMETOOLS_GIT_SHA")
            );
            Ok(0)
        }
        "setup" | "install" => {
            if wants_help(rest) {
                println!("{}", help::setup_help());
                return Ok(0);
            }
            setup::setup(&setup::SetupOptions {
                image: flag_value(rest, "--image"),
                port: flag_value(rest, "--port").and_then(|value| value.parse().ok()),
            })?;
            Ok(0)
        }
        "update" | "upgrade" => {
            if wants_help(rest) {
                println!("{}", help::update_help());
                return Ok(0);
            }
            setup::update(flag_value(rest, "--image").as_deref())?;
            Ok(0)
        }
        "unsetup" | "uninstall" => {
            if wants_help(rest) {
                println!("{}", help::unsetup_help());
                return Ok(0);
            }
            setup::unsetup(rest.iter().any(|arg| arg == "--purge"))?;
            Ok(0)
        }
        "ui" | "web" => {
            if wants_help(rest) {
                println!("{}", help::ui_help());
                return Ok(0);
            }
            setup::ui(rest.iter().any(|arg| arg == "--open"))?;
            Ok(0)
        }
        "deps" | "dependencies" => {
            let config = Config::load();
            deps::run(&Api::new(&config.api_url), rest, opts)
        }
        "jobs" => {
            let config = Config::load();
            jobs::run(&Api::new(&config.api_url), rest, opts)
        }
        "--py" | "py" | "--python" | "python" => {
            let config = Config::load();
            py::run(&Api::new(&config.api_url), rest, opts)
        }
        "schema" => {
            if wants_help(rest) {
                println!("{}", help::schema_help());
                return Ok(0);
            }
            let config = Config::load();
            info::schema(&Api::new(&config.api_url), rest.first().map(String::as_str))
        }
        "info" => {
            if wants_help(rest) {
                println!("{}", help::info_help());
                return Ok(0);
            }
            let config = Config::load();
            info::info(&Api::new(&config.api_url), opts)
        }
        "devices" => {
            if wants_help(rest) {
                println!("{}", help::devices_help());
                return Ok(0);
            }
            let config = Config::load();
            info::devices(&Api::new(&config.api_url), opts)
        }
        "tools" | "list" => {
            if wants_help(rest) {
                println!("{}", help::tools_help());
                return Ok(0);
            }
            let config = Config::load();
            info::tools(&Api::new(&config.api_url), opts)
        }
        other => bail!("unknown command: {other} (use `aigametools help`)"),
    }
}

fn restore_sigpipe() {
    #[cfg(unix)]
    unsafe {
        libc::signal(libc::SIGPIPE, libc::SIG_DFL);
    }
}

fn main() {
    restore_sigpipe();
    let mut argv: Vec<String> = std::env::args().skip(1).collect();
    let opts = take_globals(&mut argv);
    let code = match dispatch(&argv, &opts) {
        Ok(code) => code,
        Err(error) => {
            eprintln!("error: {error:#}");
            1
        }
    };
    std::process::exit(code);
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn generation_groups_are_removed() {
        let opts = RunOptions::default();
        for argv in [
            vec!["audio", "speak"],
            vec!["image", "create"],
            vec!["model3d", "create"],
            vec!["mesh", "cleanup"],
            vec!["rig", "create"],
            vec!["animation", "ardy"],
            vec!["vegetation", "create"],
        ] {
            let args: Vec<String> = argv.into_iter().map(str::to_string).collect();
            let error = dispatch(&args, &opts).expect_err("removed command must fail");
            assert!(
                error.to_string().contains("unknown command"),
                "unexpected error: {error}"
            );
        }
    }
}
