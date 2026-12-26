//! `aigametools py` (alias `--py`) - run a Python project inside the container.
//!
//! The CLI packs the project into a small archive, uploads it to the
//! `ScriptRunner`, streams raw stdout/stderr chunks in real time and
//! downloads the published script artifacts at the end.

use std::collections::BTreeMap;
use std::io::{BufRead, BufReader, Write};
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::Arc;

use anyhow::{bail, Context, Result};
use serde_json::{json, Value};

use crate::api::Api;
use crate::RunOptions;

const MAX_PROJECT_BYTES: u64 = 256 * 1024 * 1024;
const MAX_PROJECT_FILES: usize = 5000;
const INLINE_NAME: &str = "__aigametools_inline__.py";
const REQUIREMENTS_NAME: &str = "__aigametools_requirements__.txt";

#[derive(Default)]
struct PyOptions {
    project: Option<String>,
    requirements: Option<String>,
    with_packages: Vec<String>,
    offline: bool,
    no_install: bool,
    quiet: bool,
    timeout: Option<f64>,
    memory_mb: Option<u64>,
    cpu: Option<u32>,
    output: Option<String>,
    no_download: bool,
    force: bool,
    script_token: Option<String>,
    script_args: Vec<String>,
}

fn parse_args(rest: &[String]) -> Result<PyOptions> {
    let mut opts = PyOptions::default();
    let mut index = 0;
    let mut script_started = false;
    let mut raw_args = false;
    while index < rest.len() {
        let token = &rest[index];
        if raw_args {
            if opts.script_token.is_none() {
                opts.script_token = Some(token.clone());
                script_started = true;
            } else {
                opts.script_args.push(token.clone());
            }
            index += 1;
            continue;
        }
        match token.as_str() {
            "--" => {
                raw_args = true;
                index += 1;
            }
            "--project" | "--dir" => {
                let value = rest.get(index + 1).context("missing value for --project")?;
                opts.project = Some(value.clone());
                index += 2;
            }
            "--requirements" | "-r" => {
                let value = rest.get(index + 1).context("missing value for --requirements")?;
                opts.requirements = Some(value.clone());
                index += 2;
            }
            "--with" => {
                let value = rest.get(index + 1).context("missing value for --with")?;
                opts.with_packages.push(value.clone());
                index += 2;
            }
            token if token.starts_with("--with=") => {
                opts.with_packages.push(token["--with=".len()..].to_string());
                index += 1;
            }
            "--offline" => {
                opts.offline = true;
                index += 1;
            }
            "--no-install" => {
                opts.no_install = true;
                index += 1;
            }
            "--quiet" | "-q" => {
                opts.quiet = true;
                index += 1;
            }
            "--no-download" => {
                opts.no_download = true;
                index += 1;
            }
            "--force" => {
                opts.force = true;
                index += 1;
            }
            "--json" => {
                index += 1;
            }
            "--timeout" => {
                let value = rest.get(index + 1).context("missing value for --timeout")?;
                opts.timeout = Some(value.parse().context("invalid --timeout")?);
                index += 2;
            }
            "--memory" | "--memory-mb" => {
                let value = rest.get(index + 1).context("missing value for --memory")?;
                opts.memory_mb = Some(value.parse().context("invalid --memory")?);
                index += 2;
            }
            "--cpu" => {
                let value = rest.get(index + 1).context("missing value for --cpu")?;
                opts.cpu = Some(value.parse().context("invalid --cpu")?);
                index += 2;
            }
            "-o" | "--output" => {
                let value = rest.get(index + 1).context("missing value for -o")?;
                opts.output = Some(value.clone());
                index += 2;
            }
            token if token.starts_with("--output=") => {
                opts.output = Some(token["--output=".len()..].to_string());
                index += 1;
            }
            token if token.starts_with("--timeout=") => {
                opts.timeout = Some(token["--timeout=".len()..].parse().context("invalid --timeout")?);
                index += 1;
            }
            token if token.starts_with("--memory=") || token.starts_with("--memory-mb=") => {
                let raw = token.split_once('=').map(|pair| pair.1).unwrap_or("");
                opts.memory_mb = Some(raw.parse().context("invalid --memory")?);
                index += 1;
            }
            token if token.starts_with("--cpu=") => {
                opts.cpu = Some(token["--cpu=".len()..].parse().context("invalid --cpu")?);
                index += 1;
            }
            "-h" | "--help" => {
                print_py_help();
                std::process::exit(0);
            }
            token if token.starts_with('-') => {
                if script_started {
                    opts.script_args.push(token.to_string());
                    index += 1;
                } else {
                    bail!("unknown option for py: {token} (use `aigametools py --help`)");
                }
            }
            other => {
                if !script_started {
                    opts.script_token = Some(other.to_string());
                    script_started = true;
                } else {
                    opts.script_args.push(other.to_string());
                }
                index += 1;
            }
        }
    }
    Ok(opts)
}

