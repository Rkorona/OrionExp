//! The local copy of the expansion catalog: verify, replace atomically, search.

use serde_json::{json, Value};
use sha2::{Digest, Sha256};
use std::{fs, path::Path};

pub const URL: &str = "https://rkorona.github.io/OrionExp/catalog/candidates.json";
pub const MAX_BYTES: u64 = 32 * 1024 * 1024;

pub fn hex(bytes: &[u8]) -> String {
    bytes.iter().map(|b| format!("{b:02x}")).collect()
}

/// Same canonical form as the indexer's `content_digest`: sorted keys, no spaces.
/// serde_json's default map is ordered by key, so serializing is enough.
fn digest(catalog: &Value) -> String {
    let content = json!({
        "sources": catalog["sources"],
        "apps": catalog["apps"],
        "modules": catalog["modules"],
    });
    hex(&Sha256::digest(content.to_string().as_bytes()))
}

pub fn parse(bytes: &[u8]) -> Result<Value, String> {
    let catalog: Value = serde_json::from_slice(bytes).map_err(|_| "catalog is not valid JSON")?;
    if catalog["schemaVersion"] != 1 || !catalog["apps"].is_array() {
        return Err("unsupported catalog schema".into());
    }
    if catalog["manifest"]["sha256"].as_str() != Some(digest(&catalog).as_str()) {
        return Err("catalog checksum mismatch".into());
    }
    Ok(catalog)
}

pub fn load(data: &Path) -> Result<Value, String> {
    let bytes = fs::read(data.join("catalog.json")).map_err(|_| "no local catalog, run sync first")?;
    parse(&bytes)
}

/// Replaces the local catalog only with a complete, verified one.
pub fn store(data: &Path, bytes: &[u8]) -> Result<Value, String> {
    let catalog = parse(bytes)?;
    let part = data.join("catalog.json.part");
    fs::write(&part, bytes)
        .and_then(|()| fs::rename(&part, data.join("catalog.json")))
        .map_err(|e| format!("cannot write catalog: {e}"))?;
    Ok(summary(&catalog))
}

pub fn summary(catalog: &Value) -> Value {
    json!({
        "generatedAt": catalog["generatedAt"],
        "appCount": catalog["apps"].as_array().map_or(0, Vec::len),
    })
}

/// Case-insensitive match on name, repository and description; most starred first.
pub fn search(catalog: &Value, query: &str, limit: usize) -> Value {
    let needle = query.trim().to_lowercase();
    let mut found: Vec<&Value> = catalog["apps"]
        .as_array()
        .into_iter()
        .flatten()
        .filter(|app| {
            [&app["name"], &app["source"]["repository"], &app["description"]]
                .iter()
                .any(|v| v.as_str().is_some_and(|s| s.to_lowercase().contains(&needle)))
        })
        .collect();
    found.sort_by_key(|app| std::cmp::Reverse(app["stars"].as_u64().unwrap_or(0)));
    let total = found.len();
    let items: Vec<Value> = found
        .into_iter()
        .take(limit)
        .map(|app| {
            json!({
                "id": app["id"],
                "name": app["name"],
                "repository": app["source"]["repository"],
                "description": app["description"],
                "stars": app["stars"],
                "version": app["latestRelease"]["version"],
                "riskFlags": app["verification"]["riskFlags"],
                "assets": app["latestRelease"]["assets"],
            })
        })
        .collect();
    json!({"total": total, "items": items})
}

#[cfg(test)]
mod tests {
    use super::*;

    /// Digest produced by the indexer's content_digest for the same content.
    const SAMPLE: &str = include_str!("../testdata/catalog.json");

    #[test]
    fn accepts_the_indexer_format_and_rejects_tampering() {
        assert!(parse(SAMPLE.as_bytes()).is_ok());
        let tampered = SAMPLE.replace("Diary", "Dairy");
        assert_eq!(parse(tampered.as_bytes()), Err("catalog checksum mismatch".into()));
        assert!(parse(b"{").is_err());
    }

    #[test]
    fn keeps_the_last_good_catalog() {
        let dir = crate::tests::temp("store");
        store(&dir, SAMPLE.as_bytes()).unwrap();
        assert!(store(&dir, b"broken").is_err());
        assert!(load(&dir).is_ok());
        fs::remove_dir_all(&dir).unwrap();
    }

    #[test]
    fn searches_case_insensitively_by_stars() {
        let catalog = parse(SAMPLE.as_bytes()).unwrap();
        let all = search(&catalog, "", 1);
        assert_eq!(all["total"], 2);
        assert_eq!(all["items"][0]["name"], "Notes");
        assert_eq!(search(&catalog, "DIARY", 10)["total"], 1);
    }
}
