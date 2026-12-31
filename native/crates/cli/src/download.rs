//! Download one asset listed in the local catalog and verify what arrived.

use crate::catalog::hex;
use serde_json::{json, Value};
use sha2::{Digest, Sha256};
use std::{
    fs::{self, File, OpenOptions},
    io::{self, Read, Write},
    path::{Path, PathBuf},
};

const MAX_BYTES: u64 = 1024 * 1024 * 1024;

pub struct Asset {
    pub url: String,
    pub name: String,
    pub size: u64,
    pub sha256: Option<String>,
}

/// Only assets the catalog lists can be downloaded; the caller never supplies a URL or path.
pub fn find(catalog: &Value, app_id: &str, asset_id: &str) -> Result<Asset, String> {
    let asset = catalog["apps"]
        .as_array()
        .and_then(|apps| apps.iter().find(|a| a["id"] == app_id))
        .and_then(|app| app["latestRelease"]["assets"].as_array())
        .and_then(|assets| assets.iter().find(|a| a["id"] == asset_id))
        .ok_or("asset not found in the local catalog")?;
    let url = asset["url"].as_str().unwrap_or("");
    if !url.starts_with("https://github.com/") {
        return Err("asset URL is not a GitHub release".into());
    }
    let size = asset["size"].as_u64().filter(|s| (1..=MAX_BYTES).contains(s));
    Ok(Asset {
        url: url.into(),
        name: file_name(asset_id, asset["name"].as_str().unwrap_or(""))?,
        size: size.ok_or("asset size is missing or too large")?,
        sha256: asset["sha256"].as_str().map(str::to_lowercase),
    })
}

/// Prefixed with the asset number, so releases that reuse a file name do not collide.
fn file_name(asset_id: &str, name: &str) -> Result<String, String> {
    let number = asset_id.rsplit(':').next().unwrap_or("");
    let safe: String = name
        .chars()
        .map(|c| if c.is_ascii_alphanumeric() || "._-+".contains(c) { c } else { '_' })
        .take(150)
        .collect();
    if number.is_empty() || !number.bytes().all(|b| b.is_ascii_digit()) || safe.trim_matches('.').is_empty() {
        return Err("asset has an unusable name".into());
    }
    Ok(format!("{number}-{safe}"))
}

pub(crate) fn sha256_file(path: &Path) -> io::Result<String> {
    let mut hasher = Sha256::new();
    let mut file = File::open(path)?;
    let mut buffer = [0u8; 64 * 1024];
    loop {
        match file.read(&mut buffer)? {
            0 => return Ok(hex(&hasher.finalize())),
            n => hasher.update(&buffer[..n]),
        }
    }
}

/// Fetches into `<name>.part`, resuming if possible. `fetch(offset)` returns the body and
/// whether the server honoured the offset. The final name only ever holds a checked file.
pub fn save<R: Read>(
    dir: &Path,
    asset: &Asset,
    fetch: impl FnOnce(u64) -> Result<(R, bool), String>,
) -> Result<Value, String> {
    let io_error = |e: io::Error| format!("download failed: {e}");
    fs::create_dir_all(dir).map_err(io_error)?;
    let target: PathBuf = dir.join(&asset.name);
    let part = dir.join(format!("{}.part", asset.name));
    let mut have = fs::metadata(&part).map_or(0, |m| m.len());
    if have > asset.size {
        have = 0;
    }
    if have < asset.size {
        let (body, resumed) = fetch(have)?;
        if !resumed {
            have = 0;
        }
        let mut file = OpenOptions::new()
            .create(true)
            .write(true)
            .append(resumed)
            .truncate(!resumed)
            .open(&part)
            .map_err(io_error)?;
        // One byte more than expected is enough to detect an oversized body.
        io::copy(&mut body.take(asset.size - have + 1), &mut file).map_err(io_error)?;
        file.flush().map_err(io_error)?;
    }
    let got = fs::metadata(&part).map_err(io_error)?.len();
    if got < asset.size {
        return Err("download incomplete, run it again to resume".into());
    }
    let actual = sha256_file(&part).map_err(io_error)?;
    if got != asset.size || asset.sha256.as_ref().is_some_and(|want| *want != actual) {
        let _ = fs::remove_file(&part);
        return Err("integrity check failed, file deleted".into());
    }
    fs::rename(&part, &target).map_err(io_error)?;
    Ok(json!({
        "path": target.to_string_lossy(),
        "size": got,
        "sha256": actual,
        // false: the catalog had no digest, so only the size was checked.
        "sha256Verified": asset.sha256.is_some(),
    }))
}

#[cfg(test)]
mod tests {
    use super::*;

    const HELLO: &str = "2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824";

    fn asset(sha256: Option<&str>) -> Asset {
        Asset { url: String::new(), name: "1-a.apk".into(), size: 5, sha256: sha256.map(Into::into) }
    }

    #[test]
    fn verifies_resumes_and_rejects() {
        let dir = crate::tests::temp("download");
        let body = |text: &'static str, resumed| move |_| Ok((text.as_bytes(), resumed));
        assert!(save(&dir, &asset(Some(HELLO)), body("hel", false)).unwrap_err().contains("incomplete"));
        let done = save(&dir, &asset(Some(HELLO)), body("lo", true)).unwrap();
        assert_eq!(done["sha256Verified"], true);
        for bad in ["jello", "hello!"] {
            assert!(save(&dir, &asset(Some(HELLO)), body(bad, false)).unwrap_err().contains("integrity"));
            assert!(!dir.join("1-a.apk.part").exists());
        }
        assert_eq!(save(&dir, &asset(None), body("hello", false)).unwrap()["sha256Verified"], false);
        fs::remove_dir_all(&dir).unwrap();
    }

    #[test]
    fn takes_only_listed_assets_with_safe_names() {
        let catalog = json!({"apps": [{"id": "app:1", "latestRelease": {"assets": [
            {"id": "asset:github:7", "name": "../x y.apk", "url": "https://github.com/a/b.apk", "size": 5, "sha256": null},
            {"id": "asset:github:8", "name": "x.apk", "url": "https://evil.example/x.apk", "size": 5},
        ]}}]});
        assert_eq!(find(&catalog, "app:1", "asset:github:7").unwrap().name, "7-.._x_y.apk");
        assert!(find(&catalog, "app:1", "asset:github:8").is_err());
        assert!(find(&catalog, "app:1", "asset:github:9").is_err());
    }
}
