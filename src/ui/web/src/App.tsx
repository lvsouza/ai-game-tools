import { WorkspaceProvider, useWorkspace } from "./state/store";
import { WorkspaceLayout } from "./components/WorkspaceLayout";
import { TOOL_COMPONENTS } from "./tools";

function Workspace() {
  const { toolId } = useWorkspace();
  const Tool = toolId ? TOOL_COMPONENTS[toolId] : null;
  return (
    <WorkspaceLayout>
      {Tool ? <Tool key={toolId || undefined} /> : null}
    </WorkspaceLayout>
  );
}

export default function App() {
  return (
    <WorkspaceProvider>
      <Workspace />
    </WorkspaceProvider>
  );
}
