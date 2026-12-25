//! Minimal HTTP client for the container API.

use std::io::{Read, Write};
use std::path::Path;
use std::time::Duration;

use anyhow::{anyhow, bail, Context, Result};
use percent_encoding::{utf8_percent_encode, NON_ALPHANUMERIC};
use serde_json::Value;

pub const CLIENT_API_VERSION: u64 = 1;

#[derive(Clone)]
pub struct Api {
    base: String,
    agent: ureq::Agent,
}

impl Api {
    pub fn new(base: &str) -> Self {
        let agent = ureq::AgentBuilder::new()
            .timeout_connect(Duration::from_secs(5))
            .build();
        Self {
            base: base.trim_end_matches('/').to_string(),
            agent,
        }
    }

    /// Fails when the container speaks a newer API than this client.
    pub fn check_compat(&self) -> Result<()> {
        let meta = self.get_json("/api/cli/meta")?;
        let version = meta.get("api_version").and_then(Value::as_u64).unwrap_or(0);
        if version == 0 || version > CLIENT_API_VERSION {
            bail!(
                "the container API is newer than this CLI (API {version}, CLI supports {CLIENT_API_VERSION}); run `aigametools update`"
            );
        }
        Ok(())
    }

    pub fn base(&self) -> &str {
        &self.base
    }

    fn url(&self, path: &str) -> String {
        format!("{}{}", self.base, path)
    }

    fn handle<T>(&self, result: std::result::Result<T, ureq::Error>) -> Result<T> {
        match result {
            Ok(value) => Ok(value),
            Err(ureq::Error::Status(code, response)) => {
                let body = response.into_string().unwrap_or_default();
                let message = serde_json::from_str::<Value>(&body)
                    .ok()
                    .and_then(|value| {
                        value
                            .get("error")
                            .and_then(Value::as_str)
                            .map(str::to_string)
                    })
                    .unwrap_or(body);
                bail!("{} (HTTP {})", message.trim(), code)
            }
            Err(ureq::Error::Transport(transport)) => Err(anyhow!(
                "could not reach the container API at {}: {}. Is the container running? Try `aigametools setup`.",
                self.base,
                transport
            )),
        }
    }

    pub fn get_json(&self, path: &str) -> Result<Value> {
        let response = self.handle(self.agent.get(&self.url(path)).call())?;
        let text = response.into_string().context("reading the API response")?;
        serde_json::from_str(&text).context("invalid JSON from the API")
    }

    pub fn post_json(&self, path: &str, body: &Value) -> Result<Value> {
        let response = self.handle(
            self.agent
                .post(&self.url(path))
                .set("Content-Type", "application/json")
                .send_string(&body.to_string()),
        )?;
        let text = response.into_string().context("reading the API response")?;
        if text.trim().is_empty() {
            return Ok(Value::Null);
        }
        serde_json::from_str(&text).context("invalid JSON from the API")
    }

    pub fn post_bytes(&self, path: &str, content_type: &str, data: &[u8]) -> Result<Value> {
        let response = self.handle(
            self.agent
                .post(&self.url(path))
                .set("Content-Type", content_type)
                .send_bytes(data),
        )?;
        let text = response.into_string().context("reading the API response")?;
        if text.trim().is_empty() {
            return Ok(Value::Null);
        }
        serde_json::from_str(&text).context("invalid JSON from the API")
    }

    pub fn delete_json(&self, path: &str) -> Result<Value> {
        let response = self.handle(self.agent.delete(&self.url(path)).call())?;
        let text = response.into_string().context("reading the API response")?;
        if text.trim().is_empty() {
            return Ok(Value::Null);
        }
        serde_json::from_str(&text).context("invalid JSON from the API")
    }

    pub fn upload(&self, filename: &str, data: &[u8]) -> Result<Value> {
        let encoded = utf8_percent_encode(filename, NON_ALPHANUMERIC).to_string();
        let response = self.handle(
            self.agent
                .post(&self.url("/api/upload"))
                .set("X-Filename", &encoded)
                .send_bytes(data),
        )?;
        let text = response
            .into_string()
            .context("reading the upload response")?;
        serde_json::from_str(&text).context("invalid upload response")
    }

    pub fn stream(&self, path: &str) -> Result<Box<dyn Read + Send + Sync + 'static>> {
        let response = self.handle(self.agent.get(&self.url(path)).call())?;
        Ok(response.into_reader())
    }

    pub fn download(&self, path: &str, dest: &Path) -> Result<u64> {
        let response = self.handle(self.agent.get(&self.url(path)).call())?;
        let mut reader = response.into_reader();
        if let Some(parent) = dest.parent() {
            if !parent.as_os_str().is_empty() {
                std::fs::create_dir_all(parent)
                    .with_context(|| format!("creating {}", parent.display()))?;
            }
        }
        let mut file =
            std::fs::File::create(dest).with_context(|| format!("creating {}", dest.display()))?;
        let copied = std::io::copy(&mut reader, &mut file)
            .with_context(|| format!("writing {}", dest.display()))?;
        file.flush().ok();
        Ok(copied)
    }
}
