//! `setup`, `update`, `unsetup` and `ui`: the host side of the installation.

use std::collections::BTreeMap;
use std::net::TcpListener;
use std::path::{Path, PathBuf};
use std::process::Command;
use std::time::{Duration, Instant};

use anyhow::{bail, Context, Result};

use crate::api::Api;
use crate::config::{self, Config};
use crate::platform;

pub const IMAGE_REPOSITORY: &str = "ghcr.io/lvsouza/ai-game-tools";
pub const CLIENT_VERSION: &str = env!("CARGO_PKG_VERSION");

pub fn image_for_version(version: &str) -> String {
    if version == "0.0.0" || version.contains("-dev") || version.contains("+dev") {
        format!("{IMAGE_REPOSITORY}:latest")
    } else {
        format!("{IMAGE_REPOSITORY}:{version}")
    }
}

pub fn default_image() -> String {
    image_for_version(CLIENT_VERSION)
}

fn resolve_image(explicit: Option<&str>) -> String {
    explicit
        .map(str::to_string)
        .or_else(|| {
            std::env::var("AIGAMETOOLS_IMAGE")
                .ok()
                .filter(|value| !value.trim().is_empty())
        })
        .unwrap_or_else(default_image)
}

fn run(command: &mut Command) -> Result<()> {
    let printable = format!("{command:?}");
    let status = command
        .status()
        .with_context(|| format!("running {printable}"))?;
    if !status.success() {
        bail!("command failed: {printable}");
    }
    Ok(())
}

fn output(command: &mut Command) -> Option<String> {
    let result = command.output().ok()?;
    if !result.status.success() {
        return None;
    }
    Some(String::from_utf8_lossy(&result.stdout).to_string())
}

fn compose(install: &Path, compose_file: &Path, args: &[&str]) -> Result<()> {
    for arg in args {
        if arg.is_empty() {
            bail!("empty compose argument");
        }
    }
    let mut command = Command::new("docker");
    command
        .arg("compose")
        .arg("--project-directory")
        .arg(install)
        .arg("-f")
        .arg(compose_file)
        .args(args);
    run(&mut command)
}

fn docker_ready() -> Result<()> {
    if output(Command::new("docker").arg("--version")).is_none() {
        bail!("docker was not found on PATH");
    }
    if output(Command::new("docker").args(["compose", "version"])).is_none() {
        bail!("the docker compose plugin was not found (`docker compose version`)");
    }
    Ok(())
}

fn image_present(image: &str) -> bool {
    Command::new("docker")
        .args(["image", "inspect", image])
        .output()
        .map(|out| out.status.success())
        .unwrap_or(false)
}

fn free_port(start: u16) -> u16 {
    for port in start..start.saturating_add(100) {
        if TcpListener::bind(("127.0.0.1", port)).is_ok() {
            return port;
        }
    }
    start
}

fn user_ids(install: &Path) -> (u32, u32) {
    #[cfg(unix)]
    {
        use std::os::unix::fs::MetadataExt;
        if let Ok(meta) = std::fs::metadata(install) {
            return (meta.uid(), meta.gid());
        }
    }
    (1000, 1000)
}

fn group_gid(name: &str) -> Option<u32> {
    let text = output(Command::new("getent").args(["group", name]))?;
    text.trim().split(':').nth(2)?.parse().ok()
}

fn gpu_block() -> String {
    if !cfg!(target_os = "linux") {
        return String::new();
    }
    if Path::new("/dev/kfd").exists() && Path::new("/dev/dri").is_dir() {
        let mut block =
            String::from("    devices:\n      - /dev/kfd:/dev/kfd\n      - /dev/dri:/dev/dri\n");
        let gids: Vec<u32> = ["video", "render"]
            .iter()
            .filter_map(|name| group_gid(name))
            .collect();
        if !gids.is_empty() {
            block.push_str("    group_add:\n");
            for gid in gids {
                block.push_str(&format!("      - \"{gid}\"\n"));
            }
        }
        return block;
    }
    if Path::new("/dev/nvidiactl").exists() || Path::new("/dev/nvidia0").exists() {
        return String::from(
            "    deploy:\n      resources:\n        reservations:\n          devices:\n            - driver: nvidia\n              count: all\n              capabilities: [gpu]\n",
        );
    }
    String::new()
}

