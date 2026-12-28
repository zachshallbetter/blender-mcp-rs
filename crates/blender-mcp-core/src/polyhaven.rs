use schemars::JsonSchema;
use serde::{Deserialize, Serialize};
use std::collections::HashMap;
use std::path::{Path, PathBuf};
use std::time::Duration;

const API_RESPONSE_LIMIT: usize = 32 * 1024 * 1024;
const DOWNLOAD_LIMIT: usize = 100 * 1024 * 1024;
const REQUEST_TIMEOUT: Duration = Duration::from_secs(30);
const USER_AGENT: &str = concat!(
    "blender-mcp-rs/",
    env!("CARGO_PKG_VERSION"),
    " (github.com/zachshallbetter/blender-mcp-rs)"
);

fn client() -> Result<reqwest::Client, reqwest::Error> {
    reqwest::Client::builder()
        .user_agent(USER_AGENT)
        .timeout(REQUEST_TIMEOUT)
        .redirect(reqwest::redirect::Policy::none())
        .build()
}

async fn read_limited(
    mut response: reqwest::Response,
    max_bytes: usize,
) -> Result<Vec<u8>, anyhow::Error> {
    if response
        .content_length()
        .is_some_and(|length| length > max_bytes as u64)
    {
        anyhow::bail!("Poly Haven response exceeds the {max_bytes}-byte limit");
    }

    let mut body = Vec::new();
    while let Some(chunk) = response.chunk().await? {
        if body.len().saturating_add(chunk.len()) > max_bytes {
            anyhow::bail!("Poly Haven response exceeds the {max_bytes}-byte limit");
        }
        body.extend_from_slice(&chunk);
    }
    Ok(body)
}

fn validate_download_url(value: &str) -> Result<reqwest::Url, anyhow::Error> {
    let url = reqwest::Url::parse(value)?;
    if url.scheme() != "https"
        || url.host_str() != Some("dl.polyhaven.org")
        || url.port().is_some()
        || !url.username().is_empty()
        || url.password().is_some()
    {
        anyhow::bail!("Poly Haven download URL must use HTTPS on dl.polyhaven.org");
    }
    Ok(url)
}

#[derive(Debug, Clone, Serialize, Deserialize, JsonSchema)]
pub struct PolyhavenAsset {
    pub id: String,
    pub name: String,
    pub asset_type: String,
    pub categories: Vec<String>,
    pub tags: Vec<String>,
}

#[derive(Debug, Deserialize)]
struct RawPolyhavenEntry {
    name: String,
    #[serde(rename = "type")]
    raw_type: Option<u8>,
    #[serde(default)]
    categories: Vec<String>,
    #[serde(default)]
    tags: Vec<String>,
}

pub async fn search_polyhaven(
    query: &str,
    category: Option<&str>,
    asset_type: Option<&str>,
    limit: usize,
) -> Result<Vec<PolyhavenAsset>, anyhow::Error> {
    let type_param = match asset_type {
        Some("textures") => "?t=textures",
        Some("models") => "?t=models",
        Some("hdris") => "?t=hdris",
        _ => "",
    };

    let url = format!("https://api.polyhaven.com/assets{}", type_param);
    let client = client()?;

    let resp = client.get(url).send().await?;
    if !resp.status().is_success() {
        return Err(anyhow::anyhow!(
            "Polyhaven API error: HTTP {}",
            resp.status()
        ));
    }

    let raw_map: HashMap<String, RawPolyhavenEntry> =
        serde_json::from_slice(&read_limited(resp, API_RESPONSE_LIMIT).await?)?;
    let q_lower = query.to_lowercase();
    let cat_lower = category.map(|c| c.to_lowercase());

    let mut results = Vec::new();
    for (id, entry) in raw_map {
        let type_str = match entry.raw_type {
            Some(0) => "hdris",
            Some(1) => "textures",
            Some(2) => "models",
            _ => "unknown",
        };

        // Filter by category if requested
        if let Some(ref cat) = cat_lower {
            if !entry
                .categories
                .iter()
                .any(|c| c.to_lowercase().contains(cat))
            {
                continue;
            }
        }

        // Filter by query if non-empty
        if !q_lower.is_empty() {
            let matches_name = entry.name.to_lowercase().contains(&q_lower);
            let matches_id = id.to_lowercase().contains(&q_lower);
            let matches_tags = entry
                .tags
                .iter()
                .any(|t| t.to_lowercase().contains(&q_lower));
            let matches_cats = entry
                .categories
                .iter()
                .any(|c| c.to_lowercase().contains(&q_lower));

            if !matches_name && !matches_id && !matches_tags && !matches_cats {
                continue;
            }
        }

        results.push(PolyhavenAsset {
            id,
            name: entry.name,
            asset_type: type_str.to_string(),
            categories: entry.categories,
            tags: entry.tags,
        });

        if results.len() >= limit {
            break;
        }
    }

    Ok(results)
}

