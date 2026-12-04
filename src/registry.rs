//! Operator-owned tool registry file: load, validate and hot-reload.
//!
//! A long-lived process (MCP server, HTTP bridge) must not answer from a registry
//! it read at startup: the operator edits `tools.json` and the next call has to
//! see that file, or fail with the reason it is unreadable instead of pretending
//! the tool does not exist. Module-private: a file detail, not public API.

use std::fs::File;
use std::io::Read;
use std::path::{Path, PathBuf};
use std::time::SystemTime;

use anyhow::{ensure, Context, Result};
use serde::Serialize;

use crate::runner;
use crate::workflow::ToolRegistry;

/// Same bound the CLI enforces on one stdin value.
const MAX_REGISTRY_BYTES: u64 = 1 << 20;

/// Cheap staleness probe: identity of the file without reading it.
#[derive(Debug, Clone, PartialEq, Eq)]
struct Signature {
    path: PathBuf,
    modified: Option<SystemTime>,
    len: u64,
}

impl Signature {
    fn read(path: &Path) -> Self {
        let metadata = std::fs::metadata(path).ok();
        Self {
            modified: metadata.as_ref().and_then(|m| m.modified().ok()),
            len: metadata.as_ref().map_or(0, |m| m.len()),
            path: path.to_path_buf(),
        }
    }
}

/// Last registry the operator made valid, plus why the newest attempt did not.
#[derive(Debug, Clone, Serialize)]
pub struct RegistryStatus {
    pub path: String,
    pub tools: usize,
    pub policy_hash: String,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub rejected_file: Option<String>,
}

/// In-process registry owner shared by every verb of a long-lived server.
pub(crate) struct Registry {
    signature: Signature,
    tools: ToolRegistry,
    rejected_file: Option<String>,
}

fn parse(path: &Path) -> Result<ToolRegistry> {
    let file =
        File::open(path).with_context(|| format!("open tool registry {}", path.display()))?;
    let mut bytes = Vec::new();
    file.take(MAX_REGISTRY_BYTES + 1).read_to_end(&mut bytes)?;
    ensure!(
        bytes.len() as u64 <= MAX_REGISTRY_BYTES,
        "tool registry exceeds 1 MiB"
    );
    let tools: ToolRegistry =
        serde_json::from_slice(&bytes).context("invalid tool registry JSON")?;
    runner::validate_registry(&tools)?;
    Ok(tools)
}

impl Registry {
    /// Registry owned by this process for its whole life (CLI verbs, tests).
    pub fn fixed(tools: ToolRegistry) -> Result<Self> {
        runner::validate_registry(&tools)?;
        Ok(Self {
            tools,
            signature: Signature::read(Path::new("")),
            rejected_file: None,
        })
    }

    /// Read once at startup. An unreadable file is fatal here: a server started
    /// without its registry can do nothing useful, and the operator must know.
    pub fn load(path: PathBuf) -> Result<Self> {
        let signature = Signature::read(&path);
        Ok(Self {
            tools: parse(&path)?,
            signature,
            rejected_file: None,
        })
    }

    pub fn tools(&self) -> &ToolRegistry {
        &self.tools
    }

    /// Pick up an edited registry when the file identity changed. A file that
    /// changed but no longer validates keeps the previous tools in service and
    /// is reported; a later valid edit lands as an ordinary reload.
    pub fn refresh(&mut self) {
        let Some(path) = self.path() else { return };
        let signature = Signature::read(&path);
        if signature == self.signature {
            return;
        }
        match parse(&path) {
            Ok(tools) => {
                self.signature = signature;
                self.tools = tools;
                self.rejected_file = None;
            }
            Err(error) => {
                // Keep the signature stale so the next message retries the read.
                self.rejected_file = Some(format!("{error:#}"));
            }
        }
    }

    pub fn status(&self) -> Result<RegistryStatus> {
        Ok(RegistryStatus {
            path: self
                .path()
                .map(|path| path.display().to_string())
                .unwrap_or_default(),
            tools: self.tools.len(),
            policy_hash: runner::fingerprint(&self.tools)?,
            rejected_file: self.rejected_file.clone(),
        })
    }

    /// Reason to report next to a failed `tools/call`, or nothing.
    pub fn error_hint(&self) -> Option<&str> {
        self.rejected_file.as_deref()
    }

    fn path(&self) -> Option<PathBuf> {
        (!self.signature.path.as_os_str().is_empty()).then(|| self.signature.path.clone())
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::fs;
    use std::thread::sleep;
    use std::time::Duration;

    fn write(dir: &Path, body: &str) -> PathBuf {
        let path = dir.join("tools.json");
        fs::write(&path, body).unwrap();
        path
    }

    fn registry_file(names: &[&str], timeout_ms: u64) -> String {
        let entries: Vec<String> = names
            .iter()
            .map(|name| {
                format!(
                    r#""{name}":{{"kind":"check","program":"/bin/true","timeout_ms":{timeout_ms}}}"#
                )
            })
            .collect();
        format!("{{{}}}", entries.join(","))
    }

    #[test]
    fn an_edited_registry_is_picked_up_without_a_restart() {
        let dir = tempfile::tempdir().unwrap();
        let path = write(dir.path(), &registry_file(&["echo"], 5000));
        let mut registry = Registry::load(path).unwrap();
        assert_eq!(registry.tools().len(), 1);
        let before = registry.status().unwrap().policy_hash;

        sleep(Duration::from_millis(10));
        write(dir.path(), &registry_file(&["echo", "noop"], 5000));
        registry.refresh();
        assert_eq!(registry.tools().len(), 2);
        assert_ne!(registry.status().unwrap().policy_hash, before);
    }

    #[test]
    fn an_invalid_edit_keeps_the_last_valid_registry_and_explains_why() {
        let dir = tempfile::tempdir().unwrap();
        let path = write(dir.path(), &registry_file(&["echo"], 5000));
        let mut registry = Registry::load(path).unwrap();
        sleep(Duration::from_millis(10));

        write(dir.path(), &registry_file(&["echo"], 3_600_000));
        registry.refresh();
        assert_eq!(
            registry.tools().len(),
            1,
            "previous registry stays in service"
        );
        assert!(registry
            .error_hint()
            .unwrap_or_default()
            .contains("timeout_ms must be in 1..=1800000"));
        assert!(registry.status().unwrap().rejected_file.is_some());

        sleep(Duration::from_millis(10));
        write(dir.path(), &registry_file(&["echo"], 60_000));
        registry.refresh();
        assert!(
            registry.error_hint().is_none(),
            "a valid edit clears the error"
        );
        assert!(registry.status().unwrap().rejected_file.is_none());
    }
}
