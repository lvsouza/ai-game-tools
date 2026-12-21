//! Locates the installation directory and the container API address.

use std::collections::BTreeMap;
use std::path::{Path, PathBuf};

use crate::platform;

pub const DEFAULT_PORT: &str = "7860";

#[derive(Debug, Clone)]
pub struct Config {
    pub api_url: String,
}

pub fn install_dir() -> PathBuf {
    std::env::var_os("AIGAMETOOLS_DIR")
        .map(PathBuf::from)
        .unwrap_or_else(|| platform::home_dir().join(".aigametools"))
}

pub fn env_path(install_dir: &Path) -> PathBuf {
    install_dir.join(".env")
}

pub fn compose_path(install_dir: &Path) -> PathBuf {
    install_dir.join("docker-compose.yml")
}

pub fn read_env(path: &Path) -> BTreeMap<String, String> {
    let mut values = BTreeMap::new();
    let Ok(text) = std::fs::read_to_string(path) else {
        return values;
    };
    for line in text.lines() {
        let line = line.trim();
        if line.is_empty() || line.starts_with('#') {
            continue;
        }
        let Some((key, value)) = line.split_once('=') else {
            continue;
        };
        let value = value.trim().trim_matches('"').trim_matches('\'');
        values.insert(key.trim().to_string(), value.to_string());
    }
    values
}

impl Config {
    pub fn load() -> Self {
        let install_dir = install_dir();
        let env = read_env(&env_path(&install_dir));
        let port = env
            .get("AIGAMETOOLS_PORT")
            .cloned()
            .unwrap_or_else(|| DEFAULT_PORT.to_string());
        let api_url = std::env::var("AIGAMETOOLS_API_URL")
            .ok()
            .or_else(|| env.get("AIGAMETOOLS_API_URL").cloned())
            .unwrap_or_else(|| format!("http://127.0.0.1:{port}"));
        Self { api_url }
    }
}