fn compose_yaml(default_image: &str) -> String {
    format!(
        r#"name: aigametools

services:
  app:
    image: ${{AIGAMETOOLS_IMAGE:-{default_image}}}
    container_name: aigametools
    restart: unless-stopped
    user: "${{AIGAMETOOLS_UID:-1000}}:${{AIGAMETOOLS_GID:-1000}}"
    ports:
      - "127.0.0.1:${{AIGAMETOOLS_PORT:-7860}}:7860"
    volumes:
      - ./state:/data/state
      - ./workspace:/data/workspace
    environment:
      HOME: /data/state/home
      AIGAMETOOLS_WORKSPACE: /data/workspace
    shm_size: "4g"
    healthcheck:
      test: ["CMD", "curl", "-fsS", "http://127.0.0.1:7860/api/health"]
      interval: 5s
      timeout: 5s
      retries: 40
      start_period: 20s
{}"#,
        gpu_block()
    )
}

fn write_env(path: &Path, values: &BTreeMap<String, String>) -> Result<()> {
    let mut text = String::from("# aigametools installation settings\n");
    for (key, value) in values {
        text.push_str(&format!("{key}={value}\n"));
    }
    std::fs::write(path, text).with_context(|| format!("writing {}", path.display()))
}

pub struct SetupOptions {
    pub image: Option<String>,
    pub port: Option<u16>,
}

fn default_bin_dir() -> PathBuf {
    std::env::var_os("AIGAMETOOLS_BIN_DIR")
        .map(PathBuf::from)
        .unwrap_or_else(|| platform::home_dir().join(".local").join("bin"))
}

fn cli_target() -> PathBuf {
    std::env::var_os("APPIMAGE")
        .map(PathBuf::from)
        .or_else(|| std::env::current_exe().ok())
        .unwrap_or_else(|| PathBuf::from("aigametools"))
}

fn link_cli_path() -> Result<PathBuf> {
    let bin_dir = default_bin_dir();
    let target = cli_target();
    let link = platform::create_path_link(&bin_dir, &target)?;
    match platform::ensure_path_entry(&bin_dir) {
        Ok(status) => {
            if status.updated {
                println!("==> PATH updated for new shells: {}", bin_dir.display());
                for file in status.files {
                    println!("    {}", file.display());
                }
                println!("    open a new terminal if `aigametools` is not found immediately");
            } else if status.already_configured {
                println!(
                    "==> {} is already configured on PATH; open a new terminal if needed",
                    bin_dir.display()
                );
            }
        }
        Err(error) => {
            eprintln!(
                "warning: could not add {} to PATH automatically: {error}",
                bin_dir.display()
            );
            eprintln!("         add {} to PATH manually", bin_dir.display());
        }
    }
    Ok(link)
}

pub fn setup(options: &SetupOptions) -> Result<()> {
    docker_ready()?;
    let install = config::install_dir();
    std::fs::create_dir_all(&install)?;
    let state = install.join("state");
    let workspace = install.join("workspace");
    std::fs::create_dir_all(state.join("home"))?;
    std::fs::create_dir_all(&workspace)?;

    let env_path = config::env_path(&install);
    let compose_path = config::compose_path(&install);
    let mut env = config::read_env(&env_path);

    let image = resolve_image(options.image.as_deref());
    let port = options
        .port
        .or_else(|| {
            env.get("AIGAMETOOLS_PORT")
                .and_then(|value| value.parse().ok())
        })
        .unwrap_or_else(|| free_port(7860));
    let (uid, gid) = user_ids(&install);

    env.insert("AIGAMETOOLS_IMAGE".to_string(), image.clone());
    env.insert("AIGAMETOOLS_PORT".to_string(), port.to_string());
    env.insert("AIGAMETOOLS_UID".to_string(), uid.to_string());
    env.insert("AIGAMETOOLS_GID".to_string(), gid.to_string());
    write_env(&env_path, &env)?;
    std::fs::write(&compose_path, compose_yaml(&image))
        .with_context(|| format!("writing {}", compose_path.display()))?;

    if !image_present(&image) {
        println!("==> pulling {image}");
        compose(&install, &compose_path, &["pull"])?;
    }
    println!("==> starting the container");
    if compose(&install, &compose_path, &["up", "-d", "--wait"]).is_err() {
        compose(&install, &compose_path, &["up", "-d"])?;
        wait_health(port)?;
    }

    let link = link_cli_path()?;

    println!("\nready:");
    println!("  install: {}", install.display());
    println!("  api:     http://127.0.0.1:{port}");
    println!("  ui:      http://127.0.0.1:{port}");
    println!("  command: {}", link.display());
    Ok(())
}

fn container_state() -> Option<String> {
    output(
        Command::new("docker")
            .args(["inspect", "--format", "{{.State.Status}} {{.State.ExitCode}}", "aigametools"]),
    )
    .map(|text| text.trim().to_string())
}

fn container_logs() -> String {
    output(Command::new("docker").args(["logs", "--tail", "100", "aigametools"]))
        .unwrap_or_default()
}

