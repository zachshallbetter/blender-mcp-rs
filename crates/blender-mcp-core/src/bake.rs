//! Rounded-edge shading, low-poly preparation and texture baking tools.

use std::sync::Arc;
use std::time::Duration;

use blender_mcp_ipc::BlenderIpcClient;
use blender_mcp_reflect::ToolRegistry;
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};

/// Cleanup of a dense mesh can outlast the default 30 second reply limit.
const EDIT_TIMEOUT: Duration = Duration::from_secs(300);

#[derive(Deserialize, Serialize, JsonSchema)]
struct ApplyBevelShaderParams {
    /// Mesh objects whose materials get rounded edges
    object_names: Vec<String>,
    /// Width of the rounded edge in millimetres (default: 2.0)
    #[serde(default = "default_bevel_width")]
    width_mm: f64,
    /// Rays per shading point, 2 to 128. Higher is smoother and slower (default: 8)
    #[serde(default = "default_bevel_samples")]
    samples: u32,
    /// Color or float attribute that scales the width per vertex: 0 keeps an edge sharp, 1 is full width
    mask_attribute: Option<String>,
    /// Remove the rounded edges added earlier instead of adding them
    #[serde(default)]
    remove: bool,
}

fn default_bevel_width() -> f64 {
    2.0
}
fn default_bevel_samples() -> u32 {
    8
}

#[derive(Deserialize, Serialize, JsonSchema)]
struct PrepareLowPolyParams {
    /// Mesh to derive the low poly from. It is not modified and keeps its live modifiers
    source_object: String,
    /// Name of the new object (default: the source name with "_high" replaced by "_low")
    low_name: Option<String>,
    /// Merge vertices closer than this, in millimetres (default: 0.05)
    #[serde(default = "default_merge_distance")]
    merge_distance_mm: f64,
    /// Dissolve edges between faces flatter than this angle, in degrees (default: 1.0)
    #[serde(default = "default_planar_angle")]
    planar_angle_deg: f64,
    /// Create a UV map by face angle, with hard edges on island borders (default: true)
    #[serde(default = "default_unwrap")]
    unwrap: bool,
}

fn default_merge_distance() -> f64 {
    0.05
}
fn default_planar_angle() -> f64 {
    1.0
}
fn default_unwrap() -> bool {
    true
}

#[derive(Deserialize, Serialize, JsonSchema)]
struct BakeMapsParams {
    /// UV-mapped mesh that receives the textures
    low_object: String,
    /// Meshes to bake from. If empty, "<name>_low" uses objects named "<name>_high*"; with no match the low poly is baked from its own materials
    #[serde(default)]
    high_objects: Vec<String>,
    /// Any of: normal, ao, curvature, base_color, roughness, metallic, material_id (default: normal, ao)
    #[serde(default = "default_maps")]
    maps: Vec<String>,
    /// Folder for the PNG files, named "<low_object>_<map>.png". Existing files with those names are replaced
    output_dir: String,
    /// Texture width and height in pixels, 16 to 8192 (default: 2048)
    #[serde(default = "default_resolution")]
    resolution: u32,
    /// Cycles samples per texel (default: 64)
    #[serde(default = "default_bake_samples")]
    samples: u32,
    /// Pixels of padding around UV islands, 0 to 64 (default: 16)
    #[serde(default = "default_margin")]
    margin_px: u32,
    /// How far rays start outside the low poly, in millimetres (default: 1% of its size)
    cage_extrusion_mm: Option<f64>,
    /// Edge width measured by the curvature map, in millimetres (default: 1% of the low poly size)
    curvature_radius_mm: Option<f64>,
    /// Green channel direction: "opengl" (glTF, Blender, Unity) or "directx" (Unreal Engine)
    #[serde(default = "default_normal_format")]
    normal_format: String,
    /// Replace the low poly's materials with one that shows the baked maps
    #[serde(default)]
    assign_material: bool,
    /// Seconds to wait for the bake before giving up on the reply (default: 900)
    #[serde(default = "default_bake_timeout", skip_serializing)]
    timeout_secs: u64,
}

fn default_maps() -> Vec<String> {
    vec!["normal".to_string(), "ao".to_string()]
}
fn default_resolution() -> u32 {
    2048
}
fn default_bake_samples() -> u32 {
    64
}
fn default_margin() -> u32 {
    16
}
fn default_normal_format() -> String {
    "opengl".to_string()
}
fn default_bake_timeout() -> u64 {
    900
}

#[derive(Deserialize, Serialize, JsonSchema)]
struct RebakeMapsParams {
    /// Low poly that was baked before with bake_maps
    low_object: String,
    /// Bake even if nothing changed
    #[serde(default)]
    force: bool,
    /// Seconds to wait for the bake before giving up on the reply (default: 900)
    #[serde(default = "default_bake_timeout", skip_serializing)]
    timeout_secs: u64,
}

#[derive(Deserialize, Serialize, JsonSchema)]
struct WatchBakeParams {
    /// Low poly that was baked before with bake_maps
    low_object: String,
    /// False stops watching this object (default: true)
    #[serde(default = "default_watch")]
    enabled: bool,
}

fn default_watch() -> bool {
    true
}

/// Sends a command and turns an add-on `status: error` reply into a tool error.
async fn call_addon<P: Serialize>(
    ipc: &BlenderIpcClient,
    command: &str,
    params: &P,
    timeout: Duration,
) -> Result<serde_json::Value, String> {
    let request = serde_json::json!({ "type": command, "params": params });
    let reply = ipc
        .send_command_with_timeout(&request, timeout)
        .await
        .map_err(|e| format!("{command} failed: {e}"))?;
    if reply.get("status").and_then(|s| s.as_str()) == Some("success") {
        return Ok(reply);
    }
    let message = reply
        .get("message")
        .and_then(|m| m.as_str())
        .unwrap_or("the add-on returned no reason");
    Err(format!("{command} failed: {message}"))
}

