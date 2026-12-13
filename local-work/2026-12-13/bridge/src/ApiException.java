package aibridge;

/** An error with an HTTP status, reported to the client as {"error": message}. */
public class ApiException extends RuntimeException {
  private static final long serialVersionUID = 1L;
  final int status;

  ApiException(int status, String message) {
    super(message);
    this.status = status;
  }
}