fn print_py_help() {
    println!(
        r#"aigametools py - run Python inside the container (alias: aigametools --py)

USAGE
  aigametools py <script.py|"code"> [options] [-- script args...]

OPTIONS
  --project DIR       project root uploaded to the container (default: script directory or cwd)
  --requirements FILE requirements.txt installed into a cached venv
  --with PKG          extra pip package (repeatable)
  --offline           pip install with --no-index
  --no-install        require an existing cached environment
  --timeout SECONDS   kill the script after the timeout
  --memory MB         memory limit (container process)
  --cpu N             CPU affinity limit (default: 1)
  --quiet             do not forward job logs from the SDK
  -o PATH             download script artifacts (same rules as job output)
  --no-download       do not download artifacts

The script runs inside the container with the `aigametools` Python SDK
available. Standard output and errors are streamed live to this terminal.
"#
    );
}

fn collect_files(root: &Path) -> Result<Vec<(String, PathBuf)>> {
    fn walk(root: &Path, dir: &Path, out: &mut Vec<(String, PathBuf)>) -> Result<()> {
        for entry in std::fs::read_dir(dir).with_context(|| format!("reading {}", dir.display()))? {
            let entry = entry?;
            let path = entry.path();
            let name = entry.file_name().to_string_lossy().to_string();
            if matches!(
                name.as_str(),
                ".git" | "node_modules" | "__pycache__" | ".venv" | "venv" | "target"
                    | ".build-aigametools" | ".mypy_cache" | ".pytest_cache" | ".ruff_cache"
                    | ".DS_Store" | ".aigametools"
            ) {
                continue;
            }
            let meta = std::fs::symlink_metadata(&path)?;
            if meta.file_type().is_symlink() {
                continue;
            }
            if meta.is_dir() {
                walk(root, &path, out)?;
            } else if meta.is_file() {
                let rel_path = path
                    .strip_prefix(root)
                    .with_context(|| format!("resolving {}", path.display()))?;
                let parts: Vec<String> = rel_path
                    .components()
                    .map(|part| part.as_os_str().to_string_lossy().to_string())
                    .collect();
                let rel = parts.join("/");
                if rel == INLINE_NAME || rel == REQUIREMENTS_NAME {
                    continue;
                }
                out.push((rel, path));
                if out.len() > MAX_PROJECT_FILES {
                    bail!("project has too many files (limit {MAX_PROJECT_FILES})");
                }
            }
        }
        Ok(())
    }
    let mut files = Vec::new();
    walk(root, root, &mut files)?;
    files.sort_by(|a, b| a.0.cmp(&b.0));
    Ok(files)
}

#[derive(Default)]
struct Archive {
    entries: BTreeMap<String, Vec<u8>>,
    total: u64,
}

impl Archive {
    fn add(&mut self, rel: &str, data: Vec<u8>) -> Result<()> {
        self.total += data.len() as u64;
        if self.total > MAX_PROJECT_BYTES {
            bail!("project is too large (limit {} MB)", MAX_PROJECT_BYTES / (1024 * 1024));
        }
        self.entries.insert(rel.to_string(), data);
        Ok(())
    }

    fn from_project(root: &Path) -> Result<Self> {
        let mut archive = Archive::default();
        for (rel, path) in collect_files(root)? {
            let meta = std::fs::metadata(&path)?;
            if meta.len() > MAX_PROJECT_BYTES {
                bail!("file is too large for the project archive: {rel}");
            }
            let data = std::fs::read(&path).with_context(|| format!("reading {}", path.display()))?;
            archive.add(&rel, data)?;
        }
        Ok(archive)
    }