pub async fn get_polyhaven_download_url(
    id: &str,
    resolution: &str,
) -> Result<String, anyhow::Error> {
    let mut url = reqwest::Url::parse("https://api.polyhaven.com/files/")?;
    url.path_segments_mut()
        .map_err(|_| anyhow::anyhow!("Invalid Poly Haven API URL"))?
        .push(id);
    let client = client()?;

    let resp = client.get(url).send().await?;
    if !resp.status().is_success() {
        return Err(anyhow::anyhow!(
            "Polyhaven files lookup failed for {}: HTTP {}",
            id,
            resp.status()
        ));
    }

    let files_val: serde_json::Value =
        serde_json::from_slice(&read_limited(resp, API_RESPONSE_LIMIT).await?)?;

    // Check if it's a model (.gltf or .blend)
    if let Some(gltf_url) = files_val
        .get("gltf")
        .and_then(|g| g.get(resolution).or_else(|| g.get("1k")))
        .and_then(|res| res.get("gltf").or_else(|| res.get("glb")))
        .and_then(|f| f.get("url"))
        .and_then(|u| u.as_str())
    {
        validate_download_url(gltf_url)?;
        return Ok(gltf_url.to_string());
    }

    // Check if it's a texture (Diffuse map)
    if let Some(diff_url) = files_val
        .get("Diffuse")
        .and_then(|d| d.get(resolution).or_else(|| d.get("1k")))
        .and_then(|res| res.get("jpg").or_else(|| res.get("png")))
        .and_then(|f| f.get("url"))
        .and_then(|u| u.as_str())
    {
        validate_download_url(diff_url)?;
        return Ok(diff_url.to_string());
    }

    // Check if it's an HDRI
    if let Some(hdri_url) = files_val
        .get("hdri")
        .and_then(|h| h.get(resolution).or_else(|| h.get("1k")))
        .and_then(|res| res.get("hdr").or_else(|| res.get("exr")))
        .and_then(|f| f.get("url"))
        .and_then(|u| u.as_str())
    {
        validate_download_url(hdri_url)?;
        return Ok(hdri_url.to_string());
    }

    Err(anyhow::anyhow!(
        "No download URL found for asset '{}' at resolution '{}'",
        id,
        resolution
    ))
}

pub async fn download_asset_file(url: &str, dest_path: &Path) -> Result<PathBuf, anyhow::Error> {
    let url = validate_download_url(url)?;
    let client = client()?;
    let resp = client.get(url.as_str()).send().await?;
    if !resp.status().is_success() {
        return Err(anyhow::anyhow!(
            "Download failed from {}: HTTP {}",
            url,
            resp.status()
        ));
    }

    let bytes = read_limited(resp, DOWNLOAD_LIMIT).await?;
    if let Some(parent) = dest_path.parent() {
        tokio::fs::create_dir_all(parent).await?;
    }
    tokio::fs::write(dest_path, bytes).await?;
    Ok(dest_path.to_path_buf())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_raw_polyhaven_parse() {
        let json_data = r#"{
            "rock_moss": {
                "name": "Rock Moss",
                "type": 1,
                "categories": ["nature", "stone"],
                "tags": ["rock", "moss", "green"]
            }
        }"#;

        let parsed: HashMap<String, RawPolyhavenEntry> = serde_json::from_str(json_data).unwrap();
        assert_eq!(parsed.len(), 1);
        let entry = parsed.get("rock_moss").unwrap();
        assert_eq!(entry.name, "Rock Moss");
        assert_eq!(entry.raw_type, Some(1));
    }

    #[test]
    fn download_urls_are_limited_to_the_poly_haven_download_host() {
        assert!(validate_download_url("https://dl.polyhaven.org/file/model.glb").is_ok());
        assert!(validate_download_url("http://dl.polyhaven.org/file/model.glb").is_err());
        assert!(validate_download_url("https://127.0.0.1/model.glb").is_err());
        assert!(validate_download_url("https://dl.polyhaven.org.example.com/model.glb").is_err());
        assert!(validate_download_url("https://user@dl.polyhaven.org/model.glb").is_err());
    }
}
