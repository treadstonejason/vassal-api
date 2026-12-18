package aibridge;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;

/** Minimal client for the Reds! AI sidecar (reds_control.py), which runs the C++ general. */
final class AiClient {
  static final String BASE = "http://127.0.0.1:8780";

  private AiClient() {}

  static String get(String path) throws IOException {
    return call("GET", path, null);
  }

  static String post(String path, String body) throws IOException {
    return call("POST", path, body);
  }

  static Object getJson(String path) throws IOException {
    return Json.parse(get(path));
  }

  /** A GET that gives up after readTimeoutMs (for menus, which must not wait on a busy AI). */
  static Object getJson(String path, int readTimeoutMs) throws IOException {
    return Json.parse(call("GET", path, null, readTimeoutMs));
  }

  static Object postJson(String path, String body) throws IOException {
    return Json.parse(post(path, body));
  }

  static String humanSide() throws IOException {
    final Object st = getJson("/state");
    final Object h = st instanceof java.util.Map ? ((java.util.Map<?, ?>) st).get("humanSide") : null;
    final String v = h == null ? "" : String.valueOf(h);
    return "White".equals(v) ? "White" : "Red";
  }

  private static String call(String method, String path, String body) throws IOException {
    return call(method, path, body, 3600000);  // the AI may be playing, or a dialog may be waiting for you
  }

  private static String call(String method, String path, String body, int readTimeoutMs)
      throws IOException {
    final HttpURLConnection c = (HttpURLConnection) new URL(BASE + path).openConnection();
    c.setRequestMethod(method);
    c.setConnectTimeout(2000);
    c.setReadTimeout(readTimeoutMs);
    if (body != null) {
      c.setDoOutput(true);
      c.setRequestProperty("Content-Type", "application/json");
      final byte[] out = body.getBytes(StandardCharsets.UTF_8);
      c.setFixedLengthStreamingMode(out.length);
      try (OutputStream os = c.getOutputStream()) {
        os.write(out);
      }
    }
    try (InputStream in = c.getInputStream()) {
      final ByteArrayOutputStream buf = new ByteArrayOutputStream();
      final byte[] b = new byte[8192];
      int n;
      while ((n = in.read(b)) > 0) buf.write(b, 0, n);
      return buf.toString(StandardCharsets.UTF_8);
    } finally {
      c.disconnect();
    }
  }
}