    fn pack(&self) -> Vec<u8> {
        let mut out = Vec::new();
        for (rel, data) in &self.entries {
            let path_bytes = rel.as_bytes();
            out.extend_from_slice(&(path_bytes.len() as u32).to_be_bytes());
            out.extend_from_slice(path_bytes);
            out.extend_from_slice(&(data.len() as u64).to_be_bytes());
            out.extend_from_slice(data);
        }
        out
    }
}

fn relative_script(root: &Path, script: &Path) -> Result<String> {
    let root = std::fs::canonicalize(root).with_context(|| format!("resolving {}", root.display()))?;
    let script = std::fs::canonicalize(script).with_context(|| format!("resolving {}", script.display()))?;
    let rel = script
        .strip_prefix(&root)
        .with_context(|| format!("script {} is outside project {}", script.display(), root.display()))?;
    let parts: Vec<String> = rel
        .components()
        .map(|part| part.as_os_str().to_string_lossy().to_string())
        .collect();
    Ok(parts.join("/"))
}

fn decode_base64(input: &str) -> Result<Vec<u8>> {
    const TABLE: &[u8; 64] = b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    let mut lookup = [255u8; 256];
    for (index, ch) in TABLE.iter().enumerate() {
        lookup[*ch as usize] = index as u8;
    }
    let mut out = Vec::with_capacity(input.len() * 3 / 4);
    let mut buffer: u32 = 0;
    let mut bits = 0u32;
    for byte in input.bytes() {
        if byte == b'=' || byte.is_ascii_whitespace() {
            continue;
        }
        let value = lookup[byte as usize];
        if value == 255 {
            bail!("invalid base64 from the container stream");
        }
        buffer = (buffer << 6) | value as u32;
        bits += 6;
        if bits >= 8 {
            bits -= 8;
            out.push(((buffer >> bits) & 0xFF) as u8);
        }
    }
    Ok(out)
}

fn pack_envelope(meta: &Value, archive: &[u8]) -> Result<Vec<u8>> {
    let meta_bytes = serde_json::to_vec(meta)?;
    if meta_bytes.len() > u32::MAX as usize {
        bail!("script metadata is too large");
    }
    let mut out = Vec::with_capacity(4 + meta_bytes.len() + archive.len());
    out.extend_from_slice(&(meta_bytes.len() as u32).to_be_bytes());
    out.extend_from_slice(&meta_bytes);
    out.extend_from_slice(archive);
    Ok(out)
}

