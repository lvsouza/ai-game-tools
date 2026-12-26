//! Small platform differences kept in one place so the CLI can grow to other
//! operating systems without touching the command code.

use std::io;
use std::path::{Path, PathBuf};
use std::process::Command;

const PATH_MARKER_START: &str = "# >>> aigametools PATH >>>";
const PATH_MARKER_END: &str = "# <<< aigametools PATH <<<";
const FISH_MARKER_START: &str = "# >>> aigametools PATH (fish) >>>";
const FISH_MARKER_END: &str = "# <<< aigametools PATH (fish) <<<";

#[derive(Debug, Default, Clone, PartialEq, Eq)]
pub struct PathUpdate {
    pub updated: bool,
    pub already_configured: bool,
    pub files: Vec<PathBuf>,
}

pub fn home_dir() -> PathBuf {
    std::env::var_os("HOME")
        .or_else(|| std::env::var_os("USERPROFILE"))
        .map(PathBuf::from)
        .unwrap_or_else(|| PathBuf::from("."))
}

pub fn open_url(url: &str) -> io::Result<()> {
    let status = if cfg!(target_os = "macos") {
        Command::new("open").arg(url).status()
    } else if cfg!(target_os = "windows") {
        Command::new("cmd").args(["/C", "start", "", url]).status()
    } else {
        Command::new("xdg-open").arg(url).status()
    }?;
    if status.success() {
        Ok(())
    } else {
        Err(io::Error::new(
            io::ErrorKind::Other,
            "could not open the browser",
        ))
    }
}

/// Creates the `aigametools` entry on PATH.
///
/// Unix uses a symlink to the AppImage/binary. Windows writes a `.cmd` shim,
/// which is the closest portable equivalent.
pub fn create_path_link(bin_dir: &Path, target: &Path) -> io::Result<PathBuf> {
    std::fs::create_dir_all(bin_dir)?;
    if cfg!(target_os = "windows") {
        let link = bin_dir.join("aigametools.cmd");
        let body = format!("@echo off\r\n\"{}\" %*\r\n", target.display());
        std::fs::write(&link, body)?;
        return Ok(link);
    }
    let link = bin_dir.join("aigametools");
    if link.symlink_metadata().is_ok() {
        if link.symlink_metadata()?.file_type().is_symlink() {
            std::fs::remove_file(&link)?;
        } else {
            return Err(io::Error::new(
                io::ErrorKind::AlreadyExists,
                format!("{} exists and is not a symlink", link.display()),
            ));
        }
    }
    #[cfg(unix)]
    std::os::unix::fs::symlink(target, &link)?;
    Ok(link)
}

pub fn remove_path_link(bin_dir: &Path) -> io::Result<Option<PathBuf>> {
    for name in ["aigametools", "aigametools.cmd"] {
        let link = bin_dir.join(name);
        if link.symlink_metadata().is_ok() {
            std::fs::remove_file(&link)?;
            return Ok(Some(link));
        }
    }
    Ok(None)
}

fn same_path(left: &Path, right: &Path) -> bool {
    let left = left.to_string_lossy();
    let right = right.to_string_lossy();
    #[cfg(windows)]
    {
        left.trim_end_matches(['\\', '/'])
            .eq_ignore_ascii_case(right.trim_end_matches(['\\', '/']))
    }
    #[cfg(not(windows))]
    {
        left.trim_end_matches('/') == right.trim_end_matches('/')
    }
}

pub fn path_contains(bin_dir: &Path, path_value: &str) -> bool {
    std::env::split_paths(path_value).any(|entry| same_path(&entry, bin_dir))
}

fn shell_quote(value: &str) -> String {
    format!("'{}'", value.replace('\'', "'\\''"))
}

fn upsert_marker_block(content: &str, start: &str, end: &str, block: &str) -> (String, bool) {
    let block = block.trim_end_matches('\n');
    if let Some(start_at) = content.find(start) {
        if let Some(end_rel) = content[start_at..].find(end) {
            let end_at = start_at + end_rel + end.len();
            let prefix = &content[..start_at];
            let suffix = &content[end_at..];
            let mut next = String::from(prefix);
            next.push_str(block);
            if !suffix.is_empty() && !suffix.starts_with('\n') {
                next.push('\n');
            }
            next.push_str(suffix);
            let changed = next != content;
            return (next, changed);
        }
    }
    let mut next = content.trim_end().to_string();
    if !next.is_empty() {
        next.push_str("\n\n");
    }
    next.push_str(block);
    next.push('\n');
    let changed = next != content;
    (next, changed)
}