pub(crate) fn register(registry: &mut ToolRegistry, ipc: &Arc<BlenderIpcClient>) {
    let client = Arc::clone(ipc);
    registry.register_fn(
        "apply_bevel_shader",
        "Rounds hard edges at render and bake time through the material, without adding geometry. Works across boolean cuts and intersecting parts. Visible in Cycles",
        move |params: ApplyBevelShaderParams| {
            let ipc = Arc::clone(&client);
            async move { call_addon(&ipc, "apply_bevel_shader", &params, EDIT_TIMEOUT).await }
        },
    );

    let client = Arc::clone(ipc);
    registry.register_fn(
        "prepare_low_poly",
        "Creates a cleaned, UV-mapped low poly from a mesh with live booleans: merges stray vertices, dissolves flat detail and splits n-gons. The source is left as it is",
        move |params: PrepareLowPolyParams| {
            let ipc = Arc::clone(&client);
            async move { call_addon(&ipc, "prepare_low_poly", &params, EDIT_TIMEOUT).await }
        },
    );

    let client = Arc::clone(ipc);
    registry.register_fn(
        "bake_maps",
        "Bakes normal, AO, curvature, color, roughness, metallic and material ID maps from high poly meshes, or from the low poly's own materials, to PNG files. Blender is busy until it finishes",
        move |params: BakeMapsParams| {
            let ipc = Arc::clone(&client);
            async move {
                let timeout = Duration::from_secs(params.timeout_secs);
                call_addon(&ipc, "bake_maps", &params, timeout).await
            }
        },
    );

    let client = Arc::clone(ipc);
    registry.register_fn(
        "rebake_maps",
        "Repeats the last bake of a low poly with the same settings, skipping it when geometry, placement and materials have not changed",
        move |params: RebakeMapsParams| {
            let ipc = Arc::clone(&client);
            async move {
                let timeout = Duration::from_secs(params.timeout_secs);
                call_addon(&ipc, "rebake_maps", &params, timeout).await
            }
        },
    );

    let client = Arc::clone(ipc);
    registry.register_fn(
        "watch_bake",
        "Rebakes a low poly automatically about a second after its source meshes or materials are edited. Call again to read the watch status",
        move |params: WatchBakeParams| {
            let ipc = Arc::clone(&client);
            async move { call_addon(&ipc, "watch_bake", &params, EDIT_TIMEOUT).await }
        },
    );
}

#[cfg(test)]
mod tests {
    use super::*;
    use tokio::io::{AsyncBufReadExt, AsyncWriteExt, BufReader};
    use tokio::net::TcpListener;

    /// Accepts one command, answers with `reply` after `delay`, and returns what it received.
    async fn fake_addon(
        reply: serde_json::Value,
        delay: Duration,
    ) -> (BlenderIpcClient, tokio::task::JoinHandle<serde_json::Value>) {
        let listener = TcpListener::bind("127.0.0.1:0").await.expect("bind");
        let port = listener.local_addr().expect("address").port();
        let task = tokio::spawn(async move {
            let (stream, _) = listener.accept().await.expect("accept");
            let mut stream = BufReader::new(stream);
            let mut line = String::new();
            stream.read_line(&mut line).await.expect("read");
            tokio::time::sleep(delay).await;
            // The client may have given up already.
            let _ = stream.write_all(format!("{reply}\n").as_bytes()).await;
            serde_json::from_str(&line).expect("request is JSON")
        });
        let client =
            BlenderIpcClient::new("127.0.0.1", port).with_timeout(Duration::from_millis(50));
        (client, task)
    }

    fn bake_params() -> BakeMapsParams {
        serde_json::from_value(serde_json::json!({"low_object": "A_low", "output_dir": "/tmp/x"}))
            .expect("defaults fill the rest")
    }

    #[tokio::test]
    async fn bake_outlasts_the_client_timeout() {
        let (ipc, task) = fake_addon(
            serde_json::json!({"status": "success"}),
            Duration::from_millis(200),
        )
        .await;
        let reply = call_addon(&ipc, "bake_maps", &bake_params(), Duration::from_secs(5)).await;
        assert!(reply.is_ok(), "{reply:?}");
        let sent = task.await.expect("fake add-on");
        assert_eq!(sent["type"], "bake_maps");
        assert_eq!(sent["params"]["maps"], serde_json::json!(["normal", "ao"]));
        assert_eq!(sent["params"]["resolution"], 2048);
        assert!(sent["params"].get("timeout_secs").is_none());
    }

    #[tokio::test]
    async fn bake_gives_up_after_its_own_timeout() {
        let (ipc, _task) = fake_addon(
            serde_json::json!({"status": "success"}),
            Duration::from_millis(500),
        )
        .await;
        let reply = call_addon(&ipc, "bake_maps", &bake_params(), Duration::from_millis(50)).await;
        assert!(reply.is_err());
    }

    #[tokio::test]
    async fn addon_errors_become_tool_errors() {
        let (ipc, _task) = fake_addon(
            serde_json::json!({"status": "error", "message": "no UV map"}),
            Duration::ZERO,
        )
        .await;
        let reply = call_addon(&ipc, "bake_maps", &bake_params(), Duration::from_secs(5)).await;
        assert_eq!(reply, Err("bake_maps failed: no UV map".to_string()));
    }
}