pub fn run(api: &Api, rest: &[String], global: &RunOptions) -> Result<i32> {
    if let Some(first) = rest.first().map(String::as_str) {
        if matches!(first, "-h" | "--help" | "help") {
            let config = crate::args::load()?;
            return crate::help::run_py_help(&rest[1..], &config);
        }
    }
    let mut opts = parse_args(rest)?;
    let Some(token) = opts.script_token.clone() else {
        print_py_help();
        return Ok(0);
    };
    if opts.output.is_none() {
        opts.output = global.output.clone();
    }
    let token_path = PathBuf::from(&token);
    let file_mode = token_path.is_file();
    let cwd = std::env::current_dir().context("reading current directory")?;
    let (project_root, script_rel, inline_code) = if file_mode {
        let script_path = std::fs::canonicalize(&token_path)
            .with_context(|| format!("resolving script {token}"))?;
        let root = match opts.project.as_deref() {
            Some(value) => PathBuf::from(value),
            None => script_path.parent().unwrap_or(Path::new(".")).to_path_buf(),
        };
        let root = std::fs::canonicalize(&root)
            .with_context(|| format!("resolving project {}", root.display()))?;
        let rel = relative_script(&root, &script_path)?;
        (root, rel, None)
    } else {
        let root = match opts.project.as_deref() {
            Some(value) => PathBuf::from(value),
            None => cwd.clone(),
        };
        let root = std::fs::canonicalize(&root)
            .with_context(|| format!("resolving project {}", root.display()))?;
        (root, INLINE_NAME.to_string(), Some(token))
    };
    let mut archive = Archive::from_project(&project_root)?;
    if let Some(code) = inline_code {
        archive.add(&script_rel, code.into_bytes())?;
    }
    if let Some(path) = opts.requirements.as_deref() {
        let data = std::fs::read(path).with_context(|| format!("reading requirements {path}"))?;
        archive.add(REQUIREMENTS_NAME, data)?;
    } else if let Some(rel) = archive.entries.keys().find(|key| key.as_str() == "requirements.txt") {
        let _ = rel;
    }
    let requirements_entry = if opts.requirements.is_some() {
        Some(REQUIREMENTS_NAME.to_string())
    } else {
        None
    };
    let meta = json!({
        "script": script_rel,
        "name": script_rel.rsplit('/').next().unwrap_or(&script_rel),
        "args": opts.script_args,
        "quiet": opts.quiet,
        "requirements": requirements_entry,
        "with": opts.with_packages,
        "offline": opts.offline,
        "no_install": opts.no_install,
        "timeout": opts.timeout,
        "memory_mb": opts.memory_mb,
        "cpu": opts.cpu.unwrap_or(1),
    });
    api.check_compat()?;
    let payload = pack_envelope(&meta, &archive.pack())?;
    let snapshot = api
        .post_bytes("/api/scripts", "application/x-aigametools-project", &payload)
        .context("uploading the Python project")?;
    let run_id = snapshot
        .get("id")
        .and_then(Value::as_str)
        .context("the API did not return a script run id")?
        .to_string();

    let cancel_sent = Arc::new(AtomicBool::new(false));
    let cancel_api = api.clone();
    let cancel_id = run_id.clone();
    let _ = ctrlc::set_handler(move || {
        if !cancel_sent.swap(true, Ordering::SeqCst) {
            let api = cancel_api.clone();
            let path = format!("/api/scripts/{cancel_id}/cancel");
            std::thread::spawn(move || {
                let _ = api.post_json(&path, &json!({}));
            });
        }
    });

    let stream = api
        .stream(&format!("/api/scripts/{run_id}/stream?since=0"))
        .context("connecting to the script stream")?;
    let reader = BufReader::new(stream);
    let mut done: Option<Value> = None;
    let stdout = std::io::stdout();
    let stderr = std::io::stderr();
    let mut stdout_lock = stdout.lock();
    let mut stderr_lock = stderr.lock();
    for line in reader.lines() {
        let line = line.context("reading the script stream")?;
        if line.trim().is_empty() {
            continue;
        }
        let Ok(event) = serde_json::from_str::<Value>(&line) else {
            continue;
        };
        match event.get("type").and_then(Value::as_str) {
            Some("chunk") => {
                let stream_name = event
                    .get("stream")
                    .and_then(Value::as_str)
                    .unwrap_or("stdout");
                let encoded = event.get("data").and_then(Value::as_str).unwrap_or("");
                let bytes = decode_base64(encoded)?;
                if stream_name == "stderr" {
                    stderr_lock.write_all(&bytes)?;
                    stderr_lock.flush()?;
                } else {
                    stdout_lock.write_all(&bytes)?;
                    stdout_lock.flush()?;
                }
            }
            Some("done") => {
                done = Some(event);
                break;
            }
            _ => {}
        }
    }
    drop(stdout_lock);
    drop(stderr_lock);
    let done = done.context("the script stream ended before the run finished")?;
    let status = done.get("status").and_then(Value::as_str).unwrap_or("error");
    let exit_code = done.get("exit_code").and_then(Value::as_i64);
    let error = done.get("error").and_then(Value::as_str).unwrap_or("");
    let artifacts: Vec<Value> = done
        .get("artifacts")
        .and_then(Value::as_array)
        .cloned()
        .unwrap_or_default();
    let downloads: Vec<Value> = done
        .get("downloads")
        .and_then(Value::as_array)
        .cloned()
        .unwrap_or_default();
    let no_download = global.no_download || opts.no_download;
    if !no_download && (!artifacts.is_empty() || !downloads.is_empty()) {
        let root = match opts.output.as_deref() {
            Some(path) if !path.trim().is_empty() => PathBuf::from(path),
            _ => cwd.clone(),
        };
        let force = global.force || opts.force;
        download_outputs(api, &root, &artifacts, &downloads, force)?;
    }
    if !error.is_empty() && !error.starts_with("process exited with") && !error.eq_ignore_ascii_case("canceled") {
        eprintln!("error: {error}");
    }
    let code = match status {
        "done" => exit_code.unwrap_or(0),
        "canceled" => exit_code.unwrap_or(130),
        _ => exit_code.unwrap_or(1),
    };
    Ok(code as i32)
}