fn remove_marker_block(content: &str, start: &str, end: &str) -> (String, bool) {
    if let Some(start_at) = content.find(start) {
        if let Some(end_rel) = content[start_at..].find(end) {
            let mut end_at = start_at + end_rel + end.len();
            if content[end_at..].starts_with('\n') {
                end_at += 1;
            }
            let mut next = String::new();
            next.push_str(&content[..start_at]);
            next.push_str(&content[end_at..]);
            return (next, true);
        }
    }
    (content.to_string(), false)
}

fn skip_path_update() -> bool {
    matches!(
        std::env::var("AIGAMETOOLS_SKIP_PATH_UPDATE")
            .unwrap_or_default()
            .trim()
            .to_ascii_lowercase()
            .as_str(),
        "1" | "true" | "yes" | "on"
    )
}

#[cfg(unix)]
fn shell_profile_paths(home: &Path) -> Vec<PathBuf> {
    let candidates = [
        ".bashrc",
        ".bash_profile",
        ".zshrc",
        ".zprofile",
        ".profile",
    ];
    let mut paths: Vec<PathBuf> = candidates
        .iter()
        .map(|name| home.join(name))
        .filter(|path| path.is_file())
        .collect();
    if paths.is_empty() {
        paths.push(home.join(".profile"));
    }
    paths
}

#[cfg(unix)]
fn update_shell_profiles(bin_dir: &Path) -> io::Result<PathUpdate> {
    let home = home_dir();
    let quoted = shell_quote(&bin_dir.to_string_lossy());
    let shell_block =
        format!("{PATH_MARKER_START}\nexport PATH={quoted}:\"$PATH\"\n{PATH_MARKER_END}");
    let mut files = Vec::new();
    let mut configured = false;

    for path in shell_profile_paths(&home) {
        let content = std::fs::read_to_string(&path).unwrap_or_default();
        let (next, changed) =
            upsert_marker_block(&content, PATH_MARKER_START, PATH_MARKER_END, &shell_block);
        if changed {
            std::fs::write(&path, next)?;
            files.push(path);
        } else {
            configured = true;
        }
    }

    let fish_path = home.join(".config").join("fish").join("config.fish");
    if fish_path.is_file() {
        let fish_block = format!("{FISH_MARKER_START}\nfish_add_path {quoted}\n{FISH_MARKER_END}");
        let content = std::fs::read_to_string(&fish_path).unwrap_or_default();
        let (next, changed) =
            upsert_marker_block(&content, FISH_MARKER_START, FISH_MARKER_END, &fish_block);
        if changed {
            std::fs::write(&fish_path, next)?;
            files.push(fish_path);
        } else {
            configured = true;
        }
    }

    Ok(PathUpdate {
        updated: !files.is_empty(),
        already_configured: configured,
        files,
    })
}

#[cfg(unix)]
fn remove_shell_path(bin_dir: &Path) -> io::Result<bool> {
    let home = home_dir();
    let mut changed = false;
    for path in shell_profile_paths(&home) {
        if !path.is_file() {
            continue;
        }
        let content = std::fs::read_to_string(&path)?;
        let (next, removed) = remove_marker_block(&content, PATH_MARKER_START, PATH_MARKER_END);
        if removed {
            std::fs::write(&path, next)?;
            changed = true;
        }
    }
    let fish_path = home.join(".config").join("fish").join("config.fish");
    if fish_path.is_file() {
        let content = std::fs::read_to_string(&fish_path)?;
        let (next, removed) = remove_marker_block(&content, FISH_MARKER_START, FISH_MARKER_END);
        if removed {
            std::fs::write(&fish_path, next)?;
            changed = true;
        }
    }
    let _ = bin_dir;
    Ok(changed)
}