fn wait_health(port: u16) -> Result<()> {
    let api = Api::new(&format!("http://127.0.0.1:{port}"));
    let deadline = Instant::now() + Duration::from_secs(300);
    let mut restarting_since: Option<Instant> = None;
    while Instant::now() < deadline {
        if api.get_json("/api/health").is_ok() {
            return Ok(());
        }
        match container_state().as_deref() {
            Some(state) if state.starts_with("exited") || state.starts_with("dead") => {
                bail!(
                    "the container stopped before becoming healthy ({state})\n{}",
                    container_logs()
                );
            }
            Some(state) if state.starts_with("restarting") => {
                let since = *restarting_since.get_or_insert_with(Instant::now);
                if since.elapsed() > Duration::from_secs(20) {
                    bail!(
                        "the container keeps restarting ({state})\n{}",
                        container_logs()
                    );
                }
            }
            _ => restarting_since = None,
        }
        std::thread::sleep(Duration::from_secs(1));
    }
    bail!(
        "the container did not become healthy in 300s (docker logs aigametools)\n{}",
        container_logs()
    )
}

pub fn update(image_override: Option<&str>) -> Result<()> {
    docker_ready()?;
    let install = config::install_dir();
    let compose_path = config::compose_path(&install);
    if !compose_path.is_file() {
        bail!("not installed; run `aigametools setup` first");
    }
    let env_path = config::env_path(&install);
    let mut env = config::read_env(&env_path);
    let image = resolve_image(image_override);
    let port = env
        .get("AIGAMETOOLS_PORT")
        .and_then(|value| value.parse().ok())
        .unwrap_or_else(|| config::DEFAULT_PORT.parse().unwrap_or(7860));
    env.insert("AIGAMETOOLS_IMAGE".to_string(), image.clone());
    write_env(&env_path, &env)?;
    std::fs::write(&compose_path, compose_yaml(&image))
        .with_context(|| format!("writing {}", compose_path.display()))?;
    let link = link_cli_path()?;
    println!("==> pulling {image}");
    compose(&install, &compose_path, &["pull"])?;
    println!("==> recreating the container");
    if compose(&install, &compose_path, &["up", "-d", "--wait"]).is_err() {
        compose(&install, &compose_path, &["up", "-d"])?;
        wait_health(port)?;
    }
    println!("\nupdated:");
    println!("  version: {}", CLIENT_VERSION);
    println!("  image:   {image}");
    println!("  command: {}", link.display());
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn image_for_release_is_pinned_to_version() {
        assert_eq!(
            image_for_version("1.0.0-alpha.3"),
            "ghcr.io/lvsouza/ai-game-tools:1.0.0-alpha.3"
        );
        assert_eq!(
            image_for_version("2.1.0"),
            "ghcr.io/lvsouza/ai-game-tools:2.1.0"
        );
    }

    #[test]
    fn image_for_development_falls_back_to_latest() {
        assert_eq!(
            image_for_version("0.0.0"),
            "ghcr.io/lvsouza/ai-game-tools:latest"
        );
        assert_eq!(
            image_for_version("1.0.0-dev.1"),
            "ghcr.io/lvsouza/ai-game-tools:latest"
        );
    }
}

pub fn unsetup(purge: bool) -> Result<()> {
    let install = config::install_dir();
    let compose_path = config::compose_path(&install);
    if compose_path.is_file() {
        println!("==> stopping the container");
        let _ = compose(&install, &compose_path, &["down"]);
    }
    let bin_dir = default_bin_dir();
    if let Some(link) = platform::remove_path_link(&bin_dir)? {
        println!("removed: {}", link.display());
    }
    match platform::remove_path_entry(&bin_dir) {
        Ok(true) => println!("removed PATH entry for {}", bin_dir.display()),
        Ok(false) => {}
        Err(error) => eprintln!(
            "warning: could not remove {} from PATH automatically: {error}",
            bin_dir.display()
        ),
    }
    if purge {
        std::fs::remove_dir_all(&install).ok();
        println!("removed: {}", install.display());
    } else {
        println!("kept: {} (use --purge to remove)", install.display());
    }
    Ok(())
}

pub fn ui(open: bool) -> Result<()> {
    let config = Config::load();
    let api = Api::new(&config.api_url);
    if api.get_json("/api/health").is_err() {
        eprintln!(
            "warning: the container API is not responding at {} (run `aigametools setup`)",
            config.api_url
        );
    }
    println!("{}", config.api_url);
    if open {
        platform::open_url(&config.api_url).context("opening the browser")?;
    }
    Ok(())
}