fn safe_relative_dest(raw: &str) -> Result<PathBuf> {
    let text = raw.trim().replace('\\', "/");
    if text.is_empty() {
        bail!("empty download destination");
    }
    let path = Path::new(&text);
    if path.is_absolute() {
        bail!("download destination must be relative: {raw}");
    }
    let mut clean = PathBuf::new();
    for component in path.components() {
        match component {
            std::path::Component::Normal(part) => clean.push(part),
            std::path::Component::CurDir => {}
            std::path::Component::ParentDir => {
                bail!("download destination cannot contain '..': {raw}");
            }
            _ => bail!("invalid download destination: {raw}"),
        }
    }
    if clean.as_os_str().is_empty() {
        bail!("empty download destination");
    }
    Ok(clean)
}

fn download_outputs(
    api: &Api,
    root: &Path,
    artifacts: &[Value],
    downloads: &[Value],
    force: bool,
) -> Result<()> {
    let mut failures: Vec<String> = Vec::new();
    let fetch = |url: &str, raw_dest: &str| -> Result<()> {
        let rel = safe_relative_dest(raw_dest)?;
        let target = root.join(rel);
        if target.exists() && !force {
            bail!("refusing to overwrite {} (use --force)", target.display());
        }
        if let Some(parent) = target.parent() {
            std::fs::create_dir_all(parent)
                .with_context(|| format!("creating {}", parent.display()))?;
        }
        api.download(url, &target)?;
        eprintln!("result: {}", target.display());
        Ok(())
    };
    for download in downloads {
        let url = download.get("url").and_then(Value::as_str).unwrap_or("");
        if url.is_empty() {
            failures.push("download request has no url".to_string());
            continue;
        }
        let dest = download
            .get("dest")
            .and_then(Value::as_str)
            .or_else(|| download.get("name").and_then(Value::as_str))
            .unwrap_or("");
        if let Err(error) = fetch(url, dest) {
            failures.push(format!("{dest}: {error:#}"));
        }
    }
    for artifact in artifacts {
        if artifact.get("internal").and_then(Value::as_bool).unwrap_or(false) {
            continue;
        }
        let url = artifact.get("url").and_then(Value::as_str).unwrap_or("");
        if url.is_empty() {
            continue;
        }
        let name = artifact
            .get("name")
            .and_then(Value::as_str)
            .filter(|value| !value.trim().is_empty())
            .unwrap_or("artifact.bin");
        let safe_name = Path::new(name)
            .file_name()
            .and_then(|value| value.to_str())
            .unwrap_or("artifact.bin");
        if let Err(error) = fetch(url, safe_name) {
            failures.push(format!("{name}: {error:#}"));
        }
    }
    if !failures.is_empty() {
        bail!("some downloads failed: {}", failures.join("; "));
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn decodes_base64_chunks() {
        assert_eq!(decode_base64("aGVsbG8=").unwrap(), b"hello");
        assert_eq!(decode_base64("AP8=").unwrap(), vec![0, 255]);
    }

    #[test]
    fn download_destinations_are_relative_and_safe() {
        assert_eq!(safe_relative_dest("assets/model.glb").unwrap(), PathBuf::from("assets/model.glb"));
        assert!(safe_relative_dest("/tmp/x").is_err());
        assert!(safe_relative_dest("../x").is_err());
        assert!(safe_relative_dest("a/../b").is_err());
    }

    #[test]
    fn packs_entries_with_forward_slashes() {
        let mut archive = Archive::default();
        archive.add("dir/file.txt", b"abc".to_vec()).unwrap();
        let packed = archive.pack();
        assert_eq!(&packed[..4], &(12u32).to_be_bytes());
        assert_eq!(&packed[4..16], b"dir/file.txt");
    }
}
