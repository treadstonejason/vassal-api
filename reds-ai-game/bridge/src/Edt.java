package aibridge;

import java.util.concurrent.Callable;
import java.util.concurrent.ExecutionException;
import java.util.concurrent.FutureTask;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.TimeoutException;
import javax.swing.SwingUtilities;

/** Runs game work on the Swing event thread, where VASSAL expects all game-state changes to happen. */
final class Edt {
  private Edt() { }

  static <T> T call(Callable<T> c, long timeoutMs) throws Exception {
    if (SwingUtilities.isEventDispatchThread()) {
      return c.call();
    }
    final FutureTask<T> f = new FutureTask<>(c);
    SwingUtilities.invokeLater(f);
    try {
      return f.get(timeoutMs, TimeUnit.MILLISECONDS);
    }
    catch (TimeoutException e) {
      throw new ApiException(504, "VASSAL did not finish within " + timeoutMs
        + " ms. It is probably showing a dialog that needs a human; the action may still complete.");
    }
    catch (ExecutionException e) {
      final Throwable cause = e.getCause();
      if (cause instanceof Exception) throw (Exception) cause;
      throw new RuntimeException(cause);
    }
  }
}
