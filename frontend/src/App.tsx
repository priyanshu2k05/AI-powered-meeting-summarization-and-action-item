import { useEffect, useState } from "react";
import { getHealth } from "./api/client";
import { AppShell, type ShellViewMode } from "./components/AppShell";
import type { HealthResponse } from "./types/api";

export function App() {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [healthError, setHealthError] = useState<string | null>(null);
  const [viewMode, setViewMode] = useState<ShellViewMode>("new");

  useEffect(() => {
    const controller = new AbortController();

    getHealth(controller.signal)
      .then((data) => {
        setHealth(data);
        setHealthError(null);
      })
      .catch((error: unknown) => {
        if (error instanceof DOMException && error.name === "AbortError") {
          return;
        }
        setHealth(null);
        setHealthError(
          "Could not reach the local API server. Start FastAPI on 127.0.0.1:8000 to process or open meetings."
        );
      });

    return () => controller.abort();
  }, []);

  return (
    <AppShell
      health={health}
      healthError={healthError}
      viewMode={viewMode}
      onChangeViewMode={setViewMode}
    />
  );
}

export default App;
