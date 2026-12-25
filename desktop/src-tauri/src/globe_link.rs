//! Moves the open God's Eye View window to another view when a tool makes one ("show those on the globe").
//!
//! The webview API has no navigate call for JavaScript, so this does it. Only the globe's own address is allowed,
//! and only the globe's window is ever moved, so nothing can use this to point a Rigel window at another site.

use tauri::Manager;

const GLOBE_ORIGIN: &str = "http://localhost:4173";
const GLOBE_WINDOW: &str = "gods-eye";

fn globe_url(url: &str) -> Result<tauri::Url, String> {
  let parsed: tauri::Url = url.parse().map_err(|_| "not a URL".to_string())?;
  let plain = parsed.username().is_empty() && parsed.password().is_none();
  if !plain || parsed.origin().ascii_serialization() != GLOBE_ORIGIN {
    return Err("not the globe's address".into());
  }
  Ok(parsed)
}

#[tauri::command]
pub fn globe_navigate(app: tauri::AppHandle, url: String) -> Result<(), String> {
  let url = globe_url(&url)?;
  let window = app.get_webview_window(GLOBE_WINDOW).ok_or("the globe window isn't open")?;
  log::info!("globe window moving to {url}");
  window.navigate(url).map_err(|e| e.to_string())
}

/// The globe window couldn't be made. Only the page knows, and its console isn't kept.
#[tauri::command]
pub fn globe_window_failed(reason: String) {
  log::error!("globe window didn't open: {}", reason.chars().take(300).collect::<String>());
}

/// Logs the globe window loading, so the log shows whether it opened.
pub fn log_page_load(webview: &tauri::Webview, payload: &tauri::webview::PageLoadPayload<'_>) {
  if webview.label() == GLOBE_WINDOW {
    log::info!("globe window {:?}: {}", payload.event(), payload.url());
  }
}

#[cfg(test)]
mod tests {
  use super::globe_url;

  #[test]
  fn allows_the_globe() {
    let url = "http://localhost:4173/#v=2&lat=33.7545&lon=-84.3898&alt=38048&l=f";
    assert_eq!(globe_url(url).unwrap().as_str(), url);
    let bare = "http://localhost:4173/?embed=1#v=2&lat=33.7545";
    assert_eq!(globe_url(bare).unwrap().as_str(), bare);
  }

  #[test]
  fn refuses_everything_else() {
    for url in [
      "https://localhost:4173/", "http://localhost:41730/", "http://localhost:4173@evil.com/", "http://evil.com/#localhost:4173",
      "http://user@localhost:4173/", "http://127.0.0.1:8795/", "file:///etc/passwd", "javascript:alert(1)", "tauri://localhost", "",
    ] {
      assert!(globe_url(url).is_err(), "{url}");
    }
  }
}
