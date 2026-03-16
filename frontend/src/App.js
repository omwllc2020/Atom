import { useState } from "react";

function App() {
  const [prompt, setPrompt] = useState("");
  const [task, setTask] = useState(null);
  const [loadingCreate, setLoadingCreate] = useState(false);
  const [loadingExecute, setLoadingExecute] = useState(false);
  const [error, setError] = useState("");

  const API_BASE = (process.env.REACT_APP_API_BASE_URL || "http://127.0.0.1:8000").replace(/\/$/, "");

  async function createTask() {
    setError("");
    setLoadingCreate(true);

    try {
      const res = await fetch(`${API_BASE}/tasks`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({ prompt }),
      });

      if (!res.ok) {
        throw new Error(`Create task failed: ${res.status}`);
      }

      const data = await res.json();
      setTask(data);
    } catch (err) {
      setError(err.message || "Failed to create task");
    } finally {
      setLoadingCreate(false);
    }
  }

  async function executeTask() {
    if (!task?.id) return;

    setError("");
    setLoadingExecute(true);

    try {
      const res = await fetch(`${API_BASE}/tasks/${task.id}/execute`, {
        method: "POST",
      });

      if (!res.ok) {
        throw new Error(`Execute task failed: ${res.status}`);
      }

      const data = await res.json();
      setTask(data);
    } catch (err) {
      setError(err.message || "Failed to execute task");
    } finally {
      setLoadingExecute(false);
    }
  }

  async function refreshTask() {
    if (!task?.id) return;

    setError("");

    try {
      const res = await fetch(`${API_BASE}/tasks/${task.id}`);

      if (!res.ok) {
        throw new Error(`Refresh failed: ${res.status}`);
      }

      const data = await res.json();
      setTask(data);
    } catch (err) {
      setError(err.message || "Failed to refresh task");
    }
  }

  return (
    <div
      style={{
        minHeight: "100vh",
        background: "#111",
        color: "#fff",
        padding: 32,
        fontFamily: "Arial, sans-serif",
      }}
    >
      <h1 style={{ marginTop: 0 }}>Atom</h1>
      <p>Atom builds custom apps and programs.</p>

      <div style={{ marginTop: 24, maxWidth: 800 }}>
        <label htmlFor="prompt" style={{ display: "block", marginBottom: 8 }}>
          Task Prompt
        </label>

        <textarea
          id="prompt"
          value={prompt}
          onChange={(e) => setPrompt(e.target.value)}
          placeholder="Example: Fix frontend build and identify frontend entrypoint"
          rows={5}
          style={{
            width: "100%",
            padding: 12,
            borderRadius: 8,
            border: "1px solid #444",
            background: "#1c1c1c",
            color: "#fff",
            resize: "vertical",
          }}
        />

        <div style={{ display: "flex", gap: 12, marginTop: 16, flexWrap: "wrap" }}>
          <button
            onClick={createTask}
            disabled={!prompt.trim() || loadingCreate}
            style={buttonStyle}
          >
            {loadingCreate ? "Creating..." : "Create Task"}
          </button>

          <button
            onClick={executeTask}
            disabled={!task?.id || loadingExecute}
            style={buttonStyle}
          >
            {loadingExecute ? "Executing..." : "Execute Task"}
          </button>

          <button
            onClick={refreshTask}
            disabled={!task?.id}
            style={buttonStyle}
          >
            Refresh Status
          </button>
        </div>

        {error ? (
          <div
            style={{
              marginTop: 16,
              padding: 12,
              borderRadius: 8,
              background: "#3a1414",
              color: "#ffb3b3",
            }}
          >
            {error}
          </div>
        ) : null}
      </div>

      {task ? (
        <div
          style={{
            marginTop: 32,
            padding: 20,
            borderRadius: 12,
            background: "#1a1a1a",
            border: "1px solid #333",
          }}
        >
          <h2 style={{ marginTop: 0 }}>Task Status</h2>

          <p><strong>ID:</strong> {task.id}</p>
          <p><strong>Status:</strong> {task.status}</p>
          <p><strong>Prompt:</strong> {task.prompt}</p>

          <div style={{ marginTop: 20 }}>
            <h3>Plan</h3>
            {task.plan?.length ? (
              <ol>
                {task.plan.map((step, index) => (
                  <li key={`${index}-${step}`}>{step}</li>
                ))}
              </ol>
            ) : (
              <p>No plan yet.</p>
            )}
          </div>

          <div style={{ marginTop: 20 }}>
            <h3>Completed Steps</h3>
            {task.steps_completed?.length ? (
              <ul>
                {task.steps_completed.map((step, index) => (
                  <li key={`${index}-${step}`}>{step}</li>
                ))}
              </ul>
            ) : (
              <p>No completed steps yet.</p>
            )}
          </div>

          <div style={{ marginTop: 20 }}>
            <h3>Logs</h3>
            {task.logs?.length ? (
              <div
                style={{
                  background: "#0d0d0d",
                  padding: 12,
                  borderRadius: 8,
                  border: "1px solid #2c2c2c",
                  whiteSpace: "pre-wrap",
                }}
              >
                {task.logs.join("\n")}
              </div>
            ) : (
              <p>No logs yet.</p>
            )}
          </div>

          <div style={{ marginTop: 20 }}>
            <h3>Result</h3>
            <pre
              style={{
                background: "#0d0d0d",
                padding: 12,
                borderRadius: 8,
                border: "1px solid #2c2c2c",
                overflowX: "auto",
              }}
            >
              {JSON.stringify(task.result, null, 2)}
            </pre>
          </div>

          {task.error ? (
            <div style={{ marginTop: 20 }}>
              <h3>Error</h3>
              <pre
                style={{
                  background: "#2a1111",
                  padding: 12,
                  borderRadius: 8,
                  border: "1px solid #4a1f1f",
                  overflowX: "auto",
                }}
              >
                {JSON.stringify(task.error, null, 2)}
              </pre>
            </div>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}

const buttonStyle = {
  padding: "10px 16px",
  borderRadius: 8,
  border: "1px solid #444",
  background: "#222",
  color: "#fff",
  cursor: "pointer",
};

export default App;
// isolated-worktree-task marker 2026-03-07T23:08:37.682641Z