#[cfg(windows)]
fn update_windows_path(bin_dir: &Path) -> io::Result<PathUpdate> {
    let script = r#"
$bin = $env:AIGAMETOOLS_PATH_ENTRY.TrimEnd('\')
$current = [Environment]::GetEnvironmentVariable('Path', 'User')
$parts = @()
if ($current) { $parts = @($current -split ';' | Where-Object { $_.Trim() -ne '' }) }
$exists = $false
foreach ($entry in $parts) {
  if ($entry.Trim().TrimEnd('\') -ieq $bin) { $exists = $true; break }
}
if ($exists) {
  Write-Output 'present'
} else {
  $next = (($parts + $bin) -join ';')
  [Environment]::SetEnvironmentVariable('Path', $next, 'User')
  Write-Output 'added'
}
"#;
    let output = Command::new("powershell.exe")
        .args(["-NoProfile", "-NonInteractive", "-Command", script])
        .env("AIGAMETOOLS_PATH_ENTRY", bin_dir)
        .output()?;
    if !output.status.success() {
        let message = String::from_utf8_lossy(&output.stderr).trim().to_string();
        return Err(io::Error::new(
            io::ErrorKind::Other,
            if message.is_empty() {
                "PowerShell failed to update the user PATH".to_string()
            } else {
                message
            },
        ));
    }
    let added = String::from_utf8_lossy(&output.stdout)
        .trim()
        .eq_ignore_ascii_case("added");
    Ok(PathUpdate {
        updated: added,
        already_configured: !added,
        files: Vec::new(),
    })
}

#[cfg(windows)]
fn remove_windows_path(bin_dir: &Path) -> io::Result<bool> {
    let script = r#"
$bin = $env:AIGAMETOOLS_PATH_ENTRY.TrimEnd('\')
$current = [Environment]::GetEnvironmentVariable('Path', 'User')
$parts = @()
if ($current) { $parts = @($current -split ';' | Where-Object { $_.Trim() -ne '' }) }
$kept = @($parts | Where-Object { $_.Trim().TrimEnd('\') -ine $bin })
if ($kept.Count -eq $parts.Count) {
  Write-Output 'unchanged'
} else {
  [Environment]::SetEnvironmentVariable('Path', ($kept -join ';'), 'User')
  Write-Output 'removed'
}
"#;
    let output = Command::new("powershell.exe")
        .args(["-NoProfile", "-NonInteractive", "-Command", script])
        .env("AIGAMETOOLS_PATH_ENTRY", bin_dir)
        .output()?;
    if !output.status.success() {
        let message = String::from_utf8_lossy(&output.stderr).trim().to_string();
        return Err(io::Error::new(
            io::ErrorKind::Other,
            if message.is_empty() {
                "PowerShell failed to update the user PATH".to_string()
            } else {
                message
            },
        ));
    }
    Ok(String::from_utf8_lossy(&output.stdout)
        .trim()
        .eq_ignore_ascii_case("removed"))
}

pub fn ensure_path_entry(bin_dir: &Path) -> io::Result<PathUpdate> {
    if skip_path_update() {
        return Ok(PathUpdate::default());
    }
    let current = std::env::var("PATH").unwrap_or_default();
    if path_contains(bin_dir, &current) {
        return Ok(PathUpdate::default());
    }
    #[cfg(unix)]
    {
        update_shell_profiles(bin_dir)
    }
    #[cfg(windows)]
    {
        update_windows_path(bin_dir)
    }
    #[cfg(not(any(unix, windows)))]
    {
        Ok(PathUpdate::default())
    }
}

pub fn remove_path_entry(bin_dir: &Path) -> io::Result<bool> {
    if skip_path_update() {
        return Ok(false);
    }
    #[cfg(unix)]
    {
        remove_shell_path(bin_dir)
    }
    #[cfg(windows)]
    {
        remove_windows_path(bin_dir)
    }
    #[cfg(not(any(unix, windows)))]
    {
        let _ = bin_dir;
        Ok(false)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn marker_block_is_inserted_once_and_updated_in_place() {
        let start = "# start";
        let end = "# end";
        let first = format!("{start}\nexport PATH='/a':\"$PATH\"\n{end}");
        let (content, changed) = upsert_marker_block("export X=1\n", start, end, &first);
        assert!(changed);
        assert!(content.starts_with("export X=1\n\n"));
        assert!(content.contains(&first));

        let second = format!("{start}\nexport PATH='/b':\"$PATH\"\n{end}");
        let (updated, changed) = upsert_marker_block(&content, start, end, &second);
        assert!(changed);
        assert!(updated.contains(&second));
        assert!(!updated.contains(&first));

        let (same, changed) = upsert_marker_block(&updated, start, end, &second);
        assert!(!changed);
        assert_eq!(same, updated);
    }

    #[test]
    fn marker_block_can_be_removed() {
        let start = "# start";
        let end = "# end";
        let block = format!("{start}\nexport PATH='/a':\"$PATH\"\n{end}");
        let (content, _) = upsert_marker_block("before\n", start, end, &block);
        let (removed, changed) = remove_marker_block(&content, start, end);
        assert!(changed);
        assert!(!removed.contains(start));
        assert!(!removed.contains(end));
        assert!(removed.contains("before"));
    }

    #[test]
    fn path_contains_uses_platform_separator() {
        let joined = std::env::join_paths([Path::new("first"), Path::new("a/b")])
            .expect("join paths")
            .to_string_lossy()
            .to_string();
        assert!(path_contains(Path::new("a/b"), &joined));
        assert!(!path_contains(Path::new("other"), &joined));
    }
}
