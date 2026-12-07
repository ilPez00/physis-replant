//! Governed maturity + expiry (Programme D slice): derived maturity from
//! the receipt journal, record TTL refused at lookup. CLI-level, real
//! processes and filesystem effects; no live model.

use serde_json::{json, Value};
use std::fs;
use std::io::Write;
use std::path::Path;
use std::process::{Command, Output, Stdio};
use tempfile::TempDir;

fn invoke(root: &Path, verb: &str, input: &Value, tools: bool) -> (Output, Value) {
    let mut command = Command::new(env!("CARGO_BIN_EXE_replant"));
    command.arg(verb).arg("--store").arg(root.join("memory"));
    if tools {
        command.arg("--tools").arg(root.join("tools.json"));
    }
    let mut child = command
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn()
        .unwrap();
    let mut stdin = child.stdin.take().unwrap();
    if matches!(verb, "run" | "record" | "show") {
        stdin
            .write_all(&serde_json::to_vec(input).unwrap())
            .unwrap();
    }
    drop(stdin);
    let output = child.wait_with_output().unwrap();
    let value = serde_json::from_slice(&output.stdout).unwrap_or_else(|error| {
        panic!(
            "CLI must emit JSON: {error}; stdout={} stderr={}",
            String::from_utf8_lossy(&output.stdout),
            String::from_utf8_lossy(&output.stderr)
        )
    });
    (output, value)
}

fn fixture(root: &Path) -> Value {
    let script = root.join("tools.py");
    fs::write(&script, include_str!("../examples/fixture_tools.py")).unwrap();
    let tool = |kind: &str, mode: &str| {
        json!({
            "kind":kind, "program":"/usr/bin/python3",
            "args":[script,mode,root], "fingerprint_files":[script], "timeout_ms":2000
        })
    };
    fs::write(
        root.join("tools.json"),
        serde_json::to_vec(&json!({
            "increment":tool("action","increment"),
            "verify":tool("check","verify")
        }))
        .unwrap(),
    )
    .unwrap();
    json!({"prompt":"increment once", "input":{"amount":1}, "context":{"tenant":"fixture","workflow":"v1"}})
}

fn record_input(request: &Value, ttl_ms: Option<u64>) -> Value {
    let mut value = json!({
        "request":request,
        "recipe":{"steps":[{"tool":"increment","input":{"amount":1}}],"checks":[{"tool":"verify","input":{}}]},
        "trace":{
            "state_digest":"fixture", "candidates":[["increment",1.0]],
            "decision":{"selected":"increment","probabilities":[["increment",1.0]],"confidence":1.0,
                        "backend":"fixture:local-planner-not-llm","latency_ms":0},
            "escalated":false,"escalations":[],"at":"0"
        }
    });
    if let Some(ttl) = ttl_ms {
        value["ttl_ms"] = json!(ttl);
    }
    value
}

fn counter(root: &Path) -> u32 {
    fs::read_to_string(root.join("counter"))
        .unwrap()
        .parse()
        .unwrap()
}

#[test]
fn maturity_promotes_after_three_verified_replays() {
    let root = TempDir::new().unwrap();
    let path = root.path();
    let request = fixture(path);

    let (output, receipt) = invoke(path, "record", &record_input(&request, None), true);
    assert!(output.status.success(), "{receipt}");
    assert_eq!(receipt["status"], "succeeded");
    assert_eq!(counter(path), 1);

    // Replays 1..=3 look up at observed (0, 1, 2 prior successes).
    for _ in 0..3 {
        let (output, receipt) = invoke(path, "run", &request, true);
        assert!(output.status.success(), "{receipt}");
        assert_eq!(receipt["operation"], "replay");
        assert_eq!(receipt["status"], "succeeded");
        assert_eq!(receipt["maturity"], "observed");
    }
    assert_eq!(counter(path), 4);

    let (output, stats) = invoke(path, "stats", &json!({}), false);
    assert!(output.status.success(), "{stats}");
    assert_eq!(stats["records_supported"], 1);
    assert_eq!(stats["records_accepted"], 0);
    assert_eq!(stats["records_expired"], 0);

    // The fourth lookup sees the three-success streak: supported.
    let (output, receipt) = invoke(path, "run", &request, true);
    assert!(output.status.success(), "{receipt}");
    assert_eq!(receipt["maturity"], "supported");
    assert_eq!(counter(path), 5);
}

#[test]
fn expired_record_is_refused_as_stale_and_counted() {
    let root = TempDir::new().unwrap();
    let path = root.path();
    let request = fixture(path);

    // ttl_ms=1: the verification execution itself takes far longer than
    // 1 ms, so the record is already aged out at the next lookup.
    let (output, receipt) = invoke(path, "record", &record_input(&request, Some(1)), true);
    assert!(output.status.success(), "{receipt}");
    assert_eq!(receipt["status"], "succeeded");
    assert_eq!(counter(path), 1);

    let (output, receipt) = invoke(path, "run", &request, true);
    assert!(output.status.success(), "{receipt}");
    assert_eq!(receipt["operation"], "lookup");
    assert_eq!(receipt["status"], "stale");
    assert_eq!(receipt["expired"], true);
    assert!(
        receipt["reason"].as_str().unwrap().contains("expired"),
        "{receipt}"
    );
    assert_eq!(counter(path), 1, "refused lookup must not execute");

    let (output, stats) = invoke(path, "stats", &json!({}), false);
    assert!(output.status.success(), "{stats}");
    assert_eq!(stats["expired_lookups"], 1);
    assert_eq!(stats["records_expired"], 1);
    assert_eq!(stats["records_supported"], 0);
}
