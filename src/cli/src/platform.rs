//! Small platform differences kept in one place so the CLI can grow to other
//! operating systems without touching the command code.

use std::io;
use std::path::{Path, PathBuf};
use std::process::Command;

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
