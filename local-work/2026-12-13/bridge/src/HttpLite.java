package aibridge;

import java.io.BufferedInputStream;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.InetAddress;
import java.net.ServerSocket;
import java.net.Socket;
import java.net.SocketException;
import java.net.URLDecoder;
import java.nio.charset.StandardCharsets;
import java.util.LinkedHashMap;
import java.util.Locale;
import java.util.Map;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * Minimal HTTP/1.1 server bound to the loopback interface only. Written by hand so the bridge
 * needs nothing beyond java.base (VASSAL's bundled Java runtime may lack jdk.httpserver).
 * One request per connection ("Connection: close").
 */
public final class HttpLite {

  /** A parsed request. */
  public static final class Request {
    public String method;
    public String path;
    public final Map<String, String> query = new LinkedHashMap<>();
    public final Map<String, String> headers = new LinkedHashMap<>();
    public String body = "";
  }

  /** Handles a request; returns {status, jsonBody}. */
  public interface Handler {
    Object[] handle(Request r);
  }

  private static final int MAX_BODY = 1 << 20;

  private final ServerSocket socket;
  private final ExecutorService pool;
  private final Handler handler;
  private volatile boolean running = true;

  public HttpLite(int port, Handler handler) throws IOException {
    this.handler = handler;
    this.socket = new ServerSocket(port, 50, InetAddress.getLoopbackAddress());
    this.pool = Executors.newCachedThreadPool(r -> {
      final Thread t = new Thread(r, "AiBridge-http");
      t.setDaemon(true);
      return t;
    });
    final Thread acceptor = new Thread(this::acceptLoop, "AiBridge-accept");
    acceptor.setDaemon(true);
    acceptor.start();
  }

  public int getPort() {
    return socket.getLocalPort();
  }

  public void stop() {
    running = false;
    try {
      socket.close();
    }
    catch (IOException ignored) {
      // closing anyway
    }
    pool.shutdownNow();
  }

  private void acceptLoop() {
    while (running) {
      try {
        final Socket s = socket.accept();
        pool.submit(() -> serve(s));
      }
      catch (SocketException e) {
        if (!running) return;
      }
      catch (IOException e) {
        // keep accepting
      }
    }
  }

  private void serve(Socket s) {
    try (s) {
      s.setSoTimeout(15000);
      final InputStream in = new BufferedInputStream(s.getInputStream());
      final Request r = new Request();
      final String requestLine = readLine(in);
      if (requestLine == null || requestLine.isEmpty()) return;
      final String[] parts = requestLine.split(" ");
      if (parts.length < 2) {
        respond(s.getOutputStream(), 400, "{\"error\":\"bad request line\"}");
        return;
      }
      r.method = parts[0].toUpperCase(Locale.ROOT);
      String target = parts[1];
      final int q = target.indexOf('?');
      if (q >= 0) {
        parseQuery(target.substring(q + 1), r.query);
        target = target.substring(0, q);
      }
      r.path = target;
      String line;
      while ((line = readLine(in)) != null && !line.isEmpty()) {
        final int c = line.indexOf(':');
        if (c > 0) {
          r.headers.put(line.substring(0, c).trim().toLowerCase(Locale.ROOT), line.substring(c + 1).trim());
        }
      }
      final String cl = r.headers.get("content-length");
      if (cl != null) {
        final int n = Integer.parseInt(cl.trim());
        if (n > MAX_BODY) {
          respond(s.getOutputStream(), 413, "{\"error\":\"body too large\"}");
          return;
        }
        final byte[] buf = in.readNBytes(n);
        r.body = new String(buf, StandardCharsets.UTF_8);
      }
      Object[] result;
      try {
        result = handler.handle(r);
      }
      catch (RuntimeException e) {
        result = new Object[]{500, "{\"error\":" + Json.write(String.valueOf(e)) + "}"};
      }
      respond(s.getOutputStream(), (Integer) result[0], (String) result[1]);
    }
    catch (IOException | NumberFormatException ignored) {
      // client went away or sent garbage
    }
  }

  private static String readLine(InputStream in) throws IOException {
    final ByteArrayOutputStream b = new ByteArrayOutputStream();
    int c;
    while ((c = in.read()) != -1) {
      if (c == '\n') break;
      if (c != '\r') b.write(c);
      if (b.size() > 16384) throw new IOException("header line too long");
    }
    if (c == -1 && b.size() == 0) return null;
    return b.toString(StandardCharsets.UTF_8);
  }

  private static void parseQuery(String qs, Map<String, String> out) {
    for (final String kv : qs.split("&")) {
      if (kv.isEmpty()) continue;
      final int e = kv.indexOf('=');
      final String k = e < 0 ? kv : kv.substring(0, e);
      final String v = e < 0 ? "" : kv.substring(e + 1);
      out.put(URLDecoder.decode(k, StandardCharsets.UTF_8), URLDecoder.decode(v, StandardCharsets.UTF_8));
    }
  }

  private static void respond(OutputStream out, int status, String json) throws IOException {
    final byte[] body = json.getBytes(StandardCharsets.UTF_8);
    final String head = "HTTP/1.1 " + status + " " + reason(status) + "\r\n"
      + "Content-Type: application/json; charset=utf-8\r\n"
      + "Content-Length: " + body.length + "\r\n"
      + "Cache-Control: no-store\r\n"
      + "Connection: close\r\n\r\n";
    out.write(head.getBytes(StandardCharsets.US_ASCII));
    out.write(body);
    out.flush();
  }

  private static String reason(int s) {
    switch (s) {
    case 200: return "OK";
    case 400: return "Bad Request";
    case 403: return "Forbidden";
    case 404: return "Not Found";
    case 409: return "Conflict";
    case 413: return "Payload Too Large";
    case 504: return "Gateway Timeout";
    default: return s >= 500 ? "Server Error" : "Status";
    }
  }
}
