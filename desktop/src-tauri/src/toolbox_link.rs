//! Opens a ToolBox dashboard page in the system browser when the embedded Live view asks for it.
//!
//! The Live view (`<toolbox>/live`, framed by ToolBoxLive.jsx) posts `{type: "toolbox:open", path}` to Rigel.
//! The frame is sandboxed without top navigation, so it can't open pages itself. Only ToolBox's own address is
//! allowed: http on 127.0.0.1, localhost or toolbox, with a path that starts with one "/". Anything else is refused,
//! so a page inside the frame can't make Rigel open arbitrary URLs or run anything.

/// The URL to open, or an error saying why it was refused.
pub fn toolbox_url(base: &str, path: &str) -> Result<String, String> {
  let rest = base.strip_prefix("http://").ok_or("ToolBox address must start with http://")?;
  let rest = rest.trim_end_matches('/');
  if rest.is_empty() || rest.contains('/') || rest.contains('@') {
    return Err("ToolBox address must be a bare host[:port]".into());
  }
  let (host, port) = match rest.rsplit_once(':') {
    Some((h, p)) => (h, Some(p)),
    None => (rest, None),
  };
  if !matches!(host, "127.0.0.1" | "localhost" | "toolbox") {
    return Err(format!("not a ToolBox host: {host}"));
  }
  if let Some(p) = port {
    if p.is_empty() || p.len() > 5 || !p.bytes().all(|b| b.is_ascii_digit()) {
      return Err("bad port".into());
    }
  }
  if !path.starts_with('/') || path.starts_with("//") || path.contains('\\') || path.len() > 300
    || path.chars().any(|c| c.is_control() || c.is_whitespace())
  {
    return Err("path must be a plain same-origin path".into());
  }
  Ok(format!("http://{rest}{path}"))
}

#[tauri::command]
pub fn toolbox_open(base: String, path: String) -> Result<(), String> {
  let url = toolbox_url(&base, &path)?;
  log::info!("toolbox_open: {url}");
  std::process::Command::new("/usr/bin/open").arg(&url).spawn().map_err(|e| e.to_string())?;
  Ok(())
}

#[cfg(test)]
mod tests {
  use super::toolbox_url;

  #[test]
  fn allows_toolbox_pages() {
    assert_eq!(toolbox_url("http://127.0.0.1:8795", "/#server-gmail").unwrap(), "http://127.0.0.1:8795/#server-gmail");
    assert_eq!(toolbox_url("http://toolbox/", "/").unwrap(), "http://toolbox/");
    assert_eq!(toolbox_url("http://localhost:8795", "/#settings").unwrap(), "http://localhost:8795/#settings");
  }

  #[test]
  fn refuses_everything_else() {
    for (b, p) in [
      ("https://127.0.0.1:8795", "/"), ("http://evil.com", "/"), ("http://127.0.0.1:8795@evil.com", "/"),
      ("http://127.0.0.1:8795/x", "/"), ("http://127.0.0.1:87a5", "/"), ("http://127.0.0.1:8795", "//evil.com"),
      ("http://127.0.0.1:8795", "https://evil.com"), ("http://127.0.0.1:8795", "/a b"), ("http://127.0.0.1:8795", "/\\evil"),
      ("http://127.0.0.1:8795", "/x\n"), ("file:///etc", "/"),
    ] {
      assert!(toolbox_url(b, p).is_err(), "{b} {p}");
    }
  }
}
