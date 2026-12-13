package aibridge;

import java.util.ArrayList;
import java.util.Collection;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * Tiny dependency-free JSON writer and parser (VASSAL ships no JSON library).
 * Objects become LinkedHashMap, arrays ArrayList, numbers Long or Double.
 */
public final class Json {
  private Json() { }

  // ------------------------------------------------------------ writing
  public static String write(Object o) {
    final StringBuilder sb = new StringBuilder();
    write(o, sb);
    return sb.toString();
  }

  @SuppressWarnings("unchecked")
  private static void write(Object o, StringBuilder sb) {
    if (o == null) {
      sb.append("null");
    }
    else if (o instanceof String || o instanceof Character) {
      quote(o.toString(), sb);
    }
    else if (o instanceof Boolean) {
      sb.append(o);
    }
    else if (o instanceof Double || o instanceof Float) {
      final double d = ((Number) o).doubleValue();
      if (Double.isNaN(d) || Double.isInfinite(d)) sb.append("null");
      else if (d == Math.rint(d) && Math.abs(d) < 1e15) sb.append((long) d);
      else sb.append(d);
    }
    else if (o instanceof Number) {
      sb.append(o);
    }
    else if (o instanceof Map) {
      sb.append('{');
      boolean first = true;
      for (final Map.Entry<Object, Object> e : ((Map<Object, Object>) o).entrySet()) {
        if (!first) sb.append(',');
        first = false;
        quote(String.valueOf(e.getKey()), sb);
        sb.append(':');
        write(e.getValue(), sb);
      }
      sb.append('}');
    }
    else if (o instanceof Collection) {
      sb.append('[');
      boolean first = true;
      for (final Object v : (Collection<Object>) o) {
        if (!first) sb.append(',');
        first = false;
        write(v, sb);
      }
      sb.append(']');
    }
    else if (o instanceof Object[]) {
      final List<Object> l = new ArrayList<>();
      for (final Object v : (Object[]) o) l.add(v);
      write(l, sb);
    }
    else {
      quote(o.toString(), sb);
    }
  }

  private static void quote(String s, StringBuilder sb) {
    sb.append('"');
    for (int i = 0; i < s.length(); i++) {
      final char c = s.charAt(i);
      switch (c) {
      case '"': sb.append("\\\""); break;
      case '\\': sb.append("\\\\"); break;
      case '\n': sb.append("\\n"); break;
      case '\r': sb.append("\\r"); break;
      case '\t': sb.append("\\t"); break;
      case '\b': sb.append("\\b"); break;
      case '\f': sb.append("\\f"); break;
      default:
        if (c < 0x20 || c == 0x2028 || c == 0x2029) {
          sb.append(String.format("\\u%04x", (int) c));
        }
        else {
          sb.append(c);
        }
      }
    }
    sb.append('"');
  }

  // ------------------------------------------------------------ parsing
  public static Object parse(String s) {
    final Parser p = new Parser(s);
    p.ws();
    final Object v = p.value();
    p.ws();
    if (p.i != s.length()) throw new IllegalArgumentException("Trailing characters in JSON at " + p.i);
    return v;
  }

  private static final class Parser {
    final String s;
    int i;

    Parser(String s) {
      this.s = s;
    }

    void ws() {
      while (i < s.length() && Character.isWhitespace(s.charAt(i))) i++;
    }

    char peek() {
      if (i >= s.length()) throw new IllegalArgumentException("Unexpected end of JSON");
      return s.charAt(i);
    }

    void expect(char c) {
      if (peek() != c) throw new IllegalArgumentException("Expected '" + c + "' at " + i);
      i++;
    }

    Object value() {
      final char c = peek();
      switch (c) {
      case '{': return object();
      case '[': return array();
      case '"': return string();
      case 't': lit("true"); return Boolean.TRUE;
      case 'f': lit("false"); return Boolean.FALSE;
      case 'n': lit("null"); return null;
      default: return number();
      }
    }

    void lit(String w) {
      if (!s.startsWith(w, i)) throw new IllegalArgumentException("Bad literal at " + i);
      i += w.length();
    }

    Map<String, Object> object() {
      final Map<String, Object> m = new LinkedHashMap<>();
      expect('{');
      ws();
      if (peek() == '}') {
        i++;
        return m;
      }
      while (true) {
        ws();
        final String k = string();
        ws();
        expect(':');
        ws();
        m.put(k, value());
        ws();
        if (peek() == ',') {
          i++;
          continue;
        }
        expect('}');
        return m;
      }
    }

    List<Object> array() {
      final List<Object> l = new ArrayList<>();
      expect('[');
      ws();
      if (peek() == ']') {
        i++;
        return l;
      }
      while (true) {
        ws();
        l.add(value());
        ws();
        if (peek() == ',') {
          i++;
          continue;
        }
        expect(']');
        return l;
      }
    }

    String string() {
      expect('"');
      final StringBuilder sb = new StringBuilder();
      while (true) {
        final char c = peek();
        i++;
        if (c == '"') return sb.toString();
        if (c == '\\') {
          final char e = peek();
          i++;
          switch (e) {
          case 'n': sb.append('\n'); break;
          case 'r': sb.append('\r'); break;
          case 't': sb.append('\t'); break;
          case 'b': sb.append('\b'); break;
          case 'f': sb.append('\f'); break;
          case 'u':
            sb.append((char) Integer.parseInt(s.substring(i, i + 4), 16));
            i += 4;
            break;
          default: sb.append(e);
          }
        }
        else {
          sb.append(c);
        }
      }
    }

    Number number() {
      final int start = i;
      while (i < s.length() && "+-0123456789.eE".indexOf(s.charAt(i)) >= 0) i++;
      final String t = s.substring(start, i);
      if (t.isEmpty()) throw new IllegalArgumentException("Bad JSON value at " + start);
      if (t.contains(".") || t.contains("e") || t.contains("E")) return Double.parseDouble(t);
      return Long.parseLong(t);
    }
  }
}
