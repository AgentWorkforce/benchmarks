import { once } from "node:events";
import { join } from "node:path";
import { startServer } from "@relaycast/engine/node";

const directory = process.argv[2];
const engine = startServer({
  dbPath: join(directory, "relay.db"),
  fileDir: join(directory, "files"),
  port: 0,
  config: { rateLimitPerMinute: 60_000 },
});

try {
  // The engine entry point uses a wildcard bind. Rebind its HTTP server to
  // loopback before creating the workspace or issuing any credentials.
  await once(engine.server, "listening");
  await new Promise((resolve, reject) => engine.server.close(
    (error) => error ? reject(error) : resolve(),
  ));
  engine.server.listen(0, "127.0.0.1");
  await once(engine.server, "listening");
  process.send(engine.server.address().port);
  await once(process, "disconnect");
} finally {
  await engine.stop();
}
